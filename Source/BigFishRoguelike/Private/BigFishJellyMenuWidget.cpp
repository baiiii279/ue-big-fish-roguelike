#include "BigFishJellyMenuWidget.h"

#include "Blueprint/WidgetBlueprintLibrary.h"
#include "Blueprint/WidgetTree.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Components/Border.h"
#include "Components/Button.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/Image.h"
#include "Components/ScaleBox.h"
#include "Components/ScaleBoxSlot.h"
#include "Components/SizeBox.h"
#include "Components/TextBlock.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "ImageUtils.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Styling/SlateTypes.h"
#include "UObject/UnrealType.h"
#include "Widgets/SViewport.h"

namespace
{
	TWeakObjectPtr<UBigFishJellyMenuWidget> GJellyOverlay;
	TWeakObjectPtr<UWorld> GJellyOverlayWorld;

	const TCHAR* const GUpgradeButtons[4] = { TEXT("BtnBuyHealth"), TEXT("BtnBuySharp"), TEXT("BtnBuyStep"), TEXT("BtnBuyHeadStart") };
	const TCHAR* const GUpgradeNames[4] = { TEXT("TxtHealthName"), TEXT("TxtSharpName"), TEXT("TxtStepName"), TEXT("TxtHeadStartName") };
	const TCHAR* const GUpgradeLevels[4] = { TEXT("TxtHealthLv"), TEXT("TxtSharpLv"), TEXT("TxtStepLv"), TEXT("TxtHeadStartLv") };
	const TCHAR* const GUpgradePrices[4] = { TEXT("TxtHealthPrice"), TEXT("TxtSharpPrice"), TEXT("TxtStepPrice"), TEXT("TxtHeadStartPrice") };
	const TCHAR* const GUpgradeFallbackNames[4] = { TEXT("生命"), TEXT("锋利"), TEXT("步伐"), TEXT("先机") };
	const TCHAR* const GUpgradeSymbols[4] = { TEXT("命"), TEXT("刃"), TEXT("行"), TEXT("先") };
	const TCHAR* const GUpgradeDescriptions[4] = { TEXT("上限 +2"), TEXT("伤害提升"), TEXT("移速提升"), TEXT("开局加成") };
	const float GUpgradeX[4] = { 321.4f, 522.8f, 321.4f, 522.8f };
	const float GUpgradeY[4] = { 625.8f, 625.8f, 687.7f, 687.7f };
	const float GUpgradeWidth = 194.7f;
	const float GUpgradeHeight = 55.2f;

	const TCHAR* const GWeaponButtons[2] = { TEXT("BtnWeaponMissile"), TEXT("BtnWeaponBlade") };
	const TCHAR* const GWeaponNameWidgets[2] = { TEXT("TxtMissile"), TEXT("TxtBlade") };
	const TCHAR* const GWeaponFallbackNames[2] = { TEXT("导弹"), TEXT("镰刀") };
	const TCHAR* const GWeaponSymbols[2] = { TEXT("弹"), TEXT("刃") };
	const TCHAR* const GWeaponDescriptions[2] = { TEXT("远程 · 单发"), TEXT("环绕 · 切割") };
	const float GWeaponX = 733.5f;
	const float GWeaponY[2] = { 625.8f, 686.1f };
	const float GWeaponWidth = 221.7f;
	const float GWeaponHeight = 53.6f;

	FLinearColor Srgb(uint8 R, uint8 G, uint8 B, float Alpha = 1.0f)
	{
		FLinearColor Color = FLinearColor::FromSRGBColor(FColor(R, G, B));
		Color.A = Alpha;
		return Color;
	}

	FLinearColor UpgradeFill(int32 Index)
	{
		switch (Index)
		{
		case 0:
			return Srgb(255, 243, 168);
		case 1:
			return Srgb(255, 217, 233);
		case 2:
			return Srgb(201, 255, 242);
		default:
			return Srgb(228, 220, 255);
		}
	}

	FString JellyFontPath(bool bBold)
	{
		const TCHAR* Preferred = bBold ? TEXT("C:/Windows/Fonts/msyhbd.ttc") : TEXT("C:/Windows/Fonts/msyh.ttc");
		if (FPaths::FileExists(Preferred))
		{
			return Preferred;
		}
		return FPaths::EngineContentDir() / TEXT("Slate/Fonts/DroidSansFallback.ttf");
	}

