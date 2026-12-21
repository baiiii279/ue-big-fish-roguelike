# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import balance_model as B
import formal_defaults as F
import gen_123_gpt_skill_meshes as GM
import gpt_skill_check as GSC
import gpt_skill_gate as GATE
import gpt_skill_pie as PIE
import setup_123_gpt_skills as S
import spawn_pacing_check as SPC
import verify_gate as V

NUMERIC = tuple(GSC.MODEL_FIELDS) + tuple(GSC.EXTRA_DOUBLE_FIELDS)
EXTRA_VALUES = {
    'GptFanSpreadDeg': 60.0,
    'GptFanProjectileSpeed': 550.0,
    'GptFanProjectileRange': 1800.0,
    'GptFanProjectileRadius': 30.0,
    'GptSkillRecover': 0.4,
    'GptSummonWindup': 0.8,
    'GptSummonRadius': 180.0,
}
KNOWN_CONFLICTS = {'GptMaxHealth', 'GrokMaxHealth', 'GrokChargeDamage', 'MidBossMaxHealth'}


def main() -> int:
    passed = 0
    problems: list[str] = []

    def check(ok, label):
        nonlocal passed
        if ok:
            passed += 1
            print('PASS ' + label)
        else:
            problems.append(label)
            print('FAIL ' + label)

    check(len(NUMERIC) == 22 and len(set(NUMERIC)) == 22, 'GPT 技能数值字段恰好 22 个')
    check(set(NUMERIC) <= set(F.FORMAL_CFG), '22 个数值字段全部在 FORMAL_CFG')
    check(set(F.FORMAL_CLASS_CFG) == set(GSC.EXTRA_CLASS_FIELDS), 'FORMAL_CLASS_CFG 恰好 3 个对象引用字段')
    check(not (set(F.FORMAL_CFG) & set(F.FORMAL_CLASS_CFG)), '数值与对象引用字段集合不相交')
    check(V.config_member_names() == set(F.FORMAL_CFG) | set(F.FORMAL_CLASS_CFG), 'verify_gate 成员白名单等于数值+对象引用并集')
    check(set(GSC.EXTRA_CLASS_FIELDS) <= V.config_member_names(), 'verify_gate 成员白名单接受 3 个对象引用字段')
    check(all(S._num_eq(F.FORMAL_CFG[name], EXTRA_VALUES[name]) for name in EXTRA_VALUES), '7 个实现建议值写入 FORMAL_CFG')
    balance = json.loads((TOOLS / 'balance_r5.json').read_text(encoding='utf-8'))['config']
    check(all(name in balance and S._num_eq(balance[name], F.FORMAL_CFG[name]) for name in NUMERIC), 'balance_r5.json 对 22 个数值字段与 FORMAL_CFG 一致')
    check(all(name in balance for name in EXTRA_VALUES), '7 个实现建议值已补进 balance_r5.json config')
    check('GptFanSpreadDeg' in (TOOLS / 'balance_r5_report.md').read_text(encoding='utf-8') and 'GptSummonRadius' in (TOOLS / 'balance_r5_report.md').read_text(encoding='utf-8'), 'balance_r5_report.md 列出新增实现字段')
    drift = B.formal_drift(B.load_baseline())
    check({row['field'] for row in drift} == KNOWN_CONFLICTS, '模型与正式默认只保留 4 个既有冲突，未被静默改掉: %s' % sorted(row['field'] for row in drift))
    check((TOOLS / 'balance_r5_report.md').read_text(encoding='utf-8') == B.render_report(B.load_baseline()), 'balance_r5_report.md 可由当前基线逐字重算')
    check(SPC.check_formal()['ok'], 'spawn_pacing_check 冻结的 FORMAL_CFG 指纹已同步')
    check(all(str(F.FORMAL_CLASS_CFG[name]).endswith('_C') and '.Default__' in str(F.FORMAL_CLASS_CFG[name]) for name in GSC.EXTRA_CLASS_FIELDS), '3 个类字段默认值是 CDO 对象路径')
    check(all(S.CLASS_TARGETS[name]['object_class'] == S.UOBJECT_CLASS for name in GSC.EXTRA_CLASS_FIELDS), '3 个字段是 UObject 对象引用，避免 Actor 类型 CDO 不可写')
    specs = S.build_specs()
    check(len(specs) == 25 and len(S.numeric_specs()) == 22 and len(S.class_specs()) == 3, 'setup_123 build_specs 25=22+3')
    check(all(S._num_eq(spec['value'], F.FORMAL_CFG[spec['name']]) for spec in S.numeric_specs()), 'setup_123 数值 spec 全部取 FORMAL_CFG')
    check(all(spec['value'] == F.FORMAL_CLASS_CFG[spec['name']] for spec in S.class_specs()), 'setup_123 对象引用 spec 取 FORMAL_CLASS_CFG')
    setup_source = Path(S.__file__).read_text(encoding='utf-8')
    check('save_assets(self.m, [])' not in setup_source, 'setup_123 不包含 save_assets 空列表调用')
    check(not any(token in setup_source for token in ('save_assets(self.m, [PROJECTILE_BP', 'save_assets(self.m, [WARNING_BP', 'save_assets(self.m, [CFG_BP')), 'setup_123 不再把对象路径传给 save_assets')
    check('save_only([CFG_ASSET]' in setup_source and 'save_only([PROJECTILE_ASSET]' in setup_source and 'save_only([WARNING_ASSET]' in setup_source, 'setup_123 只用包路径保存显式资产')
    check(not any(token in setup_source for token in ('is_dirty(self.m, PROJECTILE_BP', 'is_dirty(self.m, WARNING_BP')), 'setup_123 不再把对象路径传给 is_dirty')
    check('add_object_variable' in setup_source and 'Default__BP_EnemyProjectile_C' in setup_source and 'Default__BP_GptSkillWarning_C' in setup_source and 'Default__BP_Enemy_Normal_C' in setup_source, 'setup_123 准备 3 个对象引用字段和 CDO 默认对象')
    check('OnGptWarningStarted' in S.WARNING_EVENT_GRAPH_PENDING, '事件图未自动化前仍输出明确 PENDING')
    check(GM.geometry_problems() == [] and GM.file_problems() == [], '预警网格几何与源 OBJ 离线自检通过')
    check(len(GM.build_meshes()[GM.FAN_NAME].faces) == 24 and len(GM.build_meshes()[GM.LANE_NAME].faces) == 2, '扇形 24 三角 / 冲锋条 2 三角')
    check(GATE.source_problems() == [], 'gpt_skill_gate 离线源检查通过')
    check(S.self_check() == 0, 'setup_123 --self-check 通过')
    check(GSC.main() == 0, 'gpt_skill_check 通过')
    check(PIE._shape('EGptSkillWarningShape::Fan') == 'Fan' and PIE._shape(2) == 'Summon', 'PIE 草稿 shape 解析')
    check(PIE._rot2((1.0, 0.0, 0.0), 90.0)[0] < 1e-6 and abs(PIE._rot2((1.0, 0.0, 0.0), 90.0)[1] - 1.0) < 1e-6, 'PIE 草稿扇形方向旋转辅助函数')
    cpp = (TOOLS.parent / 'Source' / 'BigFishRoguelike' / 'Private' / 'BigFishRunLibrary.cpp').read_text(encoding='utf-8')
    reader = GSC.block(GSC.skill_section(cpp), 'UClass* ReadGptClass(')
    check('FObjectPropertyBase' in reader and 'Cast<UClass>(Object)' in reader and 'Object->GetClass()' in reader, 'C++ ReadGptClass 保留类引用并加入对象引用回退')
    print('TEST_123_GPT_SKILLS %d PASS / %d FAIL' % (passed, len(problems)))
    for item in problems:
        print('PROBLEM ' + item)
    return 0 if not problems else 1


if __name__ == '__main__':
    raise SystemExit(main())
