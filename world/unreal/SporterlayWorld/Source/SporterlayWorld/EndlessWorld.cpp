#include "EndlessWorld.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "ProceduralMeshComponent.h"
#include "RiderPawn.h"

DEFINE_LOG_CATEGORY_STATIC(LogEndless, Log, All);

using namespace Endless;

namespace
{
	constexpr double Ahead = 1800.0;        // road and tiles this far ahead...
	constexpr double Behind = 400.0;        // ...and behind
	constexpr double NearRadius = 600.0;    // near tiles within this of the road
	constexpr double FarRadius = 4200.0;    // far tiles within this of the rider
	constexpr double RoadChunk = 200.0;
	constexpr double RoadKeep = 6000.0;     // road kept either side: far tiles need to know where it goes
	constexpr double RoadReachForTiles = 1400.0;

	// Godot metres (x, y up, z) to Unreal cm (X = x, Y = z, Z = y)
	FVector ToUnreal(const FVector3f& P)
	{
		return FVector(P.X * 100.0, P.Z * 100.0, P.Y * 100.0);
	}

	// Per biome (EndlessSky.LOOKS, made Unreal's): the sun's Godot pitch and yaw, its colour
	// and strength (x the level's), fog tint and density (x the level's), exposure bias (EV),
	// saturation. The dusk forest is a real dusk: the sun on the horizon, the sky atmosphere
	// does the rest (Godot's is a moonlit night).
	struct FLook
	{
		float Pitch, Yaw;
		FLinearColor Light;
		float Energy;
		FLinearColor FogTint;
		float FogMul, Exposure, Saturation;
	};
	const FLook Looks[BiomeCount] = {
		{-38.0f, -35.0f, FLinearColor(1.0f, 0.96f, 0.88f), 1.0f, FLinearColor(1.0f, 1.0f, 1.0f), 1.0f, -0.7f, 1.0f},
		{-28.0f, -55.0f, FLinearColor(1.0f, 0.88f, 0.70f), 1.0f, FLinearColor(1.05f, 0.97f, 0.88f), 1.15f, -0.7f, 1.08f},
		{-5.0f, 95.0f, FLinearColor(1.0f, 0.50f, 0.28f), 0.9f, FLinearColor(0.8f, 0.6f, 0.6f), 2.5f, -1.3f, 0.85f},
		{-24.0f, 70.0f, FLinearColor(1.0f, 0.80f, 0.58f), 1.1f, FLinearColor(1.1f, 0.95f, 0.8f), 0.8f, -0.6f, 1.08f},
	};

	// Godot: Basis.from_euler(pitch, yaw) * FORWARD, the way the light shines, in Unreal axes
	FVector LightDir(float PitchDeg, float YawDeg)
	{
		const double P = FMath::DegreesToRadians(PitchDeg), Y = FMath::DegreesToRadians(YawDeg);
		return FVector(-FMath::Cos(P) * FMath::Sin(Y), -FMath::Cos(P) * FMath::Cos(Y), FMath::Sin(P));
	}

	FVector2D TileCentre(const FIntVector& Key)
	{
		const double Size = Key.Z == 1 ? FLand::FarTile : FLand::Tile;
		return FVector2D((Key.X + 0.5) * Size, (Key.Y + 0.5) * Size);
	}
}

AEndlessWorld::AEndlessWorld()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostPhysics;   // after the rider has moved
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Static);
}

void AEndlessWorld::Setup()
{
	if (bReady)
	{
		return;
	}
	FParse::Value(FCommandLine::Get(), TEXT("seed="), Seed);
	Land.Setup(Seed);
	Route.Setup(Seed, &Land);
	BuildKindTable();
	bReady = true;
	FString Plan;
	for (int32 K = 1; K < 7 && K < Land.Biomes.Kinds.Num(); ++K)
	{
		Plan += FString::Printf(TEXT(", %s at %.1f km"), BiomeNames[Land.Biomes.Kinds[K]], Land.Biomes.Starts[K] / 1000.0);
	}
	UE_LOG(LogEndless, Display, TEXT("Endless seed %d: valley%s"), Seed, *Plan);
}

