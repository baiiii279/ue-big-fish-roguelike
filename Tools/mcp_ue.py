# -*- coding: utf-8 -*-
"""Shared UE official MCP client (streamable HTTP JSON-RPC)."""
from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

MCP_URL = "http://127.0.0.1:8000/mcp"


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


def start_pie(mcp: Mcp, play_mode: str = "PlayMode_InEditorFloating") -> None:
    mcp.call(
        TS_APP,
        "StartPIE",
        {
            "options": {
                "bSimulate": False,
                "playMode": play_mode,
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
    try:
        return bool(unwrap(mcp.call(TS_ASSET, "save_assets", {"asset_paths": paths}, 300)))
    except McpError:
        return False


def load_level(mcp: Mcp, level_path: str) -> str:
    """Load a level. Saves only current/target map if needed — not all dirty assets."""
    cur = current_level(mcp)
    scoped = []
    if cur and cur.startswith("/"):
        scoped.append(cur)
    if level_path and level_path not in scoped:
        scoped.append(level_path)
    if scoped:
        save_assets(mcp, scoped)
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

