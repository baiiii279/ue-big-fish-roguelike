#include "BigFishWeaponLibrary.h"

#include "BigFishRunLibrary.h"
#include "BigFishRunUpgradeState.h"
#include "BigFishActorPool.h"
#include "BigFishWeaponBase.h"
#include "PlayerFeedbackActor.h"
#include "Components/SceneComponent.h"
#include "Engine/Engine.h"
#include "Engine/OverlapResult.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/ProjectileMovementComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"
#include "TimerManager.h"
#include "UObject/UnrealType.h"

namespace
{
	UWorld* WorldOf(const UObject* WorldContextObject)
	{
		return GEngine ? GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::LogAndReturnNull) : nullptr;
	}

	constexpr int32 LifeReplyCardId = 13;

	bool ReadDoubleField(const UObject* Object, const TCHAR* Field, double& OutValue)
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

	bool WriteDoubleField(UObject* Object, const TCHAR* Field, double Value)
	{
		if (!Object)
		{
			return false;
		}

		if (FDoubleProperty* DoubleProperty = FindFProperty<FDoubleProperty>(Object->GetClass(), Field))
		{
			DoubleProperty->SetPropertyValue_InContainer(Object, Value);
			return true;
		}

		if (FFloatProperty* FloatProperty = FindFProperty<FFloatProperty>(Object->GetClass(), Field))
		{
			FloatProperty->SetPropertyValue_InContainer(Object, static_cast<float>(Value));
			return true;
		}

		return false;
	}

	bool ReadIntField(const UObject* Object, const TCHAR* Field, int32& OutValue)
	{
		if (!Object)
		{
			return false;
		}

		if (const FIntProperty* IntProperty = FindFProperty<FIntProperty>(Object->GetClass(), Field))
		{
			OutValue = IntProperty->GetPropertyValue_InContainer(Object);
			return true;
		}

		return false;
	}

	int32 ReadWeaponChoice(const UWorld* World)
	{
		UGameInstance* GameInstance = World ? World->GetGameInstance() : nullptr;
		int32 Choice = 0;
		ReadIntField(GameInstance, TEXT("StartWeaponId"), Choice);
		return Choice;
	}

	bool ReadBoolField(const UObject* Object, const TCHAR* Field, bool& bOutValue)
	{
		if (!Object)
		{
			return false;
		}

		if (const FBoolProperty* BoolProperty = FindFProperty<FBoolProperty>(Object->GetClass(), Field))
		{
			bOutValue = BoolProperty->GetPropertyValue_InContainer(Object);
			return true;
		}

		return false;
	}

	bool WriteBoolField(UObject* Object, const TCHAR* Field, bool Value)
	{
		if (!Object)
		{
			return false;
		}

		if (FBoolProperty* BoolProperty = FindFProperty<FBoolProperty>(Object->GetClass(), Field))
		{
			BoolProperty->SetPropertyValue_InContainer(Object, Value);
			return true;
		}

		return false;
	}

	double ReadBladeDamageBonus(const AGameModeBase* GameMode)
	{
		double Bonus = 0.0;
		ReadDoubleField(GameMode, TEXT("BladeDamageBonus"), Bonus);
		double SharpBonus = 0.0;
		ReadDoubleField(GameMode, TEXT("RunDamageBonus"), SharpBonus);
		return Bonus + SharpBonus;
	}

	double ReadWeaponDamageBonus(const AGameModeBase* GameMode, int32 Choice)
	{
		double Bonus = 0.0;
		ReadDoubleField(GameMode, Choice == 1 ? TEXT("BladeDamageBonus") : TEXT("RunDamageBonus"), Bonus);
		return Bonus;
	}

	const UObject* ReadConfigCDO(const AGameModeBase* GameMode)
	{
		if (!GameMode)
		{
			return nullptr;
		}

		const FObjectPropertyBase* ConfigClassProperty = FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("GameConfigClass"));
		if (!ConfigClassProperty)
		{
			return nullptr;
		}

		const UClass* ConfigClass = Cast<UClass>(ConfigClassProperty->GetObjectPropertyValue_InContainer(GameMode));
		return ConfigClass ? ConfigClass->GetDefaultObject() : nullptr;
	}

	double ReadWeaponDamageUpgradeStep(const AGameModeBase* GameMode, int32 Choice)
	{
		double Step = 0.0;
		ReadDoubleField(ReadConfigCDO(GameMode), Choice == 1 ? TEXT("UpgradeBladeDamageBonus") : TEXT("UpgradeRunDamageBonus"), Step);
		return Step;
	}

	void ApplyBladeDamage(UWorld* World, const APawn* Owner, double Damage)
	{
		if (!World || !Owner)
		{
			return;
		}

		for (TActorIterator<AWeaponBase> It(World); It; ++It)
		{
			if (It->GetOwner() == Owner)
			{
				It->WeaponDamage = static_cast<float>(Damage);
			}
		}
	}

	float ReadConfigFloat(const UObject* ConfigCDO, const TCHAR* Field, bool& bOutOk)
	{
		double Value = 0.0;
		if (ReadDoubleField(ConfigCDO, Field, Value))
		{
			return static_cast<float>(Value);
		}

		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: %s has no field %s"), *ConfigCDO->GetClass()->GetName(), Field);
		bOutOk = false;
		return 0.0f;
	}

	int32 ReadConfigInt(const UObject* ConfigCDO, const TCHAR* Field, bool& bOutOk)
	{
		int32 Value = 0;
		if (ReadIntField(ConfigCDO, Field, Value))
		{
			return Value;
		}

		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: %s has no field %s"), *ConfigCDO->GetClass()->GetName(), Field);
		bOutOk = false;
		return 0;
	}

	bool WriteIntField(UObject* Object, const TCHAR* Field, int32 Value)
	{
		if (!Object)
		{
			return false;
		}

		if (FIntProperty* IntProperty = FindFProperty<FIntProperty>(Object->GetClass(), Field))
		{
			IntProperty->SetPropertyValue_InContainer(Object, Value);
			return true;
		}

		return false;
	}

	void CollectOwnedBlades(UWorld* World, const APawn* Owner, TArray<AWeaponBase*>& OutBlades)
	{
		if (!World || !Owner)
		{
			return;
		}

		for (TActorIterator<AWeaponBase> It(World); It; ++It)
		{
			if (It->GetOwner() == Owner)
			{
				OutBlades.Add(*It);
			}
		}
	}

	FVector ReadCurrentFacing(const APawn* Owner)
	{
		if (const FStructProperty* Property = FindFProperty<FStructProperty>(Owner->GetClass(), TEXT("CurrentYawRot")))
		{
			if (Property->Struct && Property->Struct->GetFName() == FName(TEXT("Rotator")))
			{
				return Property->ContainerPtrToValuePtr<FRotator>(Owner)->Vector();
			}
		}
		return Owner->GetActorForwardVector();
	}

	void ArrangeBladeOrbits(const TArray<AWeaponBase*>& Blades)
	{
		const int32 Total = Blades.Num();
		for (int32 Index = 0; Index < Total; ++Index)
		{
			Blades[Index]->SlotAngle = 360.0f / static_cast<float>(Total) * Index;
			Blades[Index]->OrbitAngle = 0.0f;
		}
	}

	void ApplyBladeOrbit(UWorld* World, const APawn* Owner, double AngularBonus, double RadiusBonus)
	{
		const UObject* ConfigCDO = ReadConfigCDO(World ? UGameplayStatics::GetGameMode(World) : nullptr);
		double BaseAngular = 0.0;
		double BaseRadius = 0.0;
		ReadDoubleField(ConfigCDO, TEXT("OrbitBladeAngularSpeed"), BaseAngular);
		ReadDoubleField(ConfigCDO, TEXT("OrbitBladeRadius"), BaseRadius);

		TArray<AWeaponBase*> Blades;
		CollectOwnedBlades(World, Owner, Blades);
		for (AWeaponBase* Blade : Blades)
		{
			Blade->OrbitAngularSpeed = static_cast<float>(BaseAngular + AngularBonus);
			Blade->OrbitRadius = static_cast<float>(BaseRadius + RadiusBonus);
		}
		ArrangeBladeOrbits(Blades);
	}

	int32 ReadUpgradeMaxLevel(const UObject* ConfigCDO)
	{
		int32 MaxLevel = 0;
		ReadIntField(ConfigCDO, TEXT("MaxUpgradeLevel"), MaxLevel);
		return MaxLevel;
	}

	struct FPeriodicHealConfig
	{
		double Interval = 0.0;
		double Amount = 0.0;
		int32 MaxStacks = 0;

		bool IsValid() const
		{
			return UBigFishRunLibrary::IsValidPeriodicHeal(Interval, Amount) && MaxStacks > 0;
		}
	};

	bool ReadPeriodicHealConfig(const UObject* ConfigCDO, const TCHAR* IntervalField, const TCHAR* AmountField, const TCHAR* MaxStacksField, FPeriodicHealConfig& OutConfig)
	{
		OutConfig = FPeriodicHealConfig();
		return ReadDoubleField(ConfigCDO, IntervalField, OutConfig.Interval)
			&& ReadDoubleField(ConfigCDO, AmountField, OutConfig.Amount)
			&& ReadIntField(ConfigCDO, MaxStacksField, OutConfig.MaxStacks)
			&& OutConfig.IsValid();
	}

	bool ReadLifeReplyHealConfig(const UObject* ConfigCDO, FPeriodicHealConfig& OutConfig)
	{
		return ReadPeriodicHealConfig(ConfigCDO, TEXT("UpgradeLifeReplyInterval"), TEXT("UpgradeLifeReplyAmount"), TEXT("UpgradeLifeReplyMaxStacks"), OutConfig);
	}

	bool ReadTowerRegenHealConfig(const UObject* ConfigCDO, FPeriodicHealConfig& OutConfig)
	{
		return ReadPeriodicHealConfig(ConfigCDO, TEXT("TowerBuffRegenInterval"), TEXT("TowerBuffRegenAmount"), TEXT("TowerBuffRegenMaxStacks"), OutConfig);
	}

	bool IsBaseAttributeCard(int32 CardId)
	{
		return CardId == 0 || CardId == 1 || CardId == 2 || CardId == 10 || CardId == 11 || CardId == 12;
	}

	int32 ReadLifeReplyMaxStacks(const UObject* ConfigCDO)
	{
		int32 MaxStacks = 0;
		return ReadIntField(ConfigCDO, TEXT("UpgradeLifeReplyMaxStacks"), MaxStacks) && MaxStacks > 0 ? MaxStacks : 0;
	}

	int32 ReadCardLevel(UWorld* World, AGameModeBase* GameMode, int32 CardId)
	{
		const UObject* ConfigCDO = ReadConfigCDO(GameMode);
		if (!World || !GameMode || !ConfigCDO)
		{
			return 0;
		}

		if (IsBaseAttributeCard(CardId) || CardId == LifeReplyCardId)
		{
			const UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>();
			return State ? FMath::Max(0, State->GetCardLevel(CardId)) : 0;
		}

		switch (CardId)
		{
		case 3:
		{
			int32 Step = 0;
			int32 Count = 0;
			if (!ReadIntField(ConfigCDO, TEXT("UpgradeMultiShotAdd"), Step) || Step <= 0
				|| !ReadIntField(GameMode, TEXT("RunMultiShotCount"), Count))
			{
				return 0;
			}

			return Count / Step;
		}
		case 4:
		{
			const UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>();
			return State ? FMath::Max(0, State->GetCardLevel(4)) : 0;
		}
		case 5:
		{
			int32 Level = 0;
			ReadIntField(GameMode, TEXT("RunSpreadLevel"), Level);
			return Level;
		}
		case 6:
		{
			int32 Level = 0;
			ReadIntField(GameMode, TEXT("RunShockwaveLevel"), Level);
			return FMath::Max(0, Level);
		}
		case 7:
		{
			int32 Level = 0;
			ReadIntField(GameMode, TEXT("RunSplitLevel"), Level);
			return FMath::Max(0, Level);
		}
		case 8:
		{
			double Step = 0.0;
			double Bonus = 0.0;
			if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeBladeSpeedAdd"), Step) || Step <= 0.0
				|| !ReadDoubleField(GameMode, TEXT("RunBladeSpeedBonus"), Bonus))
			{
				return 0;
			}

			return FMath::TruncToInt(Bonus / Step);
		}
		case 9:
		{
			double Step = 0.0;
			double Bonus = 0.0;
			if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeBladeRadiusAdd"), Step) || Step <= 0.0
				|| !ReadDoubleField(GameMode, TEXT("RunBladeRadiusBonus"), Bonus))
			{
				return 0;
			}

			return FMath::TruncToInt(Bonus / Step);
		}
		default:
			return 0;
		}
	}

	double ReadCardWeight(const UObject* ConfigCDO, int32 CardId)
	{
		static const TCHAR* Fields[] = {
			TEXT("UpgradeWeightDamage"),
			TEXT("UpgradeWeightHealth"),
			TEXT("UpgradeWeightSpeed"),
			TEXT("UpgradeWeightMultiShot"),
			TEXT("UpgradeWeightBlade"),
			TEXT("UpgradeWeightSpread"),
			TEXT("UpgradeWeightShockwave"),
			TEXT("UpgradeWeightSplit"),
			TEXT("UpgradeWeightBladeSpeed"),
			TEXT("UpgradeWeightBladeRadius"),
			TEXT("UpgradeWeightFireRate"),
			TEXT("UpgradeWeightProjectileSpeed"),
			TEXT("UpgradeWeightLifesteal"),
			TEXT("UpgradeWeightLifeReply")
		};

		if (CardId < 0 || CardId >= UE_ARRAY_COUNT(Fields))
		{
			return 0.0;
		}

		double Weight = 0.0;
		ReadDoubleField(ConfigCDO, Fields[CardId], Weight);
		return FMath::Max(0.0, Weight);
	}

	double LifestealPerSecondForFraction(UWorld* World, AGameModeBase* GameMode, const UObject* ConfigCDO, double Fraction)
	{
		double PerHitCap = 0.0;
		double PerSecondCap = 0.0;
		if (!World || !GameMode || !ConfigCDO || Fraction <= 0.0
			|| !ReadDoubleField(ConfigCDO, TEXT("LifestealPerHitCap"), PerHitCap)
			|| !ReadDoubleField(ConfigCDO, TEXT("LifestealPerSecondCap"), PerSecondCap)
			|| PerHitCap <= 0.0 || PerSecondCap <= 0.0)
		{
			return 0.0;
		}

		double Total = 0.0;
		if (ReadWeaponChoice(World) == 1)
		{
			TArray<AWeaponBase*> Blades;
			CollectOwnedBlades(World, UGameplayStatics::GetPlayerPawn(World, 0), Blades);
			if (Blades.Num() > 0)
			{
				for (const AWeaponBase* Blade : Blades)
				{
					const double Damage = Blade ? FMath::Max(0.0, static_cast<double>(Blade->WeaponDamage)) : 0.0;
					const double Interval = Blade ? static_cast<double>(Blade->HitInterval) : 0.0;
					if (Damage > 0.0 && Interval > 0.0)
					{
						Total += FMath::Min(PerHitCap, Damage * Fraction) / Interval;
					}
				}
			}
			else
			{
				double BaseDamage = 0.0;
				double HitInterval = 0.0;
				int32 Count = 0;
				if (ReadDoubleField(ConfigCDO, TEXT("OrbitBladeDamage"), BaseDamage)
					&& ReadDoubleField(ConfigCDO, TEXT("OrbitBladeHitInterval"), HitInterval)
					&& ReadIntField(ConfigCDO, TEXT("OrbitBladeCount"), Count)
					&& HitInterval > 0.0 && Count > 0)
				{
					const double Damage = BaseDamage + ReadBladeDamageBonus(GameMode);
					if (Damage > 0.0)
					{
						Total = FMath::Max(0, Count) * FMath::Min(PerHitCap, Damage * Fraction) / HitInterval;
					}
				}
			}
		}
		else
		{
			double BaseDamage = 0.0;
			double SplitScale = 0.0;
			int32 MultiShot = 0;
			int32 SplitCount = 0;
			int32 SplitLevel = 0;
			if (ReadDoubleField(ConfigCDO, TEXT("OpeningProjectileDamage"), BaseDamage)
				&& ReadDoubleField(ConfigCDO, TEXT("UpgradeSplitDamageScale"), SplitScale)
				&& ReadIntField(GameMode, TEXT("RunMultiShotCount"), MultiShot)
				&& ReadIntField(ConfigCDO, TEXT("UpgradeSplitCount"), SplitCount)
				&& ReadIntField(GameMode, TEXT("RunSplitLevel"), SplitLevel))
			{
				const double Damage = BaseDamage + ReadWeaponDamageBonus(GameMode, 0);
				const double Interval = UBigFishWeaponLibrary::GetRunFireInterval(World);
				if (Damage > 0.0 && Interval > 0.0)
				{
					const double ChildCount = static_cast<double>(FMath::Max(0, SplitCount) * FMath::Max(0, SplitLevel));
					const double MainHeal = FMath::Min(PerHitCap, Damage * Fraction);
					const double ChildHeal = FMath::Min(PerHitCap, Damage * FMath::Max(0.0, SplitScale) * Fraction);
					Total = (1.0 + FMath::Max(0, MultiShot)) * (MainHeal + ChildCount * ChildHeal) / Interval;
				}
			}
		}

		return FMath::Min(PerSecondCap, Total);
	}

	bool CardStillProvidesBenefit(UWorld* World, AGameModeBase* GameMode, const UObject* ConfigCDO, int32 CardId)
	{
		if (!World || !GameMode || !ConfigCDO)
		{
			return false;
		}

		double Value = 0.0;
		int32 Count = 0;
		switch (CardId)
		{
		case 0:
			return ReadWeaponDamageUpgradeStep(GameMode, ReadWeaponChoice(World)) > 0.0;
		case 1:
			return ReadDoubleField(ConfigCDO, TEXT("UpgradeMaxHealthAdd"), Value) && Value > 0.0;
		case 2:
			return ReadDoubleField(ConfigCDO, TEXT("UpgradeMoveSpeedAdd"), Value) && Value > 0.0;
		case 3:
			return ReadIntField(ConfigCDO, TEXT("UpgradeMultiShotAdd"), Count) && Count > 0;
		case 4:
			return ReadIntField(ConfigCDO, TEXT("UpgradeBladeAdd"), Count) && Count > 0;
		case 5:
		{
			int32 MultiShot = 0;
			return ReadIntField(GameMode, TEXT("RunMultiShotCount"), MultiShot) && MultiShot > 0
				&& ReadDoubleField(ConfigCDO, TEXT("UpgradeSpreadAdd"), Value) && Value > 0.0;
		}
		case 6:
		{
			double Radius = 0.0;
			double Cooldown = 0.0;
			return ReadDoubleField(ConfigCDO, TEXT("UpgradeShockwaveDamage"), Value)
				&& ReadDoubleField(ConfigCDO, TEXT("UpgradeShockwaveRadius"), Radius)
				&& ReadDoubleField(ConfigCDO, TEXT("UpgradeShockwaveCooldown"), Cooldown)
				&& Value > 0.0 && Radius > 0.0 && Cooldown > 0.0;
		}
		case 7:
		{
			double Scale = 0.0;
			return ReadIntField(ConfigCDO, TEXT("UpgradeSplitCount"), Count) && Count > 0
				&& ReadDoubleField(ConfigCDO, TEXT("UpgradeSplitDamageScale"), Scale) && Scale > 0.0;
		}
		case 8:
			return ReadDoubleField(ConfigCDO, TEXT("UpgradeBladeSpeedAdd"), Value) && Value > 0.0;
		case 9:
			return ReadDoubleField(ConfigCDO, TEXT("UpgradeBladeRadiusAdd"), Value) && Value > 0.0;
		case 10:
		{
			double BaseInterval = 0.0;
			double FireRateAdd = 0.0;
			double MinInterval = 0.0;
			if (!ReadDoubleField(ConfigCDO, TEXT("PlayerFireInterval"), BaseInterval)
				|| !ReadDoubleField(ConfigCDO, TEXT("UpgradeFireRateAdd"), FireRateAdd)
				|| !ReadDoubleField(ConfigCDO, TEXT("PlayerFireIntervalMin"), MinInterval)
				|| BaseInterval <= 0.0 || FireRateAdd <= 0.0 || MinInterval <= 0.0)
			{
				return false;
			}
			const int32 Level = ReadCardLevel(World, GameMode, 10);
			const UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>();
			double TowerPct = 0.0;
			ReadDoubleField(ConfigCDO, TEXT("TowerBuffAttackSpeedPct"), TowerPct);
			const double TowerFactor = TowerPct > 0.0 && State && State->TowerBuffAttackSpeedStacks > 0
				? FMath::Pow(1.0 + TowerPct, static_cast<double>(State->TowerBuffAttackSpeedStacks))
				: 1.0;
			const double Current = FMath::Max(MinInterval, BaseInterval / ((1.0 + FireRateAdd * Level) * TowerFactor));
			const double Next = FMath::Max(MinInterval, BaseInterval / ((1.0 + FireRateAdd * (Level + 1)) * TowerFactor));
			return Next < Current - 1e-9;
		}
		case 11:
			return ReadDoubleField(ConfigCDO, TEXT("OpeningProjectileSpeed"), Value) && Value > 0.0
				&& ReadDoubleField(ConfigCDO, TEXT("UpgradeProjectileSpeedAdd"), Value) && Value > 0.0;
		case 12:
		{
			double LifestealAdd = 0.0;
			if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeLifestealAdd"), LifestealAdd) || LifestealAdd <= 0.0)
			{
				return false;
			}
			const int32 Level = ReadCardLevel(World, GameMode, 12);
			const UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>();
			double TowerPct = 0.0;
			ReadDoubleField(ConfigCDO, TEXT("TowerBuffLifestealPct"), TowerPct);
			const double TowerFraction = State && State->TowerBuffLifestealStacks > 0
				? FMath::Max(0.0, TowerPct) * FMath::Max(0, State->TowerBuffLifestealStacks)
				: 0.0;
			const double Current = LifestealPerSecondForFraction(World, GameMode, ConfigCDO, LifestealAdd * Level + TowerFraction);
			const double Next = LifestealPerSecondForFraction(World, GameMode, ConfigCDO, LifestealAdd * (Level + 1) + TowerFraction);
			return Next > Current + 1e-9;
		}
		case 13:
		{
			FPeriodicHealConfig HealConfig;
			return ReadLifeReplyHealConfig(ConfigCDO, HealConfig);
		}
		default:
			return false;
		}
	}

	bool IsCardAvailable(int32 Choice, int32 CardId)
	{
		if (CardId < 0 || CardId > LifeReplyCardId)
		{
			return false;
		}

		if (CardId == 3 || CardId == 5 || CardId == 6 || CardId == 7 || CardId == 10 || CardId == 11)
		{
			return Choice == 0;
		}

		if (CardId == 4 || CardId == 8 || CardId == 9)
		{
			return Choice == 1;
		}

		return true;
	}

	FText CardTitle(int32 CardId)
	{
		switch (CardId)
		{
		case 0:
			return FText::FromString(TEXT("伤害强化"));
		case 1:
			return FText::FromString(TEXT("生命强化"));
		case 2:
			return FText::FromString(TEXT("移速强化"));
		case 3:
			return FText::FromString(TEXT("多重射击"));
		case 4:
			return FText::FromString(TEXT("环绕刃 +1"));
		case 5:
			return FText::FromString(TEXT("扩散"));
		case 6:
			return FText::FromString(TEXT("冲击波"));
		case 7:
			return FText::FromString(TEXT("裂变飞弹"));
		case 8:
			return FText::FromString(TEXT("刃转速"));
		case 9:
			return FText::FromString(TEXT("刃范围"));
		case 10:
			return FText::FromString(TEXT("攻速强化"));
		case 11:
			return FText::FromString(TEXT("弹速强化"));
		case 12:
			return FText::FromString(TEXT("吸血强化"));
		case 13:
			return FText::FromString(TEXT("生命回复"));
		default:
			return FText::FromString(TEXT("未知强化"));
		}
	}

	FString FormatStep(double Value)
	{
		return FString::Printf(TEXT("%g"), Value);
	}

	FText CardDescription(int32 CardId, const UObject* ConfigCDO, double DamageStep)
	{
		double Value = 0.0;
		int32 Count = 0;
		switch (CardId)
		{
		case 0:
			return FText::FromString(FString::Printf(TEXT("武器伤害 +%s／级"), *FormatStep(DamageStep)));
		case 1:
			ReadDoubleField(ConfigCDO, TEXT("UpgradeMaxHealthAdd"), Value);
			return FText::FromString(FString::Printf(TEXT("生命上限 +%s／级"), *FormatStep(Value)));
		case 2:
			ReadDoubleField(ConfigCDO, TEXT("UpgradeMoveSpeedAdd"), Value);
			return FText::FromString(FString::Printf(TEXT("移动速度 +%s／级"), *FormatStep(Value)));
		case 3:
			ReadIntField(ConfigCDO, TEXT("UpgradeMultiShotAdd"), Count);
			return FText::FromString(FString::Printf(TEXT("每次射击多发 %d 颗"), Count));
		case 4:
			ReadIntField(ConfigCDO, TEXT("UpgradeBladeAdd"), Count);
			return FText::FromString(FString::Printf(TEXT("环绕刃 +%d 把"), Count));
		case 5:
			ReadDoubleField(ConfigCDO, TEXT("UpgradeSpreadAdd"), Value);
			return FText::FromString(FString::Printf(TEXT("弹道扩散 +%s 度／级"), *FormatStep(Value)));
		case 6:
		{
			double Cooldown = 0.0;
			ReadDoubleField(ConfigCDO, TEXT("UpgradeShockwaveDamage"), Value);
			ReadDoubleField(ConfigCDO, TEXT("UpgradeShockwaveCooldown"), Cooldown);
			return FText::FromString(FString::Printf(TEXT("每 %s 秒释放冲击波，伤害 %s×等级"), *FormatStep(Cooldown), *FormatStep(Value)));
		}
		case 7:
			ReadIntField(ConfigCDO, TEXT("UpgradeSplitCount"), Count);
			return FText::FromString(FString::Printf(TEXT("命中后分裂 %d 颗小弹／级"), Count));
		case 8:
			ReadDoubleField(ConfigCDO, TEXT("UpgradeBladeSpeedAdd"), Value);
			return FText::FromString(FString::Printf(TEXT("环绕刃转速 +%s／级"), *FormatStep(Value)));
		case 9:
			ReadDoubleField(ConfigCDO, TEXT("UpgradeBladeRadiusAdd"), Value);
			return FText::FromString(FString::Printf(TEXT("环绕刃范围 +%s／级"), *FormatStep(Value)));
		case 10:
		{
			double MinInterval = 0.0;
			ReadDoubleField(ConfigCDO, TEXT("UpgradeFireRateAdd"), Value);
			ReadDoubleField(ConfigCDO, TEXT("PlayerFireIntervalMin"), MinInterval);
			return FText::FromString(FString::Printf(TEXT("攻速 +%s／级，开火间隔下限 %s 秒"), *FormatStep(Value), *FormatStep(MinInterval)));
		}
		case 11:
			ReadDoubleField(ConfigCDO, TEXT("UpgradeProjectileSpeedAdd"), Value);
			return FText::FromString(FString::Printf(TEXT("子弹速度 +%s／级"), *FormatStep(Value)));
		case 12:
		{
			double PerHitCap = 0.0;
			double PerSecondCap = 0.0;
			ReadDoubleField(ConfigCDO, TEXT("UpgradeLifestealAdd"), Value);
			ReadDoubleField(ConfigCDO, TEXT("LifestealPerHitCap"), PerHitCap);
			ReadDoubleField(ConfigCDO, TEXT("LifestealPerSecondCap"), PerSecondCap);
			return FText::FromString(FString::Printf(TEXT("吸血 +%.1f%%/级，单次上限 %.1f 点，每秒上限 %.1f 点"), Value * 100.0, PerHitCap, PerSecondCap));
		}
		case 13:
		{
			double Interval = 0.0;
			double Amount = 0.0;
			ReadDoubleField(ConfigCDO, TEXT("UpgradeLifeReplyInterval"), Interval);
			ReadDoubleField(ConfigCDO, TEXT("UpgradeLifeReplyAmount"), Amount);
			return FText::FromString(FString::Printf(TEXT("每 %s 秒回复 %s 点生命，仅限一次"), *FormatStep(Interval), *FormatStep(Amount)));
		}
		default:
			return FText::FromString(TEXT("未知强化"));
		}
	}

	bool WriteStringField(UObject* Object, const TCHAR* Field, const FString& Value)
	{
		if (!Object)
		{
			return false;
		}

		FStrProperty* StrProperty = FindFProperty<FStrProperty>(Object->GetClass(), Field);
		if (!StrProperty)
		{
			return false;
		}

		StrProperty->SetPropertyValue_InContainer(Object, Value);
		return true;
	}

	bool WriteOptionComponent(UObject* GameMode, const TCHAR* Field, int32 CardId, const FText& Title, const FText& Description, int32 CurrentLevel, int32 MaxLevel)
	{
		if (!GameMode)
		{
			return false;
		}

		FObjectProperty* OptionProperty = FindFProperty<FObjectProperty>(GameMode->GetClass(), Field);
		UObject* Option = OptionProperty ? OptionProperty->GetObjectPropertyValue_InContainer(GameMode) : nullptr;
		if (!Option)
		{
			UE_LOG(LogTemp, Error, TEXT("FillUpgradeOptions: %s has no option component %s"), *GameMode->GetClass()->GetName(), Field);
			return false;
		}

		const bool bOk = WriteIntField(Option, TEXT("optionId"), CardId)
			&& WriteIntField(Option, TEXT("currentLv"), CurrentLevel)
			&& WriteIntField(Option, TEXT("maxLv"), MaxLevel)
			&& WriteStringField(Option, TEXT("title"), Title.ToString())
			&& WriteStringField(Option, TEXT("description"), Description.ToString());
		if (!bOk)
		{
			UE_LOG(LogTemp, Error, TEXT("FillUpgradeOptions: %s is missing option fields"), *GetNameSafe(Option));
		}
		return bOk;
	}

	bool ReadIntFieldLoose(const UObject* Object, const TCHAR* Field, int32& OutValue)
	{
		if (ReadIntField(Object, Field, OutValue))
		{
			return true;
		}

		double Value = 0.0;
		if (ReadDoubleField(Object, Field, Value))
		{
			OutValue = FMath::RoundToInt(Value);
			return true;
		}

		return false;
	}

	const TCHAR* TowerBuffWeightField(int32 BuffId)
	{
		switch (BuffId)
		{
		case 0:
			return TEXT("TowerBuffWeightDamage");
		case 1:
			return TEXT("TowerBuffWeightAttackSpeed");
		case 2:
			return TEXT("TowerBuffWeightLifesteal");
		case 3:
			return TEXT("TowerBuffWeightMoveSpeed");
		case 4:
			return TEXT("TowerBuffWeightHealth");
		case 5:
			return TEXT("TowerBuffWeightEvolution");
		case 6:
			return TEXT("TowerBuffWeightRegen");
		default:
			return nullptr;
		}
	}

	double ReadTowerDamageMultiplier(const UObject* ConfigCDO, const UBigFishRunUpgradeState* State)
	{
		if (!ConfigCDO || !State || State->TowerBuffDamageStacks <= 0)
		{
			return 1.0;
		}

		double Pct = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("TowerBuffDamagePct"), Pct) || Pct <= 0.0)
		{
			return 1.0;
		}

		return FMath::Pow(1.0 + Pct, static_cast<double>(State->TowerBuffDamageStacks));
	}

	bool IsTowerBuffAvailable(const UObject* ConfigCDO, const UBigFishRunUpgradeState* State, int32 BuffId, int32 Choice)
	{
		const TCHAR* WeightField = TowerBuffWeightField(BuffId);
		if (!ConfigCDO || !WeightField)
		{
			return false;
		}

		double Weight = 0.0;
		if (!ReadDoubleField(ConfigCDO, WeightField, Weight) || Weight <= 0.0)
		{
			return false;
		}

		double Value = 0.0;
		switch (BuffId)
		{
		case 0:
			return ReadDoubleField(ConfigCDO, TEXT("TowerBuffDamagePct"), Value) && Value > 0.0;
		case 1:
			if (!ReadDoubleField(ConfigCDO, TEXT("TowerBuffAttackSpeedPct"), Value) || Value <= 0.0
				|| !ReadDoubleField(ConfigCDO, TEXT("PlayerFireIntervalMin"), Value) || Value <= 0.0)
			{
				return false;
			}
			return Choice == 1
				? ReadDoubleField(ConfigCDO, TEXT("OrbitBladeHitInterval"), Value) && Value > 0.0
				: ReadDoubleField(ConfigCDO, TEXT("PlayerFireInterval"), Value) && Value > 0.0;
		case 2:
			return ReadDoubleField(ConfigCDO, TEXT("TowerBuffLifestealPct"), Value) && Value > 0.0
				&& ReadDoubleField(ConfigCDO, TEXT("LifestealPerHitCap"), Value) && Value > 0.0
				&& ReadDoubleField(ConfigCDO, TEXT("LifestealPerSecondCap"), Value) && Value > 0.0;
		case 3:
			return ReadDoubleField(ConfigCDO, TEXT("TowerBuffMoveSpeedPct"), Value) && Value > 0.0;
		case 4:
			return ReadDoubleField(ConfigCDO, TEXT("TowerBuffHealthAdd"), Value) && Value > 0.0;
		case 5:
		{
			int32 Extra = 0;
			return Choice == 1
				? ReadIntFieldLoose(ConfigCDO, TEXT("TowerBuffExtraBlades"), Extra) && Extra > 0
				: ReadIntFieldLoose(ConfigCDO, TEXT("TowerBuffExtraProjectiles"), Extra) && Extra > 0;
		}
		case 6:
		{
			FPeriodicHealConfig HealConfig;
			return State
				&& ReadTowerRegenHealConfig(ConfigCDO, HealConfig)
				&& State->GetTowerBuffStacks(6) < HealConfig.MaxStacks;
		}
		default:
			return false;
		}
	}

	FText TowerBuffTitle(int32 BuffId)
	{
		switch (BuffId)
		{
		case 0:
			return FText::FromString(TEXT("强攻"));
		case 1:
			return FText::FromString(TEXT("急速"));
		case 2:
			return FText::FromString(TEXT("嗜血"));
		case 3:
			return FText::FromString(TEXT("疾行"));
		case 4:
			return FText::FromString(TEXT("健体"));
		case 5:
			return FText::FromString(TEXT("武器进化"));
		case 6:
			return FText::FromString(TEXT("回春"));
		default:
			return FText::FromString(TEXT("未知塔奖励"));
		}
	}

	FText TowerBuffDescription(int32 BuffId, const UObject* ConfigCDO, int32 Choice)
	{
		double Value = 0.0;
		int32 Count = 0;
		switch (BuffId)
		{
		case 0:
			ReadDoubleField(ConfigCDO, TEXT("TowerBuffDamagePct"), Value);
			return FText::FromString(FString::Printf(TEXT("武器伤害 +%s%%／层，乘算叠加"), *FormatStep(Value * 100.0)));
		case 1:
			ReadDoubleField(ConfigCDO, TEXT("TowerBuffAttackSpeedPct"), Value);
			return FText::FromString(FString::Printf(TEXT("攻速 +%s%%／层，乘算叠加"), *FormatStep(Value * 100.0)));
		case 2:
			ReadDoubleField(ConfigCDO, TEXT("TowerBuffLifestealPct"), Value);
			return FText::FromString(FString::Printf(TEXT("吸血 +%.1f%%/层，加法叠加"), Value * 100.0));
		case 3:
			ReadDoubleField(ConfigCDO, TEXT("TowerBuffMoveSpeedPct"), Value);
			return FText::FromString(FString::Printf(TEXT("移速 +%s%%／层，加法叠加"), *FormatStep(Value * 100.0)));
		case 4:
			ReadDoubleField(ConfigCDO, TEXT("TowerBuffHealthAdd"), Value);
			return FText::FromString(FString::Printf(TEXT("生命上限与当前生命 +%s／层"), *FormatStep(Value)));
		case 5:
			if (Choice == 1)
			{
				ReadIntFieldLoose(ConfigCDO, TEXT("TowerBuffExtraBlades"), Count);
				return FText::FromString(FString::Printf(TEXT("环绕刃每层额外 +%d 把"), Count));
			}
			ReadIntFieldLoose(ConfigCDO, TEXT("TowerBuffExtraProjectiles"), Count);
			return FText::FromString(FString::Printf(TEXT("导弹每层额外 +%d 发"), Count));
		case 6:
		{
			double Interval = 0.0;
			double Amount = 0.0;
			ReadDoubleField(ConfigCDO, TEXT("TowerBuffRegenInterval"), Interval);
			ReadDoubleField(ConfigCDO, TEXT("TowerBuffRegenAmount"), Amount);
			return FText::FromString(FString::Printf(TEXT("每 %s 秒回复 %s 点生命，仅限一次"), *FormatStep(Interval), *FormatStep(Amount)));
		}
		default:
			return FText::FromString(TEXT("未知塔奖励"));
		}
	}

	bool RefreshOrbitBladeAttackSpeed(UWorld* World, const UObject* ConfigCDO, const UBigFishRunUpgradeState* State)
	{
		if (!World || !ConfigCDO || !State || State->TowerBuffAttackSpeedStacks <= 0)
		{
			return false;
		}

		double BaseInterval = 0.0;
		double MinInterval = 0.0;
		double Pct = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("OrbitBladeHitInterval"), BaseInterval)
			|| !ReadDoubleField(ConfigCDO, TEXT("PlayerFireIntervalMin"), MinInterval)
			|| !ReadDoubleField(ConfigCDO, TEXT("TowerBuffAttackSpeedPct"), Pct)
			|| BaseInterval <= 0.0 || MinInterval <= 0.0 || Pct <= 0.0)
		{
			return false;
		}

		const double Factor = FMath::Pow(1.0 + Pct, static_cast<double>(State->TowerBuffAttackSpeedStacks));
		const float Interval = static_cast<float>(FMath::Max(MinInterval, BaseInterval / Factor));
		TArray<AWeaponBase*> Blades;
		CollectOwnedBlades(World, UGameplayStatics::GetPlayerPawn(World, 0), Blades);
		for (AWeaponBase* Blade : Blades)
		{
			Blade->HitInterval = Interval;
		}
		return Blades.Num() > 0;
	}

	bool AddOrbitBlades(UWorld* World, APawn* Owner, const UObject* ConfigCDO, int32 AddCount)
	{
		if (AddCount <= 0)
		{
			return true;
		}

		TArray<AWeaponBase*> Blades;
		CollectOwnedBlades(World, Owner, Blades);
		if (Blades.Num() == 0)
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: no orbit blade to extend"));
			return false;
		}

		AWeaponBase* Template = Blades[0];
		const int32 Total = Blades.Num() + AddCount;
		const int32 ExistingCount = Blades.Num();
		for (int32 Index = ExistingCount; Index < Total; ++Index)
		{
			const float SlotAngle = 360.0f / static_cast<float>(Total) * Index;
			const float Radians = FMath::DegreesToRadians(SlotAngle);
			const FVector Offset(FMath::Cos(Radians) * Template->OrbitRadius, FMath::Sin(Radians) * Template->OrbitRadius, 0.0f);

			FActorSpawnParameters SpawnParameters;
			SpawnParameters.Owner = Owner;
			SpawnParameters.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

			AWeaponBase* Blade = World->SpawnActor<AWeaponBase>(Template->GetClass(), Owner->GetActorLocation() + Offset, FRotator::ZeroRotator, SpawnParameters);
			if (!Blade)
			{
				UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: spawn blade %d failed"), Index);
				ArrangeBladeOrbits(Blades);
				return false;
			}

			Blade->WeaponDamage = Template->WeaponDamage;
			Blade->HitInterval = Template->HitInterval;
			Blade->OrbitRadius = Template->OrbitRadius;
			Blade->OrbitAngularSpeed = Template->OrbitAngularSpeed;
			Blade->ContactRadius = Template->ContactRadius;
			Blade->SlotAngle = SlotAngle;
			Blade->OrbitAngle = 0.0f;
			Blade->bOrbit = true;
			Blades.Add(Blade);
		}

		ArrangeBladeOrbits(Blades);
		return true;
	}
}

