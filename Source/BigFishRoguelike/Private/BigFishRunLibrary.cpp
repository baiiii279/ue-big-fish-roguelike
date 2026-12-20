#include "BigFishRunLibrary.h"
#include "ArenaWallSkin.h"
#include "BigFishRunUpgradeState.h"
#include "BigFishTargetTower.h"
#include "BigFishTowerPlacement.h"
#include "Components/StaticMeshComponent.h"
#include "Components/PrimitiveComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/ProjectileMovementComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInterface.h"
#include "Sound/SoundBase.h"
#include "TimerManager.h"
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
	struct FNumValue
	{
		FDoubleProperty* Double = nullptr;
		FFloatProperty* Float = nullptr;

		double Get(const UObject* Object) const
		{
			if (Double)
			{
				return Double->GetPropertyValue_InContainer(Object);
			}
			if (Float)
			{
				return static_cast<double>(Float->GetPropertyValue_InContainer(Object));
			}
			return 0.0;
		}

		void Set(UObject* Object, double Value) const
		{
			if (Double)
			{
				Double->SetPropertyValue_InContainer(Object, Value);
			}
			else if (Float)
			{
				Float->SetPropertyValue_InContainer(Object, static_cast<float>(Value));
			}
		}

		void Resolve(const UClass* Class, const TCHAR* Field)
		{
			Double = FindFProperty<FDoubleProperty>(Class, Field);
			Float = Double ? nullptr : FindFProperty<FFloatProperty>(Class, Field);
		}
	};

	struct FEnemyClassInfo
	{
		TWeakObjectPtr<UClass> Class;
		uint64 ResolvedFrame = MAX_uint64;
		FObjectProperty* BodyProperty = nullptr;
		FStructProperty* AnimPrevLoc = nullptr;
		FNumValue AnimBlend;
		FNumValue AnimBlendSpeed;
		FNumValue AnimWalkSpeedRef;
		FNumValue AnimIdleBobAmp;
		FNumValue AnimIdleBobFreq;
		FNumValue AnimWalkBobAmp;
		FNumValue AnimWalkBobFreq;
		FNumValue AnimSwayAngle;
		FNumValue AnimNodAngle;
		FNumValue AnimTailAngle;
		FNumValue AnimPhase;
		FNumValue PlayerStopDistance;
		FNumValue PlayerApproachBand;
		FNumValue SeparationRadius;
		FNumValue SeparationSpeed;
		FNumValue SeparationDamping;
		FNumValue ContactRadius;
		FNumValue ContactDamage;
		FNumValue ContactInterval;
		FNumValue ContactCooldown;
		UFunction* MoveSpeedFunction = nullptr;
		FNumericProperty* MoveSpeedReturn = nullptr;
	};

	void ResolveEnemyClassInfo(const UClass* Class, FEnemyClassInfo& Info)
	{
		Info.BodyProperty = FindFProperty<FObjectProperty>(Class, TEXT("BodyMesh"));
		FStructProperty* AnimPrevLocProperty = FindFProperty<FStructProperty>(Class, TEXT("AnimPrevLoc"));
		Info.AnimPrevLoc = (AnimPrevLocProperty && AnimPrevLocProperty->Struct == TBaseStructure<FVector>::Get()) ? AnimPrevLocProperty : nullptr;
		Info.AnimBlend.Resolve(Class, TEXT("AnimBlend"));
		Info.AnimBlendSpeed.Resolve(Class, TEXT("AnimBlendSpeed"));
		Info.AnimWalkSpeedRef.Resolve(Class, TEXT("AnimWalkSpeedRef"));
		Info.AnimIdleBobAmp.Resolve(Class, TEXT("AnimIdleBobAmp"));
		Info.AnimIdleBobFreq.Resolve(Class, TEXT("AnimIdleBobFreq"));
		Info.AnimWalkBobAmp.Resolve(Class, TEXT("AnimWalkBobAmp"));
		Info.AnimWalkBobFreq.Resolve(Class, TEXT("AnimWalkBobFreq"));
		Info.AnimSwayAngle.Resolve(Class, TEXT("AnimSwayAngle"));
		Info.AnimNodAngle.Resolve(Class, TEXT("AnimNodAngle"));
		Info.AnimTailAngle.Resolve(Class, TEXT("AnimTailAngle"));
		Info.AnimPhase.Resolve(Class, TEXT("AnimPhase"));
		Info.PlayerStopDistance.Resolve(Class, TEXT("PlayerStopDistance"));
		Info.PlayerApproachBand.Resolve(Class, TEXT("PlayerApproachBand"));
		Info.SeparationRadius.Resolve(Class, TEXT("SeparationRadius"));
		Info.SeparationSpeed.Resolve(Class, TEXT("SeparationSpeed"));
		Info.SeparationDamping.Resolve(Class, TEXT("SeparationDamping"));
		Info.ContactRadius.Resolve(Class, TEXT("ContactRadius"));
		Info.ContactDamage.Resolve(Class, TEXT("ContactDamage"));
		Info.ContactInterval.Resolve(Class, TEXT("ContactInterval"));
		Info.ContactCooldown.Resolve(Class, TEXT("ContactCooldown"));
		Info.MoveSpeedFunction = Class->FindFunctionByName(TEXT("GetCurrentMoveSpeed"));
		Info.MoveSpeedReturn = nullptr;
		if (Info.MoveSpeedFunction)
		{
			for (TFieldIterator<FProperty> It(Info.MoveSpeedFunction); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
			{
				if (!It->HasAnyPropertyFlags(CPF_ReturnParm))
				{
					continue;
				}
				FNumericProperty* Numeric = CastField<FNumericProperty>(*It);
				if (Numeric && Numeric->IsFloatingPoint())
				{
					Info.MoveSpeedReturn = Numeric;
				}
				break;
			}
		}
	}

	const FEnemyClassInfo* GetEnemyClassInfo(const UClass* Class)
	{
		static TMap<TWeakObjectPtr<UClass>, TUniquePtr<FEnemyClassInfo>> Infos;
		const TWeakObjectPtr<UClass> Key(const_cast<UClass*>(Class));
		FEnemyClassInfo* Info = nullptr;
		if (const TUniquePtr<FEnemyClassInfo>* Existing = Infos.Find(Key))
		{
			if ((*Existing)->Class.Get() == Class)
			{
				Info = Existing->Get();
			}
		}
		if (!Info)
		{
			TUniquePtr<FEnemyClassInfo> NewInfo = MakeUnique<FEnemyClassInfo>();
			NewInfo->Class = const_cast<UClass*>(Class);
			Info = NewInfo.Get();
			Infos.Add(Key, MoveTemp(NewInfo));
		}
		if (Info->ResolvedFrame != GFrameCounter)
		{
			ResolveEnemyClassInfo(Class, *Info);
			Info->ResolvedFrame = GFrameCounter;
		}
		return Info;
	}

	double GetEnemyMoveSpeedFast(UObject* Enemy, const FEnemyClassInfo& Info)
	{
		UFunction* Func = Info.MoveSpeedFunction;
		if (!Func)
		{
			return 0.0;
		}

		const int32 ParmsSize = Func->ParmsSize;
		if (ParmsSize > 0 && ParmsSize <= 256 && Info.MoveSpeedReturn)
		{
			alignas(16) uint8 Parms[256];
			FMemory::Memzero(Parms, ParmsSize);
			Enemy->ProcessEvent(Func, Parms);
			return static_cast<double>(Info.MoveSpeedReturn->GetFloatingPointPropertyValue(Info.MoveSpeedReturn->ContainerPtrToValuePtr<void>(Parms)));
		}

		FStructOnScope Scope(Func);
		for (TFieldIterator<FProperty> It(Func); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
		{
			FNumericProperty* Num = CastField<FNumericProperty>(*It);
			if (Num && Num->IsFloatingPoint() && !It->HasAnyPropertyFlags(CPF_ReturnParm))
			{
				Num->SetFloatingPointPropertyValue(It->ContainerPtrToValuePtr<void>(Scope.GetStructMemory()), 0.0);
			}
		}
		Enemy->ProcessEvent(Func, Scope.GetStructMemory());
		return Info.MoveSpeedReturn ? static_cast<double>(Info.MoveSpeedReturn->GetFloatingPointPropertyValue(Info.MoveSpeedReturn->ContainerPtrToValuePtr<void>(Scope.GetStructMemory()))) : 0.0;
	}

	struct FEnemyCellBucket
	{
		int32 X = 0;
		int32 Y = 0;
		TArray<int32> Members;
	};

	struct FEnemyFrameCache
	{
		TWeakObjectPtr<UWorld> World;
		uint64 Frame = 0;
		double WorldTime = -1.0;
		double CellSize = 1.0;
		TArray<TWeakObjectPtr<AActor>> Enemies;
		TArray<FVector> Positions;
		TArray<FEnemyCellBucket> Cells;
		int32 UsedCells = 0;
		TArray<int32> HashSlots;
	};

	FEnemyFrameCache& EnemyFrameCache()
	{
		static FEnemyFrameCache Cache;
		return Cache;
	}

	uint32 EnemyCellHash(int32 X, int32 Y)
	{
		uint32 Hash = static_cast<uint32>(X) * 0x9E3779B1u ^ static_cast<uint32>(Y) * 0x85EBCA77u;
		Hash ^= Hash >> 15;
		return Hash;
	}

	void BuildEnemyFrameCache(FEnemyFrameCache& Cache, UWorld* World)
	{
		Cache.World = World;
		Cache.Frame = GFrameCounter;
		Cache.WorldTime = World->GetTimeSeconds();
		Cache.Enemies.Reset();
		Cache.Positions.Reset();
		static const FName EnemyTag(TEXT("Enemy"));
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			if (It->ActorHasTag(EnemyTag))
			{
				Cache.Enemies.Add(*It);
				Cache.Positions.Add(It->GetActorLocation());
			}
		}

		const int32 Num = Cache.Enemies.Num();
		double MaxRadius = 0.0;
		for (int32 Index = 0; Index < Num; ++Index)
		{
			AActor* Actor = Cache.Enemies[Index].Get();
			if (!IsValid(Actor))
			{
				continue;
			}
			const double Radius = GetEnemyClassInfo(Actor->GetClass())->SeparationRadius.Get(Actor);
			if (Radius > MaxRadius)
			{
				MaxRadius = Radius;
			}
		}
		Cache.CellSize = FMath::Max(MaxRadius, 1.0);

		for (int32 Index = 0; Index < Cache.UsedCells; ++Index)
		{
			Cache.Cells[Index].Members.Reset();
		}
		Cache.UsedCells = 0;

		int32 SlotCount = 64;
		while (SlotCount < Num * 4)
		{
			SlotCount <<= 1;
		}
		Cache.HashSlots.Init(-1, SlotCount);
		const int32 Mask = SlotCount - 1;

		for (int32 Index = 0; Index < Num; ++Index)
		{
			AActor* Actor = Cache.Enemies[Index].Get();
			if (!IsValid(Actor))
			{
				continue;
			}
			const FVector& Position = Cache.Positions[Index];
			const int32 CellX = FMath::FloorToInt(Position.X / Cache.CellSize);
			const int32 CellY = FMath::FloorToInt(Position.Y / Cache.CellSize);
			int32 Slot = static_cast<int32>(EnemyCellHash(CellX, CellY) & Mask);
			int32 BucketIndex = -1;
			while (true)
			{
				const int32 Existing = Cache.HashSlots[Slot];
				if (Existing < 0)
				{
					BucketIndex = Cache.UsedCells++;
					if (BucketIndex >= Cache.Cells.Num())
					{
						Cache.Cells.AddDefaulted();
					}
					FEnemyCellBucket& Bucket = Cache.Cells[BucketIndex];
					Bucket.X = CellX;
					Bucket.Y = CellY;
					Bucket.Members.Reset();
					Cache.HashSlots[Slot] = BucketIndex;
					break;
				}
				FEnemyCellBucket& Bucket = Cache.Cells[Existing];
				if (Bucket.X == CellX && Bucket.Y == CellY)
				{
					BucketIndex = Existing;
					break;
				}
				Slot = (Slot + 1) & Mask;
			}
			Cache.Cells[BucketIndex].Members.Add(Index);
		}
	}

	const FEnemyCellBucket* FindEnemyCell(const FEnemyFrameCache& Cache, int32 CellX, int32 CellY)
	{
		const int32 SlotCount = Cache.HashSlots.Num();
		if (SlotCount <= 0)
		{
			return nullptr;
		}
		const int32 Mask = SlotCount - 1;
		int32 Slot = static_cast<int32>(EnemyCellHash(CellX, CellY) & Mask);
		for (int32 Probe = 0; Probe < SlotCount; ++Probe)
		{
			const int32 Existing = Cache.HashSlots[Slot];
			if (Existing < 0)
			{
				return nullptr;
			}
			const FEnemyCellBucket& Bucket = Cache.Cells[Existing];
			if (Bucket.X == CellX && Bucket.Y == CellY)
			{
				return &Bucket;
			}
			Slot = (Slot + 1) & Mask;
		}
		return nullptr;
	}

	void SetEnemyRootTransform(AActor* Enemy, const FVector& NewLocation, const FRotator* NewRotation)
	{
		USceneComponent* Root = Enemy ? Enemy->GetRootComponent() : nullptr;
		if (!Root)
		{
			return;
		}
		if (Root->GetAttachParent() != nullptr)
		{
			const FVector Delta = NewLocation - Root->GetComponentLocation();
			if (!Delta.IsNearlyZero())
			{
				Enemy->AddActorWorldOffset(Delta, false);
			}
			if (NewRotation)
			{
				Enemy->SetActorRotation(*NewRotation);
			}
			return;
		}
		Root->SetRelativeLocation_Direct(NewLocation);
		if (NewRotation)
		{
			Root->SetRelativeRotation_Direct(*NewRotation);
		}
		Root->UpdateComponentToWorld();
	}

}

