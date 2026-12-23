using UnrealBuildTool;
using System.Collections.Generic;

public class BigFishRoguelikeEditorTarget : TargetRules
{
	public BigFishRoguelikeEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("BigFishRoguelike");
	}
}