"""摄像头首张坏照片可重拍界面测试。"""

from __future__ import annotations

import base64
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

JPG_2X2 = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAACAAIDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwCvRRRQB//Z"
)


def click(at: AppTest, label: str):
    for button in at.button:
        if button.label == label:
            button.click().run()
            return
    raise AssertionError(f"找不到按钮: {label}; 当前={[b.label for b in at.button]}")


def run_app() -> AppTest:
    tmp = tempfile.TemporaryDirectory()
    config = Path(tmp.name) / "config.ini"
    config.write_text(
        f"[llm]\nprovider=mock\n[app]\ndata_dir={(Path(tmp.name) / 'data').as_posix()}\n",
        encoding="utf-8",
    )
    old = os.environ.get("INTERVIEW_COACH_CONFIG")
    os.environ["INTERVIEW_COACH_CONFIG"] = str(config)
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.run()
    at._old_config_env = old  # type: ignore[attr-defined]
    at._config_tmp = tmp  # type: ignore[attr-defined]
    return at


def test_bad_first_face_photo_can_be_retaken_without_restarting():
    from core import face_tracker

    # AppTest 当前版本不暴露 camera_input 控件的上传接口，这里直接验证
    # 坏照片的判定结果与“清除并重新拍摄”的界面状态流转。
    res = face_tracker.analyze_frame(JPG_2X2)
    assert res["face_detected"] is False, res
    assert "重新拍摄" in face_tracker.preflight_message(res) or "未检测到人脸" in face_tracker.preflight_message(res)

    at = run_app()
    click(at, "开始训练")
    assert not at.exception, at.exception
    camera_widgets = at.get("camera_input")
    assert len(camera_widgets) == 1, camera_widgets

    at.session_state["face_shots"] = [
        {
            "engine": "mediapipe",
            "face_detected": True,
            "looking_at_camera": True,
            "head_down": False,
            "side_face": False,
            "smile": False,
        }
    ]
    at.run()
    assert not at.exception, at.exception
    assert any(button.label == "清除并重新拍摄" for button in at.button)
    click(at, "清除并重新拍摄")
    assert not at.exception, at.exception
    assert at.session_state["face_shots"] == []
    print("OK 坏照片可识别为未检测到人脸，并可清除重拍")


def test_face_feedback_shows_smile_metric():
    at = run_app()
    click(at, "开始训练")
    assert not at.exception, at.exception
    frames = []
    for _ in range(6):
        frames.append({
            "engine": "mediapipe",
            "face_detected": True,
            "looking_at_camera": True,
            "head_down": False,
            "side_face": False,
            "smile": True,
        })
    for _ in range(2):
        frames.append({
            "engine": "mediapipe",
            "face_detected": True,
            "looking_at_camera": True,
            "head_down": True,
            "side_face": False,
            "smile": False,
        })
    for _ in range(2):
        frames.append({
            "engine": "mediapipe",
            "face_detected": False,
            "looking_at_camera": False,
            "head_down": False,
            "side_face": False,
            "smile": False,
        })
    at.session_state["face_shots"] = frames
    at.text_area[0].set_value("我负责组织迎新活动，团队共10人，最终80人参加。")
    click(at, "提交回答")
    assert not at.exception, at.exception
    page_text = " ".join(
        [m.value for m in at.markdown]
        + [c.value for c in at.caption]
        + [i.value for i in at.info]
    )
    assert "本轮面部与仪态观察" in page_text, page_text
    assert "微笑帧占比" in page_text, page_text
    assert "表情参考" in page_text, page_text
    turn = at.session_state["record"]["rounds"][0]
    assert turn["face_stats"]["smile_frame_ratio"] == 0.75, turn["face_stats"]
    print("OK 反馈页展示微笑帧占比与客观表情参考")


def main():
    test_bad_first_face_photo_can_be_retaken_without_restarting()
    test_face_feedback_shows_smile_metric()
    print("\nCAMERA UI TESTS PASSED")


if __name__ == "__main__":
    main()
