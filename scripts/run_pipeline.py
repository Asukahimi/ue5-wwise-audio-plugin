# -*- coding: utf-8 -*-
"""
run_pipeline.py
统一 CLI 入口：校验音频总表门禁 -> 可选触发 WAAPI / Mock 同步 -> 导出 UE DataTable CSV 与报告。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_PY = ROOT / "plugin" / "WwiseAudioPlugin" / "Content" / "Python"
if str(PLUGIN_PY) not in sys.path:
    sys.path.insert(0, str(PLUGIN_PY))

from manifest_validator import load_rules, validate_manifest
from report_generator import write_reports
from ue_wwise_sync import export_ue_datatable_csv
from waapi_backend import LiveWaapiBackend, MockWaapiBackend


def main() -> int:
    parser = argparse.ArgumentParser(description="UE5 + Wwise (WAAPI) Audio Import & Compliance Pipeline")
    parser.add_argument("--manifest", required=True, help="Path to audio manifest (.csv or .json)")
    parser.add_argument("--rules", default=str(ROOT / "config" / "wwise_rules.json"), help="Path to rules JSON")
    parser.add_argument("--wav-root", default=None, help="Base folder for relative wav_path entries")
    parser.add_argument("--backend", choices=["none", "mock", "waapi"], default="mock", help="Import backend mode")
    parser.add_argument("--output-dir", default=str(ROOT / "output" / "latest"), help="Directory for reports and CSV")
    parser.add_argument("--allow-warn", action="store_true", help="Proceed with import even when WARN issues exist")
    parser.add_argument("--skip-file-check", action="store_true", help="Skip checking physical .wav files on disk")
    args = parser.parse_args()

    rules = load_rules(Path(args.rules))
    validation = validate_manifest(
        manifest_path=args.manifest,
        rules=rules,
        wav_root=args.wav_root,
        check_files=not args.skip_file_check,
    )

    receipt = None
    ue_csv_path = None
    can_import = validation.status == "PASS" or (validation.status == "WARN" and args.allow_warn)

    if can_import and args.backend != "none":
        waapi_cfg = rules.get("waapi", {})
        if args.backend == "mock":
            backend = MockWaapiBackend(waapi_cfg)
        else:
            backend = LiveWaapiBackend(waapi_cfg)
        receipt = backend.sync_entries(validation.entries, save_project=True)
        ue_csv_path = export_ue_datatable_csv(receipt, Path(args.output_dir) / "ue_wwise_events_datatable.csv")

    report_paths = write_reports(args.output_dir, validation, receipt, ue_csv_path)

    print(f"[Gate] Status={validation.status} | Rows={validation.total_rows} | Valid={validation.valid_entries} | FAIL={validation.fail_count} | WARN={validation.warn_count}")
    if receipt:
        print(f"[WAAPI:{receipt.backend}] Status={receipt.status} | WAV={receipt.imported_wavs} | Events={receipt.created_events} | Banks={receipt.created_soundbanks} | RPCs={receipt.calls_count}")
    if ue_csv_path:
        print(f"[UE] DataTable CSV: {ue_csv_path}")
    print(f"[Report] JSON: {report_paths['json']}")
    print(f"[Report] MD:   {report_paths['markdown']}")

    return 0 if validation.fail_count == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