void AEndlessWorld::BuildKindTable()
{
	TSharedPtr<FKindTable> T = MakeShared<FKindTable>();
	KindRows.Reset();
	FString Missing;
	for (const auto& It : Kinds)
	{
		FKindRow Row;
		for (const UStaticMesh* M : It.Value.Look.Meshes)
		{
			if (M)
			{
				Row.Bounds.Add(M->GetBoundingBox());
			}
		}
		if (Row.Bounds.Num() == 0)
		{
			Missing += TEXT(" ") + It.Key.ToString();
			continue;
		}
		Row.SizeM = It.Value.Look.SizeM;
		Row.bKeepProportions = It.Value.Look.bKeepProportions;
		Row.SinkM = It.Value.Look.SinkM;
		Row.bCenterOnBounds = It.Value.Look.bCenterOnBounds;
		T->Index.Add(It.Key, T->Rows.Add(Row));
		KindRows.Add(&It.Value);
	}
	KindTable = T;
	UE_LOG(LogEndless, Display, TEXT("Endless: %d prop kinds%s%s"), T->Rows.Num(), Missing.IsEmpty() ? TEXT("") : TEXT(", no meshes for"), *Missing);
}

void AEndlessWorld::BeginPlay()
{
	Super::BeginPlay();
	Setup();
	FindSky();
}

void AEndlessWorld::FindSky()
{
	if (TActorIterator<ADirectionalLight> It(GetWorld()); It)
	{
		Sun = *It;
		SunBase = It->GetLightComponent()->Intensity;
		It->GetLightComponent()->SetMobility(EComponentMobility::Movable);
	}
	if (TActorIterator<AExponentialHeightFog> It(GetWorld()); It)
	{
		Fog = *It;
		FogBase = It->GetComponent()->FogDensity;
		FogColourBase = It->GetComponent()->FogInscatteringLuminance;
	}
	for (TActorIterator<APostProcessVolume> It(GetWorld()); It; ++It)
	{
		if (It->bUnbound)
		{
			Post = *It;
			break;
		}
	}
	bSkyFound = true;
	for (float& W : SkyApplied.W)
	{
		W = -1.0f;
	}
}

void AEndlessWorld::UpdateSky(double S)
{
	if (!bSkyFound)
	{
		FindSky();
	}
	const FBiomeWeights W = Land.Biomes.Weights(S);
	bool bSame = true;
	for (int32 B = 0; B < BiomeCount; ++B)
	{
		bSame &= FMath::Abs(W.W[B] - SkyApplied.W[B]) < 1e-4f;
	}
	if (bSame)
	{
		return;   // unchanged: a still sun keeps its cached shadows
	}
	SkyApplied = W;
	FVector Dir = FVector::ZeroVector;
	FLinearColor Light(0, 0, 0, 0), FogTint(0, 0, 0, 0);
	float Energy = 0, FogMul = 0, Exposure = 0, Saturation = 0;
	for (int32 B = 0; B < BiomeCount; ++B)
	{
		const float K = W.W[B];
		if (K <= 0.0f)
		{
			continue;
		}
		const FLook& L = Looks[B];
		Dir += LightDir(L.Pitch, L.Yaw) * K;
		Light += L.Light * K;
		FogTint += L.FogTint * K;
		Energy += L.Energy * K;
		FogMul += L.FogMul * K;
		Exposure += L.Exposure * K;
		Saturation += L.Saturation * K;
	}
	if (ADirectionalLight* L = Sun.Get())
	{
		L->GetLightComponent()->SetWorldRotation(Dir.GetSafeNormal().Rotation());
		L->GetLightComponent()->SetLightColor(Light);
		L->GetLightComponent()->SetIntensity(SunBase * Energy);
	}
	if (AExponentialHeightFog* F = Fog.Get())
	{
		F->GetComponent()->SetFogDensity(FogBase * FogMul);
		F->GetComponent()->SetFogInscatteringColor(FogColourBase * FogTint);
	}
	if (APostProcessVolume* P = Post.Get())
	{
		P->Settings.bOverride_AutoExposureBias = true;
		P->Settings.AutoExposureBias = Exposure;
		P->Settings.bOverride_ColorSaturation = true;
		P->Settings.ColorSaturation = FVector4(Saturation, Saturation, Saturation, 1.0);
	}
}

void AEndlessWorld::EndPlay(const EEndPlayReason::Type Reason)
{
	for (auto& It : Tasks)
	{
		It.Value.Wait();
	}
	Tasks.Empty();
	Super::EndPlay(Reason);
}

FVector AEndlessWorld::TrackLocationAt(double Distance)
{
	Setup();
	return ToUnreal(Route.PositionAt(Distance / 100.0));
}

