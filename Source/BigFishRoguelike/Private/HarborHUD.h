#pragma once

#include "CoreMinimal.h"
#include "Brushes/SlateImageBrush.h"

class AActor;
class UCanvasPanel;
class UProgressBar;
class UTextBlock;
class UWidget;
class UWidgetTree;

namespace HarborUI
{
	int32 MidBossTier(const AActor* Actor);
	FSlateVectorImageBrush Art(const TCHAR* File, float Width, float Height);
	float LayoutScale(FVector2D View);
	void Place(UCanvasPanel* Parent, UWidget* Child, float X, float Y, float W, float H);
	void Dock(UWidget* Group, FVector2D Anchor, FVector2D Offset, float Scale);
	void Label(UCanvasPanel* Parent, UTextBlock* Text, float X, float Y, float W, float H,
		float Size, FLinearColor Color = FLinearColor::White, bool bShadow = true);
	void Meter(UProgressBar* Bar, bool bExperience = false, bool bFramed = false);
	void StyleTower(UWidgetTree* Tree);
	void BuildHUD(UWidgetTree* Tree);
	void UpdateHUD(UWidgetTree* Tree, float Scale);
	void StyleDialog(UWidgetTree* Tree, bool bLevelUp);
}