bool UBigFishWeaponLibrary::ApplyRunLoadout(UObject* WorldContextObject, APawn* Owner, TSubclassOf<AWeaponBase> OrbitBladeClass)
{
	UWorld* World = WorldOf(WorldContextObject);
	if (!World)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: no world from context"));
		return false;
	}

	if (!Owner)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: owner is empty"));
		return false;
	}

	AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	if (!GameMode)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: no game mode"));
		return false;
	}

	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	if (!ConfigCDO)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: GameConfigClass is empty"));
		return false;
	}

	bool bOk = true;
	const float PlayerMoveSpeed = ReadConfigFloat(ConfigCDO, TEXT("PlayerMoveSpeed"), bOk);
	if (!bOk)
	{
		return false;
	}

	FDoubleProperty* MoveSpeedProperty = FindFProperty<FDoubleProperty>(Owner->GetClass(), TEXT("MoveSpeedRef"));
	if (!MoveSpeedProperty)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: %s has no field MoveSpeedRef"), *Owner->GetClass()->GetName());
		return false;
	}

	MoveSpeedProperty->SetPropertyValue_InContainer(Owner, static_cast<double>(PlayerMoveSpeed));

	UCharacterMovementComponent* Movement = Owner->FindComponentByClass<UCharacterMovementComponent>();
	if (!Movement)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: %s has no character movement"), *Owner->GetClass()->GetName());
		return false;
	}

	Movement->MaxWalkSpeed = PlayerMoveSpeed;

	if (ReadWeaponChoice(World) != 1)
	{
		return true;
	}

	const int32 BladeCount = ReadConfigInt(ConfigCDO, TEXT("OrbitBladeCount"), bOk);
	const float BladeRadius = ReadConfigFloat(ConfigCDO, TEXT("OrbitBladeRadius"), bOk);
	const float BladeAngularSpeed = ReadConfigFloat(ConfigCDO, TEXT("OrbitBladeAngularSpeed"), bOk);
	const float BladeDamage = ReadConfigFloat(ConfigCDO, TEXT("OrbitBladeDamage"), bOk);
	const float BladeHitInterval = ReadConfigFloat(ConfigCDO, TEXT("OrbitBladeHitInterval"), bOk);
	const float BladeContactRadius = ReadConfigFloat(ConfigCDO, TEXT("OrbitBladeContactRadius"), bOk);
	if (!bOk)
	{
		return false;
	}

	if (BladeCount <= 0)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: OrbitBladeCount is %d"), BladeCount);
		return false;
	}

	if (!OrbitBladeClass)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: OrbitBladeClass is empty"));
		return false;
	}

	const float TotalDamage = BladeDamage + static_cast<float>(ReadBladeDamageBonus(GameMode));

	double SpeedBonus = 0.0;
	double RadiusBonus = 0.0;
	ReadDoubleField(GameMode, TEXT("RunBladeSpeedBonus"), SpeedBonus);
	ReadDoubleField(GameMode, TEXT("RunBladeRadiusBonus"), RadiusBonus);
	const float TotalAngularSpeed = BladeAngularSpeed + static_cast<float>(SpeedBonus);
	const float TotalRadius = BladeRadius + static_cast<float>(RadiusBonus);

	TArray<AWeaponBase*> OwnedBlades;
	for (TActorIterator<AWeaponBase> It(World); It; ++It)
	{
		if (It->GetOwner() == Owner)
		{
			It->WeaponDamage = TotalDamage;
			It->OrbitAngularSpeed = TotalAngularSpeed;
			It->OrbitRadius = TotalRadius;
			OwnedBlades.Add(*It);
		}
	}

	if (OwnedBlades.Num() > 0)
	{
		ArrangeBladeOrbits(OwnedBlades);
		return true;
	}

	for (int32 Index = 0; Index < BladeCount; ++Index)
	{
		const float SlotAngle = 360.0f / static_cast<float>(BladeCount) * Index;
		const float Radians = FMath::DegreesToRadians(SlotAngle);
		const FVector Offset(FMath::Cos(Radians) * BladeRadius, FMath::Sin(Radians) * BladeRadius, 0.0f);

		FActorSpawnParameters SpawnParameters;
		SpawnParameters.Owner = Owner;
		SpawnParameters.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

		AWeaponBase* Blade = World->SpawnActor<AWeaponBase>(OrbitBladeClass, Owner->GetActorLocation() + Offset, FRotator::ZeroRotator, SpawnParameters);
		if (!Blade)
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: spawn blade %d failed"), Index);
			return false;
		}

		Blade->WeaponDamage = TotalDamage;
		Blade->HitInterval = BladeHitInterval;
		Blade->OrbitRadius = TotalRadius;
		Blade->OrbitAngularSpeed = TotalAngularSpeed;
		Blade->ContactRadius = BladeContactRadius;
		Blade->SlotAngle = SlotAngle;
		Blade->OrbitAngle = 0.0f;
		Blade->bOrbit = true;
	}

	return true;
}

