#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "BigFishBossBarsWidget.generated.h"

class UCanvasPanel;
class UProgressBar;
class UTextBlock;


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
	bool UpdateCombatScreens(float Scale);

	UPROPERTY()
	TArray<TObjectPtr<UCanvasPanel>> RowPanels;

	TSet<TWeakObjectPtr<UUserWidget>> StyledScreens;
	float TimeUntilRefresh = 0.f;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> NameLabels;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> HealthLabels;

	UPROPERTY()
	TArray<TObjectPtr<UProgressBar>> HealthBars;

	bool bBuilt = false;
};
