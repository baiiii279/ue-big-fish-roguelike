#include "BigFishActorPool.h"

#include "BigFishEnemyProjectile.h"
#include "BigFishRunLibrary.h"
#include "BigFishRunUpgradeState.h"
#include "BigFishWeaponLibrary.h"
#include "Components/SphereComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/ProjectileMovementComponent.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/UnrealType.h"

namespace
{
	constexpr uint8 OpeningKind = 0;
	constexpr uint8 EnemyKind = 1;
	constexpr uint8 GemKind = 2;
	constexpr int32 OpeningCapacity = 48;
	constexpr int32 EnemyCapacity = 128;
	constexpr int32 GemCapacity = 160;

	const TCHAR* OpeningClassPath = TEXT("/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C");
	const TCHAR* EnemyClassPath = TEXT("/Game/Game/Weapons/BP_EnemyProjectile.BP_EnemyProjectile_C");
	const TCHAR* GemClassPath = TEXT("/Game/Game/Pickups/BP_XPGem.BP_XPGem_C");

	const UObject* FindGameConfigCDO(UWorld* World)
	{
		const AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
		if (!GameMode)
		{
			return nullptr;
		}
		const FObjectPropertyBase* ConfigClassProperty = FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("GameConfigClass"));
		const UClass* ConfigClass = ConfigClassProperty ? Cast<UClass>(ConfigClassProperty->GetObjectPropertyValue_InContainer(GameMode)) : nullptr;
		return ConfigClass ? ConfigClass->GetDefaultObject() : nullptr;
	}

	FVector ReadVectorField(const FStructProperty* Property, const UObject* Object, const FVector& Fallback)
	{
		if (!Property || !Object || Property->Struct != TBaseStructure<FVector>::Get())
		{
			return Fallback;
		}
		return *Property->ContainerPtrToValuePtr<FVector>(Object);
	}

	void WriteVectorField(const FStructProperty* Property, UObject* Object, const FVector& Value)
	{
		if (Property && Object && Property->Struct == TBaseStructure<FVector>::Get())
		{
			*Property->ContainerPtrToValuePtr<FVector>(Object) = Value;
		}
	}
}

void FBigFishNumberField::Resolve(UClass* Class, const TCHAR* Name)
{
	Double = Class ? FindFProperty<FDoubleProperty>(Class, Name) : nullptr;
	Float = Double || !Class ? nullptr : FindFProperty<FFloatProperty>(Class, Name);
}

double FBigFishNumberField::Get(const UObject* Object) const
{
	if (!Object)
	{
		return 0.0;
	}
	if (Double)
	{
		return Double->GetPropertyValue_InContainer(Object);
	}
	if (Float)
	{
		return static_cast<double>(Float->GetPropertyValue_InContainer(Object));
	}
	return 0.0;
}

void FBigFishNumberField::Set(UObject* Object, double Value) const
{
	if (!Object)
	{
		return;
	}
	if (Double)
	{
		Double->SetPropertyValue_InContainer(Object, Value);
	}
	else if (Float)
	{
		Float->SetPropertyValue_InContainer(Object, static_cast<float>(Value));
	}
}

void FBigFishIntField::Resolve(UClass* Class, const TCHAR* Name)
{
	Int = Class ? FindFProperty<FIntProperty>(Class, Name) : nullptr;
	Double = Int || !Class ? nullptr : FindFProperty<FDoubleProperty>(Class, Name);
	Float = Int || Double || !Class ? nullptr : FindFProperty<FFloatProperty>(Class, Name);
}

int32 FBigFishIntField::Get(const UObject* Object) const
{
	if (!Object)
	{
		return 0;
	}
	if (Int)
	{
		return Int->GetPropertyValue_InContainer(Object);
	}
	if (Double)
	{
		return FMath::RoundToInt(Double->GetPropertyValue_InContainer(Object));
	}
	if (Float)
	{
		return FMath::RoundToInt(Float->GetPropertyValue_InContainer(Object));
	}
	return 0;
}