	FSlateFontInfo JellyFont(bool bBold, float Size)
	{
		return FSlateFontInfo(JellyFontPath(bBold), Size);
	}

	FButtonStyle MakeJellyStyle(const FLinearColor& Fill, const FLinearColor& Outline, float Radius)
	{
		FLinearColor Hover = Fill * 1.045f;
		Hover.A = Fill.A;
		FLinearColor Pressed = Fill * 0.92f;
		Pressed.A = Fill.A;
		const FLinearColor DisabledFill = Srgb(214, 228, 236, 0.82f);
		const FLinearColor DisabledOutline = Srgb(98, 123, 143, 0.72f);
		FButtonStyle Style;
		Style.Normal = FSlateRoundedBoxBrush(Fill, Radius, Outline, 2.6f);
		Style.Hovered = FSlateRoundedBoxBrush(Hover, Radius, Outline, 2.6f);
		Style.Pressed = FSlateRoundedBoxBrush(Pressed, Radius, Outline, 2.6f);
		Style.Disabled = FSlateRoundedBoxBrush(DisabledFill, Radius, DisabledOutline, 2.2f);
		Style.NormalPadding = FMargin(0.0f);
		Style.PressedPadding = FMargin(0.0f);
		return Style;
	}

	UCanvasPanelSlot* PlaceOnCanvas(UCanvasPanel* Canvas, UWidget* Widget, float X, float Y, float Width, float Height, int32 ZOrder)
	{
		UCanvasPanelSlot* Slot = Canvas->AddChildToCanvas(Widget);
		Slot->SetAutoSize(false);
		Slot->SetPosition(FVector2D(X, Y));
		Slot->SetSize(FVector2D(Width, Height));
		Slot->SetZOrder(ZOrder);
		return Slot;
	}

int32 ReadStartWeapon(UWorld* World)
	{
		UGameInstance* GameInstance = World ? World->GetGameInstance() : nullptr;
		if (!GameInstance)
		{
			return 0;
		}
		if (const FIntProperty* Property = FindFProperty<FIntProperty>(GameInstance->GetClass(), TEXT("StartWeaponId")))
		{
			return Property->GetPropertyValue_InContainer(GameInstance);
		}
		return 0;
}
}

bool UBigFishJellyMenuWidget::CaptureMenuScreenshot(UObject* WorldContextObject, const FString& FilePath)
{
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::LogAndReturnNull) : nullptr;
	UGameViewportClient* GameViewport = World ? World->GetGameViewport() : nullptr;
	TSharedPtr<SViewport> Viewport = GameViewport ? GameViewport->GetGameViewportWidget() : nullptr;
	if (!Viewport.IsValid())
	{
		return false;
	}
	TArray<FColor> Pixels;
	FIntVector Size;
	if (!FSlateApplication::Get().TakeScreenshot(Viewport.ToSharedRef(), Pixels, Size))
	{
		return false;
	}
	for (FColor& Pixel : Pixels)
	{
		Pixel.A = 255;
	}
	TArray64<uint8> Png;
	FImageUtils::PNGCompressImageArray(Size.X, Size.Y, Pixels, Png);
	return FFileHelper::SaveArrayToFile(Png, *FilePath);
}

void UBigFishJellyMenuWidget::TickMenuOverlay(UWorld* World)
{
	if (!World || !World->GetMapName().Contains(TEXT("MainMenu")))
	{
		return;
	}

	if (GJellyOverlayWorld.Get() != World)
	{
		GJellyOverlayWorld = World;
		GJellyOverlay.Reset();
	}

	if (UBigFishJellyMenuWidget* Existing = GJellyOverlay.Get())
	{
		if (IsValid(Existing))
		{
			Existing->RefreshOverlay();
			return;
		}
		GJellyOverlay.Reset();
	}

	TArray<UUserWidget*> Found;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UUserWidget::StaticClass(), true);
	UUserWidget* Source = nullptr;
	for (UUserWidget* Candidate : Found)
	{
		if (IsValid(Candidate) && Candidate->GetClass()->GetName().StartsWith(TEXT("WBP_MainMenu")))
		{
			Source = Candidate;
			break;
		}
	}
	if (!Source)
	{
		return;
	}

	UBigFishJellyMenuWidget* Overlay = CreateWidget<UBigFishJellyMenuWidget>(World, UBigFishJellyMenuWidget::StaticClass());
	if (!Overlay)
	{
		return;
	}
	Overlay->SetSourceMenu(Source);
	Overlay->AddToViewport(10000);
	Source->SetVisibility(ESlateVisibility::Collapsed);
	GJellyOverlay = Overlay;
	Overlay->RefreshOverlay();
}

