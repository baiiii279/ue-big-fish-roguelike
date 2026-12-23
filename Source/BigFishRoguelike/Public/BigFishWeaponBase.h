#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "BigFishWeaponBase.generated.h"

class UStaticMeshComponent;

UCLASS()
class BIGFISHROGUELIKE_API AWeaponBase : public AActor
{
	GENERATED_BODY()

public:
	AWeaponBase();

	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "BigFish|Weapon")
	float WeaponDamage = 0.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "BigFish|Weapon")
	float HitInterval = 0.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "BigFish|Weapon")
	float OrbitRadius = 0.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "BigFish|Weapon")
	float OrbitAngularSpeed = 0.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "BigFish|Weapon")
	float ContactRadius = 0.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "BigFish|Weapon")
	float SlotAngle = 0.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "BigFish|Weapon")
	bool bOrbit = false;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Weapon")
	float OrbitAngle = 0.0f;

protected:
	UPROPERTY(VisibleAnywhere, Category = "BigFish|Weapon")
	TObjectPtr<UStaticMeshComponent> BladeMesh;

private:
	void ApplyContact();

	TMap<TWeakObjectPtr<AActor>, double> LastHitTimes;
};
