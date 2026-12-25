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

# 面试回答常见领域词：initial_prompt 提示口语风格与简体输出，hotwords 降低同音错字。
INITIAL_PROMPT = (
    "以下是大学生用普通话回答面试问题的录音，内容可能涉及学生会、班委、社团招新、"
    "宣传部、活动策划和项目答辩，请用简体中文准确转写，保留数字和专有名词。"
)
HOTWORDS = (
    "学生会 班委 宣传部 社团招新 活动策划 项目答辩 迎新活动 学习委员 晚自习 "
    "计算机学院 黑板报 剪映"
)
# 比默认更宽松的语音活动检测：短停顿不被截掉，同时仍过滤静音减少空白段幻觉。
VAD_PARAMETERS = {
    "threshold": 0.35,
    "min_silence_duration_ms": 500,
    "speech_pad_ms": 250,
}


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
    model_name: str = "small",
    beam_size: int = 5,
) -> dict:
    """把录音转成文字，返回 text / confidence（0-100 代理值）/ engine / model / error。"""
    global _MODEL, _MODEL_NAME
    if not audio_bytes:
        return {
            "engine": "none",
            "model": None,
            "text": "",
            "confidence": None,
            "error": "没有录音数据",
        }
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return {
            "engine": "none",
            "model": None,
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
            model = _MODEL
        options = {
            "language": "zh",
            "beam_size": max(1, min(5, int(beam_size))),
            "vad_filter": True,
            "vad_parameters": VAD_PARAMETERS,
            # 短录音里沿用上文会让模型反复输出同一句（如连着几次"您好"）或凭空补一句，
            # 关掉后每段独立解码，幻觉明显减少。
            "condition_on_previous_text": False,
            "initial_prompt": INITIAL_PROMPT,
        }
        try:
            # hotwords 是较新版本 faster-whisper 的参数；旧版本没有时自动跳过。
            import inspect

            if "hotwords" in inspect.signature(model.transcribe).parameters:
                options["hotwords"] = HOTWORDS
        except (TypeError, ValueError):
            pass
        segments, info = model.transcribe(io.BytesIO(audio_bytes), **options)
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
            "model": model_name,
            "text": text,
            "confidence": confidence,
            "duration": getattr(info, "duration", None),
            "language": getattr(info, "language", None),
        }
    except Exception as exc:  # 模型缺失、格式不支持等
        return {
            "engine": "faster_whisper",
            "model": model_name,
            "text": "",
            "confidence": None,
            "error": f"转写失败：{exc}",
        }
