// A distant thunderstorm (Transylvania): every so often lightning strikes somewhere round the
// valley. A directional light flashes two to four times over half a second, the sky lights up
// (a material parameter collection's "Flash", which the night sky material adds as a glow
// towards the strike), a jagged bolt with a branch or two stands in the sky for the flash, and
// the thunder follows after the time sound takes to get there, quieter the further it struck.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "LightningStorm.generated.h"

class UDirectionalLightComponent;
class UInstancedStaticMeshComponent;
class UMaterialInterface;
class UMaterialParameterCollection;
class USoundBase;
class UStaticMesh;

UCLASS()
class SPORTERLAYWORLD_API ALightningStorm : public AActor
{
	GENERATED_BODY()

public:
	ALightningStorm();

	// seconds between strikes (random in this range); the first comes after FirstDelay
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	FVector2D Gap = FVector2D(15.0, 45.0);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	float FirstDelay = 6.0f;

	// how far away strikes land (cm from the camera), and the bolt's height (cm)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	FVector2D Distance = FVector2D(150000.0, 700000.0);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	float BoltHeight = 250000.0f;

	// the flash's peak illuminance (lux) and colour
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	float FlashLux = 6.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	FLinearColor FlashColor = FLinearColor(0.75f, 0.82f, 1.0f);

	// a thin cylinder (along Z, 100 cm tall, 100 across: the engine's) drawn glowing
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	TObjectPtr<UStaticMesh> BoltMesh;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	TObjectPtr<UMaterialInterface> BoltMaterial;

	// gets "Flash" (0..1) and "FlashDir" (towards the strike) while it lights up
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	TObjectPtr<UMaterialParameterCollection> SkyParameters;

	// ordered near to far, in three equal groups: a strike plays one from its distance's third
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	TArray<TObjectPtr<USoundBase>> Thunder;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Storm")
	float ThunderVolume = 1.0f;

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

private:
	UPROPERTY()
	TObjectPtr<UDirectionalLightComponent> Light;
	UPROPERTY()
	TObjectPtr<UInstancedStaticMeshComponent> Bolt;
	FRandomStream Rng;
	float Clock = 0.0f;
	float NextStrike = 0.0f;
	float StrikeAt = -100.0f;            // when the current flash started
	TArray<FVector2D> Pulses;            // (start, length) of each pulse, from StrikeAt
	float ThunderAt = -1.0f;
	float ThunderGain = 1.0f;
	float ThunderFar = 0.0f;   // 0 at the nearest strike distance, 1 at the furthest
	FVector StrikeDir = FVector::ForwardVector;
	float HoldAt = -1.0f;   // -stormhold=T (screenshots): strike at T s and hold the flash for 2 s

	void Strike(const FVector& Eye);
	void BuildBolt(const FVector& Base);
	void SetFlash(float Amount);
};
