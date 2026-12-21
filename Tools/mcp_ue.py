# -*- coding: utf-8 -*-
"""Shared UE official MCP client (streamable HTTP JSON-RPC)."""
from __future__ import annotations

import atexit
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

MCP_URL = os.environ.get("UE_MCP_URL", "http://127.0.0.1:8000/mcp")

GATE_LOCK = Path(__file__).resolve().parent / "out" / ".gate.lock"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if os.name == "nt":
            import ctypes

            k32 = ctypes.windll.kernel32
            handle = k32.OpenProcess(0x1000, False, pid)
            if not handle:
                return k32.GetLastError() != 87
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(handle, ctypes.byref(code))
            k32.CloseHandle(handle)
            return bool(ok) and code.value == 259
        os.kill(pid, 0)
        return True
    except Exception:
        return False


class GateLock:
    """One gate run at a time. Stale locks whose pid is gone get taken over."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else GATE_LOCK
        self.held = False

    def _holder(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}

    @staticmethod
    def _holder_text(holder: dict) -> str:
        return "pid=%s name=%s started=%s" % (
            holder.get("pid", "?"),
            holder.get("name", "?"),
            holder.get("started", "?"),
        )

    def acquire(self) -> tuple[bool, str]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                holder = self._holder()
                pid = int(holder.get("pid") or 0)
                if holder and _pid_alive(pid):
                    return False, "GATE_LOCK busy %s path=%s" % (
                        self._holder_text(holder),
                        self.path,
                    )
                note = "GATE_LOCK 接管陈旧锁 %s path=%s" % (self._holder_text(holder), self.path)
                try:
                    self.path.unlink()
                except OSError:
                    return False, "GATE_LOCK busy 锁文件读不出也删不掉 path=%s" % self.path
                try:
                    fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                except FileExistsError:
                    return False, "GATE_LOCK busy 抢锁冲突 path=%s" % self.path
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(
                        {
                            "pid": os.getpid(),
                            "name": Path(sys.argv[0]).name,
                            "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                        },
                        fh,
                        ensure_ascii=False,
                    )
                self.held = True
                atexit.register(self.release)
                return True, note + " → 已接管"
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "pid": os.getpid(),
                        "name": Path(sys.argv[0]).name,
                        "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                    },
                    fh,
                    ensure_ascii=False,
                )
            self.held = True
            atexit.register(self.release)
            return True, "GATE_LOCK acquired pid=%d name=%s path=%s" % (
                os.getpid(),
                Path(sys.argv[0]).name,
                self.path,
            )
        return False, "GATE_LOCK busy path=%s" % self.path

    def inherited_from_parent(self) -> int:
        """Return the holder pid when this process is that holder's own child."""
        holder = self._holder()
        pid = int(holder.get("pid") or 0)
        if pid and pid == os.getppid() and _pid_alive(pid):
            return pid
        return 0

    def inherit_or_acquire(self) -> tuple[bool, str]:
        parent = self.inherited_from_parent()
        if parent:
            return True, "GATE_LOCK 锁继承自父进程 pid=%d path=%s" % (parent, self.path)
        return self.acquire()

    def release(self) -> None:
        if not self.held:
            return
        try:
            holder = self._holder()
            if int(holder.get("pid") or 0) == os.getpid():
                self.path.unlink()
        except OSError:
            pass
        self.held = False


def start_server_hint(port: int = 8000) -> str:
    return "ModelContextProtocol.StartServer %d" % port


def mcp_endpoint(url: str = MCP_URL) -> tuple[str, int]:
    parsed = urllib.parse.urlsplit(url)
    return (parsed.hostname or "127.0.0.1", parsed.port or 80)


def probe_mcp(url: str = MCP_URL, timeout: float = 1.5) -> tuple[bool, str]:
    host, port = mcp_endpoint(url)
    sock = socket.socket()
    sock.settimeout(timeout)
    try:
        ok = sock.connect_ex((host, port)) == 0
    finally:
        sock.close()
    if ok:
        return True, "MCP 在监听 %s:%d" % (host, port)
    return False, "MCP 未监听 %s:%d。请在已打开的编辑器控制台执行：%s" % (
        host,
        port,
        start_server_hint(port),
    )

