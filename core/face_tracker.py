"""仪态参考：采样帧 + 客观、可解释的行为指标。

与语音节奏同一套哲学：只测可测量的行为，不做情绪判断。
优先用 MediaPipe Face Landmarker 提取面部关键点，再用几何比例算出
微笑度、眼睛开合、头部偏航/俯仰；未安装 mediapipe 时回退到
YuNet + OpenCV Haar（只给有限的行为参考）。

单帧分析 + FaceStatsAccumulator 多帧聚合，输出"帧占比"级别的
行为报告，且每个指标都由可解释的公式算出。

连续摄像头采样使用限频帧聚合；静态拍照模式的占比只代表用户主动拍摄的帧。
"""

from __future__ import annotations

import math
from pathlib import Path
from threading import Lock

# 经验阈值（用脸宽归一化后的比例）。这些是标定起点，不是学术结论，
# 报告里需如实写明"经验阈值 + 标定样本"，不宣称有情绪识别依据。
SMILE_RATIO = 0.42   # 微笑：嘴宽 / 脸宽
EAR_CLOSED = 0.20    # 眼睛开合度低于此值视为闭眼
YAW_SIDE = 0.16      # |偏航| 超过此值视为侧脸
PITCH_DOWN = 0.32    # 俯仰超过此值视为明显低头

# MediaPipe 面部关键点索引（Face Mesh 拓扑）
LM_NOSE = 1
LM_LEFT_EYE_OUT = 33
LM_LEFT_EYE_IN = 133
LM_LEFT_EYE_TOP = 159
LM_LEFT_EYE_BOT = 145
LM_RIGHT_EYE_OUT = 263
LM_RIGHT_EYE_IN = 362
LM_RIGHT_EYE_TOP = 386
LM_RIGHT_EYE_BOT = 374
LM_MOUTH_L = 61
LM_MOUTH_R = 291
LM_CHEEK_L = 234
LM_CHEEK_R = 454

_face_mesh = None
_face_landmarker = None
_engine_lock = Lock()
_ASSET_DIR = Path(__file__).resolve().parent / "assets"
_FACE_LANDMARKER_MODEL = _ASSET_DIR / "face_landmarker.task"


def available() -> bool:
    """MediaPipe 关键点引擎是否可用。"""
    try:
        import mediapipe as mp
    except ImportError:
        return False
    return (
        hasattr(mp, "tasks") and _FACE_LANDMARKER_MODEL.is_file()
    ) or hasattr(mp, "solutions")


def _dist(a: tuple, b: tuple) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _get_face_mesh():
    global _face_mesh, _face_landmarker
    with _engine_lock:
        if _face_landmarker is not None:
            return _face_landmarker
        if _face_mesh is None:
            import mediapipe as mp

            if hasattr(mp, "tasks") and _FACE_LANDMARKER_MODEL.is_file():
                options = mp.tasks.vision.FaceLandmarkerOptions(
                    base_options=mp.tasks.BaseOptions(
                        model_asset_path=str(_FACE_LANDMARKER_MODEL)
                    ),
                    running_mode=mp.tasks.vision.RunningMode.IMAGE,
                    num_faces=1,
                )
                _face_landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(options)
                return _face_landmarker

            _face_mesh = mp.solutions.face_mesh.FaceMesh(
                static_image_mode=True,
                max_num_faces=1,
                refine_landmarks=False,
                min_detection_confidence=0.5,
            )
        return _face_mesh


