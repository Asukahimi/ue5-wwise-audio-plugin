# -*- coding: utf-8 -*-
"""
report_generator.py
生成 JSON 与 Markdown 格式的门禁校验及 WAAPI 导入回执报告。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from manifest_validator import ValidationResult
from waapi_backend import ImportReceipt


def write_reports(
    output_dir: str | Path,
    validation: ValidationResult,
    receipt: Optional[ImportReceipt] = None,
    ue_table_path: Optional[str] = None,
) -> Dict[str, str]:
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    payload: Dict[str, Any] = {
        "validation": validation.to_dict(),
        "import_receipt": receipt.to_dict() if receipt else None,
        "ue_datatable_csv": ue_table_path,
    }

    json_path = out / "wwise_plugin_report.json"
    md_path = out / "wwise_plugin_report.md"

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    lines = [
        "# Wwise Audio Plugin Report",
        "",
        f"- **Manifest**: `{validation.manifest_path}`",
        f"- **Gate Status**: **{validation.status}**",
        f"- **Rows**: {validation.total_rows} total / {validation.valid_entries} valid",
        f"- **Issues**: {validation.fail_count} FAIL / {validation.warn_count} WARN",
    ]
    if receipt:
        lines.extend(
            [
                f"- **WAAPI Backend**: `{receipt.backend}` ({receipt.status})",
                f"- **Synced**: {receipt.imported_wavs} WAV / {receipt.created_events} Events / {receipt.created_soundbanks} SoundBanks ({receipt.calls_count} RPC calls)",
            ]
        )
    if ue_table_path:
        lines.append(f"- **UE DataTable Source**: `{ue_table_path}`")

    lines.extend(["", "## Category Summary", ""])
    if validation.summary_by_category:
        lines.append("| Category | Count |")
        lines.append("|---|---:|")
        for k, v in sorted(validation.summary_by_category.items()):
            lines.append(f"| {k} | {v} |")
    else:
        lines.append("_No valid categories._")

    lines.extend(["", "## Package Tier Summary", ""])
    if validation.summary_by_package:
        lines.append("| Package Tier | Count |")
        lines.append("|---|---:|")
        for k, v in sorted(validation.summary_by_package.items()):
            lines.append(f"| {k} | {v} |")
    else:
        lines.append("_No valid package tiers._")

    lines.extend(["", "## Validation Issues", ""])
    if validation.issues:
        lines.append("| Severity | Row | Event ID | Field | Code | Message |")
        lines.append("|---|---:|---|---|---|---|")
        for i in validation.issues:
            lines.append(f"| {i.severity} | {i.row} | `{i.event_id}` | `{i.field}` | `{i.code}` | {i.message} |")
    else:
        lines.append("All rows passed validation with 0 issues.")

    if receipt and receipt.items:
        lines.extend(["", "## WAAPI Import Items", ""])
        lines.append("| Event ID | Event Name | SoundBank | Package | Lang | Action | Event GUID |")
        lines.append("|---|---|---|---|---|---|---|")
        for item in receipt.items:
            lines.append(
                f"| `{item['event_id']}` | `{item['event_name']}` | `{item['soundbank']}` | `{item['package_tier']}` | `{item['language']}` | {item['action']} | `{item['event_guid']}` |"
            )

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    return {"json": str(json_path), "markdown": str(md_path)}
