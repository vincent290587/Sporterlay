// Bats (Transylvania): each hunts in fast loops (a circle or a figure of eight 6-15 m across at
// 10.5-15.5 m/s, a flutter, now and then a dive), round a point that drifts slowly along its CSV
// circle (round a tower, over the road); pointed along its flight and banked into the turn. One instanced mesh moved every tick; the wings beat in the material (world position
// offset by PerInstanceRandom). Godot's TransBats does the same on the GPU.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "BatSwarm.generated.h"

class UInstancedStaticMeshComponent;
class UStaticMesh;

USTRUCT()
struct FBat
{
	GENERATED_BODY()
	FVector Centre = FVector::ZeroVector;
	float Scale = 1.0f;
	float Radius = 500.0f;   // cm
	float Speed = 1.0f;      // rad/s, negative: the other way round
	float Height = 500.0f;   // cm above the centre
	float Phase = 0.0f;
};

UCLASS()
class SPORTERLAYWORLD_API ABatSwarm : public AActor
{
	GENERATED_BODY()

public:
	ABatSwarm();

	// X,Y,Z,Scale,Radius,Speed,Height,Phase rows (cm, rad/s; Unreal axes)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Bats")
	FString CsvFile;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Bats")
	TObjectPtr<UStaticMesh> BatMesh;

	// only bats within this distance of the camera are flown each tick (cm)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Bats")
	float ActiveCm = 60000.0f;

	// how fast the hunting ground drifts round the CSV circle, x its speed
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Bats")
	float RoamPace = 0.3f;

	// the most a bat banks into a turn (radians)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Bats")
	float MaxBank = 1.0f;

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

private:
	UPROPERTY()
	TObjectPtr<UInstancedStaticMeshComponent> Ism;
	TArray<FBat> Bats;
	TArray<FTransform> Xf;
	float Clock = 0.0f;
	FVector Position(const FBat& B, float T) const;
	FTransform At(const FBat& B, float T) const;
};
