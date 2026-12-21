#include "BigFishMinimap.h"
#include "BigFishMinimapProjection.h"

#include "Brushes/SlateColorBrush.h"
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

	int32 ReadObjectInteger(const UObject* Object, const TCHAR* Field)
	{
		const FProperty* Property = FindFProperty<FProperty>(Object->GetClass(), Field);
		if (const FIntProperty* IntProperty = CastField<FIntProperty>(Property))
		{
			return IntProperty->GetPropertyValue_InContainer(Object);
		}
		if (const FByteProperty* ByteProperty = CastField<FByteProperty>(Property))
		{
			return static_cast<int32>(ByteProperty->GetPropertyValue_InContainer(Object));
		}
		if (const FEnumProperty* EnumProperty = CastField<FEnumProperty>(Property))
		{
			if (const FNumericProperty* Underlying = EnumProperty->GetUnderlyingProperty())
			{
				return static_cast<int32>(Underlying->GetSignedIntPropertyValue(EnumProperty->ContainerPtrToValuePtr<void>(Object)));
			}
		}
		return 0;
	}

	EMinimapMarkerKind ClassifyEnemy(const AActor* Enemy)
	{
		bool bMidBoss = false;
		bool bFinalBoss = false;
		ReadObjectBool(Enemy, TEXT("bMidBoss"), bMidBoss);
		ReadObjectBool(Enemy, TEXT("bFinalBoss"), bFinalBoss);
		const int32 EnemyKind = ReadObjectInteger(Enemy, TEXT("EnemyKind"));
		if (bMidBoss || bFinalBoss || EnemyKind >= 5)
		{
			return EMinimapMarkerKind::Boss;
		}
		if (EnemyKind == 4)
		{
			return EMinimapMarkerKind::Elite;
		}
		return EMinimapMarkerKind::Normal;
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

	const ESlateDrawEffect DrawEffects = bParentEnabled ? ESlateDrawEffect::None : ESlateDrawEffect::DisabledEffect;
	static const FSlateColorBrush WhiteBrush(FLinearColor::White);
	static const FLinearColor PanelColor(0.0392f, 0.0588f, 0.0902f, 0.86f);
	static const FSlateRoundedBoxBrush PanelBrush(FLinearColor::White, 10.0f, FLinearColor(0.27f, 0.36f, 0.47f, 0.9f), 1.0f);

	int32 Layer = BaseLayer;
	FSlateDrawElement::MakeBox(
		OutDrawElements,
		Layer,
		AllottedGeometry.ToPaintGeometry(FVector2D(Size.X, Size.Y), FSlateLayoutTransform(FVector2D(0.0, 0.0))),
		&PanelBrush,
		DrawEffects,
		PanelColor);

	const double Inset = 12.0;
	const double MapX = Inset;
	const double MapY = Inset;
	const double MapW = Size.X - Inset * 2.0;
	const double MapH = Size.Y - Inset * 2.0;
	if (MapW <= 1.0 || MapH <= 1.0)
	{
		return Layer;
	}

	const FLinearColor GridColor(0.32f, 0.43f, 0.55f, 0.28f);
	++Layer;
	for (int32 GridIndex = 1; GridIndex < 4; ++GridIndex)
	{
		const float Fraction = static_cast<float>(GridIndex) / 4.0f;
		TArray<FVector2f> Vertical;
		Vertical.Add(FVector2f(static_cast<float>(MapX + MapW * Fraction), static_cast<float>(MapY)));
		Vertical.Add(FVector2f(static_cast<float>(MapX + MapW * Fraction), static_cast<float>(MapY + MapH)));
		FSlateDrawElement::MakeLines(OutDrawElements, Layer, AllottedGeometry.ToPaintGeometry(), MoveTemp(Vertical), DrawEffects, GridColor, true, 1.0f);

		TArray<FVector2f> Horizontal;
		Horizontal.Add(FVector2f(static_cast<float>(MapX), static_cast<float>(MapY + MapH * Fraction)));
		Horizontal.Add(FVector2f(static_cast<float>(MapX + MapW), static_cast<float>(MapY + MapH * Fraction)));
		FSlateDrawElement::MakeLines(OutDrawElements, Layer, AllottedGeometry.ToPaintGeometry(), MoveTemp(Horizontal), DrawEffects, GridColor, true, 1.0f);
	}

	const auto ToPaint = [MapX, MapY, MapW, MapH](const FVector2D& MapPosition) -> FVector2D
	{
		return FVector2D(MapX + MapPosition.X * MapW, MapY + MapPosition.Y * MapH);
	};

	const auto DrawSquare = [&](const FVector2D& Center, double Side, int32 MarkerLayer, const FLinearColor& Color, float AngleRadians)
	{
		const FVector2D TopLeft(Center.X - Side * 0.5, Center.Y - Side * 0.5);
		const FPaintGeometry PaintGeometry = AllottedGeometry.ToPaintGeometry(FVector2D(Side, Side), FSlateLayoutTransform(TopLeft));
		if (AngleRadians != 0.0f)
		{
			FSlateDrawElement::MakeRotatedBox(OutDrawElements, MarkerLayer, PaintGeometry, &WhiteBrush, DrawEffects, AngleRadians, TOptional<FVector2f>(), FSlateDrawElement::RelativeToElement, Color);
		}
		else
		{
			FSlateDrawElement::MakeBox(OutDrawElements, MarkerLayer, PaintGeometry, &WhiteBrush, DrawEffects, Color);
		}
	};

	const FLinearColor NormalColor(0.35f, 0.86f, 1.0f, 0.95f);
	const FLinearColor EliteColor(1.0f, 0.62f, 0.12f, 1.0f);
	const FLinearColor BossColor(1.0f, 0.22f, 0.26f, 1.0f);
	const FLinearColor PlayerColor(1.0f, 0.92f, 0.35f, 1.0f);
	const FLinearColor TowerColor(0.3f, 1.0f, 0.45f, 1.0f);
	const FLinearColor OutlineColor(0.04f, 0.06f, 0.09f, 0.95f);
	const float DiamondAngle = FMath::DegreesToRadians(45.0f);

	++Layer;
	for (const FMinimapMarker& Marker : LastView.Markers)
	{
		if (Marker.Kind == EMinimapMarkerKind::Normal)
		{
			DrawSquare(ToPaint(Marker.MapPosition), 3.0, Layer, NormalColor, 0.0f);
		}
		else if (Marker.Kind == EMinimapMarkerKind::Elite)
		{
			DrawSquare(ToPaint(Marker.MapPosition), 8.0, Layer, OutlineColor, DiamondAngle);
			DrawSquare(ToPaint(Marker.MapPosition), 6.0, Layer, EliteColor, DiamondAngle);
		}
	}

	++Layer;
	for (const FMinimapMarker& Marker : LastView.Markers)
	{
		if (Marker.Kind == EMinimapMarkerKind::Tower)
		{
			DrawSquare(ToPaint(Marker.MapPosition), 12.0, Layer, TowerColor, DiamondAngle);
			DrawSquare(ToPaint(Marker.MapPosition), 7.0, Layer, OutlineColor, DiamondAngle);
		}
	}

	++Layer;
	for (const FMinimapMarker& Marker : LastView.Markers)
	{
		if (Marker.Kind == EMinimapMarkerKind::Boss)
		{
			DrawSquare(ToPaint(Marker.MapPosition), 11.0, Layer, FLinearColor::White, 0.0f);
			DrawSquare(ToPaint(Marker.MapPosition), 8.0, Layer, BossColor, 0.0f);
		}
	}

	++Layer;
	for (const FMinimapMarker& Marker : LastView.Markers)
	{
		if (Marker.Kind == EMinimapMarkerKind::Player)
		{
			DrawSquare(ToPaint(Marker.MapPosition), 11.0, Layer, OutlineColor, DiamondAngle);
			DrawSquare(ToPaint(Marker.MapPosition), 8.0, Layer, PlayerColor, DiamondAngle);
		}
	}

	return Layer;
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