int32 UBigFishWeaponLibrary::GetWeaponChoice(UObject* WorldContextObject)
{
	return ReadWeaponChoice(WorldOf(WorldContextObject));
}

FVector UBigFishWeaponLibrary::GetWeaponFacingDirection(UObject* WorldContextObject, APawn* Owner, FVector AimDirection, bool bAimHasBeenSet)
{
	if (!Owner)
	{
		return FVector::ForwardVector;
	}

	const FVector Forward = ReadCurrentFacing(Owner);
	if (ReadWeaponChoice(WorldOf(WorldContextObject)) == 1)
	{
		FVector Velocity = Owner->GetVelocity();
		Velocity.Z = 0.0;
		const double Speed = Velocity.Size();
		if (Speed > KINDA_SMALL_NUMBER)
		{
			return Velocity / Speed;
		}
		return Forward;
	}

	if (bAimHasBeenSet)
	{
		FVector Aim = AimDirection;
		Aim.Z = 0.0;
		const double AimLength = Aim.Size();
		if (AimLength > KINDA_SMALL_NUMBER)
		{
			return Aim / AimLength;
		}
	}

	return Forward;
}

void UBigFishWeaponLibrary::SnapBulletWeaponFacing(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	if (!World || ReadWeaponChoice(World) != 0 || UBigFishRunLibrary::IsCombatBlocked(World))
	{
		return;
	}

	APawn* Owner = UGameplayStatics::GetPlayerPawn(World, 0);
	if (!IsValid(Owner))
	{
		return;
	}

	bool bAimHasBeenSet = false;
	if (!ReadBoolField(Owner, TEXT("bAimHasBeenSet"), bAimHasBeenSet) || !bAimHasBeenSet)
	{
		return;
	}

	const FStructProperty* AimProperty = FindFProperty<FStructProperty>(Owner->GetClass(), TEXT("AimDirection"));
	const FStructProperty* YawProperty = FindFProperty<FStructProperty>(Owner->GetClass(), TEXT("CurrentYawRot"));
	if (!AimProperty || !YawProperty
		|| AimProperty->Struct != TBaseStructure<FVector>::Get()
		|| YawProperty->Struct != TBaseStructure<FRotator>::Get())
	{
		return;
	}

	FVector Aim = *AimProperty->ContainerPtrToValuePtr<FVector>(Owner);
	Aim.Z = 0.0;
	if (!Aim.Normalize())
	{
		return;
	}

	FRotator* CurrentYaw = YawProperty->ContainerPtrToValuePtr<FRotator>(Owner);
	if (!CurrentYaw)
	{
		return;
	}

	const float TargetYaw = Aim.Rotation().Yaw;
	const FRotator PreviousYaw = *CurrentYaw;
	*CurrentYaw = FRotator(0.0f, TargetYaw, 0.0f);

	const FObjectProperty* BodyProperty = FindFProperty<FObjectProperty>(Owner->GetClass(), TEXT("BodyMesh"));
	USceneComponent* Body = BodyProperty ? Cast<USceneComponent>(BodyProperty->GetObjectPropertyValue_InContainer(Owner)) : nullptr;
	if (Body)
	{
		const FRotator BodyRotation = Body->GetComponentRotation();
		const float ExtraYaw = FRotator::NormalizeAxis(BodyRotation.Yaw - PreviousYaw.Yaw);
		Body->SetWorldRotation(FRotator(BodyRotation.Pitch, TargetYaw + ExtraYaw, BodyRotation.Roll), false, nullptr, ETeleportType::TeleportPhysics);
	}
}

