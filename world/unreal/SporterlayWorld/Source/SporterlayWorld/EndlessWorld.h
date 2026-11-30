// The Endless world: a road that never ends, generated from the seed ahead of the rider and
// dropped behind them, with the ground built in tiles on worker threads around it. The
// generator is the Godot world's (EndlessGen.h), so a seed gives the same road in both.
//
// Near tiles (256 m, 4 m grid) cover the road from 400 m behind to 1.8 km ahead, 600 m
// either side; far tiles (1 km, 16 m grid) ring the rider out to 4.2 km. Tiles are
// procedural meshes, reused from a pool. The road is a ribbon in 200 m chunks.
//
// Command line: -seed=7 (default: Seed below).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Tasks/Task.h"
#include "EndlessGen.h"
#include "RideTrack.h"
#include "TreeField.h"
#include "EndlessWorld.generated.h"

class UMaterialInterface;
class UProceduralMeshComponent;
class UInstancedStaticMeshComponent;
class ARiderPawn;
class ADirectionalLight;
class AExponentialHeightFog;
class APostProcessVolume;

// How one kind of prop the scatter places ("broad", "grass_mid", "rock", ...) is drawn: the
// variant picks a mesh (variant % meshes); sized like a TreeField species.
USTRUCT(BlueprintType)
struct FEndlessKind
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Kind")
	FTreeSpecies Look;

	// Per mesh (same order as Look.Meshes): a material for its slot 0, none: its own (or Look's).
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Kind")
	TArray<TObjectPtr<UMaterialInterface>> MeshMaterial;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Kind", meta = (Units = "m"))
	float CullM = 1300.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Kind")
	bool bShadows = true;
};

UCLASS()
class SPORTERLAYWORLD_API AEndlessWorld : public AActor, public IRideTrack
{
	GENERATED_BODY()

public:
	AEndlessWorld();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Endless")
	int32 Seed = 7;

	// Ground: base colour from the vertex colour (sRGB), alpha = canyon rock.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Endless")
	TObjectPtr<UMaterialInterface> GroundMaterial;

	// Road ribbon: U runs 0..1 across asphalt and shoulders, V is m along.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Endless")
	TObjectPtr<UMaterialInterface> RoadMaterial;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Endless", meta = (Units = "m"))
	float RoadShoulder = 1.2f;

	// Props by the scatter's kind names; kinds not listed aren't drawn.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Endless")
	TMap<FName, FEndlessKind> Kinds;

	// Time per frame for adding props to the scene.
	UPROPERTY(EditAnywhere, Category = "Endless", meta = (Units = "ms"))
	float PropBudgetMs = 1.5f;

	// Ground tile tasks running at once.
	UPROPERTY(EditAnywhere, Category = "Endless")
	int32 MaxTasks = 8;

	// Finished tiles turned into meshes per frame.
	UPROPERTY(EditAnywhere, Category = "Endless")
	int32 TilesPerFrame = 2;

	// The seed's biomes, cols and road at a few distances, for comparing with the Godot
	// world (godot ... -- --world=endless --describe).
	UFUNCTION(BlueprintCallable, Category = "Endless")
	static FString DescribeSeed(int32 InSeed);

	// IRideTrack
	virtual double TrackLength() const override { return 1.0e14; }
	virtual double WrapTrackDistance(double Distance) const override { return FMath::Max(Distance, 0.0); }
	virtual FVector TrackLocationAt(double Distance) override;
	virtual FVector TrackRightAt(double Distance) override;
	virtual float TrackGradeAt(double Distance) override;

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void Tick(float DeltaSeconds) override;

	// the biome at a road distance (m)
	FString BiomeAt(double S) const { return Land.Biomes.NameAt(S); }

private:
	Endless::FLand Land;
	Endless::FRoute Route;
	bool bReady = false;
	bool bPrimed = false;

	TMap<FIntVector, TObjectPtr<UProceduralMeshComponent>> Tiles;
	TMap<FIntVector, UE::Tasks::TTask<TSharedPtr<Endless::FTile>>> Tasks;
	TSet<FIntVector> Want;
	double WantAt = -1.0e9;

	UPROPERTY(Transient)
	TArray<TObjectPtr<UProceduralMeshComponent>> TilePool;

	UPROPERTY(Transient)
	TMap<int32, TObjectPtr<UProceduralMeshComponent>> Roads;

	UPROPERTY(Transient)
	TArray<TObjectPtr<UProceduralMeshComponent>> RoadPool;

	UPROPERTY(Transient)
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> PropPool;

	// a tile's prop components, and the groups still to add (a few a frame)
	TMap<FIntVector, TArray<TObjectPtr<UInstancedStaticMeshComponent>>> TileProps;
	TMap<FIntVector, int32> TileGen;   // bumped each time a tile lands, so stale props are dropped
	int32 NextGen = 0;
	struct FPendingProps
	{
		FIntVector Key;
		int32 Gen;
		FVector Origin;
		Endless::FPropGroup Group;
	};
	TArray<FPendingProps> PendingProps;
	int32 PendingHead = 0;
	TSharedPtr<const Endless::FKindTable> KindTable;
	TArray<const FEndlessKind*> KindRows;

	TWeakObjectPtr<ARiderPawn> Rider;

	// the biomes' light (EndlessSky): the level's sun, fog and post process, blended by
	// where the rider is
	TWeakObjectPtr<ADirectionalLight> Sun;
	TWeakObjectPtr<AExponentialHeightFog> Fog;
	TWeakObjectPtr<APostProcessVolume> Post;
	float SunBase = 0.0f;
	float FogBase = 0.0f;
	FLinearColor FogColourBase;
	Endless::FBiomeWeights SkyApplied;
	bool bSkyFound = false;
	void FindSky();
	void UpdateSky(double S);

	void BuildKindTable();
	int32 BuildProps(double BudgetMs);
	void ReleaseProps(const FIntVector& Key);

	void Setup();
	void Update(double S);
	void Prime(double S);
	TSet<FIntVector> Wanted(double S);
	void StartTile(FIntVector Key);
	int32 Collect(int32 Limit);
	void AddTile(const Endless::FTile& T);
	void Unload();
	void UpdateRoads(double S);
	void BuildRoad(int32 Chunk, UProceduralMeshComponent* Mesh);
	UProceduralMeshComponent* TakeComponent(TArray<TObjectPtr<UProceduralMeshComponent>>& Pool, const TCHAR* Prefix);
	void ReleaseComponent(TArray<TObjectPtr<UProceduralMeshComponent>>& Pool, UProceduralMeshComponent* Mesh);
	double RiderDistanceM() const;
};
