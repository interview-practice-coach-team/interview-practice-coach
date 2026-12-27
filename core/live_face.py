"""连续摄像头采样：只保留聚合指标，不保存视频帧。"""

from __future__ import annotations

from threading import Lock
from time import monotonic

import cv2
from streamlit_webrtc import VideoProcessorBase

from .face_tracker import FaceStatsAccumulator, analyze_frame

MIN_SAMPLE_INTERVAL = 0.3
MAX_ANALYSIS_WIDTH = 640
JPEG_QUALITY = 78


def downscale_for_analysis(image):
    """把高分辨率摄像头帧缩到 640px 宽以内，避免云端 CPU/内存被大帧拖垮。"""
    height, width = image.shape[:2]
    if width <= MAX_ANALYSIS_WIDTH or width <= 0 or height <= 0:
        return image
    scale = MAX_ANALYSIS_WIDTH / float(width)
    new_size = (MAX_ANALYSIS_WIDTH, max(1, int(round(height * scale))))
    return cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)


class LiveFaceProcessor(VideoProcessorBase):
    """限频分析摄像头帧，线程安全地提供当前行为占比。"""

    def __init__(self):
        self._lock = Lock()
        self._stats = FaceStatsAccumulator(sample_interval=MIN_SAMPLE_INTERVAL)
        self._last_sample = 0.0
        self._engine = None
        self._detector = None
        self._last_error = None

    def recv(self, frame):
        now = monotonic()
        if now - self._last_sample >= MIN_SAMPLE_INTERVAL:
            self._last_sample = now
            try:
                image = downscale_for_analysis(frame.to_ndarray(format="bgr24"))
                ok, encoded = cv2.imencode(
                    ".jpg",
                    image,
                    [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY],
                )
                if ok:
                    result = analyze_frame(encoded.tobytes())
                    with self._lock:
                        self._stats.update(result)
                        self._engine = result.get("engine") or self._engine
                        self._detector = result.get("face_detector") or self._detector
            except Exception as exc:
                # 单帧异常只跳过这一帧，不让 WebRTC 处理线程退出。
                with self._lock:
                    self._last_error = f"{type(exc).__name__}: {exc}"[:200]
            finally:
                # 处理完成后重新计时，慢机器上不会形成连续背压队列。
                self._last_sample = monotonic()
        return frame

    def snapshot(self) -> dict:
        with self._lock:
            result = self._stats.summary()
            result["engine"] = self._engine
            result["face_detector"] = self._detector
            result["last_error"] = self._last_error
            return result