namespace
{
	uint64 EnemyStagger(const AActor* Actor)
	{
		uint64 X = static_cast<uint64>(reinterpret_cast<UPTRINT>(Actor));
		X ^= X >> 21;
		X *= 0x9E3779B97F4A7C15ULL;
		X ^= X >> 31;
		return X;
	}

	FVector CoincidentPushDirection(const AActor* Self, const AActor* Other)
	{
		const UPTRINT SelfKey = reinterpret_cast<UPTRINT>(Self);
		const UPTRINT OtherKey = reinterpret_cast<UPTRINT>(Other);
		const AActor* Low = SelfKey < OtherKey ? Self : Other;
		const AActor* High = SelfKey < OtherKey ? Other : Self;
		const uint64 Hash = EnemyStagger(Low) ^ EnemyStagger(High);
		const double Angle = static_cast<double>(Hash % 360ULL) * UE_PI / 180.0;
		const FVector Direction(FMath::Cos(Angle), FMath::Sin(Angle), 0.0);
		return SelfKey < OtherKey ? Direction : -Direction;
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

	void CallEndRun(UObject* GameMode, bool bWon)
	{
		UFunction* Func = GameMode ? GameMode->FindFunction(TEXT("EndRun")) : nullptr;
		if (!Func)
		{
			return;
		}

		FStructOnScope Parms(Func);
		if (FBoolProperty* WonProperty = FindFProperty<FBoolProperty>(Func, TEXT("bWon")))
		{
			WonProperty->SetPropertyValue_InContainer(Parms.GetStructMemory(), bWon);
		}
		GameMode->ProcessEvent(Func, Parms.GetStructMemory());
	}

	bool ReadActorDouble(const UObject* Object, const TCHAR* Field, double& OutValue)
	{
		if (Object)
		{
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
		}

		return false;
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

	constexpr double HitFlashHardCap = 0.15;
	constexpr double HitFlashCooldown = 0.12;
	constexpr double HitReactDuration = 0.09;
	constexpr double HitReactGrowXY = 0.06;
	constexpr double HitReactSquashZ = 0.10;
	constexpr double HitShakeWindow = 0.08;
	constexpr double HitShakeMinInterval = 0.06;
	constexpr int32 HitSparkRecords = 64;

	struct FHitFlashState
	{
		TWeakObjectPtr<UPrimitiveComponent> Body;
		TWeakObjectPtr<UMaterialInterface> OriginalMaterial;
		FTimerHandle Timer;
		double NextAllowedTime = 0.0;
		double LastHitTime = -1000.0;
		FVector BaseScale = FVector::OneVector;
		TWeakObjectPtr<UWorld> World;
		int32 FlashId = 0;
		bool bFlashing = false;
		bool bBaseScaleSet = false;
	};

	TMap<TWeakObjectPtr<AActor>, FHitFlashState>& HitFlashStates()
	{
		static TMap<TWeakObjectPtr<AActor>, FHitFlashState> States;
		return States;
	}

	struct FHitSparkRecord
	{
		FVector Location = FVector::ZeroVector;
		TWeakObjectPtr<UWorld> World;
		double Time = -1.0;
		uint64 Serial = 0;
	};

	FHitSparkRecord GHitSparkRecords[HitSparkRecords];
	uint64 GHitSparkSerial = 0;
	int32 GFlashSerial = 0;

	struct FWorldHitFxState
	{
		double LastShakeTime = -1000.0;
	};

	TMap<TWeakObjectPtr<UWorld>, FWorldHitFxState>& WorldHitFxStates()
	{
		static TMap<TWeakObjectPtr<UWorld>, FWorldHitFxState> States;
		return States;
	}

	void SweepWorldHitFxStates()
	{
		for (auto It = WorldHitFxStates().CreateIterator(); It; ++It)
		{
			if (!It.Key().IsValid())
			{
				It.RemoveCurrent();
			}
		}
	}

	void LogFlashEvent(UWorld* World, const FString& Message)
	{
		if (!World)
		{
			return;
		}
		static TMap<TWeakObjectPtr<UWorld>, int32> Counts;
		int32& Count = Counts.FindOrAdd(World);
		if (Count >= 24)
		{
			return;
		}
		++Count;
		UE_LOG(LogTemp, Display, TEXT("HITFX %s"), *Message);
	}

	UPrimitiveComponent* FindEnemyHitBody(AActor* Enemy)
	{
		if (!IsValid(Enemy))
		{
			return nullptr;
		}

		FObjectProperty* BodyProperty = FindFProperty<FObjectProperty>(Enemy->GetClass(), TEXT("BodyMesh"));
		if (BodyProperty)
		{
			UPrimitiveComponent* Body = Cast<UPrimitiveComponent>(BodyProperty->GetObjectPropertyValue_InContainer(Enemy));
			if (IsValid(Body))
			{
				return Body;
			}
		}

		return Enemy->FindComponentByClass<UStaticMeshComponent>();
	}

	void RestoreHitFlash(AActor* Enemy, FHitFlashState& State, double Now, bool bHasTime)
	{
		if (State.bFlashing)
		{
			if (UPrimitiveComponent* Body = State.Body.Get())
			{
				if (UMaterialInterface* Original = State.OriginalMaterial.Get())
				{
					Body->SetMaterial(0, Original);
				}
			}
			State.bFlashing = false;
			if (bHasTime)
			{
				State.NextAllowedTime = Now + HitFlashCooldown;
			}
			LogFlashEvent(State.World.Get(), FString::Printf(TEXT("flash end id=%d"), State.FlashId));
		}

		if (UWorld* World = Enemy ? Enemy->GetWorld() : nullptr)
		{
			World->GetTimerManager().ClearTimer(State.Timer);
		}
	}

	void PushHitSpark(UWorld* World, const FVector& Location, double Time)
	{
		if (!World)
		{
			return;
		}
		++GHitSparkSerial;
		FHitSparkRecord& Record = GHitSparkRecords[GHitSparkSerial % HitSparkRecords];
		Record.Location = Location;
		Record.World = World;
		Record.Time = Time;
		Record.Serial = GHitSparkSerial;
	}

	void SweepDestroyedHitFlash()
	{
		for (auto It = HitFlashStates().CreateIterator(); It; ++It)
		{
			if (It.Key().IsValid() && IsValid(It.Key().Get()))
			{
				continue;
			}
			const bool bWasFlashing = It.Value().bFlashing;
			UWorld* DeadWorld = It.Value().World.Get();
			It.Value().bFlashing = false;
			It.RemoveCurrent();
			if (bWasFlashing)
			{
				UBigFishRunLibrary::LogHitFxOnce(DeadWorld, TEXT("death cleanup active=1"));
			}
		}
	}

	USoundBase* CachedEnemyHitSound(int32 Slot, const TCHAR* Path)
	{
		static TWeakObjectPtr<USoundBase> Cache[8];
		if (!Cache[Slot].IsValid())
		{
			Cache[Slot] = LoadObject<USoundBase>(nullptr, Path);
		}
		return Cache[Slot].Get();
	}

	void TickEnemyAnim(AActor* Enemy, const FEnemyClassInfo& Info, double DeltaSeconds)
	{
		if (!IsValid(Enemy))
		{
			return;
		}

		const uint64 AnimPhase = EnemyStagger(Enemy) + GFrameCounter;
		if ((AnimPhase % 2ULL) != 0ULL)
		{
			return;
		}
		DeltaSeconds *= 2.0;

		USceneComponent* Body = Info.BodyProperty ? Cast<USceneComponent>(Info.BodyProperty->GetObjectPropertyValue_InContainer(Enemy)) : nullptr;
		if (!IsValid(Body))
		{
			return;
		}

		const FVector CurrentLocation = Enemy->GetActorLocation();
		FVector PreviousLocation = FVector::ZeroVector;
		if (Info.AnimPrevLoc)
		{
			PreviousLocation = *Info.AnimPrevLoc->ContainerPtrToValuePtr<FVector>(Enemy);
		}
		const double Speed = FVector::Dist(CurrentLocation, PreviousLocation);
		if (Info.AnimPrevLoc)
		{
			*Info.AnimPrevLoc->ContainerPtrToValuePtr<FVector>(Enemy) = CurrentLocation;
		}

		double Blend = Info.AnimBlend.Get(Enemy);
		const double BlendSpeed = Info.AnimBlendSpeed.Get(Enemy);
		const double WalkSpeedRef = Info.AnimWalkSpeedRef.Get(Enemy);
		const double IdleBobAmp = Info.AnimIdleBobAmp.Get(Enemy);
		const double IdleBobFreq = Info.AnimIdleBobFreq.Get(Enemy);
		const double WalkBobAmp = Info.AnimWalkBobAmp.Get(Enemy);
		const double WalkBobFreq = Info.AnimWalkBobFreq.Get(Enemy);
		const double SwayAngle = Info.AnimSwayAngle.Get(Enemy);
		const double NodAngle = Info.AnimNodAngle.Get(Enemy);
		const double TailAngle = Info.AnimTailAngle.Get(Enemy);
		double Phase = Info.AnimPhase.Get(Enemy);

		const double AnimSpeed = Speed / FMath::Max(DeltaSeconds, 0.0001);
		const double TargetBlend = AnimSpeed > WalkSpeedRef ? 1.0 : 0.0;
		Blend = FMath::FInterpTo(Blend, TargetBlend, DeltaSeconds, BlendSpeed);
		Info.AnimBlend.Set(Enemy, Blend);

		const double Wobble = 1.0 - Blend;
		const double Frequency = IdleBobFreq + (WalkBobFreq - IdleBobFreq) * Blend;
		Phase += DeltaSeconds * Frequency * 6.283185;
		Info.AnimPhase.Set(Enemy, Phase);

		const double SinPhase = FMath::Sin(Phase);
		const double AbsSin = FMath::Abs(SinPhase);
		const double Bob = IdleBobAmp * SinPhase * Wobble + WalkBobAmp * AbsSin * Blend;
		const double Roll = SwayAngle * SinPhase * (0.4 * Wobble + Blend);
		const double Pitch = NodAngle * SinPhase * (0.25 * Wobble + Blend);
		const double Yaw = TailAngle * SinPhase * (0.5 * Wobble + Blend);

		Body->SetRelativeLocation_Direct(FVector(0.0, 0.0, Bob));
		Body->SetRelativeRotation_Direct(FRotator(Pitch, Yaw, Roll));
		if (const FHitFlashState* HitState = HitFlashStates().Find(Enemy))
		{
			const UWorld* World = Enemy->GetWorld();
			const double Now = World ? World->GetTimeSeconds() : 0.0;
			const double Age = Now - HitState->LastHitTime;
			if (Age >= 0.0 && Age < HitReactDuration)
			{
				const double Alpha = 1.0 - Age / HitReactDuration;
				const double Grow = HitReactGrowXY * Alpha;
				const double Squash = HitReactSquashZ * Alpha;
				Body->SetRelativeScale3D_Direct(HitState->BaseScale * FVector(1.0 + Grow, 1.0 + Grow, 1.0 - Squash));
			}
			else
			{
				Body->SetRelativeScale3D_Direct(HitState->BaseScale);
			}
		}
		Body->UpdateComponentToWorld();
	}
}

void UBigFishRunLibrary::TickEnemy(AActor* Enemy, double DeltaSeconds)
{
	if (!IsValid(Enemy) || DeltaSeconds <= 0.0)
	{
		return;
	}
	if (!HitFlashStates().IsEmpty())
	{
		SweepDestroyedHitFlash();
	}

	const FEnemyClassInfo* Info = GetEnemyClassInfo(Enemy->GetClass());

	{
		UPrimitiveComponent* Body = Info->BodyProperty ? Cast<UPrimitiveComponent>(Info->BodyProperty->GetObjectPropertyValue_InContainer(Enemy)) : nullptr;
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

	if (IsCombatBlocked(Enemy))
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

	const double StopDistance = Info->PlayerStopDistance.Get(Enemy);
	const double ApproachBand = Info->PlayerApproachBand.Get(Enemy);
	const bool bMoving = FlatDistance > StopDistance + ApproachBand;
	const double Speed = bMoving ? GetEnemyMoveSpeedFast(Enemy, *Info) : 0.0;
	FVector FrameOffset = (bMoving && FlatDistance > KINDA_SMALL_NUMBER) ? Direction * (Speed * DeltaSeconds) : FVector::ZeroVector;

	if (FlatDistance > KINDA_SMALL_NUMBER)
	{
		const double Yaw = Direction.Rotation().Yaw - 90.0;
		const double CurrentYaw = Enemy->GetActorRotation().Yaw;
		if (FMath::Abs(FRotator::NormalizeAxis(Yaw - CurrentYaw)) > 0.5)
		{
			const FRotator NewRotation(0.0, Yaw, 0.0);
			SetEnemyRootTransform(Enemy, SelfLocation, &NewRotation);
		}
	}

	const double SeparationRadius = Info->SeparationRadius.Get(Enemy);
	const double SeparationSpeed = Info->SeparationSpeed.Get(Enemy);
	const double SeparationDamping = Info->SeparationDamping.Get(Enemy);
	FEnemyFrameCache* SpacingCache = nullptr;
	if (SeparationRadius > 0.0 && SeparationSpeed > 0.0 && SeparationDamping > 0.0)
	{
		FEnemyFrameCache& Cache = EnemyFrameCache();
		if (Cache.World.Get() != World || Cache.Frame != GFrameCounter || Cache.WorldTime != World->GetTimeSeconds())
		{
			BuildEnemyFrameCache(Cache, World);
		}

		if (Cache.Enemies.Num() > 1)
		{
			FVector Push = FVector::ZeroVector;
			FVector Spacing = FVector::ZeroVector;
			bool bApproachBlocked = false;
			AActor* CoincidentOther = nullptr;
			const double RadiusSq = SeparationRadius * SeparationRadius;
			const double InvRadius = 1.0 / SeparationRadius;
			const double MinSpacing = SeparationRadius * 0.95;
			const double SelfPlayerDistSq = FlatDistance * FlatDistance;
			const int32 SelfCellX = FMath::FloorToInt(SelfLocation.X / Cache.CellSize);
			const int32 SelfCellY = FMath::FloorToInt(SelfLocation.Y / Cache.CellSize);
			for (int32 OffsetX = -1; OffsetX <= 1; ++OffsetX)
			{
				for (int32 OffsetY = -1; OffsetY <= 1; ++OffsetY)
				{
					const FEnemyCellBucket* Bucket = FindEnemyCell(Cache, SelfCellX + OffsetX, SelfCellY + OffsetY);
					if (!Bucket)
					{
						continue;
					}
					for (const int32 OtherIndex : Bucket->Members)
					{
						AActor* Other = Cache.Enemies[OtherIndex].Get();
						if (!IsValid(Other) || Other == Enemy)
						{
							continue;
						}

						FVector Delta(SelfLocation.X - Cache.Positions[OtherIndex].X, SelfLocation.Y - Cache.Positions[OtherIndex].Y, 0.0);
						const double DistanceSq = Delta.SizeSquared();
						if (DistanceSq >= RadiusSq)
						{
							continue;
						}

						const double Distance = FMath::Sqrt(DistanceSq);
						FVector PushDirection;
						if (Distance > KINDA_SMALL_NUMBER)
						{
							PushDirection = Delta / Distance;
						}
						else
						{
							PushDirection = CoincidentPushDirection(Enemy, Other);
							if (!CoincidentOther)
							{
								CoincidentOther = Other;
							}
						}
						Push += PushDirection * (1.0 - Distance * InvRadius);
						if (Distance < MinSpacing)
						{
							Spacing += PushDirection * (MinSpacing - Distance);
						}
						if (bMoving && !bApproachBlocked)
						{
							const FVector& OtherPosition = Cache.Positions[OtherIndex];
							const double OtherPlayerX = PlayerLocation.X - OtherPosition.X;
							const double OtherPlayerY = PlayerLocation.Y - OtherPosition.Y;
							const double ToOtherX = OtherPosition.X - SelfLocation.X;
							const double ToOtherY = OtherPosition.Y - SelfLocation.Y;
							if (OtherPlayerX * OtherPlayerX + OtherPlayerY * OtherPlayerY < SelfPlayerDistSq
								&& ToOtherX * Direction.X + ToOtherY * Direction.Y > 0.0)
							{
								bApproachBlocked = true;
							}
						}
					}
				}
			}

			if (bApproachBlocked)
			{
				FrameOffset = FVector::ZeroVector;
			}
			FrameOffset += Spacing;
			double PushLength = Push.Size();
			if (PushLength <= KINDA_SMALL_NUMBER && CoincidentOther)
			{
				Push = CoincidentPushDirection(Enemy, CoincidentOther);
				PushLength = 1.0;
			}
			if (PushLength > KINDA_SMALL_NUMBER)
			{
				if (PushLength > 1.0)
				{
					Push /= PushLength;
				}
				FrameOffset += Push * (SeparationSpeed * FMath::Min(SeparationDamping, 1.0) * DeltaSeconds);
			}
			SpacingCache = &Cache;
		}
	}

	if (!FrameOffset.IsNearlyZero())
	{
		SetEnemyRootTransform(Enemy, Enemy->GetActorLocation() + FrameOffset, nullptr);
	}

	const double ContactRadius = Info->ContactRadius.Get(Enemy);
	const double ContactDamage = Info->ContactDamage.Get(Enemy);
	const double ContactInterval = Info->ContactInterval.Get(Enemy);
	double ContactCooldown = Info->ContactCooldown.Get(Enemy);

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
			SetEnemyRootTransform(Enemy, Clamped, nullptr);
		}
	}

	if (SpacingCache && SpacingCache->Enemies.Num() > 1)
	{
		const double MinSpacing = SeparationRadius * 0.95;
		const double MinSpacingSq = MinSpacing * MinSpacing;
		const FVector StartLocation = Enemy->GetActorLocation();
		FVector NewLocation = StartLocation;
		for (int32 Iteration = 0; Iteration < 5; ++Iteration)
		{
			bool bCorrected = false;
			const int32 CellX = FMath::FloorToInt(NewLocation.X / SpacingCache->CellSize);
			const int32 CellY = FMath::FloorToInt(NewLocation.Y / SpacingCache->CellSize);
			for (int32 OffsetX = -2; OffsetX <= 2; ++OffsetX)
			{
				for (int32 OffsetY = -2; OffsetY <= 2; ++OffsetY)
				{
					const FEnemyCellBucket* Bucket = FindEnemyCell(*SpacingCache, CellX + OffsetX, CellY + OffsetY);
					if (!Bucket)
					{
						continue;
					}
					for (const int32 OtherIndex : Bucket->Members)
					{
						AActor* Other = SpacingCache->Enemies[OtherIndex].Get();
						if (!IsValid(Other) || Other == Enemy)
						{
							continue;
						}
						const FVector OtherLocation = Other->GetActorLocation();
						FVector Delta(NewLocation.X - OtherLocation.X, NewLocation.Y - OtherLocation.Y, 0.0);
						const double DistanceSq = Delta.SizeSquared();
						if (DistanceSq >= MinSpacingSq)
						{
							continue;
						}
						const double Distance = FMath::Sqrt(DistanceSq);
						FVector PushDirection;
						if (Distance > KINDA_SMALL_NUMBER)
						{
							PushDirection = Delta / Distance;
						}
						else
						{
							PushDirection = CoincidentPushDirection(Enemy, Other);
						}
						NewLocation += PushDirection * (MinSpacing - Distance);
						bCorrected = true;
					}
				}
			}
			if (!bCorrected)
			{
				break;
			}
		}
		if (!NewLocation.Equals(StartLocation))
		{
			SetEnemyRootTransform(Enemy, NewLocation, nullptr);
		}
	}

	if (FlatDistance <= ContactRadius)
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
		Info->ContactCooldown.Set(Enemy, ContactCooldown);
	}

