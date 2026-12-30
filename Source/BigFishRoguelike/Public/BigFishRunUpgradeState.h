#pragma once

#include "CoreMinimal.h"
#include "Engine/StreamableManager.h"
#include "Subsystems/WorldSubsystem.h"
#include "BigFishRunUpgradeState.generated.h"

class AActor;

USTRUCT(BlueprintType)
struct BIGFISHROGUELIKE_API FBigFishPeriodicHealState
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Heal")
	bool bActive = false;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Heal")
	double NextHealTime = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Heal")
	double IntervalSeconds = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Heal")
	double HealAmount = 0.0;
};

UCLASS()
class BIGFISHROGUELIKE_API UBigFishRunUpgradeState : public UTickableWorldSubsystem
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
	int32 LifeReplyLevel = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	FBigFishPeriodicHealState LifeReplyHeal;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	int32 BladeCountLevel = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	double LifestealWindowStart = -1.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	double LifestealWindowHealed = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerBuffDamageStacks = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerBuffAttackSpeedStacks = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerBuffLifestealStacks = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerBuffMoveSpeedStacks = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerBuffHealthStacks = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerBuffEvolutionStacks = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerBuffRegenStacks = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	FBigFishPeriodicHealState TowerRegenHeal;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerSpawned = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerDefeated = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerRunSeed = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	bool bTowersCleared = false;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	bool bTowerRewardOpen = false;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerOptionId0 = -1;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerOptionId1 = -1;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	int32 TowerOptionId2 = -1;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	FString LevelUpLayoutReport;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Upgrade")
	FString HudToastLayoutReport;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|R8")
	int32 R8MidBossSpawned = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|R8")
	int32 R8RangedConverted = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|R8")
	double R8RangedSpawnCredit = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Potion")
	int32 HealthPotionSpawned = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Potion")
	int32 HealthPotionCollected = 0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Potion")
	double HealthPotionHealed = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Potion")
	double HealthPotionNextSpawnTime = 30.0;

	TMap<TWeakObjectPtr<AActor>, FVector> R8MidBossLastPositions;
	TSet<TWeakObjectPtr<AActor>> R8RangedActors;

	int32 GetCardLevel(int32 CardId) const;
	bool IncrementCardLevel(int32 CardId);

	int32 GetTowerBuffStacks(int32 BuffId) const;
	bool IncrementTowerBuffStacks(int32 BuffId);
	int32 GetTowerRewardOptionId(int32 Slot) const;

	bool EnsureCombatPrewarm();
	bool AreCombatPrewarmAssetsReady();
	UObject* FindPrewarmedCombatAsset(const FString& Path) const;
	FString GetCombatPrewarmReport() const;
	void ForgetTrackedXPOrb(AActor* Orb);
	void ClearTrackedXPOrbs();

	int32 CombatPrewarmGateBlocks = 0;

	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool IsTickable() const override;

private:
	void TickExperienceOrbs(float DeltaSeconds);
	void OnCombatPrewarmComplete();

	TSet<TWeakObjectPtr<AActor>> TrackedXPOrbs;
	float XPOrbScanAccumulator = 1.0f;

	UPROPERTY()
	TMap<FString, TObjectPtr<UObject>> PrewarmedCombatAssets;

	TArray<FString> PrewarmRequestedPaths;
	TSharedPtr<FStreamableHandle> PrewarmHandle;
	bool bCombatPrewarmStarted = false;
	bool bCombatPrewarmComplete = false;
	bool bCombatPrewarmFailed = false;
};
