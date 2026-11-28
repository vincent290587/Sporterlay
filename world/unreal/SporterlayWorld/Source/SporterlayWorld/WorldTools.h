// Editor helpers the world build scripts call from Python (tools/riverlands_build.py).

#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "WorldTools.generated.h"

class UMaterialInterface;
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
};