void FBigFishIntField::Set(UObject* Object, int32 Value) const
{
	if (!Object)
	{
		return;
	}
	if (Int)
	{
		Int->SetPropertyValue_InContainer(Object, Value);
	}
	else if (Double)
	{
		Double->SetPropertyValue_InContainer(Object, static_cast<double>(Value));
	}
	else if (Float)
	{
		Float->SetPropertyValue_InContainer(Object, static_cast<float>(Value));
	}
}

void UBigFishActorPoolSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
}

void UBigFishActorPoolSubsystem::Deinitialize()
{
	ResetPools();
	CachedGameModeClass.Reset();
	RunActiveProperty = nullptr;
	RunEndedProperty = nullptr;
	ConfigCDO.Reset();
	OpeningProjectileRange = FBigFishNumberField();
	EnemyXP = FBigFishIntField();
	Fields = FBigFishPoolFields();
	ResetCount = 0;
	Super::Deinitialize();
}

bool UBigFishActorPoolSubsystem::IsTickable() const
{
	const UWorld* World = GetWorld();
	return World && World->IsGameWorld();
}

TStatId UBigFishActorPoolSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UBigFishActorPoolSubsystem, STATGROUP_Tickables);
}

void UBigFishActorPoolSubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	UWorld* World = GetWorld();
	if (!World || !World->IsGameWorld())
	{
		return;
	}
	AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	if (!GameMode)
	{
		return;
	}
	UClass* GameModeClass = GameMode->GetClass();
	if (CachedGameModeClass.Get() != GameModeClass)
	{
		CachedGameModeClass = GameModeClass;
		RunActiveProperty = FindFProperty<FBoolProperty>(GameModeClass, TEXT("bRunActive"));
		RunEndedProperty = FindFProperty<FBoolProperty>(GameModeClass, TEXT("bRunEnded"));
	}
	const bool bActive = RunActiveProperty && RunActiveProperty->GetPropertyValue_InContainer(GameMode);
	const bool bEnded = RunEndedProperty && RunEndedProperty->GetPropertyValue_InContainer(GameMode);
	if (bWasRunActive && (!bActive || bEnded))
	{
		ReleaseAllActive();
		++ResetCount;
	}
	bWasRunActive = bActive && !bEnded;
}

FBigFishActorPoolBucket* UBigFishActorPoolSubsystem::FindBucket(const UClass* ActorClass)
{
	return ActorClass ? Buckets.Find(const_cast<UClass*>(ActorClass)) : nullptr;
}

const FBigFishActorPoolBucket* UBigFishActorPoolSubsystem::FindBucket(const UClass* ActorClass) const
{
	return ActorClass ? Buckets.Find(const_cast<UClass*>(ActorClass)) : nullptr;
}

FBigFishActorPoolBucket& UBigFishActorPoolSubsystem::GetOrCreateBucket(UClass* ActorClass, uint8 Kind)
{
	if (FBigFishActorPoolBucket* Existing = FindBucket(ActorClass))
	{
		return *Existing;
	}
	FBigFishActorPoolBucket& Bucket = Buckets.Add(ActorClass, FBigFishActorPoolBucket());
	Bucket.Kind = Kind;
	return Bucket;
}

uint8 UBigFishActorPoolSubsystem::KindOf(const UClass* ActorClass) const
{
	const FBigFishActorPoolBucket* Bucket = FindBucket(ActorClass);
	return Bucket ? Bucket->Kind : 255;
}

bool UBigFishActorPoolSubsystem::IsPooledActor(const AActor* Actor) const
{
	return Actor && ActorKinds.Contains(const_cast<AActor*>(Actor));
}