FVector AEndlessWorld::TrackRightAt(double Distance)
{
	Setup();
	return ToUnreal(Route.RightAt(Distance / 100.0)) / 100.0;
}

float AEndlessWorld::TrackGradeAt(double Distance)
{
	Setup();
	return (float)Route.GradeAt(Distance / 100.0);
}

double AEndlessWorld::RiderDistanceM() const
{
	if (const ARiderPawn* R = Rider.Get())
	{
		return R->GetRoadDistance() / 100.0;
	}
	return 0.0;
}

void AEndlessWorld::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	Setup();
	if (!Rider.IsValid())
	{
		Rider = Cast<ARiderPawn>(UGameplayStatics::GetPlayerPawn(this, 0));
	}
	const double S = RiderDistanceM();
	UpdateSky(S);
	if (!bPrimed)
	{
		Prime(S);
		bPrimed = true;
		return;
	}
	Update(S);
	Collect(TilesPerFrame);
	BuildProps(PropBudgetMs);
}

void AEndlessWorld::Prime(double S)
{
	const double T0 = FPlatformTime::Seconds();
	Update(S);
	while (Tasks.Num() > 0)
	{
		for (auto& It : Tasks)
		{
			It.Value.Wait();
		}
		Collect(100000);
		Update(S);
	}
	BuildProps(1.0e9);
	UE_LOG(LogEndless, Display, TEXT("Endless: %d tiles around %.0f m built in %.1f s"),
		Tiles.Num(), S, FPlatformTime::Seconds() - T0);
}

void AEndlessWorld::Update(double S)
{
	Route.Ensure(S + RoadKeep);
	Route.Trim(S - RoadKeep);
	UpdateRoads(S);
	if (FMath::Abs(S - WantAt) > 40.0)
	{
		WantAt = S;
		Want = Wanted(S);
		Unload();
	}
	if (Tasks.Num() >= MaxTasks)
	{
		return;
	}
	// start the nearest missing tiles (far ones count as 4x as far)
	const FVector3f Eye3 = Route.PositionAt(S);
	const FVector2D Eye(Eye3.X, Eye3.Z);
	TArray<TPair<double, FIntVector>> Missing;
	for (const FIntVector& Key : Want)
	{
		if (!Tiles.Contains(Key) && !Tasks.Contains(Key))
		{
			Missing.Add({FVector2D::DistSquared(TileCentre(Key), Eye) * (Key.Z == 1 ? 16.0 : 1.0), Key});
		}
	}
	Missing.Sort([](const TPair<double, FIntVector>& A, const TPair<double, FIntVector>& B) { return A.Key < B.Key; });
	for (const auto& M : Missing)
	{
		if (Tasks.Num() >= MaxTasks)
		{
			break;
		}
		StartTile(M.Value);
	}
}

TSet<FIntVector> AEndlessWorld::Wanted(double S)
{
	TSet<FIntVector> Out;
	const double T = FLand::Tile;
	const int32 R = (int32)FMath::CeilToDouble(NearRadius / T);
	for (double A = S - Behind; A <= S + Ahead; A += 64.0)
	{
		const FVector3f P = Route.PositionAt(A);
		const int32 Ci = (int32)FMath::FloorToDouble(P.X / T);
		const int32 Cj = (int32)FMath::FloorToDouble(P.Z / T);
		for (int32 J = Cj - R; J <= Cj + R; ++J)
		{
			for (int32 I = Ci - R; I <= Ci + R; ++I)
			{
				if (FVector2D::Distance(FVector2D((I + 0.5) * T, (J + 0.5) * T), FVector2D(P.X, P.Z)) < NearRadius + T * 0.71)
				{
					Out.Add(FIntVector(I, J, 0));
				}
			}
		}
	}
	const double Ft = FLand::FarTile;
	const FVector3f Eye = Route.PositionAt(S);
	const int32 Fr = (int32)FMath::CeilToDouble(FarRadius / Ft);
	const int32 Fi = (int32)FMath::FloorToDouble(Eye.X / Ft);
	const int32 Fj = (int32)FMath::FloorToDouble(Eye.Z / Ft);
	for (int32 J = Fj - Fr; J <= Fj + Fr; ++J)
	{
		for (int32 I = Fi - Fr; I <= Fi + Fr; ++I)
		{
			if (FVector2D::Distance(FVector2D((I + 0.5) * Ft, (J + 0.5) * Ft), FVector2D(Eye.X, Eye.Z)) < FarRadius)
			{
				Out.Add(FIntVector(I, J, 1));
			}
		}
	}
	return Out;
}

