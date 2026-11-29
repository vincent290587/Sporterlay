#include "WorldTools.h"

#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Materials/Material.h"
#include "MaterialShared.h"
#include "RHIGlobals.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "StaticMeshAttributes.h"
#include "UObject/Package.h"

#if WITH_EDITOR
#include "AssetRegistry/AssetRegistryModule.h"
#endif

DEFINE_LOG_CATEGORY_STATIC(LogWorldTools, Log, All);

UStaticMesh* UWorldTools::MeshFromBuffers(const FString& VertsFile, const FString& TrisFile, const FString& AssetPath,
	UMaterialInterface* Material, float UVTileCm, const FString& UVsFile)
{
#if WITH_EDITOR
	TArray<uint8> VertBytes, TriBytes, UVBytes;
	if (!FFileHelper::LoadFileToArray(VertBytes, *VertsFile) || !FFileHelper::LoadFileToArray(TriBytes, *TrisFile))
	{
		UE_LOG(LogWorldTools, Error, TEXT("Can't read %s or %s"), *VertsFile, *TrisFile);
		return nullptr;
	}
	const int32 NumVerts = VertBytes.Num() / (3 * sizeof(float));
	const int32 NumTris = TriBytes.Num() / (3 * sizeof(int32));
	if (!UVsFile.IsEmpty() && (!FFileHelper::LoadFileToArray(UVBytes, *UVsFile) || UVBytes.Num() < NumVerts * 2 * int32(sizeof(float))))
	{
		UE_LOG(LogWorldTools, Error, TEXT("Can't read %d UVs from %s"), NumVerts, *UVsFile);
		return nullptr;
	}
	const float* UV = UVBytes.Num() ? reinterpret_cast<const float*>(UVBytes.GetData()) : nullptr;
	const float* V = reinterpret_cast<const float*>(VertBytes.GetData());
	const int32* T = reinterpret_cast<const int32*>(TriBytes.GetData());

	FMeshDescription Desc;
	FStaticMeshAttributes Attributes(Desc);
	Attributes.Register();
	TVertexAttributesRef<FVector3f> Positions = Attributes.GetVertexPositions();
	TVertexInstanceAttributesRef<FVector3f> Normals = Attributes.GetVertexInstanceNormals();
	TVertexInstanceAttributesRef<FVector3f> Tangents = Attributes.GetVertexInstanceTangents();
	TVertexInstanceAttributesRef<float> Signs = Attributes.GetVertexInstanceBinormalSigns();
	TVertexInstanceAttributesRef<FVector2f> UVs = Attributes.GetVertexInstanceUVs();
	Desc.ReserveNewVertices(NumVerts);
	Desc.ReserveNewVertexInstances(NumVerts);
	Desc.ReserveNewTriangles(NumTris);
	TArray<FVertexInstanceID> Instances;
	Instances.Reserve(NumVerts);
	for (int32 i = 0; i < NumVerts; ++i)
	{
		const FVertexID Vert = Desc.CreateVertex();
		const FVector3f P(V[3 * i], V[3 * i + 1], V[3 * i + 2]);
		Positions[Vert] = P;
		const FVertexInstanceID Inst = Desc.CreateVertexInstance(Vert);
		Normals[Inst] = FVector3f::UpVector;
		Tangents[Inst] = FVector3f::ForwardVector;
		Signs[Inst] = 1.0f;
		UVs.Set(Inst, 0, UV ? FVector2f(UV[2 * i], UV[2 * i + 1]) : FVector2f(P.X / UVTileCm, P.Y / UVTileCm));
		Instances.Add(Inst);
	}
	const FPolygonGroupID Group = Desc.CreatePolygonGroup();
	Attributes.GetPolygonGroupMaterialSlotNames()[Group] = TEXT("Surface");
	for (int32 t = 0; t < NumTris; ++t)
	{
		const int32 A = T[3 * t], B = T[3 * t + 1], C = T[3 * t + 2];
		if (A < 0 || B < 0 || C < 0 || A >= NumVerts || B >= NumVerts || C >= NumVerts)
		{
			continue;
		}
		Desc.CreateTriangle(Group, {Instances[A], Instances[B], Instances[C]});
	}

	const FString PackageName = FPackageName::ObjectPathToPackageName(AssetPath);
	const FString AssetName = FPackageName::GetShortName(PackageName);
	UPackage* Package = CreatePackage(*PackageName);
	Package->FullyLoad();
	if (UStaticMesh* Old = FindObject<UStaticMesh>(Package, *AssetName))
	{
		Old->Rename(nullptr, GetTransientPackage(), REN_DontCreateRedirectors | REN_NonTransactional);
	}
	UStaticMesh* Mesh = NewObject<UStaticMesh>(Package, *AssetName, RF_Public | RF_Standalone);
	Mesh->GetStaticMaterials().Add(FStaticMaterial(Material, TEXT("Surface"), TEXT("Surface")));
	FStaticMeshSourceModel& Source = Mesh->AddSourceModel();
	Source.BuildSettings.bRecomputeNormals = false;
	Source.BuildSettings.bRecomputeTangents = false;
	Source.BuildSettings.bGenerateLightmapUVs = false;
	Mesh->CreateMeshDescription(0, MoveTemp(Desc));
	Mesh->CommitMeshDescription(0);
	Mesh->Build(false);
	Mesh->PostEditChange();
	FAssetRegistryModule::AssetCreated(Mesh);
	Mesh->MarkPackageDirty();
	UE_LOG(LogWorldTools, Log, TEXT("Built %s: %d vertices, %d triangles"), *AssetPath, NumVerts, NumTris);
	return Mesh;
#else
	return nullptr;
#endif
}

