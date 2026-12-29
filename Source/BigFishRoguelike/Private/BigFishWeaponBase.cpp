#include "BigFishWeaponBase.h"

#include "BigFishRunLibrary.h"
#include "BigFishWeaponLibrary.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/OverlapResult.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"
#include "UObject/ConstructorHelpers.h"

AWeaponBase::AWeaponBase()
{
	PrimaryActorTick.bCanEverTick = true;

	BladeMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("BladeMesh"));
	SetRootComponent(BladeMesh);
	BladeMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	static ConstructorHelpers::FObjectFinder<UStaticMesh> WhaleTailMesh(TEXT("/Game/Game/Weapons/SM_WhaleTailBlade.SM_WhaleTailBlade"));
	if (WhaleTailMesh.Succeeded())
	{
		BladeMesh->SetStaticMesh(WhaleTailMesh.Object);
	}
	else
	{
		UE_LOG(LogTemp, Error, TEXT("AWeaponBase: whale tail mesh not found"));
	}
}

void AWeaponBase::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	if (UBigFishRunLibrary::IsCombatBlocked(this))
	{
		return;
	}

	AActor* Center = GetOwner();
	if (!bOrbit || !Center)
	{
		return;
	}

	const float CurrentDamage = UBigFishWeaponLibrary::GetOrbitBladeCurrentDamage(this);
	if (CurrentDamage > 0.0f)
	{
		WeaponDamage = CurrentDamage;
	}

	OrbitAngle += OrbitAngularSpeed * DeltaSeconds;
	const float Radians = FMath::DegreesToRadians(SlotAngle + OrbitAngle);
	const FVector Offset(FMath::Cos(Radians) * OrbitRadius, FMath::Sin(Radians) * OrbitRadius, 0.0f);
	const float TangentYaw = FMath::RadiansToDegrees(Radians) + (OrbitAngularSpeed >= 0.0f ? 90.0f : -90.0f);
	SetActorLocationAndRotation(Center->GetActorLocation() + Offset, FRotator(0.0f, TangentYaw, 0.0f), false, nullptr, ETeleportType::TeleportPhysics);

	ApplyContact();
}

void AWeaponBase::ApplyContact()
{
	UWorld* World = GetWorld();
	if (!World || WeaponDamage <= 0.0f || HitInterval <= 0.0f || UBigFishRunLibrary::IsCombatBlocked(this))
	{
		return;
	}

	if (LastHitTimes.Num() > 256)
	{
		for (auto It = LastHitTimes.CreateIterator(); It; ++It)
		{
			if (!It.Key().IsValid())
			{
				It.RemoveCurrent();
			}
		}
	}

	FCollisionObjectQueryParams ObjectParams;
	ObjectParams.AddObjectTypesToQuery(ECC_WorldStatic);
	ObjectParams.AddObjectTypesToQuery(ECC_WorldDynamic);
	ObjectParams.AddObjectTypesToQuery(ECC_Pawn);
	ObjectParams.AddObjectTypesToQuery(ECC_PhysicsBody);

	FCollisionQueryParams QueryParams(TEXT("WeaponContact"), false, this);
	QueryParams.AddIgnoredActor(GetOwner());

	TArray<FOverlapResult> Overlaps;
	const FVector Origin = GetActorLocation();
	if (!World->OverlapMultiByObjectType(Overlaps, Origin, FQuat::Identity, ObjectParams, FCollisionShape::MakeSphere(ContactRadius), QueryParams))
	{
		return;
	}

	const double Now = World->GetTimeSeconds();
	bool bHitAny = false;
	for (const FOverlapResult& Overlap : Overlaps)
	{
		AActor* Target = Overlap.GetActor();
		if (!Target || Target == this)
		{
			continue;
		}

		UFunction* TakeHit = Target->FindFunction(TEXT("TakeHit"));
		if (!TakeHit)
		{
			continue;
		}

		if (const double* LastHitTime = LastHitTimes.Find(Target))
		{
			const float TargetInterval = UBigFishWeaponLibrary::GetBladeTargetHitInterval(this, Target);
			if (Now - *LastHitTime < static_cast<double>(TargetInterval))
			{
				continue;
			}
		}

		if (UBigFishWeaponLibrary::DealBladeDamage(this, Target, WeaponDamage) <= 0.0)
		{
			continue;
		}

		LastHitTimes.Add(Target, Now);
		bHitAny = true;
	}

	if (!bHitAny)
	{
		return;
	}

	if (USoundBase* BladeSound = Cast<USoundBase>(UBigFishRunLibrary::GetPrewarmedCombatAsset(this, TEXT("/Game/Game/Audio/SFX/S_SFX_BladeHit.S_SFX_BladeHit"))))
	{
		UGameplayStatics::PlaySound2D(this, BladeSound, 1.0f, FMath::FRandRange(0.96f, 1.04f));
	}
	UBigFishRunLibrary::LogHitFxOnce(World, TEXT("sound kind=blade"));
}
