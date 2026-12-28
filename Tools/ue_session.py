import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "BigFishRoguelike.uproject"


def project_editor_running(project=PROJECT):
    query = [
        "powershell", "-NoProfile", "-NonInteractive", "-Command",
        "Get-CimInstance Win32_Process -Filter \"Name='UnrealEditor.exe'\" | Select-Object -ExpandProperty CommandLine",
    ]
    try:
        result = subprocess.run(query, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        result = None
    if result is None or result.returncode != 0:
        running = subprocess.run(["tasklist", "/FI", "IMAGENAME eq UnrealEditor.exe", "/NH"], capture_output=True, text=True)
        return "UnrealEditor.exe" in running.stdout
    project_path = str(Path(project).resolve()).replace("\\", "/").lower()
    return any(project_path in line.replace("\\", "/").lower() for line in result.stdout.splitlines() if line.strip())


class UESession:
    def __init__(self):
        self.editor = Path(os.environ.get("UE_ROOT", r"D:\UE_5.8")) / "Engine" / "Binaries" / "Win64" / "UnrealEditor.exe"
        self.remote = None
        self.proc = None

    def start(self, sound=False, wait_seconds=180.0):
        deadline = time.time() + 30.0
        while True:
            if not project_editor_running():
                break
            if time.time() >= deadline:
                raise RuntimeError("Close UnrealEditor before starting a verification editor.")
            time.sleep(0.5)
        args = [str(self.editor), str(PROJECT), "-unattended", "-nosplash", "-windowed", "-ResX=1280", "-ResY=720", "-log"]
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
