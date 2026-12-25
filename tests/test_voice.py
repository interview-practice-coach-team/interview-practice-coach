"""语音节奏模块自测：合成带静音间隙的 WAV，离线验证。"""

from __future__ import annotations

import io
import math
import struct
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.voice import analyze_audio, analyze_microphone_sample


def _make_wav(framerate: int = 16000) -> bytes:
    def tone(sec: float, freq: float = 440.0, amp: int = 8000) -> list[int]:
        n = int(framerate * sec)
        return [int(amp * math.sin(2 * math.pi * freq * i / framerate)) for i in range(n)]

    def silence(sec: float) -> list[int]:
        return [0] * int(framerate * sec)

    samples = (
        silence(0.2) + tone(0.6) + silence(0.6) + tone(0.4) + silence(0.5) + tone(0.5) + silence(0.2)
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(framerate)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()


def check(name: str, cond: bool, detail: str = ""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  -> {detail}" if detail else ""))
    if not cond:
        raise SystemExit(1)


def main():
    wav = _make_wav()
    res = analyze_audio(wav, reference_text="嗯，然后我负责组织活动，就是统筹场地。")
    print("解析结果:", res)
    check("总时长约 3.0 秒", abs(res["duration_seconds"] - 3.0) < 0.15, str(res["duration_seconds"]))
    check("停顿 2 次（0.6s 与 0.5s 两个间隙）", res["pause_count"] == 2, str(res["pause_count"]))
    check("有效说话时长约 1.5 秒", 1.2 < res["speech_seconds"] < 1.8, str(res["speech_seconds"]))
    check("语速为正数", res.get("speech_rate", 0) > 0, str(res.get("speech_rate")))
    check("口头禅计数 >= 3", res.get("filler_count", 0) >= 3, str(res.get("filler_count")))
    check("拆出口头禅原词", res.get("filler_breakdown", {}).get("嗯") == 1 and res.get("filler_breakdown", {}).get("然后") == 1, str(res.get("filler_breakdown")))
    check("口头禅按分钟归一", res.get("filler_rate_per_minute", 0) > 50, str(res.get("filler_rate_per_minute")))
    check("记录首次开口延迟", res.get("first_speech_delay_seconds") == 0.2, str(res.get("first_speech_delay_seconds")))
    check("记录有效说话占比", res.get("speech_ratio") == 0.5, str(res.get("speech_ratio")))
    check("给出客观可行动提示", bool(res.get("hint")) and ("口头禅" in res["hint"] or "语速" in res["hint"]), str(res.get("hint")))

    bad = analyze_audio(b"not a wav")
    check("无效输入返回 error", "error" in bad, str(bad))

    print("== 麦克风试音自检 ==")

    def tone_wav(amp: int, seconds: float, framerate: int = 16000) -> bytes:
        n = int(framerate * seconds)
        samples = [
            int(amp * math.sin(2 * math.pi * 440 * i / framerate)) for i in range(n)
        ]
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(framerate)
            wf.writeframes(struct.pack(f"<{n}h", *samples))
        return buf.getvalue()

    normal = analyze_microphone_sample(tone_wav(8000, 2.0))
    check("正常音量判定为 ok", normal.get("level") == "ok", str(normal))
    check("自检给出正常提示", "正常" in normal.get("hint", ""), str(normal.get("hint")))
    check("自检记录时长与音量", normal.get("duration_seconds") == 2.0 and normal.get("rms_dbfs", 0) < 0, str(normal))

    quiet = analyze_microphone_sample(tone_wav(100, 2.0))
    check("极低音量判定为 too_quiet", quiet.get("level") == "too_quiet", str(quiet))
    check("低音量提示检查设备与距离", "麦克风" in quiet.get("hint", ""), str(quiet.get("hint")))

    loud = analyze_microphone_sample(tone_wav(20000, 2.0))
    check("过大音量判定为 loud", loud.get("level") == "loud", str(loud))

    short = analyze_microphone_sample(tone_wav(8000, 0.5))
    check("不足 1 秒判定为 too_short", short.get("level") == "too_short", str(short))

    empty_sample = analyze_microphone_sample(b"")
    check("空试音返回 error", "error" in empty_sample, str(empty_sample))

    print("\nVOICE TESTS PASSED")


if __name__ == "__main__":
    main()
