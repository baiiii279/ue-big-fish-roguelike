#include "BigFishRunLibrary.h"
#include "UObject/StructOnScope.h"

double UBigFishRunLibrary::FoldHeadStartBonus(double Value, double AddPerLevel, int32 HeadStartLevel)
{
	const int32 Level = FMath::Max(0, HeadStartLevel);
	return Value + AddPerLevel * static_cast<double>(Level);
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