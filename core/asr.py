"""语音转写（可选拓展）：优先本地 faster-whisper，未安装时优雅降级。

只把用户的口头回答转成文字；不做 AI 语音输出。模型缓存默认放
D 盘（D:\\面试陪练官\\models），目录不可用时回退到项目内 models/。
"""

from __future__ import annotations

import io
import math
import os
import threading
from pathlib import Path

# 国内网络优先走镜像下载模型（不覆盖用户已设置的端点）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

_MODEL = None
_MODEL_NAME = None
_LOCK = threading.Lock()


def model_dir() -> str:
    env = os.environ.get("ASR_MODEL_DIR")
    if env:
        return env
    # 本机（Windows）优先用 D 盘缓存，避免模型进交付目录；
    # 云端是 Linux 容器，没有 D 盘，直接用项目内 models/（容器内临时目录）。
    if os.name == "nt":
        target = Path("D:/面试陪练官/models")
        try:
            target.mkdir(parents=True, exist_ok=True)
            return str(target)
        except OSError:
            pass
    local = Path(__file__).resolve().parents[1] / "models"
    local.mkdir(parents=True, exist_ok=True)
    return str(local)


def available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def to_simplified(text: str) -> str:
    """把繁体转简体；未安装 OpenCC 时原样返回。"""
    if not text:
        return text
    try:
        from opencc import OpenCC
    except ImportError:
        return text
    try:
        return OpenCC("t2s").convert(text)
    except Exception:
        return text


def transcribe(
    audio_bytes: bytes,
    model_name: str = "base",
    beam_size: int = 3,
) -> dict:
    """把录音转成文字，返回 text / confidence（0-100 代理值）/ engine / error。"""
    global _MODEL, _MODEL_NAME
    if not audio_bytes:
        return {"engine": "none", "text": "", "confidence": None, "error": "没有录音数据"}
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return {
            "engine": "none",
            "text": "",
            "confidence": None,
            "error": "未安装语音识别引擎（pip install faster-whisper）",
        }
    try:
        with _LOCK:
            if _MODEL is None or _MODEL_NAME != model_name:
                _MODEL = WhisperModel(
                    model_name,
                    device="cpu",
                    compute_type="int8",
                    download_root=model_dir(),
                )
                _MODEL_NAME = model_name
        segments, info = _MODEL.transcribe(
            io.BytesIO(audio_bytes),
            language="zh",
            beam_size=max(1, min(5, int(beam_size))),
            vad_filter=True,
            # 短录音里沿用上文会让模型反复输出同一句（如连着几次"您好"）或凭空补一句，
            # 关掉后每段独立解码，幻觉明显减少。
            condition_on_previous_text=False,
            initial_prompt="以下是普通话的句子，请用简体中文转写。",
        )
        texts: list[str] = []
        probs: list[float] = []
        for seg in segments:
            texts.append(seg.text)
            logprob = getattr(seg, "avg_logprob", None)
            if logprob is not None:
                probs.append(math.exp(logprob))
        text = to_simplified("".join(texts).strip())
        confidence = round(sum(probs) / len(probs) * 100, 1) if probs else None
        return {
            "engine": "faster_whisper",
            "text": text,
            "confidence": confidence,
            "duration": getattr(info, "duration", None),
            "language": getattr(info, "language", None),
        }
    except Exception as exc:  # 模型缺失、格式不支持等
        return {"engine": "faster_whisper", "text": "", "confidence": None, "error": f"转写失败：{exc}"}