void AEndlessWorld::StartTile(FIntVector Key)
{
	const bool bFar = Key.Z == 1;
	const double Size = bFar ? FLand::FarTile : FLand::Tile;
	const FVector2D Lo(Key.X * Size, Key.Y * Size);
	// every tile needs the road out to where the mountains are allowed to rise, or it would
	// raise them over a road it can't see; far tiles only need a thin sample of it
	TSharedRef<FRoadSample> Road = MakeShared<FRoadSample>();
	Route.PointsNear(Lo, Lo + FVector2D(Size, Size), RoadReachForTiles, *Road, bFar ? 4 : 1);
	const FLand* L = &Land;
	TSharedPtr<const FKindTable> Table = KindTable;
	Tasks.Add(Key, UE::Tasks::Launch(TEXT("EndlessTile"), [L, Key, Road, Table]()
	{
		const TArray<FPad> Pads;
		TSharedPtr<FTile> T = L->BuildTile(Key, *Road, Pads);
		if (!T->bFar && Table.IsValid())
		{
			TArray<FProp> Props;
			L->Scatter(*T, *Road, Pads, Props);
			FLand::Place(*T, Props, *Table);
		}
		return T;
	}));
}

int32 AEndlessWorld::Collect(int32 Limit)
{
	int32 Done = 0;
	TArray<FIntVector> Finished;
	for (auto& It : Tasks)
	{
		if (It.Value.IsCompleted())
		{
			Finished.Add(It.Key);
		}
	}
	for (const FIntVector& Key : Finished)
	{
		if (Done >= Limit)
		{
			break;
		}
		TSharedPtr<FTile> T = Tasks[Key].GetResult();
		Tasks.Remove(Key);
		if (!T.IsValid() || !Want.Contains(Key) || Tiles.Contains(Key))
		{
			continue;
		}
		AddTile(*T);
		++Done;
	}
	return Done;
}

UProceduralMeshComponent* AEndlessWorld::TakeComponent(TArray<TObjectPtr<UProceduralMeshComponent>>& Pool, const TCHAR* Prefix)
{
	UProceduralMeshComponent* M = nullptr;
	while (Pool.Num() > 0 && !M)
	{
		M = Pool.Pop();
	}
	if (!M)
	{
		M = NewObject<UProceduralMeshComponent>(this, MakeUniqueObjectName(this, UProceduralMeshComponent::StaticClass(), Prefix));
		M->SetupAttachment(RootComponent);
		M->SetUsingAbsoluteLocation(true);
		M->bUseAsyncCooking = false;
		M->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		M->SetCanEverAffectNavigation(false);
		M->RegisterComponent();
	}
	M->SetVisibility(true);
	return M;
}

void AEndlessWorld::ReleaseComponent(TArray<TObjectPtr<UProceduralMeshComponent>>& Pool, UProceduralMeshComponent* Mesh)
{
	if (!Mesh)
	{
		return;
	}
	Mesh->ClearAllMeshSections();
	Mesh->SetVisibility(false);
	Pool.Add(Mesh);
}

void AEndlessWorld::AddTile(const FTile& T)
{
	UProceduralMeshComponent* M = TakeComponent(TilePool, TEXT("Tile"));
	M->SetWorldLocation(FVector(T.OriginM.X * 100.0, T.OriginM.Y * 100.0, 0.0));
	const TArray<FVector2D> NoUV;
	const TArray<FProcMeshTangent> NoTangents;
	M->CreateMeshSection(0, T.Verts, T.Tris, T.Normals, NoUV, T.Colors, NoTangents, false);
	M->SetMaterial(0, GroundMaterial);
	M->SetCastShadow(!T.bFar);
	Tiles.Add(T.Key, M);
	const int32 Gen = ++NextGen;
	TileGen.Add(T.Key, Gen);
	const FVector Origin(T.OriginM.X * 100.0, T.OriginM.Y * 100.0, 0.0);
	for (const FPropGroup& G : T.Props)
	{
		PendingProps.Add({T.Key, Gen, Origin, G});
	}
}

