// Editor helpers the world build scripts call from Python (tools/riverlands_build.py).

#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "WorldTools.generated.h"

class UMaterialInterface;
class UMaterial;
class UStaticMesh;

UCLASS()
class SPORTERLAYWORLD_API UWorldTools : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	// Builds a static mesh asset from raw buffers: VertsFile holds float32 x, y, z per vertex
	// (cm, Unreal axes), TrisFile int32 triangles (clockwise seen from above, Unreal's front
	// face). UVs are world XY / UVTileCm, normals point up. The asset is created at
	// AssetPath (/Game/...), replacing one already there, and left unsaved. UVsFile, when
	// given, holds float32 u, v per vertex for UV channel 0 instead. Editor only.
	UFUNCTION(BlueprintCallable, Category = "Sporterlay|Editor")
	static UStaticMesh* MeshFromBuffers(const FString& VertsFile, const FString& TrisFile, const FString& AssetPath,
		UMaterialInterface* Material, float UVTileCm = 1000.0f, const FString& UVsFile = TEXT(""));

	// Like MeshFromBuffers, for modelled meshes (castle, torches): NormalsFile float32 x, y, z
	// per vertex, ColorsFile uint8 r, g, b, a per vertex (vertex colour, sRGB), GroupsFile
	// int32 per triangle: the slot in Materials it uses. Any of the three may be empty (normals
	// then recomputed, white, all slot 0). UVs are world-projected by UVTileCm, or read from
	// UVsFile (float32 u, v per vertex) when given.
	// bNanite turns Nanite on. Editor only.
	UFUNCTION(BlueprintCallable, Category = "Sporterlay|Editor")
	static UStaticMesh* MeshFromParts(const FString& VertsFile, const FString& TrisFile, const FString& AssetPath,
		const TArray<UMaterialInterface*>& Materials, const FString& NormalsFile, const FString& ColorsFile,
		const FString& GroupsFile, float UVTileCm = 200.0f, bool bNanite = true, const FString& UVsFile = TEXT(""));

	// The errors compiling Material for the running shader platform gives (empty: it compiled).
	// The log only says "failed to compile"; this says why. Editor only.
	UFUNCTION(BlueprintCallable, Category = "Sporterlay|Editor")
	static TArray<FString> MaterialErrors(UMaterial* Material);
};
