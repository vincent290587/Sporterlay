#include "FireField.h"

#include "Components/PointLightComponent.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogFireField, Log, All);

AFireField::AFireField()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AFireField::Load()
{
	Fires.Reset();
	const FString Path = FPaths::IsRelative(CsvFile) ? FPaths::Combine(FPaths::ProjectDir(), CsvFile) : CsvFile;
	TArray<FString> Lines;
	if (!FFileHelper::LoadFileToStringArray(Lines, *Path))
	{
		UE_LOG(LogFireField, Error, TEXT("Can't read fires from %s"), *Path);
		return;
	}
	for (int32 i = 1; i < Lines.Num(); ++i)
	{
		TArray<FString> F;
		Lines[i].ParseIntoArray(F, TEXT(","));
		if (F.Num() >= 4)
		{
			Fires.Add(FVector4(FCString::Atod(*F[0]), FCString::Atod(*F[1]), FCString::Atod(*F[2]), FCString::Atod(*F[3])));
		}
	}
}

void AFireField::BeginPlay()
{
	Super::BeginPlay();
	Load();
	for (int32 i = 0; i < Pool; ++i)
	{
		UPointLightComponent* L = NewObject<UPointLightComponent>(this);
		L->SetMobility(EComponentMobility::Movable);
		L->SetupAttachment(RootComponent);
		L->SetIntensityUnits(ELightUnits::Candelas);
		L->SetCastShadows(i < Shadowed);
		L->SetVolumetricScatteringIntensity(VolumetricScattering);
		L->SetSourceRadius(8.0f);
		L->SetVisibility(false);
		L->RegisterComponent();
		Lights.Add(L);
	}
	UE_LOG(LogFireField, Log, TEXT("%d fires, %d lights"), Fires.Num(), Lights.Num());
}

void AFireField::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	Clock += DeltaSeconds;
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC || !PC->PlayerCameraManager)
	{
		return;
	}
	const FVector Eye = PC->PlayerCameraManager->GetCameraLocation();
	const double Reach2 = double(ReachCm) * ReachCm;
	TArray<TPair<double, int32>, TInlineAllocator<64>> Near;
	for (int32 i = 0; i < Fires.Num(); ++i)
	{
		const FVector4& F = Fires[i];
		const double D2 = FVector::DistSquared(FVector(F.X, F.Y, F.Z), Eye);
		if (D2 < Reach2)
		{
			Near.Add(TPair<double, int32>(D2, i));
		}
	}
	Near.Sort([](const TPair<double, int32>& A, const TPair<double, int32>& B) { return A.Key < B.Key; });
	for (int32 k = 0; k < Lights.Num(); ++k)
	{
		UPointLightComponent* L = Lights[k];
		if (k >= Near.Num())
		{
			L->SetVisibility(false);
			continue;
		}
		const int32 i = Near[k].Value;
		const FVector4& F = Fires[i];
		const int32 Kind = FMath::Clamp(int32(F.W), 0, 3);
		const float D = FMath::Sqrt(float(Near[k].Key));
		const float T = Clock;
		const float Flick = 0.82f + 0.12f * FMath::Sin(T * 9.0f + i * 1.3f) * FMath::Sin(T * 4.3f + i)
			+ 0.06f * FMath::Sin(T * 17.0f + i * 2.1f);
		const float Fade = 1.0f - FMath::SmoothStep(ReachCm - FadeCm, ReachCm, D);
		L->SetWorldLocation(FVector(F.X, F.Y, F.Z));
		L->SetLightColor(Kind == 3 ? PumpkinColor : Kind == 2 ? CandleColor : FireColor);
		L->SetAttenuationRadius(Kind == 3 ? PumpkinRadius : Radius[Kind]);
		L->SetIntensity((Kind == 3 ? PumpkinIntensity : Intensity[Kind]) * Flick * Fade);
		L->SetVisibility(true);
	}
}
