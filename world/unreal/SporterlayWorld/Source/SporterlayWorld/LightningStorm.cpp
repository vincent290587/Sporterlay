#include "LightningStorm.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Sound/SoundBase.h"

DEFINE_LOG_CATEGORY_STATIC(LogStorm, Log, All);

namespace
{
	constexpr float SpeedOfSoundCm = 34300.0f;
	constexpr float MaxThunderDelay = 9.0f;
}

ALightningStorm::ALightningStorm()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void ALightningStorm::BeginPlay()
{
	Super::BeginPlay();
	Rng.Initialize(int32(FPlatformTime::Cycles() & 0x7fffffff));
	Light = NewObject<UDirectionalLightComponent>(this, TEXT("Flash"));
	Light->SetMobility(EComponentMobility::Movable);
	Light->SetupAttachment(RootComponent);
	Light->SetIntensity(0.0f);
	Light->SetLightColor(FlashColor);
	Light->SetCastShadows(true);
	Light->SetAtmosphereSunLight(false);
	Light->SetVisibility(false);
	Light->RegisterComponent();
	if (BoltMesh)
	{
		Bolt = NewObject<UInstancedStaticMeshComponent>(this, TEXT("Bolt"));
		Bolt->SetStaticMesh(BoltMesh);
		if (BoltMaterial)
		{
			Bolt->SetMaterial(0, BoltMaterial);
		}
		Bolt->SetMobility(EComponentMobility::Movable);
		Bolt->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Bolt->SetCastShadow(false);
		Bolt->SetupAttachment(RootComponent);
		Bolt->SetVisibility(false);
		Bolt->RegisterComponent();
	}
	NextStrike = FirstDelay;
	if (FParse::Value(FCommandLine::Get(), TEXT("stormhold="), HoldAt))
	{
		NextStrike = HoldAt;
	}
	SetFlash(0.0f);
}

void ALightningStorm::SetFlash(float Amount)
{
	if (SkyParameters)
	{
		UKismetMaterialLibrary::SetScalarParameterValue(this, SkyParameters, TEXT("Flash"), Amount);
		UKismetMaterialLibrary::SetVectorParameterValue(this, SkyParameters, TEXT("FlashDir"),
			FLinearColor(StrikeDir.X, StrikeDir.Y, StrikeDir.Z, 0.0f));
	}
}

void ALightningStorm::BuildBolt(const FVector& Base)
{
	if (!Bolt)
	{
		return;
	}
	Bolt->ClearInstances();
	TArray<FTransform> Segs;
	// a jagged line from the cloud base down to the ground, plus a branch or two off it
	auto Line = [&](FVector From, const FVector& To, int32 Steps, float Wander, float Width)
	{
		for (int32 k = 1; k <= Steps; ++k)
		{
			const float T = float(k) / Steps;
			FVector P = FMath::Lerp(From, To, T);
			if (k < Steps)
			{
				P += FVector(Rng.FRandRange(-Wander, Wander), Rng.FRandRange(-Wander, Wander), 0.0f);
			}
			const FVector D = P - From;
			const float Len = D.Size();
			if (Len > 1.0f)
			{
				const FQuat Q = FQuat::FindBetweenNormals(FVector::UpVector, D / Len);
				Segs.Add(FTransform(Q, From + D * 0.5f, FVector(Width / 100.0f, Width / 100.0f, Len / 100.0f)));
			}
			From = P;
		}
	};
	const FVector Top = Base + FVector(0.0f, 0.0f, BoltHeight);
	Line(Top, Base, 16, BoltHeight * 0.06f, 900.0f);
	const int32 Branches = Rng.RandRange(1, 3);
	for (int32 b = 0; b < Branches; ++b)
	{
		const float T = Rng.FRandRange(0.15f, 0.6f);
		const FVector From = FMath::Lerp(Top, Base, T);
		const FVector To = From + FVector(Rng.FRandRange(-1.0f, 1.0f), Rng.FRandRange(-1.0f, 1.0f), -0.8f) * BoltHeight * 0.35f;
		Line(From, To, 7, BoltHeight * 0.03f, 450.0f);
	}
	Bolt->AddInstances(Segs, false, true);
}

