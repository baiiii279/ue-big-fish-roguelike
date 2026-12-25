#include "BigFishBossBarsWidget.h"

#include "Blueprint/WidgetBlueprintLibrary.h"
#include "Blueprint/WidgetTree.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Components/Border.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/HorizontalBox.h"
#include "Components/HorizontalBoxSlot.h"
#include "Components/ProgressBar.h"
#include "Components/SizeBox.h"
#include "Components/TextBlock.h"
#include "Components/VerticalBox.h"
#include "Components/VerticalBoxSlot.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "Misc/Paths.h"
#include "Styling/SlateTypes.h"
#include "UObject/UnrealType.h"

namespace
{
	TWeakObjectPtr<UBigFishBossBarsWidget> GBossBars;
	TWeakObjectPtr<UWorld> GBossBarsWorld;

	constexpr int32 GBossBarRows = 6;
	constexpr float GBossBarWidth = 360.0f;
	constexpr float GBossBarCornerRadius = 7.0f;

	FLinearColor BossColor(uint8 R, uint8 G, uint8 B, float Alpha = 1.0f)
	{
		FLinearColor Color = FLinearColor::FromSRGBColor(FColor(R, G, B));
		Color.A = Alpha;
		return Color;
	}

	FSlateFontInfo BossFont(bool bBold, float Size)
	{
		const TCHAR* Preferred = bBold ? TEXT("C:/Windows/Fonts/msyhbd.ttc") : TEXT("C:/Windows/Fonts/msyh.ttc");
		const FString Path = FPaths::FileExists(Preferred)
			? FString(Preferred)
			: (FPaths::EngineContentDir() / TEXT("Slate/Fonts/DroidSansFallback.ttf"));
		return FSlateFontInfo(Path, Size);
	}

	bool ReadBossNumber(const AActor* Actor, const TCHAR* Field, double& OutValue)
	{
		if (!Actor)
		{
			return false;
		}
		if (const FDoubleProperty* DoubleProperty = FindFProperty<FDoubleProperty>(Actor->GetClass(), Field))
		{
			OutValue = DoubleProperty->GetPropertyValue_InContainer(Actor);
			return true;
		}
		if (const FFloatProperty* FloatProperty = FindFProperty<FFloatProperty>(Actor->GetClass(), Field))
		{
			OutValue = static_cast<double>(FloatProperty->GetPropertyValue_InContainer(Actor));
			return true;
		}
		return false;
	}

	struct FBossRowData
	{
		int32 Order = 0;
		FString Name;
		double Health = 0.0;
		double MaxHealth = 0.0;
		bool bFinal = false;
	};

	bool ReadBossRow(const AActor* Actor, FBossRowData& OutRow)
	{
		if (!Actor || Actor->IsActorBeingDestroyed())
		{
			return false;
		}

		OutRow.bFinal = Actor->GetClass()->GetName() == TEXT("BP_Enemy_GPT_C");
		int32 Tier = 0;
		if (!OutRow.bFinal)
		{
			for (int32 Index = 1; Index <= 5; ++Index)
			{
				const FName Tag(*FString::Printf(TEXT("R8MidBoss%d"), Index));
				if (Actor->ActorHasTag(Tag))
				{
					Tier = Index;
					break;
				}
			}
		}
		if (!OutRow.bFinal && Tier == 0)
		{
			return false;
		}
		if (!ReadBossNumber(Actor, TEXT("Health"), OutRow.Health)
			|| !ReadBossNumber(Actor, TEXT("MaxHealth"), OutRow.MaxHealth)
			|| OutRow.MaxHealth <= 0.0 || OutRow.Health <= 0.0)
		{
			return false;
		}

		static const TCHAR* TierNames[5] = {TEXT("BOSS I"), TEXT("BOSS II"), TEXT("BOSS III"), TEXT("BOSS IV"), TEXT("BOSS V")};
		OutRow.Order = OutRow.bFinal ? 0 : Tier;
		OutRow.Name = OutRow.bFinal ? FString(TEXT("最终 Boss")) : FString(TierNames[Tier - 1]);
		return true;
	}
}