	const double EnemyLimit = AArenaWallSkin::HalfExtent - 50.0;
	const FVector FinalLocation = Enemy->GetActorLocation();
	const FVector Bounded(
		FMath::Clamp(FinalLocation.X, -EnemyLimit, EnemyLimit),
		FMath::Clamp(FinalLocation.Y, -EnemyLimit, EnemyLimit),
		FinalLocation.Z);
	if (!Bounded.Equals(FinalLocation))
	{
		SetEnemyRootTransform(Enemy, Bounded, nullptr);
	}

	TickEnemyAnim(Enemy, *Info, DeltaSeconds);
}

int32 UBigFishRunLibrary::EnforceProjectileBounds(UObject* WorldContextObject, double DeltaSeconds)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	if (!World)
	{
		return 0;
	}
	const double Limit = AArenaWallSkin::HalfExtent - 40.0;
	const double Step = FMath::Max(0.0, DeltaSeconds);
	int32 ClampedCount = 0;
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		AActor* Actor = *It;
		if (!IsValid(Actor) || Actor->GetClass()->GetName() != TEXT("BP_OpeningProjectile_C"))
		{
			continue;
		}
		UProjectileMovementComponent* Movement = Actor->FindComponentByClass<UProjectileMovementComponent>();
		const FVector Location = Actor->GetActorLocation();
		const FVector Velocity = Movement ? Movement->Velocity : FVector::ZeroVector;
		const FVector Next = Location + Velocity * Step;
		if (FMath::Abs(Next.X) > Limit || FMath::Abs(Next.Y) > Limit)
		{
			const FVector Clamped(FMath::Clamp(Next.X, -Limit, Limit), FMath::Clamp(Next.Y, -Limit, Limit), Location.Z);
			Actor->SetActorLocation(Clamped, false, nullptr, ETeleportType::TeleportPhysics);
			if (Movement)
			{
				Movement->StopMovementImmediately();
			}
			++ClampedCount;
		}
	}
	return ClampedCount;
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

