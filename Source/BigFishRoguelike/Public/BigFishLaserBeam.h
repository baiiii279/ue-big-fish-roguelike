#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "BigFishLaserBeam.generated.h"

UCLASS()
class BIGFISHROGUELIKE_API ABigFishLaserBeam : public AActor
{
	GENERATED_BODY()

public:
	ABigFishLaserBeam();

	UPROPERTY()
	class UStaticMeshComponent* BeamMesh = nullptr;

	void BeginLaserBeam(const FVector& Origin, const FVector& Direction, double Length, double Width, double Duration);
};
