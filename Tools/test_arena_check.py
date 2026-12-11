# -*- coding: utf-8 -*-
"""ADR-0009 与地图完整性检查的可复跑测试。

用法（仓库根目录）：
  python Tools/test_arena_check.py

做法：直接 import check_cleanup.arena_problems，把路径显式传进去。
门禁自身只扫盘上那张真图，这里不经过门禁，也没有能改扫描目标的开关。

夹具：删实例前那份 52898 字节的 L_Arena 对象，在 .git/lfs/objects 里。
取不到就 SKIP，并写明缺什么。
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_cleanup as cc  # noqa: E402

KNOWN_OID = "1117a7deac85bd7c2941f65dc6c540430f07f32455bd75e5792ccbed37bfcfea"
INSTANCE_OFFSET = 27712
INSTANCE_TEXT = "BP_Enemy_Boss_C_0"


def _stdio() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def lfs_object(oid: str) -> Path:
    return ROOT / ".git" / "lfs" / "objects" / oid[:2] / oid[2:4] / oid


def head_oid() -> str:
    try:
        ptr = subprocess.run(
            ["git", "cat-file", "-p", "HEAD:Content/Game/Maps/L_Arena.umap"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        ).stdout
    except OSError:
        return ""
    for line in ptr.splitlines():
        if line.startswith("oid sha256:"):
            return line.split(":", 1)[1].strip()
    return ""


def find_fixture() -> tuple[Path | None, str]:
    for oid in (head_oid(), KNOWN_OID):
        if not oid:
            continue
        p = lfs_object(oid)
        if p.is_file() and cc.PLACED_ENEMY_RE.search(p.read_bytes()):
            return p, "oid %s" % oid[:12]
    base = ROOT / ".git" / "lfs" / "objects"
    if base.is_dir():
        for p in base.rglob("*"):
            if p.is_file() and p.stat().st_size < 200000:
                if cc.PLACED_ENEMY_RE.search(p.read_bytes()):
                    return p, "扫描 .git/lfs/objects 命中"
    return None, ""


def main() -> int:
    _stdio()
    print("test_arena_check start")
    print("arena", cc.ARENA_MAP)

    problems: list[str] = []
    real = cc.ARENA_MAP.read_bytes()

    def case(label: str, path: Path, want_pass: bool, must_contain: tuple[str, ...] = ()) -> None:
        got = cc.arena_problems(path)
        ok = (not got) if want_pass else bool(got)
        print("CASE %-20s -> %s n=%d %s" % (label, "ok" if ok else "MISMATCH", len(got), got[:2]))
        if not ok:
            problems.append("%s 结论不符：期望%s，实际 %s" % (
                label, "PASS" if want_pass else "FAIL", got or "(无问题)"))
        for want in must_contain:
            if not any(want in g for g in got):
                problems.append("%s 的失败理由里没有 %r" % (label, want))

    case("current_map", cc.ARENA_MAP, True)

    fixture, how = find_fixture()
    if fixture is None:
        print("SKIP 找不到夹具：需要 .git/lfs/objects 里那份 52898 字节的 L_Arena 旧对象")
        print("     （HEAD 指针与已知 oid %s 都没命中，也没有更小的可扫描对象）" % KNOWN_OID[:12])
        print("RESULT SKIP")
        return 0
    print("fixture", fixture, "(%s)" % how)
    case("fixture_instance", fixture, False, (INSTANCE_TEXT, "offset %d" % INSTANCE_OFFSET))

    with tempfile.TemporaryDirectory(prefix="arena-cases-") as td:
        tdp = Path(td)

        empty = tdp / "empty.umap"
        empty.write_bytes(b"")
        case("empty_0B", empty, False, ("小于地图下限",))

        trunc = tdp / "truncated.umap"
        trunc.write_bytes(real[:1024])
        case("truncated_1KB", trunc, False, ("小于地图下限", "尾部魔数"))

        garbage = tdp / "garbage.umap"
        garbage.write_bytes(bytes(range(256)) * 4)
        case("garbage_1KB", garbage, False, ("小于地图下限", "头部魔数"))

        pointer = tdp / "pointer.umap"
        pointer.write_text(
            "version https://git-lfs.github.com/spec/v1\n"
            "oid sha256:%s\nsize 50762\n" % KNOWN_OID,
            encoding="utf-8",
        )
        case("lfs_pointer", pointer, False, ("小于地图下限", "头部魔数"))

        lower = tdp / "lowercase.umap"
        lower.write_bytes(real[:-4] + b"bp_enemy_boss_c_7" + real[-4:])
        case("lowercase_instance", lower, False, ("bp_enemy_boss_c_7",))

        cls_only = tdp / "class_only.umap"
        cls_only.write_bytes(
            real[:-4] + b"/Game/Game/Enemies/BP_Enemy_Boss.BP_Enemy_Boss_C\0" + real[-4:]
        )
        case("class_name_only", cls_only, True)

        link = tdp / "linked.umap"
        try:
            link.symlink_to(cc.ARENA_MAP)
        except OSError as exc:
            print("SKIP symlink 用例：本机不允许建符号链接（%s）" % str(exc)[:80])
        else:
            case("symlink_map", link, False, ("符号链接",))

    print("-" * 60)
    if problems:
        for text in problems:
            print("FAIL", text)
        print("RESULT FAIL problems=%d" % len(problems))
        return 1
    print("六种坏输入全部判红且理由对得上；现盘真图与只带类名的样本通过")
    print("RESULT PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
