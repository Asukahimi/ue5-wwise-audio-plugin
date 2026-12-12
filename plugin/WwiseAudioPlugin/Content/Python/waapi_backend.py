# -*- coding: utf-8 -*-
"""
waapi_backend.py
Wwise Authoring API (WAAPI) 连接诊断、工程浏览与导入后端抽象层。

支持三种传输方式：
1. HttpWaapiTransport（默认推荐，零第三方依赖）：直连 Wwise HTTP WAAPI 端点
   http://127.0.0.1:8090/waapi —— UE 5.8 内嵌 Python 无需 pip 安装任何包即可直连！
2. waapi-client (WAMP WebSocket)：当 URL 为 ws://... 且已安装 waapi-client 时自动使用
3. MockWaapiBackend：无 Wwise 环境下的完整 Dry-Run 仿真后端

兼容 Wwise 2026+：自动读取 ak.wwise.core.getProjectInfo 的 defaultImportWorkUnit.path
（Wwise 2026 为 \\Containers\\Default Work Unit，旧版为 \\Actor-Mixer Hierarchy\\Default Work Unit）。
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Protocol

from manifest_validator import AudioEntry


def deterministic_guid(seed_text: str) -> str:
    """生成稳定可复现的 Wwise 风格 GUID（{XXXXXXXX-XXXX-...}）。"""
    digest = hashlib.sha1(seed_text.encode("utf-8")).hexdigest()[:32]
    return "{" + str(uuid.UUID(hex=digest)).upper() + "}"


@dataclass
class WaapiCallRecord:
    uri: str
    args: Dict[str, Any]
    options: Dict[str, Any] = field(default_factory=dict)
    result: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ImportReceipt:
    backend: str  # "mock" | "waapi"
    status: str   # "SUCCESS" | "PARTIAL" | "FAILED"
    created_objects: int
    updated_objects: int
    imported_wavs: int
    created_events: int
    created_soundbanks: int
    calls_count: int
    items: List[Dict[str, Any]] = field(default_factory=list)
    rpc_log: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class WaapiTransport(Protocol):
    def call(self, uri: str, args: Optional[Dict[str, Any]] = None, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        ...

    def disconnect(self) -> None:
        ...


class HttpWaapiTransport:
    """零依赖 WAAPI HTTP JSON 传输（默认 http://127.0.0.1:8090/waapi）。"""

    def __init__(self, url: str = "http://127.0.0.1:8090/waapi", timeout_sec: float = 8.0):
        self.url = url.strip()
        self.timeout_sec = float(timeout_sec)

    def call(
        self,
        uri: str,
        args: Optional[Dict[str, Any]] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        body = json.dumps(
            {
                "uri": uri,
                "args": args or {},
                "options": options or {},
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            self.url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"WAAPI HTTP {exc.code} calling '{uri}' at {self.url}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Cannot reach Wwise WAAPI at {self.url}: {exc.reason}") from exc

    def disconnect(self) -> None:
        return None


def create_waapi_transport(url: str = "http://127.0.0.1:8090/waapi", timeout_sec: float = 8.0) -> WaapiTransport:
    """按 URL 协议自动选择零依赖 HTTP 或 WAMP WebSocket 客户端。"""
    u = (url or "http://127.0.0.1:8090/waapi").strip()
    if u.startswith("http://") or u.startswith("https://"):
        return HttpWaapiTransport(url=u, timeout_sec=timeout_sec)
    if u.startswith("ws://") or u.startswith("wss://"):
        try:
            from waapi import WaapiClient  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "waapi-client is not installed for ws:// URL. "
                "Use HTTP endpoint http://127.0.0.1:8090/waapi (zero dependencies) or pip install waapi-client."
            ) from exc
        return WaapiClient(url=u)
    raise ValueError(f"Unsupported WAAPI URL scheme: {u}")


def inspect_live_wwise(
    url: str = "http://127.0.0.1:8090/waapi",
    timeout_sec: float = 5.0,
    transport: Optional[WaapiTransport] = None,
) -> Dict[str, Any]:
    """
    真实连通性体检 + 拉取当前打开的 Wwise 工程信息与音频对象列表。
    返回可直接展示在 UE 可视化窗口里的铁证数据。
    """
    client = transport or create_waapi_transport(url=url, timeout_sec=timeout_sec)
    owns_client = transport is None
    try:
        info = client.call("ak.wwise.core.getInfo") or {}
        proj = client.call("ak.wwise.core.getProjectInfo") or {}

        # 拉取常见音频层级对象（Wwise 2026 支持 Events / SoundBanks / Containers / Busses / Actor-Mixer Hierarchy）
        query_roots = [
            ("Events", "\\Events"),
            ("SoundBanks", "\\SoundBanks"),
            ("Containers", "\\Containers"),
            ("Busses", "\\Busses"),
            ("Actor-Mixer", "\\Actor-Mixer Hierarchy"),
        ]
        objects: List[Dict[str, str]] = []
        seen_ids: set[str] = set()

        for group, root_path in query_roots:
            try:
                res = client.call(
                    "ak.wwise.core.object.get",
                    {
                        "from": {"path": [root_path]},
                        "transform": [{"select": ["descendants"]}],
                    },
                    {
                        "return": ["id", "name", "type", "path"],
                    },
                ) or {}
                for obj in res.get("return", []):
                    oid = str(obj.get("id", ""))
                    if not oid or oid in seen_ids:
                        continue
                    seen_ids.add(oid)
                    objects.append(
                        {
                            "group": group,
                            "type": str(obj.get("type", "")),
                            "name": str(obj.get("name", "")),
                            "path": str(obj.get("path", "")),
                            "id": oid,
                        }
                    )
            except Exception:
                # 旧版或新版 Wwise 可能不存在其中一个根路径（例如 2026 没有 Actor-Mixer Hierarchy）
                continue

        version = info.get("version", {})
        default_import = (proj.get("defaultImportWorkUnit") or {}).get("path", "")
        platforms = [p.get("name", "") for p in proj.get("platforms", [])]
        languages = [l.get("name", "") for l in proj.get("languages", [])]

        return {
            "connected": True,
            "url": url,
            "wwise_version": version.get("displayName", str(version)),
            "build": version.get("build", ""),
            "process_id": info.get("processId", ""),
            "process_path": info.get("processPath", ""),
            "project_name": proj.get("name", ""),
            "project_path": proj.get("path", ""),
            "project_is_dirty": bool(proj.get("isDirty", False)),
            "default_import_path": default_import,
            "platforms": platforms,
            "languages": languages,
            "object_count": len(objects),
            "objects": objects,
        }
    finally:
        if owns_client:
            client.disconnect()


def generate_soundbanks(
    url: str = "http://127.0.0.1:8090/waapi",
    soundbank_names: Optional[List[str]] = None,
    platforms: Optional[List[str]] = None,
    languages: Optional[List[str]] = None,
    write_to_disk: bool = True,
    rebuild: bool = False,
    timeout_sec: float = 120.0,
    transport: Optional[WaapiTransport] = None,
) -> Dict[str, Any]:
    """
    通过 WAAPI 调用官方 ak.wwise.core.soundbank.generate 一键生成 SoundBank。
    - 若未显式传 platforms / languages，则自动从当前打开的 Wwise 工程读取。
    - 若未显式传 soundbank_names，则生成工程内全部 SoundBank（含自动生成的 Event/Bus Bank）。
    """
    client = transport or create_waapi_transport(url=url, timeout_sec=timeout_sec)
    owns_client = transport is None
    try:
        proj = client.call("ak.wwise.core.getProjectInfo") or {}
        target_platforms = platforms or [p.get("name", "") for p in proj.get("platforms", []) if p.get("name")]
        target_languages = languages or [l.get("name", "") for l in proj.get("languages", []) if l.get("name")]

        args: Dict[str, Any] = {
            "platforms": target_platforms,
            "languages": target_languages,
            "writeToDisk": bool(write_to_disk),
            "rebuildSoundBanks": bool(rebuild),
        }
        if soundbank_names:
            args["soundbanks"] = [{"name": n} for n in soundbank_names if n]

        res = client.call("ak.wwise.core.soundbank.generate", args) or {}
        logs = res.get("logs", []) or []
        errors = [l for l in logs if str(l.get("severity", "")).lower() in ("error", "fatal")]
        warnings = [l for l in logs if str(l.get("severity", "")).lower() == "warning"]

        return {
            "status": "FAILED" if errors else ("WARN" if warnings else "PASS"),
            "project_name": proj.get("name", ""),
            "platforms": target_platforms,
            "languages": target_languages,
            "soundbanks_filter": soundbank_names or ["<ALL>"],
            "write_to_disk": bool(write_to_disk),
            "rebuild": bool(rebuild),
            "error_count": len(errors),
            "warning_count": len(warnings),
            "log_count": len(logs),
            "logs": logs,
            "raw_result": res,
        }
    finally:
        if owns_client:
            client.disconnect()


def build_import_payload(entry: AudioEntry, root_actor_mixer: str) -> Dict[str, Any]:
    """构造标准 ak.wwise.core.audio.import 参数载荷。"""
    import_obj_path = f"{root_actor_mixer}{entry.wwise_folder}\\<Sound SFX>{entry.event_name.replace('Play_', 'SFX_', 1)}"
    return {
        "importOperation": "useExisting",
        "default": {
            "importLanguage": entry.language,
        },
        "imports": [
            {
                "audioFile": entry.resolved_wav_path or entry.wav_path,
                "objectPath": import_obj_path,
            }
        ],
    }


def build_event_payload(entry: AudioEntry, sound_guid: str, root_events: str) -> Dict[str, Any]:
    action_type = 1  # Play
    if entry.event_name.startswith("Stop_"):
        action_type = 2
    elif entry.event_name.startswith("Pause_"):
        action_type = 7
    elif entry.event_name.startswith("Resume_"):
        action_type = 9

    return {
        "parent": root_events,
        "type": "Event",
        "name": entry.event_name,
        "onNameConflict": "merge",
        "children": [
            {
                "name": "",
                "type": "Action",
                "@ActionType": action_type,
                "@Target": sound_guid,
            }
        ],
    }


def build_soundbank_payload(soundbank_name: str, root_soundbanks: str) -> Dict[str, Any]:
    return {
        "parent": root_soundbanks,
        "type": "SoundBank",
        "name": soundbank_name,
        "onNameConflict": "merge",
    }


class MockWaapiBackend:
    """无 Wwise 依赖的完整 WAAPI 仿真后端（Dry-Run / CI / 单元测试用）。"""

    def __init__(self, waapi_cfg: Dict[str, Any]):
        self.cfg = waapi_cfg
        self.root_actor_mixer = waapi_cfg.get("root_actor_mixer", "\\Containers\\Default Work Unit")
        self.root_events = waapi_cfg.get("root_events", "\\Events\\Default Work Unit")
        self.root_soundbanks = waapi_cfg.get("root_soundbanks", "\\SoundBanks\\Default Work Unit")
        self._objects: Dict[str, Dict[str, Any]] = {}
        self.rpc_log: List[WaapiCallRecord] = []

    def _record(self, uri: str, args: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
        self.rpc_log.append(WaapiCallRecord(uri=uri, args=args, result=result))
        return result

    def sync_entries(self, entries: List[AudioEntry], save_project: bool = True) -> ImportReceipt:
        created_objects = 0
        updated_objects = 0
        imported_wavs = 0
        created_events = 0
        created_soundbanks = 0
        seen_banks: set[str] = set()
        items: List[Dict[str, Any]] = []

        for entry in entries:
            if entry.soundbank not in seen_banks:
                seen_banks.add(entry.soundbank)
                sb_payload = build_soundbank_payload(entry.soundbank, self.root_soundbanks)
                sb_key = f"SoundBank:{entry.soundbank}"
                sb_guid = deterministic_guid(sb_key)
                if sb_key not in self._objects:
                    self._objects[sb_key] = {"id": sb_guid, "name": entry.soundbank, "type": "SoundBank"}
                    created_soundbanks += 1
                    created_objects += 1
                self._record("ak.wwise.core.object.create", sb_payload, {"id": sb_guid, "name": entry.soundbank})

        for entry in entries:
            import_payload = build_import_payload(entry, self.root_actor_mixer)
            obj_path = import_payload["imports"][0]["objectPath"]
            sound_key = f"Sound:{obj_path}"
            sound_guid = deterministic_guid(sound_key)
            existed = sound_key in self._objects
            self._objects[sound_key] = {
                "id": sound_guid,
                "path": obj_path,
                "event_id": entry.event_id,
                "package_tier": entry.package_tier,
            }
            if existed:
                updated_objects += 1
            else:
                created_objects += 1
            imported_wavs += 1
            self._record("ak.wwise.core.audio.import", import_payload, {"objects": [{"id": sound_guid, "path": obj_path}]})

            prop_payload = {"object": sound_guid, "property": "MaxSoundPerInstance", "value": entry.max_voices}
            self._record("ak.wwise.core.object.setProperty", prop_payload, {"ok": True})
            if entry.loop:
                loop_payload = {"object": sound_guid, "property": "IsLoopingEnabled", "value": True}
                self._record("ak.wwise.core.object.setProperty", loop_payload, {"ok": True})

            event_payload = build_event_payload(entry, sound_guid, self.root_events)
            event_key = f"Event:{entry.event_name}"
            event_guid = deterministic_guid(event_key)
            if event_key not in self._objects:
                self._objects[event_key] = {"id": event_guid, "name": entry.event_name, "type": "Event"}
                created_events += 1
                created_objects += 1
            else:
                updated_objects += 1
            self._record("ak.wwise.core.object.create", event_payload, {"id": event_guid, "name": entry.event_name})

            items.append(
                {
                    "event_id": entry.event_id,
                    "event_name": entry.event_name,
                    "soundbank": entry.soundbank,
                    "package_tier": entry.package_tier,
                    "language": entry.language,
                    "sound_guid": sound_guid,
                    "event_guid": event_guid,
                    "action": "UPDATE" if existed else "CREATE",
                }
            )

        if save_project:
            self._record("ak.wwise.core.project.save", {}, {"saved": True})

        return ImportReceipt(
            backend="mock",
            status="SUCCESS",
            created_objects=created_objects,
            updated_objects=updated_objects,
            imported_wavs=imported_wavs,
            created_events=created_events,
            created_soundbanks=created_soundbanks,
            calls_count=len(self.rpc_log),
            items=items,
            rpc_log=[asdict(r) for r in self.rpc_log],
        )


class LiveWaapiBackend:
    """真实 WAAPI 后端（默认零依赖 HTTP 8090，兼容 ws://8080）。"""

    def __init__(self, waapi_cfg: Dict[str, Any], transport: Optional[WaapiTransport] = None):
        self.cfg = waapi_cfg
        self.url = waapi_cfg.get("url", "http://127.0.0.1:8090/waapi")
        self.timeout_sec = float(waapi_cfg.get("timeout_sec", 10.0))
        self.root_actor_mixer = waapi_cfg.get("root_actor_mixer", "\\Containers\\Default Work Unit")
        self.root_events = waapi_cfg.get("root_events", "\\Events\\Default Work Unit")
        self.root_soundbanks = waapi_cfg.get("root_soundbanks", "\\SoundBanks\\Default Work Unit")
        self._transport = transport

    def _connect(self) -> WaapiTransport:
        if self._transport is not None:
            return self._transport
        return create_waapi_transport(url=self.url, timeout_sec=self.timeout_sec)

    def sync_entries(self, entries: List[AudioEntry], save_project: bool = True) -> ImportReceipt:
        client = self._connect()
        owns_client = self._transport is None
        rpc_log: List[Dict[str, Any]] = []
        items: List[Dict[str, Any]] = []
        seen_banks: set[str] = set()
        created_soundbanks = 0
        created_events = 0
        imported_wavs = 0

        try:
            # 自动探测 Wwise 2026+ 默认导入根路径
            try:
                proj = client.call("ak.wwise.core.getProjectInfo") or {}
                default_import = (proj.get("defaultImportWorkUnit") or {}).get("path", "")
                if default_import:
                    self.root_actor_mixer = default_import
                default_events = ((proj.get("defaultWorkUnits") or {}).get("Events") or {}).get("path", "")
                if default_events:
                    self.root_events = default_events
                default_banks = ((proj.get("defaultWorkUnits") or {}).get("SoundBanks") or {}).get("path", "")
                if default_banks:
                    self.root_soundbanks = default_banks
            except Exception:
                pass

            for entry in entries:
                if entry.soundbank not in seen_banks:
                    seen_banks.add(entry.soundbank)
                    sb_payload = build_soundbank_payload(entry.soundbank, self.root_soundbanks)
                    res = client.call("ak.wwise.core.object.create", sb_payload) or {}
                    rpc_log.append({"uri": "ak.wwise.core.object.create", "args": sb_payload, "result": res})
                    created_soundbanks += 1

            for entry in entries:
                import_payload = build_import_payload(entry, self.root_actor_mixer)
                res_imp = client.call("ak.wwise.core.audio.import", import_payload) or {}
                rpc_log.append({"uri": "ak.wwise.core.audio.import", "args": import_payload, "result": res_imp})
                objs = res_imp.get("objects", [])
                sound_guid = objs[0].get("id", "") if objs else ""
                imported_wavs += 1

                if sound_guid:
                    prop_payload = {"object": sound_guid, "property": "MaxSoundPerInstance", "value": entry.max_voices}
                    client.call("ak.wwise.core.object.setProperty", prop_payload)
                    rpc_log.append({"uri": "ak.wwise.core.object.setProperty", "args": prop_payload, "result": {"ok": True}})

                    if entry.loop:
                        loop_payload = {"object": sound_guid, "property": "IsLoopingEnabled", "value": True}
                        client.call("ak.wwise.core.object.setProperty", loop_payload)
                        rpc_log.append({"uri": "ak.wwise.core.object.setProperty", "args": loop_payload, "result": {"ok": True}})

                event_payload = build_event_payload(entry, sound_guid, self.root_events)
                res_evt = client.call("ak.wwise.core.object.create", event_payload) or {}
                rpc_log.append({"uri": "ak.wwise.core.object.create", "args": event_payload, "result": res_evt})
                event_guid = res_evt.get("id", "")
                created_events += 1

                items.append(
                    {
                        "event_id": entry.event_id,
                        "event_name": entry.event_name,
                        "soundbank": entry.soundbank,
                        "package_tier": entry.package_tier,
                        "language": entry.language,
                        "sound_guid": sound_guid,
                        "event_guid": event_guid,
                        "action": "SYNC",
                    }
                )

            if save_project:
                res_save = client.call("ak.wwise.core.project.save", {}) or {}
                rpc_log.append({"uri": "ak.wwise.core.project.save", "args": {}, "result": res_save})

            return ImportReceipt(
                backend="waapi",
                status="SUCCESS",
                created_objects=created_soundbanks + imported_wavs + created_events,
                updated_objects=0,
                imported_wavs=imported_wavs,
                created_events=created_events,
                created_soundbanks=created_soundbanks,
                calls_count=len(rpc_log),
                items=items,
                rpc_log=rpc_log,
            )
        finally:
            if owns_client:
                client.disconnect()
