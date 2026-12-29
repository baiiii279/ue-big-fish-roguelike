#include "BigFishEnemyProjectile.h"
#include "ArenaWallSkin.h"
#include "BigFishRunLibrary.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"

ABigFishEnemyProjectile::ABigFishEnemyProjectile()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

bool ABigFishEnemyProjectile::Launch(const FVector& InDirection, double InSpeed, double InRange, double InHitRadius, double InDamage, bool bBossShot)
{
	if (InDirection.IsNearlyZero() || InSpeed <= 0.0 || InRange <= 0.0 || InHitRadius <= 0.0 || InDamage <= 0.0)
	{
		return false;
	}
	Direction = InDirection.GetSafeNormal();
	Speed = InSpeed;
	MaxRange = InRange;
	HitRadius = InHitRadius;
	Damage = InDamage;
	Traveled = 0.0;
	bLaunched = true;
	SetActorRotation(Direction.Rotation());
	if (UStaticMeshComponent* Visual = FindComponentByClass<UStaticMeshComponent>())
	{
		const TCHAR* Path = bBossShot ? TEXT("/Game/Game/Harbor/SM_HarborScale.SM_HarborScale")
			: TEXT("/Game/Game/Harbor/SM_HarborRipple.SM_HarborRipple");
		if (UStaticMesh* Shot = Cast<UStaticMesh>(UBigFishRunLibrary::GetPrewarmedCombatAsset(this, Path)))
		{
			Visual->SetStaticMesh(Shot);
			Visual->EmptyOverrideMaterials();
			Visual->SetRelativeTransform(FTransform(FRotator::ZeroRotator, FVector(0, 0, 27), FVector(bBossShot ? 1.08 : .90)));
			Visual->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Visual->SetCastShadow(false);
		}
	}
	return true;
}

void ABigFishEnemyProjectile::DeactivateForPool()
{
	bLaunched = false;
	SetActorHiddenInGame(true);
	SetActorTickEnabled(false);
	SetLifeSpan(0.0f);
}

void ABigFishEnemyProjectile::ResetForPool()
{
	bLaunched = false;
	Damage = 0.0;
	Speed = 0.0;
	MaxRange = 0.0;
	HitRadius = 0.0;
	Traveled = 0.0;
	Direction = FVector::ZeroVector;
}

void ABigFishEnemyProjectile::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bLaunched || DeltaSeconds <= 0.0)
	{
		return;
	}
	if (UBigFishRunLibrary::IsCombatBlocked(this))
	{
		return;
	}
	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}

	const FVector Start = GetActorLocation();
	const FVector Next = Start + Direction * (Speed * DeltaSeconds);
	if (APawn* Player = UGameplayStatics::GetPlayerPawn(World, 0))
	{
		const FVector Closest = FMath::ClosestPointOnSegment(Player->GetActorLocation(), Start, Next);
		const FVector Offset(Closest.X - Player->GetActorLocation().X, Closest.Y - Player->GetActorLocation().Y, 0.0);
		if (Offset.SizeSquared() <= HitRadius * HitRadius)
		{
			UBigFishRunLibrary::ApplyPlayerDamageFromWorld(this, Damage);
			bLaunched = false;
			UBigFishRunLibrary::ReleaseEnemyProjectile(this);
			return;
		}
	}

	const double Limit = AArenaWallSkin::HalfExtent - 40.0;
	if (FMath::Abs(Next.X) > Limit || FMath::Abs(Next.Y) > Limit)
	{
		bLaunched = false;
		UBigFishRunLibrary::ReleaseEnemyProjectile(this);
		return;
	}

	Traveled += FVector::Dist(Start, Next);
	SetActorLocation(Next, false, nullptr, ETeleportType::TeleportPhysics);
	if (Traveled >= MaxRange)
	{
		bLaunched = false;
		UBigFishRunLibrary::ReleaseEnemyProjectile(this);
	}
}
