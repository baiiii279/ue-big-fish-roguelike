#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ArenaWallSkin.generated.h"

class UHierarchicalInstancedStaticMeshComponent;

UCLASS()
class BIGFISHROGUELIKE_API AArenaWallSkin : public AActor
{
	GENERATED_BODY()

public:
	AArenaWallSkin();

	virtual void BeginPlay() override;
	virtual void OnConstruction(const FTransform& Transform) override;

	static constexpr float HalfExtent = 4000.0f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Decor")
	TObjectPtr<UHierarchicalInstancedStaticMeshComponent> FenceMesh;

private:
	void BuildHarbor();
};
