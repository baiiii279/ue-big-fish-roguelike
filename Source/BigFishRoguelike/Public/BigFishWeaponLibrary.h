#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "Templates/SubclassOf.h"
#include "BigFishWeaponLibrary.generated.h"

class AWeaponBase;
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
	static bool UsesOpeningProjectile(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static double GetWeaponDamageUpgradeStep(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static int32 GetWeaponDamageUpgradeLevel(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Weapon", meta = (WorldContext = "WorldContextObject"))
	static bool AddWeaponDamageUpgrade(UObject* WorldContextObject);
};
