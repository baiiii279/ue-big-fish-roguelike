#include "BigFishLaserBeam.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "UObject/ConstructorHelpers.h"

ABigFishLaserBeam::ABigFishLaserBeam()
{
	PrimaryActorTick.bCanEverTick = false;
	BeamMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Beam"));
	RootComponent = BeamMesh;
	BeamMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	BeamMesh->SetCastShadow(false);
	BeamMesh->SetReceivesDecals(false);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Beam(TEXT("/Game/Game/Harbor/SM_HarborBeam.SM_HarborBeam"));
	if (Beam.Succeeded())
	{
		BeamMesh->SetStaticMesh(Beam.Object);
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
	SetActorLocationAndRotation(Origin + SafeDirection * (Length * 0.5) + FVector(0, 0, 12), SafeDirection.Rotation(), false, nullptr, ETeleportType::TeleportPhysics);
	SetActorScale3D(FVector(Length / 100.0, Width / 100.0, Width / 100.0));
	SetLifeSpan(static_cast<float>(FMath::Max(Duration, 0.05)));
}
