import io
import json
import shutil
import sys
import tempfile
import tokenize
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import whale_weapon_candidate_check as check

PASS = []
FAIL = []


def run(name, fn):
    try:
        fn()
        PASS.append(name)
        print("PASS " + name, flush=True)
    except Exception as exc:
        FAIL.append((name, exc))
        print("FAIL %s: %r" % (name, exc), flush=True)


def assert_true(condition, message):
    if not condition:
        raise AssertionError(message)


def failed_names(report):
    return [item["name"] for item in report.failures]


def make_copy():
    holder = tempfile.TemporaryDirectory()
    target = Path(holder.name) / "candidate"
    shutil.copytree(check.CANDIDATE_DIR, target)
    return holder, target


def test_active_references_keep_old_shapes():
    for rel, digest in check.ACTIVE_HASHES.items():
        path = check.ROOT / rel
        assert_true(path.is_file(), "missing active reference " + rel)
        assert_true(check.sha256(path) == digest, "active asset drift: " + rel)
    scythe = check.load_obj(check.ACTIVE_OBJ)
    lo, hi = check.mesh_bounds(scythe)
    assert_true(np.allclose(lo, check.BLADE_EXPECTED_MIN, atol=0.11), "scythe min drift %s" % lo)
    assert_true(np.allclose(hi, check.BLADE_EXPECTED_MAX, atol=0.11), "scythe max drift %s" % hi)
    assert_true(check.corridor_probe(scythe)["hits"] > 0, "active scythe handle not detected")
    bullet = check.load_obj(check.ACTIVE_BULLET_OBJ)
    lo, hi = check.mesh_bounds(bullet)
    assert_true(np.allclose(lo, check.PROJECTILE_EXPECTED_MIN, atol=0.11), "bullet min drift %s" % lo)
    assert_true(np.allclose(hi, check.PROJECTILE_EXPECTED_MAX, atol=0.11), "bullet max drift %s" % hi)
    assert_true(not check.blade_shape_checks(scythe)["ok"], "active scythe must not pass whale-tail checks")
    assert_true(not check.projectile_shape_checks(bullet)["ok"], "active bullet must not pass whale checks")


def test_candidate_passes_all_checks():
    report = check.validate(check.CANDIDATE_DIR)
    if report.failures:
        print(report.text())
    assert_true(not report.failures, "%d checks failed: %s" % (len(report.failures), failed_names(report)[:10]))
    print("  %d checks passed" % len(report.items))


def test_replacing_blade_with_old_scythe_is_rejected():
    holder, target = make_copy()
    try:
        shutil.copyfile(check.ACTIVE_OBJ, target / "SM_WhaleTailBlade_Candidate.obj")
        report = check.validate(target, require_sums=False)
        names = failed_names(report)
        assert_true(any(("fluke" in name) or ("fork" in name) for name in names), "old scythe not rejected by whale-tail checks: %s" % names[:8])
    finally:
        holder.cleanup()


def test_replacing_projectile_with_old_bullet_is_rejected():
    holder, target = make_copy()
    try:
        shutil.copyfile(check.ACTIVE_BULLET_OBJ, target / "SM_WhaleProjectile_Candidate.obj")
        report = check.validate(target, require_sums=False)
        names = failed_names(report)
        assert_true(any(("fluke" in name) or ("whale projectile" in name) for name in names), "old bullet not rejected by whale checks: %s" % names[:8])
    finally:
        holder.cleanup()


def test_scaled_footprint_is_rejected():
    holder, target = make_copy()
    try:
        obj = target / "SM_WhaleTailBlade_Candidate.obj"
        lines = []
        for line in obj.read_text(encoding="utf-8").splitlines():
            if line.startswith("v "):
                parts = line.split()
                lines.append("v %.4f %s %s" % (float(parts[1]) * 1.05, parts[2], parts[3]))
            else:
                lines.append(line)
        obj.write_text("\n".join(lines) + "\n", encoding="utf-8")
        report = check.validate(target, require_sums=False)
        names = failed_names(report)
        assert_true(any("max matches active SM_Scythe" in name for name in names), "scaled blade not rejected: %s" % names[:8])
    finally:
        holder.cleanup()


def test_shifted_pivot_is_rejected():
    holder, target = make_copy()
    try:
        obj = target / "SM_WhaleProjectile_Candidate.obj"
        lines = []
        for line in obj.read_text(encoding="utf-8").splitlines():
            if line.startswith("v "):
                parts = line.split()
                lines.append("v %s %s %s" % (parts[1], parts[2], "%.4f" % (float(parts[3]) + 3.0)))
            else:
                lines.append(line)
        obj.write_text("\n".join(lines) + "\n", encoding="utf-8")
        report = check.validate(target, require_sums=False)
        names = failed_names(report)
        assert_true(any("max matches active SM_Bullet" in name for name in names), "shifted projectile not rejected: %s" % names[:8])
    finally:
        holder.cleanup()


