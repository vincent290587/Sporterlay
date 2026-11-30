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