TS_APP = "EditorToolset.EditorAppToolset"
TS_SCENE = "editor_toolset.toolsets.scene.SceneTools"
TS_ACTOR = "editor_toolset.toolsets.actor.ActorTools"
TS_OBJECT = "editor_toolset.toolsets.object.ObjectTools"
TS_ASSET = "editor_toolset.toolsets.asset.AssetTools"
TS_PROG = "editor_toolset.toolsets.programmatic.ProgrammaticToolset"
TS_BP = "editor_toolset.toolsets.blueprint.BlueprintTools"
TS_UMG = "UMGToolSet.UMGToolSet"
TS_STATICMESH = "editor_toolset.toolsets.static_mesh.StaticMeshTools"


class McpError(RuntimeError):
    pass


def unwrap(value: Any) -> Any:
    cur = value
    for _ in range(6):
        if isinstance(cur, str):
            text = cur.strip()
            if text[:1] in "{[":
                try:
                    cur = json.loads(text)
                    continue
                except ValueError:
                    return cur
            return cur
        if isinstance(cur, dict) and "returnValue" in cur and set(cur.keys()) <= {
            "returnValue", "jsonrpc", "id", "result", "content", "type", "text",
        }:
            cur = cur["returnValue"]
            continue
        if isinstance(cur, dict) and set(cur.keys()) == {"returnValue"}:
            cur = cur["returnValue"]
            continue
        return cur
    return cur


class Mcp:
    def __init__(self, url: str = MCP_URL, client_name: str = "verify-gate"):
        self.url = url
        self.session = None
        self.seq = 0
        self.client_name = client_name

    def _post(self, payload: dict, timeout: float) -> dict:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.url, data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json, text/event-stream")
        if self.session:
            req.add_header("Mcp-Session-Id", self.session)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self.session = sid
        except urllib.error.URLError as exc:
            raise McpError(
                "MCP 连不上 %s：%s。请在已打开的编辑器控制台执行：%s"
                % (self.url, exc, start_server_hint(mcp_endpoint(self.url)[1]))
            ) from exc
        except Exception as exc:
            detail = ""
            if hasattr(exc, "read"):
                try:
                    detail = exc.read().decode("utf-8", "replace")[:300]
                except Exception:
                    detail = ""
            raise McpError("MCP 请求失败：%s %s" % (exc, detail)) from exc
        text = body.strip()
        if not text:
            return {}
        if text.startswith("{"):
            return json.loads(text)
        result = {}
        for line in text.splitlines():
            if line.startswith("data:"):
                chunk = line[5:].strip()
                if chunk:
                    try:
                        result = json.loads(chunk)
                    except ValueError:
                        pass
        return result

    def initialize(self, timeout: float = 20) -> None:
        self.seq += 1
        self._post(
            {
                "jsonrpc": "2.0",
                "id": self.seq,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": self.client_name, "version": "1.0"},
                },
            },
            timeout,
        )
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, 10)
        except Exception:
            pass

    def call(self, toolset: str, tool: str, arguments: dict | None = None, timeout: float = 120) -> Any:
        self.seq += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self.seq,
            "method": "tools/call",
            "params": {
                "name": "call_tool",
                "arguments": {
                    "toolset_name": toolset,
                    "tool_name": tool,
                    "arguments": arguments or {},
                },
            },
        }
        res = self._post(payload, timeout)
        if res.get("error"):
            err = res["error"]
            raise McpError(err.get("message") if isinstance(err, dict) else str(err))
        content = res.get("result", {}).get("content") or []
        text = "".join(item.get("text", "") for item in content if item.get("type") == "text")
        result = unwrap(text)
        if isinstance(res.get("result"), dict) and res["result"].get("isError"):
            raise McpError(text or json.dumps(res["result"], ensure_ascii=False)[:300])
        return result


def ref_path(ref: Any) -> str:
    if isinstance(ref, dict):
        return str(ref.get("refPath") or "")
    return str(ref or "")


def as_ref(ref: Any) -> dict | None:
    path = ref_path(ref)
    return {"refPath": path} if path else None


def is_pie_path(ref: Any) -> bool:
    return "UEDPIE" in ref_path(ref)


