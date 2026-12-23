#include "PlayerFeedbackActor.h"
#include "BigFishRunLibrary.h"
#include "Components/SceneComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"

ABigFishArenaFeedback::ABigFishArenaFeedback()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = Root;
	for (int32 Index = 0; Index < 4; ++Index)
	{
		const FName Name(*FString::Printf(TEXT("DustRing%d"), Index));
		UStaticMeshComponent* Ring = CreateDefaultSubobject<UStaticMeshComponent>(Name);
		Ring->SetupAttachment(Root);
		Ring->SetMobility(EComponentMobility::Movable);
		Ring->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Ring->SetGenerateOverlapEvents(false);
		Ring->SetCastShadow(false);
		Ring->SetReceivesDecals(false);
		Ring->SetVisibility(false);
		Ring->SetCanEverAffectNavigation(false);
		Ring->ComponentTags.Add(TEXT("ArenaDust"));
		DustRings.Add(Ring);
	}
	DustStartTimes.Init(-100.0f, 4);
	for (int32 Index = 0; Index < 10; ++Index)
	{
		const FName Name(*FString::Printf(TEXT("HitSpark%d"), Index));
		UStaticMeshComponent* Spark = CreateDefaultSubobject<UStaticMeshComponent>(Name);
		Spark->SetupAttachment(Root);
		Spark->SetMobility(EComponentMobility::Movable);
		Spark->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Spark->SetGenerateOverlapEvents(false);
		Spark->SetCastShadow(false);
		Spark->SetReceivesDecals(false);
		Spark->SetVisibility(false);
		Spark->SetCanEverAffectNavigation(false);
		Spark->ComponentTags.Add(TEXT("HitSpark"));
		HitSparks.Add(Spark);
	}
	HitSparkStartTimes.Init(-100.0f, 10);
	for (int32 Index = 0; Index < 4; ++Index)
	{
		const FName Name(*FString::Printf(TEXT("ShockwaveRing%d"), Index));
		UStaticMeshComponent* Ring = CreateDefaultSubobject<UStaticMeshComponent>(Name);
		Ring->SetupAttachment(Root);
		Ring->SetMobility(EComponentMobility::Movable);
		Ring->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Ring->SetGenerateOverlapEvents(false);
		Ring->SetCastShadow(false);
		Ring->SetReceivesDecals(false);
		Ring->SetVisibility(false);
		Ring->SetCanEverAffectNavigation(false);
		Ring->ComponentTags.Add(TEXT("ShockwaveFx"));
		ShockwaveRings.Add(Ring);
	}
	ShockwaveElapsed.Init(-1.0f, 4);
	ShockwaveTargetScales.Init(1.0f, 4);
	ShockwaveFxScales.Init(0.0f, 4);
	ShockwaveFxOpacities.Init(0.0f, 4);
}

void ABigFishArenaFeedback::BeginPlay()
{
	Super::BeginPlay();
	UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Game/Art/Env/SM_DustRing.SM_DustRing"));
	UMaterialInterface* Material = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Game/Art/Env/M_DustRing.M_DustRing"));
	for (int32 Index = 0; Index < DustRings.Num(); ++Index)
	{
		DustRings[Index]->SetStaticMesh(Mesh);
		UMaterialInstanceDynamic* Instance = Material ? UMaterialInstanceDynamic::Create(Material, this) : nullptr;
		DustMaterials.Add(Instance);
		if (Instance)
		{
			DustRings[Index]->SetMaterial(0, Instance);
		}
	}
	for (int32 Index = 0; Index < HitSparks.Num(); ++Index)
	{
		HitSparks[Index]->SetStaticMesh(Mesh);
		UMaterialInstanceDynamic* Instance = Material ? UMaterialInstanceDynamic::Create(Material, this) : nullptr;
		HitSparkMaterials.Add(Instance);
		if (Instance)
		{
			HitSparks[Index]->SetMaterial(0, Instance);
		}
	}
	HitSparkCursor = UBigFishRunLibrary::GetEnemyHitSparkSerial();
	for (int32 Index = 0; Index < ShockwaveRings.Num(); ++Index)
	{
		ShockwaveRings[Index]->SetStaticMesh(Mesh);
		UMaterialInstanceDynamic* Instance = Material ? UMaterialInstanceDynamic::Create(Material, this) : nullptr;
		ShockwaveMaterials.Add(Instance);
		if (Instance)
		{
			ShockwaveRings[Index]->SetMaterial(0, Instance);
		}
	}
}

