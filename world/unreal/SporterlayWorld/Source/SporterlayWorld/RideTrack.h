// What the rider rides along: a RideRoute spline in the built levels, the generated road in
// the Endless world. Distances are cm along the road.

#pragma once

#include "CoreMinimal.h"
#include "UObject/Interface.h"
#include "RideTrack.generated.h"

UINTERFACE(MinimalAPI, meta = (CannotImplementInterfaceInBlueprint))
class URideTrack : public UInterface
{
	GENERATED_BODY()
};

class SPORTERLAYWORLD_API IRideTrack
{
	GENERATED_BODY()

public:
	// cm; an open road stops the rider at its end, a loop wraps
	virtual double TrackLength() const = 0;
	virtual double WrapTrackDistance(double Distance) const = 0;
	virtual FVector TrackLocationAt(double Distance) = 0;
	// level, to the right of the direction of travel
	virtual FVector TrackRightAt(double Distance) = 0;
	// %, positive uphill
	virtual float TrackGradeAt(double Distance) = 0;
};
