#include "EndlessGen.h"

#include <cmath>

namespace Endless
{
	const TCHAR* BiomeNames[BiomeCount] = {TEXT("valley"), TEXT("autumn"), TEXT("dusk forest"), TEXT("canyon")};

	// ---- Godot's RandomNumberGenerator ----

	static uint32 Pcg32(uint64& State, uint64 Inc)
	{
		const uint64 Old = State;
		State = Old * 6364136223846793005ULL + (Inc | 1);
		const uint32 Xorshifted = (uint32)(((Old >> 18u) ^ Old) >> 27u);
		const uint32 Rot = (uint32)(Old >> 59u);
		return (Xorshifted >> Rot) | (Xorshifted << ((0u - Rot) & 31));
	}

	void FRng::Seed(uint64 S)
	{
		const uint64 InitSeq = 1442695040888963407ULL;   // PCG_DEFAULT_INC_64
		State = 0;
		Inc = (InitSeq << 1u) | 1u;
		Pcg32(State, Inc);
		State += S;
		Pcg32(State, Inc);
	}

	uint32 FRng::Randi()
	{
		return Pcg32(State, Inc);
	}

	float FRng::Randf()
	{
		const uint32 Proto = Randi();
		if (Proto == 0)
		{
			return 0.0f;
		}
		return std::ldexp((float)(Randi() | 0x80000001u), -32 - (int32)FMath::CountLeadingZeros(Proto));
	}

	// ---- Godot's FastNoiseLite defaults ----

	FNoise::FNoise()
	{
		N.SetNoiseType(fastnoiselite::FastNoiseLite::NoiseType_OpenSimplex2S);
		N.SetSeed(0);
		N.SetFrequency(0.01f);
		N.SetFractalType(fastnoiselite::FastNoiseLite::FractalType_FBm);
		N.SetFractalOctaves(5);
		N.SetFractalLacunarity(2.0f);
		N.SetFractalGain(0.5f);
		N.SetFractalWeightedStrength(0.0f);
		N.SetFractalPingPongStrength(2.0f);
	}

	void FNoise::Set(int32 Seed, double Frequency, int32 Octaves, bool bRidged)
	{
		N.SetSeed(Seed);
		N.SetFrequency((float)Frequency);
		N.SetFractalOctaves(Octaves);
		N.SetFractalType(bRidged ? fastnoiselite::FastNoiseLite::FractalType_Ridged : fastnoiselite::FastNoiseLite::FractalType_FBm);
	}

	// binary search: the last index whose start is <= S
	static int32 LastAtOrBefore(const TArray<float>& Starts, double S)
	{
		int32 Lo = 0, Hi = Starts.Num() - 1;
		while (Lo < Hi)
		{
			const int32 Mid = (Lo + Hi + 1) / 2;
			if (Starts[Mid] <= S)
			{
				Lo = Mid;
			}
			else
			{
				Hi = Mid - 1;
			}
		}
		return Lo;
	}

	// ---- EndlessClimbs ----

	void FClimbs::Setup(int32 Seed)
	{
		FRng Rng;
		Rng.Seed((uint64)(int64)(Seed + 55));
		double S = First + Rng.RandfRange(0.0, 3000.0);
		while (S < Reach)
		{
			const double Up = Rng.RandfRange(3000.0, 7000.0);
			const double Grade = Rng.RandfRange(0.04, 0.058);
			const double H = FMath::Clamp(Up * Grade, 150.0, 450.0);
			const double Down = Up * Rng.RandfRange(0.8, 1.3);
			Starts.Add((float)S);
			Ups.Add((float)Up);
			Heights.Add((float)H);
			Downs.Add((float)Down);
			S += Up + Summit + Down + Rng.RandfRange(5000.0, 15000.0);
		}
	}

	int32 FClimbs::Index(double S) const
	{
		if (Starts.Num() == 0 || S < Starts[0])
		{
			return -1;
		}
		return LastAtOrBefore(Starts, S);
	}

	double FClimbs::HeightAt(double S) const
	{
		const int32 I = Index(S);
		if (I < 0)
		{
			return 0.0;
		}
		double T = S - Starts[I];
		const double Up = Ups[I];
		const double H = Heights[I];
		if (T < Up)
		{
			return H * (0.5 - 0.5 * FMath::Cos(PI * T / Up));
		}
		T -= Up;
		if (T < Summit)
		{
			return H;
		}
		T -= Summit;
		if (T < Downs[I])
		{
			return H * (0.5 + 0.5 * FMath::Cos(PI * T / Downs[I]));
		}
		return 0.0;
	}

	double FClimbs::OnClimb(double S) const
	{
		const int32 I = Index(S + 400.0);
		if (I < 0)
		{
			return 0.0;
		}
		const double A = Starts[I];
		const double E = A + Ups[I] + Summit + Downs[I];
		return SmoothStep(A - 400.0, A, S) * (1.0 - SmoothStep(E, E + 400.0, S));
	}

	// ---- EndlessBiomes ----