def _mediapipe_frame(image_bytes: bytes) -> dict:
    import cv2
    import mediapipe as mp
    import numpy as np

    arr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return {"face_detected": False, "reason": "图片无法解析"}
    brightness = float(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).mean())
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    landmarker = _get_face_mesh()
    with _engine_lock:
        is_tasks_api = _face_landmarker is not None
        if is_tasks_api:
            results = landmarker.detect(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            )
        else:
            results = landmarker.process(rgb)
    if is_tasks_api:
        if not results.face_landmarks:
            return {"face_detected": False, "reason": "未检测到人脸：请正对摄像头、保证光线充足"}
        lm = results.face_landmarks[0]
    else:
        if not results.multi_face_landmarks:
            return {"face_detected": False, "reason": "未检测到人脸：请正对摄像头、保证光线充足"}
        lm = results.multi_face_landmarks[0].landmark
    pts = {
        i: (lm[i].x, lm[i].y)
        for i in (
            LM_NOSE,
            LM_LEFT_EYE_OUT, LM_LEFT_EYE_IN, LM_LEFT_EYE_TOP, LM_LEFT_EYE_BOT,
            LM_RIGHT_EYE_OUT, LM_RIGHT_EYE_IN, LM_RIGHT_EYE_TOP, LM_RIGHT_EYE_BOT,
            LM_MOUTH_L, LM_MOUTH_R, LM_CHEEK_L, LM_CHEEK_R,
        )
    }

    face_w = _dist(pts[LM_CHEEK_L], pts[LM_CHEEK_R])
    if face_w <= 0:
        return {"face_detected": False, "reason": "人脸过小或无法测量"}

    mouth_w = _dist(pts[LM_MOUTH_L], pts[LM_MOUTH_R])
    smile_ratio = mouth_w / face_w

    left_ear = _dist(pts[LM_LEFT_EYE_TOP], pts[LM_LEFT_EYE_BOT]) / max(
        _dist(pts[LM_LEFT_EYE_OUT], pts[LM_LEFT_EYE_IN]), 1e-6
    )
    right_ear = _dist(pts[LM_RIGHT_EYE_TOP], pts[LM_RIGHT_EYE_BOT]) / max(
        _dist(pts[LM_RIGHT_EYE_OUT], pts[LM_RIGHT_EYE_IN]), 1e-6
    )
    ear = (left_ear + right_ear) / 2

    center_x = (pts[LM_CHEEK_L][0] + pts[LM_CHEEK_R][0]) / 2
    yaw = (pts[LM_NOSE][0] - center_x) / face_w
    eye_y = (pts[LM_LEFT_EYE_OUT][1] + pts[LM_RIGHT_EYE_OUT][1]) / 2
    pitch = (pts[LM_NOSE][1] - eye_y) / face_w
    xs = [pt[0] for pt in pts.values()]
    ys = [pt[1] for pt in pts.values()]
    bbox_center_x = (min(xs) + max(xs)) / 2
    bbox_center_y = (min(ys) + max(ys)) / 2

    smile = smile_ratio >= SMILE_RATIO
    eyes_open = ear > EAR_CLOSED
    side_face = abs(yaw) >= YAW_SIDE
    head_down = pitch >= PITCH_DOWN
    looking = (not side_face) and (not head_down) and eyes_open
    reasons = []
    if brightness < 55:
        reasons.append("光线偏暗")
    elif brightness > 225:
        reasons.append("画面偏亮")
    if face_w < 0.16:
        reasons.append("离镜头过远")
    elif face_w > 0.55:
        reasons.append("离镜头过近")
    if not (0.28 <= bbox_center_x <= 0.72 and 0.18 <= bbox_center_y <= 0.78):
        reasons.append("脸部不够居中")

    return {
        "face_detected": True,
        "smile": smile,
        "smile_ratio": round(smile_ratio, 3),
        "ear": round(ear, 3),
        "yaw": round(yaw, 3),
        "pitch": round(pitch, 3),
        "brightness": round(brightness, 1),
        "face_size_ratio": round(face_w, 3),
        "face_center": [round(bbox_center_x, 3), round(bbox_center_y, 3)],
        "preflight_ok": not reasons,
        "preflight_reason": "；".join(reasons) if reasons else "人脸位置和亮度合适",
        "side_face": side_face,
        "head_down": head_down,
        "looking_at_camera": looking,
    }


def _haar_frame(image_bytes: bytes) -> dict:
    """回退：复用 OpenCV Haar 的单张分析，只给布尔指标。"""
    from . import expression

    try:
        res = expression.analyze_face(image_bytes)
    except Exception as exc:
        return {
            "face_detected": False,
            "reason": f"摄像头分析组件不可用：{exc}",
            "preflight_ok": False,
            "preflight_reason": "分析组件不可用",
        }
    if not res.get("available"):
        return {"face_detected": False, "reason": res.get("reason", "摄像头不可用")}
    return {
        "face_detected": bool(res.get("face_detected")),
        "smile": bool(res.get("smile")),
        "looking_at_camera": bool(res.get("looking_at_camera")),
        "face_detector": res.get("face_detector"),
        "head_down": None,  # Haar 无朝向信息，不计入
        "side_face": None,
        "smile_ratio": None,
        "ear": None,
        "yaw": None,
        "pitch": None,
        "preflight_ok": None if res.get("face_detected") else False,
        "preflight_reason": (
            "基础人脸检测通过；当前回退引擎无法评价光线和构图"
            if res.get("face_detected")
            else "基础人脸检测未通过"
        ),
        "reason": None if res.get("face_detected") else res.get("summary"),
    }


