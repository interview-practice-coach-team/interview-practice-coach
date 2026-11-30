"""语音节奏分析（可选拓展）。

只做客观、可解释的节奏指标：总时长、有效说话时长、停顿次数、最长停顿，
结合文本时再给出语速与口头禅计数。纯标准库实现，离线可用、无外部程序依赖。
"""

from __future__ import annotations

import io
import math
import struct
import wave

FILLERS = ("然后", "那个", "就是", "这个", "嗯", "呃", "啊")

WINDOW_MS = 50
PAUSE_MIN_MS = 300
SILENCE_FLOOR = 500  # 16-bit PCM 的绝对静音阈值
SILENCE_RATIO = 0.08  # 相对最大 RMS 的静音阈值比例


def _rms(samples: list[int]) -> float:
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def analyze_audio(
    wav_bytes: bytes,
    reference_text: str | None = None,
    window_ms: int = WINDOW_MS,
    pause_min_ms: int = PAUSE_MIN_MS,
) -> dict:
    """解析 WAV 并返回客观节奏指标；解析失败返回 {"error": "..."}。"""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            params = wf.getparams()
            nchannels = params.nchannels
            sampwidth = params.sampwidth
            framerate = params.framerate
            nframes = params.nframes
            raw = wf.readframes(nframes)
    except (wave.Error, EOFError, ValueError) as exc:
        return {"error": f"无法解析音频：{exc}"}

    if sampwidth != 2:
        return {"error": f"仅支持 16-bit PCM，当前为 {sampwidth * 8} 位"}
    if nchannels not in (1, 2):
        return {"error": f"声道数需为 1 或 2，当前为 {nchannels}"}
    if framerate <= 0 or nframes <= 0:
        return {"error": "采样率或帧数无效"}

    sample_count = len(raw) // 2
    samples = struct.unpack(f"<{sample_count}h", raw)

    total_duration = nframes / framerate
    window_frames = max(1, int(framerate * window_ms / 1000))
    window_samples = window_frames * nchannels

    rms_values: list[float] = []
    for i in range(0, len(samples), window_samples):
        chunk = samples[i : i + window_samples]
        if len(chunk) < window_samples // 2:
            break
        rms_values.append(_rms(chunk))

    if not rms_values:
        return {
            "duration_seconds": round(total_duration, 2),
            "speech_seconds": 0.0,
            "silence_seconds": round(total_duration, 2),
            "pause_count": 0,
            "longest_pause_seconds": 0.0,
            "note": "音频过短或为空",
        }

    max_rms = max(rms_values)
    threshold = max(float(SILENCE_FLOOR), SILENCE_RATIO * max_rms)
    is_speech = [r > threshold for r in rms_values]
    window_sec = window_ms / 1000

    first = next((i for i, s in enumerate(is_speech) if s), None)
    last = next((i for i in range(len(is_speech) - 1, -1, -1) if is_speech[i]), None)

    if first is None:
        result = {
            "duration_seconds": round(total_duration, 2),
            "speech_seconds": 0.0,
            "silence_seconds": round(total_duration, 2),
            "pause_count": 0,
            "longest_pause_seconds": 0.0,
        }
    else:
        pause_count = 0
        longest = 0.0
        run = 0
        for i in range(first, last + 1):
            if not is_speech[i]:
                run += 1
            else:
                if run * window_sec >= pause_min_ms / 1000:
                    pause_count += 1
                    longest = max(longest, run * window_sec)
                run = 0

        speech_windows = sum(1 for s in is_speech if s)
        speech_seconds = speech_windows * window_sec
        result = {
            "duration_seconds": round(total_duration, 2),
            "speech_seconds": round(speech_seconds, 2),
            "silence_seconds": round(total_duration - speech_seconds, 2),
            "pause_count": pause_count,
            "longest_pause_seconds": round(longest, 2),
        }

    if reference_text:
        text = "".join(reference_text.split())
        if result["speech_seconds"] > 0:
            result["speech_rate"] = round(len(text) / result["speech_seconds"] * 60, 1)
        result["filler_count"] = sum(reference_text.count(f) for f in FILLERS)

    return result


def analyze_recorded_audio(audio_bytes: bytes, reference_text: str | None = None) -> dict:
    """分析浏览器录音。WAV 直接解析；其他格式（如 webm）用 faster-whisper 解码后转 WAV。"""
    result = analyze_audio(audio_bytes, reference_text)
    if "error" not in result:
        return result
    try:
        import numpy as np
        from faster_whisper.audio import decode_audio
    except ImportError:
        return result
    try:
        pcm = decode_audio(io.BytesIO(audio_bytes), sampling_rate=16000)
        arr = np.clip(np.asarray(pcm), -1.0, 1.0)
        pcm16 = (arr * 32767).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(pcm16.tobytes())
        return analyze_audio(buf.getvalue(), reference_text)
    except Exception as exc:
        return {"error": f"无法解码录音：{exc}"}
