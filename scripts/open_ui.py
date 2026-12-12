# -*- coding: utf-8 -*-
"""
open_ui.py
脱离 UE5 编辑器，直接启动 Wwise Audio Pipeline 可视化进度窗口（默认加载 clean 示例表）。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_PY = ROOT / "plugin" / "WwiseAudioPlugin" / "Content" / "Python"
if str(PLUGIN_PY) not in sys.path:
    sys.path.insert(0, str(PLUGIN_PY))

from ue_menu_ui import open_importer_window


if __name__ == "__main__":
    default_manifest = str(ROOT / "samples" / "audio_manifest_clean.csv")
    default_output = str(ROOT / "output" / "ui_run")
    open_importer_window(default_manifest=default_manifest, default_output=default_output)
