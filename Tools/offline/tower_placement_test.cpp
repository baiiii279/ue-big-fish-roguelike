#include "BigFishTowerPlacement.h"

#include <cmath>
#include <cstdio>
#include <vector>

namespace
{
	int Failures = 0;
	int Passes = 0;

	void Expect(bool Condition, const char* Label)
	{
		if (Condition)
		{
			++Passes;
			return;
		}
		++Failures;
		std::printf("FAIL %s\n", Label);
	}

	bool FarEnough(const BigFishTowerPlacement::FPoint& A, const BigFishTowerPlacement::FPoint& B, double MinDistance)
	{
		const double DX = A.X - B.X;
		const double DY = A.Y - B.Y;
		return std::sqrt(DX * DX + DY * DY) >= MinDistance - 1e-9;
	}
}

int main()
{
	const double HalfExtent = 4000.0;
	const double EdgeMargin = 300.0;
	const double PlayerMinDistance = 600.0;
	const double SpacingMin = 400.0;
	const int Seed = 20261220;
	const BigFishTowerPlacement::FPoint Player = {0.0, 0.0};
	const double Limit = HalfExtent - EdgeMargin;

	std::vector<BigFishTowerPlacement::FPoint> Existing;
	std::vector<BigFishTowerPlacement::FPoint> FirstRun;
	bool AllFound = true;
	for (int Index = 0; Index < 8; ++Index)
	{
		BigFishTowerPlacement::FPoint Point;
		const bool Found = BigFishTowerPlacement::FindLocation(Seed, Index, Player.X, Player.Y, Existing.data(), static_cast<int>(Existing.size()), HalfExtent, EdgeMargin, PlayerMinDistance, SpacingMin, Point);
		Expect(Found, "eight towers fixed seed found");
		if (!Found)
		{
			AllFound = false;
			break;
		}
		Expect(std::fabs(Point.X) <= Limit + 1e-9 && std::fabs(Point.Y) <= Limit + 1e-9, "tower inside edge margin");
		Expect(FarEnough(Point, Player, PlayerMinDistance), "tower at least 600 from player");
		for (const BigFishTowerPlacement::FPoint& Other : Existing)
		{
			Expect(FarEnough(Point, Other, SpacingMin), "tower at least 400 from every existing tower");
		}
		Existing.push_back(Point);
		FirstRun.push_back(Point);
		std::printf("TOWER_POSITIONS seed=%d index=%d x=%.3f y=%.3f\n", Seed, Index, Point.X, Point.Y);
	}
	Expect(AllFound && Existing.size() == 8, "fixed seed produces eight towers");

	std::vector<BigFishTowerPlacement::FPoint> Replay;
	for (int Index = 0; Index < 8; ++Index)
	{
		BigFishTowerPlacement::FPoint Point;
		BigFishTowerPlacement::FindLocation(Seed, Index, Player.X, Player.Y, Replay.data(), static_cast<int>(Replay.size()), HalfExtent, EdgeMargin, PlayerMinDistance, SpacingMin, Point);
		Replay.push_back(Point);
	}
	Expect(Replay.size() == FirstRun.size(), "replay produces same count");
	for (size_t Index = 0; Index < FirstRun.size() && Index < Replay.size(); ++Index)
	{
		Expect(FirstRun[Index].X == Replay[Index].X && FirstRun[Index].Y == Replay[Index].Y, "same seed replay is bit identical");
	}

	BigFishTowerPlacement::FPoint OtherSeed;
	const bool OtherFound = BigFishTowerPlacement::FindLocation(Seed + 1, 0, Player.X, Player.Y, nullptr, 0, HalfExtent, EdgeMargin, PlayerMinDistance, SpacingMin, OtherSeed);
	Expect(OtherFound && (OtherSeed.X != FirstRun[0].X || OtherSeed.Y != FirstRun[0].Y), "different seed changes first tower position");

	BigFishTowerPlacement::FPoint Fallback;
	const bool FallbackFound = BigFishTowerPlacement::FindLocation(Seed, 0, Player.X, Player.Y, nullptr, 0, HalfExtent, EdgeMargin, 5230.0, SpacingMin, Fallback);
	Expect(FallbackFound, "lattice fallback finds corner when rejection band is tiny");
	Expect(std::fabs(Fallback.X + Limit) <= 1e-6 && std::fabs(Fallback.Y + Limit) <= 1e-6, "fallback uses deterministic 400 spacing lattice");
	Expect(FarEnough(Fallback, Player, 5230.0), "fallback still respects player distance");

	BigFishTowerPlacement::FPoint Missing;
	const bool MissingFound = BigFishTowerPlacement::FindLocation(Seed, 0, Player.X, Player.Y, nullptr, 0, HalfExtent, EdgeMargin, 5300.0, SpacingMin, Missing);
	Expect(!MissingFound, "infeasible player distance returns no location");

	if (Failures != 0)
	{
		std::printf("TOWER_PLACEMENT %d PASS / %d FAIL\n", Passes, Failures);
		return 1;
	}
	std::printf("TOWER_PLACEMENT %d PASS / 0 FAIL\n", Passes);
	return 0;
}
