# -*- coding: utf-8 -*-
"""
ue_menu_ui.py
UE5 编辑器顶栏菜单注册与中英双语可视化控制台（Wwise Audio Plugin）：
- 支持右上角下拉实时切换 中文 / English（无需重启窗口）
- 页签 1：Wwise 实时连接与生成 SoundBank（自动探测连通、工程信息、对象树、一键 Generate SoundBanks）
- 页签 2：清单校验与批量导入 / TTS（CSV/JSON 门禁校验 + Live WAAPI/Mock 导入 + Windows TTS 占位语音 + 实时进度条）
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable, Dict, List, Optional

PLUGIN_PY_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = PLUGIN_PY_DIR.parent.parent
DEFAULT_RULES = PLUGIN_ROOT / "Config" / "wwise_rules.json"

from manifest_validator import load_rules, validate_manifest
from report_generator import write_reports
from tts_placeholder import generate_tts_wav
from ue_wwise_sync import export_ue_datatable_csv
from waapi_backend import LiveWaapiBackend, MockWaapiBackend, generate_soundbanks, inspect_live_wwise


I18N: Dict[str, Dict[str, str]] = {
    "zh": {
        "win_title": "Wwise 音频插件控制台（WAAPI）",
        "lang_label": "界面语言：",
        "tab_live": "  Wwise 实时连接与生成 SoundBank  ",
        "tab_sync": "  清单校验与批量导入 / TTS  ",
        "waapi_url": "WAAPI 地址：",
        "btn_probe": "检测连接并刷新",
        "conn_probing": "检测中...",
        "conn_ok": "已连接 ✓",
        "conn_fail": "未连接 ✗",
        "proj_frame": "当前已连接的 Wwise 工程信息",
        "proj_wait": "正在尝试连接本机 Wwise Authoring...",
        "sb_frame": "一键生成 SoundBank（WAAPI: ak.wwise.core.soundbank.generate）",
        "sb_filter": "指定名称（留空=全部）：",
        "sb_rebuild": "强制重建 (Rebuild)",
        "btn_gen_sb": "立即生成 SoundBanks",
        "gen_idle": "待命",
        "gen_running": "生成中...",
        "gen_ok": "生成成功 ✓",
        "gen_warn": "完成（{n} 警告）",
        "gen_err": "失败（{n} 错误）",
        "filter_label": "层级过滤：",
        "filter_all": "全部",
        "filter_events": "事件 (Events)",
        "filter_soundbanks": "声库 (SoundBanks)",
        "filter_containers": "容器 (Containers)",
        "filter_busses": "总线 (Busses)",
        "filter_actor": "Actor-Mixer",
        "obj_count": "对象数：{shown} / {total}",
        "col_group": "分组",
        "col_type": "类型",
        "col_name": "名称",
        "col_path": "Wwise 路径",
        "col_id": "GUID",
        "live_log_frame": "实时日志（连接与 SoundBank 生成回执）",
        "manifest_label": "音频清单：",
        "btn_browse": "浏览...",
        "backend_label": "导入后端：",
        "tts_label": "TTS 台词：",
        "tts_default": "你好，冒险者，欢迎来到主城。",
        "status_idle": "待命",
        "status_running": "执行中...",
        "status_error": "错误",
        "step_ready": "就绪。",
        "btn_run_sync": "校验并同步到 WAAPI",
        "btn_tts": "生成 TTS 占位语音",
        "btn_open_dir": "打开报告目录",
        "btn_close": "关闭",
        "dlg_missing_title": "缺少清单",
        "dlg_missing_msg": "请选择有效的 .csv 或 .json 音频清单文件。",
        "dlg_browse_title": "选择音频清单文件",
        "proj_info_fmt": (
            "工程名称  : {project_name}  ({project_path})\n"
            "Wwise 版本: {wwise_version} (build {build}) | 进程 PID: {process_id}\n"
            "语言 / 平台: {languages}  |  {platforms}\n"
            "默认导入根: {default_import_path}  |  未保存修改: {dirty}"
        ),
        "dirty_yes": "是（有未保存修改）",
        "dirty_no": "否",
        "conn_err_fmt": (
            "连接失败：{url}\n"
            "原因：{err}\n"
            "提示：请确认 Wwise 已打开且无模态弹窗遮挡（例如 Remote Connection），并开启 WAAPI（默认 HTTP 端口 8090）。"
        ),
        "menu_section": "Wwise 音频插件 (WAAPI)",
        "menu_open": "打开 Wwise 控制台（中/英双语）",
        "menu_open_tip": "打开双页签可视化窗口：检测 Wwise 连通、浏览对象树、一键生成 SoundBank、批量校验导入。",
        "menu_gen_sb": "一键生成 Wwise SoundBanks（全部）",
        "menu_gen_sb_tip": "通过 WAAPI (http://127.0.0.1:8090/waapi) 调用 ak.wwise.core.soundbank.generate 生成全部 SoundBank。",
        "menu_ping": "检测 Wwise 连通状态（输出日志）",
        "menu_ping_tip": "探测本机 WAAPI HTTP 8090 端口，并在 Output Log 打印工程名、版本和对象数。",
        "menu_tts": "生成临时占位语音（TTS）",
        "menu_tts_tip": "调用 Windows TTS 生成临时占位 .wav 语音文件。",
    },
    "en": {
        "win_title": "Wwise Audio Plugin Console (WAAPI)",
        "lang_label": "Language:",
        "tab_live": "  Wwise Live & SoundBank  ",
        "tab_sync": "  Manifest Sync & TTS  ",
        "waapi_url": "WAAPI URL:",
        "btn_probe": "Test Connection & Refresh",
        "conn_probing": "PROBING...",
        "conn_ok": "CONNECTED ✓",
        "conn_fail": "DISCONNECTED ✗",
        "proj_frame": "Connected Wwise Project Info",
        "proj_wait": "Waiting to connect to local Wwise Authoring...",
        "sb_frame": "One-Click Generate SoundBanks (WAAPI: ak.wwise.core.soundbank.generate)",
        "sb_filter": "Names (empty = ALL):",
        "sb_rebuild": "Force Rebuild",
        "btn_gen_sb": "Generate SoundBanks",
        "gen_idle": "IDLE",
        "gen_running": "GENERATING...",
        "gen_ok": "GENERATED ✓",
        "gen_warn": "DONE ({n} warnings)",
        "gen_err": "FAILED ({n} errors)",
        "filter_label": "Filter Group:",
        "filter_all": "All",
        "filter_events": "Events",
        "filter_soundbanks": "SoundBanks",
        "filter_containers": "Containers",
        "filter_busses": "Busses",
        "filter_actor": "Actor-Mixer",
        "obj_count": "Objects: {shown} / {total}",
        "col_group": "Group",
        "col_type": "Type",
        "col_name": "Name",
        "col_path": "Wwise Path",
        "col_id": "GUID",
        "live_log_frame": "Live Log (Connection & SoundBank Generation)",
        "manifest_label": "Manifest:",
        "btn_browse": "Browse...",
        "backend_label": "Backend:",
        "tts_label": "TTS Line:",
        "tts_default": "Hello adventurer, welcome to the city.",
        "status_idle": "IDLE",
        "status_running": "RUNNING...",
        "status_error": "ERROR",
        "step_ready": "Ready.",
        "btn_run_sync": "Validate & Sync WAAPI",
        "btn_tts": "Generate TTS Placeholder",
        "btn_open_dir": "Open Output Folder",
        "btn_close": "Close",
        "dlg_missing_title": "Missing Manifest",
        "dlg_missing_msg": "Please select a valid .csv or .json audio manifest file.",
        "dlg_browse_title": "Select Audio Manifest",
        "proj_info_fmt": (
            "Project    : {project_name}  ({project_path})\n"
            "Wwise      : {wwise_version} (build {build}) | PID: {process_id}\n"
            "Lang / Plat: {languages}  |  {platforms}\n"
            "ImportRoot : {default_import_path}  |  Dirty: {dirty}"
        ),
        "dirty_yes": "YES (unsaved changes)",
        "dirty_no": "NO",
        "conn_err_fmt": (
            "Failed to connect: {url}\n"
            "Detail: {err}\n"
            "Tip: Ensure Wwise is open with no blocking modal dialog (e.g. Remote Connection), and WAAPI is enabled (HTTP port 8090)."
        ),
        "menu_section": "Wwise Audio Plugin (WAAPI)",
        "menu_open": "Open Wwise Console (ZH / EN)",
        "menu_open_tip": "Open the bilingual console: test WAAPI connection, browse objects, generate SoundBanks, and batch import.",
        "menu_gen_sb": "Generate Wwise SoundBanks (All)",
        "menu_gen_sb_tip": "Call ak.wwise.core.soundbank.generate via WAAPI (http://127.0.0.1:8090/waapi).",
        "menu_ping": "Test Wwise Connection (Log)",
        "menu_ping_tip": "Probe local WAAPI HTTP port 8090 and print project info & object count in Output Log.",
        "menu_tts": "Generate Placeholder VO (TTS)",
        "menu_tts_tip": "Synthesize a temporary WAV placeholder using Windows TTS.",
    },
}


def execute_pipeline_with_progress(
    manifest_path: str,
    backend_mode: str = "mock",
    output_dir: Optional[str] = None,
    rules_path: Optional[str] = None,
    waapi_url: Optional[str] = None,
    log_cb: Optional[Callable[[str], None]] = None,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    lang: str = "zh",
) -> dict:
    def log(msg: str) -> None:
        if log_cb:
            log_cb(msg)

    def prog(pct: int, label: str) -> None:
        if progress_cb:
            progress_cb(pct, label)

    mpath = Path(manifest_path).resolve()
    rpath = Path(rules_path).resolve() if rules_path else DEFAULT_RULES
    out = Path(output_dir).resolve() if output_dir else (mpath.parent / "wwise_plugin_output")
    is_zh = lang == "zh"

    prog(10, "正在读取校验规则..." if is_zh else "Loading rules...")
    log(f"[1/5] {'读取规则文件' if is_zh else 'Loading rules'}: {rpath}")
    rules = load_rules(rpath)

    prog(25, "正在校验音频清单..." if is_zh else "Validating manifest...")
    log(f"[2/5] {'校验清单文件' if is_zh else 'Validating manifest'}: {mpath}")
    validation = validate_manifest(mpath, rules, wav_root=mpath.parent)
    log(
        f"      {'门禁结果' if is_zh else 'Gate Status'}={validation.status} | "
        f"{'总行数' if is_zh else 'Rows'}={validation.total_rows} | "
        f"{'有效' if is_zh else 'Valid'}={validation.valid_entries} | "
        f"FAIL={validation.fail_count} | WARN={validation.warn_count}"
    )

    receipt = None
    ue_csv = None
    if validation.status == "FAIL":
        log("[3/5] 门禁未通过，已中止导入。" if is_zh else "[3/5] Gate FAILED. Import aborted.")
        prog(85, "正在生成失败报告..." if is_zh else "Writing failure report...")
    else:
        prog(50, f"正在通过 WAAPI ({backend_mode}) 同步..." if is_zh else f"Syncing via WAAPI ({backend_mode})...")
        log(f"[3/5] {'连接后端' if is_zh else 'Connecting backend'}: {backend_mode}")
        waapi_cfg = dict(rules.get("waapi", {}))
        if waapi_url:
            waapi_cfg["url"] = waapi_url
        backend = MockWaapiBackend(waapi_cfg) if backend_mode == "mock" else LiveWaapiBackend(waapi_cfg)
        receipt = backend.sync_entries(validation.entries, save_project=True)
        log(
            f"      {'已同步' if is_zh else 'Synced'}: {receipt.imported_wavs} WAV / {receipt.created_events} Events / "
            f"{receipt.created_soundbanks} SoundBanks ({receipt.calls_count} RPCs)"
        )

        prog(75, "正在导出 UE DataTable CSV..." if is_zh else "Exporting UE DataTable CSV...")
        log("[4/5] 导出 UE DataTable CSV..." if is_zh else "[4/5] Exporting UE DataTable CSV...")
        ue_csv = export_ue_datatable_csv(receipt, out / "ue_wwise_events_datatable.csv")
        log(f"      UE CSV: {ue_csv}")

    prog(90, "正在写入报告..." if is_zh else "Writing reports...")
    log("[5/5] 生成报告..." if is_zh else "[5/5] Writing reports...")
    reports = write_reports(out, validation, receipt=receipt, ue_table_path=ue_csv)
    log(f"      MD  : {reports['markdown']}")
    log(f"      JSON: {reports['json']}")
    prog(100, f"已完成（{validation.status}）" if is_zh else f"Done ({validation.status})")

    return {
        "status": validation.status,
        "output_dir": str(out),
        "reports": reports,
        "ue_csv": ue_csv,
        "fail_count": validation.fail_count,
        "warn_count": validation.warn_count,
    }


def open_importer_window(
    default_manifest: str = "",
    default_output: str = "",
    default_waapi_url: str = "",
    default_lang: str = "",
) -> None:
    """弹出支持实时中英双语切换的双页签 Tkinter 可视化控制台。"""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    rules = load_rules(DEFAULT_RULES) if DEFAULT_RULES.exists() else {}
    initial_url = default_waapi_url or rules.get("waapi", {}).get("url", "http://127.0.0.1:8090/waapi")
    state = {
        "lang": (default_lang or rules.get("ui_language", "zh")).lower() if (default_lang or rules.get("ui_language", "zh")).lower() in I18N else "zh",
        "last_project_data": None,
        "last_conn_error": "",
        "out_dir": default_output,
        "filter_key": "All",
    }

    def tr(key: str) -> str:
        return I18N[state["lang"]][key]

    root = tk.Tk()
    root.geometry("980x680")
    root.minsize(780, 520)

    # 顶部语言切换栏
    frm_header = ttk.Frame(root, padding=(10, 8, 10, 0))
    frm_header.pack(fill=tk.X)
    lbl_lang = ttk.Label(frm_header, text=tr("lang_label"))
    lbl_lang.pack(side=tk.RIGHT, padx=(0, 4))
    lang_choice_var = tk.StringVar(value="中文" if state["lang"] == "zh" else "English")
    cmb_lang = ttk.Combobox(frm_header, textvariable=lang_choice_var, values=["中文", "English"], state="readonly", width=10)
    cmb_lang.pack(side=tk.RIGHT)

    notebook = ttk.Notebook(root)
    notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)

    # =========================================================
    # Tab 1: Live Wwise Connection & Generate SoundBanks
    # =========================================================
    tab_live = ttk.Frame(notebook, padding=10)
    notebook.add(tab_live, text=tr("tab_live"))

    url_var = tk.StringVar(value=initial_url)
    conn_status_var = tk.StringVar(value=tr("conn_probing"))
    proj_summary_var = tk.StringVar(value=tr("proj_wait"))
    filter_var = tk.StringVar(value=tr("filter_all"))
    sb_filter_var = tk.StringVar(value="")
    rebuild_var = tk.BooleanVar(value=False)
    gen_status_var = tk.StringVar(value=tr("gen_idle"))
    live_objects: List[Dict[str, str]] = []

    frm_conn = ttk.Frame(tab_live)
    frm_conn.pack(fill=tk.X)
    lbl_url = ttk.Label(frm_conn, text=tr("waapi_url"))
    lbl_url.pack(side=tk.LEFT)
    ttk.Entry(frm_conn, textvariable=url_var, width=34).pack(side=tk.LEFT, padx=4)
    btn_probe = ttk.Button(frm_conn, text=tr("btn_probe"))
    btn_probe.pack(side=tk.LEFT, padx=4)
    lbl_conn = tk.Label(frm_conn, textvariable=conn_status_var, font=("Microsoft YaHei UI", 9, "bold"), fg="#666666")
    lbl_conn.pack(side=tk.RIGHT, padx=4)

    frm_info = ttk.LabelFrame(tab_live, text=tr("proj_frame"), padding=8)
    frm_info.pack(fill=tk.X, pady=6)
    tk.Label(frm_info, textvariable=proj_summary_var, justify=tk.LEFT, anchor=tk.W, font=("Consolas", 9)).pack(fill=tk.X)

    frm_sb = ttk.LabelFrame(tab_live, text=tr("sb_frame"), padding=8)
    frm_sb.pack(fill=tk.X, pady=(0, 6))
    lbl_sb_filter = ttk.Label(frm_sb, text=tr("sb_filter"))
    lbl_sb_filter.pack(side=tk.LEFT)
    ttk.Entry(frm_sb, textvariable=sb_filter_var, width=26).pack(side=tk.LEFT, padx=4)
    chk_rebuild = ttk.Checkbutton(frm_sb, text=tr("sb_rebuild"), variable=rebuild_var)
    chk_rebuild.pack(side=tk.LEFT, padx=8)
    btn_gen_sb = ttk.Button(frm_sb, text=tr("btn_gen_sb"))
    btn_gen_sb.pack(side=tk.LEFT, padx=6)
    lbl_gen = tk.Label(frm_sb, textvariable=gen_status_var, font=("Microsoft YaHei UI", 9, "bold"), fg="#555555")
    lbl_gen.pack(side=tk.RIGHT, padx=4)

    frm_filter = ttk.Frame(tab_live)
    frm_filter.pack(fill=tk.X, pady=(0, 4))
    lbl_filter = ttk.Label(frm_filter, text=tr("filter_label"))
    lbl_filter.pack(side=tk.LEFT)
    cmb_filter = ttk.Combobox(frm_filter, textvariable=filter_var, state="readonly", width=18)
    cmb_filter.pack(side=tk.LEFT, padx=4)
    obj_count_var = tk.StringVar(value=tr("obj_count").format(shown=0, total=0))
    ttk.Label(frm_filter, textvariable=obj_count_var).pack(side=tk.RIGHT)

    frm_tree = ttk.Frame(tab_live)
    frm_tree.pack(fill=tk.BOTH, expand=True)
    cols = ("group", "type", "name", "path", "id")
    tree = ttk.Treeview(frm_tree, columns=cols, show="headings", height=11)
    tree.column("group", width=95, anchor=tk.W)
    tree.column("type", width=105, anchor=tk.W)
    tree.column("name", width=180, anchor=tk.W)
    tree.column("path", width=310, anchor=tk.W)
    tree.column("id", width=210, anchor=tk.W)
    tree_scroll = ttk.Scrollbar(frm_tree, orient=tk.VERTICAL, command=tree.yview)
    tree.configure(yscrollcommand=tree_scroll.set)
    tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    frm_live_log = ttk.LabelFrame(tab_live, text=tr("live_log_frame"), padding=4)
    frm_live_log.pack(fill=tk.X, pady=(6, 0))
    txt_live_log = tk.Text(frm_live_log, wrap=tk.WORD, height=5, state=tk.DISABLED, font=("Consolas", 9))
    s_live_log = ttk.Scrollbar(frm_live_log, command=txt_live_log.yview)
    txt_live_log.configure(yscrollcommand=s_live_log.set)
    txt_live_log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    s_live_log.pack(side=tk.RIGHT, fill=tk.Y)

    def append_live_log(line: str) -> None:
        def _do() -> None:
            txt_live_log.configure(state=tk.NORMAL)
            txt_live_log.insert(tk.END, line + "\n")
            txt_live_log.see(tk.END)
            txt_live_log.configure(state=tk.DISABLED)

        root.after(0, _do)

    def filter_values_map() -> Dict[str, Optional[str]]:
        return {
            tr("filter_all"): None,
            tr("filter_events"): "Events",
            tr("filter_soundbanks"): "SoundBanks",
            tr("filter_containers"): "Containers",
            tr("filter_busses"): "Busses",
            tr("filter_actor"): "Actor-Mixer",
        }

    def refresh_tree(*_args: object) -> None:
        fmap = filter_values_map()
        selected_label = filter_var.get()
        target_group = fmap.get(selected_label, None)
        state["filter_key"] = target_group or "All"
        for row in tree.get_children():
            tree.delete(row)
        shown = 0
        for obj in live_objects:
            if target_group and obj.get("group") != target_group:
                continue
            tree.insert("", tk.END, values=(obj["group"], obj["type"], obj["name"], obj["path"], obj["id"]))
            shown += 1
        obj_count_var.set(tr("obj_count").format(shown=shown, total=len(live_objects)))

    cmb_filter.bind("<<ComboboxSelected>>", refresh_tree)

    def render_proj_info() -> None:
        data = state["last_project_data"]
        if data:
            proj_summary_var.set(
                tr("proj_info_fmt").format(
                    project_name=data["project_name"],
                    project_path=data["project_path"],
                    wwise_version=data["wwise_version"],
                    build=data["build"],
                    process_id=data["process_id"],
                    languages=", ".join(data["languages"]) or "-",
                    platforms=", ".join(data["platforms"]) or "-",
                    default_import_path=data["default_import_path"] or "-",
                    dirty=tr("dirty_yes") if data["project_is_dirty"] else tr("dirty_no"),
                )
            )
            conn_status_var.set(tr("conn_ok"))
            lbl_conn.configure(fg="#1B7F37")
        elif state["last_conn_error"]:
            proj_summary_var.set(tr("conn_err_fmt").format(url=url_var.get().strip(), err=state["last_conn_error"]))
            conn_status_var.set(tr("conn_fail"))
            lbl_conn.configure(fg="#CF222E")
        else:
            proj_summary_var.set(tr("proj_wait"))

    # =========================================================
    # Tab 2: Manifest Validation, Batch Import & TTS
    # =========================================================
    tab_sync = ttk.Frame(notebook, padding=10)
    notebook.add(tab_sync, text=tr("tab_sync"))

    manifest_var = tk.StringVar(value=default_manifest)
    backend_var = tk.StringVar(value="waapi")
    tts_text_var = tk.StringVar(value=tr("tts_default"))
    status_var = tk.StringVar(value=tr("status_idle"))
    step_var = tk.StringVar(value=tr("step_ready"))

    frm_top = ttk.Frame(tab_sync)
    frm_top.pack(fill=tk.X)

    lbl_manifest = ttk.Label(frm_top, text=tr("manifest_label"))
    lbl_manifest.grid(row=0, column=0, sticky=tk.W, pady=3)
    ttk.Entry(frm_top, textvariable=manifest_var).grid(row=0, column=1, sticky=tk.EW, padx=6, pady=3)

    def browse_manifest() -> None:
        path = filedialog.askopenfilename(
            title=tr("dlg_browse_title"),
            filetypes=[("Manifest", "*.csv *.json"), ("All", "*.*")],
        )
        if path:
            manifest_var.set(path)

    btn_browse = ttk.Button(frm_top, text=tr("btn_browse"), command=browse_manifest)
    btn_browse.grid(row=0, column=2, pady=3)

    lbl_backend = ttk.Label(frm_top, text=tr("backend_label"))
    lbl_backend.grid(row=1, column=0, sticky=tk.W, pady=3)
    ttk.Combobox(frm_top, textvariable=backend_var, values=["waapi", "mock"], state="readonly", width=16).grid(
        row=1, column=1, sticky=tk.W, padx=6, pady=3
    )

    lbl_tts = ttk.Label(frm_top, text=tr("tts_label"))
    lbl_tts.grid(row=2, column=0, sticky=tk.W, pady=3)
    ttk.Entry(frm_top, textvariable=tts_text_var).grid(row=2, column=1, sticky=tk.EW, padx=6, pady=3)
    frm_top.columnconfigure(1, weight=1)

    frm_prog = ttk.Frame(tab_sync, padding=(0, 8, 0, 6))
    frm_prog.pack(fill=tk.X)
    pbar = ttk.Progressbar(frm_prog, mode="determinate", maximum=100)
    pbar.pack(fill=tk.X)
    frm_lbl = ttk.Frame(frm_prog)
    frm_lbl.pack(fill=tk.X, pady=(4, 0))
    ttk.Label(frm_lbl, textvariable=step_var).pack(side=tk.LEFT)
    ttk.Label(frm_lbl, textvariable=status_var, font=("Microsoft YaHei UI", 9, "bold")).pack(side=tk.RIGHT)

    frm_log = ttk.Frame(tab_sync)
    frm_log.pack(fill=tk.BOTH, expand=True)
    txt_log = tk.Text(frm_log, wrap=tk.WORD, height=14, state=tk.DISABLED, font=("Consolas", 9))
    scroll = ttk.Scrollbar(frm_log, command=txt_log.yview)
    txt_log.configure(yscrollcommand=scroll.set)
    txt_log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def append_log(line: str) -> None:
        def _do() -> None:
            txt_log.configure(state=tk.NORMAL)
            txt_log.insert(tk.END, line + "\n")
            txt_log.see(tk.END)
            txt_log.configure(state=tk.DISABLED)

        root.after(0, _do)

    def set_progress(pct: int, label: str) -> None:
        def _do() -> None:
            pbar["value"] = pct
            step_var.set(label)

        root.after(0, _do)

    frm_btn = ttk.Frame(tab_sync, padding=(0, 8, 0, 0))
    frm_btn.pack(fill=tk.X)

    btn_run = ttk.Button(frm_btn, text=tr("btn_run_sync"))
    btn_run.pack(side=tk.LEFT)
    btn_tts = ttk.Button(frm_btn, text=tr("btn_tts"))
    btn_tts.pack(side=tk.LEFT, padx=8)
    btn_open_dir = ttk.Button(frm_btn, text=tr("btn_open_dir"))
    btn_open_dir.pack(side=tk.LEFT)
    btn_close = ttk.Button(frm_btn, text=tr("btn_close"), command=root.destroy)
    btn_close.pack(side=tk.RIGHT)

    # 语言即时刷新函数
    def apply_language(*_args: object) -> None:
        state["lang"] = "zh" if lang_choice_var.get() == "中文" else "en"
        root.title(tr("win_title"))
        lbl_lang.configure(text=tr("lang_label"))
        notebook.tab(tab_live, text=tr("tab_live"))
        notebook.tab(tab_sync, text=tr("tab_sync"))
        lbl_url.configure(text=tr("waapi_url"))
        btn_probe.configure(text=tr("btn_probe"))
        frm_info.configure(text=tr("proj_frame"))
        frm_sb.configure(text=tr("sb_frame"))
        lbl_sb_filter.configure(text=tr("sb_filter"))
        chk_rebuild.configure(text=tr("sb_rebuild"))
        btn_gen_sb.configure(text=tr("btn_gen_sb"))
        lbl_filter.configure(text=tr("filter_label"))
        fmap = filter_values_map()
        cmb_filter.configure(values=list(fmap.keys()))
        # 保留当前选中的逻辑过滤组
        rev = {v or "All": k for k, v in fmap.items()}
        filter_var.set(rev.get(state["filter_key"], tr("filter_all")))
        tree.heading("group", text=tr("col_group"))
        tree.heading("type", text=tr("col_type"))
        tree.heading("name", text=tr("col_name"))
        tree.heading("path", text=tr("col_path"))
        tree.heading("id", text=tr("col_id"))
        frm_live_log.configure(text=tr("live_log_frame"))
        lbl_manifest.configure(text=tr("manifest_label"))
        btn_browse.configure(text=tr("btn_browse"))
        lbl_backend.configure(text=tr("backend_label"))
        lbl_tts.configure(text=tr("tts_label"))
        btn_run.configure(text=tr("btn_run_sync"))
        btn_tts.configure(text=tr("btn_tts"))
        btn_open_dir.configure(text=tr("btn_open_dir"))
        btn_close.configure(text=tr("btn_close"))
        if gen_status_var.get() in (I18N["zh"]["gen_idle"], I18N["en"]["gen_idle"]):
            gen_status_var.set(tr("gen_idle"))
        if status_var.get() in (I18N["zh"]["status_idle"], I18N["en"]["status_idle"]):
            status_var.set(tr("status_idle"))
        if step_var.get() in (I18N["zh"]["step_ready"], I18N["en"]["step_ready"]):
            step_var.set(tr("step_ready"))
        if tts_text_var.get() in (I18N["zh"]["tts_default"], I18N["en"]["tts_default"]):
            tts_text_var.set(tr("tts_default"))
        render_proj_info()
        refresh_tree()

    cmb_lang.bind("<<ComboboxSelected>>", apply_language)

    def do_probe() -> None:
        target_url = url_var.get().strip()
        btn_probe.configure(state=tk.DISABLED)
        conn_status_var.set(tr("conn_probing"))
        lbl_conn.configure(fg="#B58900")

        def worker() -> None:
            try:
                data = inspect_live_wwise(url=target_url, timeout_sec=5.0)
                def _apply_ok() -> None:
                    live_objects.clear()
                    live_objects.extend(data.get("objects", []))
                    state["last_project_data"] = data
                    state["last_conn_error"] = ""
                    render_proj_info()
                    refresh_tree()
                    prefix = "连接成功" if state["lang"] == "zh" else "CONNECTED"
                    append_live_log(f"[{prefix}] {data['project_name']} | Wwise {data['wwise_version']} | objects={data['object_count']}")
                    btn_probe.configure(state=tk.NORMAL)

                root.after(0, _apply_ok)
            except Exception as exc:
                err_text = str(exc)
                def _apply_err() -> None:
                    live_objects.clear()
                    state["last_project_data"] = None
                    state["last_conn_error"] = err_text
                    render_proj_info()
                    refresh_tree()
                    prefix = "连接失败" if state["lang"] == "zh" else "DISCONNECTED"
                    append_live_log(f"[{prefix}] {err_text}")
                    btn_probe.configure(state=tk.NORMAL)

                root.after(0, _apply_err)

        threading.Thread(target=worker, daemon=True).start()

    def do_generate_soundbanks() -> None:
        target_url = url_var.get().strip()
        raw_names = sb_filter_var.get().strip()
        names = [x.strip() for x in raw_names.split(",") if x.strip()] if raw_names else None
        rebuild = bool(rebuild_var.get())

        btn_gen_sb.configure(state=tk.DISABLED)
        gen_status_var.set(tr("gen_running"))
        lbl_gen.configure(fg="#B58900")
        append_live_log(f"[SoundBank] {'开始生成' if state['lang']=='zh' else 'Generating'}... target={names or 'ALL'} | rebuild={rebuild}")

        def worker() -> None:
            try:
                res = generate_soundbanks(
                    url=target_url,
                    soundbank_names=names,
                    write_to_disk=True,
                    rebuild=rebuild,
                )
                def _done_ok() -> None:
                    status = res["status"]
                    if status == "PASS":
                        gen_status_var.set(tr("gen_ok"))
                        lbl_gen.configure(fg="#1B7F37")
                    elif status == "WARN":
                        gen_status_var.set(tr("gen_warn").format(n=res["warning_count"]))
                        lbl_gen.configure(fg="#B58900")
                    else:
                        gen_status_var.set(tr("gen_err").format(n=res["error_count"]))
                        lbl_gen.configure(fg="#CF222E")

                    append_live_log(
                        f"[SoundBank] status={status} | project={res['project_name']} | "
                        f"platforms={','.join(res['platforms'])} | languages={','.join(res['languages'])} | "
                        f"errors={res['error_count']} | warnings={res['warning_count']}"
                    )
                    for item in res.get("logs", [])[-8:]:
                        append_live_log(f"    [{item.get('severity', 'Info')}] {item.get('message', '')}")
                    btn_gen_sb.configure(state=tk.NORMAL)

                root.after(0, _done_ok)
            except Exception as exc:
                err_text = str(exc)
                def _done_err() -> None:
                    gen_status_var.set(tr("gen_err").format(n=1))
                    lbl_gen.configure(fg="#CF222E")
                    append_live_log(f"[SoundBank ERROR] {err_text}")
                    btn_gen_sb.configure(state=tk.NORMAL)

                root.after(0, _done_err)

        threading.Thread(target=worker, daemon=True).start()

    def run_sync_clicked() -> None:
        mpath = manifest_var.get().strip()
        if not mpath or not Path(mpath).exists():
            messagebox.showwarning(tr("dlg_missing_title"), tr("dlg_missing_msg"))
            return
        status_var.set(tr("status_running"))
        btn_run.configure(state=tk.DISABLED)
        pbar["value"] = 0

        def worker() -> None:
            try:
                res = execute_pipeline_with_progress(
                    manifest_path=mpath,
                    backend_mode=backend_var.get(),
                    output_dir=default_output or None,
                    waapi_url=url_var.get().strip(),
                    log_cb=append_log,
                    progress_cb=set_progress,
                    lang=state["lang"],
                )
                state["out_dir"] = res["output_dir"]
                root.after(0, lambda: status_var.set(res["status"]))
                if backend_var.get() == "waapi" and res["status"] != "FAIL":
                    root.after(0, do_probe)
            except Exception as exc:
                append_log(f"[ERROR] {exc}")
                root.after(0, lambda: status_var.set(tr("status_error")))
            finally:
                root.after(0, lambda: btn_run.configure(state=tk.NORMAL))

        threading.Thread(target=worker, daemon=True).start()

    def run_tts_clicked() -> None:
        line = tts_text_var.get().strip()
        out_wav = Path(state["out_dir"] or PLUGIN_ROOT) / "tts_placeholder_vo.wav"
        append_log(f"[TTS] -> {out_wav}")
        try:
            res = generate_tts_wav(line, out_wav)
            append_log(f"[TTS] OK ({res['mode']}) -> {res['path']}")
        except Exception as exc:
            append_log(f"[TTS ERROR] {exc}")

    def open_report_dir() -> None:
        target = state["out_dir"]
        if target and Path(target).exists():
            if sys.platform == "win32":
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["open", target])

    btn_probe.configure(command=do_probe)
    btn_gen_sb.configure(command=do_generate_soundbanks)
    btn_run.configure(command=run_sync_clicked)
    btn_tts.configure(command=run_tts_clicked)
    btn_open_dir.configure(command=open_report_dir)

    apply_language()
    root.after(100, do_probe)
    root.mainloop()


def register_ue_menus() -> bool:
    """向 UE5 编辑器顶栏 `Tools` 下拉菜单注册双语 Wwise Audio Plugin 入口。"""
    try:
        import unreal  # type: ignore
    except ImportError:
        return False

    rules = load_rules(DEFAULT_RULES) if DEFAULT_RULES.exists() else {}
    lang = str(rules.get("ui_language", "zh")).lower()
    if lang not in I18N:
        lang = "zh"
    t = I18N[lang]

    menus = unreal.ToolMenus.get()
    main_menu = menus.find_menu("LevelEditor.MainMenu.Tools")
    if not main_menu:
        return False

    section = "WwiseAudioPlugin"
    main_menu.add_section(section, t["menu_section"])

    entry_ui = unreal.ToolMenuEntry(name="OpenWwiseAudioPluginUI", type=unreal.MultiBlockType.MENU_ENTRY)
    entry_ui.set_label(t["menu_open"])
    entry_ui.set_tool_tip(t["menu_open_tip"])
    entry_ui.set_string_command(
        unreal.ToolMenuStringCommandType.PYTHON,
        "",
        "import threading, ue_menu_ui; threading.Thread(target=ue_menu_ui.open_importer_window, daemon=True).start()",
    )
    main_menu.add_menu_entry(section, entry_ui)

    entry_sb = unreal.ToolMenuEntry(name="GenerateWwiseSoundBanks", type=unreal.MultiBlockType.MENU_ENTRY)
    entry_sb.set_label(t["menu_gen_sb"])
    entry_sb.set_tool_tip(t["menu_gen_sb_tip"])
    entry_sb.set_string_command(
        unreal.ToolMenuStringCommandType.PYTHON,
        "",
        "import unreal, waapi_backend; "
        "try:\n"
        "    r = waapi_backend.generate_soundbanks()\n"
        "    unreal.log(f'[WwiseAudioPlugin] SoundBanks: {r[\"status\"]} | project={r[\"project_name\"]} | platforms={r[\"platforms\"]} | languages={r[\"languages\"]} | errors={r[\"error_count\"]} | warnings={r[\"warning_count\"]}')\n"
        "except Exception as e:\n"
        "    unreal.log_error(f'[WwiseAudioPlugin] SoundBanks failed: {e}')",
    )
    main_menu.add_menu_entry(section, entry_sb)

    entry_ping = unreal.ToolMenuEntry(name="TestWwiseConnection", type=unreal.MultiBlockType.MENU_ENTRY)
    entry_ping.set_label(t["menu_ping"])
    entry_ping.set_tool_tip(t["menu_ping_tip"])
    entry_ping.set_string_command(
        unreal.ToolMenuStringCommandType.PYTHON,
        "",
        "import unreal, waapi_backend; "
        "try:\n"
        "    d = waapi_backend.inspect_live_wwise()\n"
        "    unreal.log(f'[WwiseAudioPlugin] CONNECTED | project={d[\"project_name\"]} | Wwise={d[\"wwise_version\"]} (PID {d[\"process_id\"]}) | objects={d[\"object_count\"]} | path={d[\"project_path\"]}')\n"
        "except Exception as e:\n"
        "    unreal.log_error(f'[WwiseAudioPlugin] DISCONNECTED: {e}')",
    )
    main_menu.add_menu_entry(section, entry_ping)

    entry_tts = unreal.ToolMenuEntry(name="GenerateTTSPlaceholder", type=unreal.MultiBlockType.MENU_ENTRY)
    entry_tts.set_label(t["menu_tts"])
    entry_tts.set_tool_tip(t["menu_tts_tip"])
    entry_tts.set_string_command(
        unreal.ToolMenuStringCommandType.PYTHON,
        "",
        "import unreal, tts_placeholder; "
        "p = unreal.Paths.project_saved_dir() + 'WwiseAudioPlugin/tts_placeholder_vo.wav'; "
        "res = tts_placeholder.generate_tts_wav('Placeholder voice line', p); "
        "unreal.log('[WwiseAudioPlugin] TTS generated: ' + str(res))",
    )
    main_menu.add_menu_entry(section, entry_tts)

    menus.refresh_all_widgets()
    unreal.log(f"[WwiseAudioPlugin] Registered Tools menu (lang={lang}).")
    return True