void UBigFishBossBarsWidget::TickBossBars(UWorld* World)
{
	if (!World || !World->IsGameWorld() || !World->GetMapName().Contains(TEXT("Arena")))
	{
		return;
	}

	if (GBossBarsWorld.Get() != World)
	{
		GBossBarsWorld = World;
		GBossBars.Reset();
	}

	UBigFishBossBarsWidget* Existing = GBossBars.Get();
	if (!IsValid(Existing))
	{
		Existing = CreateWidget<UBigFishBossBarsWidget>(World, UBigFishBossBarsWidget::StaticClass());
		if (!Existing)
		{
			return;
		}
		Existing->BuildOverlay();
		Existing->AddToViewport(800);
		GBossBars = Existing;
	}
	Existing->RefreshBossBars();
}

void UBigFishBossBarsWidget::NativeTick(const FGeometry& MyGeometry, float InDeltaTime)
{
	Super::NativeTick(MyGeometry, InDeltaTime);
	RefreshBossBars();
}

void UBigFishBossBarsWidget::BuildOverlay()
{
	if (bBuilt || !WidgetTree)
	{
		return;
	}
	bBuilt = true;

	SetVisibility(ESlateVisibility::HitTestInvisible);

	UCanvasPanel* Root = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("BossBarsRoot"));
	WidgetTree->RootWidget = Root;

	StackBox = WidgetTree->ConstructWidget<UVerticalBox>(UVerticalBox::StaticClass(), TEXT("BossBarsStack"));
	USizeBox* StackSize = WidgetTree->ConstructWidget<USizeBox>(USizeBox::StaticClass(), TEXT("BossBarsStackSize"));
	StackSize->SetWidthOverride(GBossBarWidth);
	StackSize->SetVisibility(ESlateVisibility::HitTestInvisible);
	StackSize->SetContent(StackBox);
	UCanvasPanelSlot* StackSlot = Root->AddChildToCanvas(StackSize);
	StackSlot->SetAnchors(FAnchors(0.5f, 0.0f));
	StackSlot->SetAlignment(FVector2D(0.5f, 0.0f));
	StackSlot->SetPosition(FVector2D(0.0f, 14.0f));
	StackSlot->SetAutoSize(true);

	for (int32 Index = 0; Index < GBossBarRows; ++Index)
	{
		UBorder* Panel = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), *FString::Printf(TEXT("BossBarPanel%d"), Index));
		Panel->SetBrush(FSlateRoundedBoxBrush(BossColor(30, 43, 64, 0.9f), GBossBarCornerRadius, BossColor(91, 135, 185), 1.6f));
		Panel->SetPadding(FMargin(14.0f, 7.0f, 14.0f, 8.0f));
		Panel->SetVisibility(ESlateVisibility::Collapsed);

		UVerticalBox* Content = WidgetTree->ConstructWidget<UVerticalBox>(UVerticalBox::StaticClass(), *FString::Printf(TEXT("BossBarContent%d"), Index));
		Panel->SetContent(Content);

		UHorizontalBox* Header = WidgetTree->ConstructWidget<UHorizontalBox>(UHorizontalBox::StaticClass(), *FString::Printf(TEXT("BossBarHeader%d"), Index));
		Content->AddChildToVerticalBox(Header);

		UTextBlock* NameLabel = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), *FString::Printf(TEXT("BossBarName%d"), Index));
		NameLabel->SetFont(BossFont(true, 14.0f));
		NameLabel->SetColorAndOpacity(FSlateColor(BossColor(255, 244, 211)));
		NameLabel->SetVisibility(ESlateVisibility::HitTestInvisible);
		UHorizontalBoxSlot* NameSlot = Header->AddChildToHorizontalBox(NameLabel);
		NameSlot->SetSize(FSlateChildSize(ESlateSizeRule::Fill));
		NameSlot->SetVerticalAlignment(VAlign_Center);

		UTextBlock* HealthLabel = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), *FString::Printf(TEXT("BossBarHealth%d"), Index));
		HealthLabel->SetFont(BossFont(false, 12.0f));
		HealthLabel->SetColorAndOpacity(FSlateColor(BossColor(214, 226, 237)));
		HealthLabel->SetJustification(ETextJustify::Right);
		HealthLabel->SetVisibility(ESlateVisibility::HitTestInvisible);
		UHorizontalBoxSlot* HealthSlot = Header->AddChildToHorizontalBox(HealthLabel);
		HealthSlot->SetSize(FSlateChildSize(ESlateSizeRule::Automatic));
		HealthSlot->SetHorizontalAlignment(HAlign_Right);
		HealthSlot->SetVerticalAlignment(VAlign_Center);

		USizeBox* BarBox = WidgetTree->ConstructWidget<USizeBox>(USizeBox::StaticClass(), *FString::Printf(TEXT("BossBarSize%d"), Index));
		BarBox->SetHeightOverride(11.0f);
		BarBox->SetVisibility(ESlateVisibility::HitTestInvisible);
		UProgressBar* Bar = WidgetTree->ConstructWidget<UProgressBar>(UProgressBar::StaticClass(), *FString::Printf(TEXT("BossBarFill%d"), Index));
		Bar->SetVisibility(ESlateVisibility::HitTestInvisible);
		FProgressBarStyle BarStyle;
		BarStyle.BackgroundImage = FSlateRoundedBoxBrush(BossColor(17, 25, 38), 3.0f);
		BarStyle.FillImage = FSlateRoundedBoxBrush(BossColor(235, 101, 112), 3.0f);
		Bar->SetWidgetStyle(BarStyle);
		Bar->SetBarFillType(EProgressBarFillType::LeftToRight);
		Bar->SetFillColorAndOpacity(FLinearColor::White);
		Bar->SetPercent(1.0f);
		BarBox->SetContent(Bar);
		UVerticalBoxSlot* BarSlot = Content->AddChildToVerticalBox(BarBox);
		BarSlot->SetPadding(FMargin(0.0f, 5.0f, 0.0f, 0.0f));

		UVerticalBoxSlot* PanelSlot = StackBox->AddChildToVerticalBox(Panel);
		PanelSlot->SetPadding(FMargin(0.0f, 0.0f, 0.0f, 5.0f));

		RowPanels.Add(Panel);
		NameLabels.Add(NameLabel);
		HealthLabels.Add(HealthLabel);
		HealthBars.Add(Bar);
	}
}

