#pragma once

#include "CoreMinimal.h"
#include "InputCoreTypes.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "Templates/SubclassOf.h"
#include "BigFishRunLibrary.generated.h"

struct FBigFishPeriodicHealState;

UCLASS()
class BIGFISHROGUELIKE_API UBigFishRunLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static double FoldHeadStartBonus(double Value, double AddPerLevel, int32 HeadStartLevel);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run", meta = (DefaultToSelf = "Enemy"))
	static double GetEnemyMoveSpeed(UObject* Enemy);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (DefaultToSelf = "Enemy"))
	static void ApplyEnemyBodyAnim(AActor* Enemy, FVector RelativeLocation, FRotator RelativeRotation);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static double PercentOf(double Value, double Max);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static double GetBossCountdown(double Elapsed, double FinalBossSpawnTime, double BossCountdownSeconds);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static bool IsBossCountdownExpired(double Elapsed, double FinalBossSpawnTime, double BossCountdownSeconds);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static FString FormatRunTime(double Seconds);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static FString FormatBossCountdown(double RemainingSeconds);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static double GetMoveSpeedDisplay(double EffectiveSpeed);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static double GetGlobalCountdown(double Elapsed, double FinalBossSpawnTime, double BossCountdownSeconds);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static int32 GetTowerToastIndex(double Elapsed, double TowerFirstSpawnTime, double TowerSpawnInterval, int32 TowerSpawned, double TowerToastSeconds);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static FText FormatTowerToast(int32 Index, int32 Total);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static void FillHUDShowValues(UObject* WorldContextObject);

	static void CaptureLevelUpLayout(UWorld* World, FString& OutReport);

	static void CaptureHudToastLayout(UWorld* World, FString& OutReport);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static bool IsCombatBlocked(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static void ApplyPlayerDamageFromWorld(UObject* WorldContextObject, double Damage);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static double HealPlayer(UObject* WorldContextObject, double Amount);

	static bool IsValidPeriodicHeal(double IntervalSeconds, double HealAmount);

	static bool BeginPeriodicHeal(UObject* WorldContextObject, FBigFishPeriodicHealState& HealState, double IntervalSeconds, double HealAmount);

	static double TickPeriodicHeal(UObject* WorldContextObject, FBigFishPeriodicHealState& HealState);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static bool TickTowerTimeline(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Potion", meta = (WorldContext = "WorldContextObject"))
	static void TickHealthPotions(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static void TickRunTimeline(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static FText FormatTowerProgress(int32 Defeated, int32 Total);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static bool IsPauseToggleKey(const FKey& Key);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static void RecordPerfFrame(UObject* WorldContextObject, double DeltaSeconds);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Perf", meta = (WorldContext = "WorldContextObject"))
	static bool StartPerfCapture(UObject* WorldContextObject, double DurationSeconds, double ColdSeconds);

	UFUNCTION(BlueprintPure, Category = "BigFish|Perf")
	static bool IsPerfCaptureComplete();

	UFUNCTION(BlueprintPure, Category = "BigFish|Perf")
	static FString GetPerfCaptureReport();

	UFUNCTION(BlueprintPure, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static bool IsCombatPrewarmReady(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static FString GetCombatPrewarmReport(UObject* WorldContextObject);

	static UObject* GetPrewarmedCombatAsset(UObject* WorldContextObject, const TCHAR* Path);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (DefaultToSelf = "Enemy"))
	static void TickEnemy(AActor* Enemy, double DeltaSeconds);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static int32 EnforceProjectileBounds(UObject* WorldContextObject, double DeltaSeconds);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Pool", meta = (WorldContext = "WorldContextObject"))
	static AActor* AcquireOpeningProjectile(UObject* WorldContextObject, TSubclassOf<AActor> ProjectileClass, FTransform SpawnTransform, double Damage, double LaunchSpeed);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Pool", meta = (WorldContext = "WorldContextObject"))
	static AActor* AcquireXPGem(UObject* WorldContextObject, TSubclassOf<AActor> GemClass, FTransform SpawnTransform);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Pool", meta = (WorldContext = "WorldContextObject"))
	static AActor* AcquireEnemyProjectile(UObject* WorldContextObject, TSubclassOf<AActor> ProjectileClass, FVector Location, FRotator Rotation);

	static bool RequestEnemyShot(UObject* WorldContextObject, TSubclassOf<AActor> ProjectileClass, const FVector& Origin, const FVector& Direction, double Speed, double Range, double HitRadius, double Damage, bool bBossShot);

	static bool ReleaseGptSkillWarning(AActor* Warning);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Pool", meta = (WorldContext = "WorldContextObject"))
	static AActor* RequestWaveEnemySpawn(UObject* WorldContextObject, TSubclassOf<AActor> EnemyClass, FTransform SpawnTransform);

	UFUNCTION(BlueprintPure, Category = "BigFish|Pool", meta = (WorldContext = "WorldContextObject"))
	static int32 GetWaveSpawnGateCount(UObject* WorldContextObject, int32 ExistingCount);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Pool", meta = (WorldContext = "WorldContextObject"))
	static void SetCombatActivationBudget(UObject* WorldContextObject, int32 PerFrame);

	UFUNCTION(BlueprintPure, Category = "BigFish|Pool", meta = (WorldContext = "WorldContextObject"))
	static int32 GetCombatActivationPendingCount(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Pool", meta = (WorldContext = "WorldContextObject"))
	static AActor* RequestDamageText(UObject* WorldContextObject, AActor* Owner, FTransform SpawnTransform, float Amount);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Pool")
	static void ReleaseOpeningProjectile(AActor* Projectile);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Pool")
	static void ReleaseXPGem(AActor* Gem);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Pool")
	static void ReleaseEnemyProjectile(AActor* Projectile);

	UFUNCTION(BlueprintPure, Category = "BigFish|Pool", meta = (WorldContext = "WorldContextObject"))
	static FString GetCombatPoolReport(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Pool")
	static bool IsCombatActorActive(AActor* Actor);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Feedback", meta = (DefaultToSelf = "Enemy"))
	static void BeginEnemyHitFlash(AActor* Enemy);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Feedback", meta = (DefaultToSelf = "Enemy"))
	static void EndEnemyHitFlash(AActor* Enemy);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Feedback", meta = (DefaultToSelf = "Enemy"))
	static void PlayEnemyHitSound(AActor* Enemy);

	UFUNCTION(BlueprintPure, Category = "BigFish|Feedback", meta = (WorldContext = "WorldContextObject"))
	static double GetEnemyHitShake(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Audio", meta = (WorldContext = "WorldContextObject"))
	static bool IsSoundAudiblyPlaying(UObject* WorldContextObject, const FString& SoundName);

	UFUNCTION(BlueprintPure, Category = "BigFish|Audio", meta = (WorldContext = "WorldContextObject"))
	static int32 GetAudibleSoundCount(UObject* WorldContextObject);

	static bool NextEnemyHitSpark(UWorld* World, uint64 InSerial, FVector& OutLocation, double& OutTime, uint64& OutSerial);

	static uint64 GetEnemyHitSparkSerial();

	static void LogHitFxOnce(UWorld* World, const TCHAR* Key);
};
