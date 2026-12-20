#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "BigFishRunUpgradeState.generated.h"

UCLASS()
class BIGFISHROGUELIKE_API UBigFishRunUpgradeState : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	int32 DamageLevel = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	int32 HealthLevel = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	int32 MoveSpeedLevel = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	int32 FireRateLevel = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	int32 ProjectileSpeedLevel = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	int32 LifestealLevel = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	double LifestealWindowStart = -1.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	double LifestealWindowHealed = 0.0;

	int32 GetCardLevel(int32 CardId) const;
	bool IncrementCardLevel(int32 CardId);
};
