#include "BigFishMinimap.h"
#include "BigFishMinimapProjection.h"

#include "HarborHUD.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Camera/CameraComponent.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "Kismet/GameplayStatics.h"
#include "Rendering/DrawElements.h"

namespace
{
	constexpr double MinimapHalfExtent = 4000.0;

	bool ReadObjectBool(const UObject* Object, const TCHAR* Field, bool& bOutValue)
	{
		if (const FBoolProperty* Property = FindFProperty<FBoolProperty>(Object->GetClass(), Field))
		{
			bOutValue = Property->GetPropertyValue_InContainer(Object);
			return true;
		}
		return false;
	}

	EMinimapMarkerKind ClassifyEnemy(const AActor* Enemy)
	{
		bool bFinalBoss = false;
		ReadObjectBool(Enemy, TEXT("bFinalBoss"), bFinalBoss);
		return bFinalBoss || Enemy->GetClass()->GetName() == TEXT("BP_Enemy_GPT_C") || HarborUI::MidBossTier(Enemy) > 0
			? EMinimapMarkerKind::Boss : EMinimapMarkerKind::Normal;
	}
}

UMinimapWidget::UMinimapWidget(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	SetVisibility(ESlateVisibility::Collapsed);
}

void UMinimapWidget::ApplyMinimapView(const FMinimapView& View)
{
	LastView = View;
	SetVisibility(View.bVisible ? ESlateVisibility::HitTestInvisible : ESlateVisibility::Collapsed);
	InvalidateLayoutAndVolatility();
}

int32 UMinimapWidget::NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect, FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	const int32 BaseLayer = Super::NativePaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle, bParentEnabled);
	if (!LastView.bVisible)
	{
		return BaseLayer;
	}

	const FVector2D Size = AllottedGeometry.GetLocalSize();
	if (Size.X < 2.0 || Size.Y < 2.0)
	{
		return BaseLayer;
	}

	const ESlateDrawEffect Effects = bParentEnabled ? ESlateDrawEffect::None : ESlateDrawEffect::DisabledEffect;
	static const auto Chart = HarborUI::Art(TEXT("Chart.svg"), 208, 208);
	static const auto Player = HarborUI::Art(TEXT("Captain.svg"), 18, 18);
	static const auto Tower = HarborUI::Art(TEXT("Beacon.svg"), 16, 18);
	static const auto Boss = HarborUI::Art(TEXT("Threat.svg"), 21, 21);
	static const FSlateRoundedBoxBrush Enemy(FLinearColor::FromSRGBColor(FColor(255, 131, 121)), 2.75f);
	const auto Paint = [&](const FSlateBrush& Brush, int32 Layer, FVector2D Position, FVector2D Dimensions)
	{
		const FVector2D Unit = Size / 208.;
		const FPaintGeometry Geo = AllottedGeometry.ToPaintGeometry(Dimensions * Unit, FSlateLayoutTransform(Position * Unit));
		FSlateDrawElement::MakeBox(OutDrawElements, BaseLayer + Layer, Geo, &Brush, Effects, InWidgetStyle.GetColorAndOpacityTint());
	};

	Paint(Chart, 0, FVector2D::ZeroVector, FVector2D(208, 208));
	// The 160-unit square sits inside the compass rim. Keep all four corners in view.
	for (const FMinimapMarker& Marker : LastView.Markers)
	{
		const FVector2D Center = FVector2D(24, 24) + Marker.MapPosition * 160.;
		switch (Marker.Kind)
		{
		case EMinimapMarkerKind::Normal:
			Paint(Enemy, 1, Center - FVector2D(2.75, 2.75), FVector2D(5.5, 5.5));
			break;
		case EMinimapMarkerKind::Tower:
			Paint(Tower, 2, Center - FVector2D(8, 9), FVector2D(16, 18));
			break;
		case EMinimapMarkerKind::Boss:
			Paint(Boss, 3, Center - FVector2D(10.5, 10.5), FVector2D(21, 21));
			break;
		case EMinimapMarkerKind::Player:
			Paint(Player, 4, Center - FVector2D(9, 9), FVector2D(18, 18));
			break;
		}
	}
	return BaseLayer + 4;
}

FMinimapView UBigFishMinimapLibrary::BuildMinimapSnapshot(UObject* WorldContextObject, bool bVisible, AActor* PlayerActor)
{
	FMinimapView View;
	View.bVisible = bVisible;
	if (!bVisible)
	{
		return View;
	}

	UWorld* World = WorldContextObject ? WorldContextObject->GetWorld() : nullptr;
	if (!World)
	{
		return View;
	}

	AActor* Player = IsValid(PlayerActor) ? PlayerActor : UGameplayStatics::GetPlayerPawn(World, 0);
	if (IsValid(Player))
	{
		if (const UCameraComponent* Camera = Player->FindComponentByClass<UCameraComponent>())
		{
			View.CameraYaw = Camera->GetComponentRotation().Yaw;
		}
	}

	const auto AddMarker = [&View](AActor* Actor, EMinimapMarkerKind Kind)
	{
		const FVector Location = Actor->GetActorLocation();
		FMinimapMarker Marker;
		Marker.WorldPosition = FVector2D(Location.X, Location.Y);
		const BigFishMinimapProjection::FPoint MapPosition = BigFishMinimapProjection::ProjectWorldToMap(Location.X, Location.Y, View.CameraYaw, MinimapHalfExtent);
		Marker.MapPosition = FVector2D(MapPosition.X, MapPosition.Y);
		Marker.Kind = Kind;
		View.Markers.Add(Marker);
	};

	if (IsValid(Player))
	{
		AddMarker(Player, EMinimapMarkerKind::Player);
	}

	static const FName EnemyTag(TEXT("Enemy"));
	static const FName TowerTag(TEXT("Tower"));
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		AActor* Actor = *It;
		if (!IsValid(Actor) || Actor->IsActorBeingDestroyed())
		{
			continue;
		}
		if (Actor->ActorHasTag(TowerTag))
		{
			AddMarker(Actor, EMinimapMarkerKind::Tower);
		}
		else if (Actor->ActorHasTag(EnemyTag))
		{
			AddMarker(Actor, ClassifyEnemy(Actor));
		}
	}
	return View;
}

FVector2D UBigFishMinimapLibrary::ProjectWorldToMap(const FVector2D& WorldPosition, double CameraYaw)
{
	const BigFishMinimapProjection::FPoint MapPosition = BigFishMinimapProjection::ProjectWorldToMap(WorldPosition.X, WorldPosition.Y, CameraYaw, MinimapHalfExtent);
	return FVector2D(MapPosition.X, MapPosition.Y);
}
