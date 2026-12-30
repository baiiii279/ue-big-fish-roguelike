import argparse
import os
import subprocess
import sys
from pathlib import Path

from ue_guard import LOCK_WAIT_SECONDS, acquire_automation_lock, release_automation_lock, wait_for_no_unreal_editors

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "BigFishRoguelike.uproject"


def editor_module_artifact(target, platform, root=ROOT, project=PROJECT):
    if target != "BigFishRoguelikeEditor":
        return None
    return root / "Binaries" / platform / ("UnrealEditor-" + project.stem + ".dll")


def remove_stale_editor_module(target, platform, root=ROOT, project=PROJECT):
    module = editor_module_artifact(target, platform, root, project)
    if module and module.exists():
        module.unlink()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", default="BigFishRoguelikeEditor")
    parser.add_argument("--platform", default="Win64")
    parser.add_argument("--config", default="Development")
    parser.add_argument("--ue-root", default=os.environ.get("UE_ROOT", r"D:\UE_5.8"))
    parser.add_argument("--lock-timeout", type=float, default=LOCK_WAIT_SECONDS)
    parser.add_argument("--quiet-timeout", type=float, default=30.0)
    args = parser.parse_args()
    batch = Path(args.ue_root) / "Engine" / "Build" / "BatchFiles" / "Build.bat"
    if not batch.exists():
        print(f"UE build script not found: {batch}", file=sys.stderr)
        return 1
    acquire_automation_lock("build_editor", timeout=args.lock_timeout)
    try:
        remaining = wait_for_no_unreal_editors(args.quiet_timeout)
        if remaining:
            for item in remaining:
                print(f"UnrealEditor is running: pid={item['pid']} {item.get('command', '')}", file=sys.stderr)
            return 1
        remove_stale_editor_module(args.target, args.platform)
        command = [
            str(batch),
            args.target,
            args.platform,
            args.config,
            f"-Project={PROJECT}",
            "-WaitMutex",
            "-FromMsBuild",
        ]
        return subprocess.call(command, cwd=str(ROOT))
    finally:
        release_automation_lock()


if __name__ == "__main__":
    raise SystemExit(main())
