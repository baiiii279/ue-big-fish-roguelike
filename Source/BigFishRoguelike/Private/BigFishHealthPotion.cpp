#include "BigFishHealthPotion.h"

#include "BigFishRunLibrary.h"
#include "BigFishRunUpgradeState.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/TextRenderComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInterface.h"
#include "Sound/SoundBase.h"
#include "UObject/ConstructorHelpers.h"

ABigFishHealthPotion::ABigFishHealthPotion()
{
	PrimaryActorTick.bCanEverTick = true;

	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	VisualRoot = CreateDefaultSubobject<USceneComponent>(TEXT("VisualRoot"));
	VisualRoot->SetupAttachment(Root);

	static ConstructorHelpers::FObjectFinder<UStaticMesh> SphereMesh(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeMesh(TEXT("/Engine/BasicShapes/Cube.Cube"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CylinderMesh(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> RingMesh(TEXT("/Game/Game/Art/Env/SM_DustRing.SM_DustRing"));
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> DustRingMaterial(TEXT("/Game/Game/Art/Env/M_DustRing.M_DustRing"));
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> BottleMaterial(TEXT("/Game/Game/Art/Env/M_Kenney_colorRed.M_Kenney_colorRed"));
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> CapMaterial(TEXT("/Game/Game/Art/Env/M_Kenney_colorYellow.M_Kenney_colorYellow"));
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> CrossMaterial(TEXT("/Game/Game/Art/M_HitFlash.M_HitFlash"));

	HaloMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("HaloMesh"));
	HaloMesh->SetupAttachment(Root);
	if (RingMesh.Succeeded())
	{
		HaloMesh->SetStaticMesh(RingMesh.Object);
	}
	HaloMesh->SetRelativeLocation(FVector(0.0, 0.0, 2.0));
	HaloMesh->SetRelativeScale3D(FVector(0.78, 0.78, 1.0));

	BottleMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("BottleMesh"));
	BottleMesh->SetupAttachment(VisualRoot);
	if (SphereMesh.Succeeded())
	{
		BottleMesh->SetStaticMesh(SphereMesh.Object);
	}
	BottleMesh->SetRelativeLocation(FVector(0.0, 0.0, 36.0));
	BottleMesh->SetRelativeScale3D(FVector(0.34, 0.34, 0.42));

	NeckMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("NeckMesh"));
	NeckMesh->SetupAttachment(VisualRoot);
	if (CylinderMesh.Succeeded())
	{
		NeckMesh->SetStaticMesh(CylinderMesh.Object);
	}
	NeckMesh->SetRelativeLocation(FVector(0.0, 0.0, 62.0));
	NeckMesh->SetRelativeScale3D(FVector(0.1, 0.1, 0.13));

	CrossHorizontalMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("CrossHorizontalMesh"));
	CrossHorizontalMesh->SetupAttachment(VisualRoot);
	if (CubeMesh.Succeeded())
	{
		CrossHorizontalMesh->SetStaticMesh(CubeMesh.Object);
	}
	CrossHorizontalMesh->SetRelativeLocation(FVector(0.0, 0.0, 88.0));
	CrossHorizontalMesh->SetRelativeScale3D(FVector(0.28, 0.075, 0.035));

	CrossVerticalMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("CrossVerticalMesh"));
	CrossVerticalMesh->SetupAttachment(VisualRoot);
	if (CubeMesh.Succeeded())
	{
		CrossVerticalMesh->SetStaticMesh(CubeMesh.Object);
	}
	CrossVerticalMesh->SetRelativeLocation(FVector(0.0, 0.0, 88.0));
	CrossVerticalMesh->SetRelativeScale3D(FVector(0.075, 0.28, 0.035));

	for (UStaticMeshComponent* Mesh : {HaloMesh, BottleMesh, NeckMesh, CrossHorizontalMesh, CrossVerticalMesh})
	{
		if (Mesh)
		{
			Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Mesh->SetGenerateOverlapEvents(false);
			Mesh->SetCanEverAffectNavigation(false);
			Mesh->SetCastShadow(false);
			Mesh->SetReceivesDecals(false);
		}
	}

	if (DustRingMaterial.Succeeded())
	{
		HaloMesh->SetMaterial(0, DustRingMaterial.Object);
	}
	if (BottleMaterial.Succeeded())
	{
		BottleMesh->SetMaterial(0, BottleMaterial.Object);
	}
	if (CapMaterial.Succeeded())
	{
		NeckMesh->SetMaterial(0, CapMaterial.Object);
	}
	if (CrossMaterial.Succeeded())
	{
		CrossHorizontalMesh->SetMaterial(0, CrossMaterial.Object);
		CrossVerticalMesh->SetMaterial(0, CrossMaterial.Object);
	}
}

