import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".githooks" / "pre-push"
sys.path.insert(0, str(ROOT / "Tools"))
import build_editor


def find_sh():
    executable = shutil.which("sh")
    if executable:
        return executable
    git = shutil.which("git")
    if git:
        git_root = Path(git).resolve().parents[1]
        for candidate in (git_root / "bin" / "sh.exe", git_root / "usr" / "bin" / "sh.exe"):
            if candidate.exists():
                return str(candidate)
    raise AssertionError("sh executable not found")


def sh_path(path, executable):
    if os.name != "nt":
        return str(path)
    return subprocess.run(
        [executable, "-c", 'cygpath -u "$1"', "path", str(path)],
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip()


def run_hook(lines, fake_exit=0):
    folder = tempfile.TemporaryDirectory()
    root = Path(folder.name)
    bin_dir = root / "bin"
    bin_dir.mkdir()
    args_log = root / "git_args.txt"
    stdin_log = root / "git_stdin.txt"
    fake_git = bin_dir / "git"
    fake_git.write_text(
        "#!/bin/sh\n"
        "printf '%s\\n' \"$@\" > \"$FAKE_GIT_ARGS\"\n"
        "cat > \"$FAKE_GIT_STDIN\"\n"
        "exit \"$FAKE_GIT_EXIT\"\n",
        encoding="utf-8",
        newline="\n",
    )
    fake_git.chmod(fake_git.stat().st_mode | stat.S_IEXEC)
    env = os.environ.copy()
    env["FAKE_GIT_ARGS"] = str(args_log)
    env["FAKE_GIT_STDIN"] = str(stdin_log)
    env["FAKE_GIT_EXIT"] = str(fake_exit)
    executable = find_sh()
    env["FAKE_BIN"] = sh_path(bin_dir, executable)
    env["HOOK"] = sh_path(HOOK, executable)
    result = subprocess.run(
        [
            executable,
            "-c",
            'PATH="$FAKE_BIN:$PATH"; export PATH; exec "$HOOK" "$@"',
            "pre-push",
            "origin",
            "https://example.invalid/repo.git",
        ],
        input="".join(lines),
        text=True,
        capture_output=True,
        env=env,
    )
    args = args_log.read_text(encoding="utf-8").splitlines() if args_log.exists() else []
    hook_stdin = stdin_log.read_text(encoding="utf-8") if stdin_log.exists() else None
    folder.cleanup()
    return result, args, hook_stdin


def test_pre_push_blocks_main():
    result, args, hook_stdin = run_hook([
        "refs/heads/feature 1111111111111111111111111111111111111111 refs/heads/main 2222222222222222222222222222222222222222\n"
    ])
    assert result.returncode != 0, result
    assert "Direct pushes to main are blocked" in result.stderr, result.stderr
    assert args == [] and hook_stdin is None


def test_pre_push_delegates_lfs():
    lines = [
        "refs/heads/feature 1111111111111111111111111111111111111111 refs/heads/feature 2222222222222222222222222222222222222222\n"
    ]
    result, args, hook_stdin = run_hook(lines)
    assert result.returncode == 0, result
    assert args == ["lfs", "pre-push", "origin", "https://example.invalid/repo.git"], args
    assert hook_stdin == "".join(lines)


def test_pre_push_propagates_lfs_failure():
    result, args, hook_stdin = run_hook([
        "refs/heads/feature 1111111111111111111111111111111111111111 refs/heads/feature 2222222222222222222222222222222222222222\n"
    ], fake_exit=7)
    assert result.returncode == 7, result
    assert args[:2] == ["lfs", "pre-push"], args
    assert hook_stdin is not None


def test_build_editor_removes_stale_editor_module():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        project = root / "BigFishRoguelike.uproject"
        module = build_editor.editor_module_artifact("BigFishRoguelikeEditor", "Win64", root, project)
        assert module == root / "Binaries" / "Win64" / "UnrealEditor-BigFishRoguelike.dll"
        module.parent.mkdir(parents=True)
        module.write_bytes(b"stale")
        build_editor.remove_stale_editor_module("BigFishRoguelikeEditor", "Win64", root, project)
        assert not module.exists()
        assert build_editor.editor_module_artifact("OtherTarget", "Win64", root, project) is None


if __name__ == "__main__":
    for name, function in sorted(globals().items()):
        if name.startswith("test_") and callable(function):
            function()
            print("PASS", name)
    print("WORKFLOW_GUARD_TEST_PASS")
