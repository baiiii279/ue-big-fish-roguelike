#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "BigFishGptSkillWarning.generated.h"

UENUM(BlueprintType)
enum class EGptSkillWarningShape : uint8
{
	Fan,
	Charge,
	Summon,
	Ring
};

// Distances in cm. X starts at the projectile muzzle, not the actor pivot.
struct FBigFishWarningLayout
{
	double MuzzleOffset = 0.0;
	double Width = 12.0;
	bool bLaser = false;
};

UCLASS()
class BIGFISHROGUELIKE_API ABigFishGptSkillWarning : public AActor
{
	GENERATED_BODY()

public:
	ABigFishGptSkillWarning();

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|GptSkill")
	EGptSkillWarningShape Shape = EGptSkillWarningShape::Fan;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|GptSkill")
	FVector Origin = FVector::ZeroVector;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|GptSkill")
	FVector Direction = FVector::ZeroVector;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|GptSkill")
	double Range = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|GptSkill")
	double SpreadDegrees = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|GptSkill")
	double Duration = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|GptSkill")
	double Elapsed = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|GptSkill")
	int32 LineCount = 0;

	void BeginGptWarning(EGptSkillWarningShape InShape, const FVector& InOrigin, const FVector& InDirection, double InRange, double InSpreadDegrees, double InDuration, int32 InLineCount, FBigFishWarningLayout Layout);
	void UpdateGptWarning(double InElapsed, double InDuration);
	void FinishGptWarning();
	void HideWarningVisuals();
	void PrepareForPool();
	void ResetForPool();

	UFUNCTION(BlueprintImplementableEvent, Category = "BigFish|GptSkill")
	void OnGptWarningStarted(EGptSkillWarningShape InShape, FVector InOrigin, FVector InDirection, double InRange, double InSpreadDegrees, double InDuration);

	UFUNCTION(BlueprintImplementableEvent, Category = "BigFish|GptSkill")
	void OnGptWarningUpdated(double InElapsed, double InDuration);

	UFUNCTION(BlueprintImplementableEvent, Category = "BigFish|GptSkill")
	void OnGptWarningEnded();

private:
	UPROPERTY()
	TObjectPtr<class UStaticMeshComponent> ChargeOrb;

	void EnsurePoolVisuals();
	void BuildLineMeshes(FBigFishWarningLayout Layout);
	void UpdateLineOpacity();

	UPROPERTY()
	TArray<TObjectPtr<class UStaticMeshComponent>> LineMeshes;

	UPROPERTY()
	TArray<TObjectPtr<class UMaterialInstanceDynamic>> LineMaterials;

	bool bPoolVisualsReady = false;
	bool bUsingLines = false;
	bool bLegacyWarning = false;
};
