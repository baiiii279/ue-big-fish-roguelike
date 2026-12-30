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
	const TCHAR* const GUpgradeDescriptions[4] = { TEXT("生命上限 +2"), TEXT("提升伤害"), TEXT("提升移速"), TEXT("获得开局加成") };
	const float GUpgradeX[4] = { 83.0f, 271.0f, 83.0f, 271.0f };
	const float GUpgradeY[4] = { 458.0f, 458.0f, 560.0f, 560.0f };

	const TCHAR* const GWeaponNameWidgets[2] = { TEXT("TxtMissile"), TEXT("TxtBlade") };
	const TCHAR* const GWeaponFallbackNames[2] = { TEXT("导弹"), TEXT("镰刀") };
	const TCHAR* const GWeaponDescriptions[2] = { TEXT("远程单发"), TEXT("环绕切割") };
	const float GWeaponY[2] = { 459.0f, 567.0f };
	constexpr float GWeaponRadius = 22.0f;

	FLinearColor Srgb(uint8 R, uint8 G, uint8 B, float Alpha = 1.0f)
	{
		FLinearColor Color = FLinearColor::FromSRGBColor(FColor(R, G, B));
		Color.A = Alpha;
		return Color;
	}

	// The painted card faces are part of the background. Only draw their interaction states.
	FButtonStyle MakeHarborStyle(float Radius, bool bSelected = false)
	{
		const FLinearColor Gold = Srgb(255, 170, 25);
		FButtonStyle Style;
		Style.Normal = FSlateRoundedBoxBrush(FLinearColor::Transparent, Radius, bSelected ? Gold : FLinearColor::Transparent, 4.0f);
		Style.Hovered = FSlateRoundedBoxBrush(Srgb(255, 255, 245, 0.18f), Radius, bSelected ? Gold : Srgb(79, 168, 247), 3.5f);
		Style.Pressed = FSlateRoundedBoxBrush(Srgb(22, 57, 128, 0.14f), Radius, Gold, 4.0f);
		Style.Disabled = FSlateRoundedBoxBrush(Srgb(117, 140, 166, 0.16f), Radius);
		return Style;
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

	if (UTexture2D* BackgroundTexture = LoadObject<UTexture2D>(nullptr, TEXT("/Game/Game/Harbor/T_HarborMenu.T_HarborMenu")))
	{
		UImage* Background = WidgetTree->ConstructWidget<UImage>(UImage::StaticClass(), TEXT("JellyBackground"));
		Background->SetBrushFromTexture(BackgroundTexture, false);
		Background->SetVisibility(ESlateVisibility::Visible);
		PlaceOnCanvas(DesignCanvas, Background, 0.0f, 0.0f, 1600.0f, 900.0f, 0);
	}

	LastUpgradeEnabled.Init(255, 4);
	LastWeaponSelected.Init(255, 2);
	const FLinearColor Navy = Srgb(21, 51, 117);
	GoldLabel = AddLabel(TEXT("JellyGoldValue"), TEXT("0"), 511.0f, 392.0f, 117.0f, 40.0f, 21.0f, Srgb(255, 250, 225), true, true);

	for (int32 Index = 0; Index < 4; ++Index)
	{
		const float X = GUpgradeX[Index];
		const float Y = GUpgradeY[Index];
		UButton* Button = AddHarborButton(FString::Printf(TEXT("JellyUpgradeButton%d"), Index), X, Y, 178.0f, 92.0f, 21.0f);
		Button->SetToolTipText(FText::FromString(GUpgradeDescriptions[Index]));
		UpgradeButtons.Add(Button);
		UpgradeNames.Add(AddLabel(FString::Printf(TEXT("JellyUpgradeName%d"), Index), GUpgradeFallbackNames[Index], X + 85.0f, Y + 6.0f, 86.0f, 30.0f, 17.0f, Navy, true, true));
		UpgradeLevels.Add(AddLabel(FString::Printf(TEXT("JellyUpgradeLevel%d"), Index), TEXT("Lv.0"), X + 85.0f, Y + 36.0f, 86.0f, 19.0f, 11.0f, Navy, false, true));
		UpgradePrices.Add(AddLabel(FString::Printf(TEXT("JellyUpgradePrice%d"), Index), TEXT("0"), X + 85.0f, Y + 56.0f, 86.0f, 24.0f, 13.0f, Navy, true, true));
	}

	for (int32 Index = 0; Index < 2; ++Index)
	{
		const float Y = GWeaponY[Index];
		UButton* Button = AddHarborButton(FString::Printf(TEXT("JellyWeaponButton%d"), Index), 460.0f, Y, 244.0f, 101.0f, GWeaponRadius);
		Button->SetToolTipText(FText::FromString(GWeaponDescriptions[Index]));
		WeaponButtons.Add(Button);
		WeaponTitles.Add(AddLabel(FString::Printf(TEXT("JellyWeaponTitle%d"), Index), GWeaponFallbackNames[Index], 620.0f, Y + 20.0f, 78.0f, 32.0f, 18.0f, Navy, true, true));
		WeaponDescriptions.Add(AddLabel(FString::Printf(TEXT("JellyWeaponDesc%d"), Index), GWeaponDescriptions[Index], 620.0f, Y + 55.0f, 78.0f, 24.0f, 12.0f, Navy, true, true));
	}

	StartButton = AddHarborButton(TEXT("JellyStartButton"), 80.0f, 690.0f, 414.0f, 89.0f, 44.0f);
	StartButton->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleStartClicked);
	UpgradeButtons[0]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleBuyHealthClicked);
	UpgradeButtons[1]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleBuySharpClicked);
	UpgradeButtons[2]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleBuyStepClicked);
	UpgradeButtons[3]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleBuyHeadStartClicked);
	WeaponButtons[0]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleWeaponMissileClicked);
	WeaponButtons[1]->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleWeaponBladeClicked);

	UButton* HelpButton = AddHarborButton(TEXT("JellyHelpButton"), 513.0f, 706.0f, 187.0f, 56.0f, 28.0f);
	HelpButton->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleHelpClicked);

	HelpOverlay = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("JellyHelpOverlay"));
	PlaceOnCanvas(DesignCanvas, HelpOverlay, 0.0f, 0.0f, 1600.0f, 900.0f, 100);
	HelpOverlay->SetVisibility(ESlateVisibility::Collapsed);

	UButton* HelpBackdrop = WidgetTree->ConstructWidget<UButton>(UButton::StaticClass(), TEXT("JellyHelpBackdrop"));
	HelpBackdrop->SetStyle(MakeJellyStyle(Srgb(9, 26, 50, 0.78f), Srgb(9, 26, 50, 0.0f), 0.0f));
	PlaceOnCanvas(HelpOverlay, HelpBackdrop, 0.0f, 0.0f, 1600.0f, 900.0f, 0);
	HelpBackdrop->OnClicked.AddUniqueDynamic(this, &UBigFishJellyMenuWidget::HandleHelpCloseClicked);

	UBorder* HelpShadow = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("JellyHelpShadow"));
	HelpShadow->SetBrush(FSlateRoundedBoxBrush(Srgb(19, 47, 105), 24.0f));
	HelpShadow->SetVisibility(ESlateVisibility::HitTestInvisible);
	PlaceOnCanvas(HelpOverlay, HelpShadow, 390.0f, 157.0f, 820.0f, 650.0f, 1);
	UBorder* HelpCard = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("JellyHelpCard"));
	HelpCard->SetBrush(FSlateRoundedBoxBrush(Srgb(255, 249, 235), 24.0f, Srgb(237, 176, 84), 4.0f));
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
		"8 分钟一局。6:00 最终 Boss 出现，8:00 前击倒它即可获胜。\n\n"
		"开局选导弹或镰刀；WASD 移动，武器自动攻击。击杀小怪捡经验，升级后从三项强化里选一项。\n\n"
		"0:18 起，每 30 秒出现一座目标塔，击倒后选一项塔奖励。\n\n"
		"1:00、2:00、3:00、4:00、5:00 各出现一只中场 Boss，未击倒的会留在场上。最终 Boss 出现时，剩余的目标塔会被清掉。\n\n"
		"每 30 秒生成一个血瓶，场上最多 3 个。拾取回复 10 点生命，满血时不会消耗。\n\n"
		"按 Esc 或 P 暂停。")));
	HelpBody->SetFont(JellyFont(false, 18.0f));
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

