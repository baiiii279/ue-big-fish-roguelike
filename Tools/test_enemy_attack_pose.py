import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Tools" / "enemy_attack_pose_test.cpp"
HEADER = ROOT / "Source" / "BigFishRoguelike" / "Private" / "EnemyAttackPose.h"


def compiler():
    configured = os.environ.get("CXX")
    if configured:
        return configured
    for name in ("g++", "clang++"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def main():
    if not HEADER.is_file():
        print("FAIL missing", HEADER.relative_to(ROOT))
        return 1
    tool = compiler()
    if not tool:
        print("FAIL no C++ compiler; set CXX")
        return 1
    with tempfile.TemporaryDirectory(prefix="enemy_attack_pose_") as tmp:
        binary = Path(tmp) / "enemy_attack_pose_test.exe"
        build = subprocess.run([tool, "-std=c++17", "-O2", str(SOURCE), "-o", str(binary)])
        if build.returncode != 0:
            print("FAIL compile", build.returncode)
            return build.returncode
        run = subprocess.run([str(binary)])
        return run.returncode


if __name__ == "__main__":
    sys.exit(main())
