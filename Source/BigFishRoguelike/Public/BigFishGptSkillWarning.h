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

	void BeginGptWarning(EGptSkillWarningShape InShape, const FVector& InOrigin, const FVector& InDirection, double InRange, double InSpreadDegrees, double InDuration, int32 InLineCount = 0);
	void UpdateGptWarning(double InElapsed, double InDuration);
	void FinishGptWarning();

	UFUNCTION(BlueprintImplementableEvent, Category = "BigFish|GptSkill")
	void OnGptWarningStarted(EGptSkillWarningShape InShape, FVector InOrigin, FVector InDirection, double InRange, double InSpreadDegrees, double InDuration);

	UFUNCTION(BlueprintImplementableEvent, Category = "BigFish|GptSkill")
	void OnGptWarningUpdated(double InElapsed, double InDuration);

	UFUNCTION(BlueprintImplementableEvent, Category = "BigFish|GptSkill")
	void OnGptWarningEnded();

private:
	bool UsesLineWarning() const;
	void ClearLineMeshes();
	void BuildLineMeshes();
	void UpdateLineOpacity();

	UPROPERTY()
	TArray<TObjectPtr<class UStaticMeshComponent>> LineMeshes;

	UPROPERTY()
	TArray<TObjectPtr<class UMaterialInstanceDynamic>> LineMaterials;
};