void UBigFishJellyMenuWidget::SetSourceMenu(UUserWidget* InSourceMenu)
{
	SourceMenu = InSourceMenu;
	BuildOverlay();
}

void UBigFishJellyMenuWidget::BuildOverlay()
{
	if (!WidgetTree || DesignCanvas)
	{
		return;
	}

	SetVisibility(ESlateVisibility::Visible);
	SetIsFocusable(true);

	UCanvasPanel* RootCanvas = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("JellyMenuRoot"));
	WidgetTree->RootWidget = RootCanvas;

	UImage* Backdrop = WidgetTree->ConstructWidget<UImage>(UImage::StaticClass(), TEXT("JellyBackdrop"));
	Backdrop->SetBrush(FSlateRoundedBoxBrush(Srgb(9, 26, 50), 0.0f));
	Backdrop->SetVisibility(ESlateVisibility::Visible);
	UCanvasPanelSlot* BackdropSlot = RootCanvas->AddChildToCanvas(Backdrop);
	BackdropSlot->SetAnchors(FAnchors(0.0f, 0.0f, 1.0f, 1.0f));
	BackdropSlot->SetOffsets(FMargin(0.0f));
	BackdropSlot->SetZOrder(0);

	UScaleBox* ScaleBox = WidgetTree->ConstructWidget<UScaleBox>(UScaleBox::StaticClass(), TEXT("JellyDesignScale"));
	UCanvasPanelSlot* ScaleSlot = RootCanvas->AddChildToCanvas(ScaleBox);
	ScaleSlot->SetAnchors(FAnchors(0.0f, 0.0f, 1.0f, 1.0f));
	ScaleSlot->SetOffsets(FMargin(0.0f));
	ScaleSlot->SetZOrder(1);
	ScaleBox->SetStretch(EStretch::ScaleToFit);

	USizeBox* DesignSize = WidgetTree->ConstructWidget<USizeBox>(USizeBox::StaticClass(), TEXT("JellyDesignSize"));
	DesignSize->SetWidthOverride(1600.0f);
	DesignSize->SetHeightOverride(900.0f);
	if (UScaleBoxSlot* ScaleContentSlot = Cast<UScaleBoxSlot>(ScaleBox->SetContent(DesignSize)))
	{
		ScaleContentSlot->SetHorizontalAlignment(HAlign_Center);
		ScaleContentSlot->SetVerticalAlignment(VAlign_Center);
	}

	DesignCanvas = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("JellyDesignCanvas"));
	DesignSize->SetContent(DesignCanvas);

	if (UTexture2D* BackgroundTexture = LoadObject<UTexture2D>(nullptr, TEXT("/Game/Game/UI/Jelly/T_JellyMenuBackground.T_JellyMenuBackground")))
	{
		UImage* Background = WidgetTree->ConstructWidget<UImage>(UImage::StaticClass(), TEXT("JellyBackground"));
		Background->SetBrushFromTexture(BackgroundTexture, false);
		Background->SetVisibility(ESlateVisibility::Visible);
		PlaceOnCanvas(DesignCanvas, Background, 0.0f, 0.0f, 1600.0f, 900.0f, 0);
	}

	UBorder* BadgeShadow = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("JellyTimeBadgeShadow"));
	BadgeShadow->SetBrush(FSlateRoundedBoxBrush(Srgb(42, 118, 161), 17.0f));
	BadgeShadow->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(DesignCanvas, BadgeShadow, 74.0f, 80.0f, 244.0f, 39.0f, 5);
	UBorder* TimeBadge = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("JellyTimeBadge"));
	TimeBadge->SetBrush(FSlateRoundedBoxBrush(Srgb(255, 255, 255), 17.0f, Srgb(23, 63, 114), 2.2f));
	TimeBadge->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(DesignCanvas, TimeBadge, 74.0f, 77.0f, 244.0f, 39.0f, 6);
	AddLabel(TEXT("JellyTimeBadgeLabel"), TEXT("深海肉鸽 · 6 分钟生存"), 74.0f, 86.0f, 244.0f, 24.0f, 14.5f, Srgb(20, 49, 94), true, true);

	if (UTexture2D* MascotTexture = LoadObject<UTexture2D>(nullptr, TEXT("/Game/Game/UI/Jelly/T_JellyMascot.T_JellyMascot")))
	{
		UImage* Mascot = WidgetTree->ConstructWidget<UImage>(UImage::StaticClass(), TEXT("JellyMascot"));
		Mascot->SetBrushFromTexture(MascotTexture, false);
		Mascot->SetVisibility(ESlateVisibility::HitTestInvisible);
		PlaceOnCanvas(DesignCanvas, Mascot, 978.3f, 84.8f, 584.2f, 725.6f, 1);
	}

	LastUpgradeEnabled.Init(255, 4);
	LastWeaponSelected.Init(255, 2);

	for (int32 Index = 0; Index < 4; ++Index)
	{
		const float X = GUpgradeX[Index];
		const float Y = GUpgradeY[Index];
		UpgradeButtons.Add(AddJellyButton(FString::Printf(TEXT("JellyUpgradeButton%d"), Index), X, Y, GUpgradeWidth, GUpgradeHeight, UpgradeFill(Index), Srgb(23, 63, 114), 13.8f, 4.5f));

		UBorder* Chip = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), *FString::Printf(TEXT("JellyUpgradeChip%d"), Index));
		Chip->SetBrush(FSlateRoundedBoxBrush(Srgb(255, 255, 255), 16.65f, Srgb(23, 63, 114), 2.1f));
		Chip->SetVisibility(ESlateVisibility::HitTestInvisible);
		PlaceOnCanvas(DesignCanvas, Chip, X + 10.3f, Y + 11.0f, 33.3f, 33.3f, 2);

		UpgradeSymbols.Add(AddLabel(FString::Printf(TEXT("JellyUpgradeSymbol%d"), Index), GUpgradeSymbols[Index], X + 10.3f, Y + 16.0f, 33.3f, 22.0f, 16.0f, Srgb(23, 63, 114), true, true));
		UpgradeNames.Add(AddLabel(FString::Printf(TEXT("JellyUpgradeName%d"), Index), GUpgradeFallbackNames[Index], X + 51.5f, Y + 10.6f, 110.0f, 20.0f, 14.0f, Srgb(18, 56, 97), true, false));
		UpgradeDescriptions.Add(AddLabel(FString::Printf(TEXT("JellyUpgradeDesc%d"), Index), GUpgradeDescriptions[Index], X + 51.5f, Y + 30.4f, 110.0f, 15.0f, 10.0f, Srgb(18, 56, 97, 0.68f), false, false));
		UpgradeLevels.Add(AddLabel(FString::Printf(TEXT("JellyUpgradeLevel%d"), Index), TEXT("Lv.0"), X + GUpgradeWidth - 72.0f, Y + 12.0f, 62.0f, 15.0f, 9.5f, Srgb(18, 56, 97, 0.62f), false, true));
		UpgradePrices.Add(AddLabel(FString::Printf(TEXT("JellyUpgradePrice%d"), Index), TEXT("0"), X + GUpgradeWidth - 82.0f, Y + 25.2f, 72.0f, 21.0f, 13.0f, Srgb(220, 63, 112), true, true));
	}

	for (int32 Index = 0; Index < 2; ++Index)
	{
		const float Y = GWeaponY[Index];
		WeaponButtons.Add(AddJellyButton(FString::Printf(TEXT("JellyWeaponButton%d"), Index), GWeaponX, Y, GWeaponWidth, GWeaponHeight, Srgb(255, 255, 255), Srgb(23, 63, 114), 13.8f, 4.2f));

		UBorder* Chip = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), *FString::Printf(TEXT("JellyWeaponChip%d"), Index));
		Chip->SetBrush(FSlateRoundedBoxBrush(Srgb(233, 252, 255), 17.2f, Srgb(23, 63, 114), 2.1f));
		Chip->SetVisibility(ESlateVisibility::HitTestInvisible);
		PlaceOnCanvas(DesignCanvas, Chip, GWeaponX + 10.6f, Y + 9.6f, 34.4f, 34.4f, 2);

		WeaponSymbols.Add(AddLabel(FString::Printf(TEXT("JellyWeaponSymbol%d"), Index), GWeaponSymbols[Index], GWeaponX + 10.6f, Y + 15.0f, 34.4f, 22.0f, 16.0f, Srgb(23, 63, 114), true, true));
		WeaponTitles.Add(AddLabel(FString::Printf(TEXT("JellyWeaponTitle%d"), Index), GWeaponFallbackNames[Index], GWeaponX + 53.8f, Y + 10.2f, 120.0f, 20.0f, 14.0f, Srgb(18, 56, 97), true, false));
		WeaponDescriptions.Add(AddLabel(FString::Printf(TEXT("JellyWeaponDesc%d"), Index), GWeaponDescriptions[Index], GWeaponX + 53.8f, Y + 30.0f, 120.0f, 15.0f, 10.0f, Srgb(18, 56, 97, 0.68f), false, false));
	}

	UBorder* CoinShadow = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("JellyCoinShadow"));
	CoinShadow->SetBrush(FSlateRoundedBoxBrush(Srgb(42, 118, 161), 16.0f));
	CoinShadow->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(DesignCanvas, CoinShadow, 96.0f, 659.0f, 132.0f, 32.5f, 2);

	UBorder* CoinPill = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("JellyCoinPill"));
	CoinPill->SetBrush(FSlateRoundedBoxBrush(Srgb(255, 255, 255), 16.0f, Srgb(23, 63, 114), 2.2f));
	CoinPill->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(DesignCanvas, CoinPill, 96.0f, 655.0f, 132.0f, 32.5f, 3);

	UBorder* CoinIcon = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("JellyCoinIcon"));
	CoinIcon->SetBrush(FSlateRoundedBoxBrush(Srgb(255, 210, 63), 8.9f, Srgb(23, 63, 114), 1.8f));
	CoinIcon->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(DesignCanvas, CoinIcon, 104.5f, 661.6f, 17.8f, 17.8f, 4);
	AddLabel(TEXT("JellyCoinGlyph"), TEXT("金"), 104.5f, 663.0f, 17.8f, 15.0f, 9.0f, Srgb(23, 63, 114), true, true);
	GoldLabel = AddLabel(TEXT("JellyGoldValue"), TEXT("金币 0"), 125.0f, 658.7f, 96.0f, 24.0f, 13.0f, Srgb(18, 56, 97), true, false);

	StartButton = AddJellyButton(TEXT("JellyStartButton"), 96.0f, 764.4f, 859.2f, 56.5f, Srgb(255, 210, 63), Srgb(20, 49, 94), 17.3f, 6.7f);
	StartLabel = AddLabel(TEXT("JellyStartLabel"), TEXT("开始游戏"), 96.0f, 774.0f, 859.2f, 38.0f, 23.0f, Srgb(20, 49, 94), true, true);
	StartLabel->SetFont(JellyFont(false, 23.0f));

	StartButton->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleStartClicked);
	UpgradeButtons[0]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleBuyHealthClicked);
	UpgradeButtons[1]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleBuySharpClicked);
	UpgradeButtons[2]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleBuyStepClicked);
	UpgradeButtons[3]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleBuyHeadStartClicked);
	WeaponButtons[0]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleWeaponMissileClicked);
	WeaponButtons[1]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleWeaponBladeClicked);

	UButton* HelpButton = AddJellyButton(TEXT("JellyHelpButton"), 96.0f, 486.0f, 150.0f, 40.0f, Srgb(255, 255, 255), Srgb(23, 63, 114), 13.0f, 4.0f);
	AddLabel(TEXT("JellyHelpLabel"), TEXT("玩法说明"), 96.0f, 494.0f, 150.0f, 25.0f, 14.5f, Srgb(18, 56, 97), true, true);
	HelpButton->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleHelpClicked);

	HelpOverlay = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("JellyHelpOverlay"));
	PlaceOnCanvas(DesignCanvas, HelpOverlay, 0.0f, 0.0f, 1600.0f, 900.0f, 100);
	HelpOverlay->SetVisibility(ESlateVisibility::Collapsed);

	UButton* HelpBackdrop = WidgetTree->ConstructWidget<UButton>(UButton::StaticClass(), TEXT("JellyHelpBackdrop"));
	HelpBackdrop->SetStyle(MakeJellyStyle(Srgb(9, 26, 50, 0.78f), Srgb(9, 26, 50, 0.0f), 0.0f));
	PlaceOnCanvas(HelpOverlay, HelpBackdrop, 0.0f, 0.0f, 1600.0f, 900.0f, 0);
	HelpBackdrop->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleHelpCloseClicked);

	UBorder* HelpShadow = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("JellyHelpShadow"));
	HelpShadow->SetBrush(FSlateRoundedBoxBrush(Srgb(42, 118, 161), 24.0f));
	HelpShadow->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(HelpOverlay, HelpShadow, 390.0f, 157.0f, 820.0f, 650.0f, 1);
	UBorder* HelpCard = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("JellyHelpCard"));
	HelpCard->SetBrush(FSlateRoundedBoxBrush(Srgb(247, 253, 255), 24.0f, Srgb(23, 63, 114), 3.0f));
	HelpCard->SetVisibility(ESlateVisibility::Visible);
	PlaceOnCanvas(HelpOverlay, HelpCard, 390.0f, 150.0f, 820.0f, 650.0f, 2);

	UTextBlock* HelpTitle = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), TEXT("JellyHelpTitle"));
	HelpTitle->SetText(FText::FromString(TEXT("玩法说明")));
	HelpTitle->SetFont(JellyFont(true, 33.0f));
	HelpTitle->SetColorAndOpacity(FSlateColor(Srgb(20, 49, 94)));
	HelpTitle->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(HelpOverlay, HelpTitle, 438.0f, 196.0f, 500.0f, 48.0f, 5);

	UTextBlock* HelpBody = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), TEXT("JellyHelpBody"));
	HelpBody->SetText(FText::FromString(TEXT(
		"6 分钟一局。4:48 最终 Boss 出现，6:00 前击倒它即可获胜。\n\n"
		"开局选导弹或镰刀；WASD 移动，武器自动攻击。击杀小怪捡经验，升级后从三项强化里选一项。\n\n"
		"0:18 起，每 30 秒出现一座目标塔，击倒后选一项塔奖励。\n\n"
		"0:24 起，五只中场 Boss 会陆续出现并留在场上。最终 Boss 出现时，剩余的目标塔会被清掉。\n\n"
		"每 30 秒生成一个血瓶，场上最多 3 个。拾取回复 10 点生命，满血时不会消耗。\n\n"
		"按 Esc 或 P 暂停。")));
	HelpBody->SetFont(JellyFont(false, 19.5f));
	HelpBody->SetColorAndOpacity(FSlateColor(Srgb(22, 62, 99)));
	HelpBody->SetAutoWrapText(true);
	HelpBody->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(HelpOverlay, HelpBody, 442.0f, 268.0f, 716.0f, 490.0f, 5);

	UButton* HelpCloseButton = AddJellyButtonOn(HelpOverlay, TEXT("JellyHelpCloseButton"), 1080.0f, 190.0f, 86.0f, 36.0f, Srgb(255, 210, 63), Srgb(20, 49, 94), 11.0f, 3.0f);
	UTextBlock* HelpCloseLabel = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), TEXT("JellyHelpCloseLabel"));
	HelpCloseLabel->SetText(FText::FromString(TEXT("关闭")));
	HelpCloseLabel->SetFont(JellyFont(true, 14.0f));
	HelpCloseLabel->SetColorAndOpacity(FSlateColor(Srgb(20, 49, 94)));
	HelpCloseLabel->SetJustification(ETextJustify::Center);
	HelpCloseLabel->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(HelpOverlay, HelpCloseLabel, 1080.0f, 198.0f, 86.0f, 24.0f, 5);
	HelpCloseButton->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleHelpCloseClicked);
}

