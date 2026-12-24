"""连续摄像头采样：只保留聚合指标，不保存视频帧。"""

from __future__ import annotations

from threading import Lock
from time import monotonic

import cv2
from streamlit_webrtc import VideoProcessorBase

from .face_tracker import FaceStatsAccumulator, analyze_frame


class LiveFaceProcessor(VideoProcessorBase):
    """限频分析摄像头帧，线程安全地提供当前行为占比。"""

    def __init__(self):
        self._lock = Lock()
        self._stats = FaceStatsAccumulator(sample_interval=0.3)
        self._last_sample = 0.0
        self._engine = None
        self._detector = None

    def recv(self, frame):
        now = monotonic()
        if now - self._last_sample >= 0.3:
            self._last_sample = now
            image = frame.to_ndarray(format="bgr24")
            ok, encoded = cv2.imencode(".jpg", image)
            if ok:
                result = analyze_frame(encoded.tobytes())
                with self._lock:
                    self._stats.update(result)
                    self._engine = result.get("engine") or self._engine
                    self._detector = result.get("face_detector") or self._detector
        return frame

    def snapshot(self) -> dict:
        with self._lock:
            result = self._stats.summary()
            result["engine"] = self._engine
            result["face_detector"] = self._detector
            return result
