#include "ArenaDecor.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/StaticMesh.h"

namespace
{
	const int32 DecorMeshCount = 8;
	const TCHAR* MeshPaths[DecorMeshCount] = {
		TEXT("/Game/Game/Art/Env/SM_Tree_Default.SM_Tree_Default"),
		TEXT("/Game/Game/Art/Env/SM_Tree_PineTallB.SM_Tree_PineTallB"),
		TEXT("/Game/Game/Art/Env/SM_Rock_SmallA.SM_Rock_SmallA"),
		TEXT("/Game/Game/Art/Env/SM_Rock_SmallG.SM_Rock_SmallG"),
		TEXT("/Game/Game/Art/Env/SM_Stump_Round.SM_Stump_Round"),
		TEXT("/Game/Game/Art/Env/SM_Grass.SM_Grass"),
		TEXT("/Game/Game/Art/Env/SM_Flower_RedA.SM_Flower_RedA"),
		TEXT("/Game/Game/Art/Env/SM_Flower_YellowA.SM_Flower_YellowA")
	};
	const TCHAR* ComponentNames[DecorMeshCount] = {
		TEXT("TreeDefault"), TEXT("TreePineTallB"), TEXT("RockSmallA"), TEXT("RockSmallG"),
		TEXT("StumpRound"), TEXT("Grass"), TEXT("FlowerRedA"), TEXT("FlowerYellowA")
	};
	struct FLayoutRow { float X; float Y; float Yaw; float Scale; };
	const FLayoutRow Layout_tree_default[4] = {
		{ 529.41f, -1721.35f, 70.95f, 1.012 },
		{ 625.12f, -2828.21f, 210.37f, 1.184 },
		{ 2812.21f, 2729.06f, 343.16f, 1.158 },
		{ 1678.29f, 615.44f, 32.35f, 1.133 },
	};
	const FLayoutRow Layout_tree_pineTallB[4] = {
		{ 1656.18f, -616.26f, 7.31f, 0.961 },
		{ 1725.52f, 2684.67f, 299.91f, 1.036 },
		{ -1587.61f, 2712.72f, 108.29f, 0.999 },
		{ 2782.39f, -533.57f, 86.52f, 0.91 },
	};
	const FLayoutRow Layout_rock_smallA[8] = {
		{ -549.66f, 1698.3f, 125.67f, 2.456 },
		{ -2688.54f, 562.99f, 222.66f, 2.734 },
		{ -2749.66f, 2785.5f, 206.46f, 2.487 },
		{ 618.83f, 1726.88f, 354.73f, 2.606 },
		{ -2710.63f, -2795.69f, 75.28f, 2.344 },
		{ 505.45f, 587.26f, 295.25f, 2.399 },
		{ 2785.98f, 1661.46f, 53.5f, 2.309 },
		{ -2690.65f, -568.58f, 139.31f, 2.504 },
	};
	const FLayoutRow Layout_rock_smallG[8] = {
		{ 2718.65f, -1624.56f, 204.49f, 1.542 },
		{ 1709.84f, 1626.23f, 2.14f, 1.473 },
		{ 2812.1f, 479.56f, 316.37f, 1.406 },
		{ -1689.55f, -2764.12f, 142.74f, 1.45 },
		{ -1715.07f, 1672.04f, 344.92f, 1.607 },
		{ -1661.03f, 479.78f, 320.27f, 1.361 },
		{ -546.9f, -613.22f, 232.05f, 1.414 },
		{ 481.06f, 2676.05f, 53.74f, 1.609 },
	};
	const FLayoutRow Layout_stump_round[12] = {
		{ -1641.43f, -1572.22f, 26.14f, 2.636 },
		{ 1721.36f, -1693.88f, 168.52f, 2.609 },
		{ -509.32f, -1617.27f, 324.95f, 2.636 },
		{ -1590.58f, -523.07f, 273.5f, 2.3 },
		{ 2710.56f, -2820.41f, 280.57f, 2.272 },
		{ -628.43f, -2760.93f, 323.3f, 2.607 },
		{ -584.93f, 526.23f, 110.16f, 2.165 },
		{ -2693.64f, -1589.29f, 345.06f, 2.451 },
		{ -2821.03f, 1641.28f, 240.96f, 2.439 },
		{ -525.37f, 2811.21f, 330.32f, 2.436 },
		{ 1626.88f, -2797.22f, 155.92f, 2.393 },
		{ 525.02f, -473.22f, 180.64f, 2.352 },
	};
	const FLayoutRow Layout_grass[40] = {
		{ -1952.32f, -190.41f, 205.63f, 1.853 },
		{ -3169.51f, -279.84f, 11.46f, 1.627 },
		{ -3378.58f, -2486.17f, 28.77f, 1.878 },
		{ 683.83f, 804.9f, 26.86f, 1.952 },
		{ 2135.65f, 1209.95f, 59.28f, 1.763 },
		{ -1187.96f, 2559.46f, 58.33f, 1.624 },
		{ 1021.24f, 1515.93f, 298.72f, 1.726 },
		{ 3741.5f, 2195.64f, 235.54f, 1.825 },
		{ 2898.82f, -3666.05f, 317.38f, 1.933 },
		{ -1566.45f, -2298.53f, 175.09f, 1.96 },
		{ -2133.17f, -961.53f, 259.42f, 1.739 },
		{ -515.96f, 2555.8f, 92.03f, 1.671 },
		{ 1460.09f, -1610.14f, 107.62f, 1.968 },
		{ 2859.08f, -3142.32f, 65.51f, 1.684 },
		{ -3378.09f, -1414.04f, 351.43f, 1.903 },
		{ -1669.37f, 2485.59f, 323.57f, 1.757 },
		{ 3585.97f, -2303.91f, 121.36f, 1.886 },
		{ 2909.79f, 2433.82f, 235.42f, 1.754 },
		{ 3293.54f, 2979.13f, 84.41f, 1.871 },
		{ 816.19f, -1420.22f, 162.54f, 1.948 },
		{ 2469.82f, 1637.34f, 162.16f, 1.969 },
		{ -1194.6f, 3300.73f, 351.39f, 1.887 },
		{ 545.15f, -42.36f, 106.26f, 1.84 },
		{ 3494.83f, 3011.07f, 127.6f, 1.968 },
		{ -2139.75f, 3320.65f, 226.51f, 1.873 },
		{ 2978.13f, -1056.54f, 183.36f, 1.628 },
		{ -38.63f, 2218.11f, 123.29f, 1.844 },
		{ -1687.37f, 2074.38f, 305.22f, 1.795 },
		{ -982.76f, 3223.22f, 185.45f, 1.891 },
		{ -3498.1f, -3600.52f, 253.04f, 1.803 },
		{ -2595.68f, 2206.83f, 202.76f, 1.802 },
		{ 3484.75f, 3370.92f, 22.84f, 1.758 },
		{ -1301.4f, 10.04f, 281.66f, 1.934 },
		{ -1977.53f, -2968.95f, 255.35f, 1.697 },
		{ 1446.63f, -83.51f, 113.2f, 1.9 },
		{ 718.82f, 2502.51f, 64.36f, 1.725 },
		{ -1450.23f, 725.17f, 250.9f, 1.635 },
		{ 148.97f, 3686.24f, 80.51f, 1.81 },
		{ -1809.01f, 2196.09f, 312.66f, 1.655 },
		{ 164.26f, -749.92f, 12.23f, 1.807 },
	};
	const FLayoutRow Layout_flower_redA[15] = {
		{ 362.02f, 0.49f, 235.09f, 1.953 },
		{ -2867.69f, 2404.25f, 295.38f, 2.171 },
		{ 1233.74f, 358.28f, 81.53f, 2.156 },
		{ -3587.06f, 1224.28f, 79.6f, 2.196 },
		{ 249.91f, 2071.28f, 65.85f, 2.055 },
		{ 345.27f, 3535.62f, 212.78f, 1.863 },
		{ -2771.1f, 793.36f, 306.44f, 1.848 },
		{ -1294.87f, -3455.86f, 311.94f, 1.854 },
		{ 690.37f, 2591.7f, 239.68f, 1.814 },
		{ 1040.28f, 3375.36f, 347.04f, 1.902 },
		{ 3697.58f, 734.23f, 200.16f, 1.889 },
		{ 163.3f, -3642.37f, 42.74f, 2.142 },
		{ -2780.08f, -69.53f, 282.83f, 1.812 },
		{ -673.02f, -170.82f, 92.71f, 1.968 },
		{ -3001.81f, 3048.59f, 86.49f, 2.153 },
	};
	const FLayoutRow Layout_flower_yellowA[15] = {
		{ 2605.42f, -3142.53f, 236.93f, 2.448 },
		{ 2139.15f, -497.4f, 44.63f, 2.455 },
		{ 452.24f, 861.13f, 347.32f, 2.45 },
		{ -1571.93f, 1875.58f, 273.26f, 2.345 },
		{ 13.13f, 2660.89f, 100.24f, 2.618 },
		{ 1875.38f, 3783.45f, 217.69f, 2.625 },
		{ -2189.67f, 228.56f, 48.68f, 2.347 },
		{ -2002.74f, -1166.96f, 246.29f, 2.588 },
		{ -700.8f, -3720.42f, 193.52f, 2.338 },
		{ 364.23f, -1980.55f, 195.3f, 2.676 },
		{ 531.37f, 3437.48f, 6.03f, 2.619 },
		{ -1181.87f, -3346.44f, 189.19f, 2.259 },
		{ 3307.52f, -3381.25f, 161.53f, 2.257 },
		{ -2282.43f, -2733.36f, 198.24f, 2.466 },
		{ 227.44f, -1465.72f, 119.87f, 2.473 },
	};
}

