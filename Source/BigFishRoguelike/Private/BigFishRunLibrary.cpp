#include "BigFishRunLibrary.h"
#include "EnemyAttackPose.h"
#include "BigFishActorPool.h"
#include "BigFishEnemyProjectile.h"
#include "BigFishBodyMotionComponent.h"
#include "Engine/StaticMesh.h"
#include "BigFishGptSkillWarning.h"
#include "BigFishHealthPotion.h"
#include "BigFishLaserBeam.h"
#include "BigFishWeaponLibrary.h"
#include "ActiveSound.h"
#include "ArenaWallSkin.h"
#include "AudioDevice.h"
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
#include "GameFramework/PlayerController.h"
#include "GameFramework/ProjectileMovementComponent.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "PipelineStateCache.h"
#include "RenderTimer.h"
#include "Sound/SoundBase.h"
#include "TimerManager.h"
#include "UObject/StructOnScope.h"
#include "UObject/UnrealType.h"
#include "Blueprint/UserWidget.h"
#include "Blueprint/WidgetBlueprintLibrary.h"
#include "Blueprint/WidgetTree.h"
#include "Components/TextBlock.h"
#include "Components/TextRenderComponent.h"
#include "Components/WidgetComponent.h"
#include "Components/Widget.h"
#include "Engine/GameViewportClient.h"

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

		bool IsValid() const
		{
			return Double || Float;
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
		FNumValue MoveSpeed;
		FNumValue Health;
		FNumValue MaxHealth;
		FIntProperty* EnemyKind = nullptr;
		FBoolProperty* FinalBossProperty = nullptr;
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
		Info.MoveSpeed.Resolve(Class, TEXT("MoveSpeed"));
		Info.Health.Resolve(Class, TEXT("Health"));
		Info.MaxHealth.Resolve(Class, TEXT("MaxHealth"));
		Info.EnemyKind = FindFProperty<FIntProperty>(Class, TEXT("EnemyKind"));
		Info.FinalBossProperty = FindFProperty<FBoolProperty>(Class, TEXT("bFinalBoss"));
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
		if (Info->ResolvedFrame == MAX_uint64)
		{
			ResolveEnemyClassInfo(Class, *Info);
			Info->ResolvedFrame = GFrameCounter;
		}
		return Info;
	}

	double GetEnemyMoveSpeedFast(UObject* Enemy, const FEnemyClassInfo& Info)
	{
		if (Info.MoveSpeed.Double || Info.MoveSpeed.Float)
		{
			return Info.MoveSpeed.Get(Enemy);
		}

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

	double ReadGameElapsed(AGameModeBase* GameMode)
	{
		if (!GameMode)
		{
			return 0.0;
		}
		static TWeakObjectPtr<UClass> CachedClass;
		static FNumValue Elapsed;
		UClass* Class = GameMode->GetClass();
		if (CachedClass.Get() != Class)
		{
			CachedClass = Class;
			Elapsed.Resolve(Class, TEXT("Elapsed"));
		}
		return Elapsed.Get(GameMode);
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

	void RecoverRunStart(UWorld* World)
	{
		AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
		if (!GameMode)
		{
			return;
		}

		bool bRunActive = false;
		bool bRunEnded = true;
		if (!ReadActorBool(GameMode, TEXT("bRunActive"), bRunActive) || bRunActive)
		{
			return;
		}
		if (!ReadActorBool(GameMode, TEXT("bRunEnded"), bRunEnded) || bRunEnded)
		{
			return;
		}

		APlayerController* Controller = UGameplayStatics::GetPlayerController(World, 0);
		APawn* Pawn = Controller ? Controller->GetPawn() : nullptr;
		if (!Pawn || Pawn->GetClass()->GetName() != TEXT("BP_PlayerCharacter_C"))
		{
			return;
		}

		bool bPawnPossessed = false;
		if (ReadActorBool(GameMode, TEXT("bPawnPossessed"), bPawnPossessed) && !bPawnPossessed)
		{
			if (FBoolProperty* PossessedField = FindFProperty<FBoolProperty>(GameMode->GetClass(), TEXT("bPawnPossessed")))
			{
				PossessedField->SetPropertyValue_InContainer(GameMode, true);
			}
		}

		if (UFunction* StartRun = GameMode->FindFunction(TEXT("TryStartRun")))
		{
			GameMode->ProcessEvent(StartRun, nullptr);
		}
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

	void ShowHarborImpact(APawn* Pawn)
	{
		if (!Pawn || !Pawn->GetRootComponent())
		{
			return;
		}
		UStaticMesh* Burst = Cast<UStaticMesh>(UBigFishRunLibrary::GetPrewarmedCombatAsset(Pawn, TEXT("/Game/Game/Harbor/SM_HarborHit.SM_HarborHit")));
		if (!Burst)
		{
			return;
		}
		UStaticMeshComponent* Spark = NewObject<UStaticMeshComponent>(Pawn);
		Spark->SetupAttachment(Pawn->GetRootComponent());
		Spark->SetStaticMesh(Burst);
		Spark->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Spark->SetCanEverAffectNavigation(false);
		Spark->SetCastShadow(false);
		Spark->SetRelativeLocation(FVector(0, 0, 57));
		Spark->SetRelativeScale3D(FVector(.76));
		Spark->RegisterComponent();
		FTimerHandle Release;
		Pawn->GetWorldTimerManager().SetTimer(Release, FTimerDelegate::CreateWeakLambda(Spark, [Spark]()
		{
			Spark->DestroyComponent();
		}), .14f, false);
	}

	void CallApplyPlayerDamage(UObject* GameMode, double Damage)
	{
		if (!GameMode)
		{
			return;
		}
		static TWeakObjectPtr<UClass> CachedClass;
		static UFunction* DamageFunction = nullptr;
		static FNumValue HealthField;
		UClass* Class = GameMode->GetClass();
		if (CachedClass.Get() != Class)
		{
			CachedClass = Class;
			DamageFunction = Class->FindFunctionByName(TEXT("ApplyPlayerDamage"));
			HealthField.Resolve(Class, TEXT("Health"));
		}
		if (!DamageFunction)
		{
			return;
		}

		FStructOnScope Parms(DamageFunction);
		for (TFieldIterator<FProperty> It(DamageFunction); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
		{
			FNumericProperty* Num = CastField<FNumericProperty>(*It);
			if (Num && Num->IsFloatingPoint() && !It->HasAnyPropertyFlags(CPF_ReturnParm))
			{
				Num->SetFloatingPointPropertyValue(It->ContainerPtrToValuePtr<void>(Parms.GetStructMemory()), Damage);
			}
		}
		const bool bHasHealth = HealthField.IsValid();
		const double Before = bHasHealth ? HealthField.Get(GameMode) : 0.0;
		GameMode->ProcessEvent(DamageFunction, Parms.GetStructMemory());
		if (bHasHealth && IsValid(GameMode) && HealthField.Get(GameMode) < Before)
		{
			ShowHarborImpact(UGameplayStatics::GetPlayerPawn(GameMode, 0));
		}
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

	UMaterialInterface* CachedHitFlashMaterial(UWorld* World)
	{
		return Cast<UMaterialInterface>(UBigFishRunLibrary::GetPrewarmedCombatAsset(World, TEXT("/Game/Game/Art/M_HitFlash.M_HitFlash")));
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

		FObjectProperty* BodyProperty = GetEnemyClassInfo(Enemy->GetClass())->BodyProperty;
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

	struct FEnemyAttackAnimState
	{
		double Remaining = 0.0;
		double Duration = 0.0;
		EEnemyAttackPoseStyle Style = EEnemyAttackPoseStyle::None;
		bool bTimed = false;
	};

	TMap<TWeakObjectPtr<AActor>, FEnemyAttackAnimState>& EnemyAttackPoseStates()
	{
		static TMap<TWeakObjectPtr<AActor>, FEnemyAttackAnimState> States;
		return States;
	}

	void ClearEnemyAttackPose(AActor* Enemy)
	{
		if (Enemy)
		{
			EnemyAttackPoseStates().Remove(Enemy);
		}
	}

	void SyncEnemyAttackPose(AActor* Enemy, EEnemyAttackPoseStyle Style, double Remaining, double Duration)
	{
		if (!Enemy)
		{
			return;
		}
		if (Style == EEnemyAttackPoseStyle::None || !(Remaining > 0.0) || !(Duration > 0.0))
		{
			ClearEnemyAttackPose(Enemy);
			return;
		}
		FEnemyAttackAnimState& State = EnemyAttackPoseStates().FindOrAdd(Enemy);
		State.Remaining = Remaining;
		State.Duration = Duration;
		State.Style = Style;
		State.bTimed = false;
	}

	void AdvanceEnemyAttackPose(AActor* Enemy, double DeltaSeconds)
	{
		if (FEnemyAttackAnimState* State = EnemyAttackPoseStates().Find(Enemy))
		{
			if (!State->bTimed)
			{
				return;
			}
			State->Remaining -= DeltaSeconds;
			if (State->Remaining <= 0.0)
			{
				EnemyAttackPoseStates().Remove(Enemy);
			}
		}
	}

	FEnemyAttackPoseSample CurrentEnemyAttackPose(AActor* Enemy)
	{
		if (const FEnemyAttackAnimState* State = EnemyAttackPoseStates().Find(Enemy))
		{
			return EvaluateEnemyAttackPose(State->Style, State->Duration - State->Remaining, State->Duration);
		}
		return FEnemyAttackPoseSample();
	}

	void SweepDestroyedEnemyAttackPoses()
	{
		for (auto It = EnemyAttackPoseStates().CreateIterator(); It; ++It)
		{
			AActor* Enemy = It.Key().Get();
			if (!IsValid(Enemy) || Enemy->IsActorBeingDestroyed())
			{
				It.RemoveCurrent();
			}
		}
	}

	USoundBase* CachedEnemyHitSound(UWorld* World, const TCHAR* Path)
	{
		return Cast<USoundBase>(UBigFishRunLibrary::GetPrewarmedCombatAsset(World, Path));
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
		AdvanceEnemyAttackPose(Enemy, DeltaSeconds);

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
		const FEnemyAttackPoseSample AttackPose = CurrentEnemyAttackPose(Enemy);

		Body->SetRelativeLocation_Direct(FVector(0.0, 0.0, Bob + AttackPose.LocationZ));
		Body->SetRelativeRotation_Direct(FRotator(Pitch + AttackPose.Pitch, Yaw + AttackPose.Yaw, Roll + AttackPose.Roll));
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

	constexpr double GptEnrageScaleMin = 0.5;
	constexpr double GptEnrageScaleMax = 1.0;

	enum class EGptSkillPhase : uint8
	{
		Idle,
		FanWindup,
		FanRecover,
		ChargeWindup,
		Charging,
		ChargeRecover,
		SummonWindup,
		SummonRecover
	};

	EEnemyAttackPoseStyle GptAttackPoseStyle(EGptSkillPhase Phase)
	{
		switch (Phase)
		{
		case EGptSkillPhase::FanWindup:
		case EGptSkillPhase::ChargeWindup:
		case EGptSkillPhase::SummonWindup:
			return EEnemyAttackPoseStyle::Cast;
		case EGptSkillPhase::Charging:
			return EEnemyAttackPoseStyle::Lunge;
		case EGptSkillPhase::FanRecover:
		case EGptSkillPhase::ChargeRecover:
		case EGptSkillPhase::SummonRecover:
			return EEnemyAttackPoseStyle::Contact;
		default:
			return EEnemyAttackPoseStyle::None;
		}
	}

	struct FGptSkillState
	{
		EGptSkillPhase Phase = EGptSkillPhase::Idle;
		double PhaseRemaining = 0.0;
		double PhaseDuration = 0.0;
		double FanCooldown = 0.0;
		double ChargeCooldown = 0.0;
		double SummonCooldown = -1.0;
		double EnrageRate = 1.0;
		double FanDamage = 0.0;
		double FanProjectileSpeed = 0.0;
		double FanProjectileRange = 0.0;
		double FanSpreadDeg = 0.0;
		double FanProjectileRadius = 0.0;
		double ChargeDamage = 0.0;
		double ChargeSpeed = 0.0;
		double ChargeDuration = 0.0;
		double SummonHealth = 0.0;
		double SummonRadius = 0.0;
		double RecoverDuration = 0.0;
		FVector LockedDirection = FVector::ZeroVector;
		TWeakObjectPtr<AActor> Warning;
		TWeakObjectPtr<UClass> FanProjectileClass;
		TWeakObjectPtr<UClass> SummonClass;
		int32 FanVolley = 0;
		int32 SummonCount = 0;
		int32 SummonTotal = 0;
		int32 SummonedTotal = 0;
		bool bChargeHit = false;
		bool bEnraged = false;
		bool bInitialized = false;
		bool bFanAwaitingWarning = false;
		int32 FanBursts = 1;
		int32 FanBurstIndex = 0;
		double FanBurstInterval = 0.16;
		double FanSpinDeg = 0.0;
	};

	TMap<TWeakObjectPtr<AActor>, FGptSkillState>& GptSkillStates()
	{
		static TMap<TWeakObjectPtr<AActor>, FGptSkillState> States;
		return States;
	}

	struct FGptSkillConfig
	{
		bool bFanValid = false;
		bool bChargeValid = false;
		bool bSummonValid = false;
		bool bEnrageValid = false;
		double FanCooldown = 0.0;
		double FanDamage = 0.0;
		double FanWindup = 0.0;
		double FanSpreadDeg = 0.0;
		double FanProjectileSpeed = 0.0;
		double FanProjectileRange = 0.0;
		double FanProjectileRadius = 0.0;
		double ChargeCooldown = 0.0;
		double ChargeDamage = 0.0;
		double ChargeSpeed = 0.0;
		double ChargeWindup = 0.0;
		double ChargeDuration = 0.0;
		double SummonCooldown = 0.0;
		double SummonHealth = 0.0;
		double SummonWindup = 0.0;
		double SummonRadius = 0.0;
		double EnrageHealthRatio = 0.0;
		double EnrageCooldownScale = 0.0;
		double Recover = 0.0;
		int32 FanVolley = 0;
		int32 FanBursts = 1;
		double FanBurstInterval = 0.16;
		double FanSpinDeg = 0.0;
		int32 SummonCount = 0;
		int32 SummonTotal = 0;
		UClass* FanProjectileClass = nullptr;
		UClass* SummonClass = nullptr;
		UClass* WarningClass = nullptr;
	};

	void LogGptSkillIssue(const UObject* Config, const TCHAR* Field, const TCHAR* Reason)
	{
		static TSet<FString> Logged;
		const FString Key = FString::Printf(TEXT("%s:%s:%s"), *GetNameSafe(Config ? Config->GetClass() : nullptr), Field, Reason);
		if (Logged.Contains(Key))
		{
			return;
		}
		Logged.Add(Key);
		UE_LOG(LogTemp, Error, TEXT("GPT_SKILL config=%s field=%s issue=%s; skill disabled"), *GetNameSafe(Config), Field, Reason);
	}

	bool ReadGptDouble(const UObject* Config, const TCHAR* Field, double& OutValue)
	{
		if (ReadActorDouble(Config, Field, OutValue))
		{
			return true;
		}
		LogGptSkillIssue(Config, Field, TEXT("missing"));
		return false;
	}

	bool ReadGptInt(const UObject* Config, const TCHAR* Field, int32& OutValue)
	{
		if (ReadActorInt(Config, Field, OutValue))
		{
			return true;
		}
		LogGptSkillIssue(Config, Field, TEXT("missing"));
		return false;
	}

	UClass* ReadGptClass(const UObject* Config, const TCHAR* Field)
	{
		UClass* Class = nullptr;
		if (Config)
		{
			if (const FClassProperty* ClassProperty = FindFProperty<FClassProperty>(Config->GetClass(), Field))
			{
				Class = Cast<UClass>(ClassProperty->GetObjectPropertyValue_InContainer(Config));
			}
			else if (const FSoftClassProperty* SoftProperty = FindFProperty<FSoftClassProperty>(Config->GetClass(), Field))
			{
				Class = Cast<UClass>(SoftProperty->GetPropertyValue_InContainer(Config).LoadSynchronous());
			}
			else if (const FObjectPropertyBase* ObjectProperty = FindFProperty<FObjectPropertyBase>(Config->GetClass(), Field))
			{
				UObject* Object = ObjectProperty->GetObjectPropertyValue_InContainer(Config);
				Class = Cast<UClass>(Object);
				if (!Class && Object)
				{
					Class = Object->GetClass();
				}
			}
		}
		if (!Class)
		{
			LogGptSkillIssue(Config, Field, TEXT("missing or empty"));
		}
		return Class;
	}

	const UObject* ReadGptConfigCDO(const AGameModeBase* GameMode)
	{
		if (!GameMode)
		{
			return nullptr;
		}
		static TWeakObjectPtr<UClass> CachedClass;
		static const FObjectPropertyBase* ConfigClassProperty = nullptr;
		UClass* Class = GameMode->GetClass();
		if (CachedClass.Get() != Class)
		{
			CachedClass = Class;
			ConfigClassProperty = FindFProperty<FObjectPropertyBase>(Class, TEXT("GameConfigClass"));
		}
		const UClass* ConfigClass = ConfigClassProperty ? Cast<UClass>(ConfigClassProperty->GetObjectPropertyValue_InContainer(GameMode)) : nullptr;
		return ConfigClass ? ConfigClass->GetDefaultObject() : nullptr;
	}

	double ReadHitFlashTime(const AGameModeBase* GameMode)
	{
		const UObject* ConfigCDO = ReadGptConfigCDO(GameMode);
		UClass* Class = ConfigCDO ? ConfigCDO->GetClass() : nullptr;
		if (!Class)
		{
			return 0.0;
		}
		static TWeakObjectPtr<UClass> CachedClass;
		static FNumValue HitFlashTime;
		if (CachedClass.Get() != Class)
		{
			CachedClass = Class;
			HitFlashTime.Resolve(Class, TEXT("HitFlashTime"));
		}
		return HitFlashTime.Get(ConfigCDO);
	}

	bool HasNumericActorField(const UClass* Class, const TCHAR* Field)
	{
		return Class && (FindFProperty<FDoubleProperty>(Class, Field) || FindFProperty<FFloatProperty>(Class, Field));
	}

	FGptSkillConfig ReadGptSkillConfig(const UObject* ConfigCDO)
	{
		FGptSkillConfig Cfg;
		if (!ConfigCDO)
		{
			LogGptSkillIssue(nullptr, TEXT("GameConfigClass"), TEXT("missing"));
			return Cfg;
		}

		const bool bRecoverRead = ReadGptDouble(ConfigCDO, TEXT("GptSkillRecover"), Cfg.Recover);
		if (bRecoverRead && Cfg.Recover <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptSkillRecover"), TEXT("must be positive"));
		}
		const bool bRecoverOk = bRecoverRead && Cfg.Recover > 0.0;

		Cfg.WarningClass = ReadGptClass(ConfigCDO, TEXT("GptWarningActorClass"));
		bool bWarningOk = Cfg.WarningClass && Cfg.WarningClass->IsChildOf(ABigFishGptSkillWarning::StaticClass()) && !Cfg.WarningClass->HasAnyClassFlags(CLASS_Abstract);
		if (Cfg.WarningClass && !bWarningOk)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptWarningActorClass"), TEXT("must inherit ABigFishGptSkillWarning and be spawnable"));
		}
		bWarningOk = bWarningOk && bRecoverOk;

		bool bFanOk = bWarningOk;
		Cfg.FanProjectileClass = ReadGptClass(ConfigCDO, TEXT("GptFanProjectileClass"));
		const bool bFanClassOk = Cfg.FanProjectileClass && Cfg.FanProjectileClass->IsChildOf(ABigFishEnemyProjectile::StaticClass()) && !Cfg.FanProjectileClass->HasAnyClassFlags(CLASS_Abstract);
		if (Cfg.FanProjectileClass && !bFanClassOk)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptFanProjectileClass"), TEXT("must inherit ABigFishEnemyProjectile and be spawnable"));
		}
		bFanOk &= bFanClassOk;
		const bool bFanVolleyRead = ReadGptInt(ConfigCDO, TEXT("GptFanVolley"), Cfg.FanVolley);
		if (bFanVolleyRead && Cfg.FanVolley < 1)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptFanVolley"), TEXT("must be at least 1"));
		}
		bFanOk &= bFanVolleyRead && Cfg.FanVolley >= 1;
		const bool bFanCooldownRead = ReadGptDouble(ConfigCDO, TEXT("GptFanCooldown"), Cfg.FanCooldown);
		if (bFanCooldownRead && Cfg.FanCooldown <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptFanCooldown"), TEXT("must be positive"));
		}
		bFanOk &= bFanCooldownRead && Cfg.FanCooldown > 0.0;
		const bool bFanDamageRead = ReadGptDouble(ConfigCDO, TEXT("GptFanDamage"), Cfg.FanDamage);
		if (bFanDamageRead && Cfg.FanDamage <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptFanDamage"), TEXT("must be positive"));
		}
		bFanOk &= bFanDamageRead && Cfg.FanDamage > 0.0;
		const bool bFanWindupRead = ReadGptDouble(ConfigCDO, TEXT("GptFanWindup"), Cfg.FanWindup);
		if (bFanWindupRead && Cfg.FanWindup <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptFanWindup"), TEXT("must be positive"));
		}
		bFanOk &= bFanWindupRead && Cfg.FanWindup > 0.0;
		const bool bFanSpreadRead = ReadGptDouble(ConfigCDO, TEXT("GptFanSpreadDeg"), Cfg.FanSpreadDeg);
		if (bFanSpreadRead && (Cfg.FanSpreadDeg < 0.0 || Cfg.FanSpreadDeg > 360.0))
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptFanSpreadDeg"), TEXT("must be within 0..360"));
		}
		bFanOk &= bFanSpreadRead && Cfg.FanSpreadDeg >= 0.0 && Cfg.FanSpreadDeg <= 360.0;
		const bool bFanSpeedRead = ReadGptDouble(ConfigCDO, TEXT("GptFanProjectileSpeed"), Cfg.FanProjectileSpeed);
		if (bFanSpeedRead && Cfg.FanProjectileSpeed <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptFanProjectileSpeed"), TEXT("must be positive"));
		}
		bFanOk &= bFanSpeedRead && Cfg.FanProjectileSpeed > 0.0;
		const bool bFanRangeRead = ReadGptDouble(ConfigCDO, TEXT("GptFanProjectileRange"), Cfg.FanProjectileRange);
		if (bFanRangeRead && Cfg.FanProjectileRange <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptFanProjectileRange"), TEXT("must be positive"));
		}
		bFanOk &= bFanRangeRead && Cfg.FanProjectileRange > 0.0;
		const bool bFanRadiusRead = ReadGptDouble(ConfigCDO, TEXT("GptFanProjectileRadius"), Cfg.FanProjectileRadius);
		if (bFanRadiusRead && Cfg.FanProjectileRadius <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptFanProjectileRadius"), TEXT("must be positive"));
		}
		bFanOk &= bFanRadiusRead && Cfg.FanProjectileRadius > 0.0;
		Cfg.bFanValid = bFanOk;

		bool bChargeOk = bWarningOk;
		const bool bChargeCooldownRead = ReadGptDouble(ConfigCDO, TEXT("GptChargeCooldown"), Cfg.ChargeCooldown);
		if (bChargeCooldownRead && Cfg.ChargeCooldown <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptChargeCooldown"), TEXT("must be positive"));
		}
		bChargeOk &= bChargeCooldownRead && Cfg.ChargeCooldown > 0.0;
		const bool bChargeDamageRead = ReadGptDouble(ConfigCDO, TEXT("GptChargeDamage"), Cfg.ChargeDamage);
		if (bChargeDamageRead && Cfg.ChargeDamage <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptChargeDamage"), TEXT("must be positive"));
		}
		bChargeOk &= bChargeDamageRead && Cfg.ChargeDamage > 0.0;
		const bool bChargeSpeedRead = ReadGptDouble(ConfigCDO, TEXT("GptChargeSpeed"), Cfg.ChargeSpeed);
		if (bChargeSpeedRead && Cfg.ChargeSpeed <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptChargeSpeed"), TEXT("must be positive"));
		}
		bChargeOk &= bChargeSpeedRead && Cfg.ChargeSpeed > 0.0;
		const bool bChargeWindupRead = ReadGptDouble(ConfigCDO, TEXT("GptChargeWindup"), Cfg.ChargeWindup);
		if (bChargeWindupRead && Cfg.ChargeWindup <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptChargeWindup"), TEXT("must be positive"));
		}
		bChargeOk &= bChargeWindupRead && Cfg.ChargeWindup > 0.0;
		const bool bChargeDurationRead = ReadGptDouble(ConfigCDO, TEXT("GptChargeDuration"), Cfg.ChargeDuration);
		if (bChargeDurationRead && Cfg.ChargeDuration <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptChargeDuration"), TEXT("must be positive"));
		}
		bChargeOk &= bChargeDurationRead && Cfg.ChargeDuration > 0.0;
		Cfg.bChargeValid = bChargeOk;

		bool bSummonOk = bWarningOk;
		Cfg.SummonClass = ReadGptClass(ConfigCDO, TEXT("GptSummonEnemyClass"));
		const bool bSummonClassOk = Cfg.SummonClass && Cfg.SummonClass->IsChildOf(AActor::StaticClass()) && !Cfg.SummonClass->HasAnyClassFlags(CLASS_Abstract)
			&& HasNumericActorField(Cfg.SummonClass, TEXT("Health")) && HasNumericActorField(Cfg.SummonClass, TEXT("MaxHealth"));
		if (Cfg.SummonClass && !bSummonClassOk)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptSummonEnemyClass"), TEXT("must be a spawnable actor with Health and MaxHealth fields"));
		}
		bSummonOk &= bSummonClassOk;
		const bool bSummonCooldownRead = ReadGptDouble(ConfigCDO, TEXT("GptSummonCooldown"), Cfg.SummonCooldown);
		if (bSummonCooldownRead && Cfg.SummonCooldown <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptSummonCooldown"), TEXT("must be positive"));
		}
		bSummonOk &= bSummonCooldownRead && Cfg.SummonCooldown > 0.0;
		const bool bSummonCountRead = ReadGptInt(ConfigCDO, TEXT("GptSummonCount"), Cfg.SummonCount);
		if (bSummonCountRead && Cfg.SummonCount < 1)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptSummonCount"), TEXT("must be at least 1"));
		}
		bSummonOk &= bSummonCountRead && Cfg.SummonCount >= 1;
		const bool bSummonTotalRead = ReadGptInt(ConfigCDO, TEXT("GptSummonTotal"), Cfg.SummonTotal);
		if (bSummonTotalRead && Cfg.SummonTotal < 1)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptSummonTotal"), TEXT("must be at least 1"));
		}
		bSummonOk &= bSummonTotalRead && Cfg.SummonTotal >= 1;
		const bool bSummonHealthRead = ReadGptDouble(ConfigCDO, TEXT("GptSummonHealth"), Cfg.SummonHealth);
		if (bSummonHealthRead && Cfg.SummonHealth <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptSummonHealth"), TEXT("must be positive"));
		}
		bSummonOk &= bSummonHealthRead && Cfg.SummonHealth > 0.0;
		const bool bSummonWindupRead = ReadGptDouble(ConfigCDO, TEXT("GptSummonWindup"), Cfg.SummonWindup);
		if (bSummonWindupRead && Cfg.SummonWindup <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptSummonWindup"), TEXT("must be positive"));
		}
		bSummonOk &= bSummonWindupRead && Cfg.SummonWindup > 0.0;
		const bool bSummonRadiusRead = ReadGptDouble(ConfigCDO, TEXT("GptSummonRadius"), Cfg.SummonRadius);
		if (bSummonRadiusRead && Cfg.SummonRadius <= 0.0)
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptSummonRadius"), TEXT("must be positive"));
		}
		bSummonOk &= bSummonRadiusRead && Cfg.SummonRadius > 0.0;
		Cfg.bSummonValid = bSummonOk;

		const bool bRatioRead = ReadGptDouble(ConfigCDO, TEXT("GptEnrageHealthRatio"), Cfg.EnrageHealthRatio);
		if (bRatioRead && (Cfg.EnrageHealthRatio <= 0.0 || Cfg.EnrageHealthRatio > 1.0))
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptEnrageHealthRatio"), TEXT("must be within 0..1"));
		}
		const bool bScaleRead = ReadGptDouble(ConfigCDO, TEXT("GptEnrageCooldownScale"), Cfg.EnrageCooldownScale);
		if (bScaleRead && (Cfg.EnrageCooldownScale < GptEnrageScaleMin || Cfg.EnrageCooldownScale > GptEnrageScaleMax))
		{
			LogGptSkillIssue(ConfigCDO, TEXT("GptEnrageCooldownScale"), TEXT("must be within 0.5..1"));
		}
		Cfg.bEnrageValid = bRatioRead && Cfg.EnrageHealthRatio > 0.0 && Cfg.EnrageHealthRatio <= 1.0
			&& bScaleRead && Cfg.EnrageCooldownScale >= GptEnrageScaleMin && Cfg.EnrageCooldownScale <= GptEnrageScaleMax;
		return Cfg;
	}

	const FGptSkillConfig& GetCachedGptSkillConfig(const UObject* ConfigCDO, UWorld* World)
	{
		static TWeakObjectPtr<UWorld> CachedWorld;
		static TWeakObjectPtr<UObject> CachedCDO;
		static FGptSkillConfig CachedConfig;
		UObject* CDO = const_cast<UObject*>(ConfigCDO);
		if (CachedWorld.Get() != World || CachedCDO.Get() != CDO)
		{
			CachedWorld = World;
			CachedCDO = CDO;
			CachedConfig = ReadGptSkillConfig(ConfigCDO);
		}
		return CachedConfig;
	}

	FVector GptAimDirection(const AActor* Enemy, const FVector& From, const FVector& PlayerLocation)
	{
		FVector ToPlayer(PlayerLocation.X - From.X, PlayerLocation.Y - From.Y, 0.0);
		if (!ToPlayer.IsNearlyZero())
		{
			return ToPlayer.GetSafeNormal();
		}
		return FRotator(0.0, Enemy->GetActorRotation().Yaw + 90.0, 0.0).Vector();
	}

	void FaceGptDirection(AActor* Enemy, const FVector& Direction)
	{
		const FRotator Rotation(0.0, Direction.Rotation().Yaw - 90.0, 0.0);
		SetEnemyRootTransform(Enemy, Enemy->GetActorLocation(), &Rotation);
	}

	bool GWarningSpawnDeferred = false;

	ABigFishGptSkillWarning* SpawnGptWarning(UWorld* World, UClass* WarningClass, EGptSkillWarningShape Shape, const FVector& Origin, const FVector& Direction, double Range, double SpreadDegrees, double Duration, int32 LineCount = 0, FBigFishWarningLayout Layout = {})
	{
		GWarningSpawnDeferred = false;
		if (!World || !WarningClass)
		{
			return nullptr;
		}
		ABigFishGptSkillWarning* Warning = nullptr;
		if (UBigFishActorPoolSubsystem* Pool = World->GetSubsystem<UBigFishActorPoolSubsystem>())
		{
			if (Pool->IsPooledClass(WarningClass))
			{
				Warning = Cast<ABigFishGptSkillWarning>(Pool->AcquireGptSkillWarning(WarningClass));
				if (!Warning)
				{
					GWarningSpawnDeferred = true;
					return nullptr;
				}
			}
		}
		if (!Warning)
		{
			FActorSpawnParameters Params;
			Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			Warning = World->SpawnActor<ABigFishGptSkillWarning>(WarningClass, Origin, FRotator::ZeroRotator, Params);
		}
		if (Warning)
		{
			Warning->SetActorHiddenInGame(false);
			Warning->BeginGptWarning(Shape, Origin, Direction, Range, SpreadDegrees, Duration, LineCount, Layout);
		}
		return Warning;
	}

	void EndGptWarning(FGptSkillState& State)
	{
		if (ABigFishGptSkillWarning* Warning = Cast<ABigFishGptSkillWarning>(State.Warning.Get()))
		{
			Warning->FinishGptWarning();
		}
		State.Warning.Reset();
	}

	void EndGptSkillState(AActor* Enemy)
	{
		if (FGptSkillState* State = GptSkillStates().Find(Enemy))
		{
			EndGptWarning(*State);
			GptSkillStates().Remove(Enemy);
		}
		ClearEnemyAttackPose(Enemy);
	}

	void SweepGptSkillStates()
	{
		for (auto It = GptSkillStates().CreateIterator(); It; ++It)
		{
			AActor* Boss = It.Key().Get();
			if (IsValid(Boss) && !Boss->IsActorBeingDestroyed())
			{
				continue;
			}
			EndGptWarning(It.Value());
			It.RemoveCurrent();
		}
	}

	bool BeginGptFan(AActor* Enemy, FGptSkillState& State, const FGptSkillConfig& Cfg, UWorld* World, const FVector& AimDirection, double ContactRadius)
	{
		const FVector Origin = Enemy->GetActorLocation();
		ABigFishGptSkillWarning* Warning = SpawnGptWarning(World, Cfg.WarningClass, EGptSkillWarningShape::Fan, Origin, AimDirection, Cfg.FanProjectileRange, Cfg.FanSpreadDeg, Cfg.FanWindup, Cfg.FanVolley, {ContactRadius});
		if (!Warning)
		{
			if (!GWarningSpawnDeferred)
			{
				LogGptSkillIssue(World, TEXT("GptWarningActorClass"), TEXT("spawn failed"));
			}
			return false;
		}
		FaceGptDirection(Enemy, AimDirection);
		State.Phase = EGptSkillPhase::FanWindup;
		State.PhaseRemaining = Cfg.FanWindup;
		State.PhaseDuration = Cfg.FanWindup;
		State.RecoverDuration = Cfg.Recover;
		State.LockedDirection = AimDirection;
		State.FanCooldown = Cfg.FanCooldown;
		State.FanVolley = Cfg.FanVolley;
		State.FanDamage = Cfg.FanDamage;
		State.FanProjectileSpeed = Cfg.FanProjectileSpeed;
		State.FanProjectileRange = Cfg.FanProjectileRange;
		State.FanSpreadDeg = Cfg.FanSpreadDeg;
		State.FanProjectileRadius = Cfg.FanProjectileRadius;
		State.FanProjectileClass = Cfg.FanProjectileClass;
		State.Warning = Warning;
		State.FanBursts = Cfg.FanBursts;
		State.FanBurstIndex = 0;
		State.FanBurstInterval = Cfg.FanBurstInterval;
		State.FanSpinDeg = Cfg.FanSpinDeg;
		return true;
	}

	bool BeginGptCharge(AActor* Enemy, FGptSkillState& State, const FGptSkillConfig& Cfg, UWorld* World, const FVector& AimDirection, double ContactRadius)
	{
		const FVector Origin = Enemy->GetActorLocation();
		ABigFishGptSkillWarning* Warning = SpawnGptWarning(World, Cfg.WarningClass, EGptSkillWarningShape::Charge, Origin, AimDirection, Cfg.ChargeSpeed * Cfg.ChargeDuration, 0.0, Cfg.ChargeWindup, 0, {0.0, 2.0 * ContactRadius});
		if (!Warning)
		{
			if (!GWarningSpawnDeferred)
			{
				LogGptSkillIssue(World, TEXT("GptWarningActorClass"), TEXT("spawn failed"));
			}
			return false;
		}
		FaceGptDirection(Enemy, AimDirection);
		State.Phase = EGptSkillPhase::ChargeWindup;
		State.PhaseRemaining = Cfg.ChargeWindup;
		State.PhaseDuration = Cfg.ChargeWindup;
		State.RecoverDuration = Cfg.Recover;
		State.LockedDirection = AimDirection;
		State.ChargeCooldown = Cfg.ChargeCooldown;
		State.ChargeDamage = Cfg.ChargeDamage;
		State.ChargeSpeed = Cfg.ChargeSpeed;
		State.ChargeDuration = Cfg.ChargeDuration;
		State.bChargeHit = false;
		State.Warning = Warning;
		return true;
	}

	bool BeginGptSummon(AActor* Enemy, FGptSkillState& State, const FGptSkillConfig& Cfg, UWorld* World)
	{
		const FVector Origin = Enemy->GetActorLocation();
		ABigFishGptSkillWarning* Warning = SpawnGptWarning(World, Cfg.WarningClass, EGptSkillWarningShape::Summon, Origin, FVector::ZeroVector, Cfg.SummonRadius, 0.0, Cfg.SummonWindup);
		if (!Warning)
		{
			if (!GWarningSpawnDeferred)
			{
				LogGptSkillIssue(World, TEXT("GptWarningActorClass"), TEXT("spawn failed"));
			}
			return false;
		}
		State.Phase = EGptSkillPhase::SummonWindup;
		State.PhaseRemaining = Cfg.SummonWindup;
		State.PhaseDuration = Cfg.SummonWindup;
		State.RecoverDuration = Cfg.Recover;
		State.SummonCooldown = Cfg.SummonCooldown;
		State.SummonCount = Cfg.SummonCount;
		State.SummonTotal = Cfg.SummonTotal;
		State.SummonHealth = Cfg.SummonHealth;
		State.SummonRadius = Cfg.SummonRadius;
		State.SummonClass = Cfg.SummonClass;
		State.Warning = Warning;
		return true;
	}

	bool TryStartGptSkill(AActor* Enemy, FGptSkillState& State, const FGptSkillConfig& Cfg, UWorld* World, const FVector& PlayerLocation, double ContactRadius)
	{
		const FVector AimDirection = GptAimDirection(Enemy, Enemy->GetActorLocation(), PlayerLocation);
		if (Cfg.bFanValid && State.FanCooldown <= 0.0)
		{
			if (BeginGptFan(Enemy, State, Cfg, World, AimDirection, ContactRadius))
			{
				return true;
			}
		}
		if (Cfg.bChargeValid && State.ChargeCooldown <= 0.0)
		{
			if (BeginGptCharge(Enemy, State, Cfg, World, AimDirection, ContactRadius))
			{
				return true;
			}
		}
		if (Cfg.bSummonValid && State.SummonCooldown <= 0.0 && State.SummonedTotal < Cfg.SummonTotal)
		{
			if (BeginGptSummon(Enemy, State, Cfg, World))
			{
				return true;
			}
		}
		return false;
	}

	void EnterGptRecover(FGptSkillState& State, EGptSkillPhase RecoverPhase)
	{
		State.Phase = RecoverPhase;
		State.PhaseRemaining = State.RecoverDuration;
		State.PhaseDuration = State.RecoverDuration;
	}

	FVector GptFanBurstDirection(const FGptSkillState& State, int32 BurstIndex)
	{
		if (BurstIndex > 0 && State.FanSpinDeg != 0.0)
		{
			return State.LockedDirection.RotateAngleAxis(State.FanSpinDeg * static_cast<double>(BurstIndex), FVector::UpVector);
		}
		return State.LockedDirection;
	}

	void ReleaseGptFan(AActor* Enemy, const FGptSkillState& State, UWorld* World, const FEnemyClassInfo& Info)
	{
		const int32 Volley = State.FanVolley;
		UClass* ProjectileClass = State.FanProjectileClass.Get();
		if (!World || !ProjectileClass || Volley <= 0)
		{
			return;
		}
		const FVector Origin = Enemy->GetActorLocation();
		const double SpawnOffset = Info.ContactRadius.Get(Enemy);
		const FVector FanDirection = GptFanBurstDirection(State, State.FanBurstIndex);
		for (int32 Index = 0; Index < Volley; ++Index)
		{
			double Yaw = 0.0;
			if (Volley > 1)
			{
				Yaw = -State.FanSpreadDeg * 0.5 + State.FanSpreadDeg * static_cast<double>(Index) / static_cast<double>(Volley - 1);
			}
			const FVector ShotDirection = UBigFishWeaponLibrary::GetOpeningShotDirection(FanDirection, static_cast<float>(Yaw));
			const FVector SpawnLocation = Origin + ShotDirection * SpawnOffset;
			UBigFishRunLibrary::RequestEnemyShot(World, ProjectileClass, SpawnLocation, ShotDirection, State.FanProjectileSpeed, State.FanProjectileRange, State.FanProjectileRadius, State.FanDamage, true);
		}
	}

	void ReleaseGptSummon(AActor* Enemy, FGptSkillState& State, UWorld* World, const FEnemyClassInfo& Info, const FVector& PlayerLocation)
	{
		UClass* SummonClass = State.SummonClass.Get();
		if (!World || !SummonClass)
		{
			return;
		}
		const int32 Remaining = State.SummonTotal - State.SummonedTotal;
		const int32 Count = FMath::Min(State.SummonCount, Remaining);
		if (Count <= 0)
		{
			return;
		}
		const FVector Origin = Enemy->GetActorLocation();
		const double EnemyLimit = AArenaWallSkin::HalfExtent - 50.0;
		const double Clearance = Info.SeparationRadius.Get(Enemy);
		const double PlayerClearance = Info.ContactRadius.Get(Enemy);
		const FName EnemyTag(TEXT("Enemy"));
		TArray<FVector> Placed;
		int32 Spawned = 0;
		for (int32 Index = 0; Index < Count; ++Index)
		{
			const double Angle = 2.0 * UE_PI * static_cast<double>(State.SummonedTotal + Index) / static_cast<double>(FMath::Max(State.SummonTotal, Count));
			FVector Candidate = Origin + FVector(FMath::Cos(Angle), FMath::Sin(Angle), 0.0) * State.SummonRadius;
			Candidate.Z = Origin.Z;
			Candidate.X = FMath::Clamp(Candidate.X, -EnemyLimit, EnemyLimit);
			Candidate.Y = FMath::Clamp(Candidate.Y, -EnemyLimit, EnemyLimit);
			if (FVector::Dist2D(Candidate, PlayerLocation) < PlayerClearance || FVector::Dist2D(Candidate, Origin) < Clearance)
			{
				continue;
			}
			bool bBlocked = false;
			for (const FVector& Other : Placed)
			{
				if (FVector::Dist2D(Candidate, Other) < Clearance)
				{
					bBlocked = true;
					break;
				}
			}
			if (!bBlocked)
			{
				for (TActorIterator<AActor> It(World); It; ++It)
				{
					AActor* Other = *It;
					if (Other == Enemy || !IsValid(Other) || !Other->ActorHasTag(EnemyTag))
					{
						continue;
					}
					if (FVector::Dist2D(Candidate, Other->GetActorLocation()) < Clearance)
					{
						bBlocked = true;
						break;
					}
				}
			}
			if (bBlocked)
			{
				continue;
			}
			UBigFishActorPoolSubsystem* Pool = World->GetSubsystem<UBigFishActorPoolSubsystem>();
			const double SummonHealth = State.SummonHealth;
			const FTransform SummonTransform(FRotator::ZeroRotator, Candidate);
			const bool bRequested = Pool && Pool->RequestEnemySpawn(SummonClass, SummonTransform, [SummonHealth](AActor* Summon)
			{
				if (!IsValid(Summon))
				{
					return;
				}
				const FEnemyClassInfo* SummonInfo = GetEnemyClassInfo(Summon->GetClass());
				SummonInfo->MaxHealth.Set(Summon, SummonHealth);
				SummonInfo->Health.Set(Summon, SummonHealth);
			});
			if (!bRequested)
			{
				continue;
			}
			Placed.Add(Candidate);
			++Spawned;
		}
		State.SummonedTotal += Spawned;
	}

	bool StepGptCharge(AActor* Enemy, FGptSkillState& State, const FEnemyClassInfo& Info, UObject* GameMode, const APawn* Player, double DeltaSeconds)
	{
		const FVector Start = Enemy->GetActorLocation();
		const FVector Next = Start + State.LockedDirection * (State.ChargeSpeed * DeltaSeconds);
		const double EnemyLimit = AArenaWallSkin::HalfExtent - 50.0;
		const FVector Bounded(
			FMath::Clamp(Next.X, -EnemyLimit, EnemyLimit),
			FMath::Clamp(Next.Y, -EnemyLimit, EnemyLimit),
			Next.Z);
		SetEnemyRootTransform(Enemy, Bounded, nullptr);
		if (!State.bChargeHit && Player)
		{
			const FVector PlayerLocation = Player->GetActorLocation();
			const FVector Closest = FMath::ClosestPointOnSegment(PlayerLocation, Start, Bounded);
			if (FVector::Dist2D(Closest, PlayerLocation) <= Info.ContactRadius.Get(Enemy))
			{
				CallApplyPlayerDamage(GameMode, State.ChargeDamage);
				State.bChargeHit = true;
			}
		}
		return !Bounded.Equals(Next);
	}

	int32 R8MidBossTier(const AActor* Enemy)
	{
		if (!Enemy)
		{
			return 0;
		}
		static const FName TierTags[5] = {
			FName(TEXT("R8MidBoss1")), FName(TEXT("R8MidBoss2")), FName(TEXT("R8MidBoss3")),
			FName(TEXT("R8MidBoss4")), FName(TEXT("R8MidBoss5"))
		};
		for (int32 Index = 0; Index < 5; ++Index)
		{
			if (Enemy->ActorHasTag(TierTags[Index]))
			{
				return Index + 1;
			}
		}
		return 0;
	}

	FGptSkillConfig R8MidBossConfig(const FGptSkillConfig& Base, int32 Tier)
	{
		FGptSkillConfig Cfg = Base;
		Cfg.bFanValid = false;
		Cfg.bChargeValid = false;
		Cfg.bSummonValid = false;
		Cfg.bEnrageValid = false;
		Cfg.FanBursts = 1;
		Cfg.FanBurstInterval = 0.16;
		Cfg.FanSpinDeg = 0.0;
		Cfg.Recover = 0.3;
		if (Tier == 1)
		{
			if (Base.bFanValid)
			{
				Cfg.bFanValid = true;
				Cfg.FanVolley = 3;
				Cfg.FanSpreadDeg = 30.0;
				Cfg.FanCooldown = 3.2;
				Cfg.FanDamage = 1.0;
				Cfg.FanWindup = 0.7;
				Cfg.FanProjectileSpeed = 500.0;
				Cfg.FanProjectileRange = 1400.0;
				Cfg.FanProjectileRadius = 24.0;
			}
			return Cfg;
		}
		if (Tier == 2)
		{
			if (Base.bFanValid)
			{
				Cfg.bFanValid = true;
				Cfg.FanVolley = 3;
				Cfg.FanSpreadDeg = 36.0;
				Cfg.FanCooldown = 4.8;
				Cfg.FanDamage = 1.2;
				Cfg.FanWindup = 0.7;
				Cfg.FanProjectileSpeed = 520.0;
				Cfg.FanProjectileRange = 1450.0;
				Cfg.FanProjectileRadius = 25.0;
			}
			if (Base.bSummonValid)
			{
				Cfg.bSummonValid = true;
				Cfg.SummonCooldown = 8.5;
				Cfg.SummonCount = 2;
				Cfg.SummonTotal = 4;
				Cfg.SummonHealth = 6.0;
				Cfg.SummonWindup = 0.75;
				Cfg.SummonRadius = 170.0;
			}
			return Cfg;
		}
		if (Tier == 3)
		{
			if (Base.bFanValid)
			{
				Cfg.bFanValid = true;
				Cfg.FanVolley = 3;
				Cfg.FanSpreadDeg = 40.0;
				Cfg.FanCooldown = 4.2;
				Cfg.FanDamage = 1.2;
				Cfg.FanWindup = 0.7;
				Cfg.FanProjectileSpeed = 560.0;
				Cfg.FanProjectileRange = 1500.0;
				Cfg.FanProjectileRadius = 25.0;
			}
			if (Base.bChargeValid)
			{
				Cfg.bChargeValid = true;
				Cfg.ChargeCooldown = 2.3;
				Cfg.ChargeDamage = 2.0;
				Cfg.ChargeSpeed = 820.0;
				Cfg.ChargeWindup = 0.65;
				Cfg.ChargeDuration = 0.42;
			}
			return Cfg;
		}
		if (Tier == 4)
		{
			if (Base.bFanValid)
			{
				Cfg.bFanValid = true;
				Cfg.FanVolley = 5;
				Cfg.FanSpreadDeg = 50.0;
				Cfg.FanCooldown = 4.8;
				Cfg.FanDamage = 1.5;
				Cfg.FanWindup = 0.75;
				Cfg.FanProjectileSpeed = 600.0;
				Cfg.FanProjectileRange = 1700.0;
				Cfg.FanProjectileRadius = 26.0;
				Cfg.FanBursts = 3;
				Cfg.FanBurstInterval = 0.22;
				Cfg.FanSpinDeg = 36.0;
			}
			return Cfg;
		}
		if (Tier == 5)
		{
			if (Base.bFanValid)
			{
				Cfg.bFanValid = true;
				Cfg.FanVolley = 5;
				Cfg.FanSpreadDeg = 60.0;
				Cfg.FanCooldown = 4.6;
				Cfg.FanDamage = 2.0;
				Cfg.FanWindup = 0.75;
				Cfg.FanProjectileSpeed = 600.0;
				Cfg.FanProjectileRange = 1800.0;
				Cfg.FanProjectileRadius = 28.0;
			}
			if (Base.bChargeValid)
			{
				Cfg.bChargeValid = true;
				Cfg.ChargeCooldown = 6.5;
				Cfg.ChargeDamage = 3.0;
				Cfg.ChargeSpeed = 920.0;
				Cfg.ChargeWindup = 0.7;
				Cfg.ChargeDuration = 0.5;
			}
			if (Base.bSummonValid)
			{
				Cfg.bSummonValid = true;
				Cfg.SummonCooldown = 9.5;
				Cfg.SummonCount = 2;
				Cfg.SummonTotal = 4;
				Cfg.SummonHealth = 8.0;
				Cfg.SummonWindup = 0.75;
				Cfg.SummonRadius = 170.0;
			}
			Cfg.bEnrageValid = Base.bEnrageValid;
			Cfg.EnrageHealthRatio = 0.5;
			Cfg.EnrageCooldownScale = 0.7;
			Cfg.Recover = 0.35;
			return Cfg;
		}
		return Cfg;
	}

	EGptSkillPhase TickGptSkillState(AActor* Enemy, AGameModeBase* GameMode, UWorld* World, const APawn* Player, const FEnemyClassInfo& Info, double DeltaSeconds)
	{
		if (!IsValid(Enemy) || !Player || !World || !GameMode)
		{
			return EGptSkillPhase::Idle;
		}
		const double Health = Info.Health.Get(Enemy);
		const double MaxHealth = Info.MaxHealth.Get(Enemy);
		const bool bHasHealth = Info.Health.IsValid() && Info.MaxHealth.IsValid() && MaxHealth > 0.0;
		if (bHasHealth && Health <= 0.0)
		{
			EndGptSkillState(Enemy);
			return EGptSkillPhase::Idle;
		}

		FGptSkillConfig Cfg = GetCachedGptSkillConfig(ReadGptConfigCDO(GameMode), World);
		const int32 R8Tier = R8MidBossTier(Enemy);
		if (R8Tier > 0)
		{
			Cfg = R8MidBossConfig(Cfg, R8Tier);
		}
		FGptSkillState& State = GptSkillStates().FindOrAdd(Enemy);
		if (!State.bInitialized)
		{
			State.bInitialized = true;
			State.FanCooldown = 0.0;
			State.ChargeCooldown = 0.0;
			State.SummonCooldown = Cfg.bSummonValid ? Cfg.SummonCooldown : -1.0;
		}
		if (State.SummonCooldown < 0.0 && Cfg.bSummonValid)
		{
			State.SummonCooldown = Cfg.SummonCooldown;
		}
		if (Cfg.bEnrageValid && bHasHealth && !State.bEnraged && Health <= MaxHealth * Cfg.EnrageHealthRatio)
		{
			State.bEnraged = true;
			State.EnrageRate = 1.0 / Cfg.EnrageCooldownScale;
		}
		const double CooldownRate = State.bEnraged ? State.EnrageRate : 1.0;
		State.FanCooldown = FMath::Max(0.0, State.FanCooldown - DeltaSeconds * CooldownRate);
		State.ChargeCooldown = FMath::Max(0.0, State.ChargeCooldown - DeltaSeconds * CooldownRate);
		if (State.SummonCooldown >= 0.0)
		{
			State.SummonCooldown = FMath::Max(0.0, State.SummonCooldown - DeltaSeconds * CooldownRate);
		}

		if (State.Phase == EGptSkillPhase::FanWindup && State.bFanAwaitingWarning)
		{
			const FVector NextDirection = GptFanBurstDirection(State, State.FanBurstIndex);
			if (ABigFishGptSkillWarning* NextWarning = SpawnGptWarning(World, Cfg.WarningClass, EGptSkillWarningShape::Fan, Enemy->GetActorLocation(), NextDirection, State.FanProjectileRange, State.FanSpreadDeg, State.FanBurstInterval, State.FanVolley, {Info.ContactRadius.Get(Enemy)}))
			{
				State.Warning = NextWarning;
				FaceGptDirection(Enemy, NextDirection);
				State.bFanAwaitingWarning = false;
			}
			else if (!GWarningSpawnDeferred)
			{
				State.bFanAwaitingWarning = false;
			}
			if (State.bFanAwaitingWarning)
			{
				return State.Phase;
			}
		}

		if (State.Phase == EGptSkillPhase::Idle)
		{
			TryStartGptSkill(Enemy, State, Cfg, World, Player->GetActorLocation(), Info.ContactRadius.Get(Enemy));
			return State.Phase;
		}

		State.PhaseRemaining -= DeltaSeconds;
		const double Elapsed = State.PhaseDuration - FMath::Max(State.PhaseRemaining, 0.0);
		if (ABigFishGptSkillWarning* Warning = Cast<ABigFishGptSkillWarning>(State.Warning.Get()))
		{
			Warning->UpdateGptWarning(Elapsed, State.PhaseDuration);
		}
		switch (State.Phase)
		{
		case EGptSkillPhase::FanWindup:
			if (State.PhaseRemaining <= 0.0)
			{
				ReleaseGptFan(Enemy, State, World, Info);
				if (State.FanBurstIndex + 1 < State.FanBursts)
				{
					State.FanBurstIndex += 1;
					State.PhaseRemaining = State.FanBurstInterval;
					State.PhaseDuration = State.FanBurstInterval;
					EndGptWarning(State);
					State.bFanAwaitingWarning = true;
					const FVector NextDirection = GptFanBurstDirection(State, State.FanBurstIndex);
					if (ABigFishGptSkillWarning* NextWarning = SpawnGptWarning(World, Cfg.WarningClass, EGptSkillWarningShape::Fan, Enemy->GetActorLocation(), NextDirection, State.FanProjectileRange, State.FanSpreadDeg, State.FanBurstInterval, State.FanVolley, {Info.ContactRadius.Get(Enemy)}))
					{
						State.Warning = NextWarning;
						FaceGptDirection(Enemy, NextDirection);
						State.bFanAwaitingWarning = false;
					}
					else if (!GWarningSpawnDeferred)
					{
						State.bFanAwaitingWarning = false;
					}
				}
				else
				{
					EndGptWarning(State);
					EnterGptRecover(State, EGptSkillPhase::FanRecover);
				}
			}
			break;
		case EGptSkillPhase::ChargeWindup:
			if (State.PhaseRemaining <= 0.0)
			{
				EndGptWarning(State);
				State.Phase = EGptSkillPhase::Charging;
				State.PhaseRemaining = State.ChargeDuration;
				State.PhaseDuration = State.ChargeDuration;
			}
			break;
		case EGptSkillPhase::Charging:
		{
			const bool bBlockedByWall = StepGptCharge(Enemy, State, Info, GameMode, Player, DeltaSeconds);
			if (State.PhaseRemaining <= 0.0 || bBlockedByWall)
			{
				EnterGptRecover(State, EGptSkillPhase::ChargeRecover);
			}
			break;
		}
		case EGptSkillPhase::SummonWindup:
			if (State.PhaseRemaining <= 0.0)
			{
				ReleaseGptSummon(Enemy, State, World, Info, Player->GetActorLocation());
				EndGptWarning(State);
				EnterGptRecover(State, EGptSkillPhase::SummonRecover);
			}
			break;
		case EGptSkillPhase::FanRecover:
		case EGptSkillPhase::ChargeRecover:
		case EGptSkillPhase::SummonRecover:
			if (State.PhaseRemaining <= 0.0)
			{
				State.Phase = EGptSkillPhase::Idle;
				State.PhaseRemaining = 0.0;
				State.PhaseDuration = 0.0;
				TryStartGptSkill(Enemy, State, Cfg, World, Player->GetActorLocation(), Info.ContactRadius.Get(Enemy));
			}
			break;
		default:
			break;
		}
		return State.Phase;
	}

	bool ApplyGenericEnemyContact(AActor* Enemy, const FEnemyClassInfo& Info, UObject* GameMode, double FlatDistance, double DeltaSeconds)
	{
		bool bApplied = false;
		const double ContactRadius = Info.ContactRadius.Get(Enemy);
		const double ContactDamage = Info.ContactDamage.Get(Enemy);
		const double ContactInterval = Info.ContactInterval.Get(Enemy);
		double ContactCooldown = Info.ContactCooldown.Get(Enemy);
		if (FlatDistance <= ContactRadius)
		{
			if (ContactCooldown <= 0.0)
			{
				if (ContactDamage > 0.0)
				{
					CallApplyPlayerDamage(GameMode, ContactDamage);
					bApplied = true;
				}
				ContactCooldown = ContactInterval;
			}
			else
			{
				ContactCooldown -= DeltaSeconds;
			}
			Info.ContactCooldown.Set(Enemy, ContactCooldown);
		}
		return bApplied;
	}

	void ClampEnemyToArena(AActor* Enemy)
	{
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
	}

	const double R8MidBossHealth[5] = {700.0, 1100.0, 1700.0, 13000.0, 20000.0};
	const double R8MidBossScale[5] = {1.12, 1.24, 1.37, 1.48, 1.60};
	const double R8MidBossSpeed[5] = {125.0, 132.0, 138.0, 144.0, 150.0};
	const double R8FinalBossScale = 1.72;
	const double R8FinalLaserLength = 2600.0;
	const double R8FinalLaserWidth = 90.0;
	constexpr double R8FinalMuzzleOffset = 70.0;
	constexpr double R8RangedMuzzleOffset = 45.0;
	const double R8FinalRingRange = 1500.0;
	const int32 R8FinalRingProjectileCount = 12;
	const FLinearColor R8MidBossColors[5] = {
		FLinearColor(0.20f, 0.85f, 1.00f),
		FLinearColor(0.12f, 0.18f, 0.95f),
		FLinearColor(1.00f, 0.60f, 0.06f),
		FLinearColor(1.00f, 0.16f, 0.18f),
		FLinearColor(0.62f, 0.18f, 1.00f)
	};
	const FLinearColor R8FinalBossColor(0.55f, 0.24f, 0.02f);

	int32 R8GrowthBucket(double Elapsed)
	{
		if (Elapsed < 60.0)
		{
			return 0;
		}
		return FMath::Clamp(FMath::FloorToInt((Elapsed - 60.0) / 43.0), 0, 5);
	}

	double R8GrowthHealthScale(int32 Bucket)
	{
		const double Step = static_cast<double>(FMath::Max(0, Bucket));
		return 1.0 + 0.02 * Step * (Step + 1.0);
	}

	double R8GrowthDamageScale(int32 Bucket)
	{
		const double Step = static_cast<double>(FMath::Max(0, Bucket));
		return 1.0 + 0.01 * Step * (Step + 1.0);
	}

	void R8SetNumber(UObject* Object, const TCHAR* Field, double Value)
	{
		if (!Object)
		{
			return;
		}
		FNumValue Number;
		Number.Resolve(Object->GetClass(), Field);
		Number.Set(Object, Value);
	}

	void R8AttachBossLabel(AActor* Boss, const FString& LabelText, double Scale)
	{
		if (!Boss || !Boss->GetRootComponent())
		{
			return;
		}
		// Boss health already lives in the screen HUD. The generic overhead
		// widget intersects a scaled head when seen from the harbor camera.
		if (const FObjectPropertyBase* BarField = FindFProperty<FObjectPropertyBase>(Boss->GetClass(), TEXT("HPBarActor")))
		{
			AActor* Bar = Cast<AActor>(BarField->GetObjectPropertyValue_InContainer(Boss));
			if (IsValid(Bar))
			{
				if (UWidgetComponent* Widget = Bar->FindComponentByClass<UWidgetComponent>())
				{
					Widget->SetHiddenInGame(true);
				}
			}
		}
		UTextRenderComponent* Label = NewObject<UTextRenderComponent>(Boss);
		if (!Label)
		{
			return;
		}
		Label->SetText(FText::FromString(LabelText));
		Label->SetTextRenderColor(FColor(255, 230, 110));
		Label->SetHorizontalAlignment(EHTA_Center);
		Label->SetVerticalAlignment(EVRTA_TextCenter);
		Label->SetWorldSize(static_cast<float>(52.0 / FMath::Max(Scale, 0.5)));
		Label->SetupAttachment(Boss->GetRootComponent());
		Label->SetRelativeLocation(FVector(0.0, 0.0, 250.0 / FMath::Max(Scale, 0.5)));
		Label->SetUsingAbsoluteRotation(true);
		Label->RegisterComponent();
		Label->SetWorldRotation(FRotator(75.0, 180.0, 0.0));
	}

	void AttachHarborCrown(AActor* Boss)
	{
		UBigFishBodyMotionComponent* Body = Boss->FindComponentByClass<UBigFishBodyMotionComponent>();
		const FName Socket(TEXT("Crown"));
		if (!Body || !Body->DoesSocketExist(Socket))
		{
			return;
		}
		if (UStaticMesh* Asset = Cast<UStaticMesh>(UBigFishRunLibrary::GetPrewarmedCombatAsset(Boss, TEXT("/Game/Game/Harbor/SM_HarborCrest.SM_HarborCrest"))))
		{
			UStaticMeshComponent* Crown = NewObject<UStaticMeshComponent>(Boss, TEXT("HarborCrown"));
			Crown->SetupAttachment(Body, Socket);
			Crown->SetStaticMesh(Asset);
			Crown->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Crown->SetCanEverAffectNavigation(false);
			Crown->SetCastShadow(false);
			Crown->RegisterComponent();
			Crown->SetWorldRotation(Body->GetComponentRotation() + FRotator(0, 180, 0));
			Crown->SetRelativeScale3D(FVector(.41));
		}
	}

	UMaterialInstanceDynamic* R8TintEnemyBody(AActor* Enemy, const FLinearColor& Color)
	{
		if (!Enemy)
		{
			return nullptr;
		}
		UPrimitiveComponent* Body = FindEnemyHitBody(Enemy);
		if (!IsValid(Body))
		{
			return nullptr;
		}
		FHitFlashState* FlashState = HitFlashStates().Find(Enemy);
		const bool bFlashing = FlashState && FlashState->bFlashing;
		UMaterialInterface* BaseMaterial = bFlashing ? FlashState->OriginalMaterial.Get() : Body->GetMaterial(0);
		if (Enemy->FindComponentByClass<UBigFishBodyMotionComponent>())
		{
			if (UMaterialInterface* Regalia = Cast<UMaterialInterface>(UBigFishRunLibrary::GetPrewarmedCombatAsset(Enemy, TEXT("/Game/Game/Harbor/M_HarborRegalia.M_HarborRegalia"))))
			{
				BaseMaterial = Regalia;
			}
		}
		if (!BaseMaterial)
		{
			return nullptr;
		}
		UMaterialInstanceDynamic* Tint = UMaterialInstanceDynamic::Create(BaseMaterial, Enemy);
		if (!Tint)
		{
			return nullptr;
		}
		Tint->SetVectorParameterValue(TEXT("BaseColorFactor"), Color);
		if (bFlashing)
		{
			FlashState->OriginalMaterial = Tint;
		}
		else
		{
			Body->SetMaterial(0, Tint);
		}
		return Tint;
	}

	void R8ApplySmallGrowth(AActor* Enemy, const FEnemyClassInfo& Info, double Elapsed)
	{
		const int32 Bucket = R8GrowthBucket(Elapsed);
		if (Bucket <= 0 || !Enemy)
		{
			return;
		}
		const double MaxHealth = Info.MaxHealth.Get(Enemy);
		const double Health = Info.Health.Get(Enemy);
		if (MaxHealth <= 0.0)
		{
			return;
		}
		const double HealthScale = R8GrowthHealthScale(Bucket);
		Info.MaxHealth.Set(Enemy, MaxHealth * HealthScale);
		Info.Health.Set(Enemy, FMath::Max(0.0, Health) * HealthScale);
		if (Info.ContactDamage.IsValid())
		{
			Info.ContactDamage.Set(Enemy, Info.ContactDamage.Get(Enemy) * R8GrowthDamageScale(Bucket));
		}
	}

	void R8SpawnEnemyShot(UWorld* World, UClass* ProjectileClass, const FVector& Origin, const FVector& Direction, double Speed, double Range, double Radius, double Damage, bool bBossShot = false)
	{
		if (!World || !ProjectileClass || Direction.IsNearlyZero())
		{
			return;
		}
		UBigFishRunLibrary::RequestEnemyShot(World, ProjectileClass, Origin, Direction, Speed, Range, Radius, Damage, bBossShot);
	}

	UClass* R8ConfiguredWarningClass(AGameModeBase* GameMode)
	{
		static TWeakObjectPtr<UClass> Cached;
		if (!Cached.IsValid())
		{
			Cached = ReadGptClass(ReadGptConfigCDO(GameMode), TEXT("GptWarningActorClass"));
		}
		return Cached.Get();
	}

	UClass* R8ConfiguredProjectileClass(AGameModeBase* GameMode)
	{
		static TWeakObjectPtr<UClass> Cached;
		if (!Cached.IsValid())
		{
			Cached = ReadGptClass(ReadGptConfigCDO(GameMode), TEXT("GptFanProjectileClass"));
		}
		return Cached.Get();
	}

	enum class ER8FinalPhase : uint8
	{
		Idle,
		LaserWindup,
		LaserFire,
		LaserRecover,
		RingWindup,
		RingRecover
	};

	struct FR8FinalBossState
	{
		ER8FinalPhase Phase = ER8FinalPhase::Idle;
		double PhaseRemaining = 0.0;
		double PhaseDuration = 0.0;
		double RingCooldown = 0.0;
		double LaserCooldown = 0.0;
		double EnrageRate = 1.0;
		FVector LaserDirection = FVector::ZeroVector;
		TWeakObjectPtr<AActor> Warning;
		TWeakObjectPtr<ABigFishLaserBeam> Beam;
		bool bLaserHit = false;
		bool bEnraged = false;
		bool bInitialized = false;
	};

	TMap<TWeakObjectPtr<AActor>, FR8FinalBossState>& R8FinalBossStates()
	{
		static TMap<TWeakObjectPtr<AActor>, FR8FinalBossState> States;
		return States;
	}

	void R8EndFinalWarning(FR8FinalBossState& State)
	{
		if (ABigFishGptSkillWarning* Warning = Cast<ABigFishGptSkillWarning>(State.Warning.Get()))
		{
			Warning->FinishGptWarning();
		}
		State.Warning.Reset();
	}

	void R8CleanupFinalState(FR8FinalBossState& State)
	{
		R8EndFinalWarning(State);
		if (ABigFishLaserBeam* Beam = State.Beam.Get())
		{
			Beam->Destroy();
		}
		State.Beam.Reset();
		State.bLaserHit = false;
	}

	void R8EndFinalState(AActor* Enemy)
	{
		if (FR8FinalBossState* State = R8FinalBossStates().Find(Enemy))
		{
			R8CleanupFinalState(*State);
			R8FinalBossStates().Remove(Enemy);
		}
		ClearEnemyAttackPose(Enemy);
	}

	void R8SweepFinalStates()
	{
		for (auto It = R8FinalBossStates().CreateIterator(); It; ++It)
		{
			AActor* Boss = It.Key().Get();
			if (IsValid(Boss) && !Boss->IsActorBeingDestroyed())
			{
				continue;
			}
			R8CleanupFinalState(It.Value());
			It.RemoveCurrent();
		}
	}

	bool R8BeginFinalLaser(AActor* Enemy, FR8FinalBossState& State, const FGptSkillConfig& Cfg, UWorld* World, const FVector& AimDirection)
	{
		ABigFishGptSkillWarning* Warning = SpawnGptWarning(World, Cfg.WarningClass, EGptSkillWarningShape::Charge, Enemy->GetActorLocation(), AimDirection, R8FinalLaserLength, 0.0, 1.0, 0, {0.0, R8FinalLaserWidth, true});
		if (!Warning)
		{
			return false;
		}
		FaceGptDirection(Enemy, AimDirection);
		State.Phase = ER8FinalPhase::LaserWindup;
		State.PhaseRemaining = 1.0;
		State.PhaseDuration = 1.0;
		State.LaserDirection = AimDirection;
		State.Warning = Warning;
		State.LaserCooldown = 6.5;
		return true;
	}

	bool R8BeginFinalRing(AActor* Enemy, FR8FinalBossState& State, const FGptSkillConfig& Cfg, UWorld* World)
	{
		ABigFishGptSkillWarning* Warning = SpawnGptWarning(World, Cfg.WarningClass, EGptSkillWarningShape::Ring, Enemy->GetActorLocation(), FVector::ZeroVector, R8FinalRingRange, 0.0, 0.8, R8FinalRingProjectileCount, {R8FinalMuzzleOffset});
		if (!Warning)
		{
			return false;
		}
		State.Phase = ER8FinalPhase::RingWindup;
		State.PhaseRemaining = 0.8;
		State.PhaseDuration = 0.8;
		State.Warning = Warning;
		State.RingCooldown = 4.5;
		return true;
	}

	void R8ReleaseFinalRing(AActor* Enemy, UWorld* World, const FGptSkillConfig& Cfg)
	{
		UClass* ProjectileClass = R8ConfiguredProjectileClass(Cast<AGameModeBase>(UGameplayStatics::GetGameMode(World)));
		if (!ProjectileClass)
		{
			return;
		}
		const FVector Origin = Enemy->GetActorLocation();
		for (int32 Index = 0; Index < R8FinalRingProjectileCount; ++Index)
		{
			const double Angle = 2.0 * UE_PI * static_cast<double>(Index) / static_cast<double>(R8FinalRingProjectileCount);
			const FVector Direction(FMath::Cos(Angle), FMath::Sin(Angle), 0.0);
			R8SpawnEnemyShot(World, ProjectileClass, Origin + Direction * R8FinalMuzzleOffset, Direction, 460.0, R8FinalRingRange, 26.0, 2.0, true);
		}
	}

	ER8FinalPhase R8TickFinalBossState(AActor* Enemy, AGameModeBase* GameMode, UWorld* World, const APawn* Player, const FEnemyClassInfo& Info, double DeltaSeconds)
	{
		if (!IsValid(Enemy) || !Player || !World || !GameMode)
		{
			return ER8FinalPhase::Idle;
		}
		const double Health = Info.Health.Get(Enemy);
		const double MaxHealth = Info.MaxHealth.Get(Enemy);
		const bool bHasHealth = Info.Health.IsValid() && Info.MaxHealth.IsValid() && MaxHealth > 0.0;
		if (bHasHealth && Health <= 0.0)
		{
			R8EndFinalState(Enemy);
			return ER8FinalPhase::Idle;
		}
		FR8FinalBossState& State = R8FinalBossStates().FindOrAdd(Enemy);
		if (!State.bInitialized)
		{
			State.bInitialized = true;
			State.LaserCooldown = 0.8;
			State.RingCooldown = 1.8;
			double FinalBossHealth = 0.0;
			if (ReadGptDouble(ReadGptConfigCDO(GameMode), TEXT("GptMaxHealth"), FinalBossHealth) && FinalBossHealth > 0.0)
			{
				R8SetNumber(Enemy, TEXT("MaxHealth"), FinalBossHealth);
				R8SetNumber(Enemy, TEXT("Health"), FinalBossHealth);
			}
			Enemy->SetActorScale3D(FVector(R8FinalBossScale));
			R8TintEnemyBody(Enemy, R8FinalBossColor);
			AttachHarborCrown(Enemy);
			R8AttachBossLabel(Enemy, TEXT("FINAL"), R8FinalBossScale);
		}
		if (bHasHealth && !State.bEnraged && Health <= MaxHealth * 0.5)
		{
			State.bEnraged = true;
			State.EnrageRate = 1.0 / 0.7;
		}
		const double CooldownRate = State.bEnraged ? State.EnrageRate : 1.0;
		State.LaserCooldown = FMath::Max(0.0, State.LaserCooldown - DeltaSeconds * CooldownRate);
		State.RingCooldown = FMath::Max(0.0, State.RingCooldown - DeltaSeconds * CooldownRate);
		const FGptSkillConfig& Cfg = GetCachedGptSkillConfig(ReadGptConfigCDO(GameMode), World);
		const FVector PlayerLocation = Player->GetActorLocation();
		const FVector Origin = Enemy->GetActorLocation();
		if (State.Phase == ER8FinalPhase::Idle)
		{
			if (State.LaserCooldown <= 0.0 && R8BeginFinalLaser(Enemy, State, Cfg, World, GptAimDirection(Enemy, Origin, PlayerLocation)))
			{
				return State.Phase;
			}
			if (State.RingCooldown <= 0.0 && R8BeginFinalRing(Enemy, State, Cfg, World))
			{
				return State.Phase;
			}
			return ER8FinalPhase::Idle;
		}
		State.PhaseRemaining -= DeltaSeconds;
		if (ABigFishGptSkillWarning* Warning = Cast<ABigFishGptSkillWarning>(State.Warning.Get()))
		{
			Warning->UpdateGptWarning(State.PhaseDuration - FMath::Max(State.PhaseRemaining, 0.0), State.PhaseDuration);
		}
		switch (State.Phase)
		{
		case ER8FinalPhase::LaserWindup:
			if (State.PhaseRemaining <= 0.0)
			{
				R8EndFinalWarning(State);
				State.Phase = ER8FinalPhase::LaserFire;
				State.PhaseRemaining = 0.25;
				State.PhaseDuration = 0.25;
				State.bLaserHit = false;
				FActorSpawnParameters Params;
				Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
				ABigFishLaserBeam* Beam = World->SpawnActor<ABigFishLaserBeam>(ABigFishLaserBeam::StaticClass(), Origin, State.LaserDirection.Rotation(), Params);
				if (Beam)
				{
					Beam->BeginLaserBeam(Origin, State.LaserDirection, R8FinalLaserLength, R8FinalLaserWidth, 0.25);
					State.Beam = Beam;
				}
			}
			break;
		case ER8FinalPhase::LaserFire:
			if (!State.bLaserHit)
			{
				const FVector PlayerLoc = Player->GetActorLocation();
				const FVector End = Origin + State.LaserDirection * R8FinalLaserLength;
				const FVector Closest = FMath::ClosestPointOnSegment(PlayerLoc, Origin, End);
				const FVector Offset(Closest.X - PlayerLoc.X, Closest.Y - PlayerLoc.Y, 0.0);
				if (Offset.SizeSquared() <= FMath::Square(R8FinalLaserWidth * 0.5))
				{
					CallApplyPlayerDamage(GameMode, 4.0);
					State.bLaserHit = true;
				}
			}
			if (State.PhaseRemaining <= 0.0)
			{
				if (ABigFishLaserBeam* Beam = State.Beam.Get())
				{
					Beam->Destroy();
				}
				State.Beam.Reset();
				State.Phase = ER8FinalPhase::LaserRecover;
				State.PhaseRemaining = 0.35;
				State.PhaseDuration = 0.35;
			}
			break;
		case ER8FinalPhase::RingWindup:
			if (State.PhaseRemaining <= 0.0)
			{
				R8EndFinalWarning(State);
				R8ReleaseFinalRing(Enemy, World, Cfg);
				State.Phase = ER8FinalPhase::RingRecover;
				State.PhaseRemaining = 0.35;
				State.PhaseDuration = 0.35;
			}
			break;
		case ER8FinalPhase::LaserRecover:
		case ER8FinalPhase::RingRecover:
			if (State.PhaseRemaining <= 0.0)
			{
				State.Phase = ER8FinalPhase::Idle;
				State.PhaseRemaining = 0.0;
			}
			break;
		default:
			break;
		}
		return State.Phase;
	}

	EEnemyAttackPoseStyle R8FinalAttackPoseStyle(ER8FinalPhase Phase)
	{
		if (Phase == ER8FinalPhase::LaserWindup || Phase == ER8FinalPhase::RingWindup)
		{
			return EEnemyAttackPoseStyle::Cast;
		}
		if (Phase == ER8FinalPhase::LaserFire)
		{
			return EEnemyAttackPoseStyle::Lunge;
		}
		if (Phase == ER8FinalPhase::LaserRecover || Phase == ER8FinalPhase::RingRecover)
		{
			return EEnemyAttackPoseStyle::Contact;
		}
		return EEnemyAttackPoseStyle::None;
	}

	enum class ER8RangedRole : uint8
	{
		None,
		Sniper,
		Fan
	};

	struct FR8RangedRoleInfo
	{
		const TCHAR* Tag;
		EGptSkillWarningShape WarningShape;
		int32 ProjectileCount;
		double CooldownInterval;
		double Windup;
		double WarningRange;
		double WarningSpread;
		double ProjectileSpeed;
		double ProjectileRange;
		double ProjectileRadius;
		double ProjectileDamage;
		double MinDistance;
		double MaxDistance;
		double MoveSpeed;
		double InitialCooldown;
		double HealthScale;
	};

	const FR8RangedRoleInfo& R8RangedRoleInfo(ER8RangedRole Role)
	{
		static const FR8RangedRoleInfo Infos[] = {
			{nullptr, EGptSkillWarningShape::Charge, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0},
			{TEXT("R8RangedSniper"), EGptSkillWarningShape::Charge, 1, 2.4, 0.55, 1000.0, 0.0, 520.0, 1000.0, 24.0, 1.0, 520.0, 720.0, 175.0, 1.2, 0.75},
			{TEXT("R8RangedFan"), EGptSkillWarningShape::Fan, 3, 3.2, 0.65, 900.0, 34.0, 420.0, 900.0, 24.0, 1.0, 380.0, 560.0, 125.0, 1.5, 1.25}
		};
		const uint8 Index = static_cast<uint8>(Role);
		return Infos[Index < UE_ARRAY_COUNT(Infos) ? Index : 0];
	}

	ER8RangedRole R8RangedRole(const AActor* Enemy)
	{
		if (!Enemy)
		{
			return ER8RangedRole::None;
		}
		static const FName RangedSniperTag(TEXT("R8RangedSniper"));
		static const FName RangedFanTag(TEXT("R8RangedFan"));
		if (Enemy->ActorHasTag(RangedSniperTag))
		{
			return ER8RangedRole::Sniper;
		}
		if (Enemy->ActorHasTag(RangedFanTag))
		{
			return ER8RangedRole::Fan;
		}
		return ER8RangedRole::None;
	}

	void R8TryConvertRanged(AActor* Enemy, UWorld* World, UBigFishRunUpgradeState* State, double Elapsed)
	{
		if (!Enemy || !World || !State || Elapsed < 48.0)
		{
			return;
		}
		for (auto It = State->R8RangedActors.CreateIterator(); It; ++It)
		{
			if (!IsValid(It->Get()))
			{
				It.RemoveCurrent();
			}
		}
		if (State->R8RangedActors.Num() >= 40)
		{
			return;
		}
		const double Progress = FMath::Clamp((Elapsed - 48.0) / 96.0, 0.0, 1.0);
		State->R8RangedSpawnCredit += 0.25 * Progress;
		if (State->R8RangedSpawnCredit < 1.0)
		{
			return;
		}
		State->R8RangedSpawnCredit -= 1.0;
		const ER8RangedRole Role = (State->R8RangedConverted % 2) == 0 ? ER8RangedRole::Sniper : ER8RangedRole::Fan;
		State->R8RangedConverted += 1;
		const FR8RangedRoleInfo& RoleInfo = R8RangedRoleInfo(Role);
		Enemy->Tags.Add(FName(RoleInfo.Tag));
		const FEnemyClassInfo* EnemyInfo = GetEnemyClassInfo(Enemy->GetClass());
		const double MaxHealth = EnemyInfo->MaxHealth.Get(Enemy);
		if (MaxHealth > 0.0)
		{
			EnemyInfo->MaxHealth.Set(Enemy, MaxHealth * RoleInfo.HealthScale);
			EnemyInfo->Health.Set(Enemy, FMath::Max(0.0, EnemyInfo->Health.Get(Enemy)) * RoleInfo.HealthScale);
		}
		State->R8RangedActors.Add(Enemy);
	}

	struct FR8RangedState
	{
		double Cooldown = 0.0;
		double WindupRemaining = 0.0;
		double DamageFactor = 1.0;
		FVector AimDirection = FVector::ZeroVector;
		TWeakObjectPtr<AActor> Warning;
		bool bWinding = false;
		bool bInitialized = false;
	};

	TMap<TWeakObjectPtr<AActor>, FR8RangedState>& R8RangedStates()
	{
		static TMap<TWeakObjectPtr<AActor>, FR8RangedState> States;
		return States;
	}

	void R8SweepRangedStates()
	{
		for (auto It = R8RangedStates().CreateIterator(); It; ++It)
		{
			AActor* Enemy = It.Key().Get();
			if (IsValid(Enemy) && !Enemy->IsActorBeingDestroyed())
			{
				continue;
			}
			if (ABigFishGptSkillWarning* Warning = Cast<ABigFishGptSkillWarning>(It.Value().Warning.Get()))
			{
				Warning->FinishGptWarning();
			}
			It.RemoveCurrent();
		}
	}

	void R8TickRangedEnemy(AActor* Enemy, AGameModeBase* GameMode, UWorld* World, const APawn* Player, const FEnemyClassInfo& Info, ER8RangedRole Role, double Elapsed, double DeltaSeconds)
	{
		const FR8RangedRoleInfo& RoleInfo = R8RangedRoleInfo(Role);
		FR8RangedState& State = R8RangedStates().FindOrAdd(Enemy);
		if (!State.bInitialized)
		{
			State.bInitialized = true;
			State.Cooldown = RoleInfo.InitialCooldown;
			State.DamageFactor = R8GrowthDamageScale(R8GrowthBucket(Elapsed));
		}
		if (State.bWinding)
		{
			State.WindupRemaining -= DeltaSeconds;
			if (ABigFishGptSkillWarning* Warning = Cast<ABigFishGptSkillWarning>(State.Warning.Get()))
			{
				Warning->UpdateGptWarning(RoleInfo.Windup - FMath::Max(State.WindupRemaining, 0.0), RoleInfo.Windup);
			}
			if (State.WindupRemaining > 0.0)
			{
				return;
			}
			if (ABigFishGptSkillWarning* Warning = Cast<ABigFishGptSkillWarning>(State.Warning.Get()))
			{
				Warning->FinishGptWarning();
			}
			State.Warning.Reset();
			State.bWinding = false;
			UClass* ProjectileClass = R8ConfiguredProjectileClass(GameMode);
			if (ProjectileClass)
			{
				const FVector Origin = Enemy->GetActorLocation();
				const double Spread = RoleInfo.WarningSpread;
				for (int32 Index = 0; Index < RoleInfo.ProjectileCount; ++Index)
				{
					const double Side = RoleInfo.ProjectileCount > 1
						? (static_cast<double>(Index) - 0.5 * static_cast<double>(RoleInfo.ProjectileCount - 1)) * (Spread / static_cast<double>(RoleInfo.ProjectileCount - 1))
						: 0.0;
					const FVector ShotDirection = Side != 0.0
						? UBigFishWeaponLibrary::GetOpeningShotDirection(State.AimDirection, static_cast<float>(Side))
						: State.AimDirection;
					R8SpawnEnemyShot(World, ProjectileClass, Origin + ShotDirection * R8RangedMuzzleOffset, ShotDirection, RoleInfo.ProjectileSpeed, RoleInfo.ProjectileRange, RoleInfo.ProjectileRadius, RoleInfo.ProjectileDamage * State.DamageFactor);
				}
			}
			State.Cooldown = RoleInfo.CooldownInterval - RoleInfo.Windup;
			return;
		}
		const FVector PlayerLocation = Player->GetActorLocation();
		const FVector Before = Enemy->GetActorLocation();
		FVector ToPlayer(PlayerLocation.X - Before.X, PlayerLocation.Y - Before.Y, 0.0);
		const double Distance = ToPlayer.Size();
		const FVector Direction = Distance > KINDA_SMALL_NUMBER ? ToPlayer / Distance : FVector::ZeroVector;
		double MoveSign = 0.0;
		if (Distance < RoleInfo.MinDistance)
		{
			MoveSign = -1.0;
		}
		else if (Distance > RoleInfo.MaxDistance)
		{
			MoveSign = 1.0;
		}
		FVector Location = Before;
		if (MoveSign != 0.0 && Distance > KINDA_SMALL_NUMBER)
		{
			Location += Direction * (MoveSign * RoleInfo.MoveSpeed * DeltaSeconds);
			const double Limit = AArenaWallSkin::HalfExtent - 50.0;
			Location.X = FMath::Clamp(Location.X, -Limit, Limit);
			Location.Y = FMath::Clamp(Location.Y, -Limit, Limit);
			SetEnemyRootTransform(Enemy, Location, nullptr);
		}
		if (Distance > KINDA_SMALL_NUMBER)
		{
			const double DesiredYaw = Direction.Rotation().Yaw - 90.0;
			const double CurrentYaw = Enemy->GetActorRotation().Yaw;
			if (FMath::Abs(FRotator::NormalizeAxis(DesiredYaw - CurrentYaw)) > 0.5)
			{
				const FRotator NewRotation(0.0, DesiredYaw, 0.0);
				SetEnemyRootTransform(Enemy, Enemy->GetActorLocation(), &NewRotation);
			}
		}
		State.Cooldown = FMath::Max(0.0, State.Cooldown - DeltaSeconds);
		if (State.Cooldown > 0.0 || Distance <= KINDA_SMALL_NUMBER)
		{
			return;
		}
		UClass* WarningClass = R8ConfiguredWarningClass(GameMode);
		if (!WarningClass)
		{
			State.Cooldown = 1.0;
			return;
		}
		ABigFishGptSkillWarning* Warning = SpawnGptWarning(World, WarningClass, RoleInfo.WarningShape, Enemy->GetActorLocation(), Direction, RoleInfo.WarningRange, RoleInfo.WarningSpread, RoleInfo.Windup, RoleInfo.ProjectileCount, {R8RangedMuzzleOffset});
		if (Warning)
		{
			Warning->HideWarningVisuals();
			State.AimDirection = Direction;
			State.WindupRemaining = RoleInfo.Windup;
			State.Warning = Warning;
			State.bWinding = true;
		}
		else
		{
			if (!GWarningSpawnDeferred)
			{
				State.Cooldown = 1.0;
			}
		}
	}

	UClass* R8EnemyClass(UWorld* World)
	{
		return Cast<UClass>(UBigFishRunLibrary::GetPrewarmedCombatAsset(World, TEXT("/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C")));
	}

	UClass* R8XPGemClass(UWorld* World)
	{
		return Cast<UClass>(UBigFishRunLibrary::GetPrewarmedCombatAsset(World, TEXT("/Game/Game/Pickups/BP_XPGem.BP_XPGem_C")));
	}

	void R8SpawnExtraXP(UWorld* World, const FVector& Location, int32 Count)
	{
		UClass* GemClass = R8XPGemClass(World);
		if (!World || !GemClass || Count <= 0)
		{
			return;
		}
		for (int32 Index = 0; Index < Count; ++Index)
		{
			const double Angle = 2.0 * UE_PI * static_cast<double>(Index) / static_cast<double>(Count);
			const double Radius = 55.0 + 35.0 * static_cast<double>(Index % 3);
			const FVector GemLocation(Location.X + FMath::Cos(Angle) * Radius, Location.Y + FMath::Sin(Angle) * Radius, Location.Z);
			UBigFishRunLibrary::AcquireXPGem(World, GemClass, FTransform(FRotator::ZeroRotator, GemLocation));
		}
	}

	bool R8SpawnMidBoss(UWorld* World, const APawn* Player, UBigFishRunUpgradeState* State, int32 Index)
	{
		UClass* EnemyClass = R8EnemyClass(World);
		if (!EnemyClass || !Player || !State || Index < 0 || Index >= 5)
		{
			return false;
		}
		const FVector PlayerLocation = Player->GetActorLocation();
		const double Angle = (45.0 + 67.0 * static_cast<double>(Index)) * UE_PI / 180.0;
		FVector Location(PlayerLocation.X + FMath::Cos(Angle) * 900.0, PlayerLocation.Y + FMath::Sin(Angle) * 900.0, 0.0);
		const double Limit = AArenaWallSkin::HalfExtent - 250.0;
		Location.X = FMath::Clamp(Location.X, -Limit, Limit);
		Location.Y = FMath::Clamp(Location.Y, -Limit, Limit);
		const FVector ToPlayer(PlayerLocation.X - Location.X, PlayerLocation.Y - Location.Y, 0.0);
		const double FaceYaw = ToPlayer.SizeSquared() > KINDA_SMALL_NUMBER ? ToPlayer.Rotation().Yaw - 90.0 : 0.0;
		UBigFishActorPoolSubsystem* Pool = World->GetSubsystem<UBigFishActorPoolSubsystem>();
		if (!Pool)
		{
			return false;
		}
		TWeakObjectPtr<UBigFishRunUpgradeState> WeakState(State);
		const FTransform BossTransform(FRotator(0.0, FaceYaw, 0.0), Location);
		return Pool->RequestEnemySpawn(EnemyClass, BossTransform, [WeakState, Index](AActor* Boss)
		{
			if (!IsValid(Boss))
			{
				return;
			}
			Boss->Tags.Add(FName(*FString::Printf(TEXT("R8MidBoss%d"), Index + 1)));
			Boss->SetActorScale3D(FVector(R8MidBossScale[Index]));
			R8TintEnemyBody(Boss, R8MidBossColors[Index]);
			R8SetNumber(Boss, TEXT("MaxHealth"), R8MidBossHealth[Index]);
			R8SetNumber(Boss, TEXT("Health"), R8MidBossHealth[Index]);
			R8SetNumber(Boss, TEXT("MoveSpeed"), R8MidBossSpeed[Index]);
			static const TCHAR* TierLabels[5] = {TEXT("BOSS I"), TEXT("BOSS II"), TEXT("BOSS III"), TEXT("BOSS IV"), TEXT("BOSS V")};
			R8AttachBossLabel(Boss, TierLabels[Index], R8MidBossScale[Index]);
			if (UBigFishRunUpgradeState* TrackedState = WeakState.Get())
			{
				TrackedState->R8MidBossLastPositions.Add(Boss, Boss->GetActorLocation());
			}
		});
	}

	void R8TickBossTimeline(UWorld* World, const APawn* Player, UBigFishRunUpgradeState* State, double Elapsed)
	{
		if (!World || !Player || !State)
		{
			return;
		}
		for (auto It = State->R8MidBossLastPositions.CreateIterator(); It; ++It)
		{
			AActor* Boss = It.Key().Get();
			if (IsValid(Boss) && !Boss->IsActorBeingDestroyed())
			{
				It.Value() = Boss->GetActorLocation();
				continue;
			}
			const FVector DeathLocation = It.Value();
			It.RemoveCurrent();
			R8SpawnExtraXP(World, DeathLocation, 19);
		}
		for (auto It = State->R8RangedActors.CreateIterator(); It; ++It)
		{
			if (!IsValid(It->Get()))
			{
				It.RemoveCurrent();
			}
		}
		static const double SpawnTimes[5] = {60.0, 120.0, 180.0, 240.0, 300.0};
		while (State->R8MidBossSpawned < 5 && Elapsed >= SpawnTimes[State->R8MidBossSpawned])
		{
			if (!R8SpawnMidBoss(World, Player, State, State->R8MidBossSpawned))
			{
				break;
			}
			State->R8MidBossSpawned += 1;
		}
	}
}