	void FBiomes::Setup(int32 Seed)
	{
		FRng Rng;
		Rng.Seed((uint64)(int64)(Seed + 77));
		int32 Prev = Valley;
		Starts.Add(-1e9f);
		Kinds.Add(Valley);
		double S = Rng.RandfRange(5000.0, 8000.0);
		while (S < Reach)
		{
			int32 K = (int32)(Rng.Randi() % BiomeCount);
			while (K == Prev)
			{
				K = (int32)(Rng.Randi() % BiomeCount);
			}
			Starts.Add((float)S);
			Kinds.Add(K);
			Prev = K;
			S += Rng.RandfRange(6000.0, 10000.0);
		}
		Hills.Set(Seed + 1, 0.0028, 3);
		Peaks.Set(Seed + 2, 0.0007, 5, true);
		Jagged.Set(Seed + 5, 0.0011, 5, true);
		Mesas.Set(Seed + 6, 0.0024, 4);
		Dunes.Set(Seed + 7, 0.012, 2);
		Tint.Set(Seed + 4, 0.004, 3);
	}

	int32 FBiomes::Segment(double S) const
	{
		return LastAtOrBefore(Starts, S);
	}

	FBiomeWeights FBiomes::Weights(double S) const
	{
		FBiomeWeights W;
		const int32 K = Segment(S);
		double T = 1.0;
		if (K > 0 && S - Starts[K] < Blend * 0.5)
		{
			T = SmoothStep(-Blend * 0.5, Blend * 0.5, S - Starts[K]);
			W.W[Kinds[K - 1]] += (float)(1.0 - T);
		}
		else if (K + 1 < Starts.Num() && Starts[K + 1] - S < Blend * 0.5)
		{
			const double T2 = SmoothStep(-Blend * 0.5, Blend * 0.5, S - Starts[K + 1]);
			W.W[Kinds[K + 1]] += (float)T2;
			T = 1.0 - T2;
		}
		W.W[Kinds[K]] += (float)T;
		return W;
	}

	static double Terrace(double T)
	{
		return SmoothStep(0.0, 0.05, T) * 0.55 + SmoothStep(0.30, 0.35, T) * 0.28 + SmoothStep(0.66, 0.70, T) * 0.17;
	}

	double FBiomes::Relief(int32 B, double X, double Z, double D) const
	{
		switch (B)
		{
		case Valley:
			return Hills.Get2(X, Z) * 22.0 * SmoothStep(30.0, 220.0, D)
				+ (120.0 + 520.0 * (Peaks.Get2(X, Z) * 0.5 + 0.5)) * SmoothStep(350.0, 1300.0, D);
		case Autumn:
			return Hills.Get2(X, Z) * 34.0 * SmoothStep(25.0, 180.0, D)
				+ (40.0 + 220.0 * (Peaks.Get2(X * 1.3, Z * 1.3) * 0.5 + 0.5)) * SmoothStep(300.0, 1100.0, D);
		case Dusk:
			return Hills.Get2(X, Z) * 30.0 * SmoothStep(25.0, 200.0, D)
				+ (160.0 + 900.0 * FMath::Pow(Jagged.Get2(X, Z) * 0.5 + 0.5, 1.5)) * SmoothStep(400.0, 1400.0, D);
		default:
		{
			const double M = Mesas.Get2(X, Z) * 0.5 + 0.5;
			const double Mt = FMath::Clamp((M - 0.52) / 0.22, 0.0, 1.0) * SmoothStep(40.0, 150.0, D);
			return Dunes.Get2(X, Z) * 2.0 + 140.0 * Terrace(Mt)
				+ 260.0 * Terrace(FMath::Clamp(Peaks.Get2(X, Z) * 0.9 + 0.5, 0.0, 1.0)) * SmoothStep(900.0, 1800.0, D);
		}
		}
	}

	FCol FBiomes::Color(int32 B, double X, double Z, double H, double Ny) const
	{
		const double T = Tint.Get2(X, Z) * 0.5 + 0.5;
		const double T2 = Tint.Get2(X * 3.1 + 500.0, Z * 3.1);
		const double Steep = 1.0 - SmoothStep(0.62, 0.8, Ny);
		FCol C;
		switch (B)
		{
		case Valley:
			C = FCol(0.30f, 0.47f, 0.20f).Lerp(FCol(0.42f, 0.58f, 0.24f), SmoothStep(0.3, 0.72, T));
			C = C.Lerp(FCol(0.70f, 0.66f, 0.40f), SmoothStep(0.62, 0.82, T2) * 0.5);
			C = C.Lerp(FCol(0.52f, 0.50f, 0.46f), Steep);
			C = C.Lerp(FCol(0.93f, 0.94f, 0.97f), SmoothStep(300.0, 360.0, H + 60.0 * T) * SmoothStep(0.55, 0.72, Ny));
			break;
		case Autumn:
			C = FCol(0.55f, 0.50f, 0.26f).Lerp(FCol(0.66f, 0.58f, 0.30f), SmoothStep(0.3, 0.72, T));
			C = C.Lerp(FCol(0.52f, 0.30f, 0.16f), SmoothStep(0.55, 0.8, T2) * 0.7);   // rust bracken
			C = C.Lerp(FCol(0.34f, 0.40f, 0.22f), SmoothStep(0.25, 0.0, T) * 0.6);
			C = C.Lerp(FCol(0.55f, 0.50f, 0.46f), Steep);
			break;
		case Dusk:
			C = FCol(0.15f, 0.19f, 0.12f).Lerp(FCol(0.24f, 0.30f, 0.17f), SmoothStep(0.3, 0.75, T));
			C = C.Lerp(FCol(0.26f, 0.21f, 0.15f), SmoothStep(0.55, 0.8, T2) * 0.7);
			C = C.Lerp(FCol(0.30f, 0.29f, 0.33f), Steep);
			C = C.Lerp(FCol(0.52f, 0.55f, 0.64f), SmoothStep(560.0, 660.0, H + 120.0 * T) * SmoothStep(0.45, 0.65, Ny));
			break;
		default:
		{
			C = FCol(0.86f, 0.66f, 0.45f).Lerp(FCol(0.92f, 0.78f, 0.58f), SmoothStep(0.35, 0.8, T));
			const double Band = FPosMod(H * 0.11 + Tint.Get2(X * 0.5, Z * 0.5) * 1.5, 4.0);
			FCol Rock(0.70f, 0.34f, 0.20f);
			if (Band >= 1.4 && Band < 2.3)
			{
				Rock = FCol(0.82f, 0.48f, 0.28f);
			}
			else if (Band >= 2.3 && Band < 3.1)
			{
				Rock = FCol(0.90f, 0.76f, 0.58f);
			}
			else if (Band >= 3.1)
			{
				Rock = FCol(0.56f, 0.38f, 0.34f);
			}
			C = C.Lerp(Rock, 1.0 - SmoothStep(0.5, 0.8, Ny));
			C.A = 1.0f;
			return C;
		}
		}
		C.A = 0.0f;
		return C;
	}

