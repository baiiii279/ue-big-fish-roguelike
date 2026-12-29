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

void ABigFishGptSkillWarning::ClearLineMeshes()
{
	for (UStaticMeshComponent* Mesh : LineMeshes)
	{
		if (IsValid(Mesh))
		{
			Mesh->DestroyComponent();
		}
	}
	if (IsValid(ChargeOrb))
	{
		ChargeOrb->DestroyComponent();
		ChargeOrb = nullptr;
	}
	LineMeshes.Reset();
	LineMaterials.Reset();
}

void ABigFishGptSkillWarning::BuildLineMeshes(FBigFishWarningLayout Layout)
{
	ClearLineMeshes();
	const bool bSummon = Shape == EGptSkillWarningShape::Summon;
	// A sniper reports one projectile. Rushes and the final beam have no projectile.
	const bool bCharge = Shape == EGptSkillWarningShape::Charge && LineCount == 0;
	const bool bBeam = Layout.bLaser;
	const TCHAR* Path = bSummon ? TEXT("/Game/Game/Harbor/SM_HarborCall.SM_HarborCall")
		: bBeam ? TEXT("/Game/Game/Harbor/SM_HarborFocus.SM_HarborFocus")
		: bCharge ? TEXT("/Game/Game/Harbor/SM_HarborRush.SM_HarborRush")
		: TEXT("/Game/Game/Harbor/SM_HarborLane.SM_HarborLane");
	UStaticMesh* LaneMesh = Cast<UStaticMesh>(UBigFishRunLibrary::GetPrewarmedCombatAsset(this, Path));
	if (!LaneMesh)
	{
		return;
	}

	// Replace the old Blueprint shapes, retaining the Blueprint as a fallback.
	TInlineComponentArray<UStaticMeshComponent*> LegacyParts(this);
	for (UStaticMeshComponent* Part : LegacyParts)
	{
		Part->SetHiddenInGame(true);
	}
	if (bBeam)
	{
		if (UStaticMesh* Orb = Cast<UStaticMesh>(UBigFishRunLibrary::GetPrewarmedCombatAsset(this, TEXT("/Game/Game/Harbor/SM_HarborAura.SM_HarborAura"))))
		{
			ChargeOrb = NewObject<UStaticMeshComponent>(this, TEXT("ChargeOrb"));
			ChargeOrb->SetupAttachment(RootComponent);
			ChargeOrb->SetStaticMesh(Orb);
			ChargeOrb->SetRelativeLocation(FVector(130, 0, 64));
			ChargeOrb->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			ChargeOrb->SetCastShadow(false);
			ChargeOrb->RegisterComponent();
		}
	}
	UMaterialInterface* Material = LaneMesh->GetMaterial(0);
	const int32 Count = FMath::Max(1, LineCount);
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
		Line->SetRelativeLocation(FRotator(0, Yaw, 0).RotateVector(FVector(Layout.MuzzleOffset, 0.0, 6.0)));
		Line->SetRelativeRotation(FRotator(0.0, Yaw, 0.0));
		Line->SetRelativeScale3D(FVector(Range / 100.0, bSummon ? Range / 100.0 : Layout.Width / 200.0, 1.0));
		if (Material)
		{
			UMaterialInstanceDynamic* Instance = UMaterialInstanceDynamic::Create(Material, this);
			if (Instance)
			{
				Line->SetMaterial(0, Instance);
				LineMaterials.Add(Instance);
			}
		}
		LineMeshes.Add(Line);
	}
}

void ABigFishGptSkillWarning::UpdateLineOpacity()
{
	const double Progress = Duration > 0.0 ? FMath::Clamp(Elapsed / Duration, 0.0, 1.0) : 1.0;
	const float Opacity = static_cast<float>(0.56 + 0.42 * Progress);
	if (ChargeOrb)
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
	BuildLineMeshes(Layout);
	if (!LineMeshes.IsEmpty())
	{
		UpdateLineOpacity();
		return;
	}
	OnGptWarningStarted(Shape, Origin, Direction, Range, SpreadDegrees, Duration);
	OnGptWarningUpdated(Elapsed, Duration);
}

void ABigFishGptSkillWarning::UpdateGptWarning(double InElapsed, double InDuration)
{
	Elapsed = InElapsed;
	Duration = InDuration;
	if (!LineMeshes.IsEmpty())
	{
		UpdateLineOpacity();
		return;
	}
	OnGptWarningUpdated(Elapsed, Duration);
}

void ABigFishGptSkillWarning::FinishGptWarning()
{
	if (IsActorBeingDestroyed())
	{
		return;
	}
	if (LineMeshes.IsEmpty())
	{
		OnGptWarningEnded();
	}
	Destroy();
}