void UBigFishRunLibrary::TickEnemy(AActor* Enemy, double DeltaSeconds)
{
	if (!IsValid(Enemy) || DeltaSeconds <= 0.0)
	{
		return;
	}
	static uint64 LastEnemyStateSweepFrame = MAX_uint64;
	if (LastEnemyStateSweepFrame != GFrameCounter)
	{
		LastEnemyStateSweepFrame = GFrameCounter;
		if (!HitFlashStates().IsEmpty())
		{
			SweepDestroyedHitFlash();
		}
		if (!GptSkillStates().IsEmpty())
		{
			SweepGptSkillStates();
		}
		if (!R8FinalBossStates().IsEmpty())
		{
			R8SweepFinalStates();
		}
		if (!R8RangedStates().IsEmpty())
		{
			R8SweepRangedStates();
		}
		if (!EnemyAttackPoseStates().IsEmpty())
		{
			SweepDestroyedEnemyAttackPoses();
		}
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
	const double Elapsed = ReadGameElapsed(GameMode);

	const bool bFinalBoss = Info->FinalBossProperty && Info->FinalBossProperty->GetPropertyValue_InContainer(Enemy);
	const int32 R8Tier = R8MidBossTier(Enemy);
	if (!bFinalBoss && R8Tier == 0)
	{
		static const FName GrownTag(TEXT("R8Grown"));
		if (!Enemy->ActorHasTag(GrownTag))
		{
			R8ApplySmallGrowth(Enemy, *Info, Elapsed);
			Enemy->Tags.Add(GrownTag);
			if (UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>())
			{
				R8TryConvertRanged(Enemy, World, State, Elapsed);
			}
		}
		const ER8RangedRole RangedRole = R8RangedRole(Enemy);
		if (RangedRole != ER8RangedRole::None)
		{
			R8TickRangedEnemy(Enemy, GameMode, World, Player, *Info, RangedRole, Elapsed, DeltaSeconds);
			ClampEnemyToArena(Enemy);
			TickEnemyAnim(Enemy, *Info, DeltaSeconds);
			return;
		}
	}
	EGptSkillPhase BossPhase = EGptSkillPhase::Idle;
	ER8FinalPhase FinalPhase = ER8FinalPhase::Idle;
	if (R8Tier > 0)
	{
		BossPhase = TickGptSkillState(Enemy, GameMode, World, Player, *Info, DeltaSeconds);
		if (BossPhase == EGptSkillPhase::Idle)
		{
			ClearEnemyAttackPose(Enemy);
		}
		else if (const FGptSkillState* SkillState = GptSkillStates().Find(Enemy))
		{
			SyncEnemyAttackPose(Enemy, GptAttackPoseStyle(BossPhase), SkillState->PhaseRemaining, SkillState->PhaseDuration);
		}
	}
	else if (bFinalBoss)
	{
		FinalPhase = R8TickFinalBossState(Enemy, GameMode, World, Player, *Info, DeltaSeconds);
		if (FinalPhase == ER8FinalPhase::Idle)
		{
			ClearEnemyAttackPose(Enemy);
		}
		else if (const FR8FinalBossState* FinalState = R8FinalBossStates().Find(Enemy))
		{
			SyncEnemyAttackPose(Enemy, R8FinalAttackPoseStyle(FinalPhase), FinalState->PhaseRemaining, FinalState->PhaseDuration);
		}
	}
	if (BossPhase != EGptSkillPhase::Idle || FinalPhase != ER8FinalPhase::Idle)
	{
		const bool bChargePhase = BossPhase == EGptSkillPhase::ChargeWindup || BossPhase == EGptSkillPhase::Charging || BossPhase == EGptSkillPhase::ChargeRecover
			|| FinalPhase == ER8FinalPhase::LaserFire;
		if (!bChargePhase)
		{
			ApplyGenericEnemyContact(Enemy, *Info, GameMode, FlatDistance, DeltaSeconds);
		}
		ClampEnemyToArena(Enemy);
		TickEnemyAnim(Enemy, *Info, DeltaSeconds);
		return;
	}

	const double ContactRadius = Info->ContactRadius.Get(Enemy);
	const double ApproachBand = Info->PlayerApproachBand.Get(Enemy);
	const double StopDistance = FMath::Min(Info->PlayerStopDistance.Get(Enemy), FMath::Max(0.0, ContactRadius - ApproachBand - 4.0));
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

	ApplyGenericEnemyContact(Enemy, *Info, GameMode, FlatDistance, DeltaSeconds);
	ClampEnemyToArena(Enemy);

	TickEnemyAnim(Enemy, *Info, DeltaSeconds);
}

namespace
{
	constexpr float OpeningProjectileVisualScale = 2.0f;

	void EnsureOpeningProjectileVisual(AActor* Actor)
	{
		UStaticMeshComponent* Body = nullptr;
		for (UActorComponent* Component : Actor->GetComponents())
		{
			UStaticMeshComponent* Mesh = Cast<UStaticMeshComponent>(Component);
			if (!Mesh)
			{
				continue;
			}
			if (Mesh->GetFName() == TEXT("Body"))
			{
				Body = Mesh;
			}
			else if (Mesh->GetFName() == TEXT("BodyVisual2x"))
			{
				return;
			}
		}
		if (!Body)
		{
			return;
		}
		USceneComponent* Parent = Body->GetAttachParent();
		if (!Parent)
		{
			return;
		}

		UStaticMeshComponent* Visual = NewObject<UStaticMeshComponent>(Actor, TEXT("BodyVisual2x"));
		Visual->SetMobility(EComponentMobility::Movable);
		Visual->SetStaticMesh(Body->GetStaticMesh());
		for (int32 Index = 0; Index < Body->GetNumMaterials(); ++Index)
		{
			Visual->SetMaterial(Index, Body->GetMaterial(Index));
		}
		Visual->SetRelativeTransform(Body->GetRelativeTransform());
		Visual->SetRelativeScale3D(Body->GetRelativeScale3D() * OpeningProjectileVisualScale);
		Visual->AttachToComponent(Parent, FAttachmentTransformRules::KeepRelativeTransform);
		Visual->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Visual->SetGenerateOverlapEvents(false);
		Visual->SetCastShadow(Body->CastShadow);
		Actor->AddInstanceComponent(Visual);
		Visual->RegisterComponent();
		Body->SetVisibility(false);
	}

	struct FOpeningProjectileRegistry
	{
		TWeakObjectPtr<UWorld> World;
		FDelegateHandle SpawnedHandle;
		TArray<TWeakObjectPtr<AActor>> Actors;
		TMap<TWeakObjectPtr<AActor>, double> ExitTimes;
	};

	FOpeningProjectileRegistry& OpeningProjectileRegistry()
	{
		static FOpeningProjectileRegistry Registry;
		return Registry;
	}

	bool IsOpeningProjectile(const AActor* Actor)
	{
		static const FName ClassName(TEXT("BP_OpeningProjectile_C"));
		return Actor && Actor->GetClass()->GetFName() == ClassName;
	}

	void OnOpeningProjectileSpawned(AActor* Actor)
	{
		FOpeningProjectileRegistry& Registry = OpeningProjectileRegistry();
		if (Actor && Registry.World.Get() == Actor->GetWorld() && IsOpeningProjectile(Actor))
		{
			Registry.Actors.AddUnique(Actor);
		}
	}

	FOpeningProjectileRegistry& GetOpeningProjectileRegistry(UWorld* World)
	{
		FOpeningProjectileRegistry& Registry = OpeningProjectileRegistry();
		if (Registry.World.Get() == World)
		{
			return Registry;
		}
		if (UWorld* PreviousWorld = Registry.World.Get())
		{
			PreviousWorld->RemoveOnActorSpawnedHandler(Registry.SpawnedHandle);
		}
		Registry = FOpeningProjectileRegistry();
		Registry.World = World;
		Registry.SpawnedHandle = World->AddOnActorSpawnedHandler(FOnActorSpawned::FDelegate::CreateStatic(&OnOpeningProjectileSpawned));
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			if (IsOpeningProjectile(*It))
			{
				Registry.Actors.AddUnique(*It);
			}
		}
		return Registry;
	}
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
	const double Now = World->GetTimeSeconds();
	FOpeningProjectileRegistry& Registry = GetOpeningProjectileRegistry(World);
	TMap<TWeakObjectPtr<AActor>, double>& ExitTimes = Registry.ExitTimes;
	int32 DestroyedCount = 0;
	for (int32 Index = Registry.Actors.Num() - 1; Index >= 0; --Index)
	{
		AActor* Actor = Registry.Actors[Index].Get();
		if (!IsValid(Actor))
		{
			Registry.Actors.RemoveAtSwap(Index);
			continue;
		}
		EnsureOpeningProjectileVisual(Actor);
		UProjectileMovementComponent* Movement = Actor->FindComponentByClass<UProjectileMovementComponent>();
		const FVector Location = Actor->GetActorLocation();
		const FVector Velocity = Movement ? Movement->Velocity : FVector::ZeroVector;
		const FVector Next = Location + Velocity * Step;
		const bool bCrossingBoundary = FMath::Abs(Next.X) > Limit || FMath::Abs(Next.Y) > Limit;
		if (!bCrossingBoundary)
		{
			ExitTimes.Remove(Actor);
			continue;
		}

		double& ExitTime = ExitTimes.FindOrAdd(Actor);
		if (ExitTime <= 0.0)
		{
			ExitTime = Now;
			continue;
		}
		if (Now - ExitTime >= 0.25)
		{
			ReleaseOpeningProjectile(Actor);
			++DestroyedCount;
			ExitTimes.Remove(Actor);
			if (!IsValid(Actor))
			{
				Registry.Actors.RemoveAtSwap(Index);
			}
		}
	}

	for (auto It = ExitTimes.CreateIterator(); It; ++It)
	{
		if (!It.Key().IsValid())
		{
			It.RemoveCurrent();
		}
	}
	return DestroyedCount;
}

