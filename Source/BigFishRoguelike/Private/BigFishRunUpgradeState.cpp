#include "BigFishRunUpgradeState.h"

#include "BigFishRunLibrary.h"
#include "Engine/World.h"
#include "Stats/Stats.h"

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
	UBigFishRunLibrary::TickTowerTimeline(World);
	UBigFishRunLibrary::CaptureLevelUpLayout(World, LevelUpLayoutReport);
	UBigFishRunLibrary::CaptureHudToastLayout(World, HudToastLayoutReport);
}