bool UBigFishActorPoolSubsystem::IsActiveActor(const AActor* Actor) const
{
	if (!Actor)
	{
		return false;
	}
	const uint8* Kind = ActorKinds.Find(const_cast<AActor*>(Actor));
	if (!Kind)
	{
		return false;
	}
	const FBigFishActorPoolBucket* Bucket = FindBucket(Actor->GetClass());
	return Bucket && Bucket->Active.Contains(const_cast<AActor*>(Actor));
}

void UBigFishActorPoolSubsystem::ResolveFields(UClass* OpeningClass, UClass* EnemyClass, UClass* GemClass)
{
	Fields = FBigFishPoolFields();
	if (OpeningClass)
	{
		Fields.Damage.Resolve(OpeningClass, TEXT("Damage"));
		Fields.LaunchSpeed.Resolve(OpeningClass, TEXT("LaunchSpeed"));
		Fields.PausedLeftLife.Resolve(OpeningClass, TEXT("PausedLeftLife"));
		Fields.MaxRange.Resolve(OpeningClass, TEXT("MaxRange"));
		Fields.bHitDone = FindFProperty<FBoolProperty>(OpeningClass, TEXT("bHitDone"));
		Fields.bCanSplit = FindFProperty<FBoolProperty>(OpeningClass, TEXT("bCanSplit"));
		Fields.StartLocation = FindFProperty<FStructProperty>(OpeningClass, TEXT("StartLocation"));
	}
	if (GemClass)
	{
		Fields.bPicked = FindFProperty<FBoolProperty>(GemClass, TEXT("bPicked"));
		Fields.AnimTime.Resolve(GemClass, TEXT("AnimTime"));
		Fields.AnimGlow.Resolve(GemClass, TEXT("AnimGlow"));
		Fields.StartScale = FindFProperty<FStructProperty>(GemClass, TEXT("StartScale"));
		Fields.XPAmount.Resolve(GemClass, TEXT("XPAmount"));
	}
	Fields.bResolved = true;
}

void UBigFishActorPoolSubsystem::RefreshConfig()
{
	UWorld* World = GetWorld();
	const UObject* CDO = FindGameConfigCDO(World);
	ConfigCDO = const_cast<UObject*>(CDO);
	OpeningProjectileRange = FBigFishNumberField();
	EnemyXP = FBigFishIntField();
	if (CDO)
	{
		OpeningProjectileRange.Resolve(CDO->GetClass(), TEXT("OpeningProjectileRange"));
		EnemyXP.Resolve(CDO->GetClass(), TEXT("EnemyXP"));
	}
}

bool UBigFishActorPoolSubsystem::EnsurePrewarmed()
{
	if (bPrewarmed)
	{
		return true;
	}
	UWorld* World = GetWorld();
	if (!World || !World->IsGameWorld())
	{
		return false;
	}
	UClass* OpeningClass = Cast<UClass>(UBigFishRunLibrary::GetPrewarmedCombatAsset(World, OpeningClassPath));
	UClass* EnemyClass = Cast<UClass>(UBigFishRunLibrary::GetPrewarmedCombatAsset(World, EnemyClassPath));
	UClass* GemClass = Cast<UClass>(UBigFishRunLibrary::GetPrewarmedCombatAsset(World, GemClassPath));
	if (!OpeningClass || !EnemyClass || !GemClass)
	{
		return false;
	}
	ResolveFields(OpeningClass, EnemyClass, GemClass);
	RefreshConfig();
	Buckets.Reset();
	ActorKinds.Reset();
	OverflowActors.Reset();
	StrongActors.Reset();
	CreateBucket(OpeningClass, OpeningKind, OpeningCapacity);
	CreateBucket(EnemyClass, EnemyKind, EnemyCapacity);
	CreateBucket(GemClass, GemKind, GemCapacity);
	bPrewarmed = true;
	UBigFishRunLibrary::EnforceProjectileBounds(World, 0.0);
	UE_LOG(LogTemp, Display, TEXT("COMBAT_POOL prewarmed opening=%d enemy=%d xp=%d"),
		FindBucket(OpeningClass) ? FindBucket(OpeningClass)->Created : 0,
		FindBucket(EnemyClass) ? FindBucket(EnemyClass)->Created : 0,
		FindBucket(GemClass) ? FindBucket(GemClass)->Created : 0);
	return true;
}

