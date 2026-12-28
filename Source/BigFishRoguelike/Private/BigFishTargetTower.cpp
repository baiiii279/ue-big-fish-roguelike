#include "BigFishTargetTower.h"
#include "HarborPresentation.h"
#include "HarborHUD.h"

#include "BigFishRunLibrary.h"
#include "BigFishWeaponLibrary.h"
#include "Components/ProgressBar.h"
#include "Components/SphereComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Components/TextBlock.h"
#include "Components/WidgetComponent.h"
#include "Blueprint/WidgetTree.h"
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

	TowerHealthBar = CreateDefaultSubobject<UWidgetComponent>(TEXT("TowerHealthBar"));
	TowerHealthBar->SetupAttachment(HitArea);
	TowerHealthBar->SetRelativeLocation(FVector(0.0, 0.0, 170.0));
	TowerHealthBar->SetWidgetSpace(EWidgetSpace::Screen);
	TowerHealthBar->SetDrawSize(FVector2D(260.0, 52.0));
	TowerHealthBar->SetBlendMode(EWidgetBlendMode::Masked);
	TowerHealthBar->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	TowerHealthBar->SetGenerateOverlapEvents(false);

	Tags.Add(FName(TEXT("Tower")));
}

void ABigFishTargetTower::BeginPlay()
{
	Super::BeginPlay();

	if (UStaticMesh* Tower = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Game/Harbor/SM_HarborTower.SM_HarborTower")))
	{
		TInlineComponentArray<UStaticMeshComponent*> OriginalParts(this);
		for (UStaticMeshComponent* Part : OriginalParts)
		{
			Part->SetHiddenInGame(true);
		}
		UStaticMeshComponent* Beacon = NewObject<UStaticMeshComponent>(this, TEXT("HarborBeacon"));
		Beacon->SetupAttachment(RootComponent);
		Beacon->SetStaticMesh(Tower);
		Beacon->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Beacon->SetCanEverAffectNavigation(false);
		Beacon->SetCastShadow(false);
		Beacon->RegisterComponent();
		Beacon->SetWorldScale3D(FVector(.58));
		HarborPresentation::AttachShade(this, 177.0);
		Beacon->SetWorldLocation(FVector(GetActorLocation().X, GetActorLocation().Y, 0.0));
	}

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
	if (TowerHealthBar)
	{
		if (TowerHealthBarClass)
		{
			TowerHealthBar->SetWidgetClass(TowerHealthBarClass);
		}
		TowerHealthBar->InitWidget();
	}
	RefreshTowerHealthBar();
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
	RefreshTowerHealthBar();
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
	RefreshTowerHealthBar();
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

void ABigFishTargetTower::RefreshTowerHealthBar()
{
	if (!TowerHealthBar)
	{
		return;
	}
	if (TowerHealthBarClass && TowerHealthBar->GetWidgetClass() != TowerHealthBarClass)
	{
		TowerHealthBar->SetWidgetClass(TowerHealthBarClass);
		TowerHealthBar->InitWidget();
	}
	UUserWidget* Widget = TowerHealthBar->GetUserWidgetObject();
	const bool bNewWidget = Widget != TowerHealthBarWidget;
	TowerHealthBarWidget = Widget;
	if (!Widget || !Widget->WidgetTree)
	{
		return;
	}
	if (bNewWidget)
	{
		HarborUI::StyleTower(Widget->WidgetTree);
	}
	if (UProgressBar* Bar = Cast<UProgressBar>(Widget->WidgetTree->FindWidget(TEXT("BarHP"))))
	{
		Bar->SetPercent(MaxHealth > 0.0 ? static_cast<float>(FMath::Clamp(Health / MaxHealth, 0.0, 1.0)) : 0.0f);
	}
	if (UTextBlock* Label = Cast<UTextBlock>(Widget->WidgetTree->FindWidget(TEXT("TxtHP"))))
	{
		Label->SetText(FText::FromString(FString::Printf(TEXT("%d/%d"), FMath::RoundToInt(static_cast<float>(Health)), FMath::RoundToInt(static_cast<float>(MaxHealth)))));
	}
}
