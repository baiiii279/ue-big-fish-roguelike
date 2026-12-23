#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "UObject/SoftObjectPath.h"
#include "BigFishSpawnLibrary.generated.h"

UCLASS()
class BIGFISHROGUELIKE_API UBigFishSpawnLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintPure, Category = "BigFish|Spawn")
	static FSoftClassPath PickWeightedClass(float WeightA, float WeightB, float WeightC, FSoftClassPath ClassA, FSoftClassPath ClassB, FSoftClassPath ClassC);
};