int32 AEndlessWorld::BuildProps(double BudgetMs)
{
	const double T0 = FPlatformTime::Seconds();
	int32 Done = 0;
	while (PendingHead < PendingProps.Num() && (FPlatformTime::Seconds() - T0) * 1000.0 < BudgetMs)
	{
		FPendingProps& P = PendingProps[PendingHead++];
		if (TileGen.FindRef(P.Key) != P.Gen || !KindRows.IsValidIndex(P.Group.Kind))
		{
			continue;
		}
		const FEndlessKind& K = *KindRows[P.Group.Kind];
		TArray<UStaticMesh*> Meshes;
		for (UStaticMesh* M : K.Look.Meshes)
		{
			if (M)
			{
				Meshes.Add(M);
			}
		}
		if (!Meshes.IsValidIndex(P.Group.Mesh))
		{
			continue;
		}
		UInstancedStaticMeshComponent* C = nullptr;
		while (PropPool.Num() > 0 && !C)
		{
			C = PropPool.Pop();
		}
		if (!C)
		{
			C = NewObject<UInstancedStaticMeshComponent>(this, MakeUniqueObjectName(this, UInstancedStaticMeshComponent::StaticClass(), TEXT("Props")));
			C->SetupAttachment(RootComponent);
			C->SetUsingAbsoluteLocation(true);
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetCanEverAffectNavigation(false);
			C->RegisterComponent();
		}
		C->SetWorldLocation(P.Origin);
		C->SetStaticMesh(Meshes[P.Group.Mesh]);
		C->EmptyOverrideMaterials();
		for (int32 I = 0; I < K.Look.Materials.Num(); ++I)
		{
			if (K.Look.Materials[I])
			{
				C->SetMaterial(I, K.Look.Materials[I]);
			}
		}
		if (K.MeshMaterial.IsValidIndex(P.Group.Mesh) && K.MeshMaterial[P.Group.Mesh])
		{
			C->SetMaterial(0, K.MeshMaterial[P.Group.Mesh]);
		}
		C->SetCastShadow(K.bShadows);
		C->SetCullDistances(0, (int32)(K.CullM * 100.0f));
		C->AddInstances(P.Group.Local, false, false);
		C->SetVisibility(true);
		TileProps.FindOrAdd(P.Key).Add(C);
		++Done;
	}
	if (PendingHead >= PendingProps.Num())
	{
		PendingProps.Reset();
		PendingHead = 0;
	}
	return Done;
}

void AEndlessWorld::ReleaseProps(const FIntVector& Key)
{
	if (TArray<TObjectPtr<UInstancedStaticMeshComponent>>* List = TileProps.Find(Key))
	{
		for (UInstancedStaticMeshComponent* C : *List)
		{
			if (C)
			{
				C->ClearInstances();
				C->SetVisibility(false);
				PropPool.Add(C);
			}
		}
		TileProps.Remove(Key);
	}
}

void AEndlessWorld::Unload()
{
	TArray<FIntVector> Gone;
	for (const auto& It : Tiles)
	{
		if (!Want.Contains(It.Key))
		{
			Gone.Add(It.Key);
		}
	}
	for (const FIntVector& Key : Gone)
	{
		ReleaseComponent(TilePool, Tiles[Key]);
		Tiles.Remove(Key);
		TileGen.Remove(Key);
		ReleaseProps(Key);
	}
}

void AEndlessWorld::UpdateRoads(double S)
{
	const int32 C0 = (int32)FMath::FloorToDouble((S - Behind) / RoadChunk);
	const int32 C1 = (int32)FMath::FloorToDouble((S + Ahead) / RoadChunk);
	TArray<int32> Gone;
	for (const auto& It : Roads)
	{
		if (It.Key < C0 || It.Key > C1)
		{
			Gone.Add(It.Key);
		}
	}
	for (int32 C : Gone)
	{
		ReleaseComponent(RoadPool, Roads[C]);
		Roads.Remove(C);
	}
	for (int32 C = FMath::Max(C0, 0); C <= C1; ++C)
	{
		if (!Roads.Contains(C))
		{
			UProceduralMeshComponent* M = TakeComponent(RoadPool, TEXT("Road"));
			BuildRoad(C, M);
			Roads.Add(C, M);
		}
	}
}