AArenaDecor::AArenaDecor()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	for (int32 Index = 0; Index < DecorMeshCount; ++Index)
	{
		UHierarchicalInstancedStaticMeshComponent* Mesh = CreateDefaultSubobject<UHierarchicalInstancedStaticMeshComponent>(ComponentNames[Index]);
		Mesh->SetupAttachment(RootComponent);
		Mesh->SetMobility(EComponentMobility::Movable);
		Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Mesh->SetGenerateOverlapEvents(false);
		Mesh->SetCastShadow(false);
		Mesh->SetReceivesDecals(false);
		Mesh->SetCanEverAffectNavigation(false);
		Mesh->ComponentTags.Add(TEXT("ArenaDecor"));
		DecorMeshes.Add(Mesh);
	}
}

void AArenaDecor::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	TArray<TArray<FTransform>> Layouts;
	Layouts.SetNum(DecorMeshCount);
	for (int32 Index = 0; Index < DecorMeshCount; ++Index)
	{
		TArray<FTransform>& Out = Layouts[Index];
		UHierarchicalInstancedStaticMeshComponent* Mesh = DecorMeshes[Index];
		UStaticMesh* Asset = LoadObject<UStaticMesh>(nullptr, MeshPaths[Index]);
		Mesh->SetStaticMesh(Asset);
		Mesh->ClearInstances();
		Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Mesh->SetGenerateOverlapEvents(false);
		Mesh->SetCastShadow(false);
		Mesh->SetReceivesDecals(false);
		Mesh->SetCanEverAffectNavigation(false);
	}
	auto Fill = [&Layouts](int32 Index, const FLayoutRow* Rows, int32 Count)
	{
		TArray<FTransform>& Out = Layouts[Index];
		Out.Reserve(Count);
		for (int32 Row = 0; Row < Count; ++Row)
		{
			const FLayoutRow& Item = Rows[Row];
			Out.Add(FTransform(FRotator(0.0f, Item.Yaw, 0.0f), FVector(Item.X, Item.Y, 0.0f), FVector(Item.Scale * 10.0f)));
		}
	};
	Fill(0, Layout_tree_default, 4);
	Fill(1, Layout_tree_pineTallB, 4);
	Fill(2, Layout_rock_smallA, 8);
	Fill(3, Layout_rock_smallG, 8);
	Fill(4, Layout_stump_round, 12);
	Fill(5, Layout_grass, 40);
	Fill(6, Layout_flower_redA, 15);
	Fill(7, Layout_flower_yellowA, 15);
	for (int32 Index = 0; Index < DecorMeshCount; ++Index)
	{
		DecorMeshes[Index]->AddInstances(Layouts[Index], false, false, false);
	}
}
