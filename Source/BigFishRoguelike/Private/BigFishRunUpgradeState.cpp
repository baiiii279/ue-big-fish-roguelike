#include "BigFishRunUpgradeState.h"

#include "BigFishBossBarsWidget.h"
#include "BigFishJellyMenuWidget.h"
#include "BigFishActorPool.h"
#include "BigFishRunLibrary.h"
#include "BigFishWeaponLibrary.h"
#include "Engine/AssetManager.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"
#include "Stats/Stats.h"
#include "UObject/StructOnScope.h"
#include "UObject/UnrealType.h"

namespace
{
	const UObject* ReadGameConfigCDO(const AGameModeBase* GameMode)
	{
		if (!GameMode)
		{
			return nullptr;
		}
		const FObjectPropertyBase* ConfigClassProperty = FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("GameConfigClass"));
		const UClass* ConfigClass = ConfigClassProperty ? Cast<UClass>(ConfigClassProperty->GetObjectPropertyValue_InContainer(GameMode)) : nullptr;
		return ConfigClass ? ConfigClass->GetDefaultObject() : nullptr;
	}

	double ReadConfigDouble(const UObject* Config, const TCHAR* Field, double Fallback)
	{
		if (!Config)
		{
			return Fallback;
		}
		if (const FDoubleProperty* Property = FindFProperty<FDoubleProperty>(Config->GetClass(), Field))
		{
			return Property->GetPropertyValue_InContainer(Config);
		}
		if (const FFloatProperty* Property = FindFProperty<FFloatProperty>(Config->GetClass(), Field))
		{
			return static_cast<double>(Property->GetPropertyValue_InContainer(Config));
		}
		return Fallback;
	}
}

void UBigFishRunUpgradeState::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	if (GEngine)
	{
		GEngine->SetMaxFPS(120.0f);
	}
	EnsureCombatPrewarm();
}

void UBigFishRunUpgradeState::Deinitialize()
{
	if (PrewarmHandle.IsValid())
	{
		PrewarmHandle->CancelHandle();
		PrewarmHandle.Reset();
	}
	PrewarmedCombatAssets.Reset();
	PrewarmRequestedPaths.Reset();
	bCombatPrewarmStarted = false;
	bCombatPrewarmComplete = false;
	bCombatPrewarmFailed = false;
	CombatPrewarmGateBlocks = 0;
	TrackedXPOrbs.Reset();
	Super::Deinitialize();
}

bool UBigFishRunUpgradeState::EnsureCombatPrewarm()
{
	if (bCombatPrewarmStarted)
	{
		return true;
	}
	UWorld* World = GetWorld();
	if (!World || !World->IsGameWorld())
	{
		return false;
	}
	const AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	if (!GameMode || GameMode->GetClass()->GetName() != TEXT("BP_GameMode_C"))
	{
		return false;
	}
	static const TCHAR* Paths[] = {
		TEXT("/Game/Game/Audio/SFX/S_SFX_Hit.S_SFX_Hit"),
		TEXT("/Game/Game/Audio/SFX/S_SFX_HitB.S_SFX_HitB"),
		TEXT("/Game/Game/Audio/SFX/S_SFX_HitC.S_SFX_HitC"),
		TEXT("/Game/Game/Audio/SFX/S_SFX_BossHit.S_SFX_BossHit"),
		TEXT("/Game/Game/Art/M_HitFlash.M_HitFlash"),
		TEXT("/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C"),
		TEXT("/Game/Game/Weapons/BP_EnemyProjectile.BP_EnemyProjectile_C"),
		TEXT("/Game/Game/Weapons/BP_Projectile.BP_Projectile_C"),
		TEXT("/Game/Game/Pickups/BP_XPGem.BP_XPGem_C"),
		TEXT("/Game/Game/Enemies/BP_GptSkillWarning.BP_GptSkillWarning_C"),
		TEXT("/Game/Game/UI/BP_DamageText.BP_DamageText_C"),
		TEXT("/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C"),
		TEXT("/Game/Game/Harbor/SM_HarborTower.SM_HarborTower"),
		TEXT("/Game/Game/Harbor/SM_HarborLane.SM_HarborLane"),
		TEXT("/Game/Game/Harbor/SM_HarborFocus.SM_HarborFocus"),
		TEXT("/Game/Game/Harbor/SM_HarborRush.SM_HarborRush"),
		TEXT("/Game/Game/Harbor/SM_HarborCall.SM_HarborCall"),
		TEXT("/Game/Game/Harbor/SM_HarborAura.SM_HarborAura"),
		TEXT("/Game/Game/Harbor/SM_HarborRipple.SM_HarborRipple"),
		TEXT("/Game/Game/Harbor/SM_HarborScale.SM_HarborScale"),
		TEXT("/Game/Game/Harbor/SM_HarborHit.SM_HarborHit"),
		TEXT("/Game/Game/Harbor/SM_HarborCrest.SM_HarborCrest"),
		TEXT("/Game/Game/Harbor/M_HarborRegalia.M_HarborRegalia"),
		TEXT("/Game/Game/Audio/SFX/S_SFX_XPPickup.S_SFX_XPPickup"),
		TEXT("/Game/Game/Audio/SFX/S_SFX_BladeHit.S_SFX_BladeHit"),
		TEXT("/Game/Game/Audio/SFX/S_SFX_Shockwave.S_SFX_Shockwave"),
		TEXT("/Game/Game/Art/Env/SM_DustRing.SM_DustRing"),
		TEXT("/Game/Game/Art/Env/M_DustRing.M_DustRing")
	};
	bCombatPrewarmStarted = true;
	TArray<FSoftObjectPath> Targets;
	Targets.Reserve(UE_ARRAY_COUNT(Paths));
	for (const TCHAR* Path : Paths)
	{
		PrewarmRequestedPaths.Add(Path);
		Targets.Emplace(Path);
	}
	PrewarmHandle = UAssetManager::GetStreamableManager().RequestAsyncLoad(
		MoveTemp(Targets),
		FStreamableDelegate::CreateUObject(this, &UBigFishRunUpgradeState::OnCombatPrewarmComplete),
		0,
		false);
	if (!PrewarmHandle.IsValid())
	{
		bCombatPrewarmFailed = true;
		return false;
	}
	return true;
}

