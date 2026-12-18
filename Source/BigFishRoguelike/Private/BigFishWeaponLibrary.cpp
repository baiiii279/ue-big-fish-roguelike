#include "BigFishWeaponLibrary.h"

#include "BigFishWeaponBase.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/UnrealType.h"

namespace
{
	UWorld* WorldOf(const UObject* WorldContextObject)
	{
		return GEngine ? GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::LogAndReturnNull) : nullptr;
	}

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

	double ReadBladeDamageBonus(const AGameModeBase* GameMode)
	{
		double Bonus = 0.0;
		ReadDoubleField(GameMode, TEXT("BladeDamageBonus"), Bonus);
		return Bonus;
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

	bool bHasBlade = false;
	for (TActorIterator<AWeaponBase> It(World); It; ++It)
	{
		if (It->GetOwner() == Owner)
		{
			It->WeaponDamage = TotalDamage;
			bHasBlade = true;
		}
	}

	if (bHasBlade)
	{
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
		Blade->OrbitRadius = BladeRadius;
		Blade->OrbitAngularSpeed = BladeAngularSpeed;
		Blade->ContactRadius = BladeContactRadius;
		Blade->SlotAngle = SlotAngle;
		Blade->bOrbit = true;
	}

	return true;
}

int32 UBigFishWeaponLibrary::GetWeaponChoice(UObject* WorldContextObject)
{
	return ReadWeaponChoice(WorldOf(WorldContextObject));
}

bool UBigFishWeaponLibrary::UsesOpeningProjectile(UObject* WorldContextObject)
{
	return ReadWeaponChoice(WorldOf(WorldContextObject)) == 0;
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
	const int32 Choice = ReadWeaponChoice(World);
	const double Step = ReadWeaponDamageUpgradeStep(GameMode, Choice);
	if (Step <= 0.0)
	{
		return 0;
	}

	return FMath::TruncToInt(ReadWeaponDamageBonus(GameMode, Choice) / Step);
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

	return true;
}