def truthy(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes")
    return bool(val)


def is_pie_running(mcp: Mcp) -> bool:
    try:
        return truthy(mcp.call(TS_APP, "IsPIERunning", {}, 30))
    except McpError:
        return False


PIE_PLAY_MODE = "PlayMode_InViewPort"


def start_pie(mcp: Mcp, play_mode: str = PIE_PLAY_MODE) -> None:
    if play_mode != PIE_PLAY_MODE:
        raise ValueError("后台测试只允许 %s，详见 Tools/UE_BACKGROUND.md" % PIE_PLAY_MODE)
    mcp.call(
        TS_APP,
        "StartPIE",
        {
            "options": {
                "bSimulate": False,
                "playMode": PIE_PLAY_MODE,
                "warmupSeconds": 0.0,
            }
        },
        300,
    )


def stop_pie(mcp: Mcp) -> bool:
    try:
        mcp.call(TS_APP, "StopPIE", {}, 120)
        return True
    except McpError:
        return False


def current_level(mcp: Mcp) -> str:
    try:
        val = unwrap(mcp.call(TS_SCENE, "get_current_level", {}, 60))
    except McpError:
        return ""
    return val if isinstance(val, str) else str(val or "")


def save_assets(mcp: Mcp, asset_paths: list[str]) -> bool:
    """Save ONLY the listed assets. Never pass [] (that saves every dirty asset)."""
    paths = [p for p in asset_paths if p]
    if not paths:
        return False
    print("SAVE_ASSETS %s" % " ".join(paths), flush=True)
    try:
        return bool(unwrap(mcp.call(TS_ASSET, "save_assets", {"asset_paths": paths}, 300)))
    except McpError:
        return False


def is_dirty(mcp: Mcp, asset_path: str) -> bool:
    """True when the asset has unsaved changes. Unknown counts as dirty (save it)."""
    try:
        return bool(unwrap(mcp.call(TS_ASSET, "is_dirty", {"asset_path": asset_path}, 60)))
    except McpError:
        return True


def load_level(mcp: Mcp, level_path: str) -> str:
    """Load a level without saving any map.

    A map can read dirty during/after PIE without any real edit; saving it then
    rewrites the package header on every gate run. Switching levels clears that
    flag and keeps the on-disk content, so no save is needed here.
    """
    cur = current_level(mcp)
    scoped = []
    if cur and cur.startswith("/"):
        scoped.append(cur)
    if level_path and level_path not in scoped:
        scoped.append(level_path)
    dirty = [p for p in scoped if is_dirty(mcp, p)]
    print(
        "LOAD_LEVEL %s cur=%s pie=%s dirty=%s save=skipped"
        % (level_path, cur, is_pie_running(mcp), ",".join(dirty) or "-"),
        flush=True,
    )
    mcp.call(TS_SCENE, "load_level", {"level_path": level_path}, 300)
    time.sleep(0.5)
    return current_level(mcp)


def find_actors(mcp: Mcp, name: str = "", actor_type: str | None = None, tag: str = "") -> list[dict]:
    args: dict[str, Any] = {"name": name, "tag": tag, "collision_channels": []}
    if actor_type:
        args["actor_type"] = {"refPath": actor_type}
    val = mcp.call(TS_SCENE, "find_actors", args, 60)
    if not isinstance(val, list):
        return []
    refs = [as_ref(item) for item in val if as_ref(item)]
    pie = [r for r in refs if r and is_pie_path(r)]
    return pie if pie else [r for r in refs if r]


def get_props(mcp: Mcp, ref: Any, names: list[str]) -> dict:
    target = as_ref(ref)
    if not target:
        return {}
    try:
        val = mcp.call(TS_OBJECT, "get_properties", {"instance": target, "properties": names}, 60)
    except McpError:
        return {}
    val = unwrap(val)
    return val if isinstance(val, dict) else {}


def set_props(mcp: Mcp, ref: Any, values: dict) -> bool:
    target = as_ref(ref)
    if not target:
        return False
    try:
        got = mcp.call(
            TS_OBJECT,
            "set_properties",
            {"instance": target, "values": json.dumps(values)},
            60,
        )
    except McpError:
        return False
    return bool(unwrap(got))


def _vals_eq(a: Any, b: Any) -> bool:
    try:
        return abs(float(a) - float(b)) <= 1e-3
    except Exception:
        return a == b


class PropsLease:
    """借用正式 CDO 数值跑测试：快照 → 覆盖 → 原样还原 → 读回比对。

    快照读不到就一个字都不写；还原写回的是快照原值（不是任何默认表），
    比对不符只报错不兜底。写入范围 = 借用范围，测试不许写借用之外的资产。
    """

    def __init__(self, mcp: Mcp, overrides: dict, save_paths: list | None = None):
        self.mcp = mcp
        self.overrides = overrides
        self.save_paths = list(save_paths or [])
        self.snapshot: dict = {}
        self.problems: list = []
        self.restored = False
        self.restore_ok = False

    def enter(self) -> None:
        for ref_path, values in self.overrides.items():
            got = get_props(self.mcp, {"refPath": ref_path}, list(values.keys()))
            missing = [k for k in values if k not in got]
            if missing:
                raise RuntimeError("快照读不到 %s.%s" % (ref_path, missing))
            self.snapshot[ref_path] = {k: got[k] for k in values}
        for ref_path, values in self.overrides.items():
            if not set_props(self.mcp, {"refPath": ref_path}, values):
                self.exit()
                raise RuntimeError("覆盖写入失败 %s" % ref_path)
        if self.save_paths:
            save_assets(self.mcp, self.save_paths)

    def exit(self) -> bool:
        if self.restored:
            return self.restore_ok
        self.restored = True
        ok = True
        for ref_path, snap in self.snapshot.items():
            if not set_props(self.mcp, {"refPath": ref_path}, snap):
                ok = False
                self.problems.append("%s 还原写入失败" % ref_path)
                continue
            got = get_props(self.mcp, {"refPath": ref_path}, list(snap.keys()))
            for key, want in snap.items():
                if not _vals_eq(got.get(key), want):
                    ok = False
                    self.problems.append("%s.%s 还原后读回 %s，快照是 %s" % (ref_path, key, got.get(key), want))
        if self.save_paths and not save_assets(self.mcp, self.save_paths):
            ok = False
            self.problems.append("save_assets 未确认落盘")
        self.restore_ok = ok
        return ok


def resolve_enemy_classes(mcp: Mcp, wave_cdo: str) -> list[str]:
    """Classes BP_WaveSpawner spawns: EnemyClassNormal/Fast/Heavy in kind order."""
    names = ["EnemyClassNormal", "EnemyClassFast", "EnemyClassHeavy"]
    props = get_props(mcp, {"refPath": wave_cdo}, names)
    return [ref_path(props.get(n)) for n in names]


def save_all(mcp: Mcp) -> None:
    """Deprecated alias kept for import compatibility — intentionally no-op.

    Full dirty save (asset_paths=[]) is forbidden: it can persist unrelated
    edits such as WBP_Result. Call save_assets(mcp, explicit_paths) instead.
    """
    return


def capture_viewport_to_file(mcp: Mcp, out_path: str) -> str:
    """Save a viewport capture via MCP. Returns path or empty on failure.
    Never prints base64 into reports.
    """
    import base64
    from pathlib import Path

    args = {
        "captureTransform": {
            "translation": {"x": 0, "y": 0, "z": 0},
            "rotation": {"pitch": 0, "yaw": 0, "roll": 0},
            "scale": {"x": 1, "y": 1, "z": 1},
        },
        "annotations": [],
    }
    try:
        val = mcp.call(TS_APP, "CaptureViewport", args, 120)
    except McpError as exc:
        raise McpError("CaptureViewport 失败：%s" % exc) from exc

    def _write_b64(b64: str) -> str:
        raw = b64.split(",", 1)[-1] if b64.startswith("data:") else b64
        Path(out_path).write_bytes(base64.b64decode(raw))
        return out_path

    if isinstance(val, dict):
        path = val.get("path") or val.get("file") or val.get("FilePath") or ""
        if path:
            return str(path)
        image = val.get("image")
        if isinstance(image, dict) and image.get("data"):
            return _write_b64(str(image["data"]))
        b64 = val.get("base64") or val.get("data")
        if isinstance(b64, str) and b64:
            return _write_b64(b64)
        if isinstance(image, str) and image:
            return _write_b64(image)
    if isinstance(val, str) and val and not val.startswith("data:") and len(val) < 512:
        return val
    if isinstance(val, str) and ("iVBOR" in val[:40] or val.startswith("data:image") or len(val) > 512):
        try:
            return _write_b64(val)
        except Exception:
            return ""
    return ""
