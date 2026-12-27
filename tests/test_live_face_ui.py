"""连续摄像头组件结构回归：WebRTC 控件不能被放进每秒重跑的 fragment。"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "app.py"


def _function(name: str) -> ast.FunctionDef:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"找不到函数 {name}")


def _decorator_names(node: ast.FunctionDef) -> list[str]:
    names = []
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Attribute):
            names.append(f"{ast.unparse(target.value)}.{target.attr}")
        else:
            names.append(ast.unparse(target))
    return names


def main():
    panel = _function("render_live_face_panel")
    assert "st.fragment" not in _decorator_names(panel), (
        "WebRTC 摄像头控件必须保持稳定，不能放在每秒重跑的 fragment 里"
    )
    source = SOURCE.read_text(encoding="utf-8")
    assert "live_face_processor" not in source, (
        "不能把 WebRTC processor 对象存进 session_state，云端序列化/重跑时可能不稳定"
    )
    wait_status = _function("render_live_face_wait_status")
    assert "st.fragment" in _decorator_names(wait_status), (
        "等待连接状态应单独轮询，不影响 WebRTC 控件"
    )
    live_source = (ROOT / "core" / "live_face.py").read_text(encoding="utf-8")
    assert "MAX_ANALYSIS_WIDTH = 640" in live_source
    assert "downscale_for_analysis" in live_source
    assert "last_error" in live_source
    print("OK 连续摄像头控件稳定，不保存 processor 对象")
    print("\nLIVE FACE UI TESTS PASSED")


if __name__ == "__main__":
    main()