UButton* UBigFishJellyMenuWidget::AddJellyButton(const FString& Name, float X, float Y, float Width, float Height, const FLinearColor& Fill, const FLinearColor& Outline, float Radius, float ShadowOffset)
{
	return AddJellyButtonOn(DesignCanvas, Name, X, Y, Width, Height, Fill, Outline, Radius, ShadowOffset);
}

UButton* UBigFishJellyMenuWidget::AddJellyButtonOn(UCanvasPanel* Parent, const FString& Name, float X, float Y, float Width, float Height, const FLinearColor& Fill, const FLinearColor& Outline, float Radius, float ShadowOffset)
{
	if (!Parent)
	{
		return nullptr;
	}
	UBorder* Shadow = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), *(Name + TEXT("Shadow")));
	Shadow->SetBrush(FSlateRoundedBoxBrush(Srgb(42, 118, 161), Radius));
	Shadow->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(Parent, Shadow, X, Y + ShadowOffset, Width, Height, 2);

	UButton* Button = WidgetTree->ConstructWidget<UButton>(UButton::StaticClass(), *Name);
	Button->SetStyle(MakeJellyStyle(Fill, Outline, Radius));
	Button->SetVisibility(ESlateVisibility::Visible);
	PlaceOnCanvas(Parent, Button, X, Y, Width, Height, 3);
	return Button;
}

