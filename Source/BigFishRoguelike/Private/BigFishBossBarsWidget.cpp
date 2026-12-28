#include "BigFishBossBarsWidget.h"

#include "HarborHUD.h"
#include "Blueprint/WidgetBlueprintLibrary.h"
#include "Blueprint/WidgetTree.h"
#include "Components/CanvasPanel.h"
#include "Components/Image.h"
#include "Components/ProgressBar.h"
#include "Components/TextBlock.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "UObject/UnrealType.h"

namespace
{
	TWeakObjectPtr<UBigFishBossBarsWidget> GBossBars;
	TWeakObjectPtr<UWorld> GBossBarsWorld;

	constexpr int32 GBossBarRows = 6;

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
		const int32 Tier = OutRow.bFinal ? 0 : HarborUI::MidBossTier(Actor);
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
		Existing->RefreshBossBars();
	}
}

void UBigFishBossBarsWidget::NativeTick(const FGeometry& MyGeometry, float InDeltaTime)
{
	Super::NativeTick(MyGeometry, InDeltaTime);
	TimeUntilRefresh -= InDeltaTime;
	if (TimeUntilRefresh <= 0.f)
	{
		TimeUntilRefresh = .05f;
		RefreshBossBars();
	}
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
	for (int32 Index = 0; Index < GBossBarRows; ++Index)
	{
		UCanvasPanel* Panel = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), *FString::Printf(TEXT("BossBarPanel%d"), Index));
		Panel->SetVisibility(ESlateVisibility::Collapsed);
		HarborUI::Place(Root, Panel, 0, 0, 354, 48);
		UImage* Frame = WidgetTree->ConstructWidget<UImage>();
		Frame->SetBrush(HarborUI::Art(TEXT("Boss.svg"), 354, 48));
		HarborUI::Place(Panel, Frame, 0, 0, 354, 48);

		UProgressBar* Bar = WidgetTree->ConstructWidget<UProgressBar>(UProgressBar::StaticClass(), *FString::Printf(TEXT("BossBarFill%d"), Index));
		HarborUI::Meter(Bar);
		HarborUI::Place(Panel, Bar, 126, 12, 213, 22);
		UTextBlock* Name = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), *FString::Printf(TEXT("BossBarName%d"), Index));
		UTextBlock* Health = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), *FString::Printf(TEXT("BossBarHealth%d"), Index));
		HarborUI::Label(Panel, Name, 45, 10, 75, 26, 13);
		HarborUI::Label(Panel, Health, 129, 11, 207, 24, 12);
		RowPanels.Add(Panel);
		NameLabels.Add(Name);
		HealthLabels.Add(Health);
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

	const float Scale = HarborUI::LayoutScale(GetCachedGeometry().GetLocalSize());
	const bool bDialogOpen = UpdateCombatScreens(Scale);
	if (bDialogOpen)
	{
		for (UCanvasPanel* Panel : RowPanels)
		{
			Panel->SetVisibility(ESlateVisibility::Collapsed);
		}
		return;
	}
	TArray<FBossRowData, TInlineAllocator<GBossBarRows>> Rows;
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

	const int32 Count = FMath::Min(Rows.Num(), RowPanels.Num());
	for (int32 Index = 0; Index < RowPanels.Num(); ++Index)
	{
		const bool bShow = Index < Count;
		RowPanels[Index]->SetVisibility(bShow ? ESlateVisibility::HitTestInvisible : ESlateVisibility::Collapsed);
		if (!bShow)
		{
			continue;
		}
		// Center the final boss or an unpaired boss, then use two columns below.
		const int32 PairedIndex = Index - Count % 2;
		const float X = PairedIndex < 0 ? 0.f : PairedIndex % 2 == 0 ? -180.f : 180.f;
		const float Y = 88.f + 51.f * ((Index + Count % 2) / 2);
		HarborUI::Dock(RowPanels[Index], FVector2D(.5, 0), FVector2D(X, Y), Scale);
		const FBossRowData& Row = Rows[Index];
		const int32 Current = FMath::RoundToInt(static_cast<float>(Row.Health));
		const int32 Max = FMath::RoundToInt(static_cast<float>(Row.MaxHealth));
		const FString Value = FString::Printf(TEXT("%d / %d"), Current, Max);
		if (NameLabels[Index]->GetText().ToString() != Row.Name)
		{
			NameLabels[Index]->SetText(FText::FromString(Row.Name));
			NameLabels[Index]->SetColorAndOpacity(FSlateColor(Row.bFinal ? FLinearColor::White : FLinearColor::FromSRGBColor(FColor(255, 230, 158))));
		}
		if (HealthLabels[Index]->GetText().ToString() != Value)
		{
			HealthLabels[Index]->SetText(FText::FromString(Value));
		}
		HealthBars[Index]->SetPercent(static_cast<float>(FMath::Clamp(Row.Health / Row.MaxHealth, 0.0, 1.0)));
	}
}

bool UBigFishBossBarsWidget::UpdateCombatScreens(float Scale)
{
	bool bModal = false;
	TArray<UUserWidget*> Found;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(GetWorld(), Found, UUserWidget::StaticClass(), true);
	for (auto It = StyledScreens.CreateIterator(); It; ++It)
	{
		if (!It->IsValid())
		{
			It.RemoveCurrent();
		}
	}
	for (UUserWidget* Screen : Found)
	{
		if (!Screen || Screen == this || !Screen->WidgetTree)
		{
			continue;
		}
		const FString Type = Screen->GetClass()->GetName();
		if (Type.StartsWith(TEXT("WBP_BossHP")))
		{
			Screen->SetVisibility(ESlateVisibility::Collapsed);
		}
		else if (Type == TEXT("WBP_HUD_C"))
		{
			if (!StyledScreens.Contains(Screen))
			{
				HarborUI::BuildHUD(Screen->WidgetTree);
				StyledScreens.Add(Screen);
			}
			HarborUI::UpdateHUD(Screen->WidgetTree, Scale);
		}
		else if (Type == TEXT("WBP_LevelUp_C") || Type == TEXT("WBP_Pause_C") || Type == TEXT("WBP_Result_C"))
		{
			bModal |= Screen->IsVisible();
			if (!StyledScreens.Contains(Screen))
			{
				HarborUI::StyleDialog(Screen->WidgetTree, Type == TEXT("WBP_LevelUp_C"));
				StyledScreens.Add(Screen);
			}
		}
	}
	return bModal;
}
