"""检查历史记录查看/继续入口是否可用（需要 data 目录里已有记录）。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest


def main():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception, f"启动异常: {at.exception}"
    labels = [b.label for b in at.button]
    print("buttons:", labels)
    if "查看" not in labels:
        print("没有历史记录，跳过查看测试")
        return
    for b in at.button:
        if b.label == "查看":
            b.click().run()
            break
    assert not at.exception, f"查看异常: {at.exception}"
    titles = " ".join(t.value for t in at.title)
    assert "历史记录查看" in titles, f"未进入查看页: {titles}"
    print("OK 历史记录查看可用")

    for b in at.button:
        if b.label == "返回开始页":
            b.click().run()
            break
    assert not at.exception
    print("OK 可返回开始页")


if __name__ == "__main__":
    main()
