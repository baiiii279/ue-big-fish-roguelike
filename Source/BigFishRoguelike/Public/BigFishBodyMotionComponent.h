#pragma once

#include "CoreMinimal.h"
#include "Components/SkeletalMeshComponent.h"
#include "BigFishBodyMotionComponent.generated.h"

class UBlendSpace1D;
class UStaticMeshComponent;

/** A visual child of the original body. Movement, hit feedback and collision still use its parent. */
UCLASS(ClassGroup=(BigFish), meta=(BlueprintSpawnableComponent))
class BIGFISHROGUELIKE_API UBigFishBodyMotionComponent : public USkeletalMeshComponent
{
	GENERATED_BODY()

public:
	UBigFishBodyMotionComponent(const FObjectInitializer& ObjectInitializer);

	UPROPERTY(EditDefaultsOnly, Category="Body Motion")
	TObjectPtr<UBlendSpace1D> Locomotion;

	/** Owner speed in cm/s at the movement end of the blend space. */
	UPROPERTY(EditDefaultsOnly, Category="Body Motion", meta=(ClampMin="1.0"))
	float StrideSpeed = 300.0f;

	virtual void BeginPlay() override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* TickFunction) override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

private:
	UPROPERTY(Transient)
	TObjectPtr<UStaticMeshComponent> SourceBody;

	FVector LastPosition = FVector::ZeroVector;
	float MotionWeight = 0.0f;
};
