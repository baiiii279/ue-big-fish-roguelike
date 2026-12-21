# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import formal_defaults as F
import gpt_skill_check as GSC

NUMERIC_FIELDS = tuple(GSC.MODEL_FIELDS) + tuple(GSC.EXTRA_DOUBLE_FIELDS)
CLASS_FIELDS = tuple(GSC.EXTRA_CLASS_FIELDS)
CFG_BP = F.CFG_ASSET + '.BP_GameConfig'
UOBJECT_CLASS = '/Script/CoreUObject.Object'


def _num_eq(actual, expected) -> bool:
    try:
        return abs(float(actual) - float(expected)) <= 1e-3
    except (TypeError, ValueError):
        return False


def source_problems() -> list[str]:
    problems: list[str] = []
    for name in NUMERIC_FIELDS:
        if name not in F.FORMAL_CFG:
            problems.append('FORMAL_CFG 缺 GPT 技能数值字段 %s' % name)
    for name in CLASS_FIELDS:
        if name not in F.FORMAL_CLASS_CFG:
            problems.append('FORMAL_CLASS_CFG 缺对象引用字段 %s' % name)
        else:
            value = str(F.FORMAL_CLASS_CFG.get(name) or '')
            if '.Default__' not in value or not value.endswith('_C'):
                problems.append('FORMAL_CLASS_CFG.%s 不是 CDO 对象路径: %r' % (name, value))
    payload = json.loads((ROOT / 'Tools' / 'balance_r5.json').read_text(encoding='utf-8')).get('config', {})
    for name in NUMERIC_FIELDS:
        if name not in payload:
            problems.append('balance_r5.json 缺 GPT 技能数值字段 %s' % name)
        elif name in F.FORMAL_CFG and not _num_eq(payload[name], F.FORMAL_CFG[name]):
            problems.append('balance_r5.json.%s=%s，FORMAL_CFG=%s' % (name, payload[name], F.FORMAL_CFG[name]))
    try:
        import setup_123_gpt_skills as S
        for name in CLASS_FIELDS:
            target = S.CLASS_TARGETS.get(name) or {}
            if target.get('object_class') != UOBJECT_CLASS:
                problems.append('setup_123.CLASS_TARGETS.%s.object_class 必须是 %s' % (name, UOBJECT_CLASS))
            if target.get('value') != F.FORMAL_CLASS_CFG.get(name):
                problems.append('setup_123.CLASS_TARGETS.%s 与 FORMAL_CLASS_CFG 不一致' % name)
    except Exception as exc:
        problems.append('导入 setup_123_gpt_skills 失败: %s' % str(exc)[:180])
    return problems


def config_check(mcp) -> list[str]:
    problems = source_problems()
    from mcp_ue import TS_BP, TS_OBJECT, get_props, unwrap

    try:
        raw_names = unwrap(mcp.call(TS_BP, 'list_variables', {'blueprint': {'refPath': CFG_BP}}, 120)) or []
    except Exception as exc:
        return problems + ['BP_GameConfig list_variables 失败: %s' % str(exc)[:180]]
    names = [n if isinstance(n, str) else str(n.get('name', '')) for n in raw_names]
    expected = set(NUMERIC_FIELDS) | set(CLASS_FIELDS)
    for name in sorted(expected - set(names)):
        problems.append('BP_GameConfig 缺 GPT 技能字段 %s' % name)
    if any(name not in names for name in NUMERIC_FIELDS):
        print('GPT_SKILL_GATE config_fields=25 problems=%d' % len(problems), flush=True)
        return problems
    got = get_props(mcp, {'refPath': F.CFG_CDO}, list(NUMERIC_FIELDS))
    if not isinstance(got, dict):
        got = {}
    bad = []
    for name in NUMERIC_FIELDS:
        if name not in got:
            problems.append('BP_GameConfig.%s 读不到' % name)
        elif not _num_eq(got.get(name), F.FORMAL_CFG[name]):
            bad.append('%s=%s want=%s' % (name, got.get(name), F.FORMAL_CFG[name]))
    if bad:
        problems.append('GPT 技能数值回读不符: ' + '; '.join(bad))
    class_got = get_props(mcp, {'refPath': F.CFG_CDO}, list(CLASS_FIELDS))
    if not isinstance(class_got, dict):
        class_got = {}
    for name in CLASS_FIELDS:
        keyword = str(F.FORMAL_CLASS_CFG.get(name, '')).rsplit('.', 1)[-1]
        if not keyword or keyword not in json.dumps(class_got.get(name), ensure_ascii=False):
            problems.append('BP_GameConfig.%s 默认对象不含 %s: %s' % (name, keyword, json.dumps(class_got.get(name), ensure_ascii=False)[:160]))
    try:
        schema = unwrap(mcp.call(TS_OBJECT, 'list_properties', {'instance': {'refPath': F.CFG_CDO}}, 120)) or {}
        if not isinstance(schema, dict):
            schema = {}
        low = {str(k).lower(): v for k, v in schema.items()}
        for name in CLASS_FIELDS:
            entry = low.get(name.lower())
            title = str((entry or {}).get('title') or '') if isinstance(entry, dict) else ''
            if title != UOBJECT_CLASS:
                problems.append('BP_GameConfig.%s 类型=%r，应为 UObject 对象引用 %s' % (name, title, UOBJECT_CLASS))
    except Exception as exc:
        problems.append('BP_GameConfig list_properties 失败: %s' % str(exc)[:180])
    print('GPT_SKILL_GATE config_fields=25 problems=%d' % len(problems), flush=True)
    return problems


if __name__ == '__main__':
    items = source_problems()
    for item in items:
        print('FAIL ' + item)
    print('GPT_SKILL_GATE source problems=%d' % len(items))
    raise SystemExit(1 if items else 0)
