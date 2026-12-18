#include "BigFishRunLibrary.h"
#include "Components/SceneComponent.h"
#include "GameFramework/Actor.h"
#include "UObject/StructOnScope.h"
#include "UObject/UnrealType.h"

void UBigFishRunLibrary::ApplyEnemyBodyAnim(AActor* Enemy, FVector RelativeLocation, FRotator RelativeRotation)
{
	if (!IsValid(Enemy))
	{
		return;
	}

	FObjectProperty* BodyProperty = FindFProperty<FObjectProperty>(Enemy->GetClass(), TEXT("BodyMesh"));
	USceneComponent* Body = BodyProperty ? Cast<USceneComponent>(BodyProperty->GetObjectPropertyValue_InContainer(Enemy)) : nullptr;
	if (!IsValid(Body))
	{
		return;
	}

	Body->SetRelativeLocationAndRotation(RelativeLocation, RelativeRotation);
}

double UBigFishRunLibrary::FoldHeadStartBonus(double Value, double AddPerLevel, int32 HeadStartLevel)
{
	const int32 Level = FMath::Max(0, HeadStartLevel);
	return Value + AddPerLevel * static_cast<double>(Level);
}

double UBigFishRunLibrary::PercentOf(double Value, double Max)
{
	if (Max <= 0.0)
	{
		return 0.0;
	}

	return FMath::Clamp(Value / Max, 0.0, 1.0);
}

double UBigFishRunLibrary::GetEnemyMoveSpeed(UObject* Enemy)
{
	if (!IsValid(Enemy))
	{
		return 0.0;
	}

	UFunction* Func = Enemy->FindFunction(TEXT("GetCurrentMoveSpeed"));
	if (!Func)
	{
		UE_LOG(LogTemp, Error, TEXT("%s has no GetCurrentMoveSpeed, speed forced to 0"), *GetNameSafe(Enemy));
		return 0.0;
	}

	FStructOnScope Parms(Func);
	for (TFieldIterator<FProperty> It(Func); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
	{
		FNumericProperty* Num = CastField<FNumericProperty>(*It);
		if (Num && Num->IsFloatingPoint() && !It->HasAnyPropertyFlags(CPF_ReturnParm))
		{
			Num->SetFloatingPointPropertyValue(It->ContainerPtrToValuePtr<void>(Parms.GetStructMemory()), 0.0);
		}
	}

	Enemy->ProcessEvent(Func, Parms.GetStructMemory());

	for (TFieldIterator<FProperty> It(Func); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
	{
		if (!It->HasAnyPropertyFlags(CPF_ReturnParm))
		{
			continue;
		}
		FNumericProperty* Num = CastField<FNumericProperty>(*It);
		if (Num && Num->IsFloatingPoint())
		{
			return static_cast<float>(Num->GetFloatingPointPropertyValue(It->ContainerPtrToValuePtr<void>(Parms.GetStructMemory())));
		}
	}

	return 0.f;
}