#include "BigFishActorPool.h"

#include "BigFishEnemyProjectile.h"
#include "BigFishGptSkillWarning.h"
#include "BigFishRunLibrary.h"
#include "BigFishRunUpgradeState.h"
#include "BigFishWeaponLibrary.h"
#include "Components/SphereComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/ProjectileMovementComponent.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/StructOnScope.h"
#include "UObject/UnrealType.h"

namespace
{
	constexpr uint8 OpeningKind = 0;
	constexpr uint8 EnemyKind = 1;
	constexpr uint8 GemKind = 2;
	constexpr uint8 WarningKind = 3;
	constexpr uint8 DamageTextKind = 4;
	constexpr int32 OpeningCapacity = 48;
	constexpr int32 EnemyCapacity = 128;
	constexpr int32 GemCapacity = 160;
	constexpr int32 WarningCapacity = 64;
	constexpr int32 DamageTextCapacity = 64;

	const TCHAR* OpeningClassPath = TEXT("/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C");
	const TCHAR* EnemyClassPath = TEXT("/Game/Game/Weapons/BP_EnemyProjectile.BP_EnemyProjectile_C");
	const TCHAR* GemClassPath = TEXT("/Game/Game/Pickups/BP_XPGem.BP_XPGem_C");
	const TCHAR* WarningClassPath = TEXT("/Game/Game/Enemies/BP_GptSkillWarning.BP_GptSkillWarning_C");
	const TCHAR* DamageTextClassPath = TEXT("/Game/Game/UI/BP_DamageText.BP_DamageText_C");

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
	DamageTextLife = FBigFishNumberField();
	DamageTextConfigLife = FBigFishNumberField();
	DamageTextClass = nullptr;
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
		ClearPending();
		TimedReleases.Reset();
		ReleaseAllActive();
		++ResetCount;
	}
	bWasRunActive = bActive && !bEnded;
	bBudgetEnabled = bWasRunActive;
	if (bBudgetEnabled)
	{
		ProcessPending();
		UpdateTimedReleases(DeltaTime);
	}
}

void UBigFishActorPoolSubsystem::EnsureBudgetFrame()
{
	if (BudgetFrame != GFrameCounter)
	{
		BudgetFrame = GFrameCounter;
		FrameActivations = 0;
	}
}

bool UBigFishActorPoolSubsystem::CanSpendActivation(bool bAllowReserve)
{
	if (!bBudgetEnabled)
	{
		return true;
	}
	EnsureBudgetFrame();
	int32 Limit = ActivationBudget;
	if (!bAllowReserve && ActivationBudget > BudgetReserve)
	{
		Limit = ActivationBudget - BudgetReserve;
	}
	return FrameActivations < Limit;
}

void UBigFishActorPoolSubsystem::SpendActivation()
{
	EnsureBudgetFrame();
	++FrameActivations;
	++BudgetActivated;
	BudgetMaxFrameActivated = FMath::Max(BudgetMaxFrameActivated, FrameActivations);
}

void UBigFishActorPoolSubsystem::EnqueuePending(TWeakObjectPtr<AActor> ReservedActor, TFunction<void()> Run)
{
	FPendingActivation& Entry = PendingActivations.AddDefaulted_GetRef();
	Entry.ReservedActor = ReservedActor;
	Entry.Run = MoveTemp(Run);
}

bool UBigFishActorPoolSubsystem::CancelPendingReserved(AActor* Actor)
{
	for (int32 Index = 0; Index < PendingActivations.Num(); ++Index)
	{
		if (PendingActivations[Index].ReservedActor.Get() == Actor)
		{
			PendingActivations.RemoveAt(Index);
			return true;
		}
	}
	return false;
}

void UBigFishActorPoolSubsystem::ProcessPending()
{
	EnsureBudgetFrame();
	while (!PendingActivations.IsEmpty() && CanSpendActivation(false))
	{
		FPendingActivation Entry = MoveTemp(PendingActivations[0]);
		PendingActivations.RemoveAt(0);
		SpendActivation();
		if (Entry.Run)
		{
			Entry.Run();
		}
	}
}

void UBigFishActorPoolSubsystem::ClearPending()
{
	for (FPendingActivation& Entry : PendingActivations)
	{
		AActor* Actor = Entry.ReservedActor.Get();
		if (!IsValid(Actor))
		{
			continue;
		}
		uint8* Kind = ActorKinds.Find(Actor);
		if (!Kind)
		{
			continue;
		}
		FBigFishActorPoolBucket* Bucket = FindBucket(Actor->GetClass());
		DeactivatePooledActor(Actor, *Kind);
		if (Bucket && !Bucket->Idle.Contains(Actor) && !Bucket->Active.Contains(Actor))
		{
			Bucket->Idle.Add(Actor);
		}
	}
	PendingActivations.Reset();
	PendingEnemySpawns = 0;
}

