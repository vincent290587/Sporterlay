#include "BatSwarm.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogBatSwarm, Log, All);

ABatSwarm::ABatSwarm()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

FVector ABatSwarm::Position(const FBat& B, float T) const
{
	// the hunting ground drifts slowly round the CSV circle (round a tower, along the road)...
	const float A = B.Phase + B.Speed * RoamPace * T;
	const FVector Ground = B.Centre + FVector(FMath::Cos(A) * B.Radius, FMath::Sin(A) * B.Radius, B.Height);
	// ...and the bat hunts insects in loops round it: a circle or a figure of eight, 6-15 m
	// across, flown fast (8-12 m/s), the eight turned its own way
	const float Seed = FMath::Frac(B.Phase * 7.31f);
	const float L = FMath::Clamp(B.Radius * 0.4f, 300.0f, 750.0f);
	const float Speed = FMath::Lerp(800.0f, 1200.0f, FMath::Frac(Seed * 13.7f));
	const bool bEight = Seed >= 0.45f;
	// an eight's path is ~1.5x a circle's per turn of U (same speed: slower U)
	const float W = (B.Speed >= 0.0f ? 1.0f : -1.0f) * Speed / (L * (bEight ? 1.5f : 1.0f));
	const float U = W * T + B.Phase;
	FVector2D Loop = bEight ? FVector2D(FMath::Sin(U) * L, FMath::Sin(2.0f * U) * L * 0.55f)   // a lemniscate
		: FVector2D(FMath::Cos(U), FMath::Sin(U)) * L;
	const float Turn = Seed * 2.0f * PI;
	Loop = FVector2D(Loop.X * FMath::Cos(Turn) - Loop.Y * FMath::Sin(Turn), Loop.X * FMath::Sin(Turn) + Loop.Y * FMath::Cos(Turn));
	// a bob, and now and then a dive after something
	const float P = B.Phase * 3.0f;
	const float Dive = -150.0f * FMath::Pow(FMath::Max(0.0f, FMath::Sin(T * 0.9f + P)), 12.0f);
	const float Bob = 50.0f * FMath::Sin(T * 1.7f + P) + 25.0f * FMath::Sin(T * 3.1f + 1.7f * P);
	return Ground + FVector(Loop.X, Loop.Y, Bob + Dive);
}

FTransform ABatSwarm::At(const FBat& B, float T) const
{
	// pointing along the smooth flight (the mesh's head is +Y, its back +Z), banked into the turn
	constexpr float Dt = 0.05f;
	const FVector P0 = Position(B, T - Dt), P1 = Position(B, T), P2 = Position(B, T + Dt);
	const FVector V = (P2 - P0).GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector);
	const FVector Acc = (P2 - 2.0f * P1 + P0) / (Dt * Dt);
	const FVector Side = FVector::CrossProduct(FVector::UpVector, V).GetSafeNormal();
	const float Bank = FMath::Clamp(0.7f * FMath::Atan2(FVector::DotProduct(Acc, Side), 981.0f), -MaxBank, MaxBank);
	const FVector Up = FQuat(V, -Bank).RotateVector(FVector::UpVector);
	const FRotator R = FRotationMatrix::MakeFromYZ(V, Up).Rotator();
	// the erratic flutter of a hunting bat: a small sideways twitch, the heading left alone
	const float Q = B.Phase * 5.0f;
	const FVector Flutter = Side * (12.0f * FMath::Sin(T * 17.0f + Q) + 8.0f * FMath::Sin(T * 29.0f + 2.0f * Q))
		+ FVector(0.0f, 0.0f, 8.0f * FMath::Sin(T * 23.0f + Q));
	return FTransform(R, P1 + Flutter, FVector(B.Scale));
}

void ABatSwarm::BeginPlay()
{
	Super::BeginPlay();
	const FString Path = FPaths::IsRelative(CsvFile) ? FPaths::Combine(FPaths::ProjectDir(), CsvFile) : CsvFile;
	TArray<FString> Lines;
	if (!FFileHelper::LoadFileToStringArray(Lines, *Path) || !BatMesh)
	{
		UE_LOG(LogBatSwarm, Error, TEXT("No bats: can't read %s or no mesh"), *Path);
		return;
	}
	for (int32 i = 1; i < Lines.Num(); ++i)
	{
		TArray<FString> F;
		Lines[i].ParseIntoArray(F, TEXT(","));
		if (F.Num() < 8)
		{
			continue;
		}
		FBat B;
		B.Centre = FVector(FCString::Atod(*F[0]), FCString::Atod(*F[1]), FCString::Atod(*F[2]));
		B.Scale = FCString::Atof(*F[3]);
		B.Radius = FCString::Atof(*F[4]);
		B.Speed = FCString::Atof(*F[5]);
		B.Height = FCString::Atof(*F[6]);
		B.Phase = FCString::Atof(*F[7]);
		Bats.Add(B);
	}
	Ism = NewObject<UInstancedStaticMeshComponent>(this, TEXT("Bats"));
	Ism->SetStaticMesh(BatMesh);
	Ism->SetMobility(EComponentMobility::Movable);
	Ism->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Ism->SetCastShadow(false);
	Ism->NumCustomDataFloats = 0;
	Ism->SetupAttachment(RootComponent);
	Ism->RegisterComponent();
	Xf.SetNum(Bats.Num());
	for (int32 i = 0; i < Bats.Num(); ++i)
	{
		Xf[i] = At(Bats[i], 0.0f);
	}
	Ism->AddInstances(Xf, false, true);
	UE_LOG(LogBatSwarm, Log, TEXT("%d bats"), Bats.Num());
}

void ABatSwarm::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!Ism || Bats.Num() == 0)
	{
		return;
	}
	Clock += DeltaSeconds;
	FVector Eye = FVector::ZeroVector;
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController(); PC && PC->PlayerCameraManager)
	{
		Eye = PC->PlayerCameraManager->GetCameraLocation();
	}
	const double Active2 = double(ActiveCm) * ActiveCm;
	for (int32 i = 0; i < Bats.Num(); ++i)
	{
		// far bats stay where they were: too small to see move
		if (FVector::DistSquared(Bats[i].Centre, Eye) < Active2)
		{
			Xf[i] = At(Bats[i], Clock);
		}
	}
	Ism->BatchUpdateInstancesTransforms(0, Xf, true, true, false);
}