bool UBigFishWeaponLibrary::UsesOpeningProjectile(UObject* WorldContextObject)
{
	return ReadWeaponChoice(WorldOf(WorldContextObject)) == 0;
}

float UBigFishWeaponLibrary::GetOrbitBladeCurrentDamage(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	if (!World || !GameMode || !ConfigCDO || ReadWeaponChoice(World) != 1)
	{
		return 0.0f;
	}

	double BladeDamage = 0.0;
	if (!ReadDoubleField(ConfigCDO, TEXT("OrbitBladeDamage"), BladeDamage))
	{
		return 0.0f;
	}

	return static_cast<float>(BladeDamage + ReadBladeDamageBonus(GameMode));
}

double UBigFishWeaponLibrary::GetWeaponDamageUpgradeStep(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	return ReadWeaponDamageUpgradeStep(UGameplayStatics::GetGameMode(World), ReadWeaponChoice(World));
}

int32 UBigFishWeaponLibrary::GetWeaponDamageUpgradeLevel(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	if (!World || !GameMode || ReadWeaponDamageUpgradeStep(GameMode, ReadWeaponChoice(World)) <= 0.0)
	{
		return 0;
	}

	const UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>();
	return State ? FMath::Max(0, State->GetCardLevel(0)) : 0;
}