	// ---- EndlessLand ----

	void FLand::Setup(int32 InSeed)
	{
		Seed = InSeed;
		Base.Set(Seed, 0.0006, 3);
		Detail.Set(Seed + 3, 0.02, 2);
		Biomes.Setup(Seed);
		Climbs.Setup(Seed);
	}

	double FLand::Natural(double X, double Z, double D, const FBiomeWeights& W, double S, const TArray<FPad>& Pads) const
	{
		// the cols raise the whole country round the road with them; the land rises less
		// away from the road, so a col climbs a shoulder with the valley falling away below
		const double C = Climbs.HeightAt(S) * (1.0 - 0.65 * SmoothStep(60.0, 700.0, D));
		double H = BaseHeight(X, Z) * (1.0 - 0.8 * Climbs.OnClimb(S)) + C + Detail.Get2(X, Z) * 1.5;
		for (int32 K = 0; K < BiomeCount; ++K)
		{
			if (W.W[K] > 0.001f)
			{
				H += W.W[K] * Biomes.Relief(K, X, Z, D);
			}
		}
		for (const FPad& P : Pads)
		{
			const double Pd = FVector2f::Distance(FVector2f((float)X, (float)Z), P.Centre);
			if (Pd < (double)P.Radius + P.Falloff)
			{
				// a crag: steep sides, a little rough
				const double T = SmoothStep(P.Radius, (double)P.Radius + P.Falloff, Pd + Detail.Get2(X * 3.0, Z * 3.0) * 6.0);
				H = T < 1.0 ? Lerp(P.Height, FMath::Min(H, (double)P.Height), T) : H;
			}
		}
		return H;
	}

	static const FCol Dirt(0.58f, 0.48f, 0.34f);

	FCol FLand::Color(double X, double Z, double H, double Ny, double Rd, const FBiomeWeights& W) const
	{
		FCol C(0, 0, 0, 0);
		for (int32 K = 0; K < BiomeCount; ++K)
		{
			if (W.W[K] > 0.001f)
			{
				C += Biomes.Color(K, X, Z, H, Ny) * W.W[K];
			}
		}
		const float A = C.A;
		C = C.Lerp(Dirt, 1.0 - SmoothStep(HalfWidth + 0.5, HalfWidth + 2.5, Rd));
		C.A = A;
		return C;
	}

	static uint8 ToByte(float V)
	{
		return (uint8)FMath::Clamp(FMath::RoundToInt(V * 255.0f), 0, 255);
	}

