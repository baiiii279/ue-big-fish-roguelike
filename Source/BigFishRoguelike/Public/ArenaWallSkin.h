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

	virtual void OnConstruction(const FTransform& Transform) override;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Decor")
	TObjectPtr<UHierarchicalInstancedStaticMeshComponent> FenceMesh;
};
