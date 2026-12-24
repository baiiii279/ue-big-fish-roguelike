#include "BigFishLaserBeam.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "UObject/ConstructorHelpers.h"

ABigFishLaserBeam::ABigFishLaserBeam()
{
	PrimaryActorTick.bCanEverTick = false;
	BeamMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Beam"));
	RootComponent = BeamMesh;
	BeamMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	BeamMesh->SetCastShadow(false);
	BeamMesh->SetReceivesDecals(false);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (Cube.Succeeded())
	{
		BeamMesh->SetStaticMesh(Cube.Object);
	}
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> BeamMaterial(TEXT("/Game/Game/Weapons/M_WhaleProjectile.M_WhaleProjectile"));
	if (BeamMaterial.Succeeded())
	{
		BeamMesh->SetMaterial(0, BeamMaterial.Object);
	}
}

void ABigFishLaserBeam::BeginLaserBeam(const FVector& Origin, const FVector& Direction, double Length, double Width, double Duration)
{
	const FVector SafeDirection = Direction.GetSafeNormal();
	if (SafeDirection.IsNearlyZero() || Length <= 0.0 || Width <= 0.0)
	{
		Destroy();
		return;
	}
	SetActorLocationAndRotation(Origin + SafeDirection * (Length * 0.5), SafeDirection.Rotation(), false, nullptr, ETeleportType::TeleportPhysics);
	SetActorScale3D(FVector(Length / 100.0, Width / 100.0, Width / 100.0));
	SetLifeSpan(static_cast<float>(FMath::Max(Duration, 0.05)));
}
