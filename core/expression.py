"""摄像头表情参考（可选拓展）。

只输出客观、可解释的指标：是否检测到人脸、是否有微笑、是否双眼可见
（近似"看镜头"）。本地推理、不保存人脸图像、只存数值特征，不做情绪判断。
OpenCV 4.10（GitHub 开源项目）内置 Haar 级联，离线可用、无需云端 API。
"""

from __future__ import annotations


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
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    smile_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_smile.xml")
    eye_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")

    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
    if len(faces) == 0:
        return {
            "available": True,
            "face_detected": False,
            "summary": "未检测到人脸：请正对摄像头、保证光线充足。",
        }

    x, y, w, h = faces[0]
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
        "smile": smiling,
        "looking_at_camera": looking,
        "faces": int(len(faces)),
        "summary": "，".join(parts) + "。以上为客观参考，不代表情绪判断。",
    }
