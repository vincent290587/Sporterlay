// Where a generated data file (CsvFile on AFireField, ABatSwarm, ATreeField) is on this PC.
// The build scripts store absolute paths from the PC that built the level, e.g.
// /home/.../SporterlayWorld/Generated/transylvania-7/fires.csv, which don't exist on the ride
// PC: there the same file is looked up under this project's Generated/<that folder>/.
#pragma once

#include "CoreMinimal.h"
#include "Misc/Paths.h"

inline FString SporterlayDataFile(const FString& CsvFile)
{
	if (FPaths::IsRelative(CsvFile))
	{
		return FPaths::Combine(FPaths::ProjectDir(), CsvFile);
	}
	if (FPaths::FileExists(CsvFile))
	{
		return CsvFile;
	}
	const FString Folder = FPaths::GetCleanFilename(FPaths::GetPath(CsvFile));
	return FPaths::Combine(FPaths::ProjectDir(), TEXT("Generated"), Folder, FPaths::GetCleanFilename(CsvFile));
}
