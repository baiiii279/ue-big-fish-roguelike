import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ue_guard


def test_environment_invalid_reasons():
    clean = {"cpu_percent": 20.0, "unreal_editors": []}
    assert ue_guard.environment_invalid_reasons(clean) == []
    busy_cpu = {"cpu_percent": 70.1, "unreal_editors": []}
    assert ue_guard.environment_invalid_reasons(busy_cpu) == ["host_cpu_busy"]
    editor = {"cpu_percent": 10.0, "unreal_editors": [{"pid": 1, "command": "UnrealEditor.exe project"}]}
    assert ue_guard.environment_invalid_reasons(editor) == ["other_unreal_editor_running"]
    assert ue_guard.environment_invalid_reasons({"cpu_percent": None, "unreal_editors": []}) == []


def test_lock_round_trip_and_reentry():
    with tempfile.TemporaryDirectory() as folder:
        lock = Path(folder) / "automation.lock"
        old = os.environ.get("BIGFISH_UE_LOCK_DIR")
        os.environ["BIGFISH_UE_LOCK_DIR"] = str(lock)
        try:
            ue_guard.acquire_automation_lock("test", timeout=0.2, poll=0.02)
            assert lock.exists()
            ue_guard.acquire_automation_lock("test", timeout=0.2, poll=0.02)
            ue_guard.release_automation_lock()
            assert lock.exists()
            ue_guard.release_automation_lock()
            assert not lock.exists()
        finally:
            while ue_guard._lock_state["depth"]:
                ue_guard.release_automation_lock()
            if old is None:
                os.environ.pop("BIGFISH_UE_LOCK_DIR", None)
            else:
                os.environ["BIGFISH_UE_LOCK_DIR"] = old


def test_lock_blocks_another_process():
    with tempfile.TemporaryDirectory() as folder:
        lock = Path(folder) / "automation.lock"
        old = os.environ.get("BIGFISH_UE_LOCK_DIR")
        os.environ["BIGFISH_UE_LOCK_DIR"] = str(lock)
        env = os.environ.copy()
        script = (
            "import sys,time;"
            f"sys.path.insert(0,{str(Path(__file__).resolve().parent)!r});"
            "from ue_guard import acquire_automation_lock;"
            "acquire_automation_lock('child');"
            "print('CHILD_LOCKED',flush=True);"
            "time.sleep(1.2)"
        )
        proc = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True, env=env)
        try:
            assert proc.stdout.readline().strip() == "CHILD_LOCKED"
            try:
                ue_guard.acquire_automation_lock("parent", timeout=0.2, poll=0.02)
            except TimeoutError:
                pass
            else:
                raise AssertionError("second process acquired a live lock")
        finally:
            proc.wait(timeout=5)
            if proc.stdout is not None:
                proc.stdout.close()
        try:
            ue_guard.acquire_automation_lock("parent", timeout=2.0, poll=0.05)
            assert lock.exists()
            ue_guard.release_automation_lock()
            assert not lock.exists()
        finally:
            if old is None:
                os.environ.pop("BIGFISH_UE_LOCK_DIR", None)
            else:
                os.environ["BIGFISH_UE_LOCK_DIR"] = old


if __name__ == "__main__":
    for name, function in sorted(globals().items()):
        if name.startswith("test_") and callable(function):
            function()
            print("PASS", name)
    print("UE_GUARD_TEST_PASS")
