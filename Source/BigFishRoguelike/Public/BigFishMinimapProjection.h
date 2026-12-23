#pragma once

#include <cmath>

namespace BigFishMinimapProjection
{
	struct FPoint
	{
		double X = 0.0;
		double Y = 0.0;
	};

	inline FPoint ProjectWorldToMap(double WorldX, double WorldY, double CameraYawDegrees, double HalfExtent)
	{
		constexpr double Pi = 3.14159265358979323846;
		const double YawRadians = CameraYawDegrees * Pi / 180.0;
		const double ForwardX = std::cos(YawRadians);
		const double ForwardY = std::sin(YawRadians);
		const double RightX = -ForwardY;
		const double RightY = ForwardX;
		const double SafeExtent = HalfExtent > 0.0 ? HalfExtent : 4000.0;
		const double Right = WorldX * RightX + WorldY * RightY;
		const double Forward = WorldX * ForwardX + WorldY * ForwardY;
		FPoint Out;
		Out.X = 0.5 + Right / (2.0 * SafeExtent);
		Out.Y = 0.5 - Forward / (2.0 * SafeExtent);
		Out.X = Out.X < 0.0 ? 0.0 : (Out.X > 1.0 ? 1.0 : Out.X);
		Out.Y = Out.Y < 0.0 ? 0.0 : (Out.Y > 1.0 ? 1.0 : Out.Y);
		return Out;
	}
}