void UBigFishActorPoolSubsystem::ResetPools()
{
	StrongActors.Reset();
	Buckets.Reset();
	ActorKinds.Reset();
	OverflowActors.Reset();
	bPrewarmed = false;
	bWasRunActive = false;
}

void UBigFishActorPoolSubsystem::CreateBucket(UClass* ActorClass, uint8 Kind, int32 Capacity)
{
	UWorld* World = GetWorld();
	if (!World || !ActorClass)
	{
		return;
	}
	FBigFishActorPoolBucket& Bucket = GetOrCreateBucket(ActorClass, Kind);
	Bucket.Capacity = Capacity;
	Bucket.Created = 0;
	Bucket.Idle.Reset();
	Bucket.Active.Reset();
	for (int32 Index = 0; Index < Capacity; ++Index)
	{
		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		AActor* Actor = World->SpawnActor<AActor>(ActorClass, FVector(0.0, 0.0, -50000.0), FRotator::ZeroRotator, Params);
		if (!Actor)
		{
			break;
		}
		StrongActors.Add(Actor);
		ActorKinds.Add(Actor, Kind);
		DeactivatePooledActor(Actor, Kind);
		Actor->SetActorLocation(FVector::ZeroVector, false, nullptr, ETeleportType::TeleportPhysics);
		Bucket.Idle.Add(Actor);
		++Bucket.Created;
	}
}

void UBigFishActorPoolSubsystem::DeactivatePooledActor(AActor* Actor, uint8 Kind)
{
	if (!Actor)
	{
		return;
	}
	if (Kind == OpeningKind)
	{
		if (Fields.bHitDone)
		{
			Fields.bHitDone->SetPropertyValue_InContainer(Actor, true);
		}
		Fields.PausedLeftLife.Set(Actor, 0.0);
		if (UProjectileMovementComponent* Movement = Actor->FindComponentByClass<UProjectileMovementComponent>())
		{
			Movement->StopMovementImmediately();
			Movement->SetComponentTickEnabled(false);
			Movement->Velocity = FVector::ZeroVector;
		}
		if (USphereComponent* Sphere = Actor->FindComponentByClass<USphereComponent>())
		{
			Sphere->SetGenerateOverlapEvents(false);
			Sphere->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		}
	}
	else if (Kind == EnemyKind)
	{
		if (ABigFishEnemyProjectile* Projectile = Cast<ABigFishEnemyProjectile>(Actor))
		{
			Projectile->DeactivateForPool();
		}
	}
	else if (Kind == GemKind)
	{
		UWorld* World = GetWorld();
		if (UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr)
		{
			State->ForgetTrackedXPOrb(Actor);
		}
		if (Fields.bPicked)
		{
			Fields.bPicked->SetPropertyValue_InContainer(Actor, true);
		}
		Fields.AnimTime.Set(Actor, 0.0);
		Fields.AnimGlow.Set(Actor, 0.0);
		if (UStaticMeshComponent* Mesh = Actor->FindComponentByClass<UStaticMeshComponent>())
		{
			Mesh->SetRelativeScale3D(ReadVectorField(Fields.StartScale, Actor, FVector::OneVector));
			Mesh->SetCustomPrimitiveDataFloat(0, 1.0f);
		}
	}
	Actor->SetLifeSpan(0.0f);
	Actor->SetActorHiddenInGame(true);
	Actor->SetActorTickEnabled(false);
}