UTextBlock* UBigFishJellyMenuWidget::AddLabel(const FString& Name, const FString& Text, float X, float Y, float Width, float Height, float FontSize, const FLinearColor& Color, bool bBold, bool bCenter)
{
	UTextBlock* Label = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), *Name);
	Label->SetText(FText::FromString(Text));
	Label->SetFont(JellyFont(bBold, FontSize));
	Label->SetColorAndOpacity(FSlateColor(Color));
	Label->SetJustification(bCenter ? ETextJustify::Center : ETextJustify::Left);
	Label->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(DesignCanvas, Label, X, Y, Width, Height, 12);
	return Label;
}

FString UBigFishJellyMenuWidget::SourceText(const TCHAR* WidgetName, const TCHAR* Fallback) const
{
	if (!SourceMenu || !SourceMenu->WidgetTree)
	{
		return Fallback;
	}
	if (const UTextBlock* Block = Cast<UTextBlock>(SourceMenu->WidgetTree->FindWidget(FName(WidgetName))))
	{
		const FString Value = Block->GetText().ToString();
		return Value.IsEmpty() ? FString(Fallback) : Value;
	}
	return Fallback;
}

bool UBigFishJellyMenuWidget::SourceButtonEnabled(const TCHAR* ButtonName) const
{
	if (!SourceMenu || !SourceMenu->WidgetTree)
	{
		return false;
	}
	if (const UButton* Button = Cast<UButton>(SourceMenu->WidgetTree->FindWidget(FName(ButtonName))))
	{
		return Button->GetIsEnabled();
	}
	return false;
}

