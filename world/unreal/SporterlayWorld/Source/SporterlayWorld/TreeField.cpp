#include "TreeField.h"

#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogTreeField, Log, All);

ATreeField::ATreeField()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Static);

	// placeholder sizes (m) for the Riverlands species; real models replace the meshes
	auto Add = [this](const TCHAR* Name, double W, double H) { Species.Add(Name).SizeM = FVector2D(W, H); };
	Add(TEXT("broadleaf"), 11.0, 17.0);
	Add(TEXT("birch"), 6.0, 15.0);
	Add(TEXT("pine"), 7.0, 20.0);
	Add(TEXT("spruce"), 6.5, 22.0);
	Add(TEXT("twisted"), 9.0, 9.0);
	Add(TEXT("dead"), 5.0, 12.0);
}

int32 ATreeField::GetTreeCount() const
{
	int32 N = 0;
	for (const UHierarchicalInstancedStaticMeshComponent* P : Parts)
	{
		N += P ? P->GetInstanceCount() : 0;
	}
	return N;
}

void ATreeField::Rebuild()
{
	for (UHierarchicalInstancedStaticMeshComponent* P : Parts)
	{
		if (P)
		{
			RemoveInstanceComponent(P);
			P->DestroyComponent();
		}
	}
	Parts.Reset();

	const FString Path = FPaths::IsRelative(CsvFile) ? FPaths::Combine(FPaths::ProjectDir(), CsvFile) : CsvFile;
	TArray<FString> Lines;
	if (!FFileHelper::LoadFileToStringArray(Lines, *Path) || Lines.Num() < 2)
	{
		UE_LOG(LogTreeField, Error, TEXT("Can't read trees from %s"), *Path);
		return;
	}

	UStaticMesh* Cone = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cone.Cone"));
	UStaticMesh* Sphere = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	TMap<FName, TArray<FTransform>> Placed;
	for (int32 i = 1; i < Lines.Num(); ++i)
	{
		TArray<FString> F;
		Lines[i].ParseIntoArray(F, TEXT(","));
		if (F.Num() < 7)
		{
			continue;
		}
		const FName Name(*F[3]);
		const FTreeSpecies* S = Species.Find(Name);
		if (!S)
		{
			continue;
		}
		UStaticMesh* Mesh = S->Mesh ? S->Mesh.Get() : (Name == TEXT("pine") || Name == TEXT("spruce") ? Cone : Sphere);
		if (!Mesh)
		{
			continue;
		}
		const FBox B = Mesh->GetBoundingBox();
		const FVector Size = B.GetSize();
		const double K = FCString::Atod(*F[4]);
		const double H = S->SizeM.Y * 100.0 * K;
		const double SZ = H / FMath::Max(Size.Z, 1.0);
		const double SXY = S->bKeepProportions ? SZ : S->SizeM.X * 100.0 * K / FMath::Max(FMath::Max(Size.X, Size.Y), 1.0);
		const FVector Scale(SXY, SXY, SZ);
		const FVector Ground(FCString::Atod(*F[0]), FCString::Atod(*F[1]), FCString::Atod(*F[2]));
		// the mesh's lowest point on the ground, minus the sink
		const FVector Loc = Ground + FVector(0.0, 0.0, -B.Min.Z * SZ - S->SinkM * 100.0);
		Placed.FindOrAdd(Name).Add(FTransform(FRotator(0.0, FCString::Atod(*F[6]), 0.0), Loc - GetActorLocation(), Scale));
	}

	for (TPair<FName, TArray<FTransform>>& It : Placed)
	{
		const FTreeSpecies& S = Species[It.Key];
		UStaticMesh* Mesh = S.Mesh ? S.Mesh.Get() : (It.Key == TEXT("pine") || It.Key == TEXT("spruce") ? Cone : Sphere);
		UHierarchicalInstancedStaticMeshComponent* C = NewObject<UHierarchicalInstancedStaticMeshComponent>(this, *FString::Printf(TEXT("Trees_%s"), *It.Key.ToString()));
		C->SetMobility(EComponentMobility::Static);
		C->SetStaticMesh(Mesh);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(bCastShadows);
		C->SetCullDistances(0, CullDistance);
		C->SetupAttachment(RootComponent);
		AddInstanceComponent(C);
		C->RegisterComponent();
		C->AddInstances(It.Value, false, false);
		Parts.Add(C);
		UE_LOG(LogTreeField, Log, TEXT("%s: %d trees"), *It.Key.ToString(), It.Value.Num());
	}
	Modify();
}
