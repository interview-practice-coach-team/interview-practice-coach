"""把产品实际界面内容抓出来，用于展示（真实调用）。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest


def dump(at: AppTest, title: str):
    print(f"\n########## {title} ##########")
    for t in at.title:
        print(f"[标题] {t.value}")
    for c in at.caption:
        print(f"[说明] {c.value}")
    for m in at.markdown:
        print(f"[内容] {m.value}")
    for w in at.warning:
        print(f"[警告] {w.value}")
    for s in at.success:
        print(f"[成功] {s.value}")
    for e in at.error:
        print(f"[错误] {e.value}")


def click(at: AppTest, label: str):
    for b in at.button:
        if b.label == label:
            b.click().run()
            return
    raise AssertionError(f"找不到按钮: {label}")


def main():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    dump(at, "① 设置页")

    at.selectbox[0].set_value("学生组织面试")
    at.text_input[0].set_value("候选人")
    at.text_input[1].set_value("练习用具体事例回答问题")
    at.number_input[0].set_value(4)
    at.form_submit_button[0].click().run()
    dump(at, "② 面试官提问（首题）")

    at.text_area[0].set_value("我觉得我很适合这个组织，因为我性格开朗，人缘也不错。")
    click(at, "提交回答")
    dump(at, "③ 结构化反馈 + 表达成分")

    # 重答一遍，展示前后对比
    at.text_area[0].set_value("我负责组织上学期的迎新活动，统筹场地和10名志愿者，最终到场80多人，还拉到2家赞助。")
    for b in at.button:
        if b.label == "提交重答":
            b.click().run()
            break
    dump(at, "④ 重答前后对比")

    click(at, "下一题")
    dump(at, "⑤ 下一题（追问承接上文）")


if __name__ == "__main__":
    main()
