#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Templates/SubclassOf.h"
#include "BigFishActorPool.generated.h"

class AActor;
class UClass;
class USphereComponent;
class UStaticMeshComponent;
class UProjectileMovementComponent;
class FDoubleProperty;
class FFloatProperty;
class FIntProperty;
class FBoolProperty;
class FStructProperty;

struct FBigFishNumberField
{
	FDoubleProperty* Double = nullptr;
	FFloatProperty* Float = nullptr;

	bool IsValid() const { return Double || Float; }
	void Resolve(UClass* Class, const TCHAR* Name);
	double Get(const UObject* Object) const;
	void Set(UObject* Object, double Value) const;
};

struct FBigFishIntField
{
	FIntProperty* Int = nullptr;
	FDoubleProperty* Double = nullptr;
	FFloatProperty* Float = nullptr;

	bool IsValid() const { return Int || Double || Float; }
	void Resolve(UClass* Class, const TCHAR* Name);
	int32 Get(const UObject* Object) const;
	void Set(UObject* Object, int32 Value) const;
};

enum class EBigFishPoolKind : uint8
{
	Opening,
	Enemy,
	Gem,
	Warning,
	DamageText
};

struct FBigFishActorPoolBucket
{
	EBigFishPoolKind Kind = EBigFishPoolKind::Opening;
	int32 Capacity = 0;
	int32 Created = 0;
	int32 Acquires = 0;
	int32 Reuses = 0;
	int32 Exhausted = 0;
	int32 Released = 0;
	int32 OverflowCreated = 0;
	int32 OverflowDestroyed = 0;
	TObjectPtr<AActor> Prototype = nullptr;
	TArray<TObjectPtr<AActor>> Idle;
	TSet<TWeakObjectPtr<AActor>> Active;
};

struct FBigFishPoolFields
{
	FBigFishNumberField Damage;
	FBigFishNumberField LaunchSpeed;
	FBigFishNumberField PausedLeftLife;
	FBigFishNumberField MaxRange;
	FBoolProperty* bHitDone = nullptr;
	FBoolProperty* bCanSplit = nullptr;
	FStructProperty* StartLocation = nullptr;
	FBoolProperty* bPicked = nullptr;
	FBigFishNumberField AnimTime;
	FBigFishNumberField AnimGlow;
	FStructProperty* StartScale = nullptr;
	FBigFishIntField XPAmount;
	bool bResolved = false;
};

UCLASS()
class BIGFISHROGUELIKE_API UBigFishActorPoolSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool IsTickable() const override;

	bool EnsurePrewarmed();
	void ResetPools();
	bool IsPooledActor(const AActor* Actor) const;
	bool IsActiveActor(const AActor* Actor) const;
	AActor* AcquireOpeningProjectile(TSubclassOf<AActor> ProjectileClass, const FTransform& SpawnTransform, double Damage, double LaunchSpeed, bool bCanSplit);
	AActor* AcquireXPGem(TSubclassOf<AActor> GemClass, const FTransform& SpawnTransform);
	AActor* AcquireEnemyProjectile(TSubclassOf<AActor> ProjectileClass, const FVector& Location, const FRotator& Rotation);
	bool RequestEnemyShot(TSubclassOf<AActor> ProjectileClass, const FVector& Origin, const FVector& Direction, double Speed, double Range, double HitRadius, double Damage, bool bBossShot);
	AActor* AcquireGptSkillWarning(TSubclassOf<AActor> WarningClass);
	bool ReleaseGptSkillWarning(AActor* Warning);
	bool IsPooledClass(const UClass* ActorClass) const;
	AActor* RequestWaveEnemySpawn(TSubclassOf<AActor> EnemyClass, const FTransform& SpawnTransform);
	bool RequestEnemySpawn(TSubclassOf<AActor> EnemyClass, const FTransform& SpawnTransform, TFunction<void(AActor*)> AfterSpawn, bool bAlwaysSpawn = true);
	int32 GetWaveSpawnGateCount(int32 ExistingCount) const;
	int32 GetPendingEnemySpawnCount() const;
	AActor* RequestDamageText(AActor* Owner, const FTransform& SpawnTransform, float Amount);
	void ReleaseDamageText(AActor* Actor);
	void SetActivationBudget(int32 PerFrame);
	int32 GetActivationBudget() const;
	int32 GetPendingActivationCount() const;
	bool ReleaseOpeningProjectile(AActor* Projectile);
	bool ReleaseXPGem(AActor* Gem);
	bool ReleaseEnemyProjectile(AActor* Projectile);
	FString GetReport() const;

