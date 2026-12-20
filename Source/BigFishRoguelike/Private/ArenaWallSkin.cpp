#include "ArenaWallSkin.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/StaticMesh.h"

AArenaWallSkin::AArenaWallSkin()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	FenceMesh = CreateDefaultSubobject<UHierarchicalInstancedStaticMeshComponent>(TEXT("WallFence"));
	FenceMesh->SetupAttachment(RootComponent);
	FenceMesh->SetMobility(EComponentMobility::Movable);
	FenceMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	FenceMesh->SetGenerateOverlapEvents(false);
	FenceMesh->SetCastShadow(false);
	FenceMesh->SetReceivesDecals(false);
	FenceMesh->SetCanEverAffectNavigation(false);
	FenceMesh->ComponentTags.Add(TEXT("WallSkin"));
}

void AArenaWallSkin::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	UStaticMesh* Fence = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Game/Art/Env/SM_Fence_Simple.SM_Fence_Simple"));
	FenceMesh->SetStaticMesh(Fence);
	FenceMesh->ClearInstances();
	FenceMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	FenceMesh->SetGenerateOverlapEvents(false);
	FenceMesh->SetCastShadow(false);
	FenceMesh->SetReceivesDecals(false);
	FenceMesh->SetCanEverAffectNavigation(false);
	TArray<FTransform> Transforms;
	Transforms.Reserve(160);
	for (int32 Side = 0; Side < 4; ++Side)
	{
		for (int32 Index = 0; Index < 40; ++Index)
		{
			const float Along = -HalfExtent + 100.0f + 200.0f * Index;
			float Yaw = 0.0f;
			FVector Location;
			if (Side == 0)
			{
				Yaw = 0.0f;
				Location = FVector(Along, HalfExtent, 0.0f);
			}
			else if (Side == 1)
			{
				Yaw = 180.0f;
				Location = FVector(Along, -HalfExtent, 0.0f);
			}
			else if (Side == 2)
			{
				Yaw = 90.0f;
				Location = FVector(HalfExtent, Along, 0.0f);
			}
			else
			{
				Yaw = -90.0f;
				Location = FVector(-HalfExtent, Along, 0.0f);
			}
			Transforms.Add(FTransform(FRotator(0.0f, Yaw, 0.0f), Location, FVector(20.0f)));
		}
	}
	FenceMesh->AddInstances(Transforms, false, false, false);
}
