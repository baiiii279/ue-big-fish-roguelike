#include "BigFishRunLibrary.h"
#include "Components/SceneComponent.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/StructOnScope.h"
#include "UObject/UnrealType.h"

namespace
{
	struct FPerfWindow
	{
		TWeakObjectPtr<UWorld> World;
		TArray<double> Deltas;
		TArray<double> Times;
		int32 Next = 0;
		int32 SincePublish = 0;
		double Ticks = 0.0;
	};

	FPerfWindow& PerfWindow()
	{
		static FPerfWindow Window;
		return Window;
	}

	void WritePerfDouble(UObject* Object, const TCHAR* Field, double Value)
	{
		if (!Object)
		{
			return;
		}

		if (FDoubleProperty* DoubleProperty = FindFProperty<FDoubleProperty>(Object->GetClass(), Field))
		{
			DoubleProperty->SetPropertyValue_InContainer(Object, Value);
			return;
		}

		if (FFloatProperty* FloatProperty = FindFProperty<FFloatProperty>(Object->GetClass(), Field))
		{
			FloatProperty->SetPropertyValue_InContainer(Object, static_cast<float>(Value));
		}
	}
}

namespace
{
	struct FEnemySepCache
	{
		TWeakObjectPtr<UWorld> World;
		uint64 Frame = 0;
		TArray<TWeakObjectPtr<AActor>> Enemies;
	};

	FEnemySepCache& SepCache()
	{
		static FEnemySepCache Cache;
		return Cache;
	}

	uint64 EnemyStagger(AActor* Actor)
	{
		uint64 X = static_cast<uint64>(reinterpret_cast<UPTRINT>(Actor));
		X ^= X >> 21;
		X *= 0x9E3779B97F4A7C15ULL;
		X ^= X >> 31;
		return X;
	}

	bool ReadActorDouble(const UObject* Object, const TCHAR* Field, double& OutValue)
	{
		if (!Object)
		{
			return false;
		}

		if (const FDoubleProperty* DoubleProperty = FindFProperty<FDoubleProperty>(Object->GetClass(), Field))
		{
			OutValue = DoubleProperty->GetPropertyValue_InContainer(Object);
			return true;
		}

		if (const FFloatProperty* FloatProperty = FindFProperty<FFloatProperty>(Object->GetClass(), Field))
		{
			OutValue = static_cast<double>(FloatProperty->GetPropertyValue_InContainer(Object));
			return true;
		}

		return false;
	}

	bool WriteActorDouble(UObject* Object, const TCHAR* Field, double Value)
	{
		if (!Object)
		{
			return false;
		}

		if (FDoubleProperty* DoubleProperty = FindFProperty<FDoubleProperty>(Object->GetClass(), Field))
		{
			DoubleProperty->SetPropertyValue_InContainer(Object, Value);
			return true;
		}

		if (FFloatProperty* FloatProperty = FindFProperty<FFloatProperty>(Object->GetClass(), Field))
		{
			FloatProperty->SetPropertyValue_InContainer(Object, static_cast<float>(Value));
			return true;
		}

		return false;
	}

	bool ReadActorBool(const UObject* Object, const TCHAR* Field, bool& bOutValue)
	{
		if (Object)
		{
			if (const FBoolProperty* BoolProperty = FindFProperty<FBoolProperty>(Object->GetClass(), Field))
			{
				bOutValue = BoolProperty->GetPropertyValue_InContainer(Object);
				return true;
			}
		}

		return false;
	}

	bool ReadActorInt(const UObject* Object, const TCHAR* Field, int32& OutValue)
	{
		if (Object)
		{
			if (const FIntProperty* IntProperty = FindFProperty<FIntProperty>(Object->GetClass(), Field))
			{
				OutValue = IntProperty->GetPropertyValue_InContainer(Object);
				return true;
			}
		}

		return false;
	}

	bool ReadActorVector(const UObject* Object, const TCHAR* Field, FVector& OutValue)
	{
		FStructProperty* StructProperty = Object ? FindFProperty<FStructProperty>(Object->GetClass(), Field) : nullptr;
		if (!StructProperty || StructProperty->Struct != TBaseStructure<FVector>::Get())
		{
			return false;
		}

		OutValue = *StructProperty->ContainerPtrToValuePtr<FVector>(Object);
		return true;
	}

	bool WriteActorVector(UObject* Object, const TCHAR* Field, const FVector& Value)
	{
		FStructProperty* StructProperty = Object ? FindFProperty<FStructProperty>(Object->GetClass(), Field) : nullptr;
		if (!StructProperty || StructProperty->Struct != TBaseStructure<FVector>::Get())
		{
			return false;
		}

		*StructProperty->ContainerPtrToValuePtr<FVector>(Object) = Value;
		return true;
	}