namespace
{
	struct FPerfSlowFrame
	{
		int32 Index = 0;
		float DeltaMs = 0.0f;
		float GameMs = 0.0f;
		float RenderMs = 0.0f;
		float GameWaitMs = 0.0f;
		float RenderWaitMs = 0.0f;
		float RhiMs = 0.0f;
		float SwapMs = 0.0f;
	};

	struct FPerfCapture
	{
		TWeakObjectPtr<UWorld> World;
		TWeakObjectPtr<UClass> GameModeClass;
		FBoolProperty* RunActive = nullptr;
		FBoolProperty* ManualPaused = nullptr;
		FBoolProperty* LevelUpOpen = nullptr;
		FBoolProperty* RunEnded = nullptr;
		FIntProperty* GateMode = nullptr;
		TArray<float> Deltas;
		double TargetSeconds = 0.0;
		double ColdSeconds = 0.0;
		double CapturedSeconds = 0.0;
		double LastTime = 0.0;
		int32 ExcludedInactive = 0;
		int32 ExcludedLevelUp = 0;
		int32 ExcludedPause = 0;
		int32 ExcludedGate = 0;
		int32 HitSoundEvents = 0;
		int32 HitSoundLoaded = 0;
		uint32 HitSoundVariants = 0;
		TArray<FPerfSlowFrame> SlowFrames;
		FPSORuntimeCreationStats PsoAtStart;
		FPSORuntimeCreationStats PsoAtEnd;
		bool bPsoCaptured = false;
		bool bArmed = false;
		bool bStarted = false;
		bool bActiveLogged = false;
		bool bComplete = false;
		bool bAborted = false;
		bool bNeedAnchor = true;
	};

