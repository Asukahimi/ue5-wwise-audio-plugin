# -*- coding: utf-8 -*-
"""
init_unreal.py
UE5 Editor Python 插件启动入口。
将插件目录加入 sys.path，并向顶栏 `Tools` 下拉菜单注册双语 Wwise 音频插件入口。
"""

import os
import sys

PLUGIN_PY_DIR = os.path.dirname(os.path.abspath(__file__))
if PLUGIN_PY_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_PY_DIR)

try:
    import unreal  # type: ignore
    import ue_menu_ui

    ue_menu_ui.register_ue_menus()
    unreal.log("[WwiseAudioPlugin] Python module & Tools menu initialized.")
except ImportError:
    pass
