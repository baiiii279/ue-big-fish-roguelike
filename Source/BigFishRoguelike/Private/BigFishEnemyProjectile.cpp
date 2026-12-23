#include "BigFishEnemyProjectile.h"
#include "ArenaWallSkin.h"
#include "BigFishRunLibrary.h"
#include "Components/SceneComponent.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"

ABigFishEnemyProjectile::ABigFishEnemyProjectile()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

bool ABigFishEnemyProjectile::Launch(const FVector& InDirection, double InSpeed, double InRange, double InHitRadius, double InDamage)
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
	return true;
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
			Destroy();
			return;
		}
	}

	const double Limit = AArenaWallSkin::HalfExtent - 40.0;
	if (FMath::Abs(Next.X) > Limit || FMath::Abs(Next.Y) > Limit)
	{
		bLaunched = false;
		Destroy();
		return;
	}

	Traveled += FVector::Dist(Start, Next);
	SetActorLocation(Next, false, nullptr, ETeleportType::TeleportPhysics);
	if (Traveled >= MaxRange)
	{
		bLaunched = false;
		Destroy();
	}
}
