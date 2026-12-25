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
            "pause_segments": [],
        }
    else:
        pause_count = 0
        longest = 0.0
        run = 0
        pause_segments: list[dict] = []
        for i in range(first, last + 1):
            if not is_speech[i]:
                run += 1
            else:
                if run * window_sec >= pause_min_ms / 1000:
                    pause_count += 1
                    longest = max(longest, run * window_sec)
                    pause_segments.append(
                        {
                            "start_seconds": round((i - run) * window_sec, 2),
                            "duration_seconds": round(run * window_sec, 2),
                        }
                    )
                run = 0

        speech_windows = sum(1 for s in is_speech if s)
        speech_seconds = speech_windows * window_sec
        result = {
            "duration_seconds": round(total_duration, 2),
            "speech_seconds": round(speech_seconds, 2),
            "silence_seconds": round(total_duration - speech_seconds, 2),
            "pause_count": pause_count,
            "longest_pause_seconds": round(longest, 2),
            "pause_segments": pause_segments,
        }

    if reference_text:
        text = "".join(reference_text.split())
        if result["speech_seconds"] > 0:
            result["speech_rate"] = round(len(text) / result["speech_seconds"] * 60, 1)
        breakdown = {}
        for filler in FILLERS:
            count = reference_text.count(filler)
            if count:
                breakdown[filler] = count
        result["filler_count"] = sum(breakdown.values())
        result["filler_breakdown"] = breakdown
        duration_minutes = result["duration_seconds"] / 60 if result["duration_seconds"] else 0
        result["filler_rate_per_minute"] = (
            round(result["filler_count"] / duration_minutes, 1)
            if duration_minutes > 0
            else 0.0
        )
        result["filler_per_100_chars"] = (
            round(result["filler_count"] / max(1, len(text)) * 100, 1)
        )
        result["first_speech_delay_seconds"] = (
            round(first * window_sec, 2) if first is not None else None
        )
        result["speech_ratio"] = (
            round(result["speech_seconds"] / result["duration_seconds"], 3)
            if result["duration_seconds"] > 0
            else 0.0
        )
        result["hint"] = feedback_hint(result)

    return result


def feedback_hint(result: dict) -> str:
    """把客观节奏数据转成一条最值得行动的提示，不做性格或情绪评价。"""
    fillers = int(result.get("filler_count") or 0)
    filler_rate = float(result.get("filler_rate_per_minute") or 0)
    rate = float(result.get("speech_rate") or 0)
    pauses = int(result.get("pause_count") or 0)
    delay = float(result.get("first_speech_delay_seconds") or 0)
    if filler_rate >= 8:
        breakdown = result.get("filler_breakdown") or {}
        top = max(breakdown, key=breakdown.get) if breakdown else ""
        focus = f"，最常出现的是“{top}”" if top else ""
        return f"口头禅约 {filler_rate:.1f} 次/分钟{focus}；下一次先减少重复连接词。"
    if rate >= 360:
        return f"语速约 {rate:.0f} 字/分钟，偏快；下一次在关键结论后主动停半秒。"
    if rate and rate <= 130:
        return f"语速约 {rate:.0f} 字/分钟，偏慢；先把回答分成三点再展开。"
    if pauses >= 4:
        return f"共停顿 {pauses} 次；下一次先说清结构，减少句中断开。"
    if delay >= 2:
        return f"开口前等待约 {delay:.1f} 秒；可以先复述问题并给出一句结论。"
    if fillers >= 2:
        return f"出现 {fillers} 次口头禅；不必追求完全消失，先替换最高频的一个。"
    return "回答节奏较平稳；继续注意先给结论，再补充依据。"


def _decode_for_levels(audio_bytes: bytes):
    """解码为单声道样本序列与采样率，返回 (samples, rate, scale)。

    WAV 优先用标准库解析；其余浏览器录音格式（webm/ogg/mp3 等）再用
    faster-whisper 自带的 av 解码，避免为麦克风自检新增依赖。
    """
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            rate = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        if width == 2 and channels in (1, 2) and rate > 0 and raw:
            count = len(raw) // 2
            samples = struct.unpack(f"<{count}h", raw)
            if channels == 2:
                samples = samples[::2]
            return samples, rate, 32768.0
    except (wave.Error, EOFError, ValueError, struct.error):
        pass
    try:
        import numpy as np
        from faster_whisper.audio import decode_audio

        pcm = decode_audio(io.BytesIO(audio_bytes), sampling_rate=16000)
        arr = np.clip(np.asarray(pcm, dtype=np.float32), -1.0, 1.0)
        if arr.size == 0:
            raise ValueError("没有解码到音频")
        return arr, 16000, 1.0
    except Exception as exc:
        raise ValueError(str(exc)) from exc


def analyze_microphone_sample(audio_bytes: bytes) -> dict:
    """麦克风试音检查：只报告音量、有效说话时长与一条设备/距离提示。

    不做发音、情绪、自信或面试表现判断，也不保存音频。
    """
    if not audio_bytes:
        return {"error": "没有试音数据"}
    try:
        samples, rate, scale = _decode_for_levels(audio_bytes)
    except ValueError as exc:
        return {"error": f"无法解析试音音频：{exc}"}

    values = [float(sample) / scale for sample in samples]
    total = len(values)
    if total == 0 or rate <= 0:
        return {"error": "试音音频为空"}
    duration = total / rate
    peak = max(abs(v) for v in values)
    rms = math.sqrt(sum(v * v for v in values) / total)

    # 以 50ms 窗口估计有效说话时长：相对最大窗口音量低于 8%（或绝对音量很低）算静音。
    window = max(1, int(rate * WINDOW_MS / 1000))
    window_rms: list[float] = []
    for start in range(0, total - window + 1, window):
        chunk = values[start : start + window]
        window_rms.append(math.sqrt(sum(v * v for v in chunk) / len(chunk)))
    max_window = max(window_rms) if window_rms else 0.0
    threshold = max(0.005, 0.08 * max_window)
    speech_seconds = (
        sum(1 for value in window_rms if value > threshold) * window / rate
    )

    if duration < 1.0:
        level = "too_short"
        hint = "试音太短：请说一句 2—3 秒的话，说完稍停再结束试音。"
    elif peak < 0.01 or speech_seconds < 0.25:
        level = "too_quiet"
        hint = (
            "几乎没有收到清晰人声：请检查系统默认输入设备和浏览器的麦克风授权，"
            "靠近麦克风后重新试音。"
        )
    elif peak >= 0.985:
        level = "too_loud"
        hint = "音量过大、已接近爆音：请离麦克风远一点，或调低系统输入音量后重新试音。"
    elif rms < 0.02:
        level = "quiet"
        hint = "音量偏小：可以靠近麦克风一点或调高系统输入音量，再重新试音确认。"
    elif rms > 0.30:
        level = "loud"
        hint = "音量偏大：离麦克风稍远一点，避免喷麦和爆音。"
    else:
        level = "ok"
        hint = "音量正常，可以按正常语速开始作答。"
    return {
        "duration_seconds": round(duration, 2),
        "speech_seconds": round(speech_seconds, 2),
        "rms_dbfs": round(20 * math.log10(max(rms, 1e-9)), 1),
        "peak_dbfs": round(20 * math.log10(max(peak, 1e-9)), 1),
        "level": level,
        "hint": hint,
    }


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
