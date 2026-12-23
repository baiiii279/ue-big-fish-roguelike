using UnrealBuildTool;
using System.Collections.Generic;

public class BigFishRoguelikeTarget : TargetRules
{
	public BigFishRoguelikeTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("BigFishRoguelike");
	}
}