def test_blank_texture_is_rejected():
    holder, target = make_copy()
    try:
        Image.new("RGB", (1024, 1024), (128, 128, 128)).save(target / "T_WhaleProjectile_Candidate_BaseColor.png")
        report = check.validate(target, require_sums=False)
        names = failed_names(report)
        assert_true("projectile basecolor non-empty and colour rich" in names, "blank texture not rejected: %s" % names[:8])
    finally:
        holder.cleanup()


def test_missing_preview_is_rejected():
    holder, target = make_copy()
    try:
        (target / "预览" / "04_whale_tail_formation_2_3_4_topdown.png").unlink()
        report = check.validate(target, require_sums=False)
        names = failed_names(report)
        assert_true("exists 预览/04_whale_tail_formation_2_3_4_topdown.png" in names, "missing formation preview not rejected: %s" % names[:8])
    finally:
        holder.cleanup()


def test_manifest_hash_tamper_is_rejected():
    holder, target = make_copy()
    try:
        path = target / "candidate_manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["assets"]["blade_obj"]["sha256"] = "0" * 64
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report = check.validate(target, require_sums=False)
        names = failed_names(report)
        assert_true("asset sha256 blade_obj" in names, "manifest hash tamper not rejected: %s" % names[:8])
    finally:
        holder.cleanup()


def test_old_crescent_object_name_is_rejected():
    holder, target = make_copy()
    try:
        obj = target / "SM_WhaleProjectile_Candidate.obj"
        text = obj.read_text(encoding="utf-8").replace("o SM_WhaleProjectile_Candidate", "o SM_CrescentBlade_Candidate")
        obj.write_text(text, encoding="utf-8")
        report = check.validate(target, require_sums=False)
        names = failed_names(report)
        assert_true(any("single object name SM_WhaleProjectile_Candidate" in name for name in names), "crescent object name not rejected: %s" % names[:8])
    finally:
        holder.cleanup()


def test_clean_copy_passes_and_sums_guard_files():
    holder, target = make_copy()
    try:
        report = check.validate(target, require_sums=False)
        assert_true(not report.failures, "clean copy has unrelated failures: %s" % failed_names(report)[:6])
        count = check.write_sums(target)
        assert_true(count >= 15, "too few files hashed: %d" % count)
        report = check.validate(target, require_sums=True)
        assert_true(not report.failures, "checksummed copy failed: %s" % failed_names(report)[:6])
        (target / "预览" / "README.md").write_text("tampered\n", encoding="utf-8")
        report = check.validate(target, require_sums=True)
        assert_true("SHA256SUMS.txt covers and matches every candidate file" in failed_names(report), "checksum tamper not rejected")
    finally:
        holder.cleanup()


def test_no_comments_in_tool_sources():
    for name in ("gen_whale_weapon_candidates.py", "whale_weapon_candidate_check.py", "render_whale_weapon_previews.py", "test_whale_weapon_candidate_check.py"):
        path = Path(__file__).resolve().parent / name
        assert_true(path.is_file(), "missing tool " + name)
        source = path.read_text(encoding="utf-8")
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        comments = [token for token in tokens if token.type == tokenize.COMMENT]
        assert_true(not comments, "%s has comments: %s" % (name, [token.start for token in comments][:3]))


def main():
    run("active weapon references keep their old shapes", test_active_references_keep_old_shapes)
    run("candidate passes every offline check", test_candidate_passes_all_checks)
    run("replacing the blade with the old scythe is rejected", test_replacing_blade_with_old_scythe_is_rejected)
    run("replacing the projectile with the old bullet is rejected", test_replacing_projectile_with_old_bullet_is_rejected)
    run("scaled footprint is rejected", test_scaled_footprint_is_rejected)
    run("shifted pivot is rejected", test_shifted_pivot_is_rejected)
    run("blank basecolor is rejected", test_blank_texture_is_rejected)
    run("missing formation preview is rejected", test_missing_preview_is_rejected)
    run("manifest hash tamper is rejected", test_manifest_hash_tamper_is_rejected)
    run("old crescent object naming is rejected", test_old_crescent_object_name_is_rejected)
    run("clean copy passes and checksums guard files", test_clean_copy_passes_and_sums_guard_files)
    run("tool sources carry no comments", test_no_comments_in_tool_sources)
    print("SUMMARY pass=%d fail=%d" % (len(PASS), len(FAIL)))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