bool UBigFishWeaponLibrary::AddWeaponDamageUpgrade(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	if (!World || !GameMode)
	{
		UE_LOG(LogTemp, Error, TEXT("AddWeaponDamageUpgrade: no world or game mode"));
		return false;
	}

	const int32 Choice = ReadWeaponChoice(World);
	const double Step = ReadWeaponDamageUpgradeStep(GameMode, Choice);
	if (Step <= 0.0)
	{
		UE_LOG(LogTemp, Error, TEXT("AddWeaponDamageUpgrade: upgrade step is %f"), Step);
		return false;
	}

	const TCHAR* Field = Choice == 1 ? TEXT("BladeDamageBonus") : TEXT("RunDamageBonus");
	if (!WriteDoubleField(GameMode, Field, ReadWeaponDamageBonus(GameMode, Choice) + Step))
	{
		UE_LOG(LogTemp, Error, TEXT("AddWeaponDamageUpgrade: game mode has no field %s"), Field);
		return false;
	}

	if (Choice == 1)
	{
		const UObject* ConfigCDO = ReadConfigCDO(GameMode);
		double BladeDamage = 0.0;
		ReadDoubleField(ConfigCDO, TEXT("OrbitBladeDamage"), BladeDamage);
		ApplyBladeDamage(World, UGameplayStatics::GetPlayerPawn(World, 0), BladeDamage + ReadBladeDamageBonus(GameMode));
	}

	if (UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>())
	{
		State->IncrementCardLevel(0);
	}

	return true;
}

int32 UBigFishWeaponLibrary::GetRunUpgradeLevel(UObject* WorldContextObject, int32 CardId)
{
	if (!IsBaseAttributeCard(CardId) && CardId != LifeReplyCardId)
	{
		return 0;
	}

	UWorld* World = WorldOf(WorldContextObject);
	const UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	return State ? FMath::Max(0, State->GetCardLevel(CardId)) : 0;
}

double UBigFishWeaponLibrary::GetRunFireInterval(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	const UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	double BaseInterval = 0.0;
	double FireRateAdd = 0.0;
	double MinInterval = 0.0;
	if (!State || !ConfigCDO
		|| !ReadDoubleField(ConfigCDO, TEXT("PlayerFireInterval"), BaseInterval)
		|| !ReadDoubleField(ConfigCDO, TEXT("UpgradeFireRateAdd"), FireRateAdd)
		|| !ReadDoubleField(ConfigCDO, TEXT("PlayerFireIntervalMin"), MinInterval)
		|| BaseInterval <= 0.0 || FireRateAdd <= 0.0 || MinInterval <= 0.0)
	{
		return 0.0;
	}

	const int32 Level = FMath::Max(0, State->GetCardLevel(10));
	double TowerPct = 0.0;
	ReadDoubleField(ConfigCDO, TEXT("TowerBuffAttackSpeedPct"), TowerPct);
	const double TowerFactor = TowerPct > 0.0 && State->TowerBuffAttackSpeedStacks > 0
		? FMath::Pow(1.0 + TowerPct, static_cast<double>(State->TowerBuffAttackSpeedStacks))
		: 1.0;
	const double Interval = BaseInterval / ((1.0 + FireRateAdd * Level) * TowerFactor);
	return FMath::Max(MinInterval, Interval);
}

double UBigFishWeaponLibrary::GetRunProjectileSpeed(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	const UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	double BaseSpeed = 0.0;
	double SpeedAdd = 0.0;
	if (!State || !ConfigCDO
		|| !ReadDoubleField(ConfigCDO, TEXT("OpeningProjectileSpeed"), BaseSpeed)
		|| !ReadDoubleField(ConfigCDO, TEXT("UpgradeProjectileSpeedAdd"), SpeedAdd)
		|| BaseSpeed <= 0.0 || SpeedAdd <= 0.0)
	{
		return 0.0;
	}

	return BaseSpeed + SpeedAdd * FMath::Max(0, State->GetCardLevel(11));
}

double UBigFishWeaponLibrary::GetRunLifestealFraction(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	const UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	double LifestealAdd = 0.0;
	double TowerPct = 0.0;
	if (!State || !ConfigCDO
		|| !ReadDoubleField(ConfigCDO, TEXT("UpgradeLifestealAdd"), LifestealAdd)
		|| LifestealAdd <= 0.0)
	{
		return 0.0;
	}

	ReadDoubleField(ConfigCDO, TEXT("TowerBuffLifestealPct"), TowerPct);
	return LifestealAdd * FMath::Max(0, State->GetCardLevel(12))
		+ FMath::Max(0.0, TowerPct) * FMath::Max(0, State->TowerBuffLifestealStacks);
}

double UBigFishWeaponLibrary::DealPlayerDamage(UObject* WorldContextObject, AActor* Target, double Damage)
{
	UWorld* World = WorldOf(WorldContextObject);
	if (!World || !Target || Damage <= 0.0 || UBigFishRunLibrary::IsCombatBlocked(WorldContextObject))
	{
		return 0.0;
	}

	UFunction* TakeHit = Target->FindFunction(TEXT("TakeHit"));
	if (!TakeHit)
	{
		return 0.0;
	}

	AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	const UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>();
	const double FinalDamage = Damage * ReadTowerDamageMultiplier(ReadConfigCDO(GameMode), State);
	double Before = 0.0;
	const bool bHasHealth = ReadDoubleField(Target, TEXT("Health"), Before);
	struct FTakeHitParams
	{
		double Damage;
	};
	FTakeHitParams Params;
	Params.Damage = FinalDamage;
	Target->ProcessEvent(TakeHit, &Params);
	if (!bHasHealth)
	{
		return 0.0;
	}

	double After = 0.0;
	if (!ReadDoubleField(Target, TEXT("Health"), After))
	{
		return 0.0;
	}

	const double RemainingBefore = FMath::Max(0.0, Before);
	const double RemainingAfter = FMath::Max(0.0, After);
	const double ActualDamage = FMath::Max(0.0, RemainingBefore - RemainingAfter);
	if (ActualDamage > 0.0)
	{
		ApplyLifestealFromActualDamage(WorldContextObject, ActualDamage);
	}
	return ActualDamage;
}

double UBigFishWeaponLibrary::DealBladeDamage(UObject* WorldContextObject, AActor* Target, double Damage)
{
	UWorld* World = WorldOf(WorldContextObject);
	if (!World || !Target || Damage <= 0.0)
	{
		return 0.0;
	}

	return DealPlayerDamage(WorldContextObject, Target, Damage);
}

float UBigFishWeaponLibrary::GetBladeTargetHitInterval(const AWeaponBase* Blade, const AActor*)
{
	return Blade ? Blade->HitInterval : 0.0f;
}

double UBigFishWeaponLibrary::ApplyLifestealFromActualDamage(UObject* WorldContextObject, double ActualDamage)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	if (!World || !GameMode || !ConfigCDO || !State || ActualDamage <= 0.0)
	{
		return 0.0;
	}

	const double Fraction = GetRunLifestealFraction(WorldContextObject);
	double PerHitCap = 0.0;
	double PerSecondCap = 0.0;
	if (Fraction <= 0.0
		|| !ReadDoubleField(ConfigCDO, TEXT("LifestealPerHitCap"), PerHitCap)
		|| !ReadDoubleField(ConfigCDO, TEXT("LifestealPerSecondCap"), PerSecondCap)
		|| PerHitCap <= 0.0 || PerSecondCap <= 0.0)
	{
		return 0.0;
	}

	double Health = 0.0;
	double MaxHealth = 0.0;
	if (!ReadDoubleField(GameMode, TEXT("Health"), Health) || !ReadDoubleField(GameMode, TEXT("MaxHealth"), MaxHealth))
	{
		return 0.0;
	}

	const double Now = World->GetTimeSeconds();
	if (State->LifestealWindowStart < 0.0 || Now < State->LifestealWindowStart || Now - State->LifestealWindowStart >= 1.0)
	{
		State->LifestealWindowStart = Now;
		State->LifestealWindowHealed = 0.0;
	}

	const double PerHit = FMath::Min(ActualDamage * Fraction, PerHitCap);
	const double RemainingByRate = FMath::Max(0.0, PerSecondCap - State->LifestealWindowHealed);
	const double RemainingByHealth = FMath::Max(0.0, MaxHealth - Health);
	const double Healed = FMath::Min(PerHit, FMath::Min(RemainingByRate, RemainingByHealth));
	if (Healed <= 0.0)
	{
		return 0.0;
	}

	if (!WriteDoubleField(GameMode, TEXT("Health"), Health + Healed))
	{
		return 0.0;
	}
	State->LifestealWindowHealed += Healed;
	return Healed;
}

