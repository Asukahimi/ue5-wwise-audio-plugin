# ue5-wwise-audio-plugin

**WwiseAudioPlugin** —— 面向 **UE5（已实测 UE 5.8）+ Wwise（已实测 Wwise 2026.1.5）** 的开源音频编辑器插件，基于**零依赖 WAAPI HTTP (`http://127.0.0.1:8090/waapi`)** 直连 Wwise Authoring，提供**中英双语可视化控制台**。

交互思路致敬 [`ak-brodrigue/waapi-python-tools`](https://github.com/ak-brodrigue/waapi-python-tools)，全部代码与示例数据均从零编写并脱敏。

---

## 核心功能 | Features

1. **中英双语界面（ZH / EN Live Switch）**
   - 可视化控制台右上角下拉框支持 **`中文` / `English`** 实时切换，所有页签、按钮、表头、过滤分组与状态即时刷新，无需重启窗口。
   - UE5 顶栏 `Tools` 菜单语言可通过 `Config/wwise_rules.json` 的 `"ui_language"`（`"zh"` 或 `"en"`）配置。
2. **零依赖 WAAPI 实时连通与对象浏览（Wwise Live Explorer）**
   - 默认直连 Wwise HTTP WAAPI 端点 **`http://127.0.0.1:8090/waapi`**（仅用 Python 标准库 `urllib.request`，**无需 `pip install waapi-client`**，UE5 内嵌 Python 开箱即用；若填 `ws://` 且已安装 `waapi-client` 亦可兼容）。
   - 打开窗口自动探测连通状态，显示绿灯/红灯、Wwise 版本、PID、工程名、`.wproj` 路径、语言/平台与默认导入节点。
   - 实时读取并展示 Wwise 工程中的 **Events / SoundBanks / Containers / Busses / Actor-Mixer** 对象树，支持按分组过滤。
   - 自动适配 **Wwise 2026+** 默认导入根路径（`\Containers\Default Work Unit`）与旧版（`\Actor-Mixer Hierarchy\Default Work Unit`）。
3. **一键生成 SoundBanks（`ak.wwise.core.soundbank.generate`）**
   - 支持全量生成或指定 SoundBank 名称（逗号分隔）生成。
   - 支持 `Force Rebuild`（强制重建）开关。
   - 自动读取当前 Wwise 工程的平台与语言列表，生成后实时回显错误/警告数及日志。
4. **音频清单门禁校验（CSV / JSON Manifest Gate）**
   - 校验项：必填字段、Event ID / Event Name / SoundBank / Wwise 路径正则、Event ID & Name 查重、类别/分包层级/语言枚举、单事件并发预算（`max_voices`）、`.wav` 文件存在性与体积上限、路径越界拦截（防 `..` 穿越）。
   - 校验失败（`FAIL`）时自动中止导入以保护 Wwise 工程，并生成可机读 JSON 与可读 Markdown 报告。
5. **双模批量导入后端（Live WAAPI / Mock Dry-Run）**
   - `waapi` 模式：按标准顺序执行 `create SoundBank → audio.import → setProperty (MaxSoundPerInstance / IsLoopingEnabled) → create Event + Action → project.save`。
   - `mock` 模式：无 Wwise 环境（CI / 评审机）下完整模拟创建/更新/跳过与确定性 GUID 回执。
6. **临时占位语音生成（Windows TTS Placeholder）**
   - 致敬 `ak-brodrigue/waapi-python-tools`：正式配音未进棚前，调用 Windows `System.Speech.Synthesis` 将台词文本合成为临时 `.wav`（不可用时自动降级生成静音 `.wav`）。
7. **UE DataTable 映射源导出**
   - 同步完成后自动生成标准化 `ue_wwise_events_datatable.csv`（含 `Name / EventName / SoundBank / PackageTier / Language / SoundGuid / EventGuid / UeAssetPath`），可直接用于 UE DataTable 导入/重导。

---

## 目录结构 | Structure

```text
ue5-wwise-audio-plugin/
├── config/wwise_rules.json                 # 规则、默认语言与 WAAPI 端点配置
├── plugin/WwiseAudioPlugin/                # UE5 Editor Python 插件（复制到项目 Plugins/ 即可）
│   ├── WwiseAudioPlugin.uplugin
│   ├── Config/wwise_rules.json
│   └── Content/Python/
│       ├── init_unreal.py                  # UE Editor 启动入口 & 自动注册 Tools 菜单
│       ├── ue_menu_ui.py                   # 中英双语双页签 Tkinter 可视化控制台
│       ├── waapi_backend.py                # 零依赖 HTTP WAAPI / WAMP / Mock 后端 + SoundBank 生成
│       ├── manifest_validator.py           # 零依赖 CSV/JSON 门禁校验引擎
│       ├── tts_placeholder.py              # Windows TTS 临时占位语音生成
│       ├── ue_wwise_sync.py                # UE DataTable CSV 导出与资产存在性检查
│       └── report_generator.py             # JSON / Markdown 报告生成
├── samples/                                # 脱敏示例清单（dirty / clean）
└── scripts/
    ├── open_ui.py                          # 脱离 UE 直接打开可视化控制台
    ├── run_pipeline.py                     # 统一 CLI
    ├── run_demo.py                         # 生成测试 .wav 并跑通 dirty FAIL -> clean PASS 闭环
    └── run_unit_tests.py                   # 单元测试套件（6/6）
```

---

## 重要概念区分：WAAPI vs Remote Connection

| 通道 | 连接双方 | 用途 |
|---|---|---|
| **WAAPI (`8090` HTTP / `8080` WS)** | 本插件 / UE 编辑器 ↔ **Wwise 编辑器** | 读工程信息与对象树、批量导音频、建 Event/SoundBank、一键生成 SoundBank |
| **Remote Connection (`UDP 24024`)** | Wwise ↔ **运行中的游戏进程（SoundEngine）** | 运行时 Profiler、Voices 监控、实时调音/RTPC（需安装官方 `Wwise Unreal Integration` 插件） |

两者**互不冲突，分别负责编辑期自动化与运行时联调**。

---

## 安装与使用 | Quick Start

### 1. 安装到 UE5 工程
1. 将 `plugin/WwiseAudioPlugin` 复制到目标工程的 `<Project>/Plugins/WwiseAudioPlugin`。
2. 在 `<Project>.uproject` 中添加（确保已开启 `PythonScriptPlugin` 与 `EditorScriptingUtilities`）：
   ```json
   { "Name": "WwiseAudioPlugin", "Enabled": true }
   ```
3. 重启 UE5 编辑器，在顶栏 **`Tools` → `Wwise 音频插件 (WAAPI)`** 下可看到：
   - 打开 Wwise 控制台（中/英双语）
   - 一键生成 Wwise SoundBanks（全部）
   - 检测 Wwise 连通状态（输出日志）
   - 生成临时占位语音（TTS）

### 2. 脱离 UE5 直接运行

```bash
# 打开中英双语可视化控制台
python scripts/open_ui.py

# 一键闭环演示（dirty FAIL -> clean PASS + Mock WAAPI + UE DataTable CSV）
python scripts/run_demo.py

# 运行单元测试
python scripts/run_unit_tests.py

# 命令行直接跑真实 WAAPI 同步
python scripts/run_pipeline.py --manifest samples/audio_manifest_clean.csv --wav-root samples --backend waapi
```

---

## UE5 + Wwise 2026.1.5 实机联调避坑记录

1. **Wwise `Remote Connections` 显示 `Available (0)`**：
   - 先确认 Wwise 中已生成至少一次 SoundBanks，生成 `GeneratedSoundBanks\ProjectInfo.json` 与 `Init.bnk`。
   - 检查 UE 工程 `Config/DefaultGame.ini` 中 `[/Script/AkAudio.AkSettings]` 的 **`RootOutputPath`** 不能为空，必须指向 `GeneratedSoundBanks` 根目录（如 `RootOutputPath=(Path="E:/YourWwiseProject/GeneratedSoundBanks")`）。否则 `FAkAudioModule::StartupModule()` 会静默跳过 `InitializeAkAudioDevice()`，不会开启 `UDP 24024` 发现端口。
2. **WAAPI 报错 `ak.wwise.locked`**：
   - 当 Wwise 正打开模态弹窗（如 `Remote Connection` 对话框）时，WAAPI 会被独占锁定，关闭弹窗后即可恢复。
3. **默认导入根路径变更**：
   - Wwise 2026+ 默认导入根路径为 `\Containers\Default Work Unit`（替代旧版 `\Actor-Mixer Hierarchy\Default Work Unit`），本插件已自动从 `ak.wwise.core.getProjectInfo` 读取兼容。

---

## License

MIT