void UBigFishBossBarsWidget::RefreshBossBars()
{
	UWorld* World = GetWorld();
	if (!World || !World->IsGameWorld() || !bBuilt)
	{
		return;
	}

	TArray<FBossRowData> Rows;
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		FBossRowData Row;
		if (ReadBossRow(*It, Row))
		{
			Rows.Add(Row);
		}
	}
	Rows.Sort([](const FBossRowData& A, const FBossRowData& B)
	{
		return A.Order < B.Order;
	});

	for (int32 Index = 0; Index < RowPanels.Num(); ++Index)
	{
		const bool bShow = Rows.IsValidIndex(Index);
		RowPanels[Index]->SetVisibility(bShow ? ESlateVisibility::HitTestInvisible : ESlateVisibility::Collapsed);
		if (!bShow)
		{
			continue;
		}
		const FBossRowData& Row = Rows[Index];
		const int32 CurrentHealth = FMath::RoundToInt(static_cast<float>(Row.Health));
		const int32 MaximumHealth = FMath::RoundToInt(static_cast<float>(Row.MaxHealth));
		NameLabels[Index]->SetText(FText::FromString(Row.Name));
		NameLabels[Index]->SetColorAndOpacity(FSlateColor(Row.bFinal ? BossColor(255, 255, 255) : BossColor(255, 230, 158)));
		HealthLabels[Index]->SetText(FText::FromString(FString::Printf(TEXT("%d / %d"), CurrentHealth, MaximumHealth)));
		HealthBars[Index]->SetPercent(static_cast<float>(FMath::Clamp(Row.Health / Row.MaxHealth, 0.0, 1.0)));
	}

	HideLegacyBossBars();
}

void UBigFishBossBarsWidget::HideLegacyBossBars()
{
	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}
	TArray<UUserWidget*> Found;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UUserWidget::StaticClass(), true);
	for (UUserWidget* Widget : Found)
	{
		if (Widget && Widget != this && Widget->GetClass()->GetName().StartsWith(TEXT("WBP_BossHP")))
		{
			if (Widget->GetVisibility() != ESlateVisibility::Collapsed)
			{
				Widget->SetVisibility(ESlateVisibility::Collapsed);
			}
		}
	}
}