UButton* UBigFishJellyMenuWidget::AddHarborButton(const FString& Name, float X, float Y, float Width, float Height, float Radius)
{
	UButton* Button = WidgetTree->ConstructWidget<UButton>(UButton::StaticClass(), *Name);
	Button->SetStyle(MakeHarborStyle(Radius));
	PlaceOnCanvas(DesignCanvas, Button, X, Y, Width, Height, 3);
	return Button;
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
	const FLinearColor Ink = bEnabled ? Srgb(21, 51, 117) : Srgb(69, 86, 115);
	const FLinearColor SubInk = bEnabled ? Srgb(54, 81, 136) : Srgb(80, 94, 114);
	const FLinearColor PriceInk = bEnabled ? Srgb(173, 80, 18) : Srgb(101, 80, 74);
	UpgradeNames[Index]->SetColorAndOpacity(FSlateColor(Ink));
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
	WeaponButtons[Index]->SetStyle(MakeHarborStyle(GWeaponRadius, bSelected));
	RefreshText(WeaponDescriptions[Index], bSelected ? TEXT("已选择") : GWeaponDescriptions[Index]);
	WeaponDescriptions[Index]->SetColorAndOpacity(FSlateColor(bSelected ? Srgb(164, 77, 14) : Srgb(66, 89, 139)));
}

void UBigFishJellyMenuWidget::RefreshLabels()
{
	FString Gold = SourceText(TEXT("TxtGold"), TEXT("0"));
	Gold.RemoveFromStart(TEXT("金币"));
	Gold.TrimStartInline();
	Gold.RemoveFromStart(TEXT("："));
	Gold.RemoveFromStart(TEXT(":"));
	RefreshText(GoldLabel, Gold.TrimStart());

	for (int32 Index = 0; Index < 4; ++Index)
	{
		RefreshText(UpgradeNames[Index], SourceText(GUpgradeNames[Index], GUpgradeFallbackNames[Index]));
		FString Level = SourceText(GUpgradeLevels[Index], TEXT("0"));
		if (!Level.Contains(TEXT("Lv"), ESearchCase::IgnoreCase) && !Level.Contains(TEXT("级")))
		{
			Level = TEXT("Lv.") + Level;
		}
		RefreshText(UpgradeLevels[Index], Level);
		FString Price = SourceText(GUpgradePrices[Index], TEXT("0"));
		Price.RemoveFromStart(TEXT("价格"));
		Price.TrimStartInline();
		FString NumericPrice = Price;
		NumericPrice.ReplaceInline(TEXT(","), TEXT(""));
		RefreshText(UpgradePrices[Index], NumericPrice.IsNumeric() ? Price + TEXT(" 金") : Price);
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