	void CallApplyPlayerDamage(UObject* GameMode, double Damage)
	{
		UFunction* Func = GameMode ? GameMode->FindFunction(TEXT("ApplyPlayerDamage")) : nullptr;
		if (!Func)
		{
			return;
		}

		FStructOnScope Parms(Func);
		for (TFieldIterator<FProperty> It(Func); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
		{
			FNumericProperty* Num = CastField<FNumericProperty>(*It);
			if (Num && Num->IsFloatingPoint() && !It->HasAnyPropertyFlags(CPF_ReturnParm))
			{
				Num->SetFloatingPointPropertyValue(It->ContainerPtrToValuePtr<void>(Parms.GetStructMemory()), Damage);
			}
		}
		GameMode->ProcessEvent(Func, Parms.GetStructMemory());
	}

	void TickEnemyAnim(AActor* Enemy, double DeltaSeconds)
	{
		if (!IsValid(Enemy))
		{
			return;
		}

		const uint64 AnimPhase = EnemyStagger(Enemy) + GFrameCounter;
		if ((AnimPhase % 8ULL) != 0ULL)
		{
			return;
		}
		DeltaSeconds *= 8.0;

		FObjectProperty* BodyProperty = FindFProperty<FObjectProperty>(Enemy->GetClass(), TEXT("BodyMesh"));
		USceneComponent* Body = BodyProperty ? Cast<USceneComponent>(BodyProperty->GetObjectPropertyValue_InContainer(Enemy)) : nullptr;
		if (!IsValid(Body))
		{
			return;
		}

		const FVector CurrentLocation = Enemy->GetActorLocation();
		FVector PreviousLocation = FVector::ZeroVector;
		ReadActorVector(Enemy, TEXT("AnimPrevLoc"), PreviousLocation);
		const double Speed = FVector::Dist(CurrentLocation, PreviousLocation);
		WriteActorVector(Enemy, TEXT("AnimPrevLoc"), CurrentLocation);

		double Blend = 0.0;
		double BlendSpeed = 0.0;
		double WalkSpeedRef = 0.0;
		double IdleBobAmp = 0.0;
		double IdleBobFreq = 0.0;
		double WalkBobAmp = 0.0;
		double WalkBobFreq = 0.0;
		double SwayAngle = 0.0;
		double NodAngle = 0.0;
		double TailAngle = 0.0;
		double Phase = 0.0;
		ReadActorDouble(Enemy, TEXT("AnimBlend"), Blend);
		ReadActorDouble(Enemy, TEXT("AnimBlendSpeed"), BlendSpeed);
		ReadActorDouble(Enemy, TEXT("AnimWalkSpeedRef"), WalkSpeedRef);
		ReadActorDouble(Enemy, TEXT("AnimIdleBobAmp"), IdleBobAmp);
		ReadActorDouble(Enemy, TEXT("AnimIdleBobFreq"), IdleBobFreq);
		ReadActorDouble(Enemy, TEXT("AnimWalkBobAmp"), WalkBobAmp);
		ReadActorDouble(Enemy, TEXT("AnimWalkBobFreq"), WalkBobFreq);
		ReadActorDouble(Enemy, TEXT("AnimSwayAngle"), SwayAngle);
		ReadActorDouble(Enemy, TEXT("AnimNodAngle"), NodAngle);
		ReadActorDouble(Enemy, TEXT("AnimTailAngle"), TailAngle);
		ReadActorDouble(Enemy, TEXT("AnimPhase"), Phase);

		const double AnimSpeed = Speed / FMath::Max(DeltaSeconds, 0.0001);
		const double TargetBlend = AnimSpeed > WalkSpeedRef ? 1.0 : 0.0;
		Blend = FMath::FInterpTo(Blend, TargetBlend, DeltaSeconds, BlendSpeed);
		WriteActorDouble(Enemy, TEXT("AnimBlend"), Blend);

		const double Wobble = 1.0 - Blend;
		const double Frequency = IdleBobFreq + (WalkBobFreq - IdleBobFreq) * Blend;
		Phase += DeltaSeconds * Frequency * 6.283185;
		WriteActorDouble(Enemy, TEXT("AnimPhase"), Phase);

		const double SinPhase = FMath::Sin(Phase);
		const double AbsSin = FMath::Abs(SinPhase);
		const double Bob = IdleBobAmp * SinPhase * Wobble + WalkBobAmp * AbsSin * Blend;
		const double Roll = SwayAngle * SinPhase * (0.4 * Wobble + Blend);
		const double Pitch = NodAngle * SinPhase * (0.25 * Wobble + Blend);
		const double Yaw = TailAngle * SinPhase * (0.5 * Wobble + Blend);

		Body->SetRelativeLocationAndRotation(FVector(0.0, 0.0, Bob), FRotator(Pitch, Yaw, Roll));
	}
}

void UBigFishRunLibrary::TickEnemy(AActor* Enemy, double DeltaSeconds)
{
	if (!IsValid(Enemy) || DeltaSeconds <= 0.0)
	{
		return;
	}

	{
		FObjectProperty* BodyProperty = FindFProperty<FObjectProperty>(Enemy->GetClass(), TEXT("BodyMesh"));
		UPrimitiveComponent* Body = BodyProperty ? Cast<UPrimitiveComponent>(BodyProperty->GetObjectPropertyValue_InContainer(Enemy)) : nullptr;
		if (IsValid(Body) && Body->GetCollisionObjectType() != ECC_Pawn)
		{
			Body->SetCollisionObjectType(ECC_Pawn);
			Body->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore);
		}
	}