bool UBigFishWeaponLibrary::ApplyRunProjectileSpeed(UObject* WorldContextObject, AActor* Projectile)
{
	UWorld* World = WorldOf(WorldContextObject);
	if (!World || !Projectile)
	{
		return false;
	}

	const double Speed = GetRunProjectileSpeed(WorldContextObject);
	if (Speed <= 0.0)
	{
		return false;
	}

	bool bWrote = false;
	bWrote = WriteDoubleField(Projectile, TEXT("LaunchSpeed"), Speed) || bWrote;
	bWrote = WriteDoubleField(Projectile, TEXT("InitialSpeed"), Speed) || bWrote;
	bWrote = WriteDoubleField(Projectile, TEXT("MaxSpeed"), Speed) || bWrote;
	if (UProjectileMovementComponent* Movement = Projectile->FindComponentByClass<UProjectileMovementComponent>())
	{
		Movement->InitialSpeed = static_cast<float>(Speed);
		Movement->MaxSpeed = static_cast<float>(Speed);
		FVector Velocity = Movement->Velocity;
		if (Velocity.SizeSquared() <= KINDA_SMALL_NUMBER)
		{
			Velocity = Projectile->GetActorForwardVector();
		}
		Movement->Velocity = Velocity.GetSafeNormal() * static_cast<float>(Speed);
		bWrote = true;
	}
	return bWrote;
}

bool UBigFishWeaponLibrary::RefreshOpeningFireTimer(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	APawn* Pawn = World ? UGameplayStatics::GetPlayerPawn(World, 0) : nullptr;
	if (!World || !Pawn)
	{
		return false;
	}

	FStructProperty* HandleProperty = FindFProperty<FStructProperty>(Pawn->GetClass(), TEXT("TimerHandle"));
	if (!HandleProperty || HandleProperty->Struct != FTimerHandle::StaticStruct())
	{
		return false;
	}

	FTimerHandle* Handle = HandleProperty->ContainerPtrToValuePtr<FTimerHandle>(Pawn);
	FTimerManager& Timers = World->GetTimerManager();
	if (!Handle || !Timers.IsTimerActive(*Handle))
	{
		return false;
	}

	const double Interval = GetRunFireInterval(WorldContextObject);
	if (Interval <= 0.0)
	{
		return false;
	}

	Timers.ClearTimer(*Handle);
	TWeakObjectPtr<APawn> WeakPawn(Pawn);
	Timers.SetTimer(*Handle, FTimerDelegate::CreateWeakLambda(Pawn, [WeakPawn]()
	{
		APawn* Owner = WeakPawn.Get();
		if (!Owner)
		{
			return;
		}
		if (UFunction* FireFunction = Owner->FindFunction(TEXT("FireOpeningShot")))
		{
			Owner->ProcessEvent(FireFunction, nullptr);
		}
	}), static_cast<float>(Interval), true);
	return true;
}

bool UBigFishWeaponLibrary::CanStartLevelUp(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode)
	{
		UE_LOG(LogTemp, Error, TEXT("CanStartLevelUp: no game mode"));
		return false;
	}

	int32 XP = 0;
	int32 XPToNext = 0;
	if (!ReadIntField(GameMode, TEXT("XP"), XP) || !ReadIntField(GameMode, TEXT("XPToNext"), XPToNext) || XPToNext <= 0)
	{
		return false;
	}

	return XP >= XPToNext;
}

int32 UBigFishWeaponLibrary::RefreshXPToNext(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	if (!GameMode || !ConfigCDO)
	{
		return 0;
	}

	int32 BaseXP = 0;
	int32 Level = 0;
	if (!ReadIntField(ConfigCDO, TEXT("BaseXPToLevel"), BaseXP) || BaseXP <= 0 || !ReadIntField(GameMode, TEXT("Level"), Level))
	{
		return 0;
	}

	const int32 XPToNext = BaseXP * (Level + 1);
	WriteIntField(GameMode, TEXT("XPToNext"), XPToNext);
	return XPToNext;
}

bool UBigFishWeaponLibrary::FillUpgradeOptions(UObject* WorldContextObject, double DamageStep, int32 DamageLevel)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode)
	{
		UE_LOG(LogTemp, Error, TEXT("FillUpgradeOptions: no game mode"));
		return false;
	}

	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	if (!ConfigCDO)
	{
		UE_LOG(LogTemp, Error, TEXT("FillUpgradeOptions: GameConfigClass is empty"));
		return false;
	}

	const UBigFishRunUpgradeState* TowerState = World->GetSubsystem<UBigFishRunUpgradeState>();
	if (TowerState && TowerState->bTowerRewardOpen)
	{
		return true;
	}

	const int32 MaxLevel = ReadUpgradeMaxLevel(ConfigCDO);
	const int32 Choice = ReadWeaponChoice(World);
	TArray<int32> Pool;
	for (int32 CardId = 0; CardId <= LifeReplyCardId; ++CardId)
	{
		if (!IsCardAvailable(Choice, CardId))
		{
			continue;
		}

		if (CardId == LifeReplyCardId)
		{
			const int32 MaxStacks = ReadLifeReplyMaxStacks(ConfigCDO);
			if (MaxStacks <= 0 || ReadCardLevel(World, GameMode, CardId) >= MaxStacks)
			{
				continue;
			}
		}
		else if (!IsBaseAttributeCard(CardId) && ReadCardLevel(World, GameMode, CardId) >= MaxLevel)
		{
			continue;
		}

		if (ReadCardWeight(ConfigCDO, CardId) <= 0.0)
		{
			continue;
		}

		if (!CardStillProvidesBenefit(World, GameMode, ConfigCDO, CardId))
		{
			continue;
		}

		Pool.Add(CardId);
	}

	if (Pool.Num() < 3)
	{
		return false;
	}

	TArray<int32> Remaining = Pool;
	TArray<int32> Picks;
	while (Picks.Num() < 3)
	{
		if (Remaining.Num() == 0)
		{
			return false;
		}

		double TotalWeight = 0.0;
		for (const int32 CardId : Remaining)
		{
			TotalWeight += ReadCardWeight(ConfigCDO, CardId);
		}

		const double Roll = FMath::FRandRange(0.0, TotalWeight);
		double Accumulated = 0.0;
		int32 Picked = Remaining.Num() - 1;
		for (int32 Index = 0; Index < Remaining.Num(); ++Index)
		{
			Accumulated += ReadCardWeight(ConfigCDO, Remaining[Index]);
			if (Roll <= Accumulated)
			{
				Picked = Index;
				break;
			}
		}

		Picks.Add(Remaining[Picked]);
		Remaining.RemoveAt(Picked);
	}

	const TCHAR* OptionFields[3] = { TEXT("OptionId0"), TEXT("OptionId1"), TEXT("OptionId2") };
	const TCHAR* StructFields[3] = { TEXT("UpgradeOptionA"), TEXT("UpgradeOptionB"), TEXT("UpgradeOptionC") };
	for (int32 Slot = 0; Slot < 3; ++Slot)
	{
		const int32 CardId = Picks[Slot];
		if (!WriteIntField(GameMode, OptionFields[Slot], CardId))
		{
			UE_LOG(LogTemp, Error, TEXT("FillUpgradeOptions: game mode has no field %s"), OptionFields[Slot]);
			return false;
		}

		const int32 CurrentLevel = CardId == 0 ? FMath::Max(0, DamageLevel) : ReadCardLevel(World, GameMode, CardId);
		const FText Title = CardTitle(CardId);
		const FText Description = CardDescription(CardId, ConfigCDO, CardId == 0 ? DamageStep : 0.0);
		const int32 OptionMaxLevel = CardId == LifeReplyCardId
			? ReadLifeReplyMaxStacks(ConfigCDO)
			: (IsBaseAttributeCard(CardId) ? 0 : MaxLevel);
		if (!WriteOptionComponent(GameMode, StructFields[Slot], CardId, Title, Description, CurrentLevel, OptionMaxLevel))
		{
			return false;
		}
	}

	return true;
}