def preflight_message(result: dict) -> str:
    if not result.get("face_detected"):
        reason = result.get("reason") or "未检测到人脸"
        return f"{reason}；请调整位置或光线后重新拍摄。"
    if result.get("preflight_ok") is None:
        return f"基础检测通过：{result.get('preflight_reason') or '当前引擎仅支持有限自检'}。"
    if result.get("preflight_ok") is False:
        return f"建议重新拍摄：{result.get('preflight_reason') or '画面需要调整'}。"
    return f"拍摄自检通过：{result.get('preflight_reason') or '人脸位置和亮度合适'}。"


def analyze_frame(image_bytes: bytes, engine: str = "auto") -> dict:
    """分析一张照片，返回统一结构（engine 字段标识用哪个引擎）。"""
    if not image_bytes:
        return {"available": False, "engine": "none", "face_detected": False, "reason": "没有图像数据"}
    want_mp = (engine != "haar") and (engine == "mediapipe" or available())
    if want_mp:
        try:
            frame = _mediapipe_frame(image_bytes)
            return {"available": True, "engine": "mediapipe", **frame}
        except Exception as exc:  # mediapipe 出问题，回退 haar
            frame = _haar_frame(image_bytes)
            frame["reason"] = f"MediaPipe 不可用，已回退：{exc}"
            return {"available": True, "engine": "haar", **frame}
    frame = _haar_frame(image_bytes)
    return {"available": True, "engine": "haar", **frame}


class FaceStatsAccumulator:
    """把多帧单帧结果累加成行为统计。"""

    def __init__(self, sample_interval: float | None = None):
        self._sample_interval = sample_interval
        self._in_view: list[bool] = []
        self._frames = 0
        self._face_frames = 0
        self._looking = 0
        self._head_down = 0
        self._side = 0
        self._smiling = 0

    @property
    def frames(self) -> int:
        return self._frames

    def update(self, frame: dict) -> None:
        self._frames += 1
        in_view = bool(frame.get("face_detected")) and frame.get("looking_at_camera") is not False
        self._in_view.append(in_view)
        if not frame.get("face_detected"):
            return
        self._face_frames += 1
        if frame.get("looking_at_camera"):
            self._looking += 1
        if frame.get("head_down"):
            self._head_down += 1
        if frame.get("side_face"):
            self._side += 1
        if frame.get("smile"):
            self._smiling += 1

    def summary(self) -> dict:
        face = self._face_frames

        def ratio(n: int):
            return round(n / face, 3) if face else None

        away_events = 0
        longest_away = 0.0
        if self._sample_interval and self._in_view:
            run = 0
            runs: list[int] = []
            for in_view in self._in_view:
                if not in_view:
                    run += 1
                elif run:
                    runs.append(run)
                    run = 0
            if run:
                runs.append(run)
            min_frames = max(1, round(1.5 / self._sample_interval))
            significant = [length for length in runs if length >= min_frames]
            away_events = len(significant)
            longest_away = round(max(significant, default=0) * self._sample_interval, 1)

        return {
            "frames": self._frames,
            "face_frames": face,
            "face_present_ratio": round(face / self._frames, 3) if self._frames else 0.0,
            "looking_ratio": ratio(self._looking),
            "head_down_ratio": ratio(self._head_down),
            "side_ratio": ratio(self._side),
            "smile_frame_ratio": ratio(self._smiling),
            "away_events": away_events,
            "longest_away_seconds": longest_away,
        }


def summarize(frames: list[dict]) -> dict:
    """便捷入口：传入一批单帧结果，返回聚合统计（附 engine）。"""
    engines = [f.get("engine") for f in frames if f.get("engine")]
    acc = FaceStatsAccumulator()
    for f in frames:
        acc.update(f)
    out = acc.summary()
    out["engine"] = engines[0] if engines else None
    return out