bool UBigFishRunLibrary::IsCombatBlocked(UObject* WorldContextObject)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode)
	{
		return true;
	}

	bool bRunActive = false;
	bool bManualPaused = false;
	bool bLevelUpOpen = false;
	bool bRunEnded = false;
	int32 GateMode = 0;
	ReadActorBool(GameMode, TEXT("bRunActive"), bRunActive);
	ReadActorBool(GameMode, TEXT("bManualPaused"), bManualPaused);
	ReadActorBool(GameMode, TEXT("bLevelUpOpen"), bLevelUpOpen);
	ReadActorBool(GameMode, TEXT("bRunEnded"), bRunEnded);
	ReadActorInt(GameMode, TEXT("GateMode"), GateMode);
	return !bRunActive || bManualPaused || bLevelUpOpen || bRunEnded || GateMode != 0;
}

bool UBigFishRunLibrary::TickTowerTimeline(UObject* WorldContextObject)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	if (!World || !World->IsGameWorld())
	{
		return false;
	}

	AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>();
	if (!GameMode || !State)
	{
		return false;
	}

	if (IsCombatBlocked(World))
	{
		return false;
	}

	const FObjectPropertyBase* ConfigClassProperty = FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("GameConfigClass"));
	const UClass* ConfigClass = ConfigClassProperty ? Cast<UClass>(ConfigClassProperty->GetObjectPropertyValue_InContainer(GameMode)) : nullptr;
	const UObject* ConfigCDO = ConfigClass ? ConfigClass->GetDefaultObject() : nullptr;
	double Elapsed = 0.0;
	double FinalBossSpawnTime = 0.0;
	if (!ConfigCDO
		|| !ReadActorDouble(GameMode, TEXT("Elapsed"), Elapsed)
		|| !ReadActorDouble(ConfigCDO, TEXT("FinalBossSpawnTime"), FinalBossSpawnTime))
	{
		return false;
	}

	if (Elapsed >= FinalBossSpawnTime)
	{
		if (State->bTowersCleared)
		{
			return false;
		}
		TArray<ABigFishTargetTower*> Towers;
		for (TActorIterator<ABigFishTargetTower> It(World); It; ++It)
		{
			ABigFishTargetTower* Tower = *It;
			if (IsValid(Tower) && !Tower->IsActorBeingDestroyed() && !Tower->bDefeated)
			{
				Towers.Add(Tower);
			}
		}
		for (ABigFishTargetTower* Tower : Towers)
		{
			if (IsValid(Tower) && !Tower->bDefeated)
			{
				Tower->ClearWithoutReward();
			}
		}
		State->bTowersCleared = true;
		return true;
	}

	double TowerFirstSpawnTime = 0.0;
	double TowerSpawnInterval = 0.0;
	double TowerMaxHealth = 0.0;
	double TowerHitRadius = 0.0;
	double TowerPlayerMinDistance = 0.0;
	double TowerEdgeMargin = 0.0;
	double TowerSpacingMin = 0.0;
	int32 TowerCount = 0;
	int32 TowerRandomSeed = 0;
	if (!ReadActorDouble(ConfigCDO, TEXT("TowerFirstSpawnTime"), TowerFirstSpawnTime)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerSpawnInterval"), TowerSpawnInterval)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerMaxHealth"), TowerMaxHealth)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerHitRadius"), TowerHitRadius)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerPlayerMinDistance"), TowerPlayerMinDistance)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerEdgeMargin"), TowerEdgeMargin)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerSpacingMin"), TowerSpacingMin)
		|| !ReadActorInt(ConfigCDO, TEXT("TowerCount"), TowerCount))
	{
		return false;
	}
	if (TowerCount <= 0 || TowerMaxHealth <= 0.0 || TowerHitRadius <= 0.0
		|| TowerSpawnInterval < 0.0 || Elapsed < TowerFirstSpawnTime
		|| State->TowerSpawned >= TowerCount)
	{
		return false;
	}

	ReadActorInt(ConfigCDO, TEXT("TowerRandomSeed"), TowerRandomSeed);
	UClass* TowerClass = nullptr;
	if (const FClassProperty* TowerClassProperty = FindFProperty<FClassProperty>(GameMode->GetClass(), TEXT("TowerClass")))
	{
		TowerClass = Cast<UClass>(TowerClassProperty->GetObjectPropertyValue_InContainer(GameMode));
	}
	if (!TowerClass)
	{
		const FObjectPropertyBase* TowerTemplateProperty = FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("TowerClassTemplate"));
		const ABigFishTargetTower* TowerTemplate = TowerTemplateProperty ? Cast<ABigFishTargetTower>(TowerTemplateProperty->GetObjectPropertyValue_InContainer(GameMode)) : nullptr;
		TowerClass = TowerTemplate ? TowerTemplate->GetClass() : nullptr;
	}
	if (!TowerClass || !TowerClass->IsChildOf(ABigFishTargetTower::StaticClass()))
	{
		return false;
	}

	APawn* Pawn = UGameplayStatics::GetPlayerPawn(World, 0);
	if (!Pawn)
	{
		return false;
	}

	if (State->TowerRunSeed == 0)
	{
		State->TowerRunSeed = TowerRandomSeed != 0 ? TowerRandomSeed : (FMath::Rand() | 1);
	}

	TArray<BigFishTowerPlacement::FPoint> ExistingPositions;
	for (TActorIterator<ABigFishTargetTower> It(World); It; ++It)
	{
		const ABigFishTargetTower* Tower = *It;
		if (IsValid(Tower) && !Tower->IsActorBeingDestroyed() && !Tower->bDefeated)
		{
			const FVector TowerLocation = Tower->GetActorLocation();
			BigFishTowerPlacement::FPoint Position;
			Position.X = static_cast<double>(TowerLocation.X);
			Position.Y = static_cast<double>(TowerLocation.Y);
			ExistingPositions.Add(Position);
		}
	}

	bool bSpawnedAny = false;
	const FVector PlayerLocation = Pawn->GetActorLocation();
	while (State->TowerSpawned < TowerCount)
	{
		const double NextSpawnTime = TowerFirstSpawnTime + State->TowerSpawned * TowerSpawnInterval;
		if (Elapsed < NextSpawnTime)
		{
			break;
		}

		BigFishTowerPlacement::FPoint Position;
		if (!BigFishTowerPlacement::FindLocation(
				State->TowerRunSeed,
				State->TowerSpawned,
				static_cast<double>(PlayerLocation.X),
				static_cast<double>(PlayerLocation.Y),
				ExistingPositions.GetData(),
				ExistingPositions.Num(),
				static_cast<double>(AArenaWallSkin::HalfExtent),
				FMath::Max(0.0, TowerEdgeMargin),
				FMath::Max(0.0, TowerPlayerMinDistance),
				FMath::Max(0.0, TowerSpacingMin),
				Position))
		{
			break;
		}

		const FTransform Transform(FRotator::ZeroRotator, FVector(Position.X, Position.Y, static_cast<double>(PlayerLocation.Z)));
		ABigFishTargetTower* Tower = World->SpawnActorDeferred<ABigFishTargetTower>(TowerClass, Transform, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
		if (!Tower)
		{
			break;
		}
		Tower->TowerIndex = State->TowerSpawned;
		UGameplayStatics::FinishSpawningActor(Tower, Transform);
		if (!IsValid(Tower))
		{
			break;
		}
		Tower->InitializeTower(TowerMaxHealth, static_cast<float>(TowerHitRadius));
		ExistingPositions.Add(Position);
		State->TowerSpawned += 1;
		bSpawnedAny = true;
	}
	return bSpawnedAny;
}