void ABigFishHealthPotion::BeginPlay()
{
	Super::BeginPlay();
	AnchorLocation = GetActorLocation();
	BobPhase = FMath::FRandRange(0.0f, 6.28f);
}

void ABigFishHealthPotion::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (bPicked)
	{
		return;
	}

	Age += DeltaSeconds;
	if (VisualRoot)
	{
		VisualRoot->SetRelativeLocation(FVector(0.0, 0.0, 5.0 + FMath::Sin(Age * 2.6f + BobPhase) * 4.0f));
	}

	const APawn* Player = UGameplayStatics::GetPlayerPawn(this, 0);
	if (TryPickup(Player))
	{
		Destroy();
	}
}

bool ABigFishHealthPotion::TryPickup(const APawn* Player)
{
	if (bPicked || !Player || UBigFishRunLibrary::IsCombatBlocked(this))
	{
		return false;
	}

	const FVector PlayerLocation = Player->GetActorLocation();
	const FVector Offset = PlayerLocation - AnchorLocation;
	if (Offset.SizeSquared2D() > PickupRadius * PickupRadius)
	{
		return false;
	}

	const double Healed = UBigFishRunLibrary::HealPlayer(this, HealAmount);
	if (Healed <= 0.0)
	{
		return false;
	}

	bPicked = true;
	if (UBigFishRunUpgradeState* State = GetWorld()->GetSubsystem<UBigFishRunUpgradeState>())
	{
		State->HealthPotionCollected += 1;
		State->HealthPotionHealed += Healed;
	}
	SpawnHealPopup(PlayerLocation + FVector(0.0, 0.0, 125.0), Healed);
	if (USoundBase* PickupSound = Cast<USoundBase>(UBigFishRunLibrary::GetPrewarmedCombatAsset(this, TEXT("/Game/Game/Audio/SFX/S_SFX_XPPickup.S_SFX_XPPickup"))))
	{
		UGameplayStatics::PlaySound2D(this, PickupSound, 1.0f, 0.85f);
	}
	return true;
}

void ABigFishHealthPotion::SpawnHealPopup(const FVector& Location, double Healed) const
{
	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	ABigFishHealPopup* Popup = World->SpawnActor<ABigFishHealPopup>(ABigFishHealPopup::StaticClass(), Location, FRotator::ZeroRotator, Params);
	if (Popup)
	{
		Popup->Init(Location, FString::Printf(TEXT("+%d"), FMath::RoundToInt(Healed)));
	}
}

ABigFishHealPopup::ABigFishHealPopup()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;
	TextComponent = CreateDefaultSubobject<UTextRenderComponent>(TEXT("Text"));
	SetRootComponent(TextComponent);
	TextComponent->SetText(FText::FromString(TEXT("+10")));
	TextComponent->SetTextRenderColor(FColor(154, 255, 190));
	TextComponent->SetWorldSize(42.0f);
	TextComponent->SetHorizontalAlignment(EHTA_Center);
	TextComponent->SetVerticalAlignment(EVRTA_TextCenter);
	TextComponent->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	TextComponent->SetGenerateOverlapEvents(false);
}

void ABigFishHealPopup::Init(const FVector& InLocation, const FString& InText)
{
	StartLocation = InLocation;
	SetActorLocation(InLocation);
	if (TextComponent)
	{
		TextComponent->SetText(FText::FromString(InText));
	}
}

void ABigFishHealPopup::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	Age += DeltaSeconds;

	FVector Location = StartLocation;
	Location.Z += 95.0 * static_cast<double>(Age);
	SetActorLocation(Location);

	if (APlayerController* PlayerController = UGameplayStatics::GetPlayerController(this, 0))
	{
		if (PlayerController->PlayerCameraManager)
		{
			const FVector CameraLocation = PlayerController->PlayerCameraManager->GetCameraLocation();
			if (TextComponent)
			{
				TextComponent->SetWorldRotation((CameraLocation - Location).Rotation());
			}
		}
	}

	const float FadeScale = FMath::Clamp(1.0f - (Age - 0.55f) / 0.35f, 0.0f, 1.0f);
	SetActorScale3D(FVector(FadeScale));
	if (Age >= 0.9f)
	{
		Destroy();
	}
}
