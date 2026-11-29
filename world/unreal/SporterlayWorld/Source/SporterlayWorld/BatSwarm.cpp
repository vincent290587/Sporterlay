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

FTransform ABatSwarm::At(const FBat& B, float T) const
{
	const float A = B.Phase + B.Speed * T;
	const FVector P = B.Centre + FVector(FMath::Cos(A) * B.Radius, FMath::Sin(A) * B.Radius,
		B.Height + 120.0f * FMath::Sin(T * 2.3f + B.Phase * 3.0f));
	// heading along the circle, banked into the turn
	const float Dir = B.Speed >= 0.0f ? 1.0f : -1.0f;
	const float Yaw = FMath::RadiansToDegrees(A) + 90.0f * Dir;
	const FRotator R(0.0f, Yaw, -25.0f * Dir);
	return FTransform(R, P, FVector(B.Scale));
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