void UBigFishRunUpgradeState::OnCombatPrewarmComplete()
{
	if (bCombatPrewarmComplete || bCombatPrewarmFailed)
	{
		return;
	}
	int32 MissingCount = 0;
	for (const FString& Path : PrewarmRequestedPaths)
	{
		UObject* Asset = FSoftObjectPath(Path).ResolveObject();
		if (!Asset)
		{
			++MissingCount;
			continue;
		}
		PrewarmedCombatAssets.Add(Path, Asset);
	}
	bCombatPrewarmFailed = MissingCount > 0;
	bCombatPrewarmComplete = !bCombatPrewarmFailed && PrewarmedCombatAssets.Num() == PrewarmRequestedPaths.Num();
	if (bCombatPrewarmComplete)
	{
		UWorld* World = GetWorld();
		UBigFishActorPoolSubsystem* Pool = World ? World->GetSubsystem<UBigFishActorPoolSubsystem>() : nullptr;
		if (!Pool || !Pool->EnsurePrewarmed())
		{
			bCombatPrewarmComplete = false;
			bCombatPrewarmFailed = true;
		}
	}
	UE_LOG(LogTemp, Display, TEXT("COMBAT_PREWARM complete=%d loaded=%d requested=%d missing=%d"),
		bCombatPrewarmComplete ? 1 : 0, PrewarmedCombatAssets.Num(), PrewarmRequestedPaths.Num(), MissingCount);
}

bool UBigFishRunUpgradeState::AreCombatPrewarmAssetsReady()
{
	if (!EnsureCombatPrewarm())
	{
		return false;
	}
	if (!bCombatPrewarmComplete && !bCombatPrewarmFailed && PrewarmHandle.IsValid() && PrewarmHandle->HasLoadCompleted())
	{
		OnCombatPrewarmComplete();
	}
	return bCombatPrewarmComplete && !bCombatPrewarmFailed;
}

UObject* UBigFishRunUpgradeState::FindPrewarmedCombatAsset(const FString& Path) const
{
	const TObjectPtr<UObject>* Found = PrewarmedCombatAssets.Find(Path);
	return Found ? Found->Get() : nullptr;
}

void UBigFishRunUpgradeState::ForgetTrackedXPOrb(AActor* Orb)
{
	if (Orb)
	{
		TrackedXPOrbs.Remove(TWeakObjectPtr<AActor>(Orb));
	}
}

