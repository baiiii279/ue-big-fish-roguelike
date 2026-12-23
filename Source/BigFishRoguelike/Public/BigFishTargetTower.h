#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "GameFramework/Actor.h"
#include "BigFishTargetTower.generated.h"

class UProgressBar;
class USphereComponent;
class UTextBlock;
class UWidgetComponent;

UCLASS()
class BIGFISHROGUELIKE_API ABigFishTargetTower : public AActor
{
	GENERATED_BODY()

public:
	ABigFishTargetTower();

	virtual void BeginPlay() override;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Tower")
	TObjectPtr<USphereComponent> HitArea;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "BigFish|Tower")
	TObjectPtr<UWidgetComponent> TowerHealthBar;

	UPROPERTY(EditDefaultsOnly, BlueprintReadWrite, Category = "BigFish|Tower")
	TSubclassOf<UUserWidget> TowerHealthBarClass;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	TObjectPtr<UUserWidget> TowerHealthBarWidget;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	double MaxHealth = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	double Health = 0.0;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	bool bDefeated = false;

	UPROPERTY(BlueprintReadOnly, Category = "BigFish|Tower")
	float HitRadius = 0.0f;

	UPROPERTY(BlueprintReadWrite, Category = "BigFish|Tower")
	int32 TowerIndex = 0;

	UFUNCTION(BlueprintCallable, Category = "BigFish|Tower")
	void InitializeTower(double InMaxHealth, float InHitRadius);

	static bool ReadConfiguredMaxHealth(const UObject* ConfigCDO, int32 InTowerIndex, double& OutHealth);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Tower")
	void TakeHit(double Damage);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Tower")
	void ClearWithoutReward();

	UFUNCTION(BlueprintCallable, Category = "BigFish|Tower")
	void RefreshTowerHealthBar();
};
