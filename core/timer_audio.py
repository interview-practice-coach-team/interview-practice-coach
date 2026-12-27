"""限时训练的内置提示音。

提示音完全由代码合成，不依赖外部音频文件或浏览器自动播放的远程资源；
音量刻意保持克制：思考/开始只提示一次，回答最后 10 秒每秒轻响，到时再给
一段更明显但不过分刺耳的结束音。返回的 WAV 可直接作为 data URI 嵌入页面。
"""

from __future__ import annotations

import base64
import io
import math
import struct
import wave
from functools import lru_cache

SAMPLE_RATE = 16000
SAMPLE_WIDTH = 2
CHANNELS = 1

# (频率 Hz, 时长秒, 相对音量)
_SOUNDS: dict[str, tuple[tuple[float, float, float], ...]] = {
    "thinking": ((659.25, 0.12, 0.07),),
    "answering": ((523.25, 0.10, 0.07), (659.25, 0.14, 0.075)),
    "tick": ((1040.0, 0.045, 0.055),),
    "timeup": ((392.0, 0.18, 0.13), (293.66, 0.30, 0.11)),
}


def _tone_samples(
    freq: float,
    duration: float,
    volume: float,
    *,
    sample_rate: int = SAMPLE_RATE,
) -> list[int]:
    """合成一段带淡入淡出的柔和提示音，避免方波爆音。"""
    count = max(1, int(sample_rate * duration))
    attack = min(0.008, duration * 0.25)
    release = min(0.045, duration * 0.45)
    samples: list[int] = []
    for i in range(count):
        t = i / sample_rate
        envelope = 1.0
        if attack > 0 and t < attack:
            envelope = t / attack
        remaining = duration - t
        if release > 0 and remaining < release:
            envelope = min(envelope, max(0.0, remaining / release))
        # 主音 + 很轻的二次谐波，听感更接近计时器“叮”而不是测试蜂鸣。
        phase = 2.0 * math.pi * freq * t
        signal = math.sin(phase) + 0.18 * math.sin(phase * 2.0)
        value = int(max(-1.0, min(1.0, signal * volume * envelope)) * 32767)
        samples.append(value)
    return samples


@lru_cache(maxsize=8)
def wav_bytes(kind: str) -> bytes:
    """返回指定类型的 16-bit 单声道 WAV 字节。"""
    if kind not in _SOUNDS:
        raise ValueError(f"未知提示音类型：{kind}")
    samples: list[int] = []
    for freq, duration, volume in _SOUNDS[kind]:
        samples.extend(_tone_samples(freq, duration, volume))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()


@lru_cache(maxsize=8)
def data_uri(kind: str) -> str:
    """返回可直接放进 ``<audio src>`` 的 data URI。"""
    encoded = base64.b64encode(wav_bytes(kind)).decode("ascii")
    return f"data:audio/wav;base64,{encoded}"


def audio_tag(kind: str, *, autoplay: bool = True) -> str:
    """生成无可见控件的一小段 HTML 音频标签。"""
    autoplay_attr = ' autoplay="autoplay"' if autoplay else ""
    return (
        f'<audio class="timer-sound timer-sound-{kind}" preload="auto" '
        f'playsinline{autoplay_attr} src="{data_uri(kind)}"></audio>'
    )