void UBigFishJellyMenuWidget::RefreshText(UTextBlock* Label, const FString& Text)
{
	if (!Label)
	{
		return;
	}
	if (!Label->GetText().ToString().Equals(Text))
	{
		Label->SetText(FText::FromString(Text));
	}
}

void UBigFishJellyMenuWidget::ApplyUpgradeState(int32 Index, bool bEnabled)
{
	if (!UpgradeButtons.IsValidIndex(Index) || LastUpgradeEnabled[Index] == static_cast<uint8>(bEnabled))
	{
		return;
	}
	LastUpgradeEnabled[Index] = static_cast<uint8>(bEnabled);
	UpgradeButtons[Index]->SetIsEnabled(bEnabled);
	const FLinearColor Ink = bEnabled ? Srgb(18, 56, 97) : Srgb(82, 103, 122, 0.62f);
	const FLinearColor SubInk = bEnabled ? Srgb(18, 56, 97, 0.68f) : Srgb(82, 103, 122, 0.5f);
	const FLinearColor PriceInk = bEnabled ? Srgb(220, 63, 112) : Srgb(82, 103, 122, 0.62f);
	UpgradeNames[Index]->SetColorAndOpacity(FSlateColor(Ink));
	UpgradeSymbols[Index]->SetColorAndOpacity(FSlateColor(Ink));
	UpgradeDescriptions[Index]->SetColorAndOpacity(FSlateColor(SubInk));
	UpgradeLevels[Index]->SetColorAndOpacity(FSlateColor(SubInk));
	UpgradePrices[Index]->SetColorAndOpacity(FSlateColor(PriceInk));
}