	TSharedPtr<FTile> FLand::BuildTile(FIntVector Key, const FRoadSample& Road, const TArray<FPad>& Pads) const
	{
		const bool bFar = Key.Z == 1;
		const double Size = bFar ? FarTile : Tile;
		const double St = bFar ? FarStep : Step;
		const int32 N = (int32)(Size / St) + 1;
		const double X0 = Key.X * Size;
		const double Z0 = Key.Y * Size;
		const TArray<FVector3f>& Rp = Road.P;
		const TArray<float>& Rs = Road.S;

		// road distance: exact near the road (stamped from every point), coarse further out
		const int32 G = N + 2;   // with a border ring for normals
		TArray<float> Rd, Rh, Rss;
		Rd.Init(1e9f, G * G);
		Rh.Init(0.0f, G * G);
		Rss.Init(0.0f, G * G);
		if (!bFar)
		{
			const int32 Reach = (int32)FMath::CeilToDouble(Fine / St);
			for (int32 Q = 0; Q < Rp.Num(); ++Q)
			{
				const FVector3f& P = Rp[Q];
				const int32 Ci = (int32)FMath::RoundHalfFromZero((P.X - X0) / St) + 1;
				const int32 Cj = (int32)FMath::RoundHalfFromZero((P.Z - Z0) / St) + 1;
				if (Ci < -Reach || Cj < -Reach || Ci > G + Reach || Cj > G + Reach)
				{
					continue;
				}
				for (int32 J = FMath::Max(Cj - Reach, 0); J <= FMath::Min(Cj + Reach, G - 1); ++J)
				{
					const double Dz = Z0 + (J - 1) * St - P.Z;
					for (int32 I = FMath::Max(Ci - Reach, 0); I <= FMath::Min(Ci + Reach, G - 1); ++I)
					{
						const double Dx = X0 + (I - 1) * St - P.X;
						const double D = FMath::Sqrt(Dx * Dx + Dz * Dz);
						const int32 K = J * G + I;
						if (D < Rd[K])
						{
							Rd[K] = (float)D;
							Rh[K] = P.Y;
							Rss[K] = Rs[Q];
						}
					}
				}
			}
		}
		// coarse distance on a 32 m lattice (every 4th road point), interpolated
		const double Cs = bFar ? 128.0 : Coarse;
		const int32 Cn = (int32)(Size / Cs) + 3;
		TArray<float> Cd, Csd;
		Cd.SetNumUninitialized(Cn * Cn);
		Csd.SetNumUninitialized(Cn * Cn);
		for (int32 J = 0; J < Cn; ++J)
		{
			for (int32 I = 0; I < Cn; ++I)
			{
				const double Px = X0 + (I - 1) * Cs;
				const double Pz = Z0 + (J - 1) * Cs;
				double Best = 1e9;
				double BestS = 0.0;
				for (int32 Q = 0; Q < Rp.Num(); Q += 4)
				{
					const double Dx = Rp[Q].X - Px;
					const double Dz = Rp[Q].Z - Pz;
					const double Dd = Dx * Dx + Dz * Dz;
					if (Dd < Best)
					{
						Best = Dd;
						BestS = Rs[Q];
					}
				}
				Cd[J * Cn + I] = (float)FMath::Sqrt(Best);
				Csd[J * Cn + I] = (float)BestS;
			}
		}

		TSharedPtr<FTile> Out = MakeShared<FTile>();
		FTile& T = *Out;
		T.Key = Key;
		T.bFar = bFar;
		T.N = N;
		T.Step = St;
		T.OriginM = FVector2D(X0, Z0);
		T.G = G;
		T.Heights.SetNumUninitialized(G * G);
		T.Dist.SetNumUninitialized(G * G);
		T.W.SetNum(G * G);
		for (int32 J = 0; J < G; ++J)
		{
			const double Z = Z0 + (J - 1) * St;
			for (int32 I = 0; I < G; ++I)
			{
				const double X = X0 + (I - 1) * St;
				const int32 K = J * G + I;
				const double Fx = (X - X0) / Cs + 1.0;
				const double Fz = (Z - Z0) / Cs + 1.0;
				const int32 Ii = FMath::Clamp((int32)Fx, 0, Cn - 2);
				const int32 Jj = FMath::Clamp((int32)Fz, 0, Cn - 2);
				const double Tx = Fx - Ii;
				const double Tz = Fz - Jj;
				auto Bilerp = [&](const TArray<float>& A)
				{
					return Lerp(Lerp(A[Jj * Cn + Ii], A[Jj * Cn + Ii + 1], Tx), Lerp(A[(Jj + 1) * Cn + Ii], A[(Jj + 1) * Cn + Ii + 1], Tx), Tz);
				};
				const double DCoarse = Bilerp(Cd);
				const double D = Rd[K] < Fine ? FMath::Min((double)Rd[K], DCoarse) : FMath::Max(DCoarse, Fine);
				T.Dist[K] = (float)D;
				const double SNear = Rd[K] < Fine ? (double)Rss[K] : Bilerp(Csd);
				const FBiomeWeights W = Biomes.Weights(SNear);
				T.W[K] = W;
				double H = Natural(X, Z, D, W, SNear, Pads);
				if (Rd[K] < RoadReach)
				{
					H = Lerp(Rh[K] - 0.15, H, SmoothStep(HalfWidth + 6.0, RoadReach, Rd[K]));
				}
				// far tiles sit under the near ones, well under near the road (their coarse
				// road distance can't match the near tiles' exactly)
				T.Heights[K] = (float)(H - (bFar ? 1.5 + 10.0 * (1.0 - SmoothStep(500.0, 900.0, D)) : 0.0));
			}
		}

		T.Verts.Reserve(N * N);
		T.Normals.Reserve(N * N);
		T.Colors.Reserve(N * N);
		const TArray<float>& Hs = T.Heights;
		for (int32 J = 1; J < G - 1; ++J)
		{
			for (int32 I = 1; I < G - 1; ++I)
			{
				const int32 K = J * G + I;
				const FVector3f Nrm = FVector3f(Hs[K - 1] - Hs[K + 1], (float)(2.0 * St), Hs[K - G] - Hs[K + G]).GetSafeNormal();
				const double X = X0 + (I - 1) * St;
				const double Z = Z0 + (J - 1) * St;
				const FCol C = Color(X, Z, Hs[K], Nrm.Y, Rd[K] < Fine ? (double)Rd[K] : 1e9, T.W[K]);
				T.Verts.Add(FVector((I - 1) * St * 100.0, (J - 1) * St * 100.0, Hs[K] * 100.0));
				T.Normals.Add(FVector(Nrm.X, Nrm.Z, Nrm.Y));
				T.Colors.Add(FColor(ToByte(C.R), ToByte(C.G), ToByte(C.B), ToByte(C.A)));
			}
		}
		// front faces up: a procedural mesh section takes them the other way round from
		// the static meshes riverlands_prep writes (and from Godot's MeshBuilder)
		T.Tris.Reserve((N - 1) * (N - 1) * 6);
		for (int32 J = 0; J < N - 1; ++J)
		{
			for (int32 I = 0; I < N - 1; ++I)
			{
				const int32 K = J * N + I;
				T.Tris.Append({K, K + N, K + 1, K + 1, K + N, K + N + 1});
			}
		}
		return Out;
	}