void ABigFishArenaFeedback::PlayShockwave(const FVector& Center, float Radius)
{
	if (ShockwaveRings.Num() == 0 || Radius <= 0.0f)
	{
		return;
	}
	const int32 Index = NextShockwaveIndex;
	NextShockwaveIndex = (NextShockwaveIndex + 1) % ShockwaveRings.Num();
	ShockwaveRings[Index]->SetWorldLocation(FVector(Center.X, Center.Y, 2.0f));
	ShockwaveRings[Index]->SetWorldRotation(FRotator::ZeroRotator);
	ShockwaveTargetScales[Index] = FMath::Max(Radius / 50.0f, 0.01f);
	ShockwaveElapsed[Index] = 0.0f;
	++ShockwaveFxCount;
	UpdateShockwaves(0.0f, true);
}

void ABigFishArenaFeedback::SpawnDust(const FVector& Location, float TimeNow)
{
	if (DustRings.Num() == 0)
	{
		return;
	}
	const int32 Index = NextDustIndex;
	NextDustIndex = (NextDustIndex + 1) % DustRings.Num();
	UStaticMeshComponent* Ring = DustRings[Index];
	Ring->SetWorldLocation(FVector(Location.X, Location.Y, 2.0f));
	Ring->SetWorldRotation(FRotator::ZeroRotator);
	Ring->SetWorldScale3D(FVector(0.55f, 0.55f, 1.0f));
	Ring->SetVisibility(true);
	DustStartTimes[Index] = TimeNow;
	++DustCount;
}

void ABigFishArenaFeedback::UpdateDust(float DeltaSeconds, float TimeNow)
{
	ActiveDustCount = 0;
	for (int32 Index = 0; Index < DustRings.Num(); ++Index)
	{
		const float Age = TimeNow - DustStartTimes[Index];
		if (Age < 0.0f || Age >= DustLifetime)
		{
			DustRings[Index]->SetVisibility(false);
			continue;
		}
		const float Alpha = FMath::Clamp(Age / DustLifetime, 0.0f, 1.0f);
		const float Scale = FMath::Lerp(0.55f, 1.55f, Alpha);
		DustRings[Index]->SetWorldScale3D(FVector(Scale, Scale, 1.0f));
		if (DustMaterials.IsValidIndex(Index) && DustMaterials[Index])
		{
			DustMaterials[Index]->SetScalarParameterValue(TEXT("Opacity"), 0.55f * (1.0f - Alpha));
		}
		++ActiveDustCount;
	}
}

void ABigFishArenaFeedback::SpawnHitSpark(const FVector& Location, float TimeNow)
{
	if (HitSparks.Num() == 0)
	{
		return;
	}
	const int32 Index = HitSparkCount % HitSparks.Num();
	UStaticMeshComponent* Spark = HitSparks[Index];
	Spark->SetWorldLocation(Location);
	Spark->SetWorldRotation(FRotator(0.0f, FMath::Fmod(TimeNow * 137.0f + Index * 53.0f, 360.0f), 0.0f));
	Spark->SetWorldScale3D(FVector(0.22f, 0.22f, 1.0f));
	Spark->SetVisibility(true);
	HitSparkStartTimes[Index] = TimeNow;
	++HitSparkCount;
}

void ABigFishArenaFeedback::UpdateHitSparks(float DeltaSeconds, float TimeNow)
{
	ActiveHitSparkCount = 0;
	for (int32 Index = 0; Index < HitSparks.Num(); ++Index)
	{
		const float Age = TimeNow - HitSparkStartTimes[Index];
		if (Age < 0.0f || Age >= HitSparkLifetime)
		{
			HitSparks[Index]->SetVisibility(false);
			continue;
		}
		const float Alpha = FMath::Clamp(Age / HitSparkLifetime, 0.0f, 1.0f);
		const float Scale = FMath::Lerp(0.22f, 0.72f, Alpha);
		HitSparks[Index]->SetWorldScale3D(FVector(Scale, Scale, 1.0f));
		if (HitSparkMaterials.IsValidIndex(Index) && HitSparkMaterials[Index])
		{
			HitSparkMaterials[Index]->SetScalarParameterValue(TEXT("Opacity"), 0.9f * (1.0f - Alpha));
		}
		++ActiveHitSparkCount;
	}
}

