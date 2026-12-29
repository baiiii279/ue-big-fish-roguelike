import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

CPU_BUSY_PERCENT = 70.0
LOCK_STALE_SECONDS = 4 * 60 * 60
LOCK_WAIT_SECONDS = 30 * 60
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_lock_state = {"depth": 0, "token": None, "pid": None}


class EnvironmentBusyError(RuntimeError):
    def __init__(self, reasons, snapshot=None):
        self.reasons = list(dict.fromkeys(reasons or []))
        self.snapshot = snapshot or {}
        message = "; ".join(self.reasons) or "environment_busy"
        editors = self.snapshot.get("unreal_editors") or []
        if editors:
            message += " (" + ", ".join(f"pid={item.get('pid')}" for item in editors) + ")"
        super().__init__(message)


def lock_dir():
    override = os.environ.get("BIGFISH_UE_LOCK_DIR")
    if override:
        return Path(override)
    return Path(tempfile.gettempdir()) / "bigfish-ue-automation.lock"


def _read_owner(path):
    try:
        return json.loads((Path(path) / "owner.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
        kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
            kernel32.GetExitCodeProcess.restype = ctypes.c_bool
            code = ctypes.c_uint32()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259
        finally:
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _lock_is_stale(path, info):
    if not info:
        try:
            return time.time() - Path(path).stat().st_mtime > 5.0
        except OSError:
            return True
    try:
        created = float(info.get("created", 0.0))
    except (TypeError, ValueError):
        return True
    if time.time() - created > LOCK_STALE_SECONDS:
        return True
    return not _pid_alive(info.get("pid"))


def acquire_automation_lock(owner="", timeout=LOCK_WAIT_SECONDS, poll=1.0):
    if _lock_state["depth"] > 0:
        _lock_state["depth"] += 1
        return
    path = lock_dir()
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + max(0.0, float(timeout))
    notified = False
    while True:
        try:
            os.mkdir(path)
        except FileExistsError:
            info = _read_owner(path)
            if _lock_is_stale(path, info):
                shutil.rmtree(path, ignore_errors=True)
                continue
            if time.time() >= deadline:
                held = info.get("owner") or "unknown"
                raise TimeoutError(f"Unreal automation lock timeout after {timeout:.0f}s; held by {held}")
            if not notified:
                print(f"[ue_guard] waiting for Unreal automation lock held by {info.get('owner') or 'unknown'}", file=sys.stderr, flush=True)
                notified = True
            time.sleep(poll)
            continue

        token = uuid.uuid4().hex
        metadata = {
            "owner": owner,
            "pid": os.getpid(),
            "created": time.time(),
            "host": socket.gethostname(),
            "token": token,
        }
        (path / "owner.json").write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")
        _lock_state.update({"depth": 1, "token": token, "pid": os.getpid()})
        return


def release_automation_lock():
    if _lock_state["depth"] <= 0:
        return
    _lock_state["depth"] -= 1
    if _lock_state["depth"] > 0:
        return
    path = lock_dir()
    info = _read_owner(path)
    if info.get("token") == _lock_state["token"]:
        shutil.rmtree(path, ignore_errors=True)
    _lock_state.update({"depth": 0, "token": None, "pid": None})


def _powershell(command, timeout=20):
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout


def list_unreal_editors():
    if os.name != "nt":
        return []
    command = (
        "$OutputEncoding=[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
        "Get-CimInstance Win32_Process -Filter \"Name='UnrealEditor.exe' OR Name='UnrealEditor-Cmd.exe'\" "
        "| Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
    )
    output = _powershell(command)
    if not output or not output.strip():
        return []
    try:
        data = json.loads(output)
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    editors = []
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            pid = int(item.get("ProcessId", 0))
        except (TypeError, ValueError):
            continue
        if pid > 0:
            editors.append({"pid": pid, "command": str(item.get("CommandLine") or "")})
    return sorted(editors, key=lambda item: item["pid"])


def wait_for_no_unreal_editors(timeout=30.0, poll=1.0):
    deadline = time.time() + max(0.0, float(timeout))
    while True:
        editors = list_unreal_editors()
        if not editors:
            return []
        if time.time() >= deadline:
            return editors
        time.sleep(poll)


class _FILETIME(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_uint32)]


def _filetime_value(value):
    return (int(value.high) << 32) | int(value.low)


def _system_times():
    idle = _FILETIME()
    kernel = _FILETIME()
    user = _FILETIME()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        return None
    return _filetime_value(idle), _filetime_value(kernel), _filetime_value(user)


def sample_cpu_percent(seconds=1.0):
    if os.name != "nt":
        return None
    first = _system_times()
    if first is None:
        return None
    time.sleep(max(0.05, float(seconds)))
    second = _system_times()
    if second is None:
        return None
    idle = second[0] - first[0]
    kernel = second[1] - first[1]
    user = second[2] - first[2]
    total = kernel + user
    if total <= 0:
        return None
    return round(max(0.0, min(100.0, (total - idle) * 100.0 / total)), 1)


def environment_snapshot(seconds=1.0):
    editors = list_unreal_editors()
    return {"cpu_percent": sample_cpu_percent(seconds), "unreal_editors": editors, "cpu_busy_percent": CPU_BUSY_PERCENT}


def environment_invalid_reasons(snapshot, cpu_busy_percent=CPU_BUSY_PERCENT):
    reasons = []
    if snapshot.get("unreal_editors"):
        reasons.append("other_unreal_editor_running")
    cpu = snapshot.get("cpu_percent")
    if cpu is not None and float(cpu) > float(cpu_busy_percent):
        reasons.append("host_cpu_busy")
    return reasons