	// ---- EndlessScatter ----

	bool FLand::PadInside(const TArray<FPad>& Pads, double X, double Z, double Margin)
	{
		for (const FPad& P : Pads)
		{
			if (FVector2D::Distance(FVector2D(X, Z), FVector2D(P.Centre)) < P.Radius + Margin)
			{
				return true;
			}
		}
		return false;
	}

	double FLand::GroundAt(double X, double Z, const FRoadSample& Road, const TArray<FPad>& Pads) const
	{
		double Best = 1e18;
		int32 BestQ = -1;
		for (int32 Q = 0; Q < Road.P.Num(); ++Q)
		{
			const double Dx = Road.P[Q].X - X, Dz = Road.P[Q].Z - Z;
			const double D2 = Dx * Dx + Dz * Dz;
			if (D2 < Best)
			{
				Best = D2;
				BestQ = Q;
			}
		}
		if (BestQ < 0)
		{
			return Natural(X, Z, 1.0e4, Biomes.Weights(0.0), 0.0, Pads);
		}
		const double Rd = FMath::Sqrt(Best);
		const double S = Road.S[BestQ];
		double H = Natural(X, Z, Rd, Biomes.Weights(S), S, Pads);
		if (Rd < RoadReach)
		{
			H = Lerp(Road.P[BestQ].Y - 0.15, H, SmoothStep(HalfWidth + 6.0, RoadReach, Rd));
		}
		return H;
	}

	namespace
	{
		constexpr double Cell = 7.0;

		struct FSample
		{
			double H, Ny, Rd;
			FBiomeWeights W;
		};

		// height, slope, road distance and biome weights at a point of the tile
		bool SampleTile(const FTile& T, double X, double Z, FSample& Out)
		{
			const double Fx = (X - T.OriginM.X) / T.Step + 1.0;
			const double Fz = (Z - T.OriginM.Y) / T.Step + 1.0;
			const int32 I = (int32)Fx;
			const int32 J = (int32)Fz;
			if (Fx < 0.0 || Fz < 0.0 || I < 1 || J < 1 || I >= T.G - 2 || J >= T.G - 2)
			{
				return false;
			}
			const TArray<float>& Hs = T.Heights;
			const int32 G = T.G;
			const int32 K = J * G + I;
			const double Tx = Fx - I, Tz = Fz - J;
			Out.H = Lerp(Lerp(Hs[K], Hs[K + 1], Tx), Lerp(Hs[K + G], Hs[K + G + 1], Tx), Tz);
			Out.Ny = FVector3f(Hs[K - 1] - Hs[K + 1], (float)(2.0 * T.Step), Hs[K - G] - Hs[K + G]).GetSafeNormal().Y;
			Out.Rd = T.Dist[K];
			Out.W = T.W[K];
			return true;
		}

		int32 PickBiome(FRng& Rng, const FBiomeWeights& W)
		{
			double R = Rng.Randf();
			for (int32 B = 0; B < BiomeCount; ++B)
			{
				R -= W.W[B];
				if (R <= 0.0)
				{
					return B;
				}
			}
			return BiomeCount - 1;
		}

		struct FPut
		{
			TArray<FProp>& Out;
			const FSample& At;   // the spot being filled (its road distance goes with the prop)
			void operator()(const TCHAR* Kind, int32 Variant, FVector3f Pos, double Yaw, double Sxz, double Sy) const
			{
				Out.Add({FName(Kind), Variant, Pos, (float)Yaw, (float)Sxz, (float)Sy, (float)At.Rd});
			}
		};

		void Rock(const FPut& Put, FRng& Rng, FVector3f Pos, double Rd, bool bSand)
		{
			const bool bBig = Rng.Randf() < 0.1;
			const double S = (bBig ? Rng.RandfRange(2.5, 6.0) : Rng.RandfRange(0.5, 1.5)) * 0.6;
			if (Rd < HalfWidth + 1.0 + S * 1.4)
			{
				return;
			}
			const int32 V = (int32)(Rng.Randi() % 3);
			const double Yaw = Rng.Randf() * UE_TWO_PI;
			Put(bSand ? TEXT("sandrock") : TEXT("rock"), V, Pos - FVector3f(0.0f, (float)(S * 0.15), 0.0f), Yaw, S, S * Rng.RandfRange(0.6, 1.0));
		}
	}

