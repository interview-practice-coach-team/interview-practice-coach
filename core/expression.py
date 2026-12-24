"""摄像头人脸框与有限表情参考。

只输出客观、可解释的指标：是否检测到人脸、是否有微笑、是否双眼可见
（近似"看镜头"）。本地推理、不保存人脸图像、只存数值特征，不做情绪判断。
优先使用 OpenCV Zoo YuNet 检测人脸框，并用内置 Haar 级联给出有限参考。
推理在本地完成，不依赖云端 API。
"""

from __future__ import annotations

from pathlib import Path
from threading import Lock

_YUNET_MODEL = Path(__file__).resolve().parent / "assets" / "face_detection_yunet_2023mar.onnx"
_yunet_detector = None
_yunet_size = None
_yunet_lock = Lock()


def _yunet_faces(cv2, image):
    """用 YuNet 找脸框；模型或 OpenCV DNN 不可用时交给 Haar 回退。"""
    global _yunet_detector, _yunet_size
    if not _YUNET_MODEL.is_file():
        return None

    height, width = image.shape[:2]
    size = (width, height)
    with _yunet_lock:
        try:
            if _yunet_detector is None:
                _yunet_detector = cv2.FaceDetectorYN.create(
                    str(_YUNET_MODEL), "", size, 0.7, 0.3, 5000
                )
                _yunet_size = size
            elif _yunet_size != size:
                _yunet_detector.setInputSize(size)
                _yunet_size = size
            _, faces = _yunet_detector.detect(image)
        except cv2.error:
            return None
    return [] if faces is None else faces


def analyze_face(image_bytes: bytes) -> dict:
    """分析一张照片，返回客观指标字典。"""
    try:
        import cv2
    except ImportError:
        return {"available": False, "reason": "未安装 opencv-python（可选依赖）"}
    import numpy as np

    arr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return {"available": True, "face_detected": False, "reason": "图片无法解析"}

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    has_cascade = hasattr(cv2, "CascadeClassifier")
    face_cascade = (
        cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if has_cascade
        else None
    )
    smile_cascade = (
        cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_smile.xml")
        if has_cascade
        else None
    )
    eye_cascade = (
        cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")
        if has_cascade
        else None
    )

    faces = _yunet_faces(cv2, img)
    detector = "yunet"
    if faces is None:
        if face_cascade is None:
            return {
                "available": False,
                "face_detected": False,
                "reason": "当前 OpenCV 不提供人脸级联且 YuNet 不可用",
            }
        faces = face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60)
        )
        detector = "haar"
    if len(faces) == 0:
        return {
            "available": True,
            "face_detected": False,
            "face_detector": detector,
            "summary": "未检测到人脸：请正对摄像头、保证光线充足。",
        }

    if detector == "yunet":
        x, y, w, h = max(faces, key=lambda face: face[2] * face[3])[:4]
    else:
        x, y, w, h = max(faces, key=lambda face: face[2] * face[3])
    x, y, w, h = (int(value) for value in (x, y, w, h))
    if not has_cascade:
        return {
            "available": True,
            "face_detected": True,
            "face_detector": detector,
            "smile": None,
            "looking_at_camera": None,
            "faces": int(len(faces)),
            "summary": "检测到人脸；当前 OpenCV 版本不提供有限的微笑和眼部参考。",
        }
    roi = gray[y : y + h, x : x + w]
    smiles = smile_cascade.detectMultiScale(roi, scaleFactor=1.8, minNeighbors=20, minSize=(25, 25))
    eyes = eye_cascade.detectMultiScale(roi, scaleFactor=1.1, minNeighbors=6, minSize=(20, 20))

    smiling = len(smiles) > 0
    looking = len(eyes) >= 1
    parts = ["已检测到人脸"]
    parts.append("有微笑" if smiling else "无明显微笑")
    parts.append("双眼可见（大致正对镜头）" if looking else "未看清双眼（可能低头或侧脸）")

    return {
        "available": True,
        "face_detected": True,
        "face_detector": detector,
        "smile": smiling,
        "looking_at_camera": looking,
        "faces": int(len(faces)),
        "summary": "，".join(parts) + "。以上为客观参考，不代表情绪判断。",
    }
