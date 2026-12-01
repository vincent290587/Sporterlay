// The Endless world's generator, ported line for line from the Godot world
// (world/godot/scripts/worlds/endless: stream_route.gd, endless_climbs.gd, endless_biomes.gd,
// endless_land.gd), so a seed gives the same road, cols and landscapes in both engines.
//
// Everything here is in the Godot world's metres and axes (x, y up, z); the actor converts
// to Unreal (X = x, Y = z, Z = y, cm). Types follow GDScript's: its floats are doubles, but
// noise takes 32-bit floats and Packed*Array / Vector3 hold 32-bit floats, and those
// roundings are kept so the numbers match.
//
// No UObjects: the land and the biomes are read-only after Setup() and are used from
// worker threads; the route is only touched on the game thread.

#pragma once

#include "CoreMinimal.h"

THIRD_PARTY_INCLUDES_START
#include "ThirdParty/FastNoiseLite.h"
THIRD_PARTY_INCLUDES_END

namespace Endless
{
	// Godot's smoothstep, lerpf, fposmod
	inline double SmoothStep(double From, double To, double S)
	{
		if (FMath::IsNearlyEqual(From, To, 1e-5))
		{
			return From <= To ? (S <= From ? 0.0 : 1.0) : (S <= To ? 1.0 : 0.0);
		}
		const double T = FMath::Clamp((S - From) / (To - From), 0.0, 1.0);
		return T * T * (3.0 - 2.0 * T);
	}
	inline double Lerp(double A, double B, double T) { return A + (B - A) * T; }
	inline double FPosMod(double X, double Y)
	{
		double V = FMath::Fmod(X, Y);
		if ((V < 0.0 && Y > 0.0) || (V > 0.0 && Y < 0.0))
		{
			V += Y;
		}
		return V;
	}

	// Godot's RandomNumberGenerator (PCG32, Godot's float sampling).
	struct FRng
	{
		uint64 State = 0;
		uint64 Inc = 0;
		void Seed(uint64 S);
		uint32 Randi();
		float Randf();
		// randf_range: the arguments are 32-bit floats in Godot, and so is the sum
		double RandfRange(double From, double To)
		{
			const float F = (float)From, T = (float)To;
			return (double)(Randf() * (T - F) + F);
		}
	};

	// Godot's FastNoiseLite resource with its defaults (simplex smooth, FBM, 5 octaves).
	struct FNoise
	{
		fastnoiselite::FastNoiseLite N;
		FNoise();
		void Set(int32 Seed, double Frequency, int32 Octaves = 5, bool bRidged = false);
		double Get2(double X, double Z) const { return N.GetNoise((float)X, (float)Z); }
		double Get1(double X) const { return N.GetNoise((float)X, 0.0f); }
	};

	// A colour as Godot's Color (32-bit floats, sRGB here), with lerp and + over all four.
	struct FCol
	{
		float R = 0, G = 0, B = 0, A = 1;
		FCol() = default;
		FCol(float InR, float InG, float InB, float InA = 1.0f) : R(InR), G(InG), B(InB), A(InA) {}
		FCol Lerp(const FCol& O, double T) const
		{
			const float t = (float)T;
			return FCol(R + (O.R - R) * t, G + (O.G - G) * t, B + (O.B - B) * t, A + (O.A - A) * t);
		}
		FCol operator*(double W) const { return FCol(R * (float)W, G * (float)W, B * (float)W, A * (float)W); }
		FCol& operator+=(const FCol& O) { R += O.R; G += O.G; B += O.B; A += O.A; return *this; }
	};

	constexpr double HalfWidth = 2.6;   // Route.HALF_WIDTH
	constexpr double Spacing = 2.0;     // Route.SPACING
	constexpr int32 BiomeCount = 4;
	enum EBiome { Valley, Autumn, Dusk, Canyon };
	extern const TCHAR* BiomeNames[BiomeCount];

	struct FBiomeWeights
	{
		float W[BiomeCount] = {0, 0, 0, 0};
	};

	// EndlessClimbs: a col every 5-15 km.
	struct FClimbs
	{
		static constexpr double First = 3000.0;
		static constexpr double Reach = 2.0e6;
		static constexpr double Summit = 250.0;
		TArray<float> Starts, Ups, Heights, Downs;
		void Setup(int32 Seed);
		int32 Index(double S) const;
		double HeightAt(double S) const;
		double OnClimb(double S) const;
	};

	// EndlessBiomes: stretches of 6-10 km, relief and ground colours per biome.
	struct FBiomes
	{
		static constexpr double Blend = 1200.0;
		static constexpr double Reach = 2.0e6;
		TArray<float> Starts;
		TArray<int32> Kinds;
		FNoise Hills, Peaks, Jagged, Mesas, Dunes, Tint;
		void Setup(int32 Seed);
		int32 Segment(double S) const;
		FBiomeWeights Weights(double S) const;
		const TCHAR* NameAt(double S) const { return BiomeNames[Kinds[Segment(S)]]; }
		double Relief(int32 B, double X, double Z, double D) const;
		FCol Color(int32 B, double X, double Z, double H, double Ny) const;
	};