void UBigFishJellyMenuWidget::ApplyWeaponState(int32 Index, bool bSelected)
{
	if (!WeaponButtons.IsValidIndex(Index) || LastWeaponSelected[Index] == static_cast<uint8>(bSelected))
	{
		return;
	}
	LastWeaponSelected[Index] = static_cast<uint8>(bSelected);
	const FLinearColor Fill = bSelected ? Srgb(255, 248, 194) : Srgb(255, 255, 255);
	const FLinearColor Outline = bSelected ? Srgb(255, 91, 138) : Srgb(23, 63, 114);
	WeaponButtons[Index]->SetStyle(MakeJellyStyle(Fill, Outline, 13.8f));
}

void UBigFishJellyMenuWidget::RefreshLabels()
{
	FString Gold = SourceText(TEXT("TxtGold"), TEXT("0"));
	if (!Gold.Contains(TEXT("金币")))
	{
		Gold = TEXT("金币 ") + Gold;
	}
	RefreshText(GoldLabel, Gold);
	RefreshText(StartLabel, SourceText(TEXT("TxtStart"), TEXT("开始游戏")));

	for (int32 Index = 0; Index < 4; ++Index)
	{
		RefreshText(UpgradeNames[Index], SourceText(GUpgradeNames[Index], GUpgradeFallbackNames[Index]));
		FString Level = SourceText(GUpgradeLevels[Index], TEXT("0"));
		if (!Level.Contains(TEXT("Lv"), ESearchCase::IgnoreCase) && !Level.Contains(TEXT("级")))
		{
			Level = TEXT("Lv.") + Level;
		}
		RefreshText(UpgradeLevels[Index], Level);
		RefreshText(UpgradePrices[Index], SourceText(GUpgradePrices[Index], TEXT("0")));
	}
	for (int32 Index = 0; Index < 2; ++Index)
	{
		RefreshText(WeaponTitles[Index], SourceText(GWeaponNameWidgets[Index], GWeaponFallbackNames[Index]));
	}
}