	FPerfCapture& PerfCapture()
	{
		static FPerfCapture Capture;
		return Capture;
	}

	FString PerfPsoReportJson(const FPerfCapture& Capture)
	{
		auto Delta = [](uint32 End, uint32 Start)
		{
			return End >= Start ? End - Start : 0u;
		};
		const bool bCaptured = Capture.bPsoCaptured;
		const uint32 TotalCreations = bCaptured ? Delta(Capture.PsoAtEnd.TotalPSOCreations, Capture.PsoAtStart.TotalPSOCreations) : 0u;
		const uint32 GraphicsHitches = bCaptured ? Delta(Capture.PsoAtEnd.GraphicsPSOHitches, Capture.PsoAtStart.GraphicsPSOHitches) : 0u;
		const uint32 ComputeHitches = bCaptured ? Delta(Capture.PsoAtEnd.ComputePSOHitches, Capture.PsoAtStart.ComputePSOHitches) : 0u;
		const uint32 PrecachedHitches = bCaptured ? Delta(Capture.PsoAtEnd.PreviouslyPrecachedPSOHitches, Capture.PsoAtStart.PreviouslyPrecachedPSOHitches) : 0u;
		const uint32 UnhealthyCacheHitches = bCaptured ? Delta(Capture.PsoAtEnd.SuspectedUnhealthyDriverCachePSOHitches, Capture.PsoAtStart.SuspectedUnhealthyDriverCachePSOHitches) : 0u;
		const bool bDriverCacheUnhealthy = bCaptured && Capture.PsoAtEnd.bDriverCacheSuspectedUnhealthy;
		return FString::Printf(
			TEXT("{\"captured\":%s,\"total_creations\":%u,\"graphics_hitches\":%u,\"compute_hitches\":%u,\"previously_precached_hitches\":%u,\"suspected_unhealthy_driver_cache_hitches\":%u,\"driver_cache_suspected_unhealthy\":%s}"),
			bCaptured ? TEXT("true") : TEXT("false"), TotalCreations, GraphicsHitches, ComputeHitches, PrecachedHitches, UnhealthyCacheHitches,
			bDriverCacheUnhealthy ? TEXT("true") : TEXT("false"));
	}

