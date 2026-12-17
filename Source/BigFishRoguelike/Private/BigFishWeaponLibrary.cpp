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

	void WriteStructInt(UStruct* Struct, uint8* Base, const TCHAR* Field, int32 Value)
	{
		if (!Struct || !Base)
		{
			return;
		}

		if (FIntProperty* IntProperty = FindFProperty<FIntProperty>(Struct, Field))
		{
			IntProperty->SetPropertyValue_InContainer(Base, Value);
			return;
		}

		if (FDoubleProperty* DoubleProperty = FindFProperty<FDoubleProperty>(Struct, Field))
		{
			DoubleProperty->SetPropertyValue_InContainer(Base, static_cast<double>(Value));
			return;
		}

		if (FFloatProperty* FloatProperty = FindFProperty<FFloatProperty>(Struct, Field))
		{
			FloatProperty->SetPropertyValue_InContainer(Base, static_cast<float>(Value));
		}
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

	int32 ReadUpgradeMaxLevel(const UObject* ConfigCDO)
	{
		int32 MaxLevel = 0;
		ReadIntField(ConfigCDO, TEXT("MaxUpgradeLevel"), MaxLevel);
		return MaxLevel;
	}

	int32 ReadCardLevel(UWorld* World, AGameModeBase* GameMode, int32 CardId)
	{
		const UObject* ConfigCDO = ReadConfigCDO(GameMode);
		if (!World || !GameMode || !ConfigCDO)
		{
			return 0;
		}

		switch (CardId)
		{
		case 0:
			return UBigFishWeaponLibrary::GetWeaponDamageUpgradeLevel(World);
		case 1:
		{
			double Step = 0.0;
			double MaxHealth = 0.0;
			double BaseHealth = 0.0;
			if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeMaxHealthAdd"), Step) || Step <= 0.0
				|| !ReadDoubleField(GameMode, TEXT("MaxHealth"), MaxHealth)
				|| !ReadDoubleField(ConfigCDO, TEXT("PlayerMaxHealth"), BaseHealth))
			{
				return 0;
			}

			return FMath::TruncToInt((MaxHealth - BaseHealth) / Step);
		}
		case 2:
		{
			double Step = 0.0;
			double Speed = 0.0;
			double BaseSpeed = 0.0;
			APawn* Pawn = UGameplayStatics::GetPlayerPawn(World, 0);
			if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeMoveSpeedAdd"), Step) || Step <= 0.0
				|| !ReadDoubleField(Pawn, TEXT("MoveSpeedRef"), Speed)
				|| !ReadDoubleField(ConfigCDO, TEXT("PlayerMoveSpeed"), BaseSpeed))
			{
				return 0;
			}

			return FMath::TruncToInt((Speed - BaseSpeed) / Step);
		}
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
			int32 BaseCount = 0;
			ReadIntField(ConfigCDO, TEXT("OrbitBladeCount"), BaseCount);
			TArray<AWeaponBase*> Blades;
			CollectOwnedBlades(World, UGameplayStatics::GetPlayerPawn(World, 0), Blades);
			return FMath::Max(0, Blades.Num() - BaseCount);
		}
		case 5:
		{
			int32 Level = 0;
			ReadIntField(GameMode, TEXT("RunSpreadLevel"), Level);
			return Level;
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
			TEXT("UpgradeWeightSpread")
		};

		if (CardId < 0 || CardId >= UE_ARRAY_COUNT(Fields))
		{
			return 0.0;
		}

		double Weight = 0.0;
		ReadDoubleField(ConfigCDO, Fields[CardId], Weight);
		return FMath::Max(0.0, Weight);
	}

	bool IsCardAvailable(int32 Choice, int32 CardId)
	{
		if (CardId < 0 || CardId > 5)
		{
			return false;
		}

		if (CardId == 3 || CardId == 5)
		{
			return Choice == 0;
		}

		if (CardId == 4)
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
		default:
			return FText::FromString(TEXT("未知强化"));
		}
	}

	bool WriteOptionStruct(UObject* GameMode, const TCHAR* Field, int32 CardId, const FText& Title, const FText& Description, int32 CurrentLevel, int32 MaxLevel)
	{
		FStructProperty* StructProperty = FindFProperty<FStructProperty>(GameMode->GetClass(), Field);
		if (!StructProperty)
		{
			UE_LOG(LogTemp, Error, TEXT("FillUpgradeOptions: %s has no field %s"), *GameMode->GetClass()->GetName(), Field);
			return false;
		}

		uint8* Base = StructProperty->ContainerPtrToValuePtr<uint8>(GameMode);
		WriteStructInt(StructProperty->Struct, Base, TEXT("OptionId"), CardId);
		WriteStructInt(StructProperty->Struct, Base, TEXT("CurrentLv"), CurrentLevel);
		WriteStructInt(StructProperty->Struct, Base, TEXT("MaxLv"), MaxLevel);

		FTextProperty* TitleProperty = FindFProperty<FTextProperty>(StructProperty->Struct, TEXT("Title"));
		FTextProperty* DescriptionProperty = FindFProperty<FTextProperty>(StructProperty->Struct, TEXT("Description"));
		if (!TitleProperty || !DescriptionProperty)
		{
			UE_LOG(LogTemp, Error, TEXT("FillUpgradeOptions: %s is not S_UpgradeOption"), Field);
			return false;
		}

		TitleProperty->SetPropertyValue_InContainer(Base, Title);
		DescriptionProperty->SetPropertyValue_InContainer(Base, Description);
		return true;
	}

	bool AddOrbitBlades(UWorld* World, APawn* Owner, const UObject* ConfigCDO)
	{
		int32 AddCount = 0;
		ReadIntField(ConfigCDO, TEXT("UpgradeBladeAdd"), AddCount);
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
		for (int32 Index = 0; Index < Blades.Num(); ++Index)
		{
			Blades[Index]->SlotAngle = 360.0f / static_cast<float>(Total) * Index;
		}

		for (int32 Index = Blades.Num(); Index < Total; ++Index)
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
				return false;
			}

			Blade->WeaponDamage = Template->WeaponDamage;
			Blade->HitInterval = Template->HitInterval;
			Blade->OrbitRadius = Template->OrbitRadius;
			Blade->OrbitAngularSpeed = Template->OrbitAngularSpeed;
			Blade->ContactRadius = Template->ContactRadius;
			Blade->SlotAngle = SlotAngle;
			Blade->bOrbit = true;
		}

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