private:
	struct FPendingActivation
	{
		TWeakObjectPtr<AActor> ReservedActor;
		TFunction<void()> Run;
	};
	struct FTimedRelease
	{
		TWeakObjectPtr<AActor> Actor;
		float Remaining = 0.0f;
		EBigFishPoolKind Kind = EBigFishPoolKind::DamageText;
	};
	struct FPoolAcquire
	{
		FBigFishActorPoolBucket* Bucket = nullptr;
		AActor* Actor = nullptr;
		bool bDeferred = false;
	};

	FBigFishActorPoolBucket* FindBucket(const UClass* ActorClass);
	const FBigFishActorPoolBucket* FindBucket(const UClass* ActorClass) const;
	FBigFishActorPoolBucket& GetOrCreateBucket(UClass* ActorClass, EBigFishPoolKind Kind);
	void CreateBucket(UClass* ActorClass, EBigFishPoolKind Kind, int32 Capacity);
	FPoolAcquire BeginPooledAcquire(UClass* Class);
	AActor* AcquireOverflow(bool bDeferred, TFunction<AActor*()> Spawn, TFunction<void(AActor*)> OnSpawned);
	void ResolveFields(UClass* OpeningClass, UClass* EnemyClass, UClass* GemClass);
	void RefreshConfig();
	void DeactivatePooledActor(AActor* Actor, EBigFishPoolKind Kind);
	void ResetOpeningProjectile(AActor* Actor, const FTransform& SpawnTransform, double Damage, double LaunchSpeed, bool bCanSplit);
	void ResetXPGem(AActor* Actor, const FTransform& SpawnTransform);
	void ResetEnemyProjectile(AActor* Actor, const FVector& Location, const FRotator& Rotation);
	void PrepareEnemyProjectile(AActor* Actor, const FVector& Location, const FRotator& Rotation);
	void ActivateEnemyProjectile(AActor* Actor);
	AActor* SpawnOpeningProjectile(UClass* ProjectileClass, const FTransform& SpawnTransform, double Damage, double LaunchSpeed, bool bCanSplit);
	AActor* SpawnXPGem(UClass* GemClass, const FTransform& SpawnTransform);
	AActor* SpawnEnemyProjectile(UClass* ProjectileClass, const FVector& Location, const FRotator& Rotation);
	void ReleaseAllActive();
	void ReleaseOverflow(AActor* Actor);
	void TrackOverflow(AActor* Actor, UClass* ActorClass);
	void EnsureBudgetFrame();
	bool CanSpendActivation(bool bAllowReserve);
	void SpendActivation();
	bool TryDeferNonPriority();
	void EnqueuePending(TWeakObjectPtr<AActor> ReservedActor, TFunction<void()> Run);
	bool CancelPendingReserved(AActor* Actor);
	void ProcessPending();
	void ClearPending();
	void EnqueueEnemySpawn(UClass* EnemyClass, const FTransform& SpawnTransform, TFunction<void(AActor*)> AfterSpawn, bool bAlwaysSpawn);
	void SpawnEnemyNow(UClass* EnemyClass, const FTransform& SpawnTransform, const TFunction<void(AActor*)>& AfterSpawn, bool bAlwaysSpawn);
	void ActivateDamageText(AActor* Actor, AActor* Owner, const FTransform& SpawnTransform, float Amount);
	void ScheduleRelease(AActor* Actor, float Delay, EBigFishPoolKind Kind);
	void UpdateTimedReleases(float DeltaTime);

	UPROPERTY(Transient)
	TArray<TObjectPtr<AActor>> StrongActors;

	TMap<UClass*, FBigFishActorPoolBucket> Buckets;
	TMap<AActor*, EBigFishPoolKind> ActorKinds;
	TMap<AActor*, UClass*> OverflowActors;
	FBigFishPoolFields Fields;
	TWeakObjectPtr<UObject> ConfigCDO;
	FBigFishNumberField OpeningProjectileRange;
	FBigFishIntField EnemyXP;
	TWeakObjectPtr<UClass> CachedGameModeClass;
	FBoolProperty* RunActiveProperty = nullptr;
	FBoolProperty* RunEndedProperty = nullptr;
	bool bPrewarmed = false;
	bool bWasRunActive = false;
	bool bBudgetEnabled = false;
	int32 ResetCount = 0;
	int32 ActivationBudget = 24;
	int32 PendingEnemySpawns = 0;
	int32 BudgetDeferred = 0;
	int32 BudgetActivated = 0;
	int32 BudgetMaxFrameActivated = 0;
	int32 BudgetLimitedFrames = 0;
	int32 BudgetWarningDeferred = 0;
	int32 BudgetReserve = 4;
	uint64 BudgetFrame = MAX_uint64;
	int32 FrameActivations = 0;
	TArray<FPendingActivation> PendingActivations;
	TArray<FTimedRelease> TimedReleases;
	UClass* DamageTextClass = nullptr;
	FBigFishNumberField DamageTextLife;
	FBigFishNumberField DamageTextConfigLife;
};
