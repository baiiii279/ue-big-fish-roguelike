#include "BigFishBodyMotionComponent.h"
#include "HarborPresentation.h"

#include "Animation/AnimSingleNodeInstance.h"
#include "Animation/BlendSpace1D.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/Actor.h"

UBigFishBodyMotionComponent::UBigFishBodyMotionComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	SetVisibility(false);
	SetCollisionEnabled(ECollisionEnabled::NoCollision);
	SetGenerateOverlapEvents(false);
	SetCanEverAffectNavigation(false);
	VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
	bEnableUpdateRateOptimizations = true;
}

void UBigFishBodyMotionComponent::BeginPlay()
{
	Super::BeginPlay();
	UStaticMeshComponent* Body = Cast<UStaticMeshComponent>(GetAttachParent());
	if (!Body || !Body->GetStaticMesh() || Body->bHiddenInGame || !Locomotion || !GetSkeletalMeshAsset()
		|| Locomotion->GetSkeleton() != GetSkeletalMeshAsset()->GetSkeleton())
	{
		return;
	}

	PlayAnimation(Locomotion, true);
	UAnimSingleNodeInstance* Player = GetSingleNodeInstance();
	if (!Player)
	{
		return;
	}

	HarborPresentation::AttachShade(GetOwner(), 138.0);
	SourceBody = Body;
	LastPosition = GetOwner()->GetActorLocation();
	Player->SetPosition(static_cast<float>(GetOwner()->GetUniqueID() % 31) / 31.0f, false);
	SetMaterial(0, Body->GetMaterial(0));
	Body->SetHiddenInGame(true, false);
	SetVisibility(Body->GetVisibleFlag());
}

void UBigFishBodyMotionComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* TickFunction)
{
	if (IsValid(SourceBody))
	{
		// The arena moves some enemies directly, so pawn velocity alone misses them.
		const FVector Position = GetOwner()->GetActorLocation();
		const float Speed = DeltaTime > UE_SMALL_NUMBER ? FVector::Dist2D(Position, LastPosition) / DeltaTime : 0.0f;
		LastPosition = Position;
		const float Target = FMath::Clamp((Speed - 2.0f) / FMath::Max(StrideSpeed, 1.0f), 0.0f, 1.0f);
		MotionWeight = FMath::FInterpTo(MotionWeight, Target, DeltaTime, 10.0f);
		if (UAnimSingleNodeInstance* Player = GetSingleNodeInstance())
		{
			Player->SetBlendSpacePosition(FVector(MotionWeight * 100.0f, 0.0f, 0.0f));
			Player->SetPlayRate(1.0f + FMath::Clamp(Speed / FMath::Max(StrideSpeed, 1.0f) - 1.0f, 0.0f, 0.55f));
		}

		if (GetMaterial(0) != SourceBody->GetMaterial(0))
		{
			SetMaterial(0, SourceBody->GetMaterial(0));
		}
		SetVisibility(SourceBody->GetVisibleFlag());
	}
	Super::TickComponent(DeltaTime, TickType, TickFunction);
}

void UBigFishBodyMotionComponent::EndPlay(const EEndPlayReason::Type Reason)
{
	if (IsValid(SourceBody))
	{
		SourceBody->SetHiddenInGame(false, false);
		SourceBody = nullptr;
		SetVisibility(false);
	}
	Super::EndPlay(Reason);
}