bool UBigFishWeaponLibrary::CanStartLevelUp(UObject* WorldContextObject)
{
	UWorld* World = WorldOf(WorldContextObject);
	AGameModeBase* GameMode = World ? UGameplayStatics::GetGameMode(World) : nullptr;
	if (!GameMode)
	{
		UE_LOG(LogTemp, Error, TEXT("CanStartLevelUp: no game mode"));
		return false;
	}

	const int32 MaxLevel = ReadUpgradeMaxLevel(ReadConfigCDO(GameMode));
	if (MaxLevel <= 0)
	{
		UE_LOG(LogTemp, Error, TEXT("CanStartLevelUp: MaxUpgradeLevel is %d"), MaxLevel);
		return false;
	}

	int32 Level = 0;
	ReadIntField(GameMode, TEXT("Level"), Level);
	return Level < MaxLevel;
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

	const int32 MaxLevel = ReadUpgradeMaxLevel(ConfigCDO);
	const int32 Choice = ReadWeaponChoice(World);
	TArray<int32> Pool;
	for (int32 CardId = 0; CardId <= 5; ++CardId)
	{
		if (!IsCardAvailable(Choice, CardId))
		{
			continue;
		}

		if (ReadCardLevel(World, GameMode, CardId) >= MaxLevel)
		{
			continue;
		}

		if (ReadCardWeight(ConfigCDO, CardId) <= 0.0)
		{
			continue;
		}

		Pool.Add(CardId);
	}

	if (Pool.Num() == 0)
	{
		UE_LOG(LogTemp, Error, TEXT("FillUpgradeOptions: no upgrade card available"));
		return false;
	}

	TArray<int32> Remaining = Pool;
	TArray<int32> Picks;
	while (Picks.Num() < 3)
	{
		if (Remaining.Num() == 0)
		{
			Remaining = Pool;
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

		const int32 CurrentLevel = CardId == 0 ? DamageLevel : ReadCardLevel(World, GameMode, CardId);
		const FText Title = CardTitle(CardId);
		const FText Description = CardDescription(CardId, ConfigCDO, CardId == 0 ? DamageStep : 0.0);
		if (!WriteOptionStruct(GameMode, StructFields[Slot], CardId, Title, Description, CurrentLevel, MaxLevel))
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

		WriteDoubleField(GameMode, TEXT("Health"), Health + HealthAdd);
		return true;
	}
	case 2:
	{
		APawn* Pawn = UGameplayStatics::GetPlayerPawn(World, 0);
		double SpeedAdd = 0.0;
		double Speed = 0.0;
		if (!ReadDoubleField(ConfigCDO, TEXT("UpgradeMoveSpeedAdd"), SpeedAdd)
			|| !ReadDoubleField(Pawn, TEXT("MoveSpeedRef"), Speed))
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyUpgradeOption: move speed fields missing"));
			return false;
		}

		return WriteDoubleField(Pawn, TEXT("MoveSpeedRef"), Speed + SpeedAdd);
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
		return AddOrbitBlades(World, UGameplayStatics::GetPlayerPawn(World, 0), ConfigCDO);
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

	double SpreadAdd = 0.0;
	double MultiShotFan = 0.0;
	ReadDoubleField(ConfigCDO, TEXT("UpgradeSpreadAdd"), SpreadAdd);
	ReadDoubleField(ConfigCDO, TEXT("UpgradeMultiShotFanStep"), MultiShotFan);

	const int32 Count = 1 + MultiShot + SpreadLevel;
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
