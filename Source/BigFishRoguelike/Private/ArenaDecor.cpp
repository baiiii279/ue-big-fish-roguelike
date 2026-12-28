#include "ArenaDecor.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/StaticMesh.h"
#include "GameFramework/SpringArmComponent.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"
#include "TimerManager.h"

namespace
{
	enum EHarborPart { Deck, Ocean, Compass, Seal, Light, Reef, Pennant, OuterLight, DecorMeshCount };
	const TCHAR* PartNames[DecorMeshCount] = {
		TEXT("Deck"), TEXT("Ocean"), TEXT("Compass"), TEXT("Seal"),
		TEXT("Light"), TEXT("Reef"), TEXT("Pennant"), TEXT("Light")
	};
	// Keep subobject names stable for the existing map and Blueprint.
	const TCHAR* ComponentNames[DecorMeshCount] = {
		TEXT("TreeDefault"), TEXT("TreePineTallB"), TEXT("RockSmallA"), TEXT("RockSmallG"),
		TEXT("StumpRound"), TEXT("Grass"), TEXT("FlowerRedA"), TEXT("FlowerYellowA")
	};
}

AArenaDecor::AArenaDecor()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	for (int32 Index = 0; Index < DecorMeshCount; ++Index)
	{
		UHierarchicalInstancedStaticMeshComponent* Mesh = CreateDefaultSubobject<UHierarchicalInstancedStaticMeshComponent>(ComponentNames[Index]);
		Mesh->SetupAttachment(RootComponent);
		Mesh->SetMobility(EComponentMobility::Movable);
		Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Mesh->SetGenerateOverlapEvents(false);
		Mesh->SetCastShadow(false);
		Mesh->SetReceivesDecals(false);
		Mesh->SetCanEverAffectNavigation(false);
		Mesh->ComponentTags.Add(TEXT("ArenaDecor"));
		DecorMeshes.Add(Mesh);
	}
}

void AArenaDecor::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	BuildHarbor();
}

// A placed Blueprint can load serialized instances without rerunning construction.
void AArenaDecor::BeginPlay()
{
	Super::BeginPlay();
	BuildHarbor();
	// Hold references across quiet periods, so a volley never has to stream its meshes.
	for (const TCHAR* Name : {TEXT("Ripple"), TEXT("Scale"), TEXT("Aura"), TEXT("Beam"), TEXT("Call"),
		TEXT("Crest"), TEXT("Lane"), TEXT("Focus"), TEXT("Rush"), TEXT("Hit"), TEXT("Tower")})
	{
		const FString Path = FString::Printf(TEXT("/Game/Game/Harbor/SM_Harbor%s.SM_Harbor%s"), Name, Name);
		CombatMeshes.Add(LoadObject<UStaticMesh>(nullptr, *Path));
	}
	GetWorldTimerManager().SetTimerForNextTick(this, &AArenaDecor::FrameHarbor);
}

void AArenaDecor::FrameHarbor()
{
	if (APawn* Player = UGameplayStatics::GetPlayerPawn(this, 0))
	{
		if (USpringArmComponent* Boom = Player->FindComponentByClass<USpringArmComponent>())
		{
			FRotator Angle = Boom->GetRelativeRotation();
			Angle.Pitch = -60.0;
			Boom->SetRelativeRotation(Angle);
		}
	}
}

void AArenaDecor::BuildHarbor()
{
	TArray<FTransform> Layouts[DecorMeshCount];
	Layouts[Deck].Emplace(FRotator(0, 90, 0), FVector(0, 0, 0.5));
	Layouts[Ocean].Emplace(FVector(0, 0, -38));
	Layouts[Compass].Emplace(FVector(0, 0, 2.5));
	for (int32 X = -3; X <= 3; ++X)
	{
		for (int32 Y = -3; Y <= 3; ++Y)
		{
			if (X || Y)
			{
				Layouts[Seal].Emplace(FVector(1200 * X, 1200 * Y, 1.5));
			}
		}
	}
	FRandomStream Random(LayoutSeed);
	for (int32 Side = 0; Side < 4; ++Side)
	{
		const FRotator Turn(0.0, 90.0 * Side, 0.0);
		for (int32 I = -10; I < 10; ++I)
		{
			const FVector Offset(I * 400 + Random.FRandRange(95.f, 305.f), Random.FRandRange(4100.f, 4270.f), -30);
			Layouts[Reef].Emplace(Turn, Turn.RotateVector(Offset), FVector(Random.FRandRange(.83f, 1.4f)));
			if (I % 2 == 0)
			{
				Layouts[Pennant].Emplace(Turn, Turn.RotateVector(FVector(I * 400 + 300, 3950, 0)), FVector(.84));
			}
		}
		for (int32 I = -1; I <= 1; ++I)
		{
			const FVector Anchor = Turn.RotateVector(FVector(I * 3380, 4140, -38));
			Layouts[Side % 2 ? OuterLight : Light].Emplace(FRotator::ZeroRotator, Anchor, FVector(I ? 1.08 : 1.0));
		}
	}
	for (int32 Index = 0; Index < DecorMeshCount; ++Index)
	{
		UHierarchicalInstancedStaticMeshComponent* Mesh = DecorMeshes[Index];
		const FString Path = FString::Printf(TEXT("/Game/Game/Harbor/SM_Harbor%s.SM_Harbor%s"), PartNames[Index], PartNames[Index]);
		Mesh->ClearInstances();
		Mesh->EmptyOverrideMaterials();
		Mesh->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, *Path));
		Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Mesh->SetGenerateOverlapEvents(false);
		Mesh->SetCastShadow(false);
		Mesh->SetCanEverAffectNavigation(false);
		Mesh->AddInstances(Layouts[Index], false, false, false);
	}
}
