#pragma once

#include "CoreMinimal.h"
#include "InputCoreTypes.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "BigFishRunLibrary.generated.h"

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

	UFUNCTION(BlueprintPure, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static bool IsCombatBlocked(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static void TickRunTimeline(UObject* WorldContextObject);

	UFUNCTION(BlueprintPure, Category = "BigFish|Run")
	static bool IsPauseToggleKey(const FKey& Key);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (WorldContext = "WorldContextObject"))
	static void RecordPerfFrame(UObject* WorldContextObject, double DeltaSeconds);

	UFUNCTION(BlueprintCallable, Category = "BigFish|Run", meta = (DefaultToSelf = "Enemy"))
	static void TickEnemy(AActor* Enemy, double DeltaSeconds);
};
