#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "BigFishBossBarsWidget.generated.h"

class UBorder;
class UProgressBar;
class UTextBlock;
class UVerticalBox;

UCLASS()
class BIGFISHROGUELIKE_API UBigFishBossBarsWidget : public UUserWidget
{
	GENERATED_BODY()

public:
	static void TickBossBars(UWorld* World);
	void RefreshBossBars();

protected:
	virtual void NativeTick(const FGeometry& MyGeometry, float InDeltaTime) override;

private:
	void BuildOverlay();
	void HideLegacyBossBars();

	UPROPERTY()
	TObjectPtr<UVerticalBox> StackBox;

	UPROPERTY()
	TArray<TObjectPtr<UBorder>> RowPanels;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> NameLabels;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> HealthLabels;

	UPROPERTY()
	TArray<TObjectPtr<UProgressBar>> HealthBars;

	bool bBuilt = false;
};
