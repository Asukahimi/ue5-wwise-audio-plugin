# ue5-wwise-audio-plugin

**English** | [中文](#中文说明)

An open-source **Unreal Engine 5** Editor plugin (**tested on UE 5.8 + Wwise 2026.1.5**) that connects directly to Wwise Authoring via the **zero-dependency WAAPI HTTP endpoint (`http://127.0.0.1:8090/waapi`)**, featuring a **bilingual (English / Chinese) visual console**.

---

## English

### Features

1. **Live Bilingual UI (`English` / `中文`)**
   - Switch between `English` and `中文` instantly from the top-right dropdown in the visual console without restarting the window.
   - Default language for the UE5 `Tools` menu entries is configurable via `"ui_language"` (`"en"` or `"zh"`) in `Config/wwise_rules.json`.
2. **Zero-Dependency WAAPI Connection & Live Object Explorer**
   - Connects directly to Wwise Authoring's HTTP WAAPI endpoint (`http://127.0.0.1:8090/waapi`) using Python's built-in `urllib.request` — **no `pip install waapi-client` required** inside UE5's embedded Python (also supports `ws://` if `waapi-client` is installed).
   - Auto-probes connection on launch and displays live status (`CONNECTED` / `DISCONNECTED`), Wwise version, PID, project name, `.wproj` path, platforms, languages, and default import root.
   - Queries and displays project objects (**Events / SoundBanks / Containers / Busses / Actor-Mixer**) in a filterable tree table.
   - Automatically detects **Wwise 2026+** default import root (`\Containers\Default Work Unit`) as well as legacy versions (`\Actor-Mixer Hierarchy\Default Work Unit`).
3. **One-Click Generate SoundBanks (`ak.wwise.core.soundbank.generate`)**
   - Generate all SoundBanks or a comma-separated subset of SoundBank names.
   - Supports a `Force Rebuild` toggle.
   - Reads target platforms and languages directly from the active Wwise project and streams error/warning counts and log entries into the console.
4. **Audio Manifest Validation Gate (CSV / JSON)**
   - Validates required columns, naming regex (`event_id`, `event_name`, `soundbank`, `wwise_folder`), duplicate IDs/names, category/package tier/language enums, per-event voice budgets (`max_voices`), `.wav` file existence/size limits, and path traversal safety (`..`).
   - Blocks import automatically on `FAIL` to protect the Wwise project, exporting both JSON and Markdown reports.
5. **Dual Import Backends (Live WAAPI / Mock Dry-Run)**
   - `waapi` mode: Executes `create SoundBank → audio.import → setProperty (MaxSoundPerInstance / IsLoopingEnabled) → create Event + Action → project.save`.
   - `mock` mode: Full offline simulation with deterministic GUIDs for CI, unit tests, or machines without Wwise.
6. **Temporary Placeholder VO Generator (Windows TTS)**
   - Generates temporary `.wav` voice placeholders from dialogue text via Windows `System.Speech.Synthesis` (falls back gracefully to valid silence `.wav` when unavailable).
7. **UE DataTable CSV Export**
   - Outputs a standardized `ue_wwise_events_datatable.csv` (`Name`, `EventName`, `SoundBank`, `PackageTier`, `Language`, `SoundGuid`, `EventGuid`, `UeAssetPath`) ready for Unreal DataTable import/reimport.

### Repository Structure

```text
ue5-wwise-audio-plugin/
├── LICENSE                                 # MIT License
├── config/wwise_rules.json                 # Validation rules, default language & WAAPI endpoint
├── plugin/WwiseAudioPlugin/                # UE5 Editor Python plugin (drop into Plugins/)
│   ├── WwiseAudioPlugin.uplugin
│   ├── Config/wwise_rules.json
│   └── Content/Python/
│       ├── init_unreal.py                  # UE Editor startup & Tools menu registration
│       ├── ue_menu_ui.py                   # Bilingual dual-tab Tkinter visual console
│       ├── waapi_backend.py                # HTTP WAAPI / WAMP / Mock backends & SoundBank generator
│       ├── manifest_validator.py           # Zero-dependency CSV/JSON validation gate
│       ├── tts_placeholder.py              # Windows TTS placeholder WAV generator
│       ├── ue_wwise_sync.py                # UE DataTable CSV exporter & asset existence check
│       └── report_generator.py             # JSON / Markdown report writer
├── samples/                                # Anonymized sample manifests (dirty / clean) & dummy WAVs
└── scripts/
    ├── open_ui.py                          # Launch visual console standalone
    ├── run_pipeline.py                     # Unified CLI entry point
    ├── run_demo.py                         # Closed-loop demo (dirty FAIL -> clean PASS)
    └── run_unit_tests.py                   # Unit test suite (6 tests)
```

### WAAPI vs. Wwise Remote Connection

| Channel | Endpoints | Purpose |
|---|---|---|
| **WAAPI (`8090` HTTP / `8080` WS)** | This plugin / UE Editor ↔ **Wwise Authoring** | Authoring automation: inspect project tree, batch import WAVs, create Events/SoundBanks, generate SoundBanks |
| **Remote Connection (`UDP 24024`)** | Wwise Authoring ↔ **Running Game (`SoundEngine`)** | Runtime profiling, voice monitoring, live mixing/RTPC (requires official `Wwise Unreal Integration`) |

### Quick Start

#### Install into a UE5 Project
1. Copy `plugin/WwiseAudioPlugin` to `<Project>/Plugins/WwiseAudioPlugin`.
2. Add the plugin entry to `<Project>.uproject` (with `PythonScriptPlugin` and `EditorScriptingUtilities` enabled):
   ```json
   { "Name": "WwiseAudioPlugin", "Enabled": true }
   ```
3. Restart Unreal Editor. Find the plugin actions under **`Tools` → `Wwise Audio Plugin (WAAPI)`**:
   - Open Wwise Console (ZH / EN)
   - Generate Wwise SoundBanks (All)
   - Test Wwise Connection (Log)
   - Generate Placeholder VO (TTS)

#### Run Standalone (CLI / UI)
```bash
# Launch the bilingual visual console
python scripts/open_ui.py

# Run closed-loop demo (dirty FAIL -> clean PASS + Mock WAAPI + UE DataTable CSV)
python scripts/run_demo.py

# Run unit tests
python scripts/run_unit_tests.py

# Sync directly against a live Wwise Authoring session
python scripts/run_pipeline.py --manifest samples/audio_manifest_clean.csv --wav-root samples --backend waapi
```

### Troubleshooting Notes (UE 5.8 + Wwise 2026.1.5)

1. **Wwise `Remote Connections` shows `Available (0)`**:
   - Generate SoundBanks in Wwise at least once so `GeneratedSoundBanks\ProjectInfo.json` and `Init.bnk` exist.
   - Verify `Config/DefaultGame.ini` under `[/Script/AkAudio.AkSettings]` has a non-empty **`RootOutputPath`** pointing to your `GeneratedSoundBanks` directory (e.g., `RootOutputPath=(Path="E:/YourWwiseProject/GeneratedSoundBanks")`). Otherwise `FAkAudioModule::StartupModule()` skips `InitializeAkAudioDevice()` silently and never opens `UDP 24024`.
2. **WAAPI returns `ak.wwise.locked`**:
   - Close any open modal dialog in Wwise (such as `Remote Connection`) to release the exclusive lock.
3. **Default import root path change in Wwise 2026+**:
   - Wwise 2026+ uses `\Containers\Default Work Unit` instead of `\Actor-Mixer Hierarchy\Default Work Unit`. This plugin queries `ak.wwise.core.getProjectInfo` automatically.

### License

This project is licensed under the [MIT License](LICENSE).

---

## 中文说明

[English](#english) | **中文**

开源的 **Unreal Engine 5** 编辑器音频插件（**已实测 UE 5.8 + Wwise 2026.1.5**），通过**零依赖 WAAPI HTTP 接口（`http://127.0.0.1:8090/waapi`）**直连 Wwise Authoring，提供**中英双语可视化控制台**。

### 核心功能

1. **中英双语实时切换（`中文` / `English`）**
   - 可视化控制台右上角下拉框支持即时切换 **`中文` / `English`**，所有页签、按钮、表头、分组过滤、状态灯与提示文本立即刷新，无需重启窗口。
   - UE5 顶栏 `Tools` 菜单默认语言可在 `Config/wwise_rules.json` 中通过 `"ui_language"`（`"zh"` 或 `"en"`）配置。
2. **零依赖 WAAPI 实时连通与对象浏览**
   - 默认直连 Wwise HTTP WAAPI 端点 **`http://127.0.0.1:8090/waapi`**，仅使用 Python 标准库 `urllib.request`——**UE5 内嵌 Python 无需安装 `waapi-client`**（若使用 `ws://` 且已安装 `waapi-client` 同样兼容）。
   - 打开窗口自动探测连通状态，显示绿灯/红灯、Wwise 版本、PID、工程名、`.wproj` 路径、语言/平台与默认导入根路径。
   - 实时读取并展示 Wwise 工程中的 **Events / SoundBanks / Containers / Busses / Actor-Mixer** 对象树，支持按分组过滤。
   - 自动适配 **Wwise 2026+** 默认导入根路径（`\Containers\Default Work Unit`）与旧版路径（`\Actor-Mixer Hierarchy\Default Work Unit`）。
3. **一键生成 SoundBanks（`ak.wwise.core.soundbank.generate`）**
   - 支持全量生成或指定 SoundBank 名称（逗号分隔）生成。
   - 支持勾选 **`强制重建 (Rebuild)`**。
   - 自动读取当前 Wwise 工程的平台与语言列表，生成完成后实时回显错误/警告数量与日志。
4. **音频清单门禁校验（CSV / JSON）**
   - 校验项：必填字段、命名正则（`event_id` / `event_name` / `soundbank` / `wwise_folder`）、Event ID 与名称查重、类别/分包层级/语言枚举、单事件并发预算（`max_voices`）、`.wav` 文件存在性与体积上限、路径越界拦截（防 `..` 穿越）。
   - 校验失败（`FAIL`）时自动中止导入以保护 Wwise 工程，并生成 JSON 与 Markdown 报告。
5. **双模批量导入后端（Live WAAPI / Mock Dry-Run）**
   - `waapi` 模式：按标准顺序执行 `create SoundBank → audio.import → setProperty (MaxSoundPerInstance / IsLoopingEnabled) → create Event + Action → project.save`。
   - `mock` 模式：无 Wwise 环境（CI / 评审机）下完整模拟创建/更新/跳过与确定性 GUID 回执。
6. **临时占位语音生成（Windows TTS）**
   - 正式配音进棚前，调用 Windows `System.Speech.Synthesis` 将台词文本合成为临时 `.wav`（不可用时自动降级生成合法静音 `.wav`）。
7. **UE DataTable 映射源导出**
   - 同步完成后自动生成标准化 `ue_wwise_events_datatable.csv`（含 `Name / EventName / SoundBank / PackageTier / Language / SoundGuid / EventGuid / UeAssetPath`），可直接用于 UE DataTable 导入/重导。

### 重要区分：WAAPI vs Remote Connection

| 通道 | 连接双方 | 用途 |
|---|---|---|
| **WAAPI (`8090` HTTP / `8080` WS)** | 本插件 / UE 编辑器 ↔ **Wwise 编辑器** | 编辑期自动化：查工程信息与对象树、批量导音频、建 Event/SoundBank、一键生成 SoundBank |
| **Remote Connection (`UDP 24024`)** | Wwise 编辑器 ↔ **运行中的游戏进程（`SoundEngine`）** | 运行时联调：Profiler、Voices 监控、实时调音/RTPC（需安装官方 `Wwise Unreal Integration` 插件） |

### 安装与使用

#### 安装到 UE5 工程
1. 将 `plugin/WwiseAudioPlugin` 复制到目标工程 `<Project>/Plugins/WwiseAudioPlugin`。
2. 在 `<Project>.uproject` 中启用插件（确保已启用 `PythonScriptPlugin` 与 `EditorScriptingUtilities`）：
   ```json
   { "Name": "WwiseAudioPlugin", "Enabled": true }
   ```
3. 重启 UE5 编辑器，在顶栏 **`Tools` → `Wwise 音频插件 (WAAPI)`** 下即可使用：
   - 打开 Wwise 控制台（中/英双语）
   - 一键生成 Wwise SoundBanks（全部）
   - 检测 Wwise 连通状态（输出日志）
   - 生成临时占位语音（TTS）

#### 脱离 UE5 直接运行
```bash
# 打开中英双语可视化控制台
python scripts/open_ui.py

# 一键闭环演示（dirty FAIL -> clean PASS + Mock WAAPI + UE DataTable CSV）
python scripts/run_demo.py

# 运行单元测试
python scripts/run_unit_tests.py

# 命令行直接对接运行中的 Wwise
python scripts/run_pipeline.py --manifest samples/audio_manifest_clean.csv --wav-root samples --backend waapi
```

### 实机联调避坑记录（UE 5.8 + Wwise 2026.1.5）

1. **Wwise `Remote Connections` 显示 `Available (0)`**：
   - 先在 Wwise 中至少生成一次 SoundBanks，确保生成了 `GeneratedSoundBanks\ProjectInfo.json` 与 `Init.bnk`。
   - 检查 UE 工程 `Config/DefaultGame.ini` 中 `[/Script/AkAudio.AkSettings]` 的 **`RootOutputPath`** 不能为空，必须指向 `GeneratedSoundBanks` 根目录（例如 `RootOutputPath=(Path="E:/YourWwiseProject/GeneratedSoundBanks")`）。否则 `FAkAudioModule::StartupModule()` 会静默跳过 `InitializeAkAudioDevice()`，不会开启 `UDP 24024` 发现端口。
2. **WAAPI 报错 `ak.wwise.locked`**：
   - Wwise 打开模态弹窗（例如 `Remote Connection` 对话框）时会独占锁定 WAAPI，关闭弹窗即可恢复。
3. **Wwise 2026+ 默认导入根路径变更**：
   - 新版默认导入根路径为 `\Containers\Default Work Unit`（替代旧版 `\Actor-Mixer Hierarchy\Default Work Unit`），本插件已通过 `ak.wwise.core.getProjectInfo` 自动兼容。

### 开源协议

本项目采用 [MIT License](LICENSE) 开源。
