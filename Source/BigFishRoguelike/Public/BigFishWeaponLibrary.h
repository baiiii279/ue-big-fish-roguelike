#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "Templates/SubclassOf.h"
#include "BigFishWeaponLibrary.generated.h"

class AWeaponBase;
class AActor;
class APawn;

UCLASS()
class BIGFISHROGUELIKE_API UBigFishWeaponLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static bool ApplyRunLoadout(UObject* WorldContextObject, APawn* Owner, TSubclassOf<AWeaponBase> OrbitBladeClass);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static int32 GetWeaponChoice(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static FVector GetWeaponFacingDirection(UObject* WorldContextObject, APawn* Owner, FVector AimDirection, bool bAimHasBeenSet);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static bool UsesOpeningProjectile(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static double GetWeaponDamageUpgradeStep(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static int32 GetWeaponDamageUpgradeLevel(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static bool AddWeaponDamageUpgrade(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static int32 GetRunUpgradeLevel(UObject* WorldContextObject, int32 CardId);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static double GetRunFireInterval(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static double GetRunProjectileSpeed(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static double GetRunLifestealFraction(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static double DealPlayerDamage(UObject* WorldContextObject, AActor* Target, double Damage);

	static double DealBladeDamage(UObject* WorldContextObject, AActor* Target, double Damage);

	static float GetBladeTargetHitInterval(const AWeaponBase* Blade, const AActor* Target);

	static void SnapBulletWeaponFacing(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static double ApplyLifestealFromActualDamage(UObject* WorldContextObject, double ActualDamage);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static bool ApplyRunProjectileSpeed(UObject* WorldContextObject, AActor* Projectile);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static bool RefreshOpeningFireTimer(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static bool CanStartLevelUp(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static bool FillUpgradeOptions(UObject* WorldContextObject, double DamageStep, int32 DamageLevel);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static int32 RefreshXPToNext(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static bool ApplyUpgradeOption(UObject* WorldContextObject, int32 OptionId);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static bool TryFireShockwave(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static int32 SpawnSplitMissiles(UObject* WorldContextObject, AActor* Source, TSubclassOf<AActor> MissileClass);

	static float GetOrbitBladeCurrentDamage(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static TArray<float> GetOpeningShotOffsets(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon")
	static FVector GetOpeningShotDirection(FVector BaseDirection, float YawDegrees);

	UFUNCTION(BlueprintPure, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static double GetTowerDamageMultiplier(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static int32 GetTowerBuffStacks(UObject* WorldContextObject, int32 BuffId);

	UFUNCTION(BlueprintPure, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static int32 GetTowerSpawnedCount(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static int32 GetTowerDefeatedCount(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static int32 GetTowerTotalCount(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static bool FillTowerBuffOptions(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static bool ApplyTowerBuffOption(UObject* WorldContextObject, int32 BuffId);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static bool TryBeginTowerReward(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static bool IsTowerRewardOpen(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static bool ClearTowerReward(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static bool PickTowerRewardOption(UObject* WorldContextObject, int32 SlotIndex);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Tower", meta = (WorldContext = "WorldContextObject"))
	static bool NotifyTowerDefeated(UObject* WorldContextObject, AActor* Tower);
};