FText UBigFishRunLibrary::FormatTowerProgress(int32 Defeated, int32 Total)
{
	const int32 SafeTotal = FMath::Max(0, Total);
	const int32 SafeDefeated = FMath::Clamp(Defeated, 0, SafeTotal);
	return FText::FromString(FString::Printf(TEXT("塔 %d/%d"), SafeDefeated, SafeTotal));
}

void UBigFishRunLibrary::TickRunTimeline(UObject* WorldContextObject)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode)
	{
		return;
	}

	bool bRunEnded = false;
	int32 GateMode = 0;
	double Elapsed = 0.0;
	ReadActorBool(GameMode, TEXT("bRunEnded"), bRunEnded);
	ReadActorInt(GameMode, TEXT("GateMode"), GateMode);
	ReadActorDouble(GameMode, TEXT("Elapsed"), Elapsed);
	if (bRunEnded || GateMode != 0)
	{
		return;
	}

	const FObjectPropertyBase* ConfigClassProperty = FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("GameConfigClass"));
	const UClass* ConfigClass = ConfigClassProperty ? Cast<UClass>(ConfigClassProperty->GetObjectPropertyValue_InContainer(GameMode)) : nullptr;
	const UObject* ConfigCDO = ConfigClass ? ConfigClass->GetDefaultObject() : nullptr;
	double FinalBossSpawnTime = 0.0;
	double BossCountdownSeconds = 0.0;
	if (!ReadActorDouble(ConfigCDO, TEXT("FinalBossSpawnTime"), FinalBossSpawnTime)
		|| !ReadActorDouble(ConfigCDO, TEXT("BossCountdownSeconds"), BossCountdownSeconds))
	{
		return;
	}

	if (IsBossCountdownExpired(Elapsed, FinalBossSpawnTime, BossCountdownSeconds))
	{
		CallEndRun(GameMode, false);
	}
}

