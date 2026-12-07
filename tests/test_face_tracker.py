"""仪态参考纯逻辑自测（不依赖 mediapipe/cv2，只测聚合与降级入口）。

    python tests/test_face_tracker.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.face_tracker import FaceStatsAccumulator, analyze_frame, available, summarize


def test_empty_input():
    res = analyze_frame(b"")
    assert res["engine"] == "none"
    assert res["face_detected"] is False


def test_accumulator_ratios():
    acc = FaceStatsAccumulator()
    # 3 帧：2 帧有人脸，其中 1 帧看镜头+微笑，1 帧低头
    acc.update({"face_detected": True, "looking_at_camera": True, "head_down": False, "side_face": False, "smile": True})
    acc.update({"face_detected": True, "looking_at_camera": False, "head_down": True, "side_face": False, "smile": False})
    acc.update({"face_detected": False})
    s = acc.summary()
    assert s["frames"] == 3
    assert s["face_frames"] == 2
    assert s["face_present_ratio"] == round(2 / 3, 3)
    assert s["looking_ratio"] == 0.5
    assert s["head_down_ratio"] == 0.5
    assert s["smile_frame_ratio"] == 0.5
    assert s["side_ratio"] == 0.0


def test_summarize_engine():
    frames = [
        {"engine": "mediapipe", "face_detected": True, "looking_at_camera": True, "smile": False, "head_down": False, "side_face": False},
        {"engine": "mediapipe", "face_detected": False},
    ]
    s = summarize(frames)
    assert s["engine"] == "mediapipe"
    assert s["looking_ratio"] == 1.0


def test_summarize_empty():
    s = summarize([])
    assert s["frames"] == 0
    assert s["looking_ratio"] is None
    assert s["face_present_ratio"] == 0.0


def test_face_landmarker_runtime():
    if not available():
        return
    import cv2
    import numpy as np

    ok, image = cv2.imencode(".png", np.zeros((160, 160, 3), dtype=np.uint8))
    assert ok
    result = analyze_frame(image.tobytes())
    assert result["engine"] == "mediapipe"
    assert result["face_detected"] is False


if __name__ == "__main__":
    test_empty_input()
    test_accumulator_ratios()
    test_summarize_engine()
    test_summarize_empty()
    test_face_landmarker_runtime()
    print("FACE TRACKER TESTS PASSED")
