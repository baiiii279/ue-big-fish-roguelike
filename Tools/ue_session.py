import os
import subprocess
import sys
import time
from pathlib import Path

from ue_guard import (
    CPU_BUSY_PERCENT,
    EnvironmentBusyError,
    acquire_automation_lock,
    environment_invalid_reasons,
    environment_snapshot,
    list_unreal_editors,
    release_automation_lock,
    wait_for_no_unreal_editors,
)

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "BigFishRoguelike.uproject"


def project_editor_running(project=PROJECT):
    project_path = str(Path(project).resolve()).replace("\\", "/").lower()
    return any(project_path in item["command"].replace("\\", "/").lower() for item in list_unreal_editors())


class UESession:
    def __init__(self):
        self.editor = Path(os.environ.get("UE_ROOT", r"D:\UE_5.8")) / "Engine" / "Binaries" / "Win64" / "UnrealEditor.exe"
        self.remote = None
        self.proc = None
        self._lock_active = False
        self.start_environment = {}

    def start(self, sound=False, wait_seconds=180.0, environment_gate=False, quiet_seconds=30.0):
        acquire_automation_lock("UESession")
        self._lock_active = True
        try:
            remaining = wait_for_no_unreal_editors(quiet_seconds)
            if remaining:
                snapshot = {
                    "cpu_percent": None,
                    "unreal_editors": remaining,
                    "cpu_busy_percent": CPU_BUSY_PERCENT,
                }
                if environment_gate:
                    snapshot = environment_snapshot(0.2)
                    snapshot["unreal_editors"] = remaining
                self.start_environment = snapshot
                reasons = environment_invalid_reasons(snapshot) or ["other_unreal_editor_running"]
                raise EnvironmentBusyError(reasons, snapshot)
            if environment_gate:
                self.start_environment = environment_snapshot()
                reasons = environment_invalid_reasons(self.start_environment)
                if reasons:
                    raise EnvironmentBusyError(reasons, self.start_environment)
            args = [str(self.editor), str(PROJECT), "-unattended", "-nosplash", "-windowed", "-ResX=1280", "-ResY=720"]
            if not sound:
                args.insert(4, "-nosound")
            args.insert(4, "-RenderOffscreen")
            self.proc = subprocess.Popen(args, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            remote_python = self.editor.parents[2] / "Plugins" / "Experimental" / "PythonScriptPlugin" / "Content" / "Python"
            sys.path.insert(0, str(remote_python))
            global remote_execution
            import remote_execution
            self.remote = remote_execution.RemoteExecution()
            self.remote.start()
            deadline = time.time() + wait_seconds
            while time.time() < deadline:
                for item in self.remote.remote_nodes:
                    try:
                        if Path(item.get("project_root", "")).resolve() == ROOT.resolve():
                            self.remote.open_command_connection(item["node_id"])
                            return
                    except OSError:
                        continue
                time.sleep(0.2)
            self.stop()
            raise RuntimeError("Timed out waiting for the Unreal Editor remote node.")
        except Exception:
            if self._lock_active:
                release_automation_lock()
                self._lock_active = False
            raise

    def run(self, code):
        result = self.remote.run_command(code, exec_mode=remote_execution.MODE_EXEC_FILE)
        output = "".join(item.get("output", "") for item in result.get("output", []))
        if not result.get("success"):
            raise RuntimeError(output[-2000:] + " " + str(result.get("result", ""))[:1000])
        return output

    def stop(self):
        if self.remote is not None:
            try:
                self.remote.run_command("import unreal\nunreal.SystemLibrary.quit_editor()", exec_mode=remote_execution.MODE_EXEC_FILE)
            except Exception:
                pass
            try:
                self.remote.stop()
            except Exception:
                pass
        if self.proc is not None:
            try:
                self.proc.wait(timeout=15)
            except Exception:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except Exception:
                    self.proc.kill()
        if self._lock_active:
            release_automation_lock()
            self._lock_active = False
