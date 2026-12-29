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

struct FBigFishActorPoolBucket
{
	uint8 Kind = 0;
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
	bool ReleaseOpeningProjectile(AActor* Projectile);
	bool ReleaseXPGem(AActor* Gem);
	bool ReleaseEnemyProjectile(AActor* Projectile);
	FString GetReport() const;

private:
	FBigFishActorPoolBucket* FindBucket(const UClass* ActorClass);
	const FBigFishActorPoolBucket* FindBucket(const UClass* ActorClass) const;
	FBigFishActorPoolBucket& GetOrCreateBucket(UClass* ActorClass, uint8 Kind);
	void CreateBucket(UClass* ActorClass, uint8 Kind, int32 Capacity);
	uint8 KindOf(const UClass* ActorClass) const;
	void ResolveFields(UClass* OpeningClass, UClass* EnemyClass, UClass* GemClass);
	void RefreshConfig();
	void DeactivatePooledActor(AActor* Actor, uint8 Kind);
	void ResetOpeningProjectile(AActor* Actor, const FTransform& SpawnTransform, double Damage, double LaunchSpeed, bool bCanSplit);
	void ResetXPGem(AActor* Actor, const FTransform& SpawnTransform);
	void ResetEnemyProjectile(AActor* Actor, const FVector& Location, const FRotator& Rotation);
	AActor* SpawnOpeningProjectile(UClass* ProjectileClass, const FTransform& SpawnTransform, double Damage, double LaunchSpeed, bool bCanSplit);
	AActor* SpawnXPGem(UClass* GemClass, const FTransform& SpawnTransform);
	AActor* SpawnEnemyProjectile(UClass* ProjectileClass, const FVector& Location, const FRotator& Rotation);
	void ReleaseAllActive();
	void ReleaseOverflow(AActor* Actor);
	void TrackOverflow(AActor* Actor, UClass* ActorClass);

	UPROPERTY(Transient)
	TArray<TObjectPtr<AActor>> StrongActors;

	TMap<UClass*, FBigFishActorPoolBucket> Buckets;
	TMap<AActor*, uint8> ActorKinds;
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
	int32 ResetCount = 0;
};
