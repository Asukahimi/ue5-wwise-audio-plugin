# -*- coding: utf-8 -*-
"""
run_unit_tests.py
覆盖校验引擎、WAAPI RPC 载荷、LiveWaapiBackend (fake transport)、MockWaapiBackend 与报告导出。
"""

from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_PY = ROOT / "plugin" / "WwiseAudioPlugin" / "Content" / "Python"
if str(PLUGIN_PY) not in sys.path:
    sys.path.insert(0, str(PLUGIN_PY))

from manifest_validator import load_rules, validate_manifest
from report_generator import write_reports
from tts_placeholder import generate_tts_wav
from ue_menu_ui import execute_pipeline_with_progress
from ue_wwise_sync import export_ue_datatable_csv
from waapi_backend import LiveWaapiBackend, MockWaapiBackend, deterministic_guid, generate_soundbanks


def _write_wav(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(struct.pack("<" + "h" * 160, *([0] * 160)))


class FakeWaapiTransport:
    def __init__(self) -> None:
        self.calls: List[tuple[str, Dict[str, Any]]] = []
        self.disconnected = False

    def call(self, uri: str, args: Optional[Dict[str, Any]] = None, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        payload = dict(args or {})
        self.calls.append((uri, payload))
        if uri == "ak.wwise.core.audio.import":
            return {"objects": [{"id": "{11111111-1111-1111-1111-111111111111}", "path": "\\Sound"}]}
        if uri == "ak.wwise.core.object.create":
            return {"id": "{22222222-2222-2222-2222-222222222222}", "name": payload.get("name", "")}
        if uri == "ak.wwise.core.project.save":
            return {"saved": True}
        if uri == "ak.wwise.core.getProjectInfo":
            return {
                "name": "TestProj",
                "platforms": [{"name": "Windows"}],
                "languages": [{"name": "English(US)"}],
            }
        if uri == "ak.wwise.core.soundbank.generate":
            return {"logs": [{"severity": "Message", "message": "Generation complete."}]}
        return {"ok": True}

    def disconnect(self) -> None:
        self.disconnected = True


class TestWwiseAudioPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.rules = load_rules(ROOT / "config" / "wwise_rules.json")

    def test_dirty_manifest_catches_all_key_errors(self) -> None:
        res = validate_manifest(
            ROOT / "samples" / "audio_manifest_dirty.csv",
            self.rules,
            wav_root=ROOT / "samples",
        )
        self.assertEqual(res.status, "FAIL")
        codes = {i.code for i in res.issues}
        self.assertIn("DUPLICATE_EVENT_ID", codes)
        self.assertIn("DUPLICATE_EVENT_NAME", codes)
        self.assertIn("INVALID_NAMING", codes)
        self.assertIn("MISSING_WAV", codes)
        self.assertIn("VOICES_OVER_BUDGET", codes)
        self.assertIn("UNSAFE_PATH", codes)
        self.assertIn("INVALID_PACKAGE_TIER", codes)
        self.assertIn("INVALID_LANGUAGE", codes)

    def test_clean_manifest_and_mock_waapi_and_ue_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            _write_wav(tdir / "wavs" / "test_slash.wav")
            _write_wav(tdir / "wavs" / "test_rain.wav")
            manifest = tdir / "manifest.csv"
            manifest.write_text(
                "event_id,event_name,soundbank,wav_path,wwise_folder,category,package_tier,language,max_voices,loop,notes\n"
                "SFX_1001,Play_Test_Slash,SB_Combat,wavs/test_slash.wav,\\Combat,SFX,A_Core,SFX,4,false,ok\n"
                "ENV_1001,Play_Test_Rain,SB_Env,wavs/test_rain.wav,\\Env,ENV,A_Core,SFX,2,true,loop\n",
                encoding="utf-8",
            )
            val = validate_manifest(manifest, self.rules, wav_root=tdir)
            self.assertEqual(val.status, "PASS")
            self.assertEqual(val.valid_entries, 2)

            mock = MockWaapiBackend(self.rules["waapi"])
            receipt = mock.sync_entries(val.entries, save_project=True)
            self.assertEqual(receipt.backend, "mock")
            self.assertEqual(receipt.imported_wavs, 2)
            self.assertEqual(receipt.created_events, 2)
            self.assertEqual(receipt.created_soundbanks, 2)

            # 第二次同步同一批，应识别为 UPDATE
            receipt2 = mock.sync_entries(val.entries, save_project=False)
            self.assertEqual(receipt2.updated_objects, 4)

            csv_path = export_ue_datatable_csv(receipt, tdir / "dt.csv")
            self.assertTrue(Path(csv_path).exists())
            paths = write_reports(tdir / "out", val, receipt, csv_path)
            data = json.loads(Path(paths["json"]).read_text(encoding="utf-8"))
            self.assertEqual(data["validation"]["status"], "PASS")
            self.assertTrue(Path(paths["markdown"]).exists())

    def test_live_waapi_backend_rpc_sequence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            _write_wav(tdir / "wavs" / "hit.wav")
            manifest = tdir / "m.json"
            manifest.write_text(
                json.dumps(
                    [
                        {
                            "event_id": "SFX_2001",
                            "event_name": "Play_Hit",
                            "soundbank": "SB_Combat",
                            "wav_path": "wavs/hit.wav",
                            "wwise_folder": "\\Combat",
                            "category": "SFX",
                            "package_tier": "A_Core",
                            "language": "SFX",
                            "max_voices": 4,
                            "loop": True,
                        }
                    ]
                ),
                encoding="utf-8",
            )
            val = validate_manifest(manifest, self.rules, wav_root=tdir)
            self.assertEqual(val.status, "PASS")

            fake = FakeWaapiTransport()
            live = LiveWaapiBackend(self.rules["waapi"], transport=fake)
            receipt = live.sync_entries(val.entries, save_project=True)
            self.assertEqual(receipt.backend, "waapi")
            uris = [u for u, _ in fake.calls]
            self.assertEqual(
                uris,
                [
                    "ak.wwise.core.getProjectInfo",     # Auto-detect Wwise 2026+ default WorkUnit paths
                    "ak.wwise.core.object.create",      # SoundBank
                    "ak.wwise.core.audio.import",       # WAV -> Sound
                    "ak.wwise.core.object.setProperty", # MaxSoundPerInstance
                    "ak.wwise.core.object.setProperty", # IsLoopingEnabled
                    "ak.wwise.core.object.create",      # Event + Action
                    "ak.wwise.core.project.save",       # Save
                ],
            )
            self.assertFalse(fake.disconnected)  # 外部注入 transport 不由 backend 关闭

    def test_deterministic_guid_stable(self) -> None:
        g1 = deterministic_guid("Event:Play_Test")
        g2 = deterministic_guid("Event:Play_Test")
        self.assertEqual(g1, g2)
        self.assertTrue(g1.startswith("{") and g1.endswith("}"))

    def test_tts_placeholder_and_progress_callback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            wav_out = tdir / "vo_tmp.wav"
            res = generate_tts_wav("Test placeholder line", wav_out, use_system_tts=False, fallback_silence=True)
            self.assertEqual(res["status"], "OK")
            self.assertTrue(wav_out.exists())
            self.assertGreater(wav_out.stat().st_size, 0)

            logs: List[str] = []
            progress: List[int] = []
            pipe_res = execute_pipeline_with_progress(
                manifest_path=str(ROOT / "samples" / "audio_manifest_clean.csv"),
                backend_mode="mock",
                output_dir=str(tdir / "pipe_out"),
                log_cb=logs.append,
                progress_cb=lambda pct, _lbl: progress.append(pct),
            )
            self.assertEqual(pipe_res["status"], "PASS")
            self.assertGreaterEqual(len(logs), 5)
            self.assertEqual(progress[-1], 100)

    def test_generate_soundbanks_rpc(self) -> None:
        fake = FakeWaapiTransport()
        res = generate_soundbanks(transport=fake, write_to_disk=True, rebuild=False)
        self.assertEqual(res["status"], "PASS")
        self.assertEqual(res["project_name"], "TestProj")
        self.assertEqual(res["platforms"], ["Windows"])
        self.assertEqual(res["languages"], ["English(US)"])
        self.assertEqual([u for u, _ in fake.calls], ["ak.wwise.core.getProjectInfo", "ak.wwise.core.soundbank.generate"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