	UWorld* World = Enemy->GetWorld();
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode)
	{
		return;
	}

	bool bRunActive = false;
	bool bManualPaused = false;
	bool bLevelUpOpen = false;
	bool bRunEnded = false;
	ReadActorBool(GameMode, TEXT("bRunActive"), bRunActive);
	ReadActorBool(GameMode, TEXT("bManualPaused"), bManualPaused);
	ReadActorBool(GameMode, TEXT("bLevelUpOpen"), bLevelUpOpen);
	ReadActorBool(GameMode, TEXT("bRunEnded"), bRunEnded);
	if (!bRunActive || bManualPaused || bLevelUpOpen || bRunEnded)
	{
		return;
	}

	APawn* Player = UGameplayStatics::GetPlayerPawn(World, 0);
	if (!IsValid(Player))
	{
		return;
	}

	const FVector SelfLocation = Enemy->GetActorLocation();
	const FVector PlayerLocation = Player->GetActorLocation();
	FVector ToPlayer(PlayerLocation.X - SelfLocation.X, PlayerLocation.Y - SelfLocation.Y, 0.0);
	const double FlatDistance = ToPlayer.Size();
	const FVector Direction = FlatDistance > KINDA_SMALL_NUMBER ? ToPlayer / FlatDistance : FVector::ZeroVector;

	double StopDistance = 0.0;
	double ApproachBand = 0.0;
	ReadActorDouble(Enemy, TEXT("PlayerStopDistance"), StopDistance);
	ReadActorDouble(Enemy, TEXT("PlayerApproachBand"), ApproachBand);
	const bool bMoving = FlatDistance > StopDistance + ApproachBand;
	const double Speed = bMoving ? GetEnemyMoveSpeed(Enemy) : 0.0;
	FVector FrameOffset = (bMoving && FlatDistance > KINDA_SMALL_NUMBER) ? Direction * (Speed * DeltaSeconds) : FVector::ZeroVector;

	if (FlatDistance > KINDA_SMALL_NUMBER)
	{
		const double Yaw = Direction.Rotation().Yaw - 90.0;
		const double CurrentYaw = Enemy->GetActorRotation().Yaw;
		if (FMath::Abs(FRotator::NormalizeAxis(Yaw - CurrentYaw)) > 0.5)
		{
			Enemy->SetActorRotation(FRotator(0.0, Yaw, 0.0));
		}
	}

	double SeparationRadius = 0.0;
	double SeparationSpeed = 0.0;
	double SeparationDamping = 0.0;
	ReadActorDouble(Enemy, TEXT("SeparationRadius"), SeparationRadius);
	ReadActorDouble(Enemy, TEXT("SeparationSpeed"), SeparationSpeed);
	ReadActorDouble(Enemy, TEXT("SeparationDamping"), SeparationDamping);
	const uint64 SepTick = EnemyStagger(Enemy) + GFrameCounter;
	const bool bSeparationFrame = (SepTick % 32ULL) == 0ULL;
	if (SeparationRadius > 0.0 && SeparationSpeed > 0.0 && bSeparationFrame)
	{
		const double SeparationDelta = DeltaSeconds * 32.0;
		FEnemySepCache& Cache = SepCache();
		const uint64 Frame = GFrameCounter;
		if (Cache.World.Get() != World || Cache.Frame != Frame)
		{
			Cache.World = World;
			Cache.Frame = Frame;
			Cache.Enemies.Reset();
			static const FName EnemyTag(TEXT("Enemy"));
			for (TActorIterator<AActor> It(World); It; ++It)
			{
				if (It->ActorHasTag(EnemyTag))
				{
					Cache.Enemies.Add(*It);
				}
			}
		}

		const int32 Count = Cache.Enemies.Num();
		if (Count > 1)
		{
			FVector Push = FVector::ZeroVector;
			for (const TWeakObjectPtr<AActor>& WeakOther : Cache.Enemies)
			{
				AActor* Other = WeakOther.Get();
				if (!IsValid(Other) || Other == Enemy)
				{
					continue;
				}

				FVector Delta = SelfLocation - Other->GetActorLocation();
				Delta.Z = 0.0;
				const double Distance = Delta.Size();
				if (Distance > SeparationRadius)
				{
					continue;
				}

				const FVector PushDirection = Distance > KINDA_SMALL_NUMBER ? Delta / Distance : FVector::ZeroVector;
				const double Factor = (1.0 - Distance / SeparationRadius) * SeparationSpeed * SeparationDelta * SeparationDamping / static_cast<double>(Count);
				Push += PushDirection * Factor;
			}

			if (!Push.IsNearlyZero())
			{
				FrameOffset += Push;
			}
		}
	}

	if (!FrameOffset.IsNearlyZero())
	{
		Enemy->AddActorWorldOffset(FrameOffset, false);
	}

	double ContactRadius = 0.0;
	double ContactDamage = 0.0;
	double ContactInterval = 0.0;
	double ContactCooldown = 0.0;
	ReadActorDouble(Enemy, TEXT("ContactRadius"), ContactRadius);
	ReadActorDouble(Enemy, TEXT("ContactDamage"), ContactDamage);
	ReadActorDouble(Enemy, TEXT("ContactInterval"), ContactInterval);
	ReadActorDouble(Enemy, TEXT("ContactCooldown"), ContactCooldown);

	const double MinCrowdDistance = FMath::Max(0.0, FMath::Min(StopDistance, ContactRadius) - 2.0);
	if (MinCrowdDistance > 0.0)
	{
		const FVector CurrentLocation = Enemy->GetActorLocation();
		FVector FromPlayer(CurrentLocation.X - PlayerLocation.X, CurrentLocation.Y - PlayerLocation.Y, 0.0);
		const double CurrentDistance = FromPlayer.Size();
		if (CurrentDistance < MinCrowdDistance - 1.5)
		{
			const FVector OutDirection = CurrentDistance > KINDA_SMALL_NUMBER ? FromPlayer / CurrentDistance : -Direction;
			FVector Clamped = PlayerLocation + OutDirection * MinCrowdDistance;
			Clamped.Z = CurrentLocation.Z;
			Enemy->SetActorLocation(Clamped, false);
		}
	}

	if (FlatDistance <= ContactRadius)
	{
		int32 GateMode = 0;
		ReadActorInt(GameMode, TEXT("GateMode"), GateMode);
		if (GateMode == 0)
		{
			if (ContactCooldown <= 0.0)
			{
				if (ContactDamage > 0.0)
				{
					CallApplyPlayerDamage(GameMode, ContactDamage);
				}
				ContactCooldown = ContactInterval;
			}
			else
			{
				ContactCooldown -= DeltaSeconds;
			}
			WriteActorDouble(Enemy, TEXT("ContactCooldown"), ContactCooldown);
		}
	}

	TickEnemyAnim(Enemy, DeltaSeconds);
}

