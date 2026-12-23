#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>

namespace BigFishTowerPlacement
{
	struct FPoint
	{
		double X = 0.0;
		double Y = 0.0;
	};

	struct FRandomStream
	{
		std::uint32_t Seed = 0;

		explicit FRandomStream(std::int32_t InSeed)
			: Seed(static_cast<std::uint32_t>(InSeed))
		{
		}

		float Fraction()
		{
			Seed = Seed * 196314165u + 907633515u;
			const std::uint32_t Bits = 0x3F800000u | (Seed >> 9);
			float Value = 0.0f;
			std::memcpy(&Value, &Bits, sizeof(Value));
			return Value - 1.0f;
		}

		double RandRange(double Min, double Max)
		{
			return Min + (Max - Min) * static_cast<double>(Fraction());
		}
	};

	inline bool FarEnough(double X, double Y, double OtherX, double OtherY, double MinDistance)
	{
		const double DX = X - OtherX;
		const double DY = Y - OtherY;
		return DX * DX + DY * DY >= MinDistance * MinDistance;
	}

	inline bool IsValidPosition(double X, double Y, double PlayerX, double PlayerY, const FPoint* Existing, int ExistingCount, double PlayerMinDistance, double SpacingMin)
	{
		if (!FarEnough(X, Y, PlayerX, PlayerY, PlayerMinDistance))
		{
			return false;
		}
		for (int Index = 0; Index < ExistingCount; ++Index)
		{
			if (!FarEnough(X, Y, Existing[Index].X, Existing[Index].Y, SpacingMin))
			{
				return false;
			}
		}
		return true;
	}

	inline bool FindLocation(std::int32_t BaseSeed, std::int32_t TowerIndex, double PlayerX, double PlayerY, const FPoint* Existing, int ExistingCount, double HalfExtent, double EdgeMargin, double PlayerMinDistance, double SpacingMin, FPoint& Out)
	{
		const double Limit = HalfExtent - (EdgeMargin > 0.0 ? EdgeMargin : 0.0);
		const double MinPlayer = PlayerMinDistance > 0.0 ? PlayerMinDistance : 0.0;
		const double MinSpacing = SpacingMin > 0.0 ? SpacingMin : 0.0;
		if (!(HalfExtent > 0.0) || !(Limit > 0.0) || (ExistingCount > 0 && !Existing))
		{
			return false;
		}

		const std::int32_t DerivedSeed = static_cast<std::int32_t>(
			static_cast<std::uint32_t>(BaseSeed) + 0x9E3779B9u * static_cast<std::uint32_t>(TowerIndex + 1));
		FRandomStream Stream(DerivedSeed);
		for (int Attempt = 0; Attempt < 64; ++Attempt)
		{
			const double X = Stream.RandRange(-Limit, Limit);
			const double Y = Stream.RandRange(-Limit, Limit);
			if (IsValidPosition(X, Y, PlayerX, PlayerY, Existing, ExistingCount, MinPlayer, MinSpacing))
			{
				Out.X = X;
				Out.Y = Y;
				return true;
			}
		}

		if (!(MinSpacing > 0.0))
		{
			return false;
		}
		const double GridCount = std::floor((2.0 * Limit) / MinSpacing) + 1.0;
		if (!(GridCount >= 1.0) || GridCount > 4096.0)
		{
			return false;
		}
		const std::uint64_t Count = static_cast<std::uint64_t>(GridCount);
		const std::uint64_t Total = Count * Count;
		const std::uint64_t Start = (static_cast<std::uint64_t>(static_cast<std::uint32_t>(TowerIndex)) * 2654435761ULL
			+ static_cast<std::uint32_t>(BaseSeed)) % Total;
		for (std::uint64_t Step = 0; Step < Total; ++Step)
		{
			const std::uint64_t Slot = (Start + Step) % Total;
			const double X = -Limit + MinSpacing * static_cast<double>(Slot % Count);
			const double Y = -Limit + MinSpacing * static_cast<double>(Slot / Count);
			if (IsValidPosition(X, Y, PlayerX, PlayerY, Existing, ExistingCount, MinPlayer, MinSpacing))
			{
				Out.X = X;
				Out.Y = Y;
				return true;
			}
		}
		return false;
	}
}
