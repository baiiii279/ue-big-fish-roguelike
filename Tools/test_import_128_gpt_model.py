import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import import_128_gpt_model as importer
import gpt_r5_model_check as r5


class FakeMcp:
    def __init__(self):
        self.calls = []

    def call(self, toolset, tool, args, timeout):
        self.calls.append((toolset, tool, args, timeout))
        if tool == "get_default_object":
            blueprint = args["blueprint"]["refPath"]
            package = blueprint.split(".")[0]
            return {"refPath": package + ".Default__" + package.rsplit("/", 1)[-1] + "_C"}
        if tool == "get_components":
            if "BP_EnemyBase" in args["actor"]["refPath"]:
                return [
                    {"refPath": "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase_C:DefaultSceneRoot_GEN_VARIABLE"},
                    {"refPath": "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase_C:Body_GEN_VARIABLE"},
                ]
            return [
                {"refPath": "/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT_C:Body_0_GEN_VARIABLE"},
                {"refPath": "/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT_C:Root"},
                {"refPath": "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase_C:Body_GEN_VARIABLE"},
            ]
        raise AssertionError("unexpected MCP call: %s %s" % (toolset, tool))


def main():
    failures = 0

    def expect(name, condition):
        nonlocal failures
        if not condition:
            print("FAIL", name)
            failures += 1

    manifest = importer.preflight(importer.DEFAULT_SOURCE)
    expect("offline manifest triangle count", manifest["mesh"]["triangles"] == 149999)
    expect("license remains pending", manifest["license_status"] == "pending-confirmation")
    expect("mesh object reference", importer.object_ref("/Game/A/Asset") == "/Game/A/Asset.Asset")

    mcp = FakeMcp()
    template = importer.own_body_template(
        mcp,
        "/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT",
        manifest["import"]["body_template_suffix"],
    )
    expect("selects only the BP_Enemy_GPT own Body template", template.endswith("BP_Enemy_GPT.BP_Enemy_GPT_C:Body_0_GEN_VARIABLE"))
    expect("never returns the BP_EnemyBase template", "BP_EnemyBase" not in template)
    expect("reads the target CDO", mcp.calls[0][2]["blueprint"]["refPath"] == "/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT")

    base_template = importer.own_body_template(mcp, "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase", importer.BASE_BODY_SUFFIX)
    expect("selects the BP_EnemyBase own Body template", base_template.endswith("BP_EnemyBase.BP_EnemyBase_C:Body_GEN_VARIABLE"))
    expect("Base Body suffix differs from the GPT own Body suffix", importer.BASE_BODY_SUFFIX != manifest["import"]["body_template_suffix"])

    old_props = {"StaticMesh": {"refPath": r5.V7_MESH_PACKAGE + ".SM_GPT_Q_Bailong_V7"}, "CastShadow": False}
    expect("preflight accepts the old V7 Body with shadow off", importer.pre_import_problems(old_props) == [])
    migrated = dict(old_props, StaticMesh={"refPath": r5.asset_paths(manifest)["mesh"] + ".SM_GPT_Q_Bailong_R5"})
    expect("preflight rejects a Body that is not on V7 yet", bool(importer.pre_import_problems(migrated)))
    expect("preflight rejects a Body with shadow enabled", bool(importer.pre_import_problems(dict(old_props, CastShadow=True))))
    expect("preflight rejects a Body without an explicit CastShadow", bool(importer.pre_import_problems({"StaticMesh": old_props["StaticMesh"]})))

    print("IMPORT_128_UNIT failures=%d" % failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