void ABigFishArenaFeedback::ApplyShockwaveVisual(int32 Index, float Alpha)
{
	const float Target = ShockwaveTargetScales[Index];
	const float Scale = FMath::Lerp(Target * 0.15f, Target, Alpha);
	const float Opacity = 0.9f * (1.0f - Alpha);
	ShockwaveRings[Index]->SetWorldScale3D(FVector(Scale, Scale, 1.0f));
	ShockwaveRings[Index]->SetVisibility(true);
	ShockwaveFxScales[Index] = Scale;
	ShockwaveFxOpacities[Index] = Opacity;
	if (ShockwaveMaterials.IsValidIndex(Index) && ShockwaveMaterials[Index])
	{
		ShockwaveMaterials[Index]->SetScalarParameterValue(TEXT("Opacity"), Opacity);
	}
}

void ABigFishArenaFeedback::UpdateShockwaves(float DeltaSeconds, bool bFrozen)
{
	ActiveShockwaveCount = 0;
	const float Lifetime = FMath::Max(ShockwaveFxLifetime, 0.01f);
	for (int32 Index = 0; Index < ShockwaveRings.Num(); ++Index)
	{
		if (!bFrozen && ShockwaveElapsed[Index] >= 0.0f)
		{
			ShockwaveElapsed[Index] += DeltaSeconds;
		}
		const float Age = ShockwaveElapsed[Index];
		if (Age < 0.0f || Age >= Lifetime)
		{
			ShockwaveRings[Index]->SetVisibility(false);
			ShockwaveFxScales[Index] = 0.0f;
			ShockwaveFxOpacities[Index] = 0.0f;
			if (ShockwaveMaterials.IsValidIndex(Index) && ShockwaveMaterials[Index])
			{
				ShockwaveMaterials[Index]->SetScalarParameterValue(TEXT("Opacity"), 0.0f);
			}
			continue;
		}
		const float Alpha = FMath::Clamp(Age / Lifetime, 0.0f, 1.0f);
		ApplyShockwaveVisual(Index, Alpha);
		++ActiveShockwaveCount;
	}
}

