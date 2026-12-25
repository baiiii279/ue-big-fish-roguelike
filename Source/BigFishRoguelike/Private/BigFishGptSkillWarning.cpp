#include "BigFishGptSkillWarning.h"

#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"

namespace
{
	constexpr float GWarningLineWidth = 12.0f;
}

ABigFishGptSkillWarning::ABigFishGptSkillWarning()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

bool ABigFishGptSkillWarning::UsesLineWarning() const
{
	return LineCount > 0 && (Shape == EGptSkillWarningShape::Fan || Shape == EGptSkillWarningShape::Ring);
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
	LineMeshes.Reset();
	LineMaterials.Reset();
}

void ABigFishGptSkillWarning::BuildLineMeshes()
{
	ClearLineMeshes();
	if (!UsesLineWarning())
	{
		return;
	}

	UStaticMesh* LaneMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Game/Art/Env/SM_GptSkillLane.SM_GptSkillLane"));
	UMaterialInterface* Material = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Game/Art/Env/M_DustRing.M_DustRing"));
	if (!LaneMesh)
	{
		return;
	}

	for (int32 Index = 0; Index < LineCount; ++Index)
	{
		double Yaw = 0.0;
		if (Shape == EGptSkillWarningShape::Fan)
		{
			if (LineCount > 1)
			{
				Yaw = -SpreadDegrees * 0.5 + SpreadDegrees * static_cast<double>(Index) / static_cast<double>(LineCount - 1);
			}
		}
		else
		{
			Yaw = 360.0 * static_cast<double>(Index) / static_cast<double>(LineCount);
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
		Line->SetRelativeLocation(FVector(0.0, 0.0, 3.0));
		Line->SetRelativeRotation(FRotator(0.0, Yaw, 0.0));
		Line->SetRelativeScale3D(FVector(Range / 100.0, GWarningLineWidth / 200.0, 1.0));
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
	const float Opacity = static_cast<float>(0.35 + 0.5 * Progress);
	for (UMaterialInstanceDynamic* Material : LineMaterials)
	{
		if (Material)
		{
			Material->SetScalarParameterValue(TEXT("Opacity"), Opacity);
		}
	}
}

void ABigFishGptSkillWarning::BeginGptWarning(EGptSkillWarningShape InShape, const FVector& InOrigin, const FVector& InDirection, double InRange, double InSpreadDegrees, double InDuration, int32 InLineCount)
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
	if (UsesLineWarning())
	{
		BuildLineMeshes();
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
	if (UsesLineWarning())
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
	if (!UsesLineWarning())
	{
		OnGptWarningEnded();
	}
	Destroy();
}