	void LogPerfPsoDone(const FPerfCapture& Capture)
	{
		UE_LOG(LogTemp, Display, TEXT("PERF_PSO_DONE %s"), *PerfPsoReportJson(Capture));
	}

	void RecordPerfHitSound(UWorld* World, int32 Variant, bool bLoaded)
	{
		FPerfCapture& Capture = PerfCapture();
		if (!Capture.bArmed || Capture.bComplete || !World || Capture.World.Get() != World)
		{
			return;
		}
		++Capture.HitSoundEvents;
		if (bLoaded)
		{
			++Capture.HitSoundLoaded;
		}
		if (Variant >= 0 && Variant < 32)
		{
			Capture.HitSoundVariants |= (1u << Variant);
		}
	}

	void CapturePerfFrame(UWorld* World)
	{
		FPerfCapture& Capture = PerfCapture();
		if (!Capture.bArmed || Capture.bComplete || !World || Capture.World.Get() != World)
		{
			return;
		}
		UObject* GameMode = UGameplayStatics::GetGameMode(World);
		if (!GameMode)
		{
			return;
		}
		UClass* Class = GameMode->GetClass();
		if (Capture.GameModeClass.Get() != Class)
		{
			Capture.GameModeClass = Class;
			Capture.RunActive = FindFProperty<FBoolProperty>(Class, TEXT("bRunActive"));
			Capture.ManualPaused = FindFProperty<FBoolProperty>(Class, TEXT("bManualPaused"));
			Capture.LevelUpOpen = FindFProperty<FBoolProperty>(Class, TEXT("bLevelUpOpen"));
			Capture.RunEnded = FindFProperty<FBoolProperty>(Class, TEXT("bRunEnded"));
			Capture.GateMode = FindFProperty<FIntProperty>(Class, TEXT("GateMode"));
		}
		if (!Capture.RunActive || !Capture.ManualPaused || !Capture.LevelUpOpen || !Capture.RunEnded || !Capture.GateMode)
		{
			return;
		}

		const bool bRunActive = Capture.RunActive->GetPropertyValue_InContainer(GameMode);
		const bool bManualPaused = Capture.ManualPaused->GetPropertyValue_InContainer(GameMode);
		const bool bLevelUpOpen = Capture.LevelUpOpen->GetPropertyValue_InContainer(GameMode);
		const bool bRunEnded = Capture.RunEnded->GetPropertyValue_InContainer(GameMode);
		const int32 GateMode = Capture.GateMode->GetPropertyValue_InContainer(GameMode);

		if (bRunEnded && !Capture.bComplete)
		{
			if (Capture.bActiveLogged)
			{
				Capture.PsoAtEnd = PipelineStateCache::GetPSORuntimeCreationStats();
				Capture.bPsoCaptured = true;
			}
			Capture.bArmed = false;
			Capture.bAborted = true;
			LogPerfPsoDone(Capture);
			UE_LOG(LogTemp, Display, TEXT("PERF_CAPTURE_DONE aborted=1 frames=%d sample_seconds=%.4f"), Capture.Deltas.Num(), Capture.CapturedSeconds);
			return;
		}
		if (!bRunActive || bManualPaused || bLevelUpOpen || GateMode != 0)
		{
			if (!bRunActive)
			{
				++Capture.ExcludedInactive;
			}
			else if (bManualPaused)
			{
				++Capture.ExcludedPause;
			}
			else if (bLevelUpOpen)
			{
				++Capture.ExcludedLevelUp;
			}
			else
			{
				++Capture.ExcludedGate;
			}
			Capture.bNeedAnchor = true;
			return;
		}

		const double Now = FPlatformTime::Seconds();
		if (!Capture.bStarted)
		{
			Capture.bStarted = true;
			Capture.bNeedAnchor = true;
			Capture.LastTime = Now;
			return;
		}
		if (Capture.bNeedAnchor)
		{
			Capture.bNeedAnchor = false;
			Capture.LastTime = Now;
			if (!Capture.bActiveLogged)
			{
				Capture.bActiveLogged = true;
				Capture.PsoAtStart = PipelineStateCache::GetPSORuntimeCreationStats();
				UE_LOG(LogTemp, Display, TEXT("PERF_CAPTURE_ACTIVE"));
			}
			return;
		}
		const double Delta = Now - Capture.LastTime;
		Capture.LastTime = Now;
		if (Delta <= 0.0 || !FMath::IsFinite(Delta))
		{
			return;
		}
		Capture.Deltas.Add(static_cast<float>(Delta));
		const double DeltaMs = Delta * 1000.0;
		if (DeltaMs > 20.0)
		{
			FPerfSlowFrame& Slow = Capture.SlowFrames.AddDefaulted_GetRef();
			Slow.Index = Capture.Deltas.Num() - 1;
			Slow.DeltaMs = static_cast<float>(DeltaMs);
			Slow.GameMs = static_cast<float>(FPlatformTime::ToMilliseconds(GGameThreadTime));
			Slow.RenderMs = static_cast<float>(FPlatformTime::ToMilliseconds(GRenderThreadTime));
			Slow.GameWaitMs = static_cast<float>(FPlatformTime::ToMilliseconds(GGameThreadWaitTime));
			Slow.RenderWaitMs = static_cast<float>(FPlatformTime::ToMilliseconds(GRenderThreadWaitTime));
			Slow.RhiMs = static_cast<float>(FPlatformTime::ToMilliseconds(GRHIThreadTime));
			Slow.SwapMs = static_cast<float>(FPlatformTime::ToMilliseconds(GSwapBufferTime));
		}
		Capture.CapturedSeconds += Delta;
		if (Capture.CapturedSeconds >= Capture.TargetSeconds)
		{
			Capture.PsoAtEnd = PipelineStateCache::GetPSORuntimeCreationStats();
			Capture.bPsoCaptured = true;
			Capture.bComplete = true;
			Capture.bArmed = false;
			LogPerfPsoDone(Capture);
			UE_LOG(LogTemp, Display, TEXT("PERF_CAPTURE_DONE aborted=0 frames=%d sample_seconds=%.4f"), Capture.Deltas.Num(), Capture.CapturedSeconds);
		}
	}

