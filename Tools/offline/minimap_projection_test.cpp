#include "BigFishMinimapProjection.h"

#include <cmath>
#include <cstdio>

namespace
{
	int Failures = 0;
	int Passes = 0;

	void ExpectNear(double Got, double Want, const char* Label, double Tolerance = 1e-9)
	{
		if (std::fabs(Got - Want) <= Tolerance)
		{
			++Passes;
			return;
		}
		++Failures;
		std::printf("FAIL %s got=%.12f want=%.12f\n", Label, Got, Want);
	}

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

	void ExpectPoint(double X, double Y, double Yaw, double WantX, double WantY, const char* Label)
	{
		const BigFishMinimapProjection::FPoint Point = BigFishMinimapProjection::ProjectWorldToMap(X, Y, Yaw, 4000.0);
		ExpectNear(Point.X, WantX, Label);
		ExpectNear(Point.Y, WantY, Label);
	}
}

int main()
{
	ExpectPoint(4000.0, 0.0, 0.0, 0.5, 0.0, "yaw0 world +X is screen up");
	ExpectPoint(0.0, 4000.0, 0.0, 1.0, 0.5, "yaw0 world +Y is screen right");
	ExpectPoint(-4000.0, 0.0, 0.0, 0.5, 1.0, "yaw0 world -X is screen down");
	ExpectPoint(0.0, -4000.0, 0.0, 0.0, 0.5, "yaw0 world -Y is screen left");
	ExpectPoint(0.0, 0.0, 0.0, 0.5, 0.5, "yaw0 origin is center");

	const BigFishMinimapProjection::FPoint Before = BigFishMinimapProjection::ProjectWorldToMap(0.0, 0.0, 0.0, 4000.0);
	const BigFishMinimapProjection::FPoint MoveD = BigFishMinimapProjection::ProjectWorldToMap(0.0, 600.0, 0.0, 4000.0);
	const BigFishMinimapProjection::FPoint MoveW = BigFishMinimapProjection::ProjectWorldToMap(600.0, 0.0, 0.0, 4000.0);
	Expect(MoveD.X > Before.X, "D world +Y moves map marker right");
	ExpectNear(MoveD.Y, Before.Y, "D does not move map marker vertically");
	Expect(MoveW.Y < Before.Y, "W world +X moves map marker up");
	ExpectNear(MoveW.X, Before.X, "W does not move map marker horizontally");

	ExpectPoint(0.0, 4000.0, 90.0, 0.5, 0.0, "yaw90 world +Y is screen up");
	ExpectPoint(4000.0, 0.0, 90.0, 0.0, 0.5, "yaw90 world +X is screen left");
	ExpectPoint(0.0, -4000.0, 90.0, 0.5, 1.0, "yaw90 world -Y is screen down");
	ExpectPoint(-4000.0, 0.0, 90.0, 1.0, 0.5, "yaw90 world -X is screen right");

	const double Axis = 2828.4271247461903;
	ExpectPoint(Axis, 0.0, 45.0, 0.25, 0.25, "yaw45 world +X is diagonal up-left");
	ExpectPoint(0.0, Axis, 45.0, 0.75, 0.25, "yaw45 world +Y is diagonal up-right");

	ExpectPoint(8000.0, -8000.0, 0.0, 0.0, 0.0, "off arena clamps to top-left");
	ExpectPoint(-8000.0, 8000.0, 0.0, 1.0, 1.0, "off arena clamps to bottom-right");

	const BigFishMinimapProjection::FPoint OldFormula = BigFishMinimapProjection::ProjectWorldToMap(0.0, 0.0, 0.0, 4000.0);
	const double LegacyX = (4000.0 + 4000.0) / 8000.0;
	const double LegacyY = (4000.0 - 0.0) / 8000.0;
	Expect(std::fabs(LegacyX - 0.5) > 1e-9 || std::fabs(LegacyY - 0.0) > 1e-9, "old world-axis formula disagrees with +X up table");
	ExpectNear(OldFormula.X, 0.5, "origin stays centered under old formula too");

	if (Failures != 0)
	{
		std::printf("MINIMAP_PROJECTION %d PASS / %d FAIL\n", Passes, Failures);
		return 1;
	}
	std::printf("MINIMAP_PROJECTION %d PASS / 0 FAIL\n", Passes);
	return 0;
}