UStaticMesh* UWorldTools::MeshFromParts(const FString& VertsFile, const FString& TrisFile, const FString& AssetPath,
	const TArray<UMaterialInterface*>& Materials, const FString& NormalsFile, const FString& ColorsFile,
	const FString& GroupsFile, float UVTileCm, bool bNanite, const FString& UVsFile)
{
#if WITH_EDITOR
	TArray<uint8> VertBytes, TriBytes, NormBytes, ColBytes, GroupBytes, UVBytes;
	if (!FFileHelper::LoadFileToArray(VertBytes, *VertsFile) || !FFileHelper::LoadFileToArray(TriBytes, *TrisFile))
	{
		UE_LOG(LogWorldTools, Error, TEXT("Can't read %s or %s"), *VertsFile, *TrisFile);
		return nullptr;
	}
	const int32 NumVerts = VertBytes.Num() / (3 * sizeof(float));
	const int32 NumTris = TriBytes.Num() / (3 * sizeof(int32));
	const bool bNormals = !NormalsFile.IsEmpty() && FFileHelper::LoadFileToArray(NormBytes, *NormalsFile)
		&& NormBytes.Num() >= NumVerts * 3 * int32(sizeof(float));
	const bool bColors = !ColorsFile.IsEmpty() && FFileHelper::LoadFileToArray(ColBytes, *ColorsFile) && ColBytes.Num() >= NumVerts * 4;
	const bool bGroups = !GroupsFile.IsEmpty() && FFileHelper::LoadFileToArray(GroupBytes, *GroupsFile)
		&& GroupBytes.Num() >= NumTris * int32(sizeof(int32));
	const bool bUVs = !UVsFile.IsEmpty() && FFileHelper::LoadFileToArray(UVBytes, *UVsFile) && UVBytes.Num() >= NumVerts * 2 * int32(sizeof(float));
	const float* UVIn = bUVs ? reinterpret_cast<const float*>(UVBytes.GetData()) : nullptr;
	const float* V = reinterpret_cast<const float*>(VertBytes.GetData());
	const float* N = bNormals ? reinterpret_cast<const float*>(NormBytes.GetData()) : nullptr;
	const uint8* C = bColors ? ColBytes.GetData() : nullptr;
	const int32* T = reinterpret_cast<const int32*>(TriBytes.GetData());
	const int32* G = bGroups ? reinterpret_cast<const int32*>(GroupBytes.GetData()) : nullptr;

	FMeshDescription Desc;
	FStaticMeshAttributes Attributes(Desc);
	Attributes.Register();
	TVertexAttributesRef<FVector3f> Positions = Attributes.GetVertexPositions();
	TVertexInstanceAttributesRef<FVector3f> Normals = Attributes.GetVertexInstanceNormals();
	TVertexInstanceAttributesRef<FVector4f> Colors = Attributes.GetVertexInstanceColors();
	TVertexInstanceAttributesRef<FVector2f> UVs = Attributes.GetVertexInstanceUVs();
	Desc.ReserveNewVertices(NumVerts);
	Desc.ReserveNewVertexInstances(NumVerts);
	Desc.ReserveNewTriangles(NumTris);
	TArray<FVertexInstanceID> Instances;
	Instances.Reserve(NumVerts);
	for (int32 i = 0; i < NumVerts; ++i)
	{
		const FVertexID Vert = Desc.CreateVertex();
		const FVector3f P(V[3 * i], V[3 * i + 1], V[3 * i + 2]);
		Positions[Vert] = P;
		const FVertexInstanceID Inst = Desc.CreateVertexInstance(Vert);
		if (N)
		{
			Normals[Inst] = FVector3f(N[3 * i], N[3 * i + 1], N[3 * i + 2]).GetSafeNormal();
		}
		if (C)
		{
			Colors[Inst] = FVector4f(FLinearColor(FColor(C[4 * i], C[4 * i + 1], C[4 * i + 2], C[4 * i + 3])));
		}
		else
		{
			Colors[Inst] = FVector4f(1.0f, 1.0f, 1.0f, 1.0f);
		}
		UVs.Set(Inst, 0, UVIn ? FVector2f(UVIn[2 * i], UVIn[2 * i + 1]) : FVector2f((P.X + P.Z) / UVTileCm, (P.Y + P.Z) / UVTileCm));
		Instances.Add(Inst);
	}
	const int32 NumSlots = FMath::Max(1, Materials.Num());
	TArray<FPolygonGroupID> Groups;
	for (int32 s = 0; s < NumSlots; ++s)
	{
		const FPolygonGroupID Group = Desc.CreatePolygonGroup();
		Attributes.GetPolygonGroupMaterialSlotNames()[Group] = FName(*FString::Printf(TEXT("Slot%d"), s));
		Groups.Add(Group);
	}
	for (int32 t = 0; t < NumTris; ++t)
	{
		const int32 A = T[3 * t], B = T[3 * t + 1], Cc = T[3 * t + 2];
		if (A < 0 || B < 0 || Cc < 0 || A >= NumVerts || B >= NumVerts || Cc >= NumVerts)
		{
			continue;
		}
		const int32 S = G ? FMath::Clamp(G[t], 0, NumSlots - 1) : 0;
		Desc.CreateTriangle(Groups[S], {Instances[A], Instances[B], Instances[Cc]});
	}

	const FString PackageName = FPackageName::ObjectPathToPackageName(AssetPath);
	const FString AssetName = FPackageName::GetShortName(PackageName);
	UPackage* Package = CreatePackage(*PackageName);
	Package->FullyLoad();
	if (UStaticMesh* Old = FindObject<UStaticMesh>(Package, *AssetName))
	{
		Old->Rename(nullptr, GetTransientPackage(), REN_DontCreateRedirectors | REN_NonTransactional);
	}
	UStaticMesh* Mesh = NewObject<UStaticMesh>(Package, *AssetName, RF_Public | RF_Standalone);
	for (int32 s = 0; s < NumSlots; ++s)
	{
		const FName Slot(*FString::Printf(TEXT("Slot%d"), s));
		Mesh->GetStaticMaterials().Add(FStaticMaterial(Materials.IsValidIndex(s) ? Materials[s] : nullptr, Slot, Slot));
	}
	FStaticMeshSourceModel& Source = Mesh->AddSourceModel();
	Source.BuildSettings.bRecomputeNormals = !N;
	Source.BuildSettings.bRecomputeTangents = true;
	Source.BuildSettings.bGenerateLightmapUVs = false;
	FMeshNaniteSettings Nanite = Mesh->GetNaniteSettings();
	Nanite.bEnabled = bNanite;
	Mesh->SetNaniteSettings(Nanite);
	Mesh->CreateMeshDescription(0, MoveTemp(Desc));
	Mesh->CommitMeshDescription(0);
	Mesh->Build(false);
	Mesh->PostEditChange();
	FAssetRegistryModule::AssetCreated(Mesh);
	Mesh->MarkPackageDirty();
	UE_LOG(LogWorldTools, Log, TEXT("Built %s: %d vertices, %d triangles, %d slots%s%s"), *AssetPath, NumVerts, NumTris, NumSlots,
		N ? TEXT(", normals") : TEXT(""), C ? TEXT(", colours") : TEXT(""));
	return Mesh;
#else
	return nullptr;
#endif
}

