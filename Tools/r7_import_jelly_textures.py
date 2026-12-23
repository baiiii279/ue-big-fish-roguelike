import unreal

DESTINATION = "/Game/Game/UI/Jelly"
SOURCES = [
    (r"D:\Projects\BigFishRoguelike-Clean\docs\design\menu-r7-ui\jelly_background.png", "T_JellyMenuBackground"),
    (r"D:\Projects\BigFishRoguelike-Clean\docs\design\menu-r7-ui\jelly_mascot.png", "T_JellyMascot"),
]

assets = unreal.AssetToolsHelpers.get_asset_tools()
for source, name in SOURCES:
    task = unreal.AssetImportTask()
    task.filename = source
    task.destination_path = DESTINATION
    task.destination_name = name
    task.replace_existing = True
    task.automated = True
    task.save = True
    task.factory = unreal.TextureFactory()
    assets.import_asset_tasks([task])
    texture = unreal.load_asset(DESTINATION + "/" + name)
    if not texture:
        raise RuntimeError("texture import failed: " + name)
    texture.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
    unreal.EditorAssetLibrary.save_loaded_asset(texture, False)
    print("IMPORTED", name)