void UBigFishActorPoolSubsystem::ResetOpeningProjectile(AActor* Actor, const FTransform& SpawnTransform, double Damage, double LaunchSpeed, bool bCanSplit)
{
	Actor->SetActorHiddenInGame(false);
	Actor->SetActorTickEnabled(true);
	Actor->SetLifeSpan(0.0f);
	if (Fields.bHitDone)
	{
		Fields.bHitDone->SetPropertyValue_InContainer(Actor, false);
	}
	if (Fields.bCanSplit)
	{
		Fields.bCanSplit->SetPropertyValue_InContainer(Actor, bCanSplit);
	}
	Fields.PausedLeftLife.Set(Actor, 0.0);
	Fields.Damage.Set(Actor, Damage);
	Fields.LaunchSpeed.Set(Actor, LaunchSpeed);
	Actor->SetActorTransform(SpawnTransform, false, nullptr, ETeleportType::TeleportPhysics);
	WriteVectorField(Fields.StartLocation, Actor, SpawnTransform.GetLocation());
	if (!OpeningProjectileRange.IsValid() || !ConfigCDO.IsValid())
	{
		RefreshConfig();
	}
	Fields.MaxRange.Set(Actor, OpeningProjectileRange.IsValid() ? OpeningProjectileRange.Get(ConfigCDO.Get()) : 0.0);
	if (USphereComponent* Sphere = Actor->FindComponentByClass<USphereComponent>())
	{
		Sphere->SetGenerateOverlapEvents(true);
		Sphere->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
		Sphere->SetCollisionResponseToAllChannels(ECR_Overlap);
		Sphere->SetSphereRadius(40.0f, true);
	}
	if (UProjectileMovementComponent* Movement = Actor->FindComponentByClass<UProjectileMovementComponent>())
	{
		Movement->SetComponentTickEnabled(true);
		Movement->SetVelocityInLocalSpace(FVector(LaunchSpeed, 0.0, 0.0));
	}
	UBigFishWeaponLibrary::ApplyRunProjectileSpeed(Actor, Actor);
}

void UBigFishActorPoolSubsystem::ResetXPGem(AActor* Actor, const FTransform& SpawnTransform)
{
	Actor->SetActorHiddenInGame(false);
	Actor->SetActorTickEnabled(true);
	Actor->SetActorTransform(SpawnTransform, false, nullptr, ETeleportType::TeleportPhysics);
	if (Fields.bPicked)
	{
		Fields.bPicked->SetPropertyValue_InContainer(Actor, false);
	}
	Fields.AnimTime.Set(Actor, 0.0);
	Fields.AnimGlow.Set(Actor, 0.0);
	if (!EnemyXP.IsValid() || !ConfigCDO.IsValid())
	{
		RefreshConfig();
	}
	if (EnemyXP.IsValid() && ConfigCDO.IsValid())
	{
		Fields.XPAmount.Set(Actor, EnemyXP.Get(ConfigCDO.Get()));
	}
	if (UStaticMeshComponent* Mesh = Actor->FindComponentByClass<UStaticMeshComponent>())
	{
		Mesh->SetRelativeScale3D(ReadVectorField(Fields.StartScale, Actor, FVector::OneVector));
		Mesh->SetCustomPrimitiveDataFloat(0, 1.0f);
	}
}

void UBigFishActorPoolSubsystem::ResetEnemyProjectile(AActor* Actor, const FVector& Location, const FRotator& Rotation)
{
	Actor->SetActorHiddenInGame(false);
	Actor->SetActorTickEnabled(true);
	Actor->SetActorLocationAndRotation(Location, Rotation, false, nullptr, ETeleportType::TeleportPhysics);
	if (ABigFishEnemyProjectile* Projectile = Cast<ABigFishEnemyProjectile>(Actor))
	{
		Projectile->ResetForPool();
	}
}

