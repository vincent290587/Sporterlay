// Fire light along the road (Transylvania): every flame is drawn by a mesh, but only the ones
// near the camera light up. A fixed pool of point lights follows the nearest fires, fading in
// and out by distance so none pops, the nearest few with shadows, each flickering on its own.
// The cost stays the same however many fires there are (Godot's TransTorches does the same).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "FireField.generated.h"

class UPointLightComponent;

UCLASS()
class SPORTERLAYWORLD_API AFireField : public AActor
{
	GENERATED_BODY()

public:
	AFireField();

	// X,Y,Z,Kind rows (cm, Unreal axes; Kind 0 torch, 1 brazier, 2 candle,
	// 3 jack-o'-lantern). Absolute, or
	// relative to the project directory.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	FString CsvFile;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	int32 Pool = 24;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	int32 Shadowed = 4;

	// a fire lights up within this distance of the camera (cm), fading over the last FadeCm
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	float ReachCm = 9000.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	float FadeCm = 2500.0f;

	// candela per kind (torch, brazier, candle), and light radius (cm)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	FVector Intensity = FVector(60.0, 110.0, 15.0);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	FVector Radius = FVector(1800.0, 2400.0, 900.0);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	FLinearColor FireColor = FLinearColor(1.0f, 0.45f, 0.15f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	FLinearColor CandleColor = FLinearColor(1.0f, 0.58f, 0.25f);

	// the candle in a jack-o'-lantern: candela, radius (cm), colour
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	float PumpkinIntensity = 0.8f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	float PumpkinRadius = 300.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	FLinearColor PumpkinColor = FLinearColor(1.0f, 0.42f, 0.08f);

	// how strongly the lights show in volumetric fog (halos in the mist)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fire")
	float VolumetricScattering = 3.0f;

	UFUNCTION(BlueprintCallable, Category = "Fire")
	int32 GetFireCount() const { return Fires.Num(); }

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

private:
	TArray<FVector4> Fires;   // x, y, z, kind
	UPROPERTY()
	TArray<TObjectPtr<UPointLightComponent>> Lights;
	float Clock = 0.0f;
	void Load();
};