bool UBigFishRunLibrary::IsPauseToggleKey(const FKey& Key)
{
	return Key == EKeys::Escape || Key == EKeys::P;
}

void UBigFishRunLibrary::ApplyEnemyBodyAnim(AActor* Enemy, FVector RelativeLocation, FRotator RelativeRotation)
{
	if (!IsValid(Enemy))
	{
		return;
	}

	const FEnemyClassInfo* Info = GetEnemyClassInfo(Enemy->GetClass());
	USceneComponent* Body = Info->BodyProperty ? Cast<USceneComponent>(Info->BodyProperty->GetObjectPropertyValue_InContainer(Enemy)) : nullptr;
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

double UBigFishRunLibrary::GetBossCountdown(double Elapsed, double FinalBossSpawnTime, double BossCountdownSeconds)
{
	if (Elapsed < FinalBossSpawnTime)
	{
		return -1.0;
	}

	return FMath::Max(0.0, FinalBossSpawnTime + FMath::Max(BossCountdownSeconds, 0.0) - Elapsed);
}

bool UBigFishRunLibrary::IsBossCountdownExpired(double Elapsed, double FinalBossSpawnTime, double BossCountdownSeconds)
{
	return Elapsed >= FinalBossSpawnTime + FMath::Max(BossCountdownSeconds, 0.0);
}

FString UBigFishRunLibrary::FormatRunTime(double Seconds)
{
	const int32 Whole = FMath::Max(0, FMath::FloorToInt(Seconds));
	return FString::Printf(TEXT("%02d:%02d"), Whole / 60, Whole % 60);
}

FString UBigFishRunLibrary::FormatBossCountdown(double RemainingSeconds)
{
	if (RemainingSeconds < 0.0)
	{
		return FString();
	}

	const int32 Whole = FMath::Max(0, FMath::FloorToInt(RemainingSeconds));
	return FString::Printf(TEXT("Boss %02d:%02d"), Whole / 60, Whole % 60);
}

double UBigFishRunLibrary::GetEnemyMoveSpeed(UObject* Enemy)
{
	if (!IsValid(Enemy))
	{
		return 0.0;
	}

	const FEnemyClassInfo* Info = GetEnemyClassInfo(Enemy->GetClass());
	if (!Info->MoveSpeedFunction)
	{
		UE_LOG(LogTemp, Error, TEXT("%s has no GetCurrentMoveSpeed, speed forced to 0"), *GetNameSafe(Enemy));
		return 0.0;
	}

	return GetEnemyMoveSpeedFast(Enemy, *Info);
}

void UBigFishRunLibrary::BeginEnemyHitFlash(AActor* Enemy)
{
	if (!IsValid(Enemy))
	{
		return;
	}

	UWorld* World = Enemy->GetWorld();
	if (!World)
	{
		return;
	}

	const double Now = World->GetTimeSeconds();
	SweepDestroyedHitFlash();
	FHitFlashState& State = HitFlashStates().FindOrAdd(Enemy);

	State.LastHitTime = Now;
	if (!State.bBaseScaleSet)
	{
		if (UPrimitiveComponent* Body = FindEnemyHitBody(Enemy))
		{
			State.BaseScale = Body->GetRelativeScale3D();
			State.bBaseScaleSet = true;
		}
	}
	SweepWorldHitFxStates();
	FWorldHitFxState& FxState = WorldHitFxStates().FindOrAdd(World);
	if (Now - FxState.LastShakeTime >= HitShakeMinInterval)
	{
		FxState.LastShakeTime = Now;
	}
	PushHitSpark(World, Enemy->GetActorLocation() + FVector(0.0, 0.0, 60.0), Now);
	if (State.bFlashing || Now < State.NextAllowedTime)
	{
		return;
	}

	UPrimitiveComponent* Body = FindEnemyHitBody(Enemy);
	if (!Body)
	{
		return;
	}
	UMaterialInterface* Original = Body->GetMaterial(0);
	UMaterialInterface* Flash = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Game/Art/M_HitFlash.M_HitFlash"));
	if (!Original || !Flash)
	{
		return;
	}

	AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	const FObjectPropertyBase* ConfigClassProperty = GameMode ? FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("GameConfigClass")) : nullptr;
	const UClass* ConfigClass = ConfigClassProperty ? Cast<UClass>(ConfigClassProperty->GetObjectPropertyValue_InContainer(GameMode)) : nullptr;
	const UObject* ConfigCDO = ConfigClass ? ConfigClass->GetDefaultObject() : nullptr;
	double FlashTime = 0.0;
	ReadActorDouble(ConfigCDO, TEXT("HitFlashTime"), FlashTime);
	const double Duration = FMath::Clamp(FlashTime, 0.0, HitFlashHardCap);
	if (Duration <= 0.0)
	{
		return;
	}

	State.Body = Body;
	State.OriginalMaterial = Original;
	State.World = World;
	State.bFlashing = true;
	State.FlashId = ++GFlashSerial;
	Body->SetMaterial(0, Flash);
	LogFlashEvent(World, FString::Printf(TEXT("flash begin id=%d duration=%.3f"), State.FlashId, Duration));
	TWeakObjectPtr<AActor> WeakEnemy(Enemy);
	World->GetTimerManager().SetTimer(State.Timer, FTimerDelegate::CreateWeakLambda(Enemy, [WeakEnemy]()
	{
		UBigFishRunLibrary::EndEnemyHitFlash(WeakEnemy.Get());
	}), Duration, false);
}

