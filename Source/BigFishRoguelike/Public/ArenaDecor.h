#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ArenaDecor.generated.h"

class UHierarchicalInstancedStaticMeshComponent;

UCLASS()
class BIGFISHROGUELIKE_API AArenaDecor : public AActor
{
	GENERATED_BODY()

public:
	AArenaDecor();

	virtual void BeginPlay() override;
	virtual void OnConstruction(const FTransform& Transform) override;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "BigFish|Decor")
	int32 LayoutSeed = 91091;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Decor")
	TArray<TObjectPtr<UHierarchicalInstancedStaticMeshComponent>> DecorMeshes;

private:
	void BuildHarbor();
	void FrameHarbor();

	UPROPERTY(Transient)
	TArray<TObjectPtr<class UStaticMesh>> CombatMeshes;
};
