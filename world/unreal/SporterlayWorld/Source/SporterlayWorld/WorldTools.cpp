#include "WorldTools.h"

#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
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
