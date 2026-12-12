# -*- coding: utf-8 -*-
"""
ue_wwise_sync.py
将校验并完成 WAAPI 同步后的音频条目，导出为 UE DataTable 可直接导入的标准化 CSV，
并在 Unreal Editor 环境中可选触发资产存在性检查。
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List

from waapi_backend import ImportReceipt


UE_DATATABLE_FIELDS = [
    "Name",          # UE DataTable RowName (= event_id)
    "EventName",
    "SoundBank",
    "PackageTier",
    "Language",
    "SoundGuid",
    "EventGuid",
    "UeAssetPath",
]


def export_ue_datatable_csv(receipt: ImportReceipt, output_csv_path: str | Path, ue_root: str = "/Game/WwiseAudio/Events") -> str:
    """导出标准 UE DataTable 映射源 CSV（可直接在 UE Editor 中 Reimport）。"""
    out = Path(output_csv_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    rows: List[Dict[str, str]] = []
    for item in receipt.items:
        rows.append(
            {
                "Name": item["event_id"],
                "EventName": item["event_name"],
                "SoundBank": item["soundbank"],
                "PackageTier": item["package_tier"],
                "Language": item["language"],
                "SoundGuid": item["sound_guid"],
                "EventGuid": item["event_guid"],
                "UeAssetPath": f"{ue_root}/{item['event_name']}.{item['event_name']}",
            }
        )

    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=UE_DATATABLE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    return str(out)


def check_ue_assets_if_available(asset_paths: List[str]) -> Dict[str, bool]:
    """若当前处于 Unreal Editor Python 环境，检查资产路径是否存在；否则优雅返回空字典。"""
    try:
        import unreal  # type: ignore
    except ImportError:
        return {}

    eal = unreal.EditorAssetLibrary
    return {p: bool(eal.does_asset_exist(p.split(".")[0])) for p in asset_paths}
