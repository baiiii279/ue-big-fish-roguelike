#include "BigFishTargetTower.h"

#include "BigFishRunLibrary.h"
#include "BigFishWeaponLibrary.h"
#include "Components/SphereComponent.h"
#include "Engine/World.h"
#include "GameFramework/GameModeBase.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/UnrealType.h"

namespace
{
	const UObject* ReadTowerConfig(const UObject* Context)
	{
		UWorld* World = Context ? Context->GetWorld() : nullptr;
		AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
		const FObjectPropertyBase* ConfigClassProperty = GameMode ? FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("GameConfigClass")) : nullptr;
		const UClass* ConfigClass = ConfigClassProperty ? Cast<UClass>(ConfigClassProperty->GetObjectPropertyValue_InContainer(GameMode)) : nullptr;
		return ConfigClass ? ConfigClass->GetDefaultObject() : nullptr;
	}

	bool ReadTowerDouble(const UObject* Object, const TCHAR* Field, double& OutValue)
	{
		if (!Object)
		{
			return false;
		}

		if (const FDoubleProperty* DoubleProperty = FindFProperty<FDoubleProperty>(Object->GetClass(), Field))
		{
			OutValue = DoubleProperty->GetPropertyValue_InContainer(Object);
			return true;
		}

		if (const FFloatProperty* FloatProperty = FindFProperty<FFloatProperty>(Object->GetClass(), Field))
		{
			OutValue = static_cast<double>(FloatProperty->GetPropertyValue_InContainer(Object));
			return true;
		}

		return false;
	}
}

ABigFishTargetTower::ABigFishTargetTower()
{
	PrimaryActorTick.bCanEverTick = false;

	HitArea = CreateDefaultSubobject<USphereComponent>(TEXT("HitArea"));
	SetRootComponent(HitArea);
	HitArea->InitSphereRadius(1.0f);
	HitArea->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
	HitArea->SetCollisionObjectType(ECC_WorldDynamic);
	HitArea->SetCollisionResponseToAllChannels(ECR_Overlap);
	HitArea->SetGenerateOverlapEvents(true);
	HitArea->SetCanEverAffectNavigation(false);
	HitArea->SetHiddenInGame(true);

	Tags.Add(FName(TEXT("Tower")));
}

void ABigFishTargetTower::BeginPlay()
{
	Super::BeginPlay();

	if (MaxHealth <= 0.0)
	{
		double ConfigHealth = 0.0;
		double ConfigRadius = 0.0;
		const UObject* ConfigCDO = ReadTowerConfig(this);
		if (ReadConfiguredMaxHealth(ConfigCDO, TowerIndex, ConfigHealth)
			&& ReadTowerDouble(ConfigCDO, TEXT("TowerHitRadius"), ConfigRadius)
			&& ConfigRadius > 0.0)
		{
			InitializeTower(ConfigHealth, static_cast<float>(ConfigRadius));
		}
	}
}

bool ABigFishTargetTower::ReadConfiguredMaxHealth(const UObject* ConfigCDO, int32 InTowerIndex, double& OutHealth)
{
	if (!ConfigCDO || InTowerIndex < 0)
	{
		return false;
	}

	const FString Field = FString::Printf(TEXT("TowerMaxHealth%d"), InTowerIndex + 1);
	return ReadTowerDouble(ConfigCDO, *Field, OutHealth) && OutHealth > 0.0;
}

void ABigFishTargetTower::InitializeTower(double InMaxHealth, float InHitRadius)
{
	if (bDefeated || MaxHealth > 0.0 || Health > 0.0)
	{
		return;
	}

	MaxHealth = FMath::Max(0.0, InMaxHealth);
	Health = MaxHealth;
	HitRadius = FMath::Max(0.0f, InHitRadius);
	if (HitArea)
	{
		HitArea->SetSphereRadius(HitRadius, true);
		HitArea->SetCollisionEnabled(MaxHealth > 0.0 && HitRadius > 0.0f ? ECollisionEnabled::QueryOnly : ECollisionEnabled::NoCollision);
	}
}

void ABigFishTargetTower::TakeHit(double Damage)
{
	if (UBigFishRunLibrary::IsCombatBlocked(this))
	{
		return;
	}

	if (bDefeated || Damage <= 0.0 || MaxHealth <= 0.0 || Health <= 0.0)
	{
		return;
	}

	UWorld* World = GetWorld();
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	const UObject* ConfigCDO = ReadTowerConfig(this);
	double Elapsed = 0.0;
	double FinalBossSpawnTime = 0.0;
	if (!GameMode || !ConfigCDO
		|| !ReadTowerDouble(GameMode, TEXT("Elapsed"), Elapsed)
		|| !ReadTowerDouble(ConfigCDO, TEXT("FinalBossSpawnTime"), FinalBossSpawnTime)
		|| Elapsed >= FinalBossSpawnTime)
	{
		return;
	}

	Health = FMath::Max(0.0, Health - Damage);
	UBigFishRunLibrary::PlayEnemyHitSound(this);
	if (Health > 0.0)
	{
		return;
	}

	bDefeated = true;
	if (HitArea)
	{
		HitArea->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		HitArea->SetGenerateOverlapEvents(false);
	}
	UBigFishWeaponLibrary::NotifyTowerDefeated(World, this);
	Destroy();
}

void ABigFishTargetTower::ClearWithoutReward()
{
	if (bDefeated)
	{
		return;
	}

	bDefeated = true;
	if (HitArea)
	{
		HitArea->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		HitArea->SetGenerateOverlapEvents(false);
	}
	Destroy();
}
