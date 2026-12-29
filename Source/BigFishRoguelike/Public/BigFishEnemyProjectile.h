#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "BigFishEnemyProjectile.generated.h"

UCLASS()
class BIGFISHROGUELIKE_API ABigFishEnemyProjectile : public AActor
{
	GENERATED_BODY()

public:
	ABigFishEnemyProjectile();

	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|EnemyProjectile")
	double Damage = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|EnemyProjectile")
	double Speed = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|EnemyProjectile")
	double MaxRange = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|EnemyProjectile")
	double HitRadius = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|EnemyProjectile")
	double Traveled = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|EnemyProjectile")
	FVector Direction = FVector::ZeroVector;

	bool Launch(const FVector& InDirection, double InSpeed, double InRange, double InHitRadius, double InDamage, bool bBossShot = false);
	void DeactivateForPool();
	void ResetForPool();

private:
	bool bLaunched = false;
};
