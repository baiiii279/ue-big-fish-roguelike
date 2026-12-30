#include "BigFishMenuLibrary.h"

#include "Blueprint/UserWidget.h"
#include "Blueprint/WidgetBlueprintLibrary.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Engine/GameInstance.h"
#include "GameFramework/GameModeBase.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/UnrealType.h"

namespace
{
	struct FMenuEntry
	{
		const TCHAR* Param;
		const TCHAR* Source;
	};

	const FMenuEntry MenuEntries[] =
	{
		{ TEXT("PriceHealth"), TEXT("UpgradePrice_Health") },
		{ TEXT("PriceSharp"), TEXT("UpgradePrice_Sharp") },
		{ TEXT("PriceStep"), TEXT("UpgradePrice_Step") },
		{ TEXT("PriceHeadStart"), TEXT("UpgradePrice_HeadStart") },
		{ TEXT("MaxUpgradeLevel"), TEXT("MaxUpgradeLevel") }
	};

	void ReleaseParams(UFunction* Function, uint8* Params)
	{
		for (TFieldIterator<FProperty> It(Function); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
		{
			It->DestroyValue_InContainer(Params);
		}
		FMemory::Free(Params);
	}

	int32 ReadSavedHealthLevel(UObject* GameInstance)
	{
		if (!GameInstance)
		{
			return 0;
		}
		const FObjectPropertyBase* SaveProperty = FindFProperty<FObjectPropertyBase>(GameInstance->GetClass(), TEXT("SaveRef"));
		UObject* Save = SaveProperty ? SaveProperty->GetObjectPropertyValue_InContainer(GameInstance) : nullptr;
		const FIntProperty* LevelProperty = Save ? FindFProperty<FIntProperty>(Save->GetClass(), TEXT("HealthLv")) : nullptr;
		return LevelProperty ? FMath::Max(0, LevelProperty->GetPropertyValue_InContainer(Save)) : 0;
	}
}

bool UBigFishMenuLibrary::BuildMenuFromConfig(UObject* WorldContextObject)
{
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::LogAndReturnNull) : nullptr;
	if (!World)
	{
		UE_LOG(LogTemp, Error, TEXT("BuildMenuFromConfig: no world from context"));
		return false;
	}

	UGameInstance* GameInstance = World->GetGameInstance();
	if (!GameInstance)
	{
		UE_LOG(LogTemp, Error, TEXT("BuildMenuFromConfig: no game instance"));
		return false;
	}

	AGameModeBase* GameMode = UGameplayStatics::GetGameMode(World);
	if (!GameMode)
	{
		UE_LOG(LogTemp, Error, TEXT("BuildMenuFromConfig: no game mode"));
		return false;
	}

	const FObjectPropertyBase* ConfigClassProperty = FindFProperty<FObjectPropertyBase>(GameMode->GetClass(), TEXT("GameConfigClass"));
	if (!ConfigClassProperty)
	{
		UE_LOG(LogTemp, Error, TEXT("BuildMenuFromConfig: game mode has no GameConfigClass"));
		return false;
	}

	UClass* ConfigClass = Cast<UClass>(ConfigClassProperty->GetObjectPropertyValue_InContainer(GameMode));
	if (!ConfigClass)
	{
		UE_LOG(LogTemp, Error, TEXT("BuildMenuFromConfig: GameConfigClass is empty"));
		return false;
	}

	const UObject* ConfigCDO = ConfigClass->GetDefaultObject();
	if (!ConfigCDO)
	{
		UE_LOG(LogTemp, Error, TEXT("BuildMenuFromConfig: %s has no CDO"), *ConfigClass->GetName());
		return false;
	}

	UFunction* BuildFunction = GameInstance->FindFunction(TEXT("BuildMenuView"));
	if (!BuildFunction)
	{
		UE_LOG(LogTemp, Error, TEXT("BuildMenuFromConfig: game instance has no BuildMenuView"));
		return false;
	}

	uint8* Params = static_cast<uint8*>(FMemory::Malloc(BuildFunction->ParmsSize));
	FMemory::Memzero(Params, BuildFunction->ParmsSize);
	for (TFieldIterator<FProperty> It(BuildFunction); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
	{
		It->InitializeValue_InContainer(Params);
	}

	for (const FMenuEntry& Entry : MenuEntries)
	{
		FIntProperty* ParamProperty = FindFProperty<FIntProperty>(BuildFunction, Entry.Param);
		FIntProperty* SourceProperty = FindFProperty<FIntProperty>(ConfigCDO->GetClass(), Entry.Source);

		if (!ParamProperty)
		{
			UE_LOG(LogTemp, Error, TEXT("BuildMenuFromConfig: BuildMenuView has no param %s"), Entry.Param);
			ReleaseParams(BuildFunction, Params);
			return false;
		}

		if (!SourceProperty)
		{
			UE_LOG(LogTemp, Error, TEXT("BuildMenuFromConfig: %s has no field %s"), *ConfigClass->GetName(), Entry.Source);
			ReleaseParams(BuildFunction, Params);
			return false;
		}

		const int32 Value = FCString::Strcmp(Entry.Param, TEXT("PriceHealth")) == 0
			? UBigFishMenuLibrary::GetHealthUpgradePrice(WorldContextObject)
			: SourceProperty->GetPropertyValue_InContainer(ConfigCDO);
		ParamProperty->SetPropertyValue_InContainer(Params, Value);
	}

	GameInstance->ProcessEvent(BuildFunction, Params);
	ReleaseParams(BuildFunction, Params);

	return true;
}

int32 UBigFishMenuLibrary::SetUserWidgetClassVisibility(UObject* WorldContextObject, TSubclassOf<UUserWidget> WidgetClass, bool bVisible)
{
	if (!WidgetClass)
	{
		UE_LOG(LogTemp, Error, TEXT("SetUserWidgetClassVisibility: widget class is empty"));
		return -1;
	}

	TArray<UUserWidget*> Found;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(WorldContextObject, Found, WidgetClass, true);

	const ESlateVisibility Target = bVisible ? ESlateVisibility::Visible : ESlateVisibility::Collapsed;
	for (UUserWidget* Widget : Found)
	{
		if (Widget)
		{
			Widget->SetVisibility(Target);
		}
	}

	return Found.Num();
}

int32 UBigFishMenuLibrary::GetHealthUpgradePrice(UObject* WorldContextObject)
{
	const int32 Level = ReadSavedHealthLevel(UGameplayStatics::GetGameInstance(WorldContextObject));
	static const int32 Prices[3] = { 2400, 3600, 4800 };
	return Prices[FMath::Clamp(Level, 0, 2)];
}
