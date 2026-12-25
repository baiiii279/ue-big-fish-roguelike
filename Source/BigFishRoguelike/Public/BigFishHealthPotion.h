#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "BigFishHealthPotion.generated.h"

class USceneComponent;
class UStaticMeshComponent;
class UTextRenderComponent;

UCLASS()
class BIGFISHROGUELIKE_API ABigFishHealthPotion : public AActor
{
	GENERATED_BODY()

public:
	ABigFishHealthPotion();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	static constexpr double HealAmount = 10.0;
	static constexpr double PickupRadius = 50.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Potion")
	bool bPicked = false;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Potion")
	float Age = 0.0f;

private:
	bool TryPickup(const APawn* Player);
	void SpawnHealPopup(const FVector& Location, double Healed) const;

	UPROPERTY()
	TObjectPtr<USceneComponent> Root;

	UPROPERTY()
	TObjectPtr<USceneComponent> VisualRoot;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> HaloMesh;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> BottleMesh;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> NeckMesh;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> CrossHorizontalMesh;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> CrossVerticalMesh;

	FVector AnchorLocation = FVector::ZeroVector;
	float BobPhase = 0.0f;
};

UCLASS()
class BIGFISHROGUELIKE_API ABigFishHealPopup : public AActor
{
	GENERATED_BODY()

public:
	ABigFishHealPopup();

	void Init(const FVector& InLocation, const FString& InText);
	virtual void Tick(float DeltaSeconds) override;

private:
	UPROPERTY()
	TObjectPtr<UTextRenderComponent> TextComponent;

	FVector StartLocation = FVector::ZeroVector;
	float Age = 0.0f;
};