void UBigFishRunUpgradeState::ClearTrackedXPOrbs()
{
	TrackedXPOrbs.Reset();
}

FString UBigFishRunUpgradeState::GetCombatPrewarmReport() const
{
	FString Assets;
	for (const auto& Entry : PrewarmedCombatAssets)
	{
		if (!Assets.IsEmpty())
		{
			Assets += TEXT(",");
		}
		Assets += FString::Printf(TEXT("\"%s\""), *Entry.Key);
	}
	FString Missing;
	int32 MissingCount = 0;
	for (const FString& Path : PrewarmRequestedPaths)
	{
		if (PrewarmedCombatAssets.Contains(Path))
		{
			continue;
		}
		if (!Missing.IsEmpty())
		{
			Missing += TEXT(",");
		}
		Missing += FString::Printf(TEXT("\"%s\""), *Path);
		++MissingCount;
	}
	const FString WorldPath = GetWorld() ? GetWorld()->GetPathName() : FString();
	const uint32 WorldId = GetWorld() ? GetWorld()->GetUniqueID() : 0;
	return FString::Printf(
		TEXT("{\"world\":\"%s\",\"world_id\":%u,\"started\":%s,\"complete\":%s,\"failed\":%s,\"loaded\":%d,\"requested\":%d,\"gate_blocks\":%d,\"missing_count\":%d,\"assets\":[%s],\"missing\":[%s]}"),
		*WorldPath, WorldId,
		bCombatPrewarmStarted ? TEXT("true") : TEXT("false"),
		bCombatPrewarmComplete ? TEXT("true") : TEXT("false"),
		bCombatPrewarmFailed ? TEXT("true") : TEXT("false"),
		PrewarmedCombatAssets.Num(),
		PrewarmRequestedPaths.Num(),
		CombatPrewarmGateBlocks,
		MissingCount,
		*Assets,
		*Missing);
}

int32 UBigFishRunUpgradeState::GetCardLevel(int32 CardId) const
{
	switch (CardId)
	{
	case 0:
		return DamageLevel;
	case 1:
		return HealthLevel;
	case 2:
		return MoveSpeedLevel;
	case 4:
		return BladeCountLevel;
	case 10:
		return FireRateLevel;
	case 11:
		return ProjectileSpeedLevel;
	case 12:
		return LifestealLevel;
	case 13:
		return LifeReplyLevel;
	default:
		return 0;
	}
}

bool UBigFishRunUpgradeState::IncrementCardLevel(int32 CardId)
{
	switch (CardId)
	{
	case 0:
		++DamageLevel;
		return true;
	case 1:
		++HealthLevel;
		return true;
	case 2:
		++MoveSpeedLevel;
		return true;
	case 4:
		++BladeCountLevel;
		return true;
	case 10:
		++FireRateLevel;
		return true;
	case 11:
		++ProjectileSpeedLevel;
		return true;
	case 12:
		++LifestealLevel;
		return true;
	case 13:
		++LifeReplyLevel;
		return true;
	default:
		return false;
	}
}

int32 UBigFishRunUpgradeState::GetTowerBuffStacks(int32 BuffId) const
{
	switch (BuffId)
	{
	case 0:
		return TowerBuffDamageStacks;
	case 1:
		return TowerBuffAttackSpeedStacks;
	case 2:
		return TowerBuffLifestealStacks;
	case 3:
		return TowerBuffMoveSpeedStacks;
	case 4:
		return TowerBuffHealthStacks;
	case 5:
		return TowerBuffEvolutionStacks;
	case 6:
		return TowerBuffRegenStacks;
	default:
		return 0;
	}
}

bool UBigFishRunUpgradeState::IncrementTowerBuffStacks(int32 BuffId)
{
	switch (BuffId)
	{
	case 0:
		++TowerBuffDamageStacks;
		return true;
	case 1:
		++TowerBuffAttackSpeedStacks;
		return true;
	case 2:
		++TowerBuffLifestealStacks;
		return true;
	case 3:
		++TowerBuffMoveSpeedStacks;
		return true;
	case 4:
		++TowerBuffHealthStacks;
		return true;
	case 5:
		++TowerBuffEvolutionStacks;
		return true;
	case 6:
		++TowerBuffRegenStacks;
		return true;
	default:
		return false;
	}
}

int32 UBigFishRunUpgradeState::GetTowerRewardOptionId(int32 Slot) const
{
	switch (Slot)
	{
	case 0:
		return TowerOptionId0;
	case 1:
		return TowerOptionId1;
	case 2:
		return TowerOptionId2;
	default:
		return -1;
	}
}

