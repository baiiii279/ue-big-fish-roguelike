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
	BuildHarbor();
}

// A placed Blueprint can load serialized instances without rerunning construction.
void AArenaWallSkin::BeginPlay()
{
	Super::BeginPlay();
	BuildHarbor();
}

void AArenaWallSkin::BuildHarbor()
{
	UStaticMesh* Fence = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Game/Harbor/SM_HarborParapet.SM_HarborParapet"));
	FenceMesh->EmptyOverrideMaterials();
	FenceMesh->SetStaticMesh(Fence);
	FenceMesh->ClearInstances();
	FenceMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	FenceMesh->SetGenerateOverlapEvents(false);
	FenceMesh->SetCastShadow(false);
	FenceMesh->SetReceivesDecals(false);
	FenceMesh->SetCanEverAffectNavigation(false);
	TArray<FTransform> Transforms;
	Transforms.Reserve(160);
	const float Step = 200.0f;
	const float HalfStep = Step * 0.5f;
	const float Center = HalfExtent - 5.0f;
	for (int32 Side = 0; Side < 4; ++Side)
	{
		for (int32 Index = 0; Index < 40; ++Index)
		{
			const float Along = -HalfExtent + HalfStep + Step * Index;
			float Yaw = 0.0f;
			FVector Location;
			if (Side == 0)
			{
				Yaw = 0.0f;
				Location = FVector(Along, Center, 0.0f);
			}
			else if (Side == 1)
			{
				Yaw = 180.0f;
				Location = FVector(Along, -Center, 0.0f);
			}
			else if (Side == 2)
			{
				Yaw = -90.0f;
				Location = FVector(Center, Along, 0.0f);
			}
			else
			{
				Yaw = 90.0f;
				Location = FVector(-Center, Along, 0.0f);
			}
			Transforms.Add(FTransform(FRotator(0.0f, Yaw, 0.0f), Location, FVector::OneVector));
		}
	}
	FenceMesh->AddInstances(Transforms, false, false, false);
}
