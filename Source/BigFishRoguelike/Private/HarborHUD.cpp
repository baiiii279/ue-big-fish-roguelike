#include "HarborHUD.h"

#include "Blueprint/WidgetTree.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Components/Border.h"
#include "Components/Button.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/Image.h"
#include "Components/ProgressBar.h"
#include "Components/ScaleBox.h"
#include "Components/ScaleBoxSlot.h"
#include "Components/TextBlock.h"
#include "Fonts/CompositeFont.h"
#include "GameFramework/Actor.h"
#include "Misc/Paths.h"
#include "Styling/SlateTypes.h"

namespace HarborUI
{
	namespace
	{
		FLinearColor Ink(uint32 RGB, float Alpha = 1.f)
		{
			auto Color = FLinearColor::FromSRGBColor(FColor(RGB >> 16, RGB >> 8, RGB));
			Color.A = Alpha;
			return Color;
		}

		void Lettering(UTextBlock* Text, float Size, FLinearColor Color, bool bShadow)
		{
			static const FString Font = FPaths::FileExists(TEXT("C:/Windows/Fonts/msyhbd.ttc"))
				? FString(TEXT("C:/Windows/Fonts/msyhbd.ttc"))
				: FPaths::EngineContentDir() / TEXT("Slate/Fonts/DroidSansFallback.ttf");
			static const TSharedPtr<const FCompositeFont> Typeface = MakeShared<FCompositeFont>(
				TEXT("Bold"), Font, EFontHinting::Default, EFontLoadingPolicy::LazyLoad);
			Text->SetFont(FSlateFontInfo(Typeface, Size));
			Text->SetColorAndOpacity(FSlateColor(Color));
			Text->SetShadowOffset(bShadow ? FVector2D(0, 1.5) : FVector2D::ZeroVector);
			Text->SetShadowColorAndOpacity(bShadow ? Ink(0x0c1b46, .95f) : FLinearColor::Transparent);
		}