void ABigFishArenaFeedback::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (DeltaSeconds <= 0.0f || !GetWorld())
	{
		return;
	}
	const float TimeNow = GetWorld()->GetTimeSeconds();
	UpdateShockwaves(DeltaSeconds, UBigFishRunLibrary::IsCombatBlocked(this));
	LastFeedbackTime = TimeNow;
	APawn* Pawn = UGameplayStatics::GetPlayerPawn(this, 0);
	if (!Pawn)
	{
		UpdateDust(DeltaSeconds, TimeNow);
		return;
	}
	const FVector Location = Pawn->GetActorLocation();
	FVector Delta = bHasLastLocation ? Location - LastPlayerLocation : FVector::ZeroVector;
	const float RawSpeed = Delta.Size2D() / DeltaSeconds;
	LastPlayerLocation = Location;
	bHasLastLocation = true;
	CurrentSpeed = FMath::FInterpTo(CurrentSpeed, RawSpeed, DeltaSeconds, 14.0f);
	if (RawSpeed > MoveThreshold)
	{
		CurrentDirection = FMath::VInterpNormalRotationTo(CurrentDirection, Delta.GetSafeNormal2D(), DeltaSeconds, 16.0f);
	}

	TArray<USpringArmComponent*> Arms;
	Pawn->GetComponents(Arms);
	USpringArmComponent* Boom = nullptr;
	for (USpringArmComponent* Arm : Arms)
	{
		if (Arm && (Arm->GetFName() == TEXT("CameraBoom") || !Boom))
		{
			Boom = Arm;
		}
	}

	const float Ramp = FMath::Clamp(CurrentSpeed / FMath::Max(LookaheadRampSpeed, 1.0f), 0.0f, 1.0f);
	const FVector DesiredOffset = CurrentDirection * LookaheadMax * Ramp * Ramp * Ramp;
	if (Boom)
	{
		Boom->TargetOffset = FMath::VInterpTo(Boom->TargetOffset, DesiredOffset, DeltaSeconds, 14.0f);
		CurrentLookaheadOffset = Boom->TargetOffset;
		CurrentLookahead = Boom->TargetOffset.Size2D();
	}

	TArray<UStaticMeshComponent*> Meshes;
	Pawn->GetComponents(Meshes);
	UStaticMeshComponent* Body = nullptr;
	for (UStaticMeshComponent* Mesh : Meshes)
	{
		if (Mesh && Mesh->GetFName() == TEXT("BodyMesh"))
		{
			Body = Mesh;
			break;
		}
	}
	const float SpeedFactor = FMath::Clamp((CurrentSpeed - MoveThreshold) / 260.0f, 0.0f, 1.0f);
	const float DesiredLean = MaxLeanDegrees * SpeedFactor;
	FQuat Lean = FQuat::Identity;
	if (Body)
	{
		FQuat Current = Body->GetComponentQuat();
		if (LastFinalBodyRotation.Equals(Current, 0.0001f))
		{
			Current = LastAppliedLean.Inverse() * Current;
		}
		if (DesiredLean > 0.01f && !CurrentDirection.IsNearlyZero())
		{
			const FVector Axis = FVector::CrossProduct(FVector::UpVector, CurrentDirection).GetSafeNormal();
			Lean = FQuat(Axis, FMath::DegreesToRadians(DesiredLean));
		}
		const FQuat Final = Lean * Current;
		Body->SetWorldRotation(Final);
		LastAppliedLean = Lean;
		LastFinalBodyRotation = Final;
	}
	CurrentLeanDegrees = DesiredLean;
	if (Body && DesiredLean > 0.01f && !CurrentDirection.IsNearlyZero())
	{
		const float ForwardTilt = FMath::Asin(FMath::Clamp(FVector::DotProduct(Body->GetUpVector(), CurrentDirection), -1.0, 1.0));
		MeasuredBodyLeanDegrees = FMath::RadiansToDegrees(ForwardTilt);
	}
	else
	{
		MeasuredBodyLeanDegrees = 0.0f;
	}

	if (APlayerController* PC = UGameplayStatics::GetPlayerController(this, 0))
	{
		ViewportWidth = 0;
		ViewportHeight = 0;
		PC->GetViewportSize(ViewportWidth, ViewportHeight);
		FVector2D ScreenPosition;
		if (ViewportWidth > 0 && ViewportHeight > 0 && PC->ProjectWorldLocationToScreen(Location, ScreenPosition, true))
		{
			PlayerScreenX = ScreenPosition.X;
			PlayerScreenY = ScreenPosition.Y;
			const double DX = ScreenPosition.X - ViewportWidth * 0.5;
			const double DY = ScreenPosition.Y - ViewportHeight * 0.5;
			PlayerScreenOffsetPx = static_cast<float>(FMath::Sqrt(DX * DX + DY * DY));
		}
	}

	TimeSinceDust += DeltaSeconds;
	if (RawSpeed > MoveThreshold && CurrentSpeed > MoveThreshold && TimeSinceDust >= DustInterval)
	{
		SpawnDust(Location, TimeNow);
		TimeSinceDust = 0.0f;
	}
	UpdateDust(DeltaSeconds, TimeNow);

	FVector HitLocation = FVector::ZeroVector;
	double HitTime = -1.0;
	uint64 HitSerial = 0;
	while (UBigFishRunLibrary::NextEnemyHitSpark(GetWorld(), HitSparkCursor, HitLocation, HitTime, HitSerial))
	{
		HitSparkCursor = HitSerial;
		if (HitTime >= 0.0 && HitTime <= static_cast<double>(TimeNow) + 0.001 && static_cast<double>(TimeNow) - HitTime < 0.25)
		{
			SpawnHitSpark(HitLocation, TimeNow);
		}
	}
	UpdateHitSparks(DeltaSeconds, TimeNow);
	const float ShakePulse = static_cast<float>(FMath::Clamp(UBigFishRunLibrary::GetEnemyHitShake(this), 0.0, 1.0));
	ShakeOffsetZ = ShakePulse * HitShakeMaxOffset;
	if (ShakePulse > 0.0f)
	{
		if (!bShakeActive)
		{
			bShakeActive = true;
			++ShakeActivationCount;
		}
		ShakePeakOffsetZ = FMath::Max(ShakePeakOffsetZ, ShakeOffsetZ);
	}
	else
	{
		bShakeActive = false;
	}
	if (Boom)
	{
		if (!bSocketOffsetCaptured)
		{
			BaseSocketOffsetZ = Boom->SocketOffset.Z;
			bSocketOffsetCaptured = true;
		}
		Boom->SocketOffset.Z = BaseSocketOffsetZ + ShakeOffsetZ;
	}
}
