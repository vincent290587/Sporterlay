// First-person rider on a RideRoute. Power comes from Sporterlay; speed is this world's own
// physics (gravity on the route's grade, rolling resistance, air drag, inertia), so climbs
// slow you down and descents speed you up. Nothing is sent back to the trainer.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "RiderPawn.generated.h"

class ARideRoute;
class IRideTrack;
class UCameraComponent;
class USporterlayLink;

UCLASS(Config = Game)
class SPORTERLAYWORLD_API ARiderPawn : public APawn
{
	GENERATED_BODY()

public:
	ARiderPawn();

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Rider")
	TObjectPtr<UCameraComponent> Camera;

	// Route to ride; when empty, the first RideRoute in the level, else the first other
	// actor that is a RideTrack (the Endless world).
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Rider")
	TObjectPtr<ARideRoute> Route;

	UPROPERTY(Transient)
	TObjectPtr<AActor> TrackActor;

	// --- physics (Config: [/Script/SporterlayWorld.RiderPawn] in DefaultGame.ini) ---
	UPROPERTY(EditAnywhere, Config, Category = "Rider|Physics", meta = (Units = "kg"))
	float TotalMassKg = 86.0f;  // rider + a ~10 kg gravel bike

	UPROPERTY(EditAnywhere, Config, Category = "Rider|Physics")
	float CdA = 0.39f;  // m², gravel bike: upright on flared bars, fat tyres

	UPROPERTY(EditAnywhere, Config, Category = "Rider|Physics")
	float Crr = 0.010f;  // 50-55 mm gravel tyres on a mixed road

	UPROPERTY(EditAnywhere, Config, Category = "Rider|Physics")
	float AirDensity = 1.225f;  // kg/m³

	UPROPERTY(EditAnywhere, Config, Category = "Rider|Physics")
	float DrivetrainEfficiency = 0.975f;

	// --- view ---
	UPROPERTY(EditAnywhere, Category = "Rider|View", meta = (Units = "cm"))
	float EyeHeight = 160.0f;

	// Distance right of the route's centre line (keep right).
	UPROPERTY(EditAnywhere, Category = "Rider|View", meta = (Units = "cm"))
	float LaneOffset = 150.0f;

	// The camera looks at the road this far ahead, which smooths corners.
	UPROPERTY(EditAnywhere, Category = "Rider|View", meta = (Units = "cm"))
	float LookAhead = 1200.0f;

	// Show speed, power and grade in the corner (Sporterlay's HUD has the rest).
	UPROPERTY(EditAnywhere, Config, Category = "Rider|View")
	bool bShowDebugText = true;

	UFUNCTION(BlueprintPure, Category = "Rider")
	float GetSpeedKmh() const { return Speed * 3.6f; }

	UFUNCTION(BlueprintPure, Category = "Rider")
	float GetGrade() const { return Grade; }

	UFUNCTION(BlueprintPure, Category = "Rider")
	float GetDistanceKm() const { return (float)(Odometer / 100000.0); }

	// cm along the road (where the camera is)
	double GetRoadDistance() const { return Distance; }

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	// Space or M (or Sporterlay's "Mark this spot" Click button): a screenshot and a line in
	// <project>/Saved/Marks/marks.txt with the map, the distance and a command line that comes
	// back to the spot, like the Godot world's marks.
	void Mark();

	// Command line (like the Godot world's): -at=1500 start that many m along the route,
	// -power=200 fixed W while Sporterlay is quiet, -shot=path.png save a screenshot after
	// -shotdelay=10 s (shaders, Lumen and streaming settle) and quit, -bench=40 ride that
	// many s after a 5 s warm-up, log the frame rate and quit.
	float ManualPower = 0.0f;

private:
	FString ShotPath;
	float ShotDelay = 10.0f;
	float BenchSeconds = 0.0f;
	float Clock = 0.0f;
	int32 ShotState = 0;
	TArray<float> FrameTimes;
	void CommandLineTick(float DeltaSeconds);

	TWeakObjectPtr<USporterlayLink> Link;
	float Speed = 0.0f;     // m/s
	IRideTrack* Track = nullptr;
	double Distance = 0.0;  // cm along the route (wraps on a loop)
	double Odometer = 0.0;  // cm ridden
	float Grade = 0.0f;     // %, smoothed
	bool bPlaced = false;
	double LastMark = -1.0e9;
	FString Flash;
	float FlashLeft = 0.0f;

	void Integrate(float Watts, float Dt);
	void Place(float Dt);
};
