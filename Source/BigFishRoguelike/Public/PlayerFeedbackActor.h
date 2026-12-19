#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "PlayerFeedbackActor.generated.h"

class UMaterialInstanceDynamic;
class USceneComponent;
class USpringArmComponent;
class UStaticMeshComponent;

UCLASS()
class BIGFISHROGUELIKE_API ABigFishArenaFeedback : public AActor
{
	GENERATED_BODY()

public:
	ABigFishArenaFeedback();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float LookaheadMax = 100.0f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float LookaheadRampSpeed = 1300.0f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float MaxLeanDegrees = 3.0f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float DustInterval = 0.25f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float DustLifetime = 0.4f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float MoveThreshold = 40.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float CurrentSpeed = 0.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float CurrentLookahead = 0.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	FVector CurrentLookaheadOffset = FVector::ZeroVector;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float CurrentLeanDegrees = 0.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float MeasuredBodyLeanDegrees = 0.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float PlayerScreenX = 0.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float PlayerScreenY = 0.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float PlayerScreenOffsetPx = 0.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	int32 ViewportWidth = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	int32 ViewportHeight = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	int32 DustCount = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	int32 ActiveDustCount = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	int32 HitSparkCount = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	int32 ActiveHitSparkCount = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float ShakeOffsetZ = 0.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	int32 ShakeActivationCount = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float ShakePeakOffsetZ = 0.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float BaseSocketOffsetZ = 0.0f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float HitSparkLifetime = 0.16f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	float HitShakeMaxOffset = 2.5f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Feedback")
	TArray<TObjectPtr<UStaticMeshComponent>> DustRings;

private:
	void SpawnDust(const FVector& Location, float TimeNow);
	void UpdateDust(float DeltaSeconds, float TimeNow);
	void SpawnHitSpark(const FVector& Location, float TimeNow);
	void UpdateHitSparks(float DeltaSeconds, float TimeNow);

	UPROPERTY()
	TObjectPtr<USceneComponent> Root;

	UPROPERTY()
	TArray<TObjectPtr<UMaterialInstanceDynamic>> DustMaterials;

	TArray<float> DustStartTimes;
	UPROPERTY()
	TArray<TObjectPtr<UStaticMeshComponent>> HitSparks;

	UPROPERTY()
	TArray<TObjectPtr<UMaterialInstanceDynamic>> HitSparkMaterials;

	TArray<float> HitSparkStartTimes;
	uint64 HitSparkCursor = 0;
	bool bShakeActive = false;
	bool bSocketOffsetCaptured = false;
	bool bHasLastLocation = false;
	FVector LastPlayerLocation = FVector::ZeroVector;
	FVector CurrentDirection = FVector::ZeroVector;
	float TimeSinceDust = 0.0f;
	float LastFeedbackTime = 0.0f;
	int32 NextDustIndex = 0;
	FQuat LastAppliedLean = FQuat::Identity;
	FQuat LastFinalBodyRotation = FQuat::Identity;
};