	int32 PerfVsync()
	{
		const IConsoleVariable* Variable = IConsoleManager::Get().FindConsoleVariable(TEXT("r.VSync"));
		return Variable ? Variable->GetInt() : -1;
	}
}

bool UBigFishRunLibrary::StartPerfCapture(UObject* WorldContextObject, double DurationSeconds, double ColdSeconds)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	if (!World)
	{
		return false;
	}
	FPerfCapture& Capture = PerfCapture();
	Capture = FPerfCapture();
	Capture.World = World;
	Capture.TargetSeconds = FMath::Max(DurationSeconds, 1.0);
	Capture.ColdSeconds = FMath::Clamp(ColdSeconds, 0.0, Capture.TargetSeconds);
	Capture.bArmed = true;
	Capture.Deltas.Reserve(static_cast<int32>(Capture.TargetSeconds * 90.0) + 16);
	return true;
}

bool UBigFishRunLibrary::IsPerfCaptureComplete()
{
	const FPerfCapture& Capture = PerfCapture();
	return Capture.bComplete || Capture.bAborted;
}

FString UBigFishRunLibrary::GetPerfCaptureReport()
{
	const FPerfCapture& Capture = PerfCapture();
	FString Deltas;
	Deltas.Reserve(Capture.Deltas.Num() * 10);
	for (int32 Index = 0; Index < Capture.Deltas.Num(); ++Index)
	{
		if (Index > 0)
		{
			Deltas += TEXT(",");
		}
		Deltas += FString::Printf(TEXT("%.4f"), static_cast<double>(Capture.Deltas[Index]) * 1000.0);
	}
	FString Variants;
	for (int32 Variant = 0; Variant < 32; ++Variant)
	{
		if ((Capture.HitSoundVariants & (1u << Variant)) == 0)
		{
			continue;
		}
		if (!Variants.IsEmpty())
		{
			Variants += TEXT(",");
		}
		Variants += FString::FromInt(Variant);
	}
	FString SlowFrames;
	for (int32 Index = 0; Index < Capture.SlowFrames.Num(); ++Index)
	{
		const FPerfSlowFrame& Slow = Capture.SlowFrames[Index];
		if (Index > 0)
		{
			SlowFrames += TEXT(",");
		}
		SlowFrames += FString::Printf(TEXT("{\"i\":%d,\"delta_ms\":%.4f,\"game_ms\":%.4f,\"render_ms\":%.4f,\"game_wait_ms\":%.4f,\"render_wait_ms\":%.4f,\"rhi_ms\":%.4f,\"swap_ms\":%.4f}"),
			Slow.Index, Slow.DeltaMs, Slow.GameMs, Slow.RenderMs, Slow.GameWaitMs, Slow.RenderWaitMs, Slow.RhiMs, Slow.SwapMs);
	}
	const double FrameRateCap = GEngine ? static_cast<double>(GEngine->GetMaxFPS()) : -1.0;
	const FString Armed = Capture.bArmed ? TEXT("true") : TEXT("false");
	const FString Started = Capture.bStarted ? TEXT("true") : TEXT("false");
	const FString Complete = Capture.bComplete ? TEXT("true") : TEXT("false");
	const FString Aborted = Capture.bAborted ? TEXT("true") : TEXT("false");
	return FString::Printf(
		TEXT("{\"armed\":%s,\"started\":%s,\"complete\":%s,\"aborted\":%s,\"target_seconds\":%.3f,\"cold_seconds\":%.3f,\"sample_seconds\":%.4f,\"excluded_inactive\":%d,\"excluded_levelup\":%d,\"excluded_pause\":%d,\"excluded_gate\":%d,\"frame_rate_cap\":%.3f,\"vsync\":%d,\"hit_sounds\":{\"events\":%d,\"loaded\":%d,\"variants\":[%s]},\"slow_frames\":[%s],\"pso\":%s,\"deltas_ms\":[%s]}"),
		*Armed, *Started, *Complete, *Aborted, Capture.TargetSeconds, Capture.ColdSeconds, Capture.CapturedSeconds,
		Capture.ExcludedInactive, Capture.ExcludedLevelUp, Capture.ExcludedPause, Capture.ExcludedGate,
		FrameRateCap, PerfVsync(), Capture.HitSoundEvents, Capture.HitSoundLoaded, *Variants, *SlowFrames, *PerfPsoReportJson(Capture), *Deltas);
}

