#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "BigFishMinimap.generated.h"

class AActor;

UENUM(BlueprintType)
enum class EMinimapMarkerKind : uint8
{
	Player,
	Normal,
	Boss,
	Tower
};

USTRUCT(BlueprintType)
struct FMinimapMarker
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Minimap")
	FVector2D WorldPosition = FVector2D::ZeroVector;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Minimap")
	FVector2D MapPosition = FVector2D::ZeroVector;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Minimap")
	EMinimapMarkerKind Kind = EMinimapMarkerKind::Normal;
};

USTRUCT(BlueprintType)
struct FMinimapView
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Minimap")
	bool bVisible = false;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Minimap")
	TArray<FMinimapMarker> Markers;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Minimap")
	double CameraYaw = 0.0;
};

UCLASS(BlueprintType, Blueprintable)
class BIGFISHROGUELIKE_API UMinimapWidget : public UUserWidget
{
	GENERATED_BODY()

public:
	UMinimapWidget(const FObjectInitializer& ObjectInitializer);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Minimap")
	void ApplyMinimapView(const FMinimapView& View);

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Minimap")
	FMinimapView LastView;

protected:
	virtual int32 NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect, FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
};

UCLASS()
class BIGFISHROGUELIKE_API UBigFishMinimapLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "BigFish|Minimap", meta = (WorldContext = "WorldContextObject"))
	static FMinimapView BuildMinimapSnapshot(UObject* WorldContextObject, bool bVisible, AActor* PlayerActor);

	UFUNCTION(BlueprintPure, Category = "BigFish|Minimap")
	static FVector2D ProjectWorldToMap(const FVector2D& WorldPosition, double CameraYaw);
};