TArray<FString> UWorldTools::MaterialErrors(UMaterial* Material)
{
	TArray<FString> Out;
#if WITH_EDITOR
	if (!Material)
	{
		Out.Add(TEXT("no material"));
		return Out;
	}
	Material->ForceRecompileForRendering();
	if (FMaterialResource* R = Material->GetMaterialResource(GMaxRHIShaderPlatform))
	{
		R->FinishCompilation();
		Out = R->GetCompileErrors();
	}
	else
	{
		Out.Add(TEXT("no material resource for this platform"));
	}
#endif
	return Out;
}

int32 UWorldTools::MeshToBuffers(UObject* Mesh, const FString& Prefix)
{
#if WITH_EDITOR
	const FMeshDescription* Desc = nullptr;
	TArray<FName> SlotOrder;   // material index -> its slot name
	if (USkeletalMesh* Skel = Cast<USkeletalMesh>(Mesh))
	{
		Desc = Skel->GetMeshDescription(0);
		for (const FSkeletalMaterial& M : Skel->GetMaterials())
		{
			SlotOrder.Add(M.ImportedMaterialSlotName);
		}
	}
	else if (UStaticMesh* Static = Cast<UStaticMesh>(Mesh))
	{
		Desc = Static->GetMeshDescription(0);
		for (const FStaticMaterial& M : Static->GetStaticMaterials())
		{
			SlotOrder.Add(M.ImportedMaterialSlotName);
		}
	}
	if (!Desc)
	{
		UE_LOG(LogWorldTools, Error, TEXT("No mesh description for %s"), Mesh ? *Mesh->GetPathName() : TEXT("(null)"));
		return 0;
	}
	// the generic attributes (positions, normals, UVs, slot names) skeletal descriptions share
	FStaticMeshConstAttributes Attributes(*Desc);
	const TVertexAttributesConstRef<FVector3f> Positions = Attributes.GetVertexPositions();
	const TVertexInstanceAttributesConstRef<FVector3f> Normals = Attributes.GetVertexInstanceNormals();
	const TVertexInstanceAttributesConstRef<FVector2f> UVs = Attributes.GetVertexInstanceUVs();
	const TPolygonGroupAttributesConstRef<FName> SlotNames = Attributes.GetPolygonGroupMaterialSlotNames();
	TArray<float> Verts, Norms, UVOut;
	TArray<int32> Tris, Groups;
	for (const FTriangleID Tri : Desc->Triangles().GetElementIDs())
	{
		const FPolygonGroupID Group = Desc->GetTrianglePolygonGroup(Tri);
		int32 Slot = Group.GetValue();
		if (SlotNames.IsValid())
		{
			const FName Name = SlotNames[Group];
			for (int32 m = 0; m < SlotOrder.Num(); ++m)
			{
				if (SlotOrder[m] == Name)
				{
					Slot = m;
					break;
				}
			}
		}
		for (const FVertexInstanceID Inst : Desc->GetTriangleVertexInstances(Tri))
		{
			const FVector3f P = Positions[Desc->GetVertexInstanceVertex(Inst)];
			const FVector3f N = Normals.IsValid() ? Normals[Inst] : FVector3f::UpVector;
			const FVector2f UV = UVs.IsValid() && UVs.GetNumChannels() > 0 ? UVs.Get(Inst, 0) : FVector2f::ZeroVector;
			Tris.Add(Verts.Num() / 3);
			Verts.Append({P.X, P.Y, P.Z});
			Norms.Append({N.X, N.Y, N.Z});
			UVOut.Append({UV.X, UV.Y});
		}
		Groups.Add(Slot);
	}
	auto Write = [&Prefix](const TCHAR* Suffix, const void* Data, int64 Bytes)
	{
		return FFileHelper::SaveArrayToFile(TArrayView<const uint8>(static_cast<const uint8*>(Data), Bytes), *(Prefix + Suffix));
	};
	const bool bOk = Write(TEXT("_verts.f32"), Verts.GetData(), Verts.Num() * sizeof(float))
		&& Write(TEXT("_normals.f32"), Norms.GetData(), Norms.Num() * sizeof(float))
		&& Write(TEXT("_uvs.f32"), UVOut.GetData(), UVOut.Num() * sizeof(float))
		&& Write(TEXT("_tris.i32"), Tris.GetData(), Tris.Num() * sizeof(int32))
		&& Write(TEXT("_groups.i32"), Groups.GetData(), Groups.Num() * sizeof(int32));
	UE_LOG(LogWorldTools, Log, TEXT("%s: %d triangles, %d materials -> %s_*"), *Mesh->GetPathName(), Groups.Num(), SlotOrder.Num(), *Prefix);
	return bOk ? Groups.Num() : 0;
#else
	return 0;
#endif
}
