using UnrealBuildTool;

public class BigFishRoguelike : ModuleRules
{
	public BigFishRoguelike(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"InputCore",
			"RenderCore",
			"UMG",
			"Slate",
			"SlateCore"
		});
	}
}
