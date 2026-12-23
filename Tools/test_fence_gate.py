# -*- coding: utf-8 -*-
"""#140 围栏几何判据离线自检：网格包围盒 + 实例矩阵求世界 AABB。"""
from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from round2_gate import fence_geometry_problems, fence_instance_bounds  # noqa: E402

MESH = (-5.0, 4.3, -0.5, 5.0, 5.0, 2.950273036956787)


def row(x, y, yaw, scale=20.0):
    r = math.radians(yaw)
    c = math.cos(r)
    s = math.sin(r)
    return {
        "transform": {
            "xPlane": {"w": 0.0, "x": scale * c, "y": scale * s, "z": 0.0},
            "yPlane": {"w": 0.0, "x": -scale * s, "y": scale * c, "z": 0.0},
            "zPlane": {"w": 0.0, "x": 0.0, "y": 0.0, "z": scale},
            "wPlane": {"w": 1.0, "x": x, "y": y, "z": 0.0},
        }
    }


def layout(yaw_flip=True, inset=3900.0):
    rows = []
    for i in range(40):
        along = -3900.0 + 200.0 * i
        rows.append(row(along, inset, 0.0))
    for i in range(40):
        along = -3900.0 + 200.0 * i
        rows.append(row(along, -inset, 180.0))
    for i in range(40):
        along = -3900.0 + 200.0 * i
        rows.append(row(inset, along, -90.0 if yaw_flip else 90.0))
    for i in range(40):
        along = -3900.0 + 200.0 * i
        rows.append(row(-inset, along, 90.0 if yaw_flip else -90.0))
    return rows


def old_layout():
    rows = []
    for i in range(40):
        along = -3900.0 + 200.0 * i
        rows.append(row(along, 4000.0, 0.0))
    for i in range(40):
        along = -3900.0 + 200.0 * i
        rows.append(row(along, -4000.0, 180.0))
    for i in range(40):
        along = -3900.0 + 200.0 * i
        rows.append(row(4000.0, along, 90.0))
    for i in range(40):
        along = -3900.0 + 200.0 * i
        rows.append(row(-4000.0, along, -90.0))
    return rows


def has(problems, needle):
    return any(needle in p for p in problems)


def main():
    problems = []
    def check(label, ok, detail=""):
        print("CASE %-28s -> %s %s" % (label, "ok" if ok else "MISMATCH", detail))
        if not ok:
            problems.append(label + (" :: " + detail if detail else ""))

    north = fence_instance_bounds(row(-3900.0, 3900.0, 0.0), MESH)
    check("north_aabb", all(abs(a - b) < 0.01 for a, b in zip(north, (-4000.0, 3986.0, -3800.0, 4000.0))), str(north))
    south = fence_instance_bounds(row(3900.0, -3900.0, 180.0), MESH)
    check("south_aabb", all(abs(a - b) < 0.01 for a, b in zip(south, (3800.0, -4000.0, 4000.0, -3986.0))), str(south))
    east = fence_instance_bounds(row(3900.0, -3900.0, -90.0), MESH)
    check("east_aabb_flipped", all(abs(a - b) < 0.01 for a, b in zip(east, (3986.0, -4000.0, 4000.0, -3800.0))), str(east))
    west = fence_instance_bounds(row(-3900.0, 3900.0, 90.0), MESH)
    check("west_aabb_flipped", all(abs(a - b) < 0.01 for a, b in zip(west, (-4000.0, 3800.0, -3986.0, 4000.0))), str(west))

    good_problems, good = fence_geometry_problems(layout(), MESH)
    check("good_layout", not good_problems and good["count"] == 160 and all(v == 40 for v in good["sides"].values()) and good["outside"] == 0 and abs(good["max_abs"] - 4000.0) < 0.01, str(good_problems or good))

    bad_problems, bad = fence_geometry_problems(old_layout(), MESH)
    check("old_layout_red", has(bad_problems, "越出边界") and has(bad_problems, "未贴齐边界") and bad["outside"] == 80, "; ".join(bad_problems[:4]))

    rows = layout()
    del rows[100]
    missing_problems, missing = fence_geometry_problems(rows, MESH)
    check("missing_one", has(missing_problems, "段数=39") and has(missing_problems, "有缝或重叠") and missing["sides"]["east"] == 39, "; ".join(missing_problems[:3]))

    rows = layout()
    for i in range(40):
        rows[i] = row(-3900.0 + 200.0 * i, 3850.0, 0.0)
    flush_problems, _ = fence_geometry_problems(rows, MESH)
    check("not_flush", has(flush_problems, "木栅 north 外沿=3950.00 未贴齐边界"), "; ".join(flush_problems[:3]))

    rows = layout()
    rows[80] = row(3900.0, -3900.0 + 50.0, -90.0)
    gap_problems, _ = fence_geometry_problems(rows, MESH)
    check("shifted_along", has(gap_problems, "有缝或重叠") and has(gap_problems, "间距不一致"), "; ".join(gap_problems[:3]))

    rows = layout()
    rows[39] = row(3900.0 - 50.0, 3900.0, 0.0)
    end_problems, _ = fence_geometry_problems(rows, MESH)
    check("along_end_short", has(end_problems, "沿墙") and has(end_problems, "未覆盖到边界"), "; ".join(end_problems[:3]))

    if problems:
        for p in problems:
            print("FAIL", p)
        print("RESULT FAIL problems=%d" % len(problems))
        return 1
    print("RESULT PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())