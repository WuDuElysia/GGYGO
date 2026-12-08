#pragma once
#include "CoreMinimal.h"

class UAnimBlueprint;
class UAnimSequence;
class UAnimGraphNode_Root;
class UEdGraph;

namespace KevinBossAnimation
{
	bool CanAddHealthDeath(UAnimBlueprint* Blueprint, FString& Error);
	bool ConfigureAirTransition(UAnimBlueprint* Blueprint, FName SlotName, UAnimSequence* Death,
		UAnimSequence* Idle, UAnimSequence* Air, bool bApply, bool& bNeedsUpdate, FString& Error);
	bool AddHealthDeath(UAnimBlueprint* Blueprint, UEdGraph* Graph, UAnimSequence* Death, UAnimSequence* Air,
		UAnimGraphNode_Root* Root, FString& Error);
}