AActor* UBigFishActorPoolSubsystem::SpawnOpeningProjectile(UClass* ProjectileClass, const FTransform& SpawnTransform, double Damage, double LaunchSpeed, bool bCanSplit)
{
	UWorld* World = GetWorld();
	if (!World || !ProjectileClass)
	{
		return nullptr;
	}
	AActor* Actor = World->SpawnActorDeferred<AActor>(ProjectileClass, SpawnTransform, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	if (!Actor)
	{
		return nullptr;
	}
	Fields.Damage.Set(Actor, Damage);
	Fields.LaunchSpeed.Set(Actor, LaunchSpeed);
	if (Fields.bCanSplit)
	{
		Fields.bCanSplit->SetPropertyValue_InContainer(Actor, bCanSplit);
	}
	UGameplayStatics::FinishSpawningActor(Actor, SpawnTransform);
	return Actor;
}

AActor* UBigFishActorPoolSubsystem::SpawnXPGem(UClass* GemClass, const FTransform& SpawnTransform)
{
	UWorld* World = GetWorld();
	if (!World || !GemClass)
	{
		return nullptr;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	return World->SpawnActor<AActor>(GemClass, SpawnTransform, Params);
}

AActor* UBigFishActorPoolSubsystem::SpawnEnemyProjectile(UClass* ProjectileClass, const FVector& Location, const FRotator& Rotation)
{
	UWorld* World = GetWorld();
	if (!World || !ProjectileClass)
	{
		return nullptr;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	return World->SpawnActor<AActor>(ProjectileClass, Location, Rotation, Params);
}

void UBigFishActorPoolSubsystem::TrackOverflow(AActor* Actor, UClass* ActorClass)
{
	if (Actor && ActorClass)
	{
		OverflowActors.Add(Actor, ActorClass);
		if (FBigFishActorPoolBucket* Bucket = FindBucket(ActorClass))
		{
			Bucket->Active.Add(Actor);
		}
	}
}

void UBigFishActorPoolSubsystem::ReleaseOverflow(AActor* Actor)
{
	UClass** ActorClass = OverflowActors.Find(Actor);
	if (ActorClass && *ActorClass)
	{
		if (FBigFishActorPoolBucket* Bucket = FindBucket(*ActorClass))
		{
			Bucket->Active.Remove(Actor);
			++Bucket->OverflowDestroyed;
		}
	}
	OverflowActors.Remove(Actor);
	if (IsValid(Actor))
	{
		Actor->Destroy();
	}
}

AActor* UBigFishActorPoolSubsystem::AcquireOpeningProjectile(TSubclassOf<AActor> ProjectileClass, const FTransform& SpawnTransform, double Damage, double LaunchSpeed, bool bCanSplit)
{
	UClass* Class = ProjectileClass.Get();
	if (!Class)
	{
		return nullptr;
	}
	if (FBigFishActorPoolBucket* Bucket = FindBucket(Class))
	{
		++Bucket->Acquires;
		for (int32 Index = Bucket->Idle.Num() - 1; Index >= 0; --Index)
		{
			AActor* Actor = Bucket->Idle[Index];
			Bucket->Idle.RemoveAtSwap(Index);
			if (!IsValid(Actor))
			{
				continue;
			}
			Bucket->Active.Add(Actor);
			++Bucket->Reuses;
			ResetOpeningProjectile(Actor, SpawnTransform, Damage, LaunchSpeed, bCanSplit);
			return Actor;
		}
		++Bucket->Exhausted;
		AActor* Actor = SpawnOpeningProjectile(Class, SpawnTransform, Damage, LaunchSpeed, bCanSplit);
		if (Actor)
		{
			++Bucket->OverflowCreated;
			TrackOverflow(Actor, Class);
		}
		return Actor;
	}
	return SpawnOpeningProjectile(Class, SpawnTransform, Damage, LaunchSpeed, bCanSplit);
}

AActor* UBigFishActorPoolSubsystem::AcquireXPGem(TSubclassOf<AActor> GemClass, const FTransform& SpawnTransform)
{
	UClass* Class = GemClass.Get();
	if (!Class)
	{
		return nullptr;
	}
	if (FBigFishActorPoolBucket* Bucket = FindBucket(Class))
	{
		++Bucket->Acquires;
		for (int32 Index = Bucket->Idle.Num() - 1; Index >= 0; --Index)
		{
			AActor* Actor = Bucket->Idle[Index];
			Bucket->Idle.RemoveAtSwap(Index);
			if (!IsValid(Actor))
			{
				continue;
			}
			Bucket->Active.Add(Actor);
			++Bucket->Reuses;
			ResetXPGem(Actor, SpawnTransform);
			return Actor;
		}
		++Bucket->Exhausted;
		AActor* Actor = SpawnXPGem(Class, SpawnTransform);
		if (Actor)
		{
			++Bucket->OverflowCreated;
			TrackOverflow(Actor, Class);
		}
		return Actor;
	}
	return SpawnXPGem(Class, SpawnTransform);
}

AActor* UBigFishActorPoolSubsystem::AcquireEnemyProjectile(TSubclassOf<AActor> ProjectileClass, const FVector& Location, const FRotator& Rotation)
{
	UClass* Class = ProjectileClass.Get();
	if (!Class)
	{
		return nullptr;
	}
	if (FBigFishActorPoolBucket* Bucket = FindBucket(Class))
	{
		++Bucket->Acquires;
		for (int32 Index = Bucket->Idle.Num() - 1; Index >= 0; --Index)
		{
			AActor* Actor = Bucket->Idle[Index];
			Bucket->Idle.RemoveAtSwap(Index);
			if (!IsValid(Actor))
			{
				continue;
			}
			Bucket->Active.Add(Actor);
			++Bucket->Reuses;
			ResetEnemyProjectile(Actor, Location, Rotation);
			return Actor;
		}
		++Bucket->Exhausted;
		AActor* Actor = SpawnEnemyProjectile(Class, Location, Rotation);
		if (Actor)
		{
			++Bucket->OverflowCreated;
			TrackOverflow(Actor, Class);
		}
		return Actor;
	}
	return SpawnEnemyProjectile(Class, Location, Rotation);
}

bool UBigFishActorPoolSubsystem::ReleaseOpeningProjectile(AActor* Projectile)
{
	if (!Projectile)
	{
		return false;
	}
	uint8* Kind = ActorKinds.Find(Projectile);
	if (!Kind)
	{
		if (OverflowActors.Contains(Projectile))
		{
			ReleaseOverflow(Projectile);
			return true;
		}
		return false;
	}
	if (*Kind != OpeningKind)
	{
		return false;
	}
	FBigFishActorPoolBucket* Bucket = FindBucket(Projectile->GetClass());
	if (!Bucket)
	{
		return false;
	}
	if (!Bucket->Active.Remove(Projectile))
	{
		return true;
	}
	++Bucket->Released;
	DeactivatePooledActor(Projectile, OpeningKind);
	Projectile->SetActorLocation(FVector::ZeroVector, false, nullptr, ETeleportType::TeleportPhysics);
	Bucket->Idle.Add(Projectile);
	return true;
}

bool UBigFishActorPoolSubsystem::ReleaseXPGem(AActor* Gem)
{
	if (!Gem)
	{
		return false;
	}
	uint8* Kind = ActorKinds.Find(Gem);
	if (!Kind)
	{
		if (OverflowActors.Contains(Gem))
		{
			ReleaseOverflow(Gem);
			return true;
		}
		return false;
	}
	if (*Kind != GemKind)
	{
		return false;
	}
	FBigFishActorPoolBucket* Bucket = FindBucket(Gem->GetClass());
	if (!Bucket)
	{
		return false;
	}
	if (!Bucket->Active.Remove(Gem))
	{
		return true;
	}
	++Bucket->Released;
	DeactivatePooledActor(Gem, GemKind);
	Gem->SetActorLocation(FVector::ZeroVector, false, nullptr, ETeleportType::TeleportPhysics);
	Bucket->Idle.Add(Gem);
	return true;
}

bool UBigFishActorPoolSubsystem::ReleaseEnemyProjectile(AActor* Projectile)
{
	if (!Projectile)
	{
		return false;
	}
	uint8* Kind = ActorKinds.Find(Projectile);
	if (!Kind)
	{
		if (OverflowActors.Contains(Projectile))
		{
			ReleaseOverflow(Projectile);
			return true;
		}
		return false;
	}
	if (*Kind != EnemyKind)
	{
		return false;
	}
	FBigFishActorPoolBucket* Bucket = FindBucket(Projectile->GetClass());
	if (!Bucket)
	{
		return false;
	}
	if (!Bucket->Active.Remove(Projectile))
	{
		return true;
	}
	++Bucket->Released;
	DeactivatePooledActor(Projectile, EnemyKind);
	Projectile->SetActorLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator, false, nullptr, ETeleportType::TeleportPhysics);
	Bucket->Idle.Add(Projectile);
	return true;
}

void UBigFishActorPoolSubsystem::ReleaseAllActive()
{
	TArray<AActor*> ToRelease;
	for (auto& Entry : Buckets)
	{
		for (const TWeakObjectPtr<AActor>& WeakActor : Entry.Value.Active)
		{
			if (AActor* Actor = WeakActor.Get())
			{
				ToRelease.Add(Actor);
			}
		}
	}
	for (AActor* Actor : ToRelease)
	{
		if (!IsValid(Actor))
		{
			continue;
		}
		const uint8* Kind = ActorKinds.Find(Actor);
		if (!Kind)
		{
			if (OverflowActors.Contains(Actor))
			{
				ReleaseOverflow(Actor);
			}
			continue;
		}
		if (*Kind == OpeningKind)
		{
			ReleaseOpeningProjectile(Actor);
		}
		else if (*Kind == EnemyKind)
		{
			ReleaseEnemyProjectile(Actor);
		}
		else if (*Kind == GemKind)
		{
			ReleaseXPGem(Actor);
		}
	}
	for (auto& Entry : Buckets)
	{
		Entry.Value.Active.Reset();
	}
	UWorld* World = GetWorld();
	if (UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr)
	{
		State->ClearTrackedXPOrbs();
	}
}

FString UBigFishActorPoolSubsystem::GetReport() const
{
	TArray<FString> Entries;
	for (const auto& Entry : Buckets)
	{
		const UClass* Class = Entry.Key;
		const FBigFishActorPoolBucket& Bucket = Entry.Value;
		if (!Class)
		{
			continue;
		}
		Entries.Add(FString::Printf(
			TEXT("\"%s\":{\"class\":\"%s\",\"capacity\":%d,\"created\":%d,\"idle\":%d,\"active\":%d,\"acquires\":%d,\"reuses\":%d,\"exhausted\":%d,\"released\":%d,\"overflow_created\":%d,\"overflow_destroyed\":%d}"),
			*Class->GetName(), *Class->GetName(), Bucket.Capacity, Bucket.Created, Bucket.Idle.Num(), Bucket.Active.Num(),
			Bucket.Acquires, Bucket.Reuses, Bucket.Exhausted, Bucket.Released, Bucket.OverflowCreated, Bucket.OverflowDestroyed));
	}
	Entries.Sort();
	const FString Pools = FString::Join(Entries, TEXT(","));
	const UWorld* World = GetWorld();
	const FString WorldPath = World ? World->GetPathName() : FString();
	const uint32 WorldId = World ? World->GetUniqueID() : 0;
	return FString::Printf(
		TEXT("{\"world\":\"%s\",\"world_id\":%u,\"prewarmed\":%s,\"reset_count\":%d,\"pools\":{%s}}"),
		*WorldPath, WorldId, bPrewarmed ? TEXT("true") : TEXT("false"), ResetCount, *Pools);
}