void UBigFishJellyMenuWidget::ConfigureUiInput()
{
	if (bStartRequested)
	{
		return;
	}
	APlayerController* PlayerController = GetOwningPlayer();
	if (!PlayerController)
	{
		return;
	}
	if (bInputConfigured && PlayerController->bShowMouseCursor)
	{
		return;
	}
	FInputModeUIOnly InputMode;
	InputMode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	InputMode.SetWidgetToFocus(TakeWidget());
	PlayerController->SetInputMode(InputMode);
	PlayerController->bShowMouseCursor = true;
	bInputConfigured = true;
}

void UBigFishJellyMenuWidget::RefreshOverlay()
{
	if (!SourceMenu || !SourceMenu->WidgetTree || !DesignCanvas)
	{
		return;
	}
	RefreshLabels();

	for (int32 Index = 0; Index < 4; ++Index)
	{
		const FString Price = SourceText(GUpgradePrices[Index], TEXT(""));
		const bool bMaxed = Price.Contains(TEXT("满")) || Price.Contains(TEXT("MAX"), ESearchCase::IgnoreCase);
		ApplyUpgradeState(Index, SourceButtonEnabled(GUpgradeButtons[Index]) && !bMaxed);
	}

	const int32 Choice = ReadStartWeapon(GetWorld());
	for (int32 Index = 0; Index < 2; ++Index)
	{
		ApplyWeaponState(Index, Choice == Index);
	}
	LastWeaponChoice = Choice;
	ConfigureUiInput();
}

void UBigFishJellyMenuWidget::ForwardButtonClick(const TCHAR* ButtonName)
{
	if (!SourceMenu || !SourceMenu->WidgetTree)
	{
		return;
	}
	if (UButton* Button = Cast<UButton>(SourceMenu->WidgetTree->FindWidget(FName(ButtonName))))
	{
		if (Button->GetIsEnabled())
		{
			Button->OnClicked.Broadcast();
		}
	}
}

void UBigFishJellyMenuWidget::HandleStartClicked()
{
	bStartRequested = true;
	ForwardButtonClick(TEXT("BtnStart"));
}

void UBigFishJellyMenuWidget::HandleBuyHealthClicked()
{
	ForwardButtonClick(TEXT("BtnBuyHealth"));
}

void UBigFishJellyMenuWidget::HandleBuySharpClicked()
{
	ForwardButtonClick(TEXT("BtnBuySharp"));
}

void UBigFishJellyMenuWidget::HandleBuyStepClicked()
{
	ForwardButtonClick(TEXT("BtnBuyStep"));
}

void UBigFishJellyMenuWidget::HandleBuyHeadStartClicked()
{
	ForwardButtonClick(TEXT("BtnBuyHeadStart"));
}

void UBigFishJellyMenuWidget::HandleWeaponMissileClicked()
{
	ForwardButtonClick(TEXT("BtnWeaponMissile"));
}

void UBigFishJellyMenuWidget::HandleWeaponBladeClicked()
{
	ForwardButtonClick(TEXT("BtnWeaponBlade"));
}

void UBigFishJellyMenuWidget::HandleHelpClicked()
{
	SetHelpVisible(true);
}

void UBigFishJellyMenuWidget::HandleHelpCloseClicked()
{
	SetHelpVisible(false);
}

void UBigFishJellyMenuWidget::SetHelpVisible(bool bVisible)
{
	if (HelpOverlay)
	{
		HelpOverlay->SetVisibility(bVisible ? ESlateVisibility::Visible : ESlateVisibility::Collapsed);
	}
}

FReply UBigFishJellyMenuWidget::NativeOnMouseButtonDown(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent)
{
	return FReply::Handled();
}