void UBigFishRunLibrary::EndEnemyHitFlash(AActor* Enemy)
{
	if (!Enemy)
	{
		return;
	}

	FHitFlashState* State = HitFlashStates().Find(Enemy);
	if (!State)
	{
		return;
	}

	UWorld* World = Enemy->GetWorld();
	RestoreHitFlash(Enemy, *State, World ? World->GetTimeSeconds() : 0.0, World != nullptr);
}

void UBigFishRunLibrary::PlayEnemyHitSound(AActor* Enemy)
{
	if (!IsValid(Enemy))
	{
		return;
	}

	UWorld* World = Enemy->GetWorld();
	if (!World)
	{
		return;
	}

	static int32 NextVariant = 0;
	static const TCHAR* VariantPaths[3] = {
		TEXT("/Game/Game/Audio/SFX/S_SFX_Hit.S_SFX_Hit"),
		TEXT("/Game/Game/Audio/SFX/S_SFX_HitB.S_SFX_HitB"),
		TEXT("/Game/Game/Audio/SFX/S_SFX_HitC.S_SFX_HitC")
	};

	int32 Kind = 0;
	ReadActorInt(Enemy, TEXT("EnemyKind"), Kind);
	if (Kind >= 4)
	{
		if (USoundBase* Sound = CachedEnemyHitSound(3, TEXT("/Game/Game/Audio/SFX/S_SFX_BossHit.S_SFX_BossHit")))
		{
			UGameplayStatics::PlaySound2D(World, Sound);
		}
		LogHitFxOnce(World, TEXT("sound kind=boss"));
		return;
	}

	const int32 Variant = NextVariant % 3;
	NextVariant = Variant + 1;
	if (USoundBase* Sound = CachedEnemyHitSound(Variant, VariantPaths[Variant]))
	{
		UGameplayStatics::PlaySound2D(World, Sound, 1.0f, FMath::FRandRange(0.97f, 1.03f));
	}
	LogHitFxOnce(World, *FString::Printf(TEXT("sound variant=%d"), Variant));
}

