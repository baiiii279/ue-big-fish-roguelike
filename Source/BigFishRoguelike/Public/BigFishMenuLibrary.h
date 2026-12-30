#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "Templates/SubclassOf.h"
#include "BigFishMenuLibrary.generated.h"

class UUserWidget;

UCLASS()
class BIGFISHROGUELIKE_API UBigFishMenuLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "BigFish|Menu", meta = (WorldContext = "WorldContextObject"))
	static bool BuildMenuFromConfig(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|UI", meta = (WorldContext = "WorldContextObject"))
	static int32 SetUserWidgetClassVisibility(UObject* WorldContextObject, TSubclassOf<UUserWidget> WidgetClass, bool bVisible);

	UFUNCTION(BlueprintPure, Category = "BigFish|Menu", meta = (WorldContext = "WorldContextObject"))
	static int32 GetUpgradePrice(UObject* WorldContextObject, int32 UpgradeIndex);
};