UObject* UBigFishRunLibrary::GetPrewarmedCombatAsset(UObject* WorldContextObject, const TCHAR* Path)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	return State && Path ? State->FindPrewarmedCombatAsset(Path) : nullptr;
}

bool UBigFishRunLibrary::IsCombatPrewarmReady(UObject* WorldContextObject)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	if (!State || !State->EnsureCombatPrewarm())
	{
		return false;
	}
	if (State->AreCombatPrewarmAssetsReady())
	{
		return true;
	}
	++State->CombatPrewarmGateBlocks;
	return false;
}

FString UBigFishRunLibrary::GetCombatPrewarmReport(UObject* WorldContextObject)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	return State ? State->GetCombatPrewarmReport() : FString();
}

void UBigFishRunLibrary::RecordPerfFrame(UObject* WorldContextObject, double DeltaSeconds)
{
	static_cast<void>(DeltaSeconds);
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	if (!World)
	{
		return;
	}
	RecoverRunStart(World);
	CapturePerfFrame(World);
}

bool UBigFishRunLibrary::IsCombatBlocked(UObject* WorldContextObject)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode)
	{
		return true;
	}

	static TWeakObjectPtr<UClass> CachedClass;
	static FBoolProperty* RunActiveProperty = nullptr;
	static FBoolProperty* ManualPausedProperty = nullptr;
	static FBoolProperty* LevelUpOpenProperty = nullptr;
	static FBoolProperty* RunEndedProperty = nullptr;
	static FIntProperty* GateModeProperty = nullptr;
	UClass* Class = GameMode->GetClass();
	if (CachedClass.Get() != Class)
	{
		CachedClass = Class;
		RunActiveProperty = FindFProperty<FBoolProperty>(Class, TEXT("bRunActive"));
		ManualPausedProperty = FindFProperty<FBoolProperty>(Class, TEXT("bManualPaused"));
		LevelUpOpenProperty = FindFProperty<FBoolProperty>(Class, TEXT("bLevelUpOpen"));
		RunEndedProperty = FindFProperty<FBoolProperty>(Class, TEXT("bRunEnded"));
		GateModeProperty = FindFProperty<FIntProperty>(Class, TEXT("GateMode"));
	}

	const bool bRunActive = RunActiveProperty && RunActiveProperty->GetPropertyValue_InContainer(GameMode);
	const bool bManualPaused = ManualPausedProperty && ManualPausedProperty->GetPropertyValue_InContainer(GameMode);
	const bool bLevelUpOpen = LevelUpOpenProperty && LevelUpOpenProperty->GetPropertyValue_InContainer(GameMode);
	const bool bRunEnded = RunEndedProperty && RunEndedProperty->GetPropertyValue_InContainer(GameMode);
	const int32 GateMode = GateModeProperty ? GateModeProperty->GetPropertyValue_InContainer(GameMode) : 0;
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
	double TowerHitRadius = 0.0;
	double TowerPlayerMinDistance = 0.0;
	double TowerEdgeMargin = 0.0;
	double TowerSpacingMin = 0.0;
	int32 TowerCount = 0;
	int32 TowerRandomSeed = 0;
	if (!ReadActorDouble(ConfigCDO, TEXT("TowerFirstSpawnTime"), TowerFirstSpawnTime)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerSpawnInterval"), TowerSpawnInterval)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerHitRadius"), TowerHitRadius)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerPlayerMinDistance"), TowerPlayerMinDistance)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerEdgeMargin"), TowerEdgeMargin)
		|| !ReadActorDouble(ConfigCDO, TEXT("TowerSpacingMin"), TowerSpacingMin)
		|| !ReadActorInt(ConfigCDO, TEXT("TowerCount"), TowerCount))
	{
		return false;
	}
	if (TowerCount <= 0 || TowerHitRadius <= 0.0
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
		const int32 NextTowerIndex = State->TowerSpawned;
		const double NextSpawnTime = TowerFirstSpawnTime + State->TowerSpawned * TowerSpawnInterval;
		if (Elapsed < NextSpawnTime)
		{
			break;
		}

		double TowerMaxHealth = 0.0;
		if (!ABigFishTargetTower::ReadConfiguredMaxHealth(ConfigCDO, NextTowerIndex, TowerMaxHealth))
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

void UBigFishRunLibrary::TickHealthPotions(UObject* WorldContextObject)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	if (!World || !World->IsGameWorld() || !GameMode || !State)
	{
		return;
	}

	bool bRunActive = false;
	bool bRunEnded = false;
	int32 GateMode = 0;
	double Elapsed = 0.0;
	if (!ReadActorBool(GameMode, TEXT("bRunActive"), bRunActive) || !bRunActive
		|| !ReadActorBool(GameMode, TEXT("bRunEnded"), bRunEnded) || bRunEnded
		|| !ReadActorInt(GameMode, TEXT("GateMode"), GateMode) || GateMode != 0
		|| !ReadActorDouble(GameMode, TEXT("Elapsed"), Elapsed))
	{
		return;
	}

	const APawn* Player = UGameplayStatics::GetPlayerPawn(World, 0);
	if (!IsValid(Player))
	{
		return;
	}
	const FVector PlayerLocation = Player->GetActorLocation();

	while (State->HealthPotionNextSpawnTime <= Elapsed + 0.0001)
	{
		int32 ActivePotions = 0;
		for (TActorIterator<ABigFishHealthPotion> It(World); It; ++It)
		{
			if (IsValid(*It) && !It->IsActorBeingDestroyed() && !It->bPicked)
			{
				++ActivePotions;
			}
		}

		if (ActivePotions < 3)
		{
			double GroundZ = static_cast<double>(PlayerLocation.Z) - 90.0;
			FHitResult GroundHit;
			FCollisionQueryParams GroundParams(TEXT("PotionGround"), false, Player);
			FCollisionObjectQueryParams GroundObjects;
			GroundObjects.AddObjectTypesToQuery(ECC_WorldStatic);
			if (World->LineTraceSingleByObjectType(GroundHit, PlayerLocation, PlayerLocation - FVector(0.0, 0.0, 1000.0), GroundObjects, GroundParams))
			{
				GroundZ = GroundHit.ImpactPoint.Z;
			}

			const double Margin = 350.0;
			const double Limit = FMath::Max(0.0, static_cast<double>(AArenaWallSkin::HalfExtent) - Margin);
			FVector SpawnLocation = FVector::ZeroVector;
			bool bFound = false;
			for (int32 Attempt = 0; Attempt < 32 && !bFound; ++Attempt)
			{
				const double Angle = FMath::FRandRange(0.0, 2.0 * UE_PI);
				const double Distance = FMath::FRandRange(500.0, 1500.0);
				const double X = FMath::Clamp(static_cast<double>(PlayerLocation.X) + FMath::Cos(Angle) * Distance, -Limit, Limit);
				const double Y = FMath::Clamp(static_cast<double>(PlayerLocation.Y) + FMath::Sin(Angle) * Distance, -Limit, Limit);
				const FVector Candidate(X, Y, GroundZ);
				if (FVector::Dist2D(Candidate, PlayerLocation) < 250.0)
				{
					continue;
				}
				bool bNearOtherPotion = false;
				for (TActorIterator<ABigFishHealthPotion> Other(World); Other; ++Other)
				{
					if (IsValid(*Other) && !Other->IsActorBeingDestroyed() && !Other->bPicked
						&& FVector::Dist2D(Candidate, Other->GetActorLocation()) < 300.0)
					{
						bNearOtherPotion = true;
						break;
					}
				}
				if (bNearOtherPotion)
				{
					continue;
				}
				SpawnLocation = Candidate;
				bFound = true;
			}

			if (bFound)
			{
				FActorSpawnParameters Params;
				Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
				if (ABigFishHealthPotion* Potion = World->SpawnActor<ABigFishHealthPotion>(ABigFishHealthPotion::StaticClass(), SpawnLocation, FRotator::ZeroRotator, Params))
				{
					State->HealthPotionSpawned += 1;
				}
				else
				{
					UE_LOG(LogTemp, Warning, TEXT("TickHealthPotions: spawn failed at %s"), *SpawnLocation.ToString());
				}
			}
		}

		State->HealthPotionNextSpawnTime += 30.0;
	}
}

FText UBigFishRunLibrary::FormatTowerProgress(int32 Defeated, int32 Total)
{
	const int32 SafeTotal = FMath::Max(0, Total);
	const int32 SafeDefeated = FMath::Clamp(Defeated, 0, SafeTotal);
	return FText::FromString(FString::Printf(TEXT("塔 %d/%d"), SafeDefeated, SafeTotal));
}

void UBigFishRunLibrary::ApplyPlayerDamageFromWorld(UObject* WorldContextObject, double Damage)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode || Damage <= 0.0 || IsCombatBlocked(WorldContextObject))
	{
		return;
	}
	CallApplyPlayerDamage(GameMode, Damage);
}

double UBigFishRunLibrary::HealPlayer(UObject* WorldContextObject, double Amount)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode || Amount <= 0.0 || IsCombatBlocked(WorldContextObject))
	{
		return 0.0;
	}

	double Health = 0.0;
	double MaxHealth = 0.0;
	if (!ReadActorDouble(GameMode, TEXT("Health"), Health) || !ReadActorDouble(GameMode, TEXT("MaxHealth"), MaxHealth) || MaxHealth <= 0.0)
	{
		return 0.0;
	}

	const double Healed = FMath::Min(Amount, FMath::Max(0.0, MaxHealth - Health));
	if (Healed <= 0.0 || !WriteActorDouble(GameMode, TEXT("Health"), FMath::Min(MaxHealth, Health + Healed)))
	{
		return 0.0;
	}
	return Healed;
}

bool UBigFishRunLibrary::IsValidPeriodicHeal(double IntervalSeconds, double HealAmount)
{
	return IntervalSeconds > 0.0 && HealAmount > 0.0;
}

bool UBigFishRunLibrary::BeginPeriodicHeal(UObject* WorldContextObject, FBigFishPeriodicHealState& HealState, double IntervalSeconds, double HealAmount)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	double Elapsed = 0.0;
	if (!World || !GameMode || !IsValidPeriodicHeal(IntervalSeconds, HealAmount)
		|| !ReadActorDouble(GameMode, TEXT("Elapsed"), Elapsed))
	{
		return false;
	}

	HealState = FBigFishPeriodicHealState();
	HealState.bActive = true;
	HealState.IntervalSeconds = IntervalSeconds;
	HealState.HealAmount = HealAmount;
	HealState.NextHealTime = Elapsed + IntervalSeconds;
	return true;
}

double UBigFishRunLibrary::TickPeriodicHeal(UObject* WorldContextObject, FBigFishPeriodicHealState& HealState)
{
	if (!HealState.bActive)
	{
		return 0.0;
	}

	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!World || !GameMode)
	{
		return 0.0;
	}

	bool bRunEnded = false;
	if (ReadActorBool(GameMode, TEXT("bRunEnded"), bRunEnded) && bRunEnded)
	{
		HealState.bActive = false;
		return 0.0;
	}

	if (IsCombatBlocked(WorldContextObject))
	{
		return 0.0;
	}

	double Elapsed = 0.0;
	double Health = 0.0;
	double MaxHealth = 0.0;
	if (HealState.IntervalSeconds <= 0.0 || HealState.HealAmount <= 0.0
		|| !ReadActorDouble(GameMode, TEXT("Elapsed"), Elapsed)
		|| !ReadActorDouble(GameMode, TEXT("Health"), Health)
		|| !ReadActorDouble(GameMode, TEXT("MaxHealth"), MaxHealth))
	{
		return 0.0;
	}

	if (Health <= 0.0)
	{
		HealState.bActive = false;
		return 0.0;
	}

	double TotalHealed = 0.0;
	while (Elapsed >= HealState.NextHealTime)
	{
		const double Missing = FMath::Max(0.0, MaxHealth - Health);
		const double Healed = FMath::Min(HealState.HealAmount, Missing);
		if (Healed > 0.0 && WriteActorDouble(GameMode, TEXT("Health"), FMath::Min(MaxHealth, Health + Healed)))
		{
			Health += Healed;
			TotalHealed += Healed;
		}
		HealState.NextHealTime += HealState.IntervalSeconds;
	}
	return TotalHealed;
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

	if (UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>())
	{
		R8TickBossTimeline(World, UGameplayStatics::GetPlayerPawn(World, 0), State, Elapsed);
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
	if (Seconds < 0.0)
	{
		return FString();
	}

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

double UBigFishRunLibrary::GetMoveSpeedDisplay(double EffectiveSpeed)
{
	return FMath::RoundToDouble(EffectiveSpeed / 10.0) / 10.0;
}

double UBigFishRunLibrary::GetGlobalCountdown(double Elapsed, double FinalBossSpawnTime, double BossCountdownSeconds)
{
	if (Elapsed >= FinalBossSpawnTime)
	{
		return -1.0;
	}

	return FMath::Max(0.0, FinalBossSpawnTime + FMath::Max(BossCountdownSeconds, 0.0) - Elapsed);
}

int32 UBigFishRunLibrary::GetTowerToastIndex(double Elapsed, double TowerFirstSpawnTime, double TowerSpawnInterval, int32 TowerSpawned, double TowerToastSeconds)
{
	if (TowerSpawned <= 0 || TowerToastSeconds <= 0.0 || Elapsed < 0.0)
	{
		return 0;
	}

	const double LastSpawnTime = TowerFirstSpawnTime + static_cast<double>(TowerSpawned - 1) * FMath::Max(0.0, TowerSpawnInterval);
	if (Elapsed < LastSpawnTime || Elapsed - LastSpawnTime >= TowerToastSeconds)
	{
		return 0;
	}

	return TowerSpawned;
}

FText UBigFishRunLibrary::FormatTowerToast(int32 Index, int32 Total)
{
	if (Index <= 0)
	{
		return FText::FromString(FString());
	}

	return FText::FromString(FString::Printf(TEXT("目标塔出现（%d/%d）"), Index, FMath::Max(0, Total)));
}

namespace
{
	struct FHudLowPriorityCache
	{
		TWeakObjectPtr<UWorld> World;
		TWeakObjectPtr<UUserWidget> Hud;
		TWeakObjectPtr<UTextBlock> Time;
		TWeakObjectPtr<UTextBlock> BossTime;
		TWeakObjectPtr<UTextBlock> Tower;
		TWeakObjectPtr<UTextBlock> Toast;
		FString LastTime;
		FString LastBossTime;
		FString LastTower;
		FString LastToast;
		bool bTimeInitialized = false;
		bool bBossTimeInitialized = false;
		bool bTowerInitialized = false;
		bool bToastInitialized = false;
	};

	FHudLowPriorityCache& HudLowPriorityCache()
	{
		static FHudLowPriorityCache Cache;
		return Cache;
	}

	void ApplyHudText(UTextBlock* Text, bool& bInitialized, FString& Last, const FString& Value)
	{
		if (!Text || (bInitialized && Last == Value))
		{
			return;
		}
		bInitialized = true;
		Last = Value;
		Text->SetText(FText::FromString(Value));
	}

	UTextBlock* FindHudText(UWidgetTree* Tree, const TCHAR* Name, TWeakObjectPtr<UTextBlock>& Cached, bool& bInitialized)
	{
		if (Cached.IsValid())
		{
			return Cached.Get();
		}
		UTextBlock* Text = Cast<UTextBlock>(Tree->FindWidget(FName(Name)));
		Cached = Text;
		bInitialized = false;
		return Text;
	}

	void RefreshHudLowPriorityTexts(UWorld* World, double TimeRemaining, double BossCountdown, int32 TowerDefeated, int32 TowerTotal, int32 ToastIndex)
	{
		FHudLowPriorityCache& Cache = HudLowPriorityCache();
		if (Cache.World.Get() != World)
		{
			Cache = FHudLowPriorityCache();
			Cache.World = World;
		}
		UUserWidget* Hud = Cache.Hud.Get();
		if (!IsValid(Hud))
		{
			Hud = nullptr;
			TArray<UUserWidget*> Found;
			UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UUserWidget::StaticClass(), false);
			for (UUserWidget* Candidate : Found)
			{
				if (IsValid(Candidate) && Candidate->GetClass()->GetName() == TEXT("WBP_HUD_C"))
				{
					Hud = Candidate;
					break;
				}
			}
			Cache.Hud = Hud;
			Cache.Time.Reset();
			Cache.BossTime.Reset();
			Cache.Tower.Reset();
			Cache.Toast.Reset();
		}
		if (!Hud || !Hud->WidgetTree)
		{
			return;
		}
		UWidgetTree* Tree = Hud->WidgetTree;
		UTextBlock* TimeText = FindHudText(Tree, TEXT("TxtTime"), Cache.Time, Cache.bTimeInitialized);
		UTextBlock* BossTimeText = FindHudText(Tree, TEXT("TxtBossTime"), Cache.BossTime, Cache.bBossTimeInitialized);
		UTextBlock* TowerText = FindHudText(Tree, TEXT("TxtTower"), Cache.Tower, Cache.bTowerInitialized);
		UTextBlock* ToastText = FindHudText(Tree, TEXT("TxtTowerToast"), Cache.Toast, Cache.bToastInitialized);
		ApplyHudText(TimeText, Cache.bTimeInitialized, Cache.LastTime, UBigFishRunLibrary::FormatRunTime(TimeRemaining));
		ApplyHudText(BossTimeText, Cache.bBossTimeInitialized, Cache.LastBossTime, UBigFishRunLibrary::FormatBossCountdown(BossCountdown));
		ApplyHudText(TowerText, Cache.bTowerInitialized, Cache.LastTower, UBigFishRunLibrary::FormatTowerProgress(TowerDefeated, TowerTotal).ToString());
		ApplyHudText(ToastText, Cache.bToastInitialized, Cache.LastToast, UBigFishRunLibrary::FormatTowerToast(ToastIndex, TowerTotal).ToString());
	}
}