	void FLand::Scatter(const FTile& T, const FRoadSample& Road, const TArray<FPad>& Pads, TArray<FProp>& Out) const
	{
		FRng Rng;
		Rng.Seed(HashCombine(HashCombine(GetTypeHash(T.Key.X), GetTypeHash(T.Key.Y)), GetTypeHash(Seed + 900)));
		FSample At;
		const FPut Put{Out, At};
		FNoise Forest;
		Forest.Set(Seed + 900, 0.004, 3);
		const double Ox = T.OriginM.X, Oz = T.OriginM.Y;

		// trees, shrubs, cacti, rocks: one candidate per cell
		for (double X = 0.0; X < Tile; X += Cell)
		{
			for (double Z = 0.0; Z < Tile; Z += Cell)
			{
				const double Px = Ox + X + Rng.Randf() * Cell;
				const double Pz = Oz + Z + Rng.Randf() * Cell;
				if (!SampleTile(T, Px, Pz, At))
				{
					continue;
				}
				if (At.Rd < HalfWidth + 4.0 || At.Ny < 0.78)
				{
					continue;
				}
				if (PadInside(Pads, Px, Pz, 90.0))   // a clearing round each landmark, so it's seen
				{
					continue;
				}
				const int32 B = PickBiome(Rng, At.W);
				const double Dense = SmoothStep(-0.15, 0.35, Forest.Get2(Px, Pz));
				const FVector3f Pos((float)Px, (float)(At.H - 0.1), (float)Pz);
				const double Yaw = Rng.Randf() * UE_TWO_PI;
				const double R = Rng.Randf();
				switch (B)
				{
				case Valley:
					if (R < Dense * 0.45 + 0.004)
					{
						const double S = Rng.RandfRange(0.7, 1.35);
						const bool bPine = Rng.Randf() < 0.3;
						Put(bPine ? TEXT("pine") : TEXT("broad"), (int32)(Rng.Randi() % 3), Pos, Yaw, S, S * Rng.RandfRange(0.9, 1.2));
					}
					else if (R < 0.52 && Rng.Randf() < 0.05)
					{
						Rock(Put, Rng, Pos, At.Rd, false);
					}
					break;
				case Autumn:
					if (R < Dense * 0.55 + 0.006)
					{
						const double S = Rng.RandfRange(0.7, 1.3);
						const double Pick = Rng.Randf();
						const TCHAR* Kind = Pick < 0.35 ? TEXT("orange") : Pick < 0.55 ? TEXT("red") : Pick < 0.75 ? TEXT("yellow") : Pick < 0.9 ? TEXT("birch") : TEXT("broad");
						Put(Kind, (int32)(Rng.Randi() % 3), Pos, Yaw, S, S * Rng.RandfRange(0.9, 1.15));
					}
					else if (R < 0.65 && Rng.Randf() < 0.12)
					{
						Put(TEXT("bush"), 0, Pos, Yaw, Rng.RandfRange(0.8, 1.4), Rng.RandfRange(0.7, 1.1));
					}
					break;
				case Dusk:
					if (R < Dense * 0.6 + 0.03)
					{
						const double S = Rng.RandfRange(0.75, 1.3);
						const double Pick = Rng.Randf();
						if (Pick < 0.14)
						{
							Put(TEXT("dead"), (int32)(Rng.Randi() % 5), Pos, Yaw, S * 0.8, S * 0.8);
						}
						else if (Pick < 0.22)
						{
							Put(TEXT("twisted"), (int32)(Rng.Randi() % 5), Pos, Yaw, S, S);
						}
						else if (Pick < 0.4)
						{
							Put(TEXT("beech"), (int32)(Rng.Randi() % 3), Pos, Yaw, S, S * Rng.RandfRange(0.9, 1.1));
						}
						else
						{
							Put(TEXT("spruce"), (int32)(Rng.Randi() % 3), Pos, Yaw, S, S * Rng.RandfRange(0.95, 1.2));
						}
					}
					else if (Rng.Randf() < 0.05)
					{
						Rock(Put, Rng, Pos, At.Rd, false);
					}
					break;
				default:
					if (At.Ny < 0.86)
					{
						continue;
					}
					if (R < 0.04)
					{
						const double S = Rng.RandfRange(0.35, 0.7);
						Put(TEXT("juniper"), (int32)(Rng.Randi() % 3), Pos, Yaw, S, S);
					}
					else if (R < 0.08)
					{
						const double S = Rng.RandfRange(0.5, 1.1);
						Put(TEXT("desert_bush"), 0, Pos, Yaw, S * 1.3, S * 0.8);
					}
					else if (R < 0.1 && At.Rd > HalfWidth + 6.0)
					{
						const double S = Rng.RandfRange(0.65, 1.35);
						Put(TEXT("saguaro"), (int32)(Rng.Randi() % 4), Pos, Yaw, S, S);
					}
					else if (R < 0.13)
					{
						const double S = Rng.RandfRange(0.6, 1.3);
						const bool bBarrel = Rng.Randf() < 0.5;
						Put(bBarrel ? TEXT("barrel") : TEXT("pear"), (int32)(Rng.Randi() % 2), Pos, Yaw, S, S);
					}
					else if (R < 0.135 && At.Rd > 20.0)
					{
						const double H = Rng.RandfRange(5.0, 15.0);
						const int32 V = (int32)(Rng.Randi() % 2);
						// Godot's hoodoo is a unit column (width apart); here a rock model kept in proportion
						Put(TEXT("hoodoo"), V, Pos - FVector3f(0.0f, 0.5f, 0.0f), Yaw, H, H);
					}
					else if (R < 0.15)
					{
						Rock(Put, Rng, Pos, At.Rd, true);
					}
					break;
				}
			}
		}

		// grass and flowers by the road, thinning out to ~120 m; ferns in the dusk forest
		const TArray<FVector3f>& Rp = Road.P;
		for (int32 Q = 0; Q < Rp.Num(); Q += 2)
		{
			const FVector3f& P = Rp[Q];
			if (P.X < Ox - 10.0 || P.Z < Oz - 10.0 || P.X > Ox + Tile + 10.0 || P.Z > Oz + Tile + 10.0)
			{
				continue;
			}
			for (int32 K = 0; K < 30; ++K)
			{
				const double A = Rng.Randf() * UE_TWO_PI;
				const double U = Rng.Randf();
				const double Dist = HalfWidth + 0.6 + U * U * 120.0;
				const double Px = P.X + FMath::Cos(A) * Dist;
				const double Pz = P.Z + FMath::Sin(A) * Dist;
				if (Px < Ox || Pz < Oz || Px >= Ox + Tile || Pz >= Oz + Tile)
				{
					continue;
				}
				if (!SampleTile(T, Px, Pz, At) || At.Rd < HalfWidth + 0.6 || At.Ny < 0.8)
				{
					continue;
				}
				if (PadInside(Pads, Px, Pz, 4.0))
				{
					continue;   // no grass through the village houses or in the lake
				}
				const int32 B = PickBiome(Rng, At.W);
				const FVector3f Pos((float)Px, (float)(At.H - 0.03), (float)Pz);
				const double Yaw = Rng.Randf() * UE_TWO_PI;
				const double R = Rng.Randf();
				const int32 V = (int32)(Rng.Randi() % 4);
				switch (B)
				{
				case Valley:
					if (R < 0.5)
					{
						Put(TEXT("grass_short"), V, Pos, Yaw, Rng.RandfRange(0.8, 1.3), Rng.RandfRange(0.7, 1.1));
					}
					else if (R < 0.85)
					{
						Put(TEXT("grass_mid"), V, Pos, Yaw, Rng.RandfRange(0.8, 1.3), Rng.RandfRange(0.7, 1.1));
					}
					else if (R < 0.93)
					{
						Put(TEXT("grass_tall"), V, Pos, Yaw, Rng.RandfRange(0.8, 1.2), Rng.RandfRange(0.7, 1.0));
					}
					else
					{
						Put(Rng.Randf() < 0.5 ? TEXT("flowers_y") : TEXT("flowers_p"), V, Pos, Yaw, 1.0, Rng.RandfRange(0.7, 1.1));
					}
					break;
				case Autumn:
					if (R < 0.55)
					{
						Put(TEXT("autumn_mid"), V, Pos, Yaw, Rng.RandfRange(0.8, 1.3), Rng.RandfRange(0.7, 1.1));
					}
					else if (R < 0.9)
					{
						Put(TEXT("autumn_tall"), V, Pos, Yaw, Rng.RandfRange(0.8, 1.2), Rng.RandfRange(0.7, 1.0));
					}
					else
					{
						Put(TEXT("autumn_short"), V, Pos, Yaw, 1.2, 0.8);
					}
					break;
				case Dusk:
					if (R < 0.25 && At.Rd > HalfWidth + 1.8)
					{
						Put(TEXT("fern"), V, Pos, Yaw, Rng.RandfRange(0.7, 1.3), Rng.RandfRange(0.7, 1.3));
					}
					else if (R < 0.6)
					{
						Put(TEXT("dusk_mid"), V, Pos, Yaw, Rng.RandfRange(0.8, 1.2), Rng.RandfRange(0.7, 1.0));
					}
					break;
				default:
					if (R < 0.35)
					{
						Put(TEXT("dry_short"), V, Pos, Yaw, Rng.RandfRange(0.8, 1.5), Rng.RandfRange(0.6, 1.2));
					}
					else if (R < 0.55)
					{
						Put(TEXT("dry_tall"), V, Pos, Yaw, Rng.RandfRange(0.7, 1.1), Rng.RandfRange(0.5, 0.85));
					}
					else if (R < 0.62)
					{
						Put(TEXT("flowers_y"), V, Pos, Yaw, 1.0, Rng.RandfRange(0.6, 0.9));
					}
					break;
				}
			}
		}
	}

