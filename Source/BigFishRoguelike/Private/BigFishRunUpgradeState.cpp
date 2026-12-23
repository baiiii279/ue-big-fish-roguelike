#include "BigFishRunUpgradeState.h"

#include "BigFishJellyMenuWidget.h"
#include "BigFishRunLibrary.h"
#include "BigFishWeaponLibrary.h"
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
	const double AttractRadius = ReadConfigDouble(Config, TEXT("GemAttractRadius"), 140.0);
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
			AttractedXPOrbs.Remove(Key);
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
			AttractedXPOrbs.Remove(Key);
			It.RemoveCurrent();
			continue;
		}

		if (!AttractedXPOrbs.Contains(Key))
		{
			if (Distance > AttractRadius)
			{
				continue;
			}
			AttractedXPOrbs.Add(Key);
		}

		if (HomingSpeed > 0.0 && Distance > KINDA_SMALL_NUMBER)
		{
			const double Step = FMath::Min(HomingSpeed * static_cast<double>(DeltaSeconds), Distance);
			const FVector NewLocation = GemLocation + Delta / Distance * Step;
			Gem->SetActorLocation(NewLocation, false, nullptr, ETeleportType::TeleportPhysics);
		}
	}
}
