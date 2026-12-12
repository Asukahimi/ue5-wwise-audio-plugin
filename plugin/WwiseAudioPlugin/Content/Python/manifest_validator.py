# -*- coding: utf-8 -*-
"""
manifest_validator.py
零依赖音频资源总表门禁校验引擎（CSV / JSON）。

覆盖大型项目常见痛点：
- 必填字段缺失
- Event ID / Event Name / SoundBank / Wwise 层级路径正则校验
- 重复 Event ID / 重复 Event Name 检测
- 类别、分包层级（A/B/C 包）、语言标识枚举校验
- 单事件并发预算（max_voices）阈值与总预算提示
- 音频源文件路径越界（..）、后缀、存在性、体积上限校验
"""

from __future__ import annotations

import csv
import json
import os
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class Issue:
    severity: str  # "FAIL" | "WARN"
    code: str
    row: int
    event_id: str
    field: str
    message: str


@dataclass
class AudioEntry:
    row: int
    event_id: str
    event_name: str
    soundbank: str
    wav_path: str
    wwise_folder: str
    category: str
    package_tier: str
    language: str
    max_voices: int
    loop: bool
    notes: str = ""
    resolved_wav_path: str = ""


@dataclass
class ValidationResult:
    status: str  # "PASS" | "WARN" | "FAIL"
    manifest_path: str
    total_rows: int
    valid_entries: int
    fail_count: int
    warn_count: int
    entries: List[AudioEntry] = field(default_factory=list)
    issues: List[Issue] = field(default_factory=list)
    summary_by_category: Dict[str, int] = field(default_factory=dict)
    summary_by_package: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "manifest_path": self.manifest_path,
            "total_rows": self.total_rows,
            "valid_entries": self.valid_entries,
            "fail_count": self.fail_count,
            "warn_count": self.warn_count,
            "summary_by_category": self.summary_by_category,
            "summary_by_package": self.summary_by_package,
            "issues": [asdict(i) for i in self.issues],
            "entries": [asdict(e) for e in self.entries],
        }


