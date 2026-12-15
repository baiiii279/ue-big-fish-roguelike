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
	float ReadConfigFloat(const UObject* ConfigCDO, const TCHAR* Field, bool& bOutOk)
	{
		if (const FDoubleProperty* DoubleProperty = FindFProperty<FDoubleProperty>(ConfigCDO->GetClass(), Field))
		{
			return static_cast<float>(DoubleProperty->GetPropertyValue_InContainer(ConfigCDO));
		}

		if (const FFloatProperty* FloatProperty = FindFProperty<FFloatProperty>(ConfigCDO->GetClass(), Field))
		{
			return FloatProperty->GetPropertyValue_InContainer(ConfigCDO);
		}

		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: %s has no field %s"), *ConfigCDO->GetClass()->GetName(), Field);
		bOutOk = false;
		return 0.0f;
	}

	int32 ReadConfigInt(const UObject* ConfigCDO, const TCHAR* Field, bool& bOutOk)
	{
		const FIntProperty* IntProperty = FindFProperty<FIntProperty>(ConfigCDO->GetClass(), Field);
		if (!IntProperty)
		{
			UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: %s has no field %s"), *ConfigCDO->GetClass()->GetName(), Field);
			bOutOk = false;
			return 0;
		}

		return IntProperty->GetPropertyValue_InContainer(ConfigCDO);
	}
}

bool UBigFishWeaponLibrary::ApplyRunLoadout(UObject* WorldContextObject, APawn* Owner, TSubclassOf<AWeaponBase> OrbitBladeClass)
{
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::LogAndReturnNull) : nullptr;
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

	const FObjectPropertyBase* ConfigClassProperty = FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("GameConfigClass"));
	if (!ConfigClassProperty)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: game mode has no GameConfigClass"));
		return false;
	}

	UClass* ConfigClass = Cast<UClass>(ConfigClassProperty->GetObjectPropertyValue_InContainer(GameMode));
	if (!ConfigClass)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: GameConfigClass is empty"));
		return false;
	}

	const UObject* ConfigCDO = ConfigClass->GetDefaultObject();
	if (!ConfigCDO)
	{
		UE_LOG(LogTemp, Error, TEXT("ApplyRunLoadout: %s has no CDO"), *ConfigClass->GetName());
		return false;
	}

	bool bOk = true;
	const float PlayerMoveSpeed = ReadConfigFloat(ConfigCDO, TEXT("PlayerMoveSpeed"), bOk);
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

	for (TActorIterator<AWeaponBase> It(World); It; ++It)
	{
		if (It->GetOwner() == Owner)
		{
			return true;
		}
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

		Blade->WeaponDamage = BladeDamage;
		Blade->HitInterval = BladeHitInterval;
		Blade->OrbitRadius = BladeRadius;
		Blade->OrbitAngularSpeed = BladeAngularSpeed;
		Blade->ContactRadius = BladeContactRadius;
		Blade->SlotAngle = SlotAngle;
		Blade->bOrbit = true;
	}

	return true;
}