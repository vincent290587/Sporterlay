#include "RiderPawn.h"

#include "Camera/CameraComponent.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformFileManager.h"
#include "HAL/PlatformMisc.h"
#include "InputCoreTypes.h"
#include "Misc/DateTime.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "UnrealClient.h"
#include "RideRoute.h"
#include "RideTrack.h"
#include "SporterlayLink.h"

namespace
{
	constexpr float Gravity = 9.81f;
	constexpr float WheelInertiaKg = 1.5f;  // two gravel wheels' rotational inertia (50-55 mm tyres), as extra mass
	constexpr float MinDriveSpeed = 0.25f;  // m/s; caps the push force P / v when starting off (at 1.0, 30 W
	                                        // on 6.5 % never got going: P / 1 m/s is below what the climb takes)
	constexpr float MaxSpeed = 38.0f / 3.6f; // m/s: 38 km/h, downhill too
	constexpr float PhysicsStep = 1.0f / 120.0f;
}

ARiderPawn::ARiderPawn()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(RootComponent);
	Camera->SetFieldOfView(85.0f);
	AutoPossessPlayer = EAutoReceiveInput::Player0;
}

void ARiderPawn::BeginPlay()
{
	Super::BeginPlay();
	Link = GetWorld()->GetSubsystem<USporterlayLink>();
	const TCHAR* Cmd = FCommandLine::Get();
	float At = 0.0f;
	if (FParse::Value(Cmd, TEXT("at="), At))
	{
		Distance = At * 100.0f;
	}
	FParse::Value(Cmd, TEXT("power="), ManualPower);
	FParse::Value(Cmd, TEXT("shot="), ShotPath);
	FParse::Value(Cmd, TEXT("shotdelay="), ShotDelay);
	FParse::Value(Cmd, TEXT("bench="), BenchSeconds);
	if (!Route)
	{
		TActorIterator<ARideRoute> It(GetWorld());
		if (It)
		{
			Route = *It;
		}
	}
	TrackActor = Route;
	if (!TrackActor)
	{
		for (TActorIterator<AActor> It(GetWorld()); It; ++It)
		{
			if (It->Implements<URideTrack>())
			{
				TrackActor = *It;
				break;
			}
		}
	}
	Track = Cast<IRideTrack>(TrackActor);
}

void ARiderPawn::Integrate(float Watts, float Dt)
{
	// m dv/dt = P/v - m g (sin a + Crr cos a) - 1/2 rho CdA v^2
	const float Angle = FMath::Atan(Grade / 100.0f);
	const float Drive = Watts * DrivetrainEfficiency / FMath::Max(Speed, MinDriveSpeed);
	const float Resist = TotalMassKg * Gravity * (FMath::Sin(Angle) + Crr * FMath::Cos(Angle))
		+ 0.5f * AirDensity * CdA * Speed * Speed;
	const float Accel = (Drive - Resist) / (TotalMassKg + WheelInertiaKg);
	Speed = FMath::Clamp(Speed + Accel * Dt, 0.0f, MaxSpeed);
	// rolling resistance can't push you backwards: at a standstill on the flat, stay put
	if (Speed < 0.05f && Watts <= 0.0f && Grade >= 0.0f)
	{
		Speed = 0.0f;
	}
}

void ARiderPawn::Place(float Dt)
{
	const FVector Ground = Track->TrackLocationAt(Distance) + Track->TrackRightAt(Distance) * LaneOffset;
	const FVector AheadGround = Track->TrackLocationAt(Distance + LookAhead) + Track->TrackRightAt(Distance + LookAhead) * LaneOffset;
	const FVector Eye = Ground + FVector(0.0f, 0.0f, EyeHeight);
	FRotator Look = (AheadGround - Ground).Rotation();
	Look.Roll = 0.0f;
	// gentle turn-in, but snap on the first frame
	const FRotator Rot = bPlaced ? FMath::RInterpTo(GetActorRotation(), Look, Dt, 4.0f) : Look;
	SetActorLocationAndRotation(Eye, Rot);
	bPlaced = true;
}

void ARiderPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!Track)
	{
		if (bShowDebugText && GEngine)
		{
			GEngine->AddOnScreenDebugMessage(1, 0.0f, FColor::Orange, TEXT("No RideRoute in this level: place one and draw its spline"));
		}
		return;
	}
	const USporterlayLink* L = Link.Get();
	const float Watts = L && L->IsConnected() ? L->GetPower() : ManualPower;

	// grade follows the road with ~1 s lag, so a kink in the spline isn't a jolt
	const float TargetGrade = FMath::Clamp(Track->TrackGradeAt(Distance), -25.0f, 25.0f);
	Grade = FMath::FInterpTo(Grade, TargetGrade, DeltaSeconds, 1.0f);

	// fixed sub-steps: frame time varies a lot, the integration shouldn't
	float Left = FMath::Min(DeltaSeconds, 0.25f);
	while (Left > 0.0f)
	{
		const float Dt = FMath::Min(Left, PhysicsStep);
		Integrate(Watts, Dt);
		Distance += Speed * 100.0f * Dt;
		Odometer += Speed * 100.0f * Dt;
		Left -= Dt;
	}
	const double RouteLength = Track->TrackLength();
	Distance = Track->WrapTrackDistance(Distance);
	if (Distance >= RouteLength && RouteLength > 0.0f)  // end of an open route
	{
		Speed = 0.0f;
	}
	Place(DeltaSeconds);
	CommandLineTick(DeltaSeconds);

	const APlayerController* PC = Cast<APlayerController>(GetController());
	int32 Marks = Link.IsValid() ? Link->TakeMarks() : 0;
	if (PC && (PC->WasInputKeyJustPressed(EKeys::SpaceBar) || PC->WasInputKeyJustPressed(EKeys::M)))
	{
		++Marks;
	}
	if (Marks > 0)
	{
		Mark();
	}
	FlashLeft -= DeltaSeconds;

	if (bShowDebugText && GEngine)
	{
		const FString Status = !L ? TEXT("no link")
			: !L->GetError().IsEmpty() ? L->GetError()
			: L->IsConnected() ? TEXT("Sporterlay") : TEXT("waiting for Sporterlay (tray > Extras > Send power to the virtual world)");
		GEngine->AddOnScreenDebugMessage(1, 0.0f, FColor::White, FString::Printf(
			TEXT("%.0f W   %.1f km/h   %+.1f %%   %.2f km   [%s]"), Watts, Speed * 3.6f, Grade, GetDistanceKm(), *Status));
		if (FlashLeft > 0.0f)
		{
			GEngine->AddOnScreenDebugMessage(2, 0.0f, FColor::Yellow, Flash);
		}
	}
}

void ARiderPawn::Mark()
{
	// presses within 2 s count once (a key held or hit twice by mistake)
	const double Now = FPlatformTime::Seconds();
	if (Now - LastMark < 2.0)
	{
		return;
	}
	LastMark = Now;
	const FString Dir = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("Marks"));
	FPlatformFileManager::Get().GetPlatformFile().CreateDirectoryTree(*Dir);
	const FString Stamp = FDateTime::Now().ToString(TEXT("%Y-%m-%d_%H-%M-%S"));
	const FString Png = Dir / Stamp + TEXT(".png");
	FScreenshotRequest::RequestScreenshot(Png, false, false);
	const FString Map = GetWorld()->GetOutermost()->GetName().Replace(TEXT("/Temp/Autosaves"), TEXT(""))
		.Replace(TEXT("UEDPIE_0_"), TEXT(""));
	const float At = (float)(Distance / 100.0);
	const FString Base = FString::Printf(TEXT("UnrealEditor SporterlayWorld.uproject %s -game -windowed -ResX=1920 -ResY=1080"), *Map);
	const FString Lines = FString::Printf(
		TEXT("%s  %s at %.0f m (odometer %.2f km), %.1f km/h, %.0f fps\n  screenshot  %s\n  ride view   %s -at=%.0f -shot=out.png\n\n"),
		*Stamp, *Map, At, Odometer / 100000.0, Speed * 3.6f, 1.0f / FMath::Max(GetWorld()->GetDeltaSeconds(), 1e-4f),
		*Png, *Base, At);
	FFileHelper::SaveStringToFile(Lines, *(Dir / TEXT("marks.txt")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM,
		&IFileManager::Get(), FILEWRITE_Append);
	UE_LOG(LogTemp, Display, TEXT("Marked %s at %.0f m: %s"), *Map, At, *Png);
	Flash = FString::Printf(TEXT("Marked %.2f km for later"), At / 1000.0f);
	FlashLeft = 3.0f;
}

void ARiderPawn::CommandLineTick(float DeltaSeconds)
{
	Clock += DeltaSeconds;
	if (!ShotPath.IsEmpty())
	{
		if (ShotState == 0 && Clock >= ShotDelay)
		{
			FScreenshotRequest::RequestScreenshot(ShotPath, false, false);
			ShotState = 1;
		}
		else if (ShotState >= 1 && ++ShotState > 5)   // a few frames for the capture to land
		{
			UE_LOG(LogTemp, Display, TEXT("Screenshot saved to %s at %.0f m along the route (%.0f m ridden)"),
				*ShotPath, Distance / 100.0, Odometer / 100.0);
			FPlatformMisc::RequestExit(false);
		}
	}
	if (BenchSeconds > 0.0f && Clock > 5.0f)
	{
		FrameTimes.Add(DeltaSeconds);
		if (Clock > 5.0f + BenchSeconds)
		{
			TArray<float> Sorted = FrameTimes;
			Sorted.Sort();
			float Sum = 0.0f;
			for (float T : FrameTimes)
			{
				Sum += T;
			}
			const int32 N = Sorted.Num();
			float Worst = 0.0f;   // mean of the slowest 1 %
			const int32 K = FMath::Max(1, N / 100);
			for (int32 i = N - K; i < N; ++i)
			{
				Worst += Sorted[i];
			}
			UE_LOG(LogTemp, Display, TEXT("BENCH %d frames in %.1f s: %.1f fps average, %.1f fps 1%% low"),
				N, Sum, N / Sum, K / Worst);
			FPlatformMisc::RequestExit(false);
			BenchSeconds = 0.0f;
		}
	}
}