bool UBigFishWeaponLibrary::ApplyUpgradeOption(UObject* WorldContextObject, int32 OptionId)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: no game mode"));
		return false;
	}

	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	if (!ConfigCDO)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: GameConfigClass is empty"));
		return false;
	}

	switch (OptionId)
	{
	case 0:
		return AddWeaponDamageUpgrade(WorldContextObject);
	case 1:
	{
		double HealthAdd = 0.0;
		double MaxHealth = 0.0;
		double Health = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeMaxHealthAdd"), HealthAdd)
			|| !ReadDoubleField(GameMode, TEXT("MaxHealth"), MaxHealth)
			|| !ReadDoubleField(GameMode, TEXT("Health"), Health))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: health fields missing"));
			return false;
		}

		if (!WriteDoubleField(GameMode, TEXT("MaxHealth"), MaxHealth + HealthAdd))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: game mode has no field MaxHealth"));
			return false;
		}

		if (!WriteDoubleField(GameMode, TEXT("Health"), Health + HealthAdd))
		{
			return false;
		}
		if (UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr)
		{
			State->IncrementCardLevel(1);
		}
		return true;
	}
	case 2:
	{
		APawn* Pawn = UGameplayStatics::GetPlayerPawn(World, 0);
		UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
		double SpeedAdd = 0.0;
		double Speed = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeMoveSpeedAdd"), SpeedAdd)
			|| !ReadDoubleField(Pawn, TEXT("MoveSpeedRef"), Speed))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: move speed fields missing"));
			return false;
		}

		double TowerPct = 0.0;
		ReadDoubleField(ConfigCDO, TEXT("TowerBuffMoveSpeedPct"), TowerPct);
		const double TowerFactor = 1.0 + FMath::Max(0.0, TowerPct) * static_cast<double>(State ? FMath::Max(0, State->TowerBuffMoveSpeedStacks) : 0);
		const double NewSpeed = Speed + SpeedAdd * TowerFactor;
		if (!WriteDoubleField(Pawn, TEXT("MoveSpeedRef"), NewSpeed))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: pawn has no field MoveSpeedRef"));
			return false;
		}

		if (UCharacterMovementComponent* Movement = Pawn->FindComponentByClass<UCharacterMovementComponent>())
		{
			Movement->MaxWalkSpeed = static_cast<float>(NewSpeed);
		}

		if (State)
		{
			State->IncrementCardLevel(2);
		}
		return true;
	}
	case 3:
	{
		int32 MultiShotAdd = 0;
		int32 MultiShot = 0;
		if (!ReadIntField(ConfigCDO, TEXT("UpgradeMultiShotAdd"), MultiShotAdd)
			|| !ReadIntField(GameMode, TEXT("RunMultiShotCount"), MultiShot))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: multi shot fields missing"));
			return false;
		}

		return WriteIntField(GameMode, TEXT("RunMultiShotCount"), MultiShot + MultiShotAdd);
	}
	case 4:
	{
		int32 BladeAdd = 0;
		if (!ReadIntField(ConfigCDO, TEXT("UpgradeBladeAdd"), BladeAdd) || BladeAdd <= 0)
		{
			return false;
		}

		UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
		if (!State || !AddOrbitBlades(World, UGameplayStatics::GetPlayerPawn(World, 0), ConfigCDO, BladeAdd))
		{
			return false;
		}
		return State->IncrementCardLevel(4);
	}
	case 5:
	{
		int32 SpreadLevel = 0;
		if (!ReadIntField(GameMode, TEXT("RunSpreadLevel"), SpreadLevel))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: game mode has no field RunSpreadLevel"));
			return false;
		}

		return WriteIntField(GameMode, TEXT("RunSpreadLevel"), SpreadLevel + 1);
	}
	case 6:
	{
		int32 Level = 0;
		if (!ReadIntField(GameMode, TEXT("RunShockwaveLevel"), Level))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: game mode has no field RunShockwaveLevel"));
			return false;
		}

		return WriteIntField(GameMode, TEXT("RunShockwaveLevel"), Level + 1);
	}
	case 7:
	{
		int32 Level = 0;
		if (!ReadIntField(GameMode, TEXT("RunSplitLevel"), Level))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: game mode has no field RunSplitLevel"));
			return false;
		}

		return WriteIntField(GameMode, TEXT("RunSplitLevel"), Level + 1);
	}
	case 8:
	{
		double Add = 0.0;
		double SpeedBonus = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeBladeSpeedAdd"), Add)
			|| !ReadDoubleField(GameMode, TEXT("RunBladeSpeedBonus"), SpeedBonus))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: blade speed fields missing"));
			return false;
		}

		if (!WriteDoubleField(GameMode, TEXT("RunBladeSpeedBonus"), SpeedBonus + Add))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: game mode has no field RunBladeSpeedBonus"));
			return false;
		}

		double RadiusBonus = 0.0;
		ReadDoubleField(GameMode, TEXT("RunBladeRadiusBonus"), RadiusBonus);
		ApplyBladeOrbit(World, UGameplayStatics::GetPlayerPawn(World, 0), SpeedBonus + Add, RadiusBonus);
		return true;
	}
	case 9:
	{
		double Add = 0.0;
		double RadiusBonus = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeBladeRadiusAdd"), Add)
			|| !ReadDoubleField(GameMode, TEXT("RunBladeRadiusBonus"), RadiusBonus))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: blade radius fields missing"));
			return false;
		}

		if (!WriteDoubleField(GameMode, TEXT("RunBladeRadiusBonus"), RadiusBonus + Add))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: game mode has no field RunBladeRadiusBonus"));
			return false;
		}

		double SpeedBonus = 0.0;
		ReadDoubleField(GameMode, TEXT("RunBladeSpeedBonus"), SpeedBonus);
		ApplyBladeOrbit(World, UGameplayStatics::GetPlayerPawn(World, 0), SpeedBonus, RadiusBonus + Add);
		return true;
	}
	case 10:
	{
		double FireRateAdd = 0.0;
		double BaseInterval = 0.0;
		double MinInterval = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeFireRateAdd"), FireRateAdd)
			|| !ReadDoubleField(ConfigCDO, TEXT("PlayerFireInterval"), BaseInterval)
			|| !ReadDoubleField(ConfigCDO, TEXT("PlayerFireIntervalMin"), MinInterval)
			|| FireRateAdd <= 0.0 || BaseInterval <= 0.0 || MinInterval <= 0.0)
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: fire rate fields missing"));
			return false;
		}

		UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
		if (!State || !State->IncrementCardLevel(10))
		{
			return false;
		}
		RefreshOpeningFireTimer(WorldContextObject);
		return true;
	}
	case 11:
	{
		double SpeedAdd = 0.0;
		double BaseSpeed = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeProjectileSpeedAdd"), SpeedAdd)
			|| !ReadDoubleField(ConfigCDO, TEXT("OpeningProjectileSpeed"), BaseSpeed)
			|| SpeedAdd <= 0.0 || BaseSpeed <= 0.0)
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: projectile speed fields missing"));
			return false;
		}

		UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
		return State && State->IncrementCardLevel(11);
	}
	case 12:
	{
		double LifestealAdd = 0.0;
		double PerHitCap = 0.0;
		double PerSecondCap = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeLifestealAdd"), LifestealAdd)
			|| !ReadDoubleField(ConfigCDO, TEXT("LifestealPerHitCap"), PerHitCap)
			|| !ReadDoubleField(ConfigCDO, TEXT("LifestealPerSecondCap"), PerSecondCap)
			|| LifestealAdd <= 0.0 || PerHitCap <= 0.0 || PerSecondCap <= 0.0)
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: lifesteal fields missing"));
			return false;
		}

		UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
		return State && State->IncrementCardLevel(12);
	}
	case 13:
	{
		FPeriodicHealConfig HealConfig;
		if (!ReadLifeReplyHealConfig(ConfigCDO, HealConfig))
		{
			return false;
		}

		UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>();
		if (!State || State->GetCardLevel(LifeReplyCardId) >= HealConfig.MaxStacks)
		{
			return false;
		}

		if (!UBigFishRunLibrary::BeginPeriodicHeal(WorldContextObject, State->LifeReplyHeal, HealConfig.Interval, HealConfig.Amount))
		{
			return false;
		}
		return State->IncrementCardLevel(LifeReplyCardId);
	}
	default:
		UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: unknown option %d"), OptionId);
		return false;
	}
}

TArray<float> UBigFishWeaponLibrary::GetOpeningShotOffsets(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode)
	{
		return { 0.0f };
	}

	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	int32 MultiShot = 0;
	int32 SpreadLevel = 0;
	ReadIntField(GameMode, TEXT("RunMultiShotCount"), MultiShot);
	ReadIntField(GameMode, TEXT("RunSpreadLevel"), SpreadLevel);
	MultiShot = FMath::Max(0, MultiShot);
	SpreadLevel = FMath::Max(0, SpreadLevel);

	int32 ExtraProjectiles = 0;
	if (const UBigFishRunUpgradeState* State = World->GetSubsystem<UBigFishRunUpgradeState>())
	{
		int32 PerStack = 0;
		if (State->TowerBuffEvolutionStacks > 0
			&& ReadIntFieldLoose(ConfigCDO, TEXT("TowerBuffExtraProjectiles"), PerStack)
			&& PerStack > 0)
		{
			ExtraProjectiles = PerStack * State->TowerBuffEvolutionStacks;
		}
	}

	double SpreadAdd = 0.0;
	double MultiShotFan = 0.0;
	ReadDoubleField(ConfigCDO, TEXT("UpgradeSpreadAdd"), SpreadAdd);
	ReadDoubleField(ConfigCDO, TEXT("UpgradeMultiShotFanStep"), MultiShotFan);

	const int32 Count = 1 + MultiShot + ExtraProjectiles;
	TArray<float> Offsets;
	if (Count <= 1)
	{
		Offsets.Add(0.0f);
		return Offsets;
	}

	const double FanAngle = MultiShot * MultiShotFan + SpreadLevel * SpreadAdd;
	for (int32 Index = 0; Index < Count; ++Index)
	{
		const double Ratio = static_cast<double>(Index) / static_cast<double>(Count - 1) - 0.5;
		Offsets.Add(static_cast<float>(FanAngle * Ratio));
	}

	return Offsets;
}

FVector UBigFishWeaponLibrary::GetOpeningShotDirection(FVector BaseDirection, float YawDegrees)
{
	const FVector Direction = BaseDirection.GetSafeNormal();
	if (Direction.IsNearlyZero() || FMath::IsNearlyZero(YawDegrees))
	{
		return Direction;
	}

	return Direction.RotateAngleAxis(YawDegrees, FVector::UpVector);
}

bool UBigFishWeaponLibrary::TryFireShockwave(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!World || !GameMode)
	{
		return false;
	}

	int32 Level = 0;
	if (!ReadIntField(GameMode, TEXT("RunShockwaveLevel"), Level) || Level <= 0)
	{
		return false;
	}

	APawn* Pawn = UGameplayStatics::GetPlayerPawn(World, 0);
	if (!Pawn)
	{
		return false;
	}
	if (UBigFishRunLibrary::IsCombatBlocked(Pawn))
	{
		return false;
	}

	double ReadyTime = 0.0;
	ReadDoubleField(GameMode, TEXT("RunShockwaveReadyTime"), ReadyTime);
	const double Now = World->GetTimeSeconds();
	if (Now < ReadyTime)
	{
		return false;
	}

	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	double Damage = 0.0;
	double Radius = 0.0;
	double Cooldown = 0.0;
	ReadDoubleField(ConfigCDO, TEXT("UpgradeShockwaveDamage"), Damage);
	ReadDoubleField(ConfigCDO, TEXT("UpgradeShockwaveRadius"), Radius);
	ReadDoubleField(ConfigCDO, TEXT("UpgradeShockwaveCooldown"), Cooldown);
	if (Damage <= 0.0 || Radius <= 0.0 || Cooldown <= 0.0)
	{
		UE_LOG(LogTemp, Error, TEXT("TryFireShockwave: shockwave config is %f/%f/%f"), Damage, Radius, Cooldown);
		return false;
	}

	if (!WriteDoubleField(GameMode, TEXT("RunShockwaveReadyTime"), Now + Cooldown))
	{
		UE_LOG(LogTemp, Error, TEXT("TryFireShockwave: game mode has no field RunShockwaveReadyTime"));
		return false;
	}
	if (USoundBase* ShockwaveSound = Cast<USoundBase>(UBigFishRunLibrary::GetPrewarmedCombatAsset(World, TEXT("/Game/Game/Audio/SFX/S_SFX_Shockwave.S_SFX_Shockwave"))))
	{
		UGameplayStatics::PlaySound2D(World, ShockwaveSound);
	}
	UBigFishRunLibrary::LogHitFxOnce(World, TEXT("sound kind=shockwave"));
	for (TActorIterator<ABigFishArenaFeedback> It(World); It; ++It)
	{
		It->PlayShockwave(Pawn->GetActorLocation(), static_cast<float>(Radius));
	}

	FCollisionObjectQueryParams ObjectParams;
	ObjectParams.AddObjectTypesToQuery(ECC_WorldStatic);
	ObjectParams.AddObjectTypesToQuery(ECC_WorldDynamic);
	ObjectParams.AddObjectTypesToQuery(ECC_Pawn);
	ObjectParams.AddObjectTypesToQuery(ECC_PhysicsBody);

	FCollisionQueryParams QueryParams(TEXT("Shockwave"), false, Pawn);
	QueryParams.AddIgnoredActor(Pawn);

	TArray<FOverlapResult> Overlaps;
	World->OverlapMultiByObjectType(Overlaps, Pawn->GetActorLocation(), FQuat::Identity, ObjectParams, FCollisionShape::MakeSphere(static_cast<float>(Radius)), QueryParams);

	const double FinalDamage = Damage * Level;
	TSet<AActor*> Seen;
	for (const FOverlapResult& Overlap : Overlaps)
	{
		AActor* Target = Overlap.GetActor();
		if (!Target || Target == Pawn || Seen.Contains(Target))
		{
			continue;
		}

		UFunction* TakeHit = Target->FindFunction(TEXT("TakeHit"));
		if (!TakeHit)
		{
			continue;
		}

		Seen.Add(Target);
		DealPlayerDamage(World, Target, FinalDamage);
	}

	return true;
}

int32 UBigFishWeaponLibrary::SpawnSplitMissiles(UObject* WorldContextObject, AActor* Source, TSubclassOf<AActor> MissileClass)
{
	UWorld* World = WorldOf(WorldContextObject);
	if (!World || !Source)
	{
		return 0;
	}
	if (UBigFishRunLibrary::IsCombatBlocked(Source))
	{
		return 0;
	}

	bool bCanSplit = false;
	if (!ReadBoolField(Source, TEXT("bCanSplit"), bCanSplit) || !bCanSplit)
	{
		return 0;
	}

	AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	int32 Level = 0;
	if (!GameMode || !ReadIntField(GameMode, TEXT("RunSplitLevel"), Level) || Level <= 0)
	{
		return 0;
	}

	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	int32 PerLevel = 0;
	double AngleStep = 0.0;
	double DamageScale = 0.0;
	ReadIntField(ConfigCDO, TEXT("UpgradeSplitCount"), PerLevel);
	ReadDoubleField(ConfigCDO, TEXT("UpgradeSplitAngle"), AngleStep);
	ReadDoubleField(ConfigCDO, TEXT("UpgradeSplitDamageScale"), DamageScale);
	const int32 Count = PerLevel * Level;
	if (Count <= 0 || DamageScale <= 0.0)
	{
		UE_LOG(LogTemp, Error, TEXT("SpawnSplitMissiles: split config is %d/%f"), PerLevel, DamageScale);
		return 0;
	}

	if (!MissileClass)
	{
		MissileClass = Source->GetClass();
	}

	double ParentDamage = 0.0;
	ReadDoubleField(Source, TEXT("Damage"), ParentDamage);
	double DefaultLaunchSpeed = 0.0;
	if (const UObject* Defaults = MissileClass->GetDefaultObject())
	{
		ReadDoubleField(Defaults, TEXT("LaunchSpeed"), DefaultLaunchSpeed);
	}

	const FRotator BaseRotation = Source->GetActorRotation();
	int32 Spawned = 0;
	for (int32 Index = 0; Index < Count; ++Index)
	{
		const double Ratio = Count > 1 ? static_cast<double>(Index) / static_cast<double>(Count - 1) - 0.5 : 0.0;
		const FRotator Rotation = BaseRotation + FRotator(0.0, AngleStep * Ratio, 0.0);
		const FTransform Transform(Rotation, Source->GetActorLocation());

		AActor* Missile = nullptr;
		if (UBigFishActorPoolSubsystem* Pool = World->GetSubsystem<UBigFishActorPoolSubsystem>())
		{
			Missile = Pool->AcquireOpeningProjectile(MissileClass, Transform, ParentDamage * DamageScale, DefaultLaunchSpeed, false);
		}
		if (!Missile)
		{
			UE_LOG(LogTemp, Error, TEXT("SpawnSplitMissiles: spawn %d failed"), Index);
			continue;
		}
		++Spawned;
	}

	return Spawned;
}

