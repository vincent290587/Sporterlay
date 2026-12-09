// Trees from a generated list (tools/riverlands_prep.py writes trees.csv: X,Y,Z in cm,
// Species, Scale, Hue, Yaw), one instanced mesh component per species. Rebuild (or the
// build script) reads the file; the instances are saved with the level, so the game
// doesn't need the file. Swap a species' meshes and rebuild to change how it looks.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "TreeField.generated.h"

class UMaterialInterface;

class UStaticMesh;
class UHierarchicalInstancedStaticMeshComponent;

USTRUCT(BlueprintType)
struct FTreeSpecies
{
	GENERATED_BODY()

	// Models to pick from (by position, so a rebuild gives the same trees); empty: a
	// placeholder (cone for conifers, sphere otherwise)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Tree")
	TArray<TObjectPtr<UStaticMesh>> Meshes;

	// Size in m of a tree with Scale 1 (width, height); the mesh is stretched to it.
	// For real tree models set bKeepProportions and only the height counts.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Tree")
	FVector2D SizeM = FVector2D(8.0, 18.0);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Tree")
	bool bKeepProportions = false;

	// m the trunk sinks into the ground (slopes)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Tree")
	float SinkM = 0.3f;

	// Place the middle of the mesh's bounds on the point instead of its pivot (models whose
	// pivot sits off to one side)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Tree")
	bool bCenterOnBounds = false;

	// Materials put on the instances' slots in order (none: the mesh's own), e.g. autumn
	// leaves, or a hidden material on the leaves for a bare tree
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Tree")
	TArray<TObjectPtr<UMaterialInterface>> Materials;
};

UCLASS()
class SPORTERLAYWORLD_API ATreeField : public AActor
{
	GENERATED_BODY()

public:
	ATreeField();

	// trees.csv; relative paths are from the project folder
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Trees")
	FString CsvFile;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Trees")
	TMap<FName, FTreeSpecies> Species;

	// Trees beyond this aren't drawn (cm).
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Trees", meta = (Units = "cm"))
	float CullDistance = 400000.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Trees")
	bool bCastShadows = true;

	UFUNCTION(CallInEditor, BlueprintCallable, Category = "Trees")
	void Rebuild();

	UFUNCTION(BlueprintPure, Category = "Trees")
	int32 GetTreeCount() const;

private:
	UPROPERTY()
	TArray<TObjectPtr<UHierarchicalInstancedStaticMeshComponent>> Parts;
};
