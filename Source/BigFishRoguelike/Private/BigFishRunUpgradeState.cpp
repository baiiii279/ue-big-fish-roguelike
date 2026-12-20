#include "BigFishRunUpgradeState.h"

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
