#pragma once

#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "GameFramework/Actor.h"
#include "Materials/MaterialInterface.h"

namespace HarborPresentation
{
	// The deck is flat. Parent a soft contact shadow to the root so animation does
	// not move it off the ground, and draw it beneath all attack indicators.
	inline void AttachShade(AActor* Owner, double Diameter)
	{
		if (!Owner || !Owner->GetRootComponent())
		{
			return;
		}
		UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
		UMaterialInterface* Brush = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Game/Harbor/M_HarborShade.M_HarborShade"));
		if (!Plane || !Brush)
		{
			return;
		}

		UStaticMeshComponent* Shade = NewObject<UStaticMeshComponent>(Owner);
		Shade->SetupAttachment(Owner->GetRootComponent());
		Shade->SetStaticMesh(Plane);
		Shade->SetMaterial(0, Brush);
		Shade->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Shade->SetGenerateOverlapEvents(false);
		Shade->SetCanEverAffectNavigation(false);
		Shade->SetCastShadow(false);
		Shade->SetReceivesDecals(false);
		Shade->SetTranslucentSortPriority(-2);
		Shade->SetUsingAbsoluteRotation(true);
		Shade->SetRelativeScale3D(FVector(.009 * Diameter, .011 * Diameter, 1));
		Shade->SetRelativeLocation(FVector(0, 0, (4.8 - Owner->GetActorLocation().Z) / FMath::Max(.01, Owner->GetActorScale3D().Z)));
		Shade->RegisterComponent();
	}
}
