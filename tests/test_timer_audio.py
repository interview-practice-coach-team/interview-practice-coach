"""限时提示音生成测试：纯内存 WAV，不依赖音频设备。"""

from __future__ import annotations

import io
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import timer_audio


def check(name: str, cond: bool, detail: str = ""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  -> {detail}" if detail else ""))
    if not cond:
        raise SystemExit(1)


def _info(kind: str) -> dict:
    raw = timer_audio.wav_bytes(kind)
    check(f"{kind} 是有效 WAV", raw[:4] == b"RIFF" and raw[8:12] == b"WAVE", str(raw[:12]))
    with wave.open(io.BytesIO(raw), "rb") as wf:
        return {
            "channels": wf.getnchannels(),
            "width": wf.getsampwidth(),
            "rate": wf.getframerate(),
            "duration": wf.getnframes() / wf.getframerate(),
        }


def main():
    print("== 限时提示音 ==")
    infos = {kind: _info(kind) for kind in ("thinking", "answering", "tick", "timeup")}
    check(
        "提示音均为单声道 16-bit WAV",
        all(x["channels"] == 1 and x["width"] == 2 for x in infos.values()),
        str(infos),
    )
    check(
        "倒计时滴答足够短，不喧宾夺主",
        infos["tick"]["duration"] <= 0.12,
        str(infos["tick"]["duration"]),
    )
    check(
        "到时提示音比滴答更完整",
        infos["timeup"]["duration"] >= infos["tick"]["duration"] * 4,
        str(infos),
    )
    for kind in ("tick", "timeup"):
        uri = timer_audio.data_uri(kind)
        check(
            f"{kind} 可直接嵌入浏览器",
            uri.startswith("data:audio/wav;base64,") and len(uri) > 200,
            uri[:48],
        )
    try:
        timer_audio.wav_bytes("unknown")
    except ValueError:
        check("未知提示音类型明确报错", True)
    else:
        check("未知提示音类型明确报错", False)
    print("\nTIMER AUDIO TESTS PASSED")


if __name__ == "__main__":
    main()
