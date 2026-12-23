#include "BigFishSpawnLibrary.h"

FSoftClassPath UBigFishSpawnLibrary::PickWeightedClass(float WeightA, float WeightB, float WeightC, FSoftClassPath ClassA, FSoftClassPath ClassB, FSoftClassPath ClassC)
{
	const float Total = WeightA + WeightB + WeightC;
	if (Total <= 0.0f)
	{
		return ClassA;
	}

	const float Roll = FMath::FRand() * Total;
	if (Roll < WeightA)
	{
		return ClassA;
	}

	if (Roll < WeightA + WeightB)
	{
		return ClassB;
	}

	return ClassC;
}