bool UBigFishRunUpgradeState::IsTickable() const
{
	const UWorld* World = GetWorld();
	return World && World->IsGameWorld();
}

TStatId UBigFishRunUpgradeState::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UBigFishRunUpgradeState, STATGROUP_Tickables);
}

void UBigFishRunUpgradeState::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	UWorld* World = GetWorld();
	if (!World || !World->IsGameWorld())
	{
		return;
	}
	UBigFishJellyMenuWidget::TickMenuOverlay(World);
	UBigFishRunLibrary::TickTowerTimeline(World);
	UBigFishRunLibrary::TickHealthPotions(World);
	UBigFishRunLibrary::TickPeriodicHeal(World, LifeReplyHeal);
	UBigFishRunLibrary::TickPeriodicHeal(World, TowerRegenHeal);
	UBigFishBossBarsWidget::TickBossBars(World);
	UBigFishWeaponLibrary::SnapBulletWeaponFacing(World);
	TickExperienceOrbs(DeltaTime);
}

void UBigFishRunUpgradeState::TickExperienceOrbs(float DeltaSeconds)
{
	UWorld* World = GetWorld();
	if (!World || DeltaSeconds <= 0.0f || UBigFishRunLibrary::IsCombatBlocked(World))
	{
		return;
	}

	APawn* Player = UGameplayStatics::GetPlayerPawn(World, 0);
	if (!IsValid(Player))
	{
		return;
	}

	const UObject* Config = ReadGameConfigCDO(UGameplayStatics::GetGameMode(World));
	const double HomingSpeed = ReadConfigDouble(Config, TEXT("GemHomingSpeed"), 180.0);
	const double PickupRadius = ReadConfigDouble(Config, TEXT("GemPickupRadius"), 50.0);

	XPOrbScanAccumulator += DeltaSeconds;
	if (XPOrbScanAccumulator >= 0.1f)
	{
		XPOrbScanAccumulator = 0.0f;
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			AActor* Gem = *It;
			if (!IsValid(Gem) || Gem->GetClass()->GetName() != TEXT("BP_XPGem_C"))
			{
				continue;
			}
			if (const FBoolProperty* PickedProperty = FindFProperty<FBoolProperty>(Gem->GetClass(), TEXT("bPicked")))
			{
				if (PickedProperty->GetPropertyValue_InContainer(Gem))
				{
					continue;
				}
			}
			const TWeakObjectPtr<AActor> Key(Gem);
			if (TrackedXPOrbs.Contains(Key) || !Gem->FindFunction(TEXT("ApplyPickup")))
			{
				continue;
			}
			TrackedXPOrbs.Add(Key);
			Gem->SetActorTickEnabled(false);
		}
	}

	if (TrackedXPOrbs.Num() == 0)
	{
		return;
	}

	const FVector PlayerLocation = Player->GetActorLocation();
	for (auto It = TrackedXPOrbs.CreateIterator(); It; ++It)
	{
		const TWeakObjectPtr<AActor> Key = *It;
		AActor* Gem = Key.Get();
		if (!IsValid(Gem) || Gem->IsActorBeingDestroyed())
		{
			It.RemoveCurrent();
			continue;
		}

		const FVector GemLocation = Gem->GetActorLocation();
		const FVector Delta(PlayerLocation.X - GemLocation.X, PlayerLocation.Y - GemLocation.Y, 0.0);
		const double Distance = Delta.Size();
		if (Distance <= PickupRadius)
		{
			UFunction* PickupFunction = Gem->FindFunction(TEXT("ApplyPickup"));
			if (PickupFunction)
			{
				FStructOnScope Params(PickupFunction);
				Gem->ProcessEvent(PickupFunction, Params.GetStructMemory());
			}
			Gem->SetActorTickEnabled(true);
			It.RemoveCurrent();
			continue;
		}

		if (HomingSpeed > 0.0 && Distance > KINDA_SMALL_NUMBER)
		{
			const double Step = FMath::Min(HomingSpeed * static_cast<double>(DeltaSeconds), Distance);
			const FVector NewLocation = GemLocation + Delta / Distance * Step;
			Gem->SetActorLocation(NewLocation, false, nullptr, ETeleportType::TeleportPhysics);
		}
	}
}
