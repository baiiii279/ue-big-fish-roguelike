#include "BigFishGptSkillWarning.h"
#include "Components/SceneComponent.h"

ABigFishGptSkillWarning::ABigFishGptSkillWarning()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void ABigFishGptSkillWarning::BeginGptWarning(EGptSkillWarningShape InShape, const FVector& InOrigin, const FVector& InDirection, double InRange, double InSpreadDegrees, double InDuration)
{
	Shape = InShape;
	Origin = InOrigin;
	Direction = InDirection;
	Range = InRange;
	SpreadDegrees = InSpreadDegrees;
	Duration = InDuration;
	Elapsed = 0.0;
	SetActorLocation(InOrigin);
	if (!InDirection.IsNearlyZero())
	{
		SetActorRotation(FRotator(0.0, InDirection.Rotation().Yaw, 0.0));
	}
	OnGptWarningStarted(Shape, Origin, Direction, Range, SpreadDegrees, Duration);
	OnGptWarningUpdated(Elapsed, Duration);
}

void ABigFishGptSkillWarning::UpdateGptWarning(double InElapsed, double InDuration)
{
	Elapsed = InElapsed;
	Duration = InDuration;
	OnGptWarningUpdated(Elapsed, Duration);
}

void ABigFishGptSkillWarning::FinishGptWarning()
{
	if (IsActorBeingDestroyed())
	{
		return;
	}
	OnGptWarningEnded();
	Destroy();
}
