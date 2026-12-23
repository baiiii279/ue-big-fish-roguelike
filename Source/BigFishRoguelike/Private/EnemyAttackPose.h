#pragma once

#include <cmath>

enum class EEnemyAttackPoseStyle : unsigned char
{
	None,
	Cast,
	Lunge,
	Contact
};

struct FEnemyAttackPoseSample
{
	double LocationZ = 0.0;
	double Pitch = 0.0;
	double Roll = 0.0;
	double Yaw = 0.0;
};

inline FEnemyAttackPoseSample EvaluateEnemyAttackPose(EEnemyAttackPoseStyle Style, double Elapsed, double Duration)
{
	FEnemyAttackPoseSample Sample;
	if (Style == EEnemyAttackPoseStyle::None || !(Duration > 0.0) || !(Elapsed >= 0.0) || Elapsed >= Duration)
	{
		return Sample;
	}

	constexpr double Pi = 3.14159265358979323846;
	const double Progress = Elapsed / Duration;
	const double Envelope = std::sin(Pi * Progress);
	switch (Style)
	{
	case EEnemyAttackPoseStyle::Cast:
		Sample.LocationZ = 10.0 * Envelope;
		Sample.Pitch = 16.0 * Envelope;
		Sample.Roll = 4.0 * Envelope * std::sin(2.0 * Pi * Progress);
		break;
	case EEnemyAttackPoseStyle::Lunge:
		Sample.LocationZ = 12.0 * Envelope;
		Sample.Pitch = 26.0 * Envelope;
		break;
	case EEnemyAttackPoseStyle::Contact:
		Sample.LocationZ = 6.0 * Envelope;
		Sample.Pitch = 18.0 * Envelope;
		break;
	default:
		break;
	}
	return Sample;
}