double UBigFishRunLibrary::GetEnemyHitShake(UObject* WorldContextObject)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	if (!World)
	{
		return 0.0;
	}

	const FWorldHitFxState* FxState = WorldHitFxStates().Find(World);
	if (!FxState)
	{
		return 0.0;
	}
	const double Age = World->GetTimeSeconds() - FxState->LastShakeTime;
	if (Age < 0.0 || Age >= HitShakeWindow)
	{
		return 0.0;
	}

	return 1.0 - Age / HitShakeWindow;
}

bool UBigFishRunLibrary::NextEnemyHitSpark(UWorld* World, uint64 InSerial, FVector& OutLocation, double& OutTime, uint64& OutSerial)
{
	if (!World || InSerial >= GHitSparkSerial)
	{
		return false;
	}

	uint64 Candidate = InSerial + 1;
	if (GHitSparkSerial - Candidate >= HitSparkRecords)
	{
		Candidate = GHitSparkSerial - HitSparkRecords + 1;
	}
	while (Candidate <= GHitSparkSerial)
	{
		const FHitSparkRecord& Record = GHitSparkRecords[Candidate % HitSparkRecords];
		if (Record.Serial != Candidate)
		{
			OutSerial = GHitSparkSerial;
			return false;
		}
		if (Record.World.Get() == World)
		{
			OutLocation = Record.Location;
			OutTime = Record.Time;
			OutSerial = Candidate;
			return true;
		}
		++Candidate;
	}

	OutSerial = GHitSparkSerial;
	return false;
}

uint64 UBigFishRunLibrary::GetEnemyHitSparkSerial()
{
	return GHitSparkSerial;
}

void UBigFishRunLibrary::LogHitFxOnce(UWorld* World, const TCHAR* Key)
{
	if (!World || !Key)
	{
		return;
	}
	static TMap<TWeakObjectPtr<UWorld>, TSet<FString>> Logged;
	TSet<FString>& Keys = Logged.FindOrAdd(World);
	if (Keys.Contains(Key))
	{
		return;
	}
	Keys.Add(Key);
	UE_LOG(LogTemp, Display, TEXT("HITFX %s"), Key);
}
