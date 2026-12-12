# -*- coding: utf-8 -*-
"""
tts_placeholder.py
致敬 ak-brodrigue/waapi-python-tools 的临时占位语音生成工具。

策划/音频在正式配音进棚前，可将台词文本（如 Notes / Manifest 文本）快速合成为临时 .wav 文件：
- Windows 优先调用 PowerShell System.Speech.Synthesis (零第三方依赖)
- 若当前环境不可用或指定 fallback_silence=True，自动降级生成合法静音 .wav，保证管线不断流
"""

from __future__ import annotations

import platform
import struct
import subprocess
import wave
from pathlib import Path
from typing import Dict


def _write_silence_wav(output_path: Path, duration_sec: float = 0.5, sample_rate: int = 16000) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    frames = max(160, int(sample_rate * duration_sec))
    silence = struct.pack("<" + "h" * frames, *([0] * frames))
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(silence)


def generate_tts_wav(
    text: str,
    output_path: str | Path,
    use_system_tts: bool = True,
    fallback_silence: bool = True,
) -> Dict[str, str]:
    """将文本生成为临时占位 .wav 文件，返回模式与输出路径信息。"""
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    safe_text = (text or "").replace("'", "''").strip()
    if not safe_text:
        safe_text = "placeholder audio"

    if use_system_tts and platform.system() == "Windows":
        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.SetOutputToWaveFile('{str(out)}'); "
            f"$s.Speak('{safe_text}'); "
            "$s.Dispose();"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=20,
            )
            if proc.returncode == 0 and out.exists() and out.stat().st_size > 0:
                return {"mode": "windows_tts", "path": str(out), "status": "OK"}
        except Exception:
            pass

    if fallback_silence:
        _write_silence_wav(out)
        return {"mode": "silence_fallback", "path": str(out), "status": "OK"}

    raise RuntimeError(f"Failed to synthesize TTS audio for '{text}' and fallback_silence is False.")