		UCanvasPanel* Group(UCanvasPanel* Root, FName Name, float W, float H, const TCHAR* Frame = nullptr)
		{
			UWidgetTree* Tree = Root->GetTypedOuter<UWidgetTree>();
			UCanvasPanel* Panel = Tree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), Name);
			Panel->SetVisibility(ESlateVisibility::HitTestInvisible);
			Place(Root, Panel, 0, 0, W, H);
			if (Frame)
			{
				UImage* Back = Tree->ConstructWidget<UImage>();
				Back->SetBrush(Art(Frame, W, H));
				Place(Panel, Back, 0, 0, W, H);
			}
			return Panel;
		}

		UTextBlock* Caption(UWidgetTree* Tree, const TCHAR* Value)
		{
			UTextBlock* Text = Tree->ConstructWidget<UTextBlock>();
			Text->SetText(FText::FromString(Value));
			return Text;
		}
	}

	int32 MidBossTier(const AActor* Actor)
	{
		static const FName Tags[] = { TEXT("R8MidBoss1"), TEXT("R8MidBoss2"), TEXT("R8MidBoss3"), TEXT("R8MidBoss4"), TEXT("R8MidBoss5") };
		for (int32 Index = 0; Index < UE_ARRAY_COUNT(Tags); ++Index)
		{
			if (Actor->ActorHasTag(Tags[Index]))
			{
				return Index + 1;
			}
		}
		return 0;
	}

	FSlateVectorImageBrush Art(const TCHAR* File, float Width, float Height)
	{
		return FSlateVectorImageBrush(FPaths::ProjectContentDir() / TEXT("Slate/Harbor") / File, FVector2f(Width, Height));
	}

	float LayoutScale(FVector2D View)
	{
		// UMG has already applied the project's DPI curve. Fit the remaining local space once.
		return View.X > 0 && View.Y > 0 ? static_cast<float>(FMath::Min(View.X / 1600., View.Y / 900.)) : 1.f;
	}

	void Place(UCanvasPanel* Parent, UWidget* Child, float X, float Y, float W, float H)
	{
		UCanvasPanelSlot* Cell = Parent->AddChildToCanvas(Child);
		Cell->SetPosition(FVector2D(X, Y));
		Cell->SetSize(FVector2D(W, H));
	}

	void Dock(UWidget* GroupWidget, FVector2D Anchor, FVector2D Offset, float Scale)
	{
		UCanvasPanelSlot* Cell = GroupWidget ? Cast<UCanvasPanelSlot>(GroupWidget->Slot) : nullptr;
		if (!Cell)
		{
			return;
		}
		if (Cell->GetPosition().Equals(Offset * Scale, .01) && Cell->GetAlignment().Equals(Anchor))
		{
			return;
		}
		Cell->SetAnchors(FAnchors(Anchor.X, Anchor.Y));
		Cell->SetAlignment(Anchor);
		Cell->SetPosition(Offset * Scale);
		GroupWidget->SetRenderTransformPivot(Anchor);
		GroupWidget->SetRenderScale(FVector2D(Scale, Scale));
	}

	void Label(UCanvasPanel* Parent, UTextBlock* Text, float X, float Y, float W, float H, float Size, FLinearColor Color, bool bShadow)
	{
		if (!Text)
		{
			return;
		}
		Lettering(Text, Size, Color, bShadow);
		Text->SetJustification(ETextJustify::Center);
		Text->SetAutoWrapText(false);
		Text->SetMinDesiredWidth(0);
		UScaleBox* Fit = Parent->GetTypedOuter<UWidgetTree>()->ConstructWidget<UScaleBox>();
		Fit->SetStretch(EStretch::ScaleToFit);
		Fit->SetStretchDirection(EStretchDirection::DownOnly);
		UScaleBoxSlot* Cell = CastChecked<UScaleBoxSlot>(Fit->SetContent(Text));
		Cell->SetHorizontalAlignment(HAlign_Center);
		Cell->SetVerticalAlignment(VAlign_Center);
		Place(Parent, Fit, X, Y, W, H);
	}

	void Meter(UProgressBar* Bar, bool bExperience, bool bFramed)
	{
		FProgressBarStyle Style;
		Style.BackgroundImage = FSlateRoundedBoxBrush(Ink(0x0c1d4c), 12.f, Ink(0xffda86), 2.f);
		if (!bFramed)
		{
			Style.BackgroundImage.DrawAs = ESlateBrushDrawType::NoDrawType;
		}
		Style.FillImage = Art(bExperience ? TEXT("Tide.svg") : TEXT("Coral.svg"), 244, 24);
		Bar->SetWidgetStyle(Style);
		Bar->SetBarFillType(EProgressBarFillType::LeftToRight);
		Bar->SetBarFillStyle(EProgressBarFillStyle::Mask);
		Bar->SetBorderPadding(bFramed ? FVector2D(3, 3) : FVector2D::ZeroVector);
		Bar->SetFillColorAndOpacity(FLinearColor::White);
	}

	void StyleTower(UWidgetTree* Tree)
	{
		if (UProgressBar* Bar = Cast<UProgressBar>(Tree->FindWidget(TEXT("BarHP"))))
		{
			Meter(Bar, false, true);
		}
		if (UTextBlock* Text = Cast<UTextBlock>(Tree->FindWidget(TEXT("TxtHP"))))
		{
			Lettering(Text, 13, FLinearColor::White, true);
		}
	}

	void BuildHUD(UWidgetTree* Tree)
	{
		auto* Root = Cast<UCanvasPanel>(Tree->RootWidget);
		auto* HP = Cast<UProgressBar>(Tree->FindWidget(TEXT("BarHealth")));
		auto* XP = Cast<UProgressBar>(Tree->FindWidget(TEXT("BarXP")));
		auto* Map = Tree->FindWidget(TEXT("Minimap"));
		auto Field = [Tree](FName Name) { return Cast<UTextBlock>(Tree->FindWidget(Name)); };
		if (!Root || !HP || !XP || !Map || !Field(TEXT("TxtHealth")) || !Field(TEXT("TxtXP"))
			|| !Field(TEXT("TxtTime")) || Tree->FindWidget(TEXT("HarborVitals")))
		{
			return;
		}

		// Reparent the live fields. Blueprint references, data bindings and map visibility stay intact.
		UCanvasPanel* Vitals = Group(Root, TEXT("HarborVitals"), 400, 172, TEXT("Vitals.svg"));
		Meter(HP);
		Meter(XP, true);
		Place(Vitals, HP, 140, 29, 234, 24);
		Place(Vitals, XP, 140, 70, 234, 18);
		Label(Vitals, Field(TEXT("TxtHealth")), 144, 28, 220, 26, 14);
		Label(Vitals, Field(TEXT("TxtXP")), 144, 68, 220, 22, 11.5f);
		Label(Vitals, Caption(Tree, TEXT("Lv.")), 21, 86, 31, 25, 12, Ink(0xffdf96));
		Label(Vitals, Field(TEXT("TxtLevel")), 51, 86, 38, 25, 14);
		struct FStat { const TCHAR* Name; const TCHAR* Title; float X; };
		const FStat Stats[] = {
			{TEXT("TxtAttack"), TEXT("攻击"), 53}, {TEXT("TxtSpeed"), TEXT("移速"), 149},
			{TEXT("TxtKills"), TEXT("击杀"), 245}, {TEXT("TxtRunGold"), TEXT("金币"), 340}
		};
		for (const FStat& Stat : Stats)
		{
			Label(Vitals, Caption(Tree, Stat.Title), Stat.X, 116, 46, 18, 10.5f, Ink(0x4b5980), false);
			Label(Vitals, Field(Stat.Name), Stat.X - 2, 132, 50, 24, 14, Ink(0x102e66), false);
		}

		UCanvasPanel* Clock = Group(Root, TEXT("HarborClock"), 226, 76, TEXT("Clock.svg"));
		Label(Clock, Field(TEXT("TxtTime")), 74, 11, 111, 44, 23);
		Label(Clock, Field(TEXT("TxtBossTime")), 74, 12, 111, 42, 16, Ink(0xffe7a5));

		UCanvasPanel* Chart = Group(Root, TEXT("HarborMap"), 208, 244);
		Place(Chart, Map, 0, 0, 208, 208);
		UImage* Ribbon = Tree->ConstructWidget<UImage>();
		Ribbon->SetBrush(Art(TEXT("Tower.svg"), 186, 42));
		Place(Chart, Ribbon, 11, 199, 186, 42);
		Label(Chart, Field(TEXT("TxtTower")), 67, 204, 86, 32, 14);

		UCanvasPanel* Notices = Group(Root, TEXT("HarborNotices"), 560, 92);
		if (auto* Box = Cast<UBorder>(Tree->FindWidget(TEXT("TowerToastBox"))))
		{
			Box->SetBrush(FSlateRoundedBoxBrush(Ink(0x102b69, .95f), 21.f, Ink(0xffdb8d), 2.f));
			Box->SetBrushColor(FLinearColor::White);
			Box->SetPadding(FMargin(12, 3));
			Box->SetHorizontalAlignment(HAlign_Center);
			Box->SetVerticalAlignment(VAlign_Center);
			Place(Notices, Box, 130, 48, 300, 44);
		}
		if (auto* Toast = Field(TEXT("TxtTowerToast")))
		{
			Lettering(Toast, 15, Ink(0xfff1bd), true);
			Toast->SetJustification(ETextJustify::Center);
		}
		Label(Notices, Field(TEXT("TxtEvolveHint")), 0, 0, 560, 40, 16, Ink(0xfff4bf));
		for (const TCHAR* Old : { TEXT("BorderHealth"), TEXT("BorderInfo"), TEXT("LblTime"), TEXT("LblHealth"),
			TEXT("LblAttack"), TEXT("LblSpeed"), TEXT("LblKills"), TEXT("LblLevel"), TEXT("LblXP"), TEXT("LblRunGold") })
		{
			if (auto* Widget = Tree->FindWidget(Old))
			{
				Widget->SetVisibility(ESlateVisibility::Collapsed);
			}
		}
	}

	void UpdateHUD(UWidgetTree* Tree, float Scale)
	{
		UWidget* Vitals = Tree->FindWidget(TEXT("HarborVitals"));
		if (!Vitals)
		{
			return;
		}
		if (!CastChecked<UCanvasPanelSlot>(Vitals->Slot)->GetPosition().Equals(FVector2D(18, 16) * Scale, .01))
		{
			Dock(Vitals, FVector2D(0, 0), FVector2D(18, 16), Scale);
			Dock(Tree->FindWidget(TEXT("HarborClock")), FVector2D(.5, 0), FVector2D(0, 10), Scale);
			Dock(Tree->FindWidget(TEXT("HarborMap")), FVector2D(1, 0), FVector2D(-18, 16), Scale);
			Dock(Tree->FindWidget(TEXT("HarborNotices")), FVector2D(.5, 1), FVector2D(0, -34), Scale);
		}
		UWidget* Box = Tree->FindWidget(TEXT("TowerToastBox"));
		UTextBlock* Toast = Cast<UTextBlock>(Tree->FindWidget(TEXT("TxtTowerToast")));
		if (Box && Toast)
		{
			Box->SetRenderOpacity(Toast->GetText().IsEmpty() || !Toast->IsVisible() ? 0.f : 1.f);
		}
	}

	void StyleDialog(UWidgetTree* Tree, bool bLevelUp)
	{
		// Leave the original button slots, focus order, text bindings and input actions intact.
		TArray<UWidget*> Widgets;
		Tree->GetAllWidgets(Widgets);
		for (UWidget* Widget : Widgets)
		{
			const FString Name = Widget->GetName();
			if (auto* Frame = Cast<UBorder>(Widget))
			{
				if (Name == TEXT("Mask"))
				{
					Frame->SetBrush(FSlateRoundedBoxBrush(Ink(0x081938, .72f), 0.f));
					Frame->SetBrushColor(FLinearColor::White);
				}
				else if (Name == TEXT("PanelBorder") || Name.StartsWith(TEXT("Card")))
				{
					Frame->SetBrush(Art(TEXT("Panel.svg"), 320, 400));
					Frame->SetBrushColor(FLinearColor::White);
				}
			}
			else if (auto* Button = Cast<UButton>(Widget))
			{
				FButtonStyle Style = Button->GetStyle();
				const bool bReturn = Name == TEXT("BtnMenu");
				Style.Normal = FSlateRoundedBoxBrush(Ink(bReturn ? 0x344978 : 0x204b99), 16.f, Ink(0xe6af50), 2.f);
				Style.Hovered = FSlateRoundedBoxBrush(Ink(0x1769ae), 16.f, Ink(0xffdf89), 3.f);
				Style.Pressed = FSlateRoundedBoxBrush(Ink(0x112a63), 16.f, Ink(0x7cdffc), 2.f);
				Style.Disabled = FSlateRoundedBoxBrush(Ink(0x5b6981), 16.f, Ink(0x96a8c2), 2.f);
				Button->SetStyle(Style);
				Button->SetBackgroundColor(FLinearColor::White);
			}
			else if (auto* Text = Cast<UTextBlock>(Widget))
			{
				const bool bAction = Name.StartsWith(TEXT("TxtPick")) || Name == TEXT("TxtMenu")
					|| Name == TEXT("TxtRetry") || Name == TEXT("TxtContinue");
				const bool bOutside = bLevelUp && (Name == TEXT("TxtTitle") || Name == TEXT("TxtHint"));
				const bool bHeading = Name.EndsWith(TEXT("Title")) || Name == TEXT("TxtPause");
				const FLinearColor Navy = Ink(bHeading ? 0x123678 : 0x263d61);
				const FLinearColor Color = bOutside ? Ink(0xffedb6) : bAction ? FLinearColor::White
					: Name.EndsWith(TEXT("Lv")) ? Ink(0x975112) : Navy;
				Lettering(Text, Text->GetFont().Size, Color, bAction || bOutside);
			}
		}
	}
}