double UBigFishWeaponLibrary::GetTowerDamageMultiplier(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	const UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	return ReadTowerDamageMultiplier(ReadConfigCDO(GameMode), State);
}

int32 UBigFishWeaponLibrary::GetTowerBuffStacks(UObject* WorldContextObject, int32 BuffId)
{
	UWorld* World = WorldOf(WorldContextObject);
	const UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	return State ? FMath::Max(0, State->GetTowerBuffStacks(BuffId)) : 0;
}

int32 UBigFishWeaponLibrary::GetTowerSpawnedCount(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	const UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	return State ? State->TowerSpawned : 0;
}

int32 UBigFishWeaponLibrary::GetTowerDefeatedCount(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	const UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	return State ? State->TowerDefeated : 0;
}

int32 UBigFishWeaponLibrary::GetTowerTotalCount(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	int32 Count = 0;
	return ConfigCDO && ReadIntField(ConfigCDO, TEXT("TowerCount"), Count) ? Count : 0;
}

bool UBigFishWeaponLibrary::FillTowerBuffOptions(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	if (!World || !GameMode || !State)
	{
		return false;
	}

	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	if (!ConfigCDO)
	{
		return false;
	}

	const int32 Choice = ReadWeaponChoice(World);
	TArray<int32> Remaining;
	for (int32 BuffId = 0; BuffId < 7; ++BuffId)
	{
		if (IsTowerBuffAvailable(ConfigCDO, State, BuffId, Choice))
		{
			Remaining.Add(BuffId);
		}
	}
	if (Remaining.Num() < 3)
	{
		return false;
	}

	TArray<int32> Picks;
	while (Picks.Num() < 3)
	{
		if (Remaining.Num() == 0)
		{
			return false;
		}

		double TotalWeight = 0.0;
		for (const int32 BuffId : Remaining)
		{
			double Weight = 0.0;
			ReadDoubleField(ConfigCDO, TowerBuffWeightField(BuffId), Weight);
			TotalWeight += FMath::Max(0.0, Weight);
		}
		if (TotalWeight <= 0.0)
		{
			return false;
		}

		const double Roll = FMath::FRandRange(0.0, TotalWeight);
		double Accumulated = 0.0;
		int32 Picked = Remaining.Num() - 1;
		for (int32 Index = 0; Index < Remaining.Num(); ++Index)
		{
			double Weight = 0.0;
			ReadDoubleField(ConfigCDO, TowerBuffWeightField(Remaining[Index]), Weight);
			Accumulated += FMath::Max(0.0, Weight);
			if (Roll <= Accumulated)
			{
				Picked = Index;
				break;
			}
		}

		Picks.Add(Remaining[Picked]);
		Remaining.RemoveAt(Picked);
	}

	State->TowerOptionId0 = Picks[0];
	State->TowerOptionId1 = Picks[1];
	State->TowerOptionId2 = Picks[2];
	const TCHAR* StructFields[3] = { TEXT("UpgradeOptionA"), TEXT("UpgradeOptionB"), TEXT("UpgradeOptionC") };
	for (int32 Slot = 0; Slot < 3; ++Slot)
	{
		const int32 BuffId = Picks[Slot];
		const int32 CurrentLevel = FMath::Max(0, State->GetTowerBuffStacks(BuffId));
		if (!WriteOptionComponent(GameMode, StructFields[Slot], BuffId, TowerBuffTitle(BuffId), TowerBuffDescription(BuffId, ConfigCDO, Choice), CurrentLevel, 0))
		{
			State->TowerOptionId0 = -1;
			State->TowerOptionId1 = -1;
			State->TowerOptionId2 = -1;
			return false;
		}
	}

	return true;
}

bool UBigFishWeaponLibrary::ApplyTowerBuffOption(UObject* WorldContextObject, int32 BuffId)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	const UObject* ConfigCDO = ReadConfigCDO(GameMode);
	const int32 Choice = ReadWeaponChoice(World);
	if (!World || !GameMode || !State || !ConfigCDO || !IsTowerBuffAvailable(ConfigCDO, State, BuffId, Choice))
	{
		return false;
	}

	switch (BuffId)
	{
	case 0:
		return State->IncrementTowerBuffStacks(0);
	case 1:
		if (!State->IncrementTowerBuffStacks(1))
		{
			return false;
		}
		RefreshOpeningFireTimer(WorldContextObject);
		RefreshOrbitBladeAttackSpeed(World, ConfigCDO, State);
		return true;
	case 2:
		return State->IncrementTowerBuffStacks(2);
	case 3:
	{
		double Pct = 0.0;
		APawn* Pawn = UGameplayStatics::GetPlayerPawn(World, 0);
		double Speed = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("TowerBuffMoveSpeedPct"), Pct) || Pct <= 0.0
			|| !Pawn || !ReadDoubleField(Pawn, TEXT("MoveSpeedRef"), Speed))
		{
			return false;
		}

		const int32 OldStacks = State->TowerBuffMoveSpeedStacks;
		const int32 NewStacks = OldStacks + 1;
		const double OldFactor = 1.0 + Pct * static_cast<double>(OldStacks);
		const double NewFactor = 1.0 + Pct * static_cast<double>(NewStacks);
		if (OldFactor <= 0.0)
		{
			return false;
		}
		const double NewSpeed = Speed * NewFactor / OldFactor;
		if (!WriteDoubleField(Pawn, TEXT("MoveSpeedRef"), NewSpeed))
		{
			return false;
		}
		if (UCharacterMovementComponent* Movement = Pawn->FindComponentByClass<UCharacterMovementComponent>())
		{
			Movement->MaxWalkSpeed = static_cast<float>(NewSpeed);
		}
		return State->IncrementTowerBuffStacks(3);
	}
	case 4:
	{
		double HealthAdd = 0.0;
		double MaxHealth = 0.0;
		double Health = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("TowerBuffHealthAdd"), HealthAdd) || HealthAdd <= 0.0
			|| !ReadDoubleField(GameMode, TEXT("MaxHealth"), MaxHealth)
			|| !ReadDoubleField(GameMode, TEXT("Health"), Health))
		{
			return false;
		}
		if (!WriteDoubleField(GameMode, TEXT("MaxHealth"), MaxHealth + HealthAdd)
			|| !WriteDoubleField(GameMode, TEXT("Health"), Health + HealthAdd))
		{
			return false;
		}
		return State->IncrementTowerBuffStacks(4);
	}
	case 5:
	{
		int32 Extra = 0;
		if (Choice == 1)
		{
			if (!ReadIntFieldLoose(ConfigCDO, TEXT("TowerBuffExtraBlades"), Extra) || Extra <= 0)
			{
				return false;
			}
			APawn* Pawn = UGameplayStatics::GetPlayerPawn(World, 0);
			if (!Pawn || !AddOrbitBlades(World, Pawn, ConfigCDO, Extra))
			{
				return false;
			}
		}
		else if (!ReadIntFieldLoose(ConfigCDO, TEXT("TowerBuffExtraProjectiles"), Extra) || Extra <= 0)
		{
			return false;
		}
		return State->IncrementTowerBuffStacks(5);
	}
	case 6:
	{
		FPeriodicHealConfig HealConfig;
		if (!ReadTowerRegenHealConfig(ConfigCDO, HealConfig)
			|| !UBigFishRunLibrary::BeginPeriodicHeal(WorldContextObject, State->TowerRegenHeal, HealConfig.Interval, HealConfig.Amount))
		{
			return false;
		}
		return State->IncrementTowerBuffStacks(6);
	}
	default:
		return false;
	}
}

bool UBigFishWeaponLibrary::TryBeginTowerReward(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	if (!World || !GameMode || !State || State->bTowerRewardOpen)
	{
		return false;
	}
	if (UBigFishRunLibrary::IsCombatBlocked(WorldContextObject))
	{
		return false;
	}

	bool bRunActive = false;
	bool bRunEnded = false;
	int32 GateMode = 0;
	if (!ReadBoolField(GameMode, TEXT("bRunActive"), bRunActive) || !bRunActive
		|| !ReadBoolField(GameMode, TEXT("bRunEnded"), bRunEnded) || bRunEnded
		|| !ReadIntField(GameMode, TEXT("GateMode"), GateMode) || GateMode != 0)
	{
		return false;
	}

	if (!FillTowerBuffOptions(World))
	{
		return false;
	}

	State->bTowerRewardOpen = true;
	return true;
}

bool UBigFishWeaponLibrary::IsTowerRewardOpen(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	const UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	return State && State->bTowerRewardOpen;
}

bool UBigFishWeaponLibrary::ClearTowerReward(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	if (!State)
	{
		return false;
	}
	State->bTowerRewardOpen = false;
	State->TowerOptionId0 = -1;
	State->TowerOptionId1 = -1;
	State->TowerOptionId2 = -1;
	return true;
}

bool UBigFishWeaponLibrary::PickTowerRewardOption(UObject* WorldContextObject, int32 SlotIndex)
{
	UWorld* World = WorldOf(WorldContextObject);
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	if (!State || !State->bTowerRewardOpen || SlotIndex < 0 || SlotIndex > 2)
	{
		return false;
	}

	const int32 BuffId = State->GetTowerRewardOptionId(SlotIndex);
	if (BuffId < 0)
	{
		return false;
	}

	State->bTowerRewardOpen = false;
	State->TowerOptionId0 = -1;
	State->TowerOptionId1 = -1;
	State->TowerOptionId2 = -1;
	return ApplyTowerBuffOption(WorldContextObject, BuffId);
}

bool UBigFishWeaponLibrary::NotifyTowerDefeated(UObject* WorldContextObject, AActor* Tower)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	UBigFishRunUpgradeState* State = World ? World->GetSubsystem<UBigFishRunUpgradeState>() : nullptr;
	if (!World || !GameMode || !State || !IsValid(Tower))
	{
		return false;
	}
	if (UBigFishRunLibrary::IsCombatBlocked(WorldContextObject))
	{
		return false;
	}

	bool bRunActive = false;
	bool bRunEnded = false;
	if (!ReadBoolField(GameMode, TEXT("bRunActive"), bRunActive) || !bRunActive
		|| !ReadBoolField(GameMode, TEXT("bRunEnded"), bRunEnded) || bRunEnded)
	{
		return false;
	}

	State->TowerDefeated += 1;
	if (UFunction* BeginTowerReward = GameMode->FindFunction(TEXT("BeginTowerReward")))
	{
		GameMode->ProcessEvent(BeginTowerReward, nullptr);
	}
	return true;
}