void ALightningStorm::Strike(const FVector& Eye)
{
	const float Yaw = Rng.FRandRange(0.0f, 2.0f * PI);
	const float Dist = Rng.FRandRange(Distance.X, Distance.Y);
	const FVector Base = Eye + FVector(FMath::Cos(Yaw), FMath::Sin(Yaw), 0.0f) * Dist + FVector(0.0f, 0.0f, -Eye.Z);
	StrikeDir = (Base + FVector(0.0f, 0.0f, BoltHeight * 0.5f) - Eye).GetSafeNormal();
	// the light comes from the strike, high: it throws the trees' shadows away from it
	const FVector From = (StrikeDir * FVector(1.0f, 1.0f, 0.0f)).GetSafeNormal() + FVector(0.0f, 0.0f, 1.2f);
	Light->SetWorldRotation((-From).Rotation());
	BuildBolt(Base);
	Pulses.Reset();
	float T = 0.0f;
	const int32 N = Rng.RandRange(2, 4);
	for (int32 i = 0; i < N; ++i)
	{
		const float Len = Rng.FRandRange(0.05f, 0.14f);
		Pulses.Add(FVector2D(T, Len));
		T += Len + Rng.FRandRange(0.04f, 0.18f);
	}
	StrikeAt = Clock;
	ThunderAt = Clock + FMath::Min(Dist / SpeedOfSoundCm, MaxThunderDelay);
	ThunderFar = FMath::Clamp((Dist - Distance.X) / FMath::Max(Distance.Y - Distance.X, 1.0f), 0.0f, 1.0f);
	ThunderGain = FMath::Clamp(1.4f - ThunderFar, 0.35f, 1.0f);
	NextStrike = Clock + Rng.FRandRange(Gap.X, Gap.Y);
	UE_LOG(LogStorm, Log, TEXT("lightning %.1f km off, %d pulses, thunder in %.1f s"), Dist / 100000.0f, N, ThunderAt - Clock);
}

void ALightningStorm::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	Clock += DeltaSeconds;
	FVector Eye = FVector::ZeroVector;
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController(); PC && PC->PlayerCameraManager)
	{
		Eye = PC->PlayerCameraManager->GetCameraLocation();
	}
	if (Clock >= NextStrike)
	{
		Strike(Eye);
	}
	// the flash: each pulse rises at once and dies away over its length
	float Amount = 0.0f;
	const float Since = Clock - StrikeAt;
	for (const FVector2D& P : Pulses)
	{
		const float U = (Since - P.X) / P.Y;
		if (U >= 0.0f && U <= 1.0f)
		{
			Amount = FMath::Max(Amount, FMath::Square(1.0f - U));
		}
	}
	// and a faint afterglow in the clouds for a moment
	if (Pulses.Num() > 0)
	{
		const FVector2D& Last = Pulses.Last();
		const float After = Since - (Last.X + Last.Y);
		if (After > 0.0f && After < 0.6f)
		{
			Amount = FMath::Max(Amount, 0.12f * (1.0f - After / 0.6f));
		}
	}
	if (HoldAt >= 0.0f && Since >= 0.0f && Since < 2.0f)
	{
		Amount = 1.0f;
	}
	Light->SetIntensity(FlashLux * Amount);
	Light->SetVisibility(Amount > 0.001f);
	if (Bolt)
	{
		Bolt->SetVisibility(Amount > 0.25f);
	}
	SetFlash(Amount);
	if (ThunderAt > 0.0f && Clock >= ThunderAt)
	{
		ThunderAt = -1.0f;
		if (Thunder.Num() > 0)
		{
			// near, middle and far thirds of the list (a crack close by, only the rumble far off)
			const int32 Per = FMath::Max(1, Thunder.Num() / 3);
			const int32 Third = FMath::Min(int32(ThunderFar * 3.0f), 2);
			const int32 Pick = FMath::Min(Third * Per + Rng.RandRange(0, Per - 1), Thunder.Num() - 1);
			USoundBase* S = Thunder[Thunder.Num() >= 3 ? Pick : Rng.RandRange(0, Thunder.Num() - 1)];
			if (S)
			{
				UGameplayStatics::PlaySound2D(this, S, ThunderVolume * ThunderGain, Rng.FRandRange(0.94f, 1.04f));
			}
		}
	}
}
