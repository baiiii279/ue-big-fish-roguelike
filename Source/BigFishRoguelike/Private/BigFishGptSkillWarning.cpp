#include "BigFishGptSkillWarning.h"

#include "BigFishRunLibrary.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"

ABigFishGptSkillWarning::ABigFishGptSkillWarning()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void ABigFishGptSkillWarning::EnsurePoolVisuals()
{
	if (bPoolVisualsReady)
	{
		return;
	}
	bPoolVisualsReady = true;
	TInlineComponentArray<UStaticMeshComponent*> LegacyParts(this);
	for (UStaticMeshComponent* Part : LegacyParts)
	{
		Part->SetHiddenInGame(true);
	}
	UStaticMesh* LaneMesh = Cast<UStaticMesh>(UBigFishRunLibrary::GetPrewarmedCombatAsset(this, TEXT("/Game/Game/Harbor/SM_HarborLane.SM_HarborLane")));
	UMaterialInterface* Material = LaneMesh ? LaneMesh->GetMaterial(0) : nullptr;
	for (int32 Index = 0; Index < 12; ++Index)
	{
		UStaticMeshComponent* Line = NewObject<UStaticMeshComponent>(this, *FString::Printf(TEXT("WarningLine%d"), Index));
		Line->SetMobility(EComponentMobility::Movable);
		Line->SetStaticMesh(LaneMesh);
		Line->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Line->SetGenerateOverlapEvents(false);
		Line->SetCanEverAffectNavigation(false);
		Line->SetCastShadow(false);
		Line->SetReceivesDecals(false);
		Line->SetupAttachment(RootComponent);
		Line->RegisterComponent();
		Line->SetVisibility(false);
		UMaterialInstanceDynamic* Instance = Material ? UMaterialInstanceDynamic::Create(Material, this) : nullptr;
		if (Instance)
		{
			Instance->SetScalarParameterValue(TEXT("Opacity"), 0.56f);
			Line->SetMaterial(0, Instance);
		}
		LineMeshes.Add(Line);
		LineMaterials.Add(Instance);
	}
	if (UStaticMesh* Orb = Cast<UStaticMesh>(UBigFishRunLibrary::GetPrewarmedCombatAsset(this, TEXT("/Game/Game/Harbor/SM_HarborAura.SM_HarborAura"))))
	{
		ChargeOrb = NewObject<UStaticMeshComponent>(this, TEXT("ChargeOrb"));
		ChargeOrb->SetupAttachment(RootComponent);
		ChargeOrb->SetStaticMesh(Orb);
		ChargeOrb->SetRelativeLocation(FVector(130, 0, 64));
		ChargeOrb->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		ChargeOrb->SetCastShadow(false);
		ChargeOrb->RegisterComponent();
		ChargeOrb->SetVisibility(false);
	}
}

void ABigFishGptSkillWarning::PrepareForPool()
{
	EnsurePoolVisuals();
	ResetForPool();
}

void ABigFishGptSkillWarning::ResetForPool()
{
	if (bLegacyWarning)
	{
		bLegacyWarning = false;
		OnGptWarningEnded();
	}
	for (UStaticMeshComponent* Line : LineMeshes)
	{
		if (IsValid(Line))
		{
			Line->SetVisibility(false);
		}
	}
	if (IsValid(ChargeOrb))
	{
		ChargeOrb->SetVisibility(false);
	}
	Shape = EGptSkillWarningShape::Fan;
	Origin = FVector::ZeroVector;
	Direction = FVector::ZeroVector;
	Range = 0.0;
	SpreadDegrees = 0.0;
	Duration = 0.0;
	Elapsed = 0.0;
	LineCount = 0;
	bUsingLines = false;
	SetActorHiddenInGame(true);
	SetActorTickEnabled(false);
	SetLifeSpan(0.0f);
}