	// A landmark pad: the ground is set to Height inside Radius, blending out over Falloff.
	struct FPad
	{
		FVector2f Centre;
		float Radius;
		float Height;
		float Falloff;
	};

	// The road points a tile needs, with their road distances.
	struct FRoadSample
	{
		TArray<FVector3f> P;
		TArray<float> S;
	};

	// One prop from the scatter, in Godot terms: a kind ("broad", "grass_mid", ...), the
	// variant the Godot world would draw, ground position (m), yaw (rad), scales.
	struct FProp
	{
		FName Kind;
		int32 Variant;
		FVector3f Pos;
		float Yaw;
		float Sxz;
		float Sy;
		float Rd;   // m from the road
	};

	// How a kind is drawn, for placing it off the game thread: each mesh's bounds (cm)
	// and the TreeField-style sizing (see FTreeSpecies).
	struct FKindRow
	{
		TArray<FBox> Bounds;
		FVector2D SizeM = FVector2D(1.0, 1.0);
		bool bKeepProportions = true;
		double SinkM = 0.0;
		bool bCenterOnBounds = false;
	};

	struct FKindTable
	{
		TMap<FName, int32> Index;
		TArray<FKindRow> Rows;
	};

	// One component's worth of a tile's props: kind row, mesh, transforms relative to the
	// tile's origin.
	struct FPropGroup
	{
		int32 Kind;
		int32 Mesh;
		TArray<FTransform> Local;
	};

	// A built ground tile, ready for the game thread. Vertices are relative to Origin (Unreal
	// axes, cm); the grid is (N x N) with Step m spacing, row by row along Godot z.
	struct FTile
	{
		FIntVector Key;            // x, z tile index, 1 for a far tile
		bool bFar = false;
		int32 N = 0;
		double Step = 0.0;
		FVector2D OriginM;         // Godot x, z of the first vertex
		TArray<FVector> Verts;     // cm, relative to the tile origin
		TArray<FVector> Normals;
		TArray<FColor> Colors;     // sRGB ground colour; alpha: canyon rock
		TArray<int32> Tris;
		// for props (near tiles): heights, road distance and biome weights on the (N+2)^2
		// grid with a border ring
		int32 G = 0;
		TArray<float> Heights;
		TArray<float> Dist;
		TArray<FBiomeWeights> W;
		TArray<FPropGroup> Props;
	};

	// EndlessLand: the ground as functions of position.
	struct FLand
	{
		static constexpr double Tile = 256.0;
		static constexpr double Step = 4.0;
		static constexpr double FarTile = 1024.0;
		static constexpr double FarStep = 16.0;
		static constexpr double RoadReach = 48.0;
		static constexpr double Fine = 60.0;
		static constexpr double Coarse = 32.0;

		FNoise Base, Detail;
		FBiomes Biomes;
		FClimbs Climbs;
		int32 Seed = 0;

		void Setup(int32 InSeed);
		double BaseHeight(double X, double Z) const { return Base.Get2(X, Z) * 45.0; }
		double Natural(double X, double Z, double D, const FBiomeWeights& W, double S, const TArray<FPad>& Pads) const;
		FCol Color(double X, double Z, double H, double Ny, double Rd, const FBiomeWeights& W) const;
		// Thread-safe: everything it reads is passed in or fixed after Setup().
		TSharedPtr<FTile> BuildTile(FIntVector Key, const FRoadSample& Road, const TArray<FPad>& Pads) const;
		static bool PadInside(const TArray<FPad>& Pads, double X, double Z, double Margin);
		// The ground at one point as a tile would build it (exact road distance; tiles use a
		// coarse one beyond 60 m), from the road points near it.
		double GroundAt(double X, double Z, const FRoadSample& Road, const TArray<FPad>& Pads) const;
		// EndlessScatter: plants and rocks on a near tile (same rules as Godot's, its own
		// random numbers, so not the very same spots).
		void Scatter(const FTile& T, const FRoadSample& Road, const TArray<FPad>& Pads, TArray<FProp>& Out) const;
		// Scatter's props as transforms grouped by kind and mesh (kinds missing from the table
		// are left out).
		static void Place(FTile& T, const TArray<FProp>& Props, const FKindTable& Kinds);
	};

	// StreamRoute: the endless road, integrated from s = 0 in 2 m steps; only a window of
	// points is kept (Points[0] is global index Base).
	struct FRoute
	{
		static constexpr double MaxGradeE = 0.09;
		static constexpr double GradeRate = 0.0012;

		const FLand* Land = nullptr;
		FNoise Wander, Bend, Wiggle;
		TArray<FVector3f> Points;
		int64 Base = 0;
		int64 Next = 0;
		double X = 0.0, Z = 0.0, H = 0.0, G = 0.0;

		void Setup(int32 Seed, const FLand* InLand);
		double HeadingAt(double S) const;
		void Ensure(double S);
		void Trim(double S);
		double FirstS() const { return Base * Spacing; }
		double LastS() const { return (Base + Points.Num() - 1) * Spacing; }
		FVector3f PositionAt(double S);
		FVector3f TangentAt(double S);
		FVector3f RightAt(double S);
		double GradeAt(double S);   // %
		void PointsNear(FVector2D Lo, FVector2D Hi, double Reach, FRoadSample& Out, int32 Every = 1) const;
	};
}
