import os

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "设计", "美术", "音频源")
ROOT = "/Game/Game/Audio"
SFX_DIR = ROOT + "/SFX"
BGM_DIR = ROOT + "/BGM"

SFX = [
    "S_SFX_Shot",
    "S_SFX_Hit",
    "S_SFX_Kill",
    "S_SFX_Hurt",
    "S_SFX_LevelUp",
    "S_SFX_CardConfirm",
    "S_SFX_XPPickup",
    "S_SFX_Button",
    "S_SFX_GptSpawn",
    "S_SFX_ResultWin",
    "S_SFX_ResultLose",
    "S_SFX_HitB",
    "S_SFX_HitC",
    "S_SFX_BladeHit",
    "S_SFX_BossHit",
    "S_SFX_Shockwave",
]
BGM = ["S_BGM_Loop"]


def make_dir(unreal, path):
    if not unreal.EditorAssetLibrary.does_directory_exist(path):
        unreal.EditorAssetLibrary.make_directory(path)


def import_wav(unreal, name, dest):
    src = os.path.join(SRC, name + ".wav")
    if not os.path.isfile(src):
        unreal.log_error("T13IMPORT missing source %s" % src)
        return None
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", src)
    task.set_editor_property("destination_path", dest)
    task.set_editor_property("destination_name", name)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("replace_existing_settings", True)
    task.set_editor_property("automated", True)
    task.set_editor_property("save", True)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    tools.import_asset_tasks([task])
    obj_path = dest + "/" + name
    asset = unreal.EditorAssetLibrary.load_asset(obj_path)
    if asset is None:
        unreal.log_error("T13IMPORT import failed %s" % obj_path)
        return None
    return asset


def main():
    import unreal

    make_dir(unreal, ROOT)
    make_dir(unreal, SFX_DIR)
    make_dir(unreal, BGM_DIR)
    ok = 0
    for name in SFX:
        asset = import_wav(unreal, name, SFX_DIR)
        if asset is not None:
            ok += 1
            unreal.log("T13IMPORT ok %s/%s dur=%.3f sr=%d ch=%d" % (
                SFX_DIR, name,
                asset.get_editor_property("duration"),
                asset.get_editor_property("sample_rate"),
                asset.get_editor_property("num_channels")))
    for name in BGM:
        asset = import_wav(unreal, name, BGM_DIR)
        if asset is not None:
            asset.set_editor_property("looping", True)
            unreal.EditorAssetLibrary.save_loaded_asset(asset)
            ok += 1
            unreal.log("T13IMPORT ok %s/%s looping=%s dur=%.3f" % (
                BGM_DIR, name,
                asset.get_editor_property("looping"),
                asset.get_editor_property("duration")))
    unreal.log("T13IMPORT done ok=%d total=%d" % (ok, len(SFX) + len(BGM)))


if __name__ == "__main__":
    main()