void UBigFishRunLibrary::RecordPerfFrame(UObject* WorldContextObject, double DeltaSeconds)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	if (!World)
	{
		return;
	}

	FPerfWindow& Window = PerfWindow();
	if (Window.World.Get() != World)
	{
		Window.World = World;
		Window.Deltas.Reset();
		Window.Times.Reset();
		Window.Next = 0;
		Window.SincePublish = 0;
		Window.Ticks = 0.0;
	}

	Window.Ticks += 1.0;
	if (DeltaSeconds <= 0.0 || DeltaSeconds > 1.0)
	{
		return;
	}

	constexpr int32 Capacity = 4096;
	constexpr double WindowSeconds = 25.0;
	const double Now = FPlatformTime::Seconds();
	if (Window.Deltas.Num() < Capacity)
	{
		Window.Deltas.Add(DeltaSeconds);
		Window.Times.Add(Now);
	}
	else
	{
		Window.Deltas[Window.Next] = DeltaSeconds;
		Window.Times[Window.Next] = Now;
		Window.Next = (Window.Next + 1) % Capacity;
	}

	const int32 Num = Window.Deltas.Num();
	const bool bFull = Num == Capacity;
	int32 Recent = 0;
	for (int32 Back = 1; Back <= Num; ++Back)
	{
		const int32 Index = bFull ? (Window.Next - Back + Capacity) % Capacity : Num - Back;
		if (Now - Window.Times[Index] > WindowSeconds)
		{
			break;
		}
		++Recent;
	}

	if (++Window.SincePublish < 30 || Recent < 30)
	{
		return;
	}
	Window.SincePublish = 0;

	TArray<double> RecentDeltas;
	RecentDeltas.Reserve(Recent);
	double Sum = 0.0;
	for (int32 Back = 1; Back <= Recent; ++Back)
	{
		const int32 Index = bFull ? (Window.Next - Back + Capacity) % Capacity : Num - Back;
		const double Delta = Window.Deltas[Index];
		RecentDeltas.Add(Delta);
		Sum += Delta;
	}

	const double AvgFPS = Sum > 0.0 ? static_cast<double>(Recent) / Sum : 0.0;
	RecentDeltas.Sort();
	const int32 LowCount = FMath::Max(1, FMath::FloorToInt(static_cast<double>(Recent) * 0.01));
	double LowSum = 0.0;
	for (int32 Index = Recent - LowCount; Index < Recent; ++Index)
	{
		LowSum += RecentDeltas[Index];
	}
	const double LowFPS = LowSum > 0.0 ? static_cast<double>(LowCount) / LowSum : 0.0;

	UObject* GameMode = UGameplayStatics::GetGameMode(World);
	WritePerfDouble(GameMode, TEXT("PerfAvgFPS"), AvgFPS);
	WritePerfDouble(GameMode, TEXT("PerfLowFPS"), LowFPS);
	WritePerfDouble(GameMode, TEXT("PerfFrames"), static_cast<double>(Recent));
	WritePerfDouble(GameMode, TEXT("PerfTicks"), Window.Ticks);
}

