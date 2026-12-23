import unreal

CONFIG_PATH = "/Game/Game/Data/BP_GameConfig"
CONFIG_CLASS_PATH = "/Game/Game/Data/BP_GameConfig.BP_GameConfig_C"

bp = unreal.load_asset(CONFIG_PATH)
if not bp:
    raise RuntimeError("BP_GameConfig not found")

blueprint_library = unreal.BlueprintEditorLibrary
existing = {str(name) for name in blueprint_library.list_member_variable_names(bp, False)}

double_type = blueprint_library.get_member_variable_type(bp, "GemPickupRadius")
factor_type = blueprint_library.get_member_variable_type(bp, "TowerBladeDamageScale1")

new_double_fields = ["GemAttractRadius", "GemHomingSpeed"]
new_factor_fields = ["TowerBladeCooldownFactor%d" % index for index in range(1, 9)]

for field in new_double_fields:
    if field not in existing:
        if not blueprint_library.add_member_variable(bp, field, double_type):
            raise RuntimeError("failed to add %s" % field)
        print("ADDED", field)

for field in new_factor_fields:
    if field not in existing:
        if not blueprint_library.add_member_variable(bp, field, factor_type):
            raise RuntimeError("failed to add %s" % field)
        print("ADDED", field)

compiled = blueprint_library.compile_blueprint(bp)
print("COMPILED", compiled)
if not compiled:
    raise RuntimeError("BP_GameConfig did not compile")

config_class = unreal.load_class(None, CONFIG_CLASS_PATH)
config_cdo = unreal.get_default_object(config_class)
if not config_cdo:
    raise RuntimeError("BP_GameConfig CDO not found")

values = {
    "GemAttractRadius": 140.0,
    "GemHomingSpeed": 180.0,
    "TowerBladeCooldownFactor1": 17.543859649122806,
    "TowerBladeCooldownFactor2": 24.390243902439025,
    "TowerBladeCooldownFactor3": 30.303030303030305,
    "TowerBladeCooldownFactor4": 33.333333333333336,
    "TowerBladeCooldownFactor5": 40.0,
    "TowerBladeCooldownFactor6": 50.0,
    "TowerBladeCooldownFactor7": 50.0,
    "TowerBladeCooldownFactor8": 50.0,
    "TowerBladeDamageScale1": 1.0,
    "TowerBladeDamageScale2": 1.0,
    "TowerBladeDamageScale3": 1.0,
    "TowerBladeDamageScale4": 1.0,
    "TowerBladeDamageScale5": 1.0,
    "TowerBladeDamageScale6": 1.0,
    "TowerBladeDamageScale7": 1.0,
    "TowerBladeDamageScale8": 1.0
}
for field, value in values.items():
    config_cdo.set_editor_property(field, value)

saved = unreal.EditorAssetLibrary.save_loaded_asset(bp, False)
print("SAVED", saved)
if not saved:
    raise RuntimeError("BP_GameConfig save failed")

for field in ("GemAttractRadius", "GemHomingSpeed", "TowerBladeCooldownFactor1", "TowerBladeCooldownFactor8", "TowerBladeDamageScale1"):
    print("VALUE", field, config_cdo.get_editor_property(field))