def load_rules(rules_path: Path) -> Dict[str, Any]:
    with open(rules_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _load_rows(manifest_path: Path) -> tuple[List[str], List[Dict[str, Any]]]:
    suffix = manifest_path.suffix.lower()
    if suffix == ".csv":
        with open(manifest_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            headers = list(reader.fieldnames or [])
            rows = [dict(r) for r in reader]
            return headers, rows
    if suffix == ".json":
        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("JSON manifest must be a list of entry objects.")
        headers = list(data[0].keys()) if data else []
        return headers, data
    raise ValueError(f"Unsupported manifest format: {suffix} (expected .csv or .json)")


def _parse_bool(raw: Any) -> Optional[bool]:
    if isinstance(raw, bool):
        return raw
    s = str(raw).strip().lower()
    if s in ("true", "1", "yes", "y"):
        return True
    if s in ("false", "0", "no", "n"):
        return False
    return None


def _is_safe_relative_path(raw_path: str) -> bool:
    if not raw_path:
        return False
    norm = raw_path.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return False
    parts = norm.split("/")
    return ".." not in parts


def validate_manifest(
    manifest_path: str | Path,
    rules: Dict[str, Any],
    wav_root: Optional[str | Path] = None,
    check_files: bool = True,
) -> ValidationResult:
    mpath = Path(manifest_path).resolve()
    wroot = Path(wav_root).resolve() if wav_root else mpath.parent

    headers, rows = _load_rows(mpath)
    issues: List[Issue] = []
    entries: List[AudioEntry] = []

    required_cols = rules.get("required_columns", [])
    missing_cols = [c for c in required_cols if c not in headers]
    for col in missing_cols:
        issues.append(
            Issue(
                severity="FAIL",
                code="MISSING_COLUMN",
                row=0,
                event_id="",
                field=col,
                message=f"Manifest missing required column: '{col}'",
            )
        )

    patterns = {k: re.compile(v) for k, v in rules.get("patterns", {}).items()}
    allowed_cats = set(rules.get("allowed_categories", []))
    allowed_pkgs = set(rules.get("allowed_package_tiers", []))
    allowed_langs = set(rules.get("allowed_languages", []))
    voice_cfg = rules.get("voice_budget", {})
    warn_voices = int(voice_cfg.get("warn_per_event", 8))
    max_voices_limit = int(voice_cfg.get("max_per_event", 16))
    wav_cfg = rules.get("wav_rules", {})
    allowed_exts = {e.lower() for e in wav_cfg.get("allowed_extensions", [".wav"])}
    max_size_mb = float(wav_cfg.get("max_size_mb", 20.0))

    seen_ids: Dict[str, int] = {}
    seen_names: Dict[str, int] = {}
    by_cat: Dict[str, int] = {}
    by_pkg: Dict[str, int] = {}

    for idx, raw in enumerate(rows, start=2):  # CSV header = row 1
        row_has_fail = False
        event_id = str(raw.get("event_id", "")).strip()
        event_name = str(raw.get("event_name", "")).strip()
        soundbank = str(raw.get("soundbank", "")).strip()
        wav_path = str(raw.get("wav_path", "")).strip()
        wwise_folder = str(raw.get("wwise_folder", "")).strip()
        category = str(raw.get("category", "")).strip()
        package_tier = str(raw.get("package_tier", "")).strip()
        language = str(raw.get("language", "")).strip()
        notes = str(raw.get("notes", "")).strip()

        def fail(code: str, field_name: str, msg: str) -> None:
            nonlocal row_has_fail
            row_has_fail = True
            issues.append(Issue("FAIL", code, idx, event_id, field_name, msg))

        def warn(code: str, field_name: str, msg: str) -> None:
            issues.append(Issue("WARN", code, idx, event_id, field_name, msg))

        # 必填非空检查
        for fname, val in (
            ("event_id", event_id),
            ("event_name", event_name),
            ("soundbank", soundbank),
            ("wav_path", wav_path),
            ("wwise_folder", wwise_folder),
            ("category", category),
            ("package_tier", package_tier),
            ("language", language),
        ):
            if not val:
                fail("EMPTY_FIELD", fname, f"Required field '{fname}' is empty")

        # 正则命名规范
        for fname, val in (
            ("event_id", event_id),
            ("event_name", event_name),
            ("soundbank", soundbank),
            ("wwise_folder", wwise_folder),
        ):
            if val and fname in patterns and not patterns[fname].match(val):
                fail(
                    "INVALID_NAMING",
                    fname,
                    f"Value '{val}' does not match pattern {patterns[fname].pattern}",
                )

        # 查重
        if event_id:
            if event_id in seen_ids:
                fail(
                    "DUPLICATE_EVENT_ID",
                    "event_id",
                    f"Duplicate event_id '{event_id}' (first seen on row {seen_ids[event_id]})",
                )
            else:
                seen_ids[event_id] = idx

        if event_name:
            if event_name in seen_names:
                fail(
                    "DUPLICATE_EVENT_NAME",
                    "event_name",
                    f"Duplicate event_name '{event_name}' (first seen on row {seen_names[event_name]})",
                )
            else:
                seen_names[event_name] = idx

        # 枚举
        if category and allowed_cats and category not in allowed_cats:
            fail(
                "INVALID_CATEGORY",
                "category",
                f"Category '{category}' not in {sorted(allowed_cats)}",
            )
        if package_tier and allowed_pkgs and package_tier not in allowed_pkgs:
            fail(
                "INVALID_PACKAGE_TIER",
                "package_tier",
                f"package_tier '{package_tier}' not in {sorted(allowed_pkgs)}",
            )
        if language and allowed_langs and language not in allowed_langs:
            fail(
                "INVALID_LANGUAGE",
                "language",
                f"language '{language}' not in {sorted(allowed_langs)}",
            )

        # 并发预算
        raw_voices = str(raw.get("max_voices", "")).strip()
        max_voices = 0
        try:
            max_voices = int(raw_voices)
            if max_voices <= 0:
                fail("INVALID_VOICES", "max_voices", f"max_voices must be > 0, got {max_voices}")
            elif max_voices > max_voices_limit:
                fail(
                    "VOICES_OVER_BUDGET",
                    "max_voices",
                    f"max_voices={max_voices} exceeds hard limit {max_voices_limit}",
                )
            elif max_voices > warn_voices:
                warn(
                    "VOICES_HIGH",
                    "max_voices",
                    f"max_voices={max_voices} exceeds recommended threshold {warn_voices}",
                )
        except ValueError:
            fail("INVALID_VOICES", "max_voices", f"max_voices must be integer, got '{raw_voices}'")

        # loop 布尔
        loop_val = _parse_bool(raw.get("loop", ""))
        if loop_val is None:
            fail("INVALID_BOOL", "loop", f"loop must be true/false/1/0, got '{raw.get('loop', '')}'")
            loop_val = False

        # wav 路径安全与存在性
        resolved_wav = ""
        if wav_path:
            if not _is_safe_relative_path(wav_path):
                fail(
                    "UNSAFE_PATH",
                    "wav_path",
                    f"Path traversal or absolute path is forbidden: '{wav_path}'",
                )
            else:
                candidate = (wroot / wav_path).resolve()
                try:
                    candidate.relative_to(wroot)
                except ValueError:
                    fail(
                        "UNSAFE_PATH",
                        "wav_path",
                        f"Resolved path escapes wav_root: '{wav_path}'",
                    )
                else:
                    if candidate.suffix.lower() not in allowed_exts:
                        fail(
                            "INVALID_EXTENSION",
                            "wav_path",
                            f"Extension '{candidate.suffix}' not in {sorted(allowed_exts)}",
                        )
                    resolved_wav = str(candidate)
                    if check_files:
                        if not candidate.exists():
                            fail(
                                "MISSING_WAV",
                                "wav_path",
                                f"Audio source file not found: '{wav_path}'",
                            )
                        else:
                            size_mb = os.path.getsize(candidate) / (1024.0 * 1024.0)
                            if size_mb > max_size_mb:
                                fail(
                                    "WAV_TOO_LARGE",
                                    "wav_path",
                                    f"Audio file {size_mb:.2f} MB exceeds limit {max_size_mb:.2f} MB",
                                )
                            elif size_mb == 0:
                                fail("EMPTY_WAV", "wav_path", f"Audio file is 0 bytes: '{wav_path}'")

        # 统计
        if category:
            by_cat[category] = by_cat.get(category, 0) + 1
        if package_tier:
            by_pkg[package_tier] = by_pkg.get(package_tier, 0) + 1

        if not row_has_fail:
            entries.append(
                AudioEntry(
                    row=idx,
                    event_id=event_id,
                    event_name=event_name,
                    soundbank=soundbank,
                    wav_path=wav_path,
                    wwise_folder=wwise_folder,
                    category=category,
                    package_tier=package_tier,
                    language=language,
                    max_voices=max_voices,
                    loop=loop_val,
                    notes=notes,
                    resolved_wav_path=resolved_wav,
                )
            )

    fail_count = sum(1 for i in issues if i.severity == "FAIL")
    warn_count = sum(1 for i in issues if i.severity == "WARN")
    status = "FAIL" if fail_count > 0 else ("WARN" if warn_count > 0 else "PASS")

    return ValidationResult(
        status=status,
        manifest_path=str(mpath),
        total_rows=len(rows),
        valid_entries=len(entries),
        fail_count=fail_count,
        warn_count=warn_count,
        entries=entries,
        issues=issues,
        summary_by_category=by_cat,
        summary_by_package=by_pkg,
    )