void UBigFishRunLibrary::ApplyEnemyBodyAnim(AActor* Enemy, FVector RelativeLocation, FRotator RelativeRotation)
{
	if (!IsValid(Enemy))
	{
		return;
	}

	FObjectProperty* BodyProperty = FindFProperty<FObjectProperty>(Enemy->GetClass(), TEXT("BodyMesh"));
	USceneComponent* Body = BodyProperty ? Cast<USceneComponent>(BodyProperty->GetObjectPropertyValue_InContainer(Enemy)) : nullptr;
	if (!IsValid(Body))
	{
		return;
	}

	Body->SetRelativeLocationAndRotation(RelativeLocation, RelativeRotation);
}

double UBigFishRunLibrary::FoldHeadStartBonus(double Value, double AddPerLevel, int32 HeadStartLevel)
{
	const int32 Level = FMath::Max(0, HeadStartLevel);
	return Value + AddPerLevel * static_cast<double>(Level);
}

double UBigFishRunLibrary::PercentOf(double Value, double Max)
{
	if (Max <= 0.0)
	{
		return 0.0;
	}

	return FMath::Clamp(Value / Max, 0.0, 1.0);
}

double UBigFishRunLibrary::GetEnemyMoveSpeed(UObject* Enemy)
{
	if (!IsValid(Enemy))
	{
		return 0.0;
	}

	UFunction* Func = Enemy->FindFunction(TEXT("GetCurrentMoveSpeed"));
	if (!Func)
	{
		UE_LOG(LogTemp, Error, TEXT("%s has no GetCurrentMoveSpeed, speed forced to 0"), *GetNameSafe(Enemy));
		return 0.0;
	}

	FStructOnScope Parms(Func);
	for (TFieldIterator<FProperty> It(Func); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
	{
		FNumericProperty* Num = CastField<FNumericProperty>(*It);
		if (Num && Num->IsFloatingPoint() && !It->HasAnyPropertyFlags(CPF_ReturnParm))
		{
			Num->SetFloatingPointPropertyValue(It->ContainerPtrToValuePtr<void>(Parms.GetStructMemory()), 0.0);
		}
	}

	Enemy->ProcessEvent(Func, Parms.GetStructMemory());

	for (TFieldIterator<FProperty> It(Func); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
	{
		if (!It->HasAnyPropertyFlags(CPF_ReturnParm))
		{
			continue;
		}
		FNumericProperty* Num = CastField<FNumericProperty>(*It);
		if (Num && Num->IsFloatingPoint())
		{
			return static_cast<float>(Num->GetFloatingPointPropertyValue(It->ContainerPtrToValuePtr<void>(Parms.GetStructMemory())));
		}
	}

	return 0.f;
}