void UBigFishActorPoolSubsystem::SpawnEnemyNow(UClass* EnemyClass, const FTransform& SpawnTransform, const TFunction<void(AActor*)>& AfterSpawn, bool bAlwaysSpawn)
{
	UWorld* World = GetWorld();
	if (!World || !EnemyClass)
	{
		return;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = bAlwaysSpawn ? ESpawnActorCollisionHandlingMethod::AlwaysSpawn : ESpawnActorCollisionHandlingMethod::Undefined;
	AActor* Actor = World->SpawnActor<AActor>(EnemyClass, SpawnTransform, Params);
	if (Actor && AfterSpawn)
	{
		AfterSpawn(Actor);
	}
}

void UBigFishActorPoolSubsystem::EnqueueEnemySpawn(UClass* EnemyClass, const FTransform& SpawnTransform, TFunction<void(AActor*)> AfterSpawn, bool bAlwaysSpawn)
{
	++PendingEnemySpawns;
	EnqueuePending(nullptr, [this, EnemyClass, SpawnTransform, AfterSpawn, bAlwaysSpawn]()
	{
		--PendingEnemySpawns;
		SpawnEnemyNow(EnemyClass, SpawnTransform, AfterSpawn, bAlwaysSpawn);
	});
}

bool UBigFishActorPoolSubsystem::RequestEnemySpawn(TSubclassOf<AActor> EnemyClass, const FTransform& SpawnTransform, TFunction<void(AActor*)> AfterSpawn, bool bAlwaysSpawn)
{
	UClass* Class = EnemyClass.Get();
	if (!Class || !GetWorld())
	{
		return false;
	}
	if (bBudgetEnabled && (PendingActivations.Num() > 0 || !CanSpendActivation(false)))
	{
		++BudgetDeferred;
		++BudgetLimitedFrames;
		EnqueueEnemySpawn(Class, SpawnTransform, MoveTemp(AfterSpawn), bAlwaysSpawn);
		return true;
	}
	if (bBudgetEnabled)
	{
		SpendActivation();
	}
	SpawnEnemyNow(Class, SpawnTransform, AfterSpawn, bAlwaysSpawn);
	return true;
}

AActor* UBigFishActorPoolSubsystem::RequestWaveEnemySpawn(TSubclassOf<AActor> EnemyClass, const FTransform& SpawnTransform)
{
	RequestEnemySpawn(EnemyClass, SpawnTransform, nullptr, false);
	return nullptr;
}

int32 UBigFishActorPoolSubsystem::GetWaveSpawnGateCount(int32 ExistingCount) const
{
	return ExistingCount + PendingEnemySpawns;
}

int32 UBigFishActorPoolSubsystem::GetPendingEnemySpawnCount() const
{
	return PendingEnemySpawns;
}

void UBigFishActorPoolSubsystem::SetActivationBudget(int32 PerFrame)
{
	ActivationBudget = FMath::Clamp(PerFrame, 0, 512);
	BudgetDeferred = 0;
	BudgetActivated = 0;
	BudgetMaxFrameActivated = 0;
	BudgetLimitedFrames = 0;
	BudgetWarningDeferred = 0;
	FrameActivations = 0;
	BudgetFrame = MAX_uint64;
}

int32 UBigFishActorPoolSubsystem::GetActivationBudget() const
{
	return ActivationBudget;
}

int32 UBigFishActorPoolSubsystem::GetPendingActivationCount() const
{
	return PendingActivations.Num();
}

bool UBigFishActorPoolSubsystem::IsPooledClass(const UClass* ActorClass) const
{
	return FindBucket(ActorClass) != nullptr;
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
	DamageTextConfigLife = FBigFishNumberField();
	if (CDO)
	{
		OpeningProjectileRange.Resolve(CDO->GetClass(), TEXT("OpeningProjectileRange"));
		EnemyXP.Resolve(CDO->GetClass(), TEXT("EnemyXP"));
		DamageTextConfigLife.Resolve(CDO->GetClass(), TEXT("DamageTextLife"));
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
	UClass* WarningClass = Cast<UClass>(UBigFishRunLibrary::GetPrewarmedCombatAsset(World, WarningClassPath));
	UClass* TextClass = Cast<UClass>(UBigFishRunLibrary::GetPrewarmedCombatAsset(World, DamageTextClassPath));
	if (!OpeningClass || !EnemyClass || !GemClass || !WarningClass || !TextClass)
	{
		return false;
	}
	ResolveFields(OpeningClass, EnemyClass, GemClass);
	RefreshConfig();
	DamageTextClass = TextClass;
	DamageTextLife = FBigFishNumberField();
	DamageTextLife.Resolve(TextClass, TEXT("DamageTextLife"));
	Buckets.Reset();
	ActorKinds.Reset();
	OverflowActors.Reset();
	StrongActors.Reset();
	CreateBucket(OpeningClass, OpeningKind, OpeningCapacity);
	CreateBucket(EnemyClass, EnemyKind, EnemyCapacity);
	CreateBucket(GemClass, GemKind, GemCapacity);
	CreateBucket(WarningClass, WarningKind, WarningCapacity);
	CreateBucket(TextClass, DamageTextKind, DamageTextCapacity);
	bPrewarmed = true;
	UBigFishRunLibrary::EnforceProjectileBounds(World, 0.0);
	UE_LOG(LogTemp, Display, TEXT("COMBAT_POOL prewarmed opening=%d enemy=%d xp=%d warning=%d damagetext=%d"),
		FindBucket(OpeningClass) ? FindBucket(OpeningClass)->Created : 0,
		FindBucket(EnemyClass) ? FindBucket(EnemyClass)->Created : 0,
		FindBucket(GemClass) ? FindBucket(GemClass)->Created : 0,
		FindBucket(WarningClass) ? FindBucket(WarningClass)->Created : 0,
		FindBucket(TextClass) ? FindBucket(TextClass)->Created : 0);
	return true;
}

void UBigFishActorPoolSubsystem::ResetPools()
{
	PendingActivations.Reset();
	TimedReleases.Reset();
	DamageTextClass = nullptr;
	DamageTextLife = FBigFishNumberField();
	PendingEnemySpawns = 0;
	StrongActors.Reset();
	Buckets.Reset();
	ActorKinds.Reset();
	OverflowActors.Reset();
	bPrewarmed = false;
	bWasRunActive = false;
	bBudgetEnabled = false;
	BudgetFrame = MAX_uint64;
	FrameActivations = 0;
	BudgetDeferred = 0;
	BudgetActivated = 0;
	BudgetMaxFrameActivated = 0;
	BudgetLimitedFrames = 0;
	BudgetWarningDeferred = 0;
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
		if (Kind == WarningKind)
		{
			if (ABigFishGptSkillWarning* Warning = Cast<ABigFishGptSkillWarning>(Actor))
			{
				Warning->PrepareForPool();
			}
		}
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
	else if (Kind == WarningKind)
	{
		if (ABigFishGptSkillWarning* Warning = Cast<ABigFishGptSkillWarning>(Actor))
		{
			Warning->ResetForPool();
		}
	}
	else if (Kind == DamageTextKind)
	{
		Actor->SetOwner(nullptr);
		Actor->SetLifeSpan(0.0f);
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

void UBigFishActorPoolSubsystem::PrepareEnemyProjectile(AActor* Actor, const FVector& Location, const FRotator& Rotation)
{
	Actor->SetActorHiddenInGame(true);
	Actor->SetActorTickEnabled(false);
	Actor->SetActorLocationAndRotation(Location, Rotation, false, nullptr, ETeleportType::TeleportPhysics);
	if (ABigFishEnemyProjectile* Projectile = Cast<ABigFishEnemyProjectile>(Actor))
	{
		Projectile->ResetForPool();
	}
}

void UBigFishActorPoolSubsystem::ActivateEnemyProjectile(AActor* Actor)
{
	Actor->SetActorHiddenInGame(false);
	Actor->SetActorTickEnabled(true);
}

void UBigFishActorPoolSubsystem::ResetEnemyProjectile(AActor* Actor, const FVector& Location, const FRotator& Rotation)
{
	PrepareEnemyProjectile(Actor, Location, Rotation);
	ActivateEnemyProjectile(Actor);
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
	FBigFishActorPoolBucket* Bucket = FindBucket(Class);
	if (!Bucket)
	{
		return SpawnOpeningProjectile(Class, SpawnTransform, Damage, LaunchSpeed, bCanSplit);
	}
	++Bucket->Acquires;
	const bool bDefer = bBudgetEnabled && (PendingActivations.Num() > 0 || !CanSpendActivation(false));
	if (bDefer)
	{
		++BudgetDeferred;
		++BudgetLimitedFrames;
	}
	for (int32 Index = Bucket->Idle.Num() - 1; Index >= 0; --Index)
	{
		AActor* Actor = Bucket->Idle[Index];
		Bucket->Idle.RemoveAtSwap(Index);
		if (!IsValid(Actor))
		{
			continue;
		}
		++Bucket->Reuses;
		if (!bDefer)
		{
			SpendActivation();
			Bucket = FindBucket(Class);
			if (!Bucket)
			{
				return nullptr;
			}
			Bucket->Active.Add(Actor);
			ResetOpeningProjectile(Actor, SpawnTransform, Damage, LaunchSpeed, bCanSplit);
			return Actor;
		}
		EnqueuePending(Actor, [this, Actor, SpawnTransform, Damage, LaunchSpeed, bCanSplit]()
		{
			if (!IsValid(Actor))
			{
				return;
			}
			FBigFishActorPoolBucket* ActiveBucket = FindBucket(Actor->GetClass());
			if (!ActiveBucket || ActiveBucket->Active.Contains(Actor))
			{
				return;
			}
			ActiveBucket->Active.Add(Actor);
			ResetOpeningProjectile(Actor, SpawnTransform, Damage, LaunchSpeed, bCanSplit);
		});
		return Actor;
	}
	++Bucket->Exhausted;
	if (bDefer)
	{
		EnqueuePending(nullptr, [this, Class, SpawnTransform, Damage, LaunchSpeed, bCanSplit]()
		{
			AActor* Actor = SpawnOpeningProjectile(Class, SpawnTransform, Damage, LaunchSpeed, bCanSplit);
			FBigFishActorPoolBucket* SpawnBucket = FindBucket(Class);
			if (Actor && SpawnBucket)
			{
				++SpawnBucket->OverflowCreated;
				TrackOverflow(Actor, Class);
			}
		});
		return nullptr;
	}
	SpendActivation();
	AActor* Actor = SpawnOpeningProjectile(Class, SpawnTransform, Damage, LaunchSpeed, bCanSplit);
	if (Actor)
	{
		++Bucket->OverflowCreated;
		TrackOverflow(Actor, Class);
	}
	return Actor;
}

AActor* UBigFishActorPoolSubsystem::AcquireXPGem(TSubclassOf<AActor> GemClass, const FTransform& SpawnTransform)
{
	UClass* Class = GemClass.Get();
	if (!Class)
	{
		return nullptr;
	}
	FBigFishActorPoolBucket* Bucket = FindBucket(Class);
	if (!Bucket)
	{
		return SpawnXPGem(Class, SpawnTransform);
	}
	++Bucket->Acquires;
	const bool bDefer = bBudgetEnabled && (PendingActivations.Num() > 0 || !CanSpendActivation(false));
	if (bDefer)
	{
		++BudgetDeferred;
		++BudgetLimitedFrames;
	}
	for (int32 Index = Bucket->Idle.Num() - 1; Index >= 0; --Index)
	{
		AActor* Actor = Bucket->Idle[Index];
		Bucket->Idle.RemoveAtSwap(Index);
		if (!IsValid(Actor))
		{
			continue;
		}
		++Bucket->Reuses;
		if (!bDefer)
		{
			SpendActivation();
			Bucket = FindBucket(Class);
			if (!Bucket)
			{
				return nullptr;
			}
			Bucket->Active.Add(Actor);
			ResetXPGem(Actor, SpawnTransform);
			return Actor;
		}
		EnqueuePending(Actor, [this, Actor, SpawnTransform]()
		{
			if (!IsValid(Actor))
			{
				return;
			}
			FBigFishActorPoolBucket* ActiveBucket = FindBucket(Actor->GetClass());
			if (!ActiveBucket || ActiveBucket->Active.Contains(Actor))
			{
				return;
			}
			ActiveBucket->Active.Add(Actor);
			ResetXPGem(Actor, SpawnTransform);
		});
		return Actor;
	}
	++Bucket->Exhausted;
	if (bDefer)
	{
		EnqueuePending(nullptr, [this, Class, SpawnTransform]()
		{
			AActor* Actor = SpawnXPGem(Class, SpawnTransform);
			FBigFishActorPoolBucket* SpawnBucket = FindBucket(Class);
			if (Actor && SpawnBucket)
			{
				++SpawnBucket->OverflowCreated;
				TrackOverflow(Actor, Class);
			}
		});
		return nullptr;
	}
	SpendActivation();
	AActor* Actor = SpawnXPGem(Class, SpawnTransform);
	if (Actor)
	{
		++Bucket->OverflowCreated;
		TrackOverflow(Actor, Class);
	}
	return Actor;
}

AActor* UBigFishActorPoolSubsystem::AcquireEnemyProjectile(TSubclassOf<AActor> ProjectileClass, const FVector& Location, const FRotator& Rotation)
{
	UClass* Class = ProjectileClass.Get();
	if (!Class)
	{
		return nullptr;
	}
	FBigFishActorPoolBucket* Bucket = FindBucket(Class);
	if (!Bucket)
	{
		return SpawnEnemyProjectile(Class, Location, Rotation);
	}
	++Bucket->Acquires;
	const bool bDefer = bBudgetEnabled && (PendingActivations.Num() > 0 || !CanSpendActivation(false));
	if (bDefer)
	{
		++BudgetDeferred;
		++BudgetLimitedFrames;
	}
	for (int32 Index = Bucket->Idle.Num() - 1; Index >= 0; --Index)
	{
		AActor* Actor = Bucket->Idle[Index];
		Bucket->Idle.RemoveAtSwap(Index);
		if (!IsValid(Actor))
		{
			continue;
		}
		++Bucket->Reuses;
		if (!bDefer)
		{
			SpendActivation();
			Bucket = FindBucket(Class);
			if (!Bucket)
			{
				return nullptr;
			}
			Bucket->Active.Add(Actor);
			ResetEnemyProjectile(Actor, Location, Rotation);
			return Actor;
		}
		PrepareEnemyProjectile(Actor, Location, Rotation);
		EnqueuePending(Actor, [this, Actor]()
		{
			if (!IsValid(Actor))
			{
				return;
			}
			FBigFishActorPoolBucket* ActiveBucket = FindBucket(Actor->GetClass());
			if (!ActiveBucket || ActiveBucket->Active.Contains(Actor))
			{
				return;
			}
			ActiveBucket->Active.Add(Actor);
			ActivateEnemyProjectile(Actor);
		});
		return Actor;
	}
	++Bucket->Exhausted;
	if (bDefer)
	{
		EnqueuePending(nullptr, [this, Class, Location, Rotation]()
		{
			AActor* Actor = SpawnEnemyProjectile(Class, Location, Rotation);
			FBigFishActorPoolBucket* SpawnBucket = FindBucket(Class);
			if (Actor && SpawnBucket)
			{
				++SpawnBucket->OverflowCreated;
				TrackOverflow(Actor, Class);
			}
		});
		return nullptr;
	}
	SpendActivation();
	AActor* Actor = SpawnEnemyProjectile(Class, Location, Rotation);
	if (Actor)
	{
		++Bucket->OverflowCreated;
		TrackOverflow(Actor, Class);
	}
	return Actor;
}

bool UBigFishActorPoolSubsystem::RequestEnemyShot(TSubclassOf<AActor> ProjectileClass, const FVector& Origin, const FVector& Direction, double Speed, double Range, double HitRadius, double Damage, bool bBossShot)
{
	UClass* Class = ProjectileClass.Get();
	if (!Class || !GetWorld() || Direction.IsNearlyZero() || Speed <= 0.0 || Range <= 0.0 || HitRadius <= 0.0 || Damage <= 0.0)
	{
		return false;
	}
	const auto LaunchActor = [Direction, Speed, Range, HitRadius, Damage, bBossShot](AActor* Actor)
	{
		ABigFishEnemyProjectile* Projectile = Cast<ABigFishEnemyProjectile>(Actor);
		return Projectile && Projectile->Launch(Direction, Speed, Range, HitRadius, Damage, bBossShot);
	};
	FBigFishActorPoolBucket* Bucket = FindBucket(Class);
	if (!Bucket)
	{
		AActor* Actor = SpawnEnemyProjectile(Class, Origin, Direction.Rotation());
		if (!Actor)
		{
			return false;
		}
		if (!LaunchActor(Actor))
		{
			Actor->Destroy();
			return false;
		}
		return true;
	}
	++Bucket->Acquires;
	const bool bDefer = bBudgetEnabled && (PendingActivations.Num() > 0 || !CanSpendActivation(false));
	if (bDefer)
	{
		++BudgetDeferred;
		++BudgetLimitedFrames;
	}
	for (int32 Index = Bucket->Idle.Num() - 1; Index >= 0; --Index)
	{
		AActor* Actor = Bucket->Idle[Index];
		Bucket->Idle.RemoveAtSwap(Index);
		if (!IsValid(Actor))
		{
			continue;
		}
		++Bucket->Reuses;
		if (!bDefer)
		{
			SpendActivation();
			Bucket = FindBucket(Class);
			if (!Bucket)
			{
				return false;
			}
			Bucket->Active.Add(Actor);
			PrepareEnemyProjectile(Actor, Origin, Direction.Rotation());
			if (!LaunchActor(Actor))
			{
				ReleaseEnemyProjectile(Actor);
				return false;
			}
			ActivateEnemyProjectile(Actor);
			return true;
		}
		PrepareEnemyProjectile(Actor, Origin, Direction.Rotation());
		EnqueuePending(Actor, [this, Actor]()
		{
			if (!IsValid(Actor))
			{
				return;
			}
			FBigFishActorPoolBucket* ActiveBucket = FindBucket(Actor->GetClass());
			if (!ActiveBucket || ActiveBucket->Active.Contains(Actor))
			{
				return;
			}
			ActiveBucket->Active.Add(Actor);
			ActivateEnemyProjectile(Actor);
		});
		if (!LaunchActor(Actor))
		{
			ReleaseEnemyProjectile(Actor);
			return false;
		}
		return true;
	}
	++Bucket->Exhausted;
	if (bDefer)
	{
		EnqueuePending(nullptr, [this, Class, Origin, Direction, Speed, Range, HitRadius, Damage, bBossShot]()
		{
			AActor* Actor = SpawnEnemyProjectile(Class, Origin, Direction.Rotation());
			if (!Actor)
			{
				return;
			}
			ABigFishEnemyProjectile* Projectile = Cast<ABigFishEnemyProjectile>(Actor);
			if (!Projectile || !Projectile->Launch(Direction, Speed, Range, HitRadius, Damage, bBossShot))
			{
				if (IsValid(Actor))
				{
					Actor->Destroy();
				}
				return;
			}
			FBigFishActorPoolBucket* SpawnBucket = FindBucket(Class);
			if (SpawnBucket)
			{
				++SpawnBucket->OverflowCreated;
				TrackOverflow(Actor, Class);
			}
		});
		return true;
	}
	SpendActivation();
	AActor* Actor = SpawnEnemyProjectile(Class, Origin, Direction.Rotation());
	if (!Actor)
	{
		return false;
	}
	if (!LaunchActor(Actor))
	{
		Actor->Destroy();
		return false;
	}
	++Bucket->OverflowCreated;
	TrackOverflow(Actor, Class);
	return true;
}

AActor* UBigFishActorPoolSubsystem::AcquireGptSkillWarning(TSubclassOf<AActor> WarningClass)
{
	UClass* Class = WarningClass.Get();
	UWorld* World = GetWorld();
	FBigFishActorPoolBucket* Bucket = FindBucket(Class);
	if (!Class || !World || !Bucket)
	{
		return nullptr;
	}
	if (bBudgetEnabled && !CanSpendActivation(true))
	{
		++BudgetDeferred;
		++BudgetWarningDeferred;
		++BudgetLimitedFrames;
		return nullptr;
	}
	++Bucket->Acquires;
	for (int32 Index = Bucket->Idle.Num() - 1; Index >= 0; --Index)
	{
		AActor* Actor = Bucket->Idle[Index];
		Bucket->Idle.RemoveAtSwap(Index);
		if (!IsValid(Actor))
		{
			continue;
		}
		++Bucket->Reuses;
		if (bBudgetEnabled)
		{
			SpendActivation();
		}
		Bucket->Active.Add(Actor);
		Actor->SetActorHiddenInGame(false);
		Actor->SetActorTickEnabled(false);
		return Actor;
	}
	++Bucket->Exhausted;
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AActor* Actor = World->SpawnActor<AActor>(Class, FVector::ZeroVector, FRotator::ZeroRotator, Params);
	if (Actor)
	{
		++Bucket->OverflowCreated;
		if (bBudgetEnabled)
		{
			SpendActivation();
		}
		TrackOverflow(Actor, Class);
	}
	return Actor;
}

bool UBigFishActorPoolSubsystem::ReleaseGptSkillWarning(AActor* Warning)
{
	if (!IsValid(Warning))
	{
		return false;
	}
	uint8* Kind = ActorKinds.Find(Warning);
	if (!Kind)
	{
		if (OverflowActors.Contains(Warning))
		{
			ReleaseOverflow(Warning);
			return true;
		}
		return false;
	}
	if (*Kind != WarningKind)
	{
		return false;
	}
	FBigFishActorPoolBucket* Bucket = FindBucket(Warning->GetClass());
	if (!Bucket)
	{
		return false;
	}
	const bool bWasPending = CancelPendingReserved(Warning);
	if (!bWasPending && !Bucket->Active.Remove(Warning))
	{
		return true;
	}
	++Bucket->Released;
	DeactivatePooledActor(Warning, WarningKind);
	Warning->SetActorLocation(FVector::ZeroVector, false, nullptr, ETeleportType::TeleportPhysics);
	Bucket->Idle.Add(Warning);
	return true;
}

void UBigFishActorPoolSubsystem::ScheduleRelease(AActor* Actor, float Delay, uint8 Kind)
{
	FTimedRelease& Entry = TimedReleases.AddDefaulted_GetRef();
	Entry.Actor = Actor;
	Entry.Remaining = FMath::Max(Delay, 0.01f);
	Entry.Kind = Kind;
}

void UBigFishActorPoolSubsystem::UpdateTimedReleases(float DeltaTime)
{
	for (int32 Index = TimedReleases.Num() - 1; Index >= 0; --Index)
	{
		FTimedRelease& Entry = TimedReleases[Index];
		AActor* Actor = Entry.Actor.Get();
		if (!Actor)
		{
			TimedReleases.RemoveAtSwap(Index);
			continue;
		}
		Entry.Remaining -= DeltaTime;
		if (Entry.Remaining > 0.0f)
		{
			continue;
		}
		const uint8 Kind = Entry.Kind;
		TimedReleases.RemoveAtSwap(Index);
		if (Kind == DamageTextKind)
		{
			ReleaseDamageText(Actor);
		}
	}
}

void UBigFishActorPoolSubsystem::ActivateDamageText(AActor* Actor, AActor* Owner, const FTransform& SpawnTransform, float Amount)
{
	if (!IsValid(Actor))
	{
		return;
	}
	Actor->SetActorHiddenInGame(false);
	Actor->SetActorTickEnabled(true);
	Actor->SetLifeSpan(0.0f);
	Actor->SetOwner(IsValid(Owner) ? Owner : nullptr);
	Actor->SetActorTransform(SpawnTransform, false, nullptr, ETeleportType::TeleportPhysics);
	if (UFunction* Show = Actor->FindFunction(TEXT("Show")))
	{
		FStructOnScope Params(Show);
		if (FFloatProperty* FloatAmount = FindFProperty<FFloatProperty>(Show, TEXT("Amount")))
		{
			FloatAmount->SetPropertyValue_InContainer(Params.GetStructMemory(), Amount);
		}
		else if (FDoubleProperty* DoubleAmount = FindFProperty<FDoubleProperty>(Show, TEXT("Amount")))
		{
			DoubleAmount->SetPropertyValue_InContainer(Params.GetStructMemory(), static_cast<double>(Amount));
		}
		Actor->ProcessEvent(Show, Params.GetStructMemory());
	}
	float Life = static_cast<float>(DamageTextLife.Get(Actor));
	if (Life <= 0.0f)
	{
		Life = static_cast<float>(DamageTextConfigLife.Get(FindGameConfigCDO(GetWorld())));
	}
	if (Life <= 0.0f)
	{
		Life = 0.6f;
	}
	ScheduleRelease(Actor, Life, DamageTextKind);
}

AActor* UBigFishActorPoolSubsystem::RequestDamageText(AActor* Owner, const FTransform& SpawnTransform, float Amount)
{
	UClass* Class = DamageTextClass;
	UWorld* World = GetWorld();
	FBigFishActorPoolBucket* Bucket = FindBucket(Class);
	if (!Class || !World || !Bucket)
	{
		return nullptr;
	}
	++Bucket->Acquires;
	const bool bDefer = bBudgetEnabled && (PendingActivations.Num() > 0 || !CanSpendActivation(false));
	if (bDefer)
	{
		++BudgetDeferred;
		++BudgetLimitedFrames;
	}
	for (int32 Index = Bucket->Idle.Num() - 1; Index >= 0; --Index)
	{
		AActor* Actor = Bucket->Idle[Index];
		Bucket->Idle.RemoveAtSwap(Index);
		if (!IsValid(Actor))
		{
			continue;
		}
		++Bucket->Reuses;
		if (!bDefer)
		{
			SpendActivation();
			Bucket = FindBucket(Class);
			if (!Bucket)
			{
				return nullptr;
			}
			Bucket->Active.Add(Actor);
			ActivateDamageText(Actor, Owner, SpawnTransform, Amount);
			return Actor;
		}
		Actor->SetOwner(Owner);
		Actor->SetActorTransform(SpawnTransform, false, nullptr, ETeleportType::TeleportPhysics);
		Actor->SetActorHiddenInGame(true);
		Actor->SetActorTickEnabled(false);
		const TWeakObjectPtr<AActor> WeakOwner(Owner);
		EnqueuePending(Actor, [this, Actor, WeakOwner, SpawnTransform, Amount]()
		{
			if (!IsValid(Actor))
			{
				return;
			}
			FBigFishActorPoolBucket* ActiveBucket = FindBucket(Actor->GetClass());
			if (!ActiveBucket || ActiveBucket->Active.Contains(Actor))
			{
				return;
			}
			ActiveBucket->Active.Add(Actor);
			ActivateDamageText(Actor, WeakOwner.Get(), SpawnTransform, Amount);
		});
		return Actor;
	}
	++Bucket->Exhausted;
	if (bDefer)
	{
		const TWeakObjectPtr<AActor> WeakOwner(Owner);
		EnqueuePending(nullptr, [this, Class, WeakOwner, SpawnTransform, Amount]()
		{
			UWorld* SpawnWorld = GetWorld();
			if (!SpawnWorld)
			{
				return;
			}
			FActorSpawnParameters Params;
			Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			AActor* Actor = SpawnWorld->SpawnActor<AActor>(Class, SpawnTransform, Params);
			FBigFishActorPoolBucket* SpawnBucket = FindBucket(Class);
			if (Actor && SpawnBucket)
			{
				++SpawnBucket->OverflowCreated;
				TrackOverflow(Actor, Class);
				ActivateDamageText(Actor, WeakOwner.Get(), SpawnTransform, Amount);
			}
		});
		return nullptr;
	}
	SpendActivation();
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AActor* Actor = World->SpawnActor<AActor>(Class, SpawnTransform, Params);
	if (Actor)
	{
		++Bucket->OverflowCreated;
		TrackOverflow(Actor, Class);
		ActivateDamageText(Actor, Owner, SpawnTransform, Amount);
	}
	return Actor;
}

void UBigFishActorPoolSubsystem::ReleaseDamageText(AActor* Actor)
{
	if (!IsValid(Actor))
	{
		return;
	}
	uint8* Kind = ActorKinds.Find(Actor);
	if (!Kind)
	{
		if (OverflowActors.Contains(Actor))
		{
			ReleaseOverflow(Actor);
		}
		return;
	}
	if (*Kind != DamageTextKind)
	{
		return;
	}
	FBigFishActorPoolBucket* Bucket = FindBucket(Actor->GetClass());
	if (!Bucket)
	{
		return;
	}
	const bool bWasPending = CancelPendingReserved(Actor);
	if (!bWasPending && !Bucket->Active.Remove(Actor))
	{
		return;
	}
	++Bucket->Released;
	DeactivatePooledActor(Actor, DamageTextKind);
	Actor->SetActorLocation(FVector::ZeroVector, false, nullptr, ETeleportType::TeleportPhysics);
	Bucket->Idle.Add(Actor);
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
	const bool bWasPending = CancelPendingReserved(Projectile);
	if (!bWasPending && !Bucket->Active.Remove(Projectile))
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
	const bool bWasPending = CancelPendingReserved(Gem);
	if (!bWasPending && !Bucket->Active.Remove(Gem))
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
	const bool bWasPending = CancelPendingReserved(Projectile);
	if (!bWasPending && !Bucket->Active.Remove(Projectile))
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
		else if (*Kind == WarningKind)
		{
			ReleaseGptSkillWarning(Actor);
		}
		else if (*Kind == DamageTextKind)
		{
			ReleaseDamageText(Actor);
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
		TEXT("{\"world\":\"%s\",\"world_id\":%u,\"prewarmed\":%s,\"reset_count\":%d,\"pools\":{%s},\"budget\":{\"per_frame\":%d,\"reserve\":%d,\"frame_used\":%d,\"frame\":%llu,\"pending\":%d,\"pending_enemies\":%d,\"deferred\":%d,\"activated\":%d,\"max_frame_activated\":%d,\"limited_frames\":%d,\"warning_deferred\":%d}}"),
		*WorldPath, WorldId, bPrewarmed ? TEXT("true") : TEXT("false"), ResetCount, *Pools,
		ActivationBudget, BudgetReserve, FrameActivations, static_cast<unsigned long long>(BudgetFrame), PendingActivations.Num(), PendingEnemySpawns,
		BudgetDeferred, BudgetActivated, BudgetMaxFrameActivated, BudgetLimitedFrames, BudgetWarningDeferred);
}
