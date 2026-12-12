# -*- coding: utf-8 -*-
"""
run_demo.py
一键生成脱敏测试 .wav 文件，并跑通完整闭环：
  1. dirty_manifest -> FAIL（拦截重复 ID、非法命名、缺文件、路径越界、分包/语言错误、并发超限）
  2. clean_manifest -> PASS -> Mock WAAPI 导入回执 -> UE DataTable CSV 导出
"""

from __future__ import annotations

import struct
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_PY = ROOT / "plugin" / "WwiseAudioPlugin" / "Content" / "Python"
if str(PLUGIN_PY) not in sys.path:
    sys.path.insert(0, str(PLUGIN_PY))

from manifest_validator import load_rules, validate_manifest
from report_generator import write_reports
from ue_wwise_sync import export_ue_datatable_csv
from waapi_backend import MockWaapiBackend


SAMPLE_WAVS = [
    "hero_slash.wav",
    "hero_jump.wav",
    "rain_light.wav",
    "town_night.wav",
    "npc_greet_zh.wav",
    "npc_greet_ja.wav",
    "ui_click.wav",
]


def generate_dummy_wavs(wav_dir: Path) -> None:
    wav_dir.mkdir(parents=True, exist_ok=True)
    sample_rate = 16000
    duration_frames = 1600  # 0.1s 静音测试文件
    silence = struct.pack("<" + "h" * duration_frames, *([0] * duration_frames))
    for name in SAMPLE_WAVS:
        path = wav_dir / name
        if path.exists():
            continue
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(silence)


def main() -> int:
    samples_dir = ROOT / "samples"
    generate_dummy_wavs(samples_dir / "wavs")
    rules = load_rules(ROOT / "config" / "wwise_rules.json")

    # 1. Dirty run (expect FAIL)
    dirty_val = validate_manifest(samples_dir / "audio_manifest_dirty.csv", rules, wav_root=samples_dir)
    dirty_out = ROOT / "output" / "01_dirty_fail"
    write_reports(dirty_out, dirty_val)
    print(f"[Demo 1/2 - Dirty] Status={dirty_val.status} | FAIL={dirty_val.fail_count} | WARN={dirty_val.warn_count}")

    # 2. Clean run (expect PASS + Mock WAAPI sync + UE DataTable CSV)
    clean_val = validate_manifest(samples_dir / "audio_manifest_clean.csv", rules, wav_root=samples_dir)
    clean_out = ROOT / "output" / "02_clean_pass"
    receipt = MockWaapiBackend(rules.get("waapi", {})).sync_entries(clean_val.entries, save_project=True)
    ue_csv = export_ue_datatable_csv(receipt, clean_out / "ue_wwise_events_datatable.csv")
    write_reports(clean_out, clean_val, receipt=receipt, ue_table_path=ue_csv)
    print(
        f"[Demo 2/2 - Clean] Status={clean_val.status} | Valid={clean_val.valid_entries} | "
        f"WAAPI RPCs={receipt.calls_count} | Events={receipt.created_events} | Banks={receipt.created_soundbanks}"
    )

    assert dirty_val.status == "FAIL", f"Expected dirty manifest to FAIL, got {dirty_val.status}"
    assert clean_val.status == "PASS", f"Expected clean manifest to PASS, got {clean_val.status}"
    print("[Demo] Closed-loop verification: FAIL -> PASS + Mock WAAPI + UE DataTable CSV succeeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
