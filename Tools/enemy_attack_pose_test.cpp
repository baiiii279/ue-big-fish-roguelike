#include <cmath>
#include <cstdio>
#include <initializer_list>

#include "../Source/BigFishRoguelike/Private/EnemyAttackPose.h"

namespace
{
	int Failures = 0;

	bool Near(double A, double B)
	{
		return std::fabs(A - B) < 1e-9;
	}

	void Expect(const char* Name, bool bCondition)
	{
		if (!bCondition)
		{
			std::printf("FAIL %s\n", Name);
			++Failures;
		}
	}

	void ExpectValue(const char* Name, double Actual, double Expected)
	{
		if (!Near(Actual, Expected))
		{
			std::printf("FAIL %s actual=%.12f expected=%.12f\n", Name, Actual, Expected);
			++Failures;
		}
	}

	bool IsNeutral(const FEnemyAttackPoseSample& Sample)
	{
		return Near(Sample.LocationZ, 0.0) && Near(Sample.Pitch, 0.0) && Near(Sample.Roll, 0.0) && Near(Sample.Yaw, 0.0);
	}
}

int main()
{
	constexpr double HalfPi = 1.57079632679489661923;

	for (const EEnemyAttackPoseStyle Style : {EEnemyAttackPoseStyle::Cast, EEnemyAttackPoseStyle::Lunge, EEnemyAttackPoseStyle::Contact})
	{
		Expect("start is neutral", IsNeutral(EvaluateEnemyAttackPose(Style, 0.0, 0.8)));
		Expect("end is neutral", IsNeutral(EvaluateEnemyAttackPose(Style, 0.8, 0.8)));
		Expect("after end is neutral", IsNeutral(EvaluateEnemyAttackPose(Style, 1.2, 0.8)));
		Expect("negative elapsed is neutral", IsNeutral(EvaluateEnemyAttackPose(Style, -0.01, 0.8)));
		Expect("zero duration is neutral", IsNeutral(EvaluateEnemyAttackPose(Style, 0.1, 0.0)));
		Expect("negative duration is neutral", IsNeutral(EvaluateEnemyAttackPose(Style, 0.1, -1.0)));
	}

	Expect("none is neutral at midpoint", IsNeutral(EvaluateEnemyAttackPose(EEnemyAttackPoseStyle::None, 0.4, 0.8)));

	const FEnemyAttackPoseSample CastMid = EvaluateEnemyAttackPose(EEnemyAttackPoseStyle::Cast, 0.4, 0.8);
	ExpectValue("cast midpoint z", CastMid.LocationZ, 10.0);
	ExpectValue("cast midpoint pitch", CastMid.Pitch, 16.0);
	ExpectValue("cast midpoint roll", CastMid.Roll, 0.0);
	ExpectValue("cast midpoint yaw", CastMid.Yaw, 0.0);

	const FEnemyAttackPoseSample LungeMid = EvaluateEnemyAttackPose(EEnemyAttackPoseStyle::Lunge, 0.25, 0.5);
	ExpectValue("lunge midpoint z", LungeMid.LocationZ, 12.0);
	ExpectValue("lunge midpoint pitch", LungeMid.Pitch, 26.0);
	ExpectValue("lunge midpoint roll", LungeMid.Roll, 0.0);
	ExpectValue("lunge midpoint yaw", LungeMid.Yaw, 0.0);

	const FEnemyAttackPoseSample ContactMid = EvaluateEnemyAttackPose(EEnemyAttackPoseStyle::Contact, 0.14, 0.28);
	ExpectValue("contact midpoint z", ContactMid.LocationZ, 6.0);
	ExpectValue("contact midpoint pitch", ContactMid.Pitch, 18.0);
	ExpectValue("contact midpoint roll", ContactMid.Roll, 0.0);
	ExpectValue("contact midpoint yaw", ContactMid.Yaw, 0.0);

	const FEnemyAttackPoseSample CastQuarter = EvaluateEnemyAttackPose(EEnemyAttackPoseStyle::Cast, 0.2, 0.8);
	ExpectValue("cast quarter z", CastQuarter.LocationZ, 10.0 * std::sin(HalfPi / 2.0));
	ExpectValue("cast quarter pitch", CastQuarter.Pitch, 16.0 * std::sin(HalfPi / 2.0));
	ExpectValue("cast quarter roll", CastQuarter.Roll, 4.0 * std::sin(HalfPi / 2.0));
	ExpectValue("cast quarter yaw", CastQuarter.Yaw, 0.0);

	Expect("cast and contact have distinct pitch", std::fabs(CastMid.Pitch - ContactMid.Pitch) > 1.0);
	Expect("lunge exceeds cast pitch", LungeMid.Pitch > CastMid.Pitch);
	Expect("cast leans sideways", std::fabs(CastQuarter.Roll) > 1.0);
	Expect("lunge stays in forward tilt", Near(LungeMid.Roll, 0.0));
	Expect("contact stays in forward tilt", Near(ContactMid.Roll, 0.0));

	std::printf("ENEMY_ATTACK_POSE_TEST failures=%d\n", Failures);
	return Failures == 0 ? 0 : 1;
}