void ABigFishGptSkillWarning::BuildLineMeshes(FBigFishWarningLayout Layout)
{
	EnsurePoolVisuals();
	bUsingLines = false;
	for (UStaticMeshComponent* Mesh : LineMeshes)
	{
		if (IsValid(Mesh))
		{
			Mesh->SetVisibility(false);
		}
	}
	if (IsValid(ChargeOrb))
	{
		ChargeOrb->SetVisibility(false);
	}
	const bool bSummon = Shape == EGptSkillWarningShape::Summon;
	const bool bCharge = Shape == EGptSkillWarningShape::Charge && LineCount == 0;
	const bool bBeam = Layout.bLaser;
	const TCHAR* Path = bSummon ? TEXT("/Game/Game/Harbor/SM_HarborCall.SM_HarborCall")
		: bBeam ? TEXT("/Game/Game/Harbor/SM_HarborFocus.SM_HarborFocus")
		: bCharge ? TEXT("/Game/Game/Harbor/SM_HarborRush.SM_HarborRush")
		: TEXT("/Game/Game/Harbor/SM_HarborLane.SM_HarborLane");
	UStaticMesh* ShapeMesh = Cast<UStaticMesh>(UBigFishRunLibrary::GetPrewarmedCombatAsset(this, Path));
	if (!ShapeMesh)
	{
		return;
	}
	if (bBeam && IsValid(ChargeOrb))
	{
		ChargeOrb->SetRelativeLocation(FVector(130, 0, 64));
		ChargeOrb->SetRelativeRotation(FRotator::ZeroRotator);
		ChargeOrb->SetRelativeScale3D(FVector(0.54));
		ChargeOrb->SetVisibility(true);
	}
	UMaterialInterface* Material = ShapeMesh->GetMaterial(0);
	const int32 Count = FMath::Clamp(FMath::Max(1, LineCount), 1, LineMeshes.Num());
	bUsingLines = true;
	for (int32 Index = 0; Index < Count; ++Index)
	{
		double Yaw = 0.0;
		if (Shape == EGptSkillWarningShape::Fan)
		{
			if (LineCount > 1)
			{
				Yaw = -SpreadDegrees * 0.5 + SpreadDegrees * static_cast<double>(Index) / static_cast<double>(LineCount - 1);
			}
		}
		else if (Shape == EGptSkillWarningShape::Ring)
		{
			Yaw = 360.0 * static_cast<double>(Index) / static_cast<double>(Count);
		}
		UStaticMeshComponent* Line = LineMeshes[Index];
		if (!IsValid(Line))
		{
			continue;
		}
		Line->SetStaticMesh(ShapeMesh);
		Line->SetRelativeLocation(FRotator(0, Yaw, 0).RotateVector(FVector(Layout.MuzzleOffset, 0.0, 6.0)));
		Line->SetRelativeRotation(FRotator(0.0, Yaw, 0.0));
		Line->SetRelativeScale3D(FVector(Range / 100.0, bSummon ? Range / 100.0 : Layout.Width / 200.0, 1.0));
		if (LineMaterials.IsValidIndex(Index) && IsValid(LineMaterials[Index]))
		{
			Line->SetMaterial(0, LineMaterials[Index]);
		}
		else if (Material && LineMaterials.IsValidIndex(Index) && !LineMaterials[Index])
		{
			UMaterialInstanceDynamic* Instance = UMaterialInstanceDynamic::Create(Material, this);
			if (Instance)
			{
				LineMaterials[Index] = Instance;
				Line->SetMaterial(0, Instance);
			}
		}
		Line->SetVisibility(true);
	}
}

void ABigFishGptSkillWarning::UpdateLineOpacity()
{
	const double Progress = Duration > 0.0 ? FMath::Clamp(Elapsed / Duration, 0.0, 1.0) : 1.0;
	const float Opacity = static_cast<float>(0.56 + 0.42 * Progress);
	if (IsValid(ChargeOrb))
	{
		ChargeOrb->SetRelativeScale3D(FVector(.54 + Progress * 1.06));
		ChargeOrb->SetRelativeRotation(FRotator(0, Progress * 180.0, 0));
	}
	if (Shape == EGptSkillWarningShape::Summon && !LineMeshes.IsEmpty())
	{
		LineMeshes[0]->SetRelativeRotation(FRotator(0, Progress * 65.0, 0));
	}
	for (UMaterialInstanceDynamic* Material : LineMaterials)
	{
		if (Material)
		{
			Material->SetScalarParameterValue(TEXT("Opacity"), Opacity);
		}
	}
}

void ABigFishGptSkillWarning::BeginGptWarning(EGptSkillWarningShape InShape, const FVector& InOrigin, const FVector& InDirection, double InRange, double InSpreadDegrees, double InDuration, int32 InLineCount, FBigFishWarningLayout Layout)
{
	Shape = InShape;
	Origin = InOrigin;
	Direction = InDirection;
	Range = InRange;
	SpreadDegrees = InSpreadDegrees;
	Duration = InDuration;
	Elapsed = 0.0;
	LineCount = InLineCount;
	SetActorLocation(InOrigin);
	if (!InDirection.IsNearlyZero())
	{
		SetActorRotation(FRotator(0.0, InDirection.Rotation().Yaw, 0.0));
	}
	EnsurePoolVisuals();
	BuildLineMeshes(Layout);
	if (bUsingLines)
	{
		UpdateLineOpacity();
		return;
	}
	bLegacyWarning = true;
	OnGptWarningStarted(Shape, Origin, Direction, Range, SpreadDegrees, Duration);
	OnGptWarningUpdated(Elapsed, Duration);
}

void ABigFishGptSkillWarning::UpdateGptWarning(double InElapsed, double InDuration)
{
	Elapsed = InElapsed;
	Duration = InDuration;
	if (bUsingLines)
	{
		UpdateLineOpacity();
		return;
	}
	OnGptWarningUpdated(Elapsed, Duration);
}

void ABigFishGptSkillWarning::HideWarningVisuals()
{
	for (UStaticMeshComponent* Line : LineMeshes)
	{
		if (IsValid(Line))
		{
			Line->SetVisibility(false);
		}
	}
	if (IsValid(ChargeOrb))
	{
		ChargeOrb->SetVisibility(false);
	}
	SetActorHiddenInGame(true);
}

void ABigFishGptSkillWarning::FinishGptWarning()
{
	if (IsActorBeingDestroyed())
	{
		return;
	}
	if (UBigFishRunLibrary::ReleaseGptSkillWarning(this))
	{
		return;
	}
	if (!bUsingLines && bLegacyWarning)
	{
		bLegacyWarning = false;
		OnGptWarningEnded();
	}
	Destroy();
}