void UBigFishRunLibrary::FillHUDShowValues(UObject* WorldContextObject)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode)
	{
		return;
	}

	FProperty* RawViewProperty = FindFProperty<FProperty>(GameMode->GetClass(), TEXT("HUDViewRef"));
	void* ViewMemory = nullptr;
	const UClass* ViewClass = nullptr;
	const UScriptStruct* ViewStruct = nullptr;
	if (FObjectPropertyBase* ObjectProperty = CastField<FObjectPropertyBase>(RawViewProperty))
	{
		UObject* ViewObject = ObjectProperty->GetObjectPropertyValue_InContainer(GameMode);
		if (ViewObject)
		{
			ViewMemory = ViewObject;
			ViewClass = ViewObject->GetClass();
		}
	}
	else if (FStructProperty* StructProperty = CastField<FStructProperty>(RawViewProperty))
	{
		if (StructProperty->Struct)
		{
			ViewMemory = StructProperty->ContainerPtrToValuePtr<void>(GameMode);
			ViewStruct = StructProperty->Struct;
		}
	}
	if (!ViewMemory)
	{
		return;
	}
	FNumericProperty* SpeedField = ViewClass ? FindFProperty<FNumericProperty>(ViewClass, TEXT("MoveSpeedDisplay")) : FindFProperty<FNumericProperty>(ViewStruct, TEXT("MoveSpeedDisplay"));
	FNumericProperty* TimeField = ViewClass ? FindFProperty<FNumericProperty>(ViewClass, TEXT("TimeRemaining")) : FindFProperty<FNumericProperty>(ViewStruct, TEXT("TimeRemaining"));
	FIntProperty* ToastField = ViewClass ? FindFProperty<FIntProperty>(ViewClass, TEXT("TowerToastIndex")) : FindFProperty<FIntProperty>(ViewStruct, TEXT("TowerToastIndex"));
	if (!SpeedField || !TimeField || !ToastField)
	{
		return;
	}

	const double Elapsed = ReadGameElapsed(GameMode);
	double MoveSpeed = 0.0;
	if (const FObjectPropertyBase* PlayerProperty = FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("PlayerCharacterRef")))
	{
		UObject* Player = PlayerProperty->GetObjectPropertyValue_InContainer(GameMode);
		ReadActorDouble(Player, TEXT("MoveSpeedRef"), MoveSpeed);
	}

	double FinalBossSpawnTime = 0.0;
	double BossCountdownSeconds = 0.0;
	double TowerFirstSpawnTime = 0.0;
	double TowerSpawnInterval = 0.0;
	double TowerToastSeconds = 0.0;
	if (const UObject* ConfigCDO = ReadGptConfigCDO(GameMode))
	{
		ReadActorDouble(ConfigCDO, TEXT("FinalBossSpawnTime"), FinalBossSpawnTime);
		ReadActorDouble(ConfigCDO, TEXT("BossCountdownSeconds"), BossCountdownSeconds);
		ReadActorDouble(ConfigCDO, TEXT("TowerFirstSpawnTime"), TowerFirstSpawnTime);
		ReadActorDouble(ConfigCDO, TEXT("TowerSpawnInterval"), TowerSpawnInterval);
		ReadActorDouble(ConfigCDO, TEXT("TowerToastSeconds"), TowerToastSeconds);
	}

	int32 TowerSpawned = 0;
	if (const UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>())
	{
		TowerSpawned = State->TowerSpawned;
	}
	const double TimeRemaining = GetGlobalCountdown(Elapsed, FinalBossSpawnTime, BossCountdownSeconds);
	const double BossCountdown = GetBossCountdown(Elapsed, FinalBossSpawnTime, BossCountdownSeconds);
	const int32 ToastIndex = GetTowerToastIndex(Elapsed, TowerFirstSpawnTime, TowerSpawnInterval, TowerSpawned, TowerToastSeconds);
	const int32 TowerDefeated = UBigFishWeaponLibrary::GetTowerDefeatedCount(WorldContextObject);
	const int32 TowerTotal = UBigFishWeaponLibrary::GetTowerTotalCount(WorldContextObject);
	SpeedField->SetFloatingPointPropertyValue(SpeedField->ContainerPtrToValuePtr<void>(ViewMemory), GetMoveSpeedDisplay(MoveSpeed));
	TimeField->SetFloatingPointPropertyValue(TimeField->ContainerPtrToValuePtr<void>(ViewMemory), TimeRemaining);
	ToastField->SetIntPropertyValue(ToastField->ContainerPtrToValuePtr<void>(ViewMemory), static_cast<int64>(ToastIndex));
	RefreshHudLowPriorityTexts(World, TimeRemaining, BossCountdown, TowerDefeated, TowerTotal, ToastIndex);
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
	static uint64 LastHitFlashSweepFrame = MAX_uint64;
	if (LastHitFlashSweepFrame != GFrameCounter)
	{
		LastHitFlashSweepFrame = GFrameCounter;
		SweepDestroyedHitFlash();
	}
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
	UMaterialInterface* Flash = CachedHitFlashMaterial(World);
	if (!Original || !Flash)
	{
		return;
	}

	AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	const double FlashTime = ReadHitFlashTime(GameMode);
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

bool UBigFishRunLibrary::IsSoundAudiblyPlaying(UObject* WorldContextObject, const FString& SoundName)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	FAudioDevice* AudioDevice = World ? World->GetAudioDeviceRaw() : (GEngine ? GEngine->GetMainAudioDeviceRaw() : nullptr);
	if (!AudioDevice)
	{
		return false;
	}
	for (const FActiveSound* ActiveSound : AudioDevice->GetActiveSounds())
	{
		if (ActiveSound && ActiveSound->GetSound() && ActiveSound->GetSound()->GetName().Contains(SoundName) && ActiveSound->IsPlayingAudio())
		{
			return true;
		}
	}
	return false;
}

int32 UBigFishRunLibrary::GetAudibleSoundCount(UObject* WorldContextObject)
{
	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	FAudioDevice* AudioDevice = World ? World->GetAudioDeviceRaw() : (GEngine ? GEngine->GetMainAudioDeviceRaw() : nullptr);
	if (!AudioDevice)
	{
		return 0;
	}
	int32 Count = 0;
	for (const FActiveSound* ActiveSound : AudioDevice->GetActiveSounds())
	{
		if (ActiveSound && ActiveSound->IsPlayingAudio())
		{
			++Count;
		}
	}
	return Count;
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

	const FIntProperty* KindProperty = GetEnemyClassInfo(Enemy->GetClass())->EnemyKind;
	const int32 Kind = KindProperty ? KindProperty->GetPropertyValue_InContainer(Enemy) : 0;
	if (Kind >= 4)
	{
		USoundBase* Sound = CachedEnemyHitSound(World, TEXT("/Game/Game/Audio/SFX/S_SFX_BossHit.S_SFX_BossHit"));
		RecordPerfHitSound(World, 3, Sound != nullptr);
		if (Sound)
		{
			UGameplayStatics::PlaySound2D(World, Sound);
		}
		LogHitFxOnce(World, TEXT("sound kind=boss"));
		return;
	}

	const int32 Variant = NextVariant % 3;
	NextVariant = Variant + 1;
	USoundBase* Sound = CachedEnemyHitSound(World, VariantPaths[Variant]);
	RecordPerfHitSound(World, Variant, Sound != nullptr);
	if (Sound)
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

void UBigFishRunLibrary::CaptureLevelUpLayout(UWorld* World, FString& OutReport)
{
	OutReport.Empty();
	if (!World || !World->IsGameWorld())
	{
		return;
	}
	TArray<UUserWidget*> Found;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UUserWidget::StaticClass(), false);
	UUserWidget* Panel = nullptr;
	for (UUserWidget* Candidate : Found)
	{
		if (Candidate && Candidate->IsVisible() && Candidate->GetClass()->GetName().Contains(TEXT("WBP_LevelUp")))
		{
			Panel = Candidate;
			break;
		}
	}
	if (!Panel || !Panel->WidgetTree)
	{
		return;
	}
	TArray<FString> Lines;
	if (GEngine && GEngine->GameViewport && GEngine->GameViewport->Viewport)
	{
		const FIntPoint ViewportSize = GEngine->GameViewport->Viewport->GetSizeXY();
		Lines.Add(FString::Printf(TEXT("card=-1|kind=Viewport|aw=%.2f|ah=%.2f"), static_cast<double>(ViewportSize.X), static_cast<double>(ViewportSize.Y)));
	}
	for (int32 Card = 0; Card < 3; ++Card)
	{
		const TPair<const TCHAR*, FString> Items[] = {
			{ TEXT("Card"), FString::Printf(TEXT("Card%dSize"), Card) },
			{ TEXT("CardBox"), FString::Printf(TEXT("Card%dBox"), Card) },
			{ TEXT("Title"), FString::Printf(TEXT("TxtOpt%dTitle"), Card) },
			{ TEXT("Desc"), FString::Printf(TEXT("TxtOpt%dDesc"), Card) },
			{ TEXT("Lv"), FString::Printf(TEXT("TxtOpt%dLv"), Card) },
			{ TEXT("Pick"), FString::Printf(TEXT("TxtPick%d"), Card) },
			{ TEXT("Button"), FString::Printf(TEXT("BtnPick%d"), Card) },
		};
		for (const TPair<const TCHAR*, FString>& Item : Items)
		{
			UWidget* Widget = Panel->WidgetTree->FindWidget(FName(*Item.Value));
			if (!Widget)
			{
				continue;
			}
			const FGeometry& Geometry = Widget->GetCachedGeometry();
			const auto Position = Geometry.GetAbsolutePosition();
			const auto Size = Geometry.GetAbsoluteSize();
			FVector2D Desired = FVector2D::ZeroVector;
			const TSharedPtr<SWidget> SlateWidget = Widget->GetCachedWidget();
			if (SlateWidget.IsValid())
			{
				Desired = SlateWidget->GetDesiredSize();
			}
			FString Label;
			if (const UTextBlock* Text = Cast<UTextBlock>(Widget))
			{
				Label = Text->GetText().ToString();
			}
			Label = Label.Replace(TEXT("|"), TEXT("/")).Replace(TEXT("\t"), TEXT(" ")).Replace(TEXT("\n"), TEXT(" ")).Replace(TEXT("\r"), TEXT(" "));
			Lines.Add(FString::Printf(TEXT("card=%d|kind=%s|ax=%.2f|ay=%.2f|aw=%.2f|ah=%.2f|dw=%.2f|dh=%.2f|text=%s"),
				Card, Item.Key, Position.X, Position.Y, Size.X, Size.Y, Desired.X, Desired.Y, *Label));
		}
	}
	OutReport = FString::Join(Lines, TEXT("\n"));
}

void UBigFishRunLibrary::CaptureHudToastLayout(UWorld* World, FString& OutReport)
{
	OutReport.Empty();
	if (!World || !World->IsGameWorld())
	{
		return;
	}
	TArray<UUserWidget*> Found;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UUserWidget::StaticClass(), false);
	UUserWidget* Hud = nullptr;
	for (UUserWidget* Candidate : Found)
	{
		if (Candidate && Candidate->IsVisible() && Candidate->GetClass()->GetName().Contains(TEXT("WBP_HUD")))
		{
			Hud = Candidate;
			break;
		}
	}
	if (!Hud || !Hud->WidgetTree)
	{
		return;
	}
	TArray<FString> Lines;
	if (GEngine && GEngine->GameViewport && GEngine->GameViewport->Viewport)
	{
		const FIntPoint ViewportSize = GEngine->GameViewport->Viewport->GetSizeXY();
		Lines.Add(FString::Printf(TEXT("kind=Viewport|ax=0.00|ay=0.00|aw=%.2f|ah=%.2f|dw=0.00|dh=0.00|vis=Visible|text="), static_cast<double>(ViewportSize.X), static_cast<double>(ViewportSize.Y)));
	}
	for (const TCHAR* Name : { TEXT("RootCanvas"), TEXT("TowerToastBox"), TEXT("TxtTowerToast") })
	{
		UWidget* Widget = Hud->WidgetTree->FindWidget(FName(Name));
		if (!Widget)
		{
			continue;
		}
		const FGeometry& Geometry = Widget->GetCachedGeometry();
		const FVector2D Position = Geometry.GetAbsolutePosition();
		const FVector2D Size = Geometry.GetAbsoluteSize();
		FVector2D Desired = FVector2D::ZeroVector;
		const TSharedPtr<SWidget> SlateWidget = Widget->GetCachedWidget();
		if (SlateWidget.IsValid())
		{
			Desired = SlateWidget->GetDesiredSize();
		}
		FString Label;
		if (const UTextBlock* Text = Cast<UTextBlock>(Widget))
		{
			Label = Text->GetText().ToString();
		}
		Label = Label.Replace(TEXT("|"), TEXT("/")).Replace(TEXT("\t"), TEXT(" ")).Replace(TEXT("\n"), TEXT(" ")).Replace(TEXT("\r"), TEXT(" "));
		const FString Visibility = StaticEnum<ESlateVisibility>()->GetNameStringByValue(static_cast<int64>(Widget->GetVisibility()));
		Lines.Add(FString::Printf(TEXT("kind=%s|ax=%.2f|ay=%.2f|aw=%.2f|ah=%.2f|dw=%.2f|dh=%.2f|vis=%s|text=%s"), Name, Position.X, Position.Y, Size.X, Size.Y, Desired.X, Desired.Y, *Visibility, *Label));
	}
	OutReport = FString::Join(Lines, TEXT("\n"));
}

namespace
{
	UBigFishActorPoolSubsystem* ActorPoolOf(UObject* Context)
	{
		UWorld* World = Context ? Context->GetWorld() : nullptr;
		return World ? World->GetSubsystem<UBigFishActorPoolSubsystem>() : nullptr;
	}
}

AActor* UBigFishRunLibrary::AcquireOpeningProjectile(UObject* WorldContextObject, TSubclassOf<AActor> ProjectileClass, FTransform SpawnTransform, double Damage, double LaunchSpeed)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(WorldContextObject))
	{
		return Pool->AcquireOpeningProjectile(ProjectileClass, SpawnTransform, Damage, LaunchSpeed, true);
	}
	return nullptr;
}

AActor* UBigFishRunLibrary::AcquireXPGem(UObject* WorldContextObject, TSubclassOf<AActor> GemClass, FTransform SpawnTransform)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(WorldContextObject))
	{
		return Pool->AcquireXPGem(GemClass, SpawnTransform);
	}
	return nullptr;
}

AActor* UBigFishRunLibrary::AcquireEnemyProjectile(UObject* WorldContextObject, TSubclassOf<AActor> ProjectileClass, FVector Location, FRotator Rotation)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(WorldContextObject))
	{
		return Pool->AcquireEnemyProjectile(ProjectileClass, Location, Rotation);
	}
	return nullptr;
}

bool UBigFishRunLibrary::RequestEnemyShot(UObject* WorldContextObject, TSubclassOf<AActor> ProjectileClass, const FVector& Origin, const FVector& Direction, double Speed, double Range, double HitRadius, double Damage, bool bBossShot)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(WorldContextObject))
	{
		return Pool->RequestEnemyShot(ProjectileClass, Origin, Direction, Speed, Range, HitRadius, Damage, bBossShot);
	}
	return false;
}

bool UBigFishRunLibrary::ReleaseGptSkillWarning(AActor* Warning)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(Warning))
	{
		return Pool->ReleaseGptSkillWarning(Warning);
	}
	return false;
}

AActor* UBigFishRunLibrary::RequestWaveEnemySpawn(UObject* WorldContextObject, TSubclassOf<AActor> EnemyClass, FTransform SpawnTransform)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(WorldContextObject))
	{
		return Pool->RequestWaveEnemySpawn(EnemyClass, SpawnTransform);
	}
	return nullptr;
}

int32 UBigFishRunLibrary::GetWaveSpawnGateCount(UObject* WorldContextObject, int32 ExistingCount)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(WorldContextObject))
	{
		return Pool->GetWaveSpawnGateCount(ExistingCount);
	}
	return ExistingCount;
}

void UBigFishRunLibrary::SetCombatActivationBudget(UObject* WorldContextObject, int32 PerFrame)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(WorldContextObject))
	{
		Pool->SetActivationBudget(PerFrame);
	}
}

int32 UBigFishRunLibrary::GetCombatActivationPendingCount(UObject* WorldContextObject)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(WorldContextObject))
	{
		return Pool->GetPendingActivationCount();
	}
	return 0;
}

AActor* UBigFishRunLibrary::RequestDamageText(UObject* WorldContextObject, AActor* Owner, FTransform SpawnTransform, float Amount)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(WorldContextObject))
	{
		return Pool->RequestDamageText(Owner, SpawnTransform, Amount);
	}
	return nullptr;
}

void UBigFishRunLibrary::ReleaseOpeningProjectile(AActor* Projectile)
{
	if (!IsValid(Projectile))
	{
		return;
	}
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(Projectile))
	{
		if (Pool->ReleaseOpeningProjectile(Projectile))
		{
			return;
		}
	}
	Projectile->Destroy();
}

void UBigFishRunLibrary::ReleaseXPGem(AActor* Gem)
{
	if (!IsValid(Gem))
	{
		return;
	}
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(Gem))
	{
		if (Pool->ReleaseXPGem(Gem))
		{
			return;
		}
	}
	Gem->Destroy();
}

void UBigFishRunLibrary::ReleaseEnemyProjectile(AActor* Projectile)
{
	if (!IsValid(Projectile))
	{
		return;
	}
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(Projectile))
	{
		if (Pool->ReleaseEnemyProjectile(Projectile))
		{
			return;
		}
	}
	Projectile->Destroy();
}

FString UBigFishRunLibrary::GetCombatPoolReport(UObject* WorldContextObject)
{
	if (UBigFishActorPoolSubsystem* Pool = ActorPoolOf(WorldContextObject))
	{
		return Pool->GetReport();
	}
	return FString();
}

bool UBigFishRunLibrary::IsCombatActorActive(AActor* Actor)
{
	if (!IsValid(Actor))
	{
		return false;
	}
	UBigFishActorPoolSubsystem* Pool = ActorPoolOf(Actor);
	if (Pool && Pool->IsPooledActor(Actor))
	{
		return Pool->IsActiveActor(Actor);
	}
	return true;
}