	void FLand::Place(FTile& T, const TArray<FProp>& Props, const FKindTable& Kinds)
	{
		TMap<uint64, int32> Groups;
		const FVector Origin(T.OriginM.X * 100.0, T.OriginM.Y * 100.0, 0.0);
		for (const FProp& P : Props)
		{
			const int32* KindIndex = Kinds.Index.Find(P.Kind);
			if (!KindIndex)
			{
				continue;
			}
			const FKindRow& Row = Kinds.Rows[*KindIndex];
			if (Row.Bounds.Num() == 0)
			{
				continue;
			}
			const int32 M = P.Variant % Row.Bounds.Num();
			const FBox& B = Row.Bounds[M];
			const FVector Size = B.GetSize();
			// like ATreeField: the height from SizeM.Y x the scale; keeping proportions the
			// width follows it (with Godot's squash), else SizeM.X
			const double SZ = Row.SizeM.Y * 100.0 * P.Sy / FMath::Max(Size.Z, 1.0);
			const double SXY = Row.bKeepProportions ? SZ * P.Sxz / FMath::Max(P.Sy, 0.01f)
				: Row.SizeM.X * 100.0 * P.Sxz / FMath::Max(FMath::Max(Size.X, Size.Y), 1.0);
			const FVector Ground(P.Pos.X * 100.0, P.Pos.Z * 100.0, P.Pos.Y * 100.0);
			// the mesh's lowest point on the ground, sunk by SinkM (at scale 1)
			FVector Loc = Ground + FVector(0.0, 0.0, -B.Min.Z * SZ - Row.SinkM * 100.0 * P.Sy);
			// rocks and plants (placed by their middle) keep their whole footprint off the road:
			// the Megascans scans are much wider than Godot's models
			if (Row.bCenterOnBounds && P.Rd < HalfWidth + 0.5 + 0.005 * FMath::Max(Size.X, Size.Y) * SXY)
			{
				continue;
			}
			const FRotator Rot(0.0, -FMath::RadiansToDegrees(P.Yaw), 0.0);
			if (Row.bCenterOnBounds)
			{
				const FVector C = B.GetCenter();
				Loc -= Rot.RotateVector(FVector(C.X * SXY, C.Y * SXY, 0.0));
			}
			const uint64 Key = ((uint64)*KindIndex << 32) | (uint32)M;
			int32* G = Groups.Find(Key);
			if (!G)
			{
				G = &Groups.Add(Key, T.Props.Add({*KindIndex, M, {}}));
			}
			T.Props[*G].Local.Add(FTransform(Rot, Loc - Origin, FVector(SXY, SXY, SZ)));
		}
	}

