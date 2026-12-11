#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "BigFishMenuLibrary.generated.h"

UCLASS()
class BIGFISHROGUELIKE_API UBigFishMenuLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "BigFish|Menu", meta = (WorldContext = "WorldContextObject"))
	static bool BuildMenuFromConfig(UObject* WorldContextObject);
};