void AEndlessWorld::BuildRoad(int32 Chunk, UProceduralMeshComponent* Mesh)
{
	// asphalt with a slight crown, the shoulders stepping down towards the ground (which lies
	// 0.15 m under the road on the tiles)
	const double Hw = HalfWidth;
	const double Full = Hw + RoadShoulder;
	const double Mid = Hw + RoadShoulder * 0.5;
	const double Across[] = {-Full, -Mid, -Hw, 0.0, Hw, Mid, Full};
	const double Drop[] = {-0.11, -0.06, 0.0, 0.03, 0.0, -0.06, -0.11};
	constexpr int32 W = UE_ARRAY_COUNT(Across);
	const double S0 = Chunk * RoadChunk;
	const int32 Rows = (int32)FMath::RoundToDouble(RoadChunk / Spacing) + 1;
	const FVector Origin = ToUnreal(Route.PositionAt(S0));
	TArray<FVector> Verts;
	TArray<FVector> Normals;
	TArray<FVector2D> UVs;
	TArray<int32> Tris;
	Verts.Reserve(Rows * W);
	for (int32 M = 0; M < Rows; ++M)
	{
		const double S = S0 + M * Spacing;
		const FVector P = ToUnreal(Route.PositionAt(S)) - Origin;
		const FVector Right = ToUnreal(Route.RightAt(S)) / 100.0;
		for (int32 C = 0; C < W; ++C)
		{
			Verts.Add(P + Right * (Across[C] * 100.0) + FVector(0.0, 0.0, Drop[C] * 100.0));
			Normals.Add(FVector::UpVector);
			UVs.Add(FVector2D((Across[C] + Full) / (2.0 * Full), FMath::Fmod(S, 1000.0)));
		}
	}
	for (int32 M = 0; M < Rows - 1; ++M)
	{
		const int32 A = M * W, B = (M + 1) * W;
		for (int32 C = 0; C < W - 1; ++C)
		{
			// front faces up (the reverse of riverlands_prep's static mesh ribbon)
			Tris.Append({A + C, A + C + 1, B + C, A + C + 1, B + C + 1, B + C});
		}
	}
	Mesh->SetWorldLocation(Origin);
	const TArray<FColor> NoColors;
	const TArray<FProcMeshTangent> NoTangents;
	Mesh->CreateMeshSection(0, Verts, Tris, Normals, UVs, NoColors, NoTangents, false);
	Mesh->SetMaterial(0, RoadMaterial);
	Mesh->SetCastShadow(false);
}

FString AEndlessWorld::DescribeSeed(int32 InSeed)
{
	FLand L;
	L.Setup(InSeed);
	FRoute R;
	R.Setup(InSeed, &L);
	FString Out;
	Out += TEXT("biomes:");
	for (int32 K = 1; K < 7; ++K)
	{
		Out += FString::Printf(TEXT(" %s@%.3f"), BiomeNames[L.Biomes.Kinds[K]], L.Biomes.Starts[K]);
	}
	Out += TEXT("\ncols:");
	for (int32 I = 0; I < L.Climbs.Starts.Num() && L.Climbs.Starts[I] < 60000.0f; ++I)
	{
		Out += FString::Printf(TEXT(" %.3f+%.3f/%.3f/%.3f"), L.Climbs.Starts[I], L.Climbs.Heights[I], L.Climbs.Ups[I], L.Climbs.Downs[I]);
	}
	for (double S : {0.0, 1000.0, 5000.0, 10000.0, 20000.0, 30000.0, 50000.0})
	{
		R.Ensure(S + RoadKeep);
		R.Trim(S - RoadKeep);
		const FVector3f P = R.PositionAt(S);
		Out += FString::Printf(TEXT("\nroad %.0f: %.4f %.4f %.4f grade %.3f"), S, P.X, P.Y, P.Z, R.GradeAt(S));
		// the near tile under the road there, a few samples of it
		const FIntVector Key((int32)FMath::FloorToDouble(P.X / FLand::Tile), (int32)FMath::FloorToDouble(P.Z / FLand::Tile), 0);
		const FVector2D Lo(Key.X * FLand::Tile, Key.Y * FLand::Tile);
		FRoadSample Road;
		R.PointsNear(Lo, Lo + FVector2D(FLand::Tile, FLand::Tile), RoadReachForTiles, Road);
		const TArray<FPad> Pads;
		TSharedPtr<FTile> T = L.BuildTile(Key, Road, Pads);
		Out += FString::Printf(TEXT("\n  tile %d,%d (%d road points):"), Key.X, Key.Y, Road.P.Num());
		for (int32 K : {0, 100, 2112, 4224})
		{
			const FColor C = T->Colors[K];
			Out += FString::Printf(TEXT(" [%d] h %.3f c %d,%d,%d,%d"), K, T->Verts[K].Z / 100.0, C.R, C.G, C.B, C.A);
		}
	}
	return Out;
}
