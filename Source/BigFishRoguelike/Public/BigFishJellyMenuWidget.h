#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "BigFishJellyMenuWidget.generated.h"

class UButton;
class UCanvasPanel;
class UTextBlock;
class UWorld;

UCLASS()
class BIGFISHROGUELIKE_API UBigFishJellyMenuWidget : public UUserWidget
{
	GENERATED_BODY()

public:
	static void TickMenuOverlay(UWorld* World);
	UFUNCTION(BlueprintCallable, Category = "BigFish|Menu", meta = (WorldContext = "WorldContextObject"))
	static bool CaptureMenuScreenshot(UObject* WorldContextObject, const FString& FilePath);
	void SetSourceMenu(UUserWidget* InSourceMenu);
	void RefreshOverlay();

protected:
	virtual FReply NativeOnMouseButtonDown(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent) override;

private:
	void BuildOverlay();
	void ForwardButtonClick(const TCHAR* ButtonName);
	UButton* AddJellyButton(const FString& Name, float X, float Y, float Width, float Height, const FLinearColor& Fill, const FLinearColor& Outline, float Radius, float ShadowOffset);
	UButton* AddJellyButtonOn(UCanvasPanel* Parent, const FString& Name, float X, float Y, float Width, float Height, const FLinearColor& Fill, const FLinearColor& Outline, float Radius, float ShadowOffset);
	UTextBlock* AddLabel(const FString& Name, const FString& Text, float X, float Y, float Width, float Height, float FontSize, const FLinearColor& Color, bool bBold, bool bCenter);
	FString SourceText(const TCHAR* WidgetName, const TCHAR* Fallback) const;
	bool SourceButtonEnabled(const TCHAR* ButtonName) const;
	void RefreshText(UTextBlock* Label, const FString& Text);
	void ApplyUpgradeState(int32 Index, bool bEnabled);
	void ApplyWeaponState(int32 Index, bool bSelected);
	void RefreshLabels();
	void ConfigureUiInput();

	UFUNCTION()
	void HandleStartClicked();
	UFUNCTION()
	void HandleBuyHealthClicked();
	UFUNCTION()
	void HandleBuySharpClicked();
	UFUNCTION()
	void HandleBuyStepClicked();
	UFUNCTION()
	void HandleBuyHeadStartClicked();
	UFUNCTION()
	void HandleWeaponMissileClicked();
	UFUNCTION()
	void HandleWeaponBladeClicked();
	UFUNCTION()
	void HandleHelpClicked();
	UFUNCTION()
	void HandleHelpCloseClicked();
	void SetHelpVisible(bool bVisible);

	UPROPERTY()
	TObjectPtr<UUserWidget> SourceMenu;

	UPROPERTY()
	TObjectPtr<UCanvasPanel> DesignCanvas;

	UPROPERTY()
	TObjectPtr<UCanvasPanel> HelpOverlay;

	UPROPERTY()
	TObjectPtr<UButton> StartButton;

	UPROPERTY()
	TObjectPtr<UTextBlock> GoldLabel;

	UPROPERTY()
	TObjectPtr<UTextBlock> StartLabel;

	UPROPERTY()
	TArray<TObjectPtr<UButton>> UpgradeButtons;

	UPROPERTY()
	TArray<TObjectPtr<UButton>> WeaponButtons;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> UpgradeNames;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> UpgradeDescriptions;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> UpgradeLevels;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> UpgradePrices;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> UpgradeSymbols;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> WeaponTitles;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> WeaponDescriptions;

	UPROPERTY()
	TArray<TObjectPtr<UTextBlock>> WeaponSymbols;

	TArray<uint8> LastUpgradeEnabled;
	TArray<uint8> LastWeaponSelected;
	int32 LastWeaponChoice = -1;
	bool bInputConfigured = false;
	bool bStartRequested = false;
};