	// ---- StreamRoute ----

	static const double Look[4] = {60.0, 150.0, 280.0, 420.0};

	void FRoute::Setup(int32 Seed, const FLand* InLand)
	{
		Land = InLand;
		Wander.Set(Seed + 31, 0.00035);
		Bend.Set(Seed + 32, 0.0025);
		Wiggle.Set(Seed + 33, 0.008);
		H = Land->BaseHeight(0.0, 0.0);
	}

	double FRoute::HeadingAt(double S) const
	{
		return 1.2 * Wander.Get1(S) + 0.35 * Bend.Get1(S) + 0.12 * Wiggle.Get1(S);
	}

	void FRoute::Ensure(double S)
	{
		const int64 Want = (int64)FMath::CeilToDouble(S / Spacing) + 2;
		while (Next <= Want)
		{
			const double Sd = Next * Spacing;
			if (Next > 0)
			{
				const double A = HeadingAt(Sd - Spacing * 0.5);
				X += FMath::Cos(A) * Spacing;
				Z += FMath::Sin(A) * Spacing;
				// follow the land a little ahead, easing the grade in
				double Target = 0.0;
				const double A2 = HeadingAt(Sd);
				for (double D : Look)
				{
					Target += Land->BaseHeight(X + FMath::Cos(A2) * D, Z + FMath::Sin(A2) * D) * (1.0 - 0.8 * Land->Climbs.OnClimb(Sd + D))
						+ Land->Climbs.HeightAt(Sd + D);
				}
				Target /= 4.0;
				// the land's bumps only gently (they cap at 6 %), the cols fully
				const double Cap = Land->Climbs.HeightAt(Sd + 70.0) > 1.0 ? MaxGradeE : 0.06;
				const double WantG = FMath::Clamp((Target - H) / 260.0, -Cap, Cap);
				G += FMath::Clamp(WantG - G, -GradeRate * Spacing, GradeRate * Spacing);
				H += G * Spacing;
			}
			Points.Add(FVector3f((float)X, (float)H, (float)Z));
			++Next;
		}
	}

	void FRoute::Trim(double S)
	{
		const int64 K = (int64)FMath::FloorToDouble(S / Spacing) - Base;
		if (K > 0 && K < Points.Num() - 4)
		{
			Points.RemoveAt(0, (int32)K, EAllowShrinking::No);
			Base += K;
		}
	}

	FVector3f FRoute::PositionAt(double S)
	{
		Ensure(S + 4.0);
		const double F = FMath::Max(S / Spacing - Base, 0.0);
		const int32 I = (int32)FMath::Min((int64)F, (int64)Points.Num() - 2);
		return FMath::Lerp(Points[I], Points[I + 1], (float)FMath::Clamp(F - I, 0.0, 1.0));
	}

	FVector3f FRoute::TangentAt(double S)
	{
		const FVector3f D = PositionAt(S + 2.0) - PositionAt(S - 2.0);
		return FVector3f(D.X, 0.0f, D.Z).GetSafeNormal();
	}

	FVector3f FRoute::RightAt(double S)
	{
		const FVector3f T = TangentAt(S);
		return FVector3f(-T.Z, 0.0f, T.X);
	}

	double FRoute::GradeAt(double S)
	{
		return (PositionAt(S + 15.0).Y - PositionAt(S - 15.0).Y) / 30.0 * 100.0;
	}

	void FRoute::PointsNear(FVector2D Lo, FVector2D Hi, double Reach, FRoadSample& Out, int32 Every) const
	{
		int32 Kept = 0;
		for (int32 I = 0; I < Points.Num(); ++I)
		{
			const FVector3f& P = Points[I];
			if (P.X > Lo.X - Reach && P.X < Hi.X + Reach && P.Z > Lo.Y - Reach && P.Z < Hi.Y + Reach)
			{
				if (Kept++ % Every == 0)
				{
					Out.P.Add(P);
					Out.S.Add((float)((Base + I) * Spacing));
				}
			}
		}
	}
}
