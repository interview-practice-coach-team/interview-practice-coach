"""面试陪练官 —— Streamlit 入口。

启动：streamlit run app.py
"""

from __future__ import annotations

import hashlib
import html as _html
import os
import sys
from pathlib import Path

# Windows 控制台默认 GBK，先把标准输出切到 UTF-8，避免日志里的中文/符号乱码或报错
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import asr, face_tracker, interview, repository, storage, trends, voice
from core.accounts import AuthError, SupabaseAuth, safe_account_label
from core.cloud_store import CloudStoreError
from core.config import load_config
from core.llm import LLMError, OpenAICompatInterviewer, build_interviewer
from core import scenes
from core.verification import detect_vague_feedback, quote_context_is_present, verify_quote

st.set_page_config(page_title="面试陪练官", layout="wide")

st.markdown(
    """<style>
    html, body, .stApp, .stMarkdown, .stText, .stCaption, input, textarea, button {
        font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Source Han Sans SC", sans-serif;
    }
    :root {
        --coach-ink: #17324D;
        --coach-muted: #607387;
        --coach-accent: #147D78;
        --coach-border: #DCE6EA;
        --coach-surface: #FFFFFF;
    }
    [data-testid="stAppViewContainer"] {
        background: #F5F8FA;
        color: #243B53 !important;
    }
    [data-testid="stAppViewContainer"] .stMarkdown,
    [data-testid="stAppViewContainer"] .stText,
    [data-testid="stAppViewContainer"] label,
    [data-testid="stAppViewContainer"] p,
    [data-testid="stAppViewContainer"] li,
    [data-testid="stAppViewContainer"] h1,
    [data-testid="stAppViewContainer"] h2,
    [data-testid="stAppViewContainer"] h3 {
        color: #243B53 !important;
    }
    [data-testid="stHeader"] {
        background: rgba(245, 248, 250, 0.88);
    }
    [data-testid="stSidebar"] {
        background: #EDF3F5;
        border-right: 1px solid var(--coach-border);
        color: #243B53 !important;
    }
    [data-testid="stSidebar"] .stMarkdown,
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] span {
        color: #243B53 !important;
    }
    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h2,
    h1, h2, h3 {
        color: var(--coach-ink);
        letter-spacing: -0.02em;
    }
    [data-testid="stCaptionContainer"] {
        color: var(--coach-muted) !important;
    }
    mark {
        background: #D8F2EC;
        color: #155E59;
        padding: 0.08em 0.18em;
        border-radius: 4px;
    }
    [data-testid="stVerticalBlockBorderWrapper"] {
        background: var(--coach-surface);
        border-color: var(--coach-border);
        border-radius: 14px;
    }
    [data-testid="stButton"] > button,
    [data-testid="stFormSubmitButton"] > button {
        min-height: 2.7rem;
        border-radius: 9px;
        font-weight: 600;
        transition: border-color 120ms ease, background 120ms ease, transform 120ms ease;
    }
    [data-testid="stButton"] > button:hover,
    [data-testid="stFormSubmitButton"] > button:hover {
        border-color: var(--coach-accent);
        transform: translateY(-1px);
    }
    [data-testid="stProgressBar"] > div {
        background-color: #E1EBEF !important;
    }
    [data-testid="stProgressBar"] > div > div {
        background-color: var(--coach-accent) !important;
    }
    [data-testid="stTextArea"] textarea,
    [data-testid="stTextInput"] input {
        border-radius: 9px;
        background: #FFFFFF !important;
        color: #243B53 !important;
    }
    [data-testid="stNumberInput"] input,
    [data-baseweb="select"] > div {
        background: #FFFFFF !important;
        color: #243B53 !important;
    }
    input[role="combobox"] {
        min-height: 2.7rem;
        border: 1px solid #C9D6DF !important;
        border-radius: 9px !important;
        background: #FFFFFF !important;
        color: #243B53 !important;
    }
    [data-baseweb="select"] * {
        color: #243B53 !important;
    }
    [data-testid="stSelectbox"] button[aria-haspopup="listbox"] {
        background: #FFFFFF !important;
        color: #243B53 !important;
        border-left: 1px solid var(--coach-border) !important;
    }
    [data-testid="stSelectbox"] button[aria-haspopup="listbox"] svg {
        color: #243B53 !important;
        fill: currentColor !important;
    }
    [data-testid="stNumberInputStepDown"],
    [data-testid="stNumberInputStepUp"] {
        background: #FFFFFF !important;
        border-left: 1px solid var(--coach-border) !important;
        color: #243B53 !important;
    }
    [data-testid="stNumberInputStepDown"] svg,
    [data-testid="stNumberInputStepUp"] svg {
        color: #243B53 !important;
        fill: currentColor !important;
    }
    [data-testid="stNumberInputStepDown"]:disabled {
        color: #8193A0 !important;
    }
    [data-testid="stNumberInputStepDown"]:disabled svg {
        color: #8193A0 !important;
    }
    [data-testid="stRadioOption"] > div > div:first-child {
        background: #FFFFFF !important;
        border: 2px solid #708596 !important;
    }
    [data-testid="stRadioOption"][data-selected="true"] > div > div:first-child {
        background: var(--coach-accent) !important;
        border-color: var(--coach-accent) !important;
    }
    [data-testid="stRadioOption"][data-selected="true"] > div > div:first-child > div {
        background: #FFFFFF !important;
    }
    [data-testid="stTextInput"] input::placeholder,
    [data-testid="stTextArea"] textarea::placeholder {
        color: #687D90 !important;
        opacity: 1;
    }
    [data-testid="stFormSubmitButton"] button[kind="primary"],
    [data-testid="stButton"] button[kind="primary"],
    [data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"],
    [data-testid="stBaseButton-primaryFormSubmit"] {
        background: var(--coach-accent) !important;
        border-color: var(--coach-accent) !important;
        color: #FFFFFF !important;
    }
    [data-testid="stFormSubmitButton"] button[kind="primary"] *,
    [data-testid="stButton"] button[kind="primary"] *,
    [data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"] *,
    [data-testid="stBaseButton-primaryFormSubmit"] * {
        color: #FFFFFF !important;
    }
    [data-testid="stExpandSidebarButton"],
    [data-testid="stBaseButton-headerNoPadding"] {
        color: #243B53 !important;
    }
    [data-testid="stExpandSidebarButton"] *,
    [data-testid="stBaseButton-headerNoPadding"] * {
        color: #243B53 !important;
        fill: currentColor !important;
    }
    [data-testid="stBaseButton-secondary"],
    [data-testid="stFormSubmitButton"] button:not([kind="primary"]):not([kind="primaryFormSubmit"]),
    [data-testid="stButton"] button:not([kind="primary"]):not([kind="primaryFormSubmit"]) {
        background: #FFFFFF !important;
        border: 1px solid #B9C9D3 !important;
        color: #243B53 !important;
    }
    [data-testid="stBaseButton-secondary"] *,
    [data-testid="stFormSubmitButton"] button:not([kind="primary"]):not([kind="primaryFormSubmit"]) *,
    [data-testid="stButton"] button:not([kind="primary"]):not([kind="primaryFormSubmit"]) * {
        color: #243B53 !important;
        fill: currentColor !important;
    }
    [data-testid="stBaseButton-secondary"]:hover,
    [data-testid="stFormSubmitButton"] button:not([kind="primary"]):not([kind="primaryFormSubmit"]):hover,
    [data-testid="stButton"] button:not([kind="primary"]):not([kind="primaryFormSubmit"]):hover {
        background: #F1F7F8 !important;
        border-color: var(--coach-accent) !important;
    }
    @media (max-width: 700px) {
        .block-container {
            padding-top: 1rem;
            padding-left: 1rem;
            padding-right: 1rem;
        }
    }
    </style>""",
    unsafe_allow_html=True,
)

ROOT = Path(__file__).resolve().parent
# 锚定项目根读取配置，避免从其他目录启动时静默退回默认值（密钥/访问码会丢失）
CONFIG_PATH = Path(os.environ.get("INTERVIEW_COACH_CONFIG") or (ROOT / "config.ini"))
base_cfg = load_config(CONFIG_PATH)
cfg = dict(base_cfg)
user_llm_config = st.session_state.get("user_llm_config")
if isinstance(user_llm_config, dict):
    cfg.update(user_llm_config)
# 数据目录锚定到项目根目录，避免随启动目录漂移。
DATA_DIR = (ROOT / cfg["data_dir"]).resolve() if not Path(cfg["data_dir"]).is_absolute() else Path(cfg["data_dir"]).resolve()
CLOUD_ENABLED = repository.cloud_configured(cfg)

API_PROVIDERS = {
    "DeepSeek": {
        "api_base": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "key_url": "https://platform.deepseek.com/api_keys",
    },
    "OpenAI": {
        "api_base": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "key_url": "https://platform.openai.com/api-keys",
    },
    "Moonshot": {
        "api_base": "https://api.moonshot.cn/v1",
        "default_model": "moonshot-v1-8k",
        "key_url": "https://platform.moonshot.cn/console/api-keys",
    },
}

if "account_session" not in st.session_state:
    st.session_state.account_session = None
if "auth_notice" not in st.session_state:
    st.session_state.auth_notice = None

AUTH_SCREEN = (
    CLOUD_ENABLED and st.session_state.get("account_session") is None
) or (
    not CLOUD_ENABLED
    and bool((cfg.get("access_code") or "").strip())
    and not st.session_state.get("authed")
)

_brand_css = (ROOT / "assets" / "brand.css").read_text(encoding="utf-8")
if AUTH_SCREEN:
    _brand_css += "\n" + (ROOT / "assets" / "auth.css").read_text(encoding="utf-8")
st.markdown(f"<style>{_brand_css}</style>", unsafe_allow_html=True)


def access_gate() -> None:
    """公网/局域网分享时的可选访问码；config.ini 里 access_code 留空则不启用。"""
    code = (cfg.get("access_code") or "").strip()
    if not code or st.session_state.get("authed"):
        return
    st.markdown('<div class="brand-mark"><span>面</span></div>', unsafe_allow_html=True)
    st.title("面试陪练官")
    st.caption("本次训练通过共享链接访问，请输入访问码。")
    typed = st.text_input("访问码", type="password", key="access_code_input")
    if st.button("进入", type="primary", use_container_width=True):
        if typed.strip() == code:
            st.session_state.authed = True
            st.rerun()
        else:
            st.error("访问码不正确")
    st.stop()


def account_gate() -> None:
    """启用 Supabase 后先完成账号认证，未登录不加载任何训练仓库。"""
    if st.session_state.get("account_session") is not None:
        return
    st.markdown('<div class="brand-mark"><span>面</span></div>', unsafe_allow_html=True)
    st.title("登录面试陪练官")
    st.caption("登录后，个人训练记录仅你可见并跨重启保存。")
    if st.session_state.get("auth_notice"):
        st.info(st.session_state.auth_notice)

    auth = SupabaseAuth(str(cfg["supabase_url"]), str(cfg["supabase_anon_key"]))
    login_tab, register_tab = st.tabs(["登录", "注册"])
    with login_tab:
        with st.form("login_form"):
            identifier = st.text_input("用户名", key="login_username")
            password = st.text_input("密码", type="password", key="login_password")
            submitted = st.form_submit_button("登录", type="primary", use_container_width=True)
        st.caption("账号为 4—24 位英文字母、数字或下划线，不区分大小写。已有邮箱账号也可直接输入邮箱。")
        if submitted:
            try:
                with st.spinner("正在登录…"):
                    session = auth.sign_in_identifier(identifier, password)
            except AuthError as exc:
                st.error(str(exc))
            else:
                st.session_state.account_session = session
                st.session_state.auth_notice = None
                st.rerun()
    with register_tab:
        with st.form("register_form"):
            new_username = st.text_input("用户名（4—24 位字母、数字或下划线）", key="register_username")
            new_password = st.text_input("设置密码（至少 8 位）", type="password", key="register_password")
            confirm_password = st.text_input("确认密码", type="password", key="register_confirm")
            submitted = st.form_submit_button("注册", type="primary", use_container_width=True)
        if submitted:
            if new_password != confirm_password:
                st.error("两次输入的密码不一致")
            else:
                try:
                    with st.spinner("正在创建账号…"):
                        result = auth.sign_up_username(new_username, new_password)
                except AuthError as exc:
                    st.error(str(exc))
                else:
                    st.session_state.auth_notice = result.message
                    st.session_state.account_session = result.session
                    st.rerun()
    st.stop()


if CLOUD_ENABLED:
    account_gate()
else:
    access_gate()

try:
    record_store = repository.build_record_store(
        cfg,
        session=st.session_state.get("account_session"),
        base_dir=ROOT,
        on_session_refreshed=lambda refreshed: setattr(
            st.session_state, "account_session", refreshed
        ),
    )
except repository.AccountRequiredError as exc:
    st.error(str(exc))
    st.stop()

def clear_user_llm_config() -> None:
    st.session_state.pop("user_llm_config", None)
    st.session_state.pop("interviewer", None)
    st.session_state.pop("user_api_key", None)
    st.session_state.pop("user_api_provider", None)
    st.session_state.pop("api_setup_message", None)
    for provider_name in API_PROVIDERS:
        st.session_state.pop(f"user_api_model_{provider_name}", None)


with st.sidebar.expander("AI API 设置", expanded=cfg.get("provider") == "mock"):
    active_user_config = st.session_state.get("user_llm_config")
    session_in_progress = st.session_state.get("stage") in ("answering", "feedback")
    if session_in_progress:
        if isinstance(active_user_config, dict):
            st.success(
                f"本场使用个人 API · {active_user_config.get('model', '')}"
            )
        elif cfg.get("provider") == "openai_compat" and cfg.get("api_key"):
            st.success(f"本场使用应用默认 AI · {cfg.get('model', '')}")
        else:
            st.info("本场使用离线样例模式。")
        st.caption("为避免一场训练中途更换模型，训练进行时暂不修改 API 设置。")
    elif isinstance(active_user_config, dict):
        active_provider = next(
            (
                name
                for name, details in API_PROVIDERS.items()
                if details["api_base"] == active_user_config.get("api_base")
            ),
            "OpenAI 兼容 API",
        )
        st.success(f"已连接个人 API · {active_provider} · {active_user_config.get('model', '')}")
        st.caption("密钥保存在当前会话内存中，不写入训练记录或配置文件。")
        st.button(
            "清除个人 API 密钥",
            key="clear_user_llm_config",
            on_click=clear_user_llm_config,
        )
    else:
        if cfg.get("provider") == "openai_compat" and cfg.get("api_key"):
            st.caption(f"当前使用应用默认 AI · {cfg.get('model', '')}")
        else:
            st.caption("当前使用离线样例模式。可连接个人 API 以启用真实模型。")
        st.caption(
            "连接测试会向所选服务商发送一条简短请求并可能产生少量费用。"
            "密钥只保存在本次会话内存，不会写入记录或配置文件。"
        )
        provider_names = list(API_PROVIDERS)
        default_provider = next(
            (
                name
                for name, details in API_PROVIDERS.items()
                if details["api_base"] == cfg.get("api_base")
            ),
            provider_names[0],
        )
        if "user_api_provider" not in st.session_state:
            st.session_state.user_api_provider = default_provider
        provider_name = st.selectbox(
            "API 服务商",
            provider_names,
            key="user_api_provider",
        )
        provider_config = API_PROVIDERS[provider_name]
        st.markdown(
            f"[前往 {provider_name} 获取 API 密钥]({provider_config['key_url']})"
        )
        with st.form("user_api_settings_form"):
            model_key = f"user_api_model_{provider_name}"
            if model_key not in st.session_state:
                st.session_state[model_key] = (
                    cfg.get("model")
                    if cfg.get("api_base") == provider_config["api_base"]
                    and cfg.get("model")
                    else provider_config["default_model"]
                )
            model_name = st.text_input("模型名称", key=model_key)
            api_key = st.text_input(
                "API 密钥",
                type="password",
                key="user_api_key",
                autocomplete="new-password",
            )
            submitted = st.form_submit_button("测试并启用")
        if submitted:
            if not api_key.strip():
                st.sidebar.error("请先填写 API 密钥。")
            elif not model_name.strip():
                st.sidebar.error("请填写服务商提供的模型名称。")
            else:
                user_config = {
                    "provider": "openai_compat",
                    "api_base": provider_config["api_base"],
                    "api_key": api_key.strip(),
                    "model": model_name.strip(),
                    "timeout": 30,
                }
                client = OpenAICompatInterviewer(
                    user_config["api_base"],
                    user_config["api_key"],
                    user_config["model"],
                    user_config["timeout"],
                )
                try:
                    with st.sidebar.spinner("正在测试 API 连接…"):
                        client.test_connection()
                except LLMError as exc:
                    st.sidebar.error(f"连接失败：{exc}")
                else:
                    st.session_state.user_llm_config = user_config
                    st.session_state.interviewer = client
                    st.session_state.api_setup_message = (
                        f"API 连接成功：{provider_name} · {model_name.strip()}"
                    )
                    st.rerun()
        st.caption("目前支持 DeepSeek、OpenAI 和 Moonshot；仅使用固定服务地址。")

if st.session_state.get("api_setup_message"):
    st.sidebar.success(st.session_state.pop("api_setup_message"))

if "interviewer" not in st.session_state:
    st.session_state.interviewer = build_interviewer(cfg)
interviewer = st.session_state.interviewer

if "record" not in st.session_state:
    st.session_state.record = None
if "stage" not in st.session_state:
    st.session_state.stage = "setup"
if "current_question" not in st.session_state:
    st.session_state.current_question = None
if "current_turn" not in st.session_state:
    st.session_state.current_turn = None
if "error" not in st.session_state:
    st.session_state.error = None
if "face_shots" not in st.session_state:
    st.session_state.face_shots = []
if "live_face_stats" not in st.session_state:
    st.session_state.live_face_stats = None
if "face_live_epoch" not in st.session_state:
    st.session_state.face_live_epoch = 0
if "success_msg" not in st.session_state:
    st.session_state.success_msg = None
if "review_status" not in st.session_state:
    st.session_state.review_status = None
for _k in ("voice_asr", "voice_rhythm", "voice_transcript", "voice_audio_id", "voice_audio"):
    if _k not in st.session_state:
        st.session_state[_k] = None


def mode_label() -> str:
    if interviewer.provider == "openai_compat":
        return f"真实调用 · {getattr(interviewer, 'model', cfg.get('model', ''))}"
    return "样例模式（离线，无真实 AI）"


def highlight_answer(answer: str, quotes: list[str]) -> str:
    """在回答原文里把程序核验到的引用用 <mark> 高亮。

    只做精确子串匹配，匹配不到就不亮（不影响功能），因此不会误伤。
    """
    esc = _html.escape(answer or "")
    for q in quotes:
        q = (q or "").strip()
        if not q or q not in answer:
            continue
        q_esc = _html.escape(q)
        esc = esc.replace(q_esc, f"<mark>{q_esc}</mark>", 1)
    return esc


def attach_face_stats(turn: dict) -> None:
    """把本轮仪态聚合结果写入 turn，并清空采样缓存。"""
    live_stats = st.session_state.get("live_face_stats")
    shots = st.session_state.get("face_shots") or []
    if live_stats and live_stats.get("frames", 0):
        turn["face_stats"] = live_stats
    elif shots:
        turn["face_stats"] = face_tracker.summarize(shots)
    st.session_state.face_shots = []
    clear_face_reference()


def clear_face_reference() -> None:
    st.session_state.face_shots = []
    st.session_state.live_face_stats = None
    st.session_state.face_live_epoch += 1


@st.fragment(run_every=1)
def render_live_face_panel(epoch: int) -> None:
    try:
        from streamlit_webrtc import webrtc_streamer

        from core.live_face import LiveFaceProcessor
    except ImportError:
        st.info("连续采样依赖尚未安装；运行 `pip install -r requirements.txt` 后重启应用。")
        return

    ctx = webrtc_streamer(
        key=f"face_live_stream_{epoch}",
        video_processor_factory=LiveFaceProcessor,
        media_stream_constraints={"video": True, "audio": False},
    )
    if ctx.video_processor is None:
        st.caption("启动摄像头后，每秒采样约 3 帧；只保留统计指标，不保存视频或照片。")
        return

    stats = ctx.video_processor.snapshot()
    st.session_state.live_face_stats = stats
    st.caption(
        f"已采样 {stats['frames']} 帧 · 检测到人脸 {_pct(stats['face_present_ratio'])} · "
        f"看镜头 {_pct(stats['looking_ratio'])} · 低头 {_pct(stats['head_down_ratio'])} · "
        f"微笑 {_pct(stats['smile_frame_ratio'])}"
    )
    if stats.get("face_detector"):
        st.caption(f"当前人脸检测：{stats['face_detector']}")
    st.caption("实时帧仅在内存中分析；提交回答时只保存聚合指标。")


def _pct(ratio) -> str:
    return "—" if ratio is None else f"{round(ratio * 100)}%"


def _avg(vals) -> float | None:
    vals = [v for v in vals if v is not None]
    return round(sum(vals) / len(vals), 2) if vals else None


def _frame_desc(res: dict) -> str:
    """单帧仪态结果的一句话描述（客观措辞，不判情绪）。"""
    parts = ["已检测到人脸"]
    parts.append("有微笑" if res.get("smile") else "无明显微笑")
    if res.get("head_down"):
        parts.append("低头")
    elif res.get("side_face"):
        parts.append("侧脸")
    elif res.get("looking_at_camera"):
        parts.append("大致正对镜头")
    else:
        parts.append("视线不在镜头内")
    return "，".join(parts) + "（客观参考，不代表情绪判断）"


def reset():
    for key in ("record", "stage", "current_question", "current_turn", "error", "success_msg", "review_status", "voice_asr", "voice_rhythm", "voice_transcript", "voice_audio_id", "voice_audio"):
        st.session_state[key] = None if key != "stage" else "setup"
    clear_face_reference()


st.sidebar.title("面试陪练官")
st.sidebar.caption("一个能追溯反馈依据的 AI 面试训练应用")
st.sidebar.markdown(
    '<div class="mode-card"><span>当前模式</span>'
    f"<strong>{_html.escape(mode_label())}</strong></div>",
    unsafe_allow_html=True,
)

if CLOUD_ENABLED:
    account = st.session_state.get("account_session")
    st.sidebar.success(f"账号：{safe_account_label(account) if account else '已登录'}")
    if st.sidebar.button("退出登录", key="btn_logout"):
        if account is not None:
            SupabaseAuth(str(cfg["supabase_url"]), str(cfg["supabase_anon_key"])).sign_out(account.access_token)
        st.session_state.account_session = None
        st.session_state.auth_notice = None
        reset()
        st.rerun()

# 配置文件存在但读取失败（如 secrets.toml 带 BOM）时给出可见提示，
# 避免云端静默退回样例模式却查不到原因。
if cfg.get("config_error"):
    st.sidebar.warning(cfg["config_error"])

if st.session_state.error:
    st.sidebar.error(st.session_state.error)

with st.sidebar.expander("调用证据（可核验）"):
    rec = st.session_state.record
    if rec and rec.get("call_log"):
        for entry in rec["call_log"]:
            st.markdown(f"`{entry['ts']}` **{entry['kind']}**")
            st.caption(str(entry.get("input_summary", ""))[:200])
    else:
        st.caption("尚无调用记录")

with st.sidebar.expander("历史记录"):
    history_error = None
    try:
        records = record_store.list_records()
    except CloudStoreError as exc:
        records = []
        history_error = str(exc)
    if history_error:
        st.error(history_error)
    elif not records:
        st.caption("暂无历史记录")
    else:
        options = [f"{r['session_id']} · {r['scene']} · {r['rounds']}轮" for r in records[:20]]
        choice = st.selectbox("选择一条记录", options, key="hist_choice")
        picked = records[options.index(choice)]
        c_view, c_cont = st.columns(2)
        if c_view.button("查看", key="btn_view"):
            loaded, status = record_store.load_record(picked["path"])
            if loaded:
                st.session_state.record = loaded
                st.session_state.review_status = status
                st.session_state.stage = "review"
                st.session_state.success_msg = None
                st.session_state.error = None
                st.rerun()
            else:
                st.session_state.error = f"读取失败：{status}"
        if c_cont.button("继续此训练", key="btn_cont"):
            loaded, status = record_store.load_record(picked["path"])
            if loaded:
                st.session_state.record = loaded
                try:
                    with st.spinner("正在准备下一题…"):
                        if (
                            loaded.get("job_description")
                            and not loaded.get("job_competencies")
                            and interviewer.provider != "mock"
                        ):
                            interview.extract_job_competencies(interviewer, loaded)
                        st.session_state.current_question = interview.generate_next_question(interviewer, loaded)
                    st.session_state.stage = "answering"
                    st.session_state.success_msg = "已从历史记录继续，下一题已准备好"
                    st.session_state.error = None
                    st.rerun()
                except LLMError as exc:
                    st.session_state.error = f"继续训练失败：{exc}"
                    st.rerun()
            else:
                st.session_state.error = f"读取失败：{status}"

if st.sidebar.button("查看训练趋势", key="btn_trend"):
    st.session_state.stage = "trend"
    st.session_state.error = None
    st.rerun()


def component_table(components: dict):
    items = list(components.items())
    if not items:
        st.caption("暂无可展示的表达成分")
        return
    columns = st.columns(min(4, len(items)))
    for column, (name, info) in zip(columns, items):
        with column:
            with st.container(border=True):
                st.markdown(f"**{name}**")
                st.markdown("已出现" if info.get("present") else "可以补充")
                source = "程序核对" if info.get("by") == "program" else "AI 标注参考"
                st.caption(f"{source} · {'、'.join(info.get('evidence') or []) or '暂无原文线索'}")


def render_feedback(turn: dict):
    """按优点与改进点分组展示带原文引用的结构化反馈。"""
    feedback = turn.get("feedback", {})
    if not isinstance(feedback, dict):
        feedback = {}
    comments = feedback.get("comments", {})
    if not isinstance(comments, dict):
        comments = {}
    if "answer_sufficient" in turn and turn.get("answer_sufficient") is not True:
        comments = {}
    answer = turn.get("answer", "")
    checks = turn.get("checks", {})
    verified_comments = {}
    for key, comment in comments.items():
        if not isinstance(comment, dict):
            continue
        comment_text = comment.get("text", "")
        comment_quote = comment.get("quote", "")
        if not isinstance(comment_text, str) or not isinstance(comment_quote, str):
            continue
        quote_ok = checks.get(f"{key}_quote_ok")
        if quote_ok is None:
            quote_ok = verify_quote(comment_quote, answer)[0]
        context_ok = checks.get(f"{key}_quote_context_ok")
        if context_ok is None:
            context_ok = quote_context_is_present(comment_quote, comment_text)
        kind_valid = checks.get(f"{key}_kind_valid")
        if kind_valid is None:
            kind_valid = comment.get("kind") in ("strength", "improvement")
        vague = checks.get(f"{key}_vague")
        if vague is None:
            vague = detect_vague_feedback(comment_text)[0]
        if quote_ok and context_ok and kind_valid and not vague:
            verified_comments[key] = comment
    quotes = [c.get("quote", "") for c in verified_comments.values()]
    if answer and any(q for q in quotes if q):
        with st.container(border=True):
            st.markdown("**回答原文（可核验证据）**")
            st.markdown(highlight_answer(answer, quotes), unsafe_allow_html=True)
            st.caption("高亮内容通过了原文与反馈内容核验；引用存在仍不代表解释一定正确。")
    sufficiency = feedback.get("answer_sufficiency", {})
    if (
        isinstance(sufficiency, dict)
        and sufficiency.get("status") in {"足以评价", "证据不足"}
    ):
        status = sufficiency["status"]
        note = sufficiency.get("note", "")
        source = (
            "样例模式规则判断（非 AI）"
            if "样例模式" in note
            else "AI 对本题回答证据的判断"
        )
        with st.container(border=True):
            st.markdown(f"**回答证据判断 · {status}**")
            st.caption(f"{source}：{note}")
            if turn.get("answer_sufficient") is False:
                st.caption("因此暂不显示具体能力评语。")
    elif comments and not verified_comments:
        st.warning("本轮评语未通过证据核验，已全部隐藏，避免把未经核实的判断当成反馈。")
    elif len(verified_comments) < len(comments):
        st.info("仅展示通过引用和具体性核验的评语；未通过项已隐藏。")
    qcomment = verified_comments.get("切题", {})
    qtext = qcomment.get("text", "") if qcomment else ""
    if any(k in qtext for k in ("偏离", "跑题", "没有回应", "未回应", "答非所问", "偏题")):
        st.warning("疑似偏离主题：请紧扣问题重新组织回答")
    groups = (
        ("做得好的地方", "strength"),
        ("可以加强的地方", "improvement"),
        ("其他反馈", None),
    )
    selected_groups = []
    for title, kind in groups:
        selected = []
        for key in ("切题", "理由", "表达"):
            comment = verified_comments.get(key)
            if not isinstance(comment, dict):
                continue
            comment_kind = comment.get("kind")
            matches = (
                comment_kind == kind
                if kind is not None
                else comment_kind not in ("strength", "improvement")
            )
            if matches:
                selected.append((key, comment))
        if selected:
            selected_groups.append((title, selected))
    columns = st.columns(min(2, len(selected_groups))) if selected_groups else []
    for index, (title, selected) in enumerate(selected_groups):
        with columns[min(index, len(columns) - 1)]:
            with st.container(border=True):
                st.markdown(f"**AI 判断 · {title}**")
                for key, comment in selected:
                    st.markdown(f"**{key}** · 原文与反馈内容已核验")
                    st.write(comment.get("text", ""))
                    if comment.get("quote"):
                        st.markdown(f"> 回答原句：{comment.get('quote')}")
    if turn.get("issues") and turn.get("answer_sufficient") is not False:
        st.warning("仍有反馈核验项未通过：" + "；".join(turn["issues"]))
    if turn.get("feedback", {}).get("suggestion"):
        with st.container(border=True):
            st.markdown("**下一步可以这样练**")
            st.write(turn["feedback"]["suggestion"])
    job_alignment = turn.get("feedback", {}).get("job_alignment")
    if isinstance(job_alignment, dict):
        with st.container(border=True):
            st.markdown(f"**岗位要求对照 · {job_alignment.get('status', '无法判断')}**")
            requirement_ok = checks.get("job_requirement_quote_ok")
            answer_ok = checks.get("job_answer_quote_ok")
            if requirement_ok:
                st.caption("招聘要求原文")
                st.markdown(f"> {job_alignment.get('requirement_quote', '')}")
            elif requirement_ok is False:
                st.caption("招聘要求引用未通过核验，请谨慎参考这条岗位对照。")
            else:
                st.caption("本题没有可核验的岗位要求原文。")
            if job_alignment.get("answer_quote") and answer_ok:
                st.caption("你的回答依据")
                st.markdown(f"> {job_alignment['answer_quote']}")
            if job_alignment.get("note"):
                st.write(job_alignment["note"])
    target_result = turn.get("feedback", {}).get("practice_target_result")
    if isinstance(target_result, dict):
        st.markdown(f"**本次练习目标：{target_result.get('status', '无法判断')}**")
        if target_result.get("note"):
            st.write(target_result["note"])
        if target_result.get("quote"):
            st.markdown(f"> 回答依据：**{target_result['quote']}**")
        elif target_result.get("status") == "尚未看到":
            st.caption("这次回答中没有找到体现该目标的原句。")
    if turn.get("retries"):
        st.caption(f"本次反馈经历了 {turn['retries']} 次重试")


def render_face_stats(turn: dict):
    """Present this turn's observed camera metrics without interpreting emotion."""
    with st.container(border=True):
        st.markdown("**本轮面部与仪态观察**")
        stats = turn.get("face_stats")
        if not isinstance(stats, dict) or not stats.get("frames"):
            st.info("本轮未采样面部/仪态数据；不启用摄像头也可以正常完成训练。")
            return

        def percent(value):
            return f"{value:.0%}" if isinstance(value, (int, float)) else "该引擎不支持"

        frames = int(stats.get("frames", 0))
        face_frames = int(stats.get("face_frames", 0))
        face_ratio = stats.get("face_present_ratio")
        columns = st.columns(3)
        columns[0].metric("采样帧数", frames)
        columns[1].metric("检测到人脸", f"{face_frames} / {frames}")
        columns[2].metric("人脸检测帧占比", percent(face_ratio))
        columns = st.columns(4)
        columns[0].metric("正对摄像头参考", percent(stats.get("looking_ratio")))
        columns[1].metric("低头帧占比", percent(stats.get("head_down_ratio")))
        columns[2].metric("侧脸帧占比", percent(stats.get("side_ratio")))
        columns[3].metric("微笑帧占比", percent(stats.get("smile_frame_ratio")))
        engine = stats.get("engine") or "未记录"
        st.caption(
            f"采样引擎：{engine}。视线、低头、侧脸和微笑比例按检测到人脸的帧计算；"
            "正对摄像头是姿态/睁眼估算，不是眼动追踪；这些指标不代表情绪、自信程度或面试表现。"
        )


def render_job_competency_map(items: list[dict]):
    for item in items:
        label = item.get("name") or item["requirement"]
        with st.container(border=True):
            st.markdown(f"**{item['status']} · {label}**")
            st.caption(item["requirement"])
            if item.get("answer_quote"):
                st.markdown(f"> 第 {item['round']} 轮回答依据：{item['answer_quote']}")
            if item.get("note"):
                st.caption(item["note"])


def render_summary(rec: dict):
    summary = interview.build_summary(rec)
    st.markdown("### 本次训练总结")
    st.caption("总结按每轮首次回答统计；重答用于单题前后对比，避免重复计数。")
    coverage = summary["job_coverage"]
    if rec.get("rounds") or coverage:
        with st.container(border=True):
            total_rounds = len([turn for turn in rec.get("rounds", []) if "answer" in turn])
            with_evidence = sum(
                item["status"] in {"有相关证据", "部分体现", "已体现"}
                for item in coverage
            )
            needs_followup = sum(
                item["status"] in {"未覆盖", "暂未体现", "无法判断"}
                for item in coverage
            )
            cols = st.columns(3)
            cols[0].metric("完成轮次", total_rounds)
            if coverage:
                cols[1].metric("有回答证据的能力项", with_evidence)
                cols[2].metric("未覆盖 / 待确认", needs_followup)
            else:
                cols[1].metric("岗位能力地图", "未启用")
                cols[2].metric("下一步", "查看具体建议")
    if summary["top_missing"]:
        with st.container(border=True):
            st.markdown("**建议优先补充**")
            st.write("、".join(f"{name}（{count} 次）" for name, count in summary["top_missing"]))
    if coverage:
        st.markdown("#### 岗位能力覆盖")
        render_job_competency_map(coverage)
        next_focus = summary.get("next_focus")
        if next_focus:
            st.info(
                "下一步优先练习："
                + (
                    "为这项尚未覆盖的能力补充一段具体经历——"
                    if next_focus["status"] == "未覆盖"
                    else "围绕这项要求补充可核对的行动或结果——"
                )
                + (next_focus.get("name") or next_focus["requirement"])
            )
    for it in summary["items"]:
        with st.container(border=True):
            st.markdown(f"**第 {it['round']} 轮回顾**")
            st.caption(it["question"])
            if it["suggestion"]:
                st.write("下一步：" + it["suggestion"])
            if it["missing"]:
                st.caption("可以补充：" + "、".join(it["missing"]))

    # 临场表现汇总：把每轮的仪态与口语节奏聚合展示，让拓展功能不再是孤立的一帧。
    rounds = rec.get("rounds", [])
    face_stats = [(t.get("face_stats")) for t in rounds if t.get("face_stats")]
    voice_stats = [(t["voice_input"]["rhythm"]) for t in rounds
                   if t.get("voice_input", {}).get("rhythm")]
    if face_stats or voice_stats:
        st.markdown("### 临场表现汇总（可选拓展）")
        if face_stats:
            look = _avg([fs.get("looking_ratio") for fs in face_stats])
            down = _avg([fs.get("head_down_ratio") for fs in face_stats])
            smile = _avg([fs.get("smile_frame_ratio") for fs in face_stats])
            st.markdown("**仪态（多帧采样）**")
            st.caption(
                f"共 {len(face_stats)} 轮采样：看镜头占比约 {_pct(look)}，"
                f"低头占比约 {_pct(down)}，微笑占比约 {_pct(smile)}"
            )
        if voice_stats:
            rates = [r.get("speech_rate") for r in voice_stats if r.get("speech_rate") is not None]
            fillers = [r.get("filler_count") for r in voice_stats if r.get("filler_count") is not None]
            st.markdown("**口语节奏**")
            st.caption(
                f"平均语速约 {_avg(rates)} 字/分钟，口头禅平均 {_avg(fillers)} 次/轮"
            )


if st.session_state.stage == "setup":
    st.title("开始一次面试训练")
    st.caption("选择面试场景和练习重点；岗位 JD、背景资料与口头回答都可以按需使用。")
    with st.container(border=True):
        with st.form("setup_form"):
            st.markdown("#### 01 · 练习设置")
            scene_names = scenes.list_scenes()
            default_idx = scene_names.index(cfg["scene"]) if cfg["scene"] in scene_names else 0
            scene = st.selectbox("面试场景", options=scene_names, index=default_idx)
            role = st.text_input("你的角色", value="候选人")
            goal = st.text_input("这次想练什么", value="练习用具体事例回答问题，而不是空泛表态")
            background = st.text_input("必要背景（可选）", value="", placeholder="例如：面试的是学生会宣传部，之前做过班级文体委员")
            with st.expander("岗位 / JD 增强（可选）", expanded=False):
                job_title = st.text_input(
                    "目标岗位（可选）",
                    value="",
                    placeholder="例如：Python 后端实习生",
                    max_chars=160,
                )
                experience_level = st.selectbox(
                    "目标经验阶段",
                    ["不指定", "应届 / 实习", "初级（1–3 年）", "中高级（3 年以上）"],
                )
                job_description = st.text_area(
                    "招聘描述 / JD（可选）",
                    value="",
                    height=120,
                    placeholder="粘贴岗位职责和任职要求；建议删除公司联系人、邮箱等个人信息。",
                    max_chars=8000,
                )
                st.caption(
                    "真实 AI 会根据 JD 建立能力地图并在总结中显示覆盖情况。岗位资料会发送给模型服务，"
                    "请勿粘贴联系方式等敏感信息。"
                )
            st.markdown("#### 02 · 回答方式")
            input_mode = st.radio("回答方式", ["文字输入", "口头回答"], horizontal=True)
            default_rounds = min(10, max(4, int(cfg["min_rounds"])))
            min_rounds = st.number_input(
                "最少问答轮数",
                min_value=4,
                max_value=10,
                value=default_rounds,
                help="至少完成 4 轮，确保追问、反馈和对比都有足够上下文。",
            )
            submitted = st.form_submit_button("开始训练", type="primary", use_container_width=True)
    if submitted:
        if not scene.strip():
            st.session_state.error = "场景不能为空"
            st.rerun()
        st.session_state.record = interview.new_session(
            scene,
            role,
            goal,
            cfg,
            int(min_rounds),
            background,
            job_title=job_title,
            job_description=job_description,
            experience_level="" if experience_level == "不指定" else experience_level,
        )
        st.session_state.record["input_mode"] = input_mode
        try:
            with st.spinner("正在分析岗位要求并生成第一题…"):
                interview.extract_job_competencies(
                    interviewer, st.session_state.record
                )
                st.session_state.current_question = interview.generate_next_question(interviewer, st.session_state.record)
        except LLMError as exc:
            st.session_state.error = f"准备训练失败：{exc}"
            st.session_state.stage = "setup"
            st.rerun()
        st.session_state.stage = "answering"
        st.session_state.error = None
        st.session_state.success_msg = "训练已开始，第一题已生成"
        st.rerun()


elif st.session_state.stage in ("answering", "feedback"):
    rec = st.session_state.record
    q = st.session_state.current_question
    st.title(rec["scene"])
    done_rounds = len([t for t in rec["rounds"] if "answer" in t])
    required_rounds = max(4, int(rec.get("min_rounds", cfg["min_rounds"])))
    with st.container(border=True):
        st.caption(f"角色：{rec['role']} · 练习目标：{rec['goal']}")
        st.progress(
            min(1.0, done_rounds / required_rounds),
            text=f"训练进度 · 已完成 {done_rounds}/{required_rounds} 轮",
        )
        if rec.get("background"):
            st.caption(f"背景：{rec['background']}")
        if rec.get("job_title"):
            st.caption(
                f"目标岗位：{rec['job_title']} · 经验阶段：{rec.get('experience_level') or '未指定'}"
            )
    if rec.get("job_competencies"):
        with st.expander("岗位能力地图 · 查看本次覆盖情况"):
            render_job_competency_map(interview.build_summary(rec)["job_coverage"])
    if st.session_state.error:
        st.error(st.session_state.error)
    if st.session_state.success_msg:
        st.success(st.session_state.success_msg)

    round_label = done_rounds if st.session_state.stage == "feedback" else done_rounds + 1
    phase_label = "本轮反馈" if st.session_state.stage == "feedback" else "面试官提问"
    with st.container(border=True):
        st.markdown(f"#### 第 {round_label} 轮 · {phase_label}")
        st.markdown(f"### {q['question']}")
        if q.get("fallback_used"):
            st.info(q.get("fallback_reason") or "本题已改用程序生成的安全追问。")
        if q.get("competency_name"):
            st.markdown(f"**本题考察能力：{q['competency_name']}**")
            st.caption(f"对应招聘要求：{q.get('requirement_quote', '')}")
        if rec.get("job_description"):
            if q.get("check", {}).get("requirement_quote_ok") is True:
                st.caption(f"岗位依据（已核验）：{q.get('requirement_quote', '')}")
            elif interviewer.provider == "mock":
                st.info("当前为样例模式，题目固定，未根据 JD 定制。")
            elif q.get("check", {}).get("requirement_quote_ok") is None:
                st.caption("未找到可核验的 JD 原文依据；这道题按通用岗位问题参考。")
            else:
                st.warning("这道问题给出的 JD 原文依据未通过核验，请先按通用练习题参考。")
        elif rec.get("job_title"):
            if interviewer.provider == "mock":
                st.caption("样例模式使用固定问题；没有提供 JD，无法验证岗位针对性。")
            else:
                st.caption("按岗位名称生成通用练习问题；没有提供 JD，不代表特定公司的面试题。")
        if q.get("followup_quote"):
            ok = q.get("check", {}).get("followup_quote_ok")
            mark = "已核验" if ok else "待核验"
            st.caption(f"追问承接上文：{q['followup_quote']}（{mark}）")

    if st.session_state.stage == "answering":
        with st.expander("仪态参考（可选，需摄像头）"):
            sampling_mode = st.radio(
                "采样方式",
                ("拍照采样", "连续摄像头"),
                key="face_sampling_mode",
                horizontal=True,
                on_change=clear_face_reference,
            )
            if sampling_mode == "连续摄像头":
                render_live_face_panel(st.session_state.face_live_epoch)
            else:
                st.caption("可连续拍多张，程序聚合成行为占比；只记录指标，不保存照片。")
                photo = st.camera_input("拍一张参考照", key="face_shot")
                if photo is not None:
                    res = face_tracker.analyze_frame(photo.getvalue())
                    if res.get("face_detected"):
                        st.session_state.face_shots.append(res)
                        st.markdown(f"本张：{_frame_desc(res)}")
                    else:
                        st.caption(res.get("reason") or "表情参考不可用")
                shots = st.session_state.get("face_shots") or []
                if shots:
                    stats = face_tracker.summarize(shots)
                    st.markdown(f"**已拍 {len(shots)} 张**")
                    st.caption(
                        f"看镜头 {_pct(stats.get('looking_ratio'))} · "
                        f"低头 {_pct(stats.get('head_down_ratio'))} · "
                        f"微笑 {_pct(stats.get('smile_frame_ratio'))}"
                    )
                    if st.button("清除重拍", key="clear_face_shots"):
                        clear_face_reference()
                        st.rerun()
        mode = rec.get("input_mode", "文字输入")
        round_no = len(rec["rounds"])
        if mode == "口头回答":
            st.markdown("**口头回答**：按下录音，说完点停止。录音会转成文字，可修改后再提交。")
            audio = st.audio_input("录音", key=f"voice_recorder_{round_no}")
            if audio is not None:
                data = audio.getvalue()
                sig = hashlib.md5(data).hexdigest()
                if st.session_state.get("voice_audio_id") != sig:
                    with st.spinner("正在转写并分析节奏…"):
                        asr_res = asr.transcribe(data, model_name=cfg.get("asr_model", "base"))
                        rhythm = voice.analyze_recorded_audio(data, reference_text=asr_res.get("text", ""))
                    st.session_state.voice_asr = asr_res
                    st.session_state.voice_rhythm = rhythm
                    st.session_state.voice_transcript = asr_res.get("text", "")
                    st.session_state.voice_audio_id = sig
                    st.session_state.voice_audio = (data, getattr(audio, "type", None))
                if st.session_state.get("voice_audio"):
                    blob, mime = st.session_state.voice_audio
                    if mime:
                        st.audio(blob, format=mime)
                    else:
                        st.audio(blob)
                a = st.session_state.get("voice_asr") or {}
                if a.get("engine") == "none":
                    st.info("未安装语音识别，请在下面手动输入你说的话；停顿和语速仍会按录音计算。")
                elif a.get("error"):
                    st.warning(a["error"])
                st.markdown("**转写结果（可修改后再提交）**")
                transcript = st.text_area(
                    "转写文字",
                    value=st.session_state.get("voice_transcript", ""),
                    height=100,
                    key=f"voice_text_{round_no}_{sig[:8]}",
                )
                r = st.session_state.get("voice_rhythm") or {}
                if r and "error" not in r:
                    st.markdown(
                        f"**口语节奏**：时长 {r['duration_seconds']}s · 有效说话 {r['speech_seconds']}s · "
                        f"停顿 {r['pause_count']} 次 · 最长停顿 {r['longest_pause_seconds']}s"
                    )
                    if "speech_rate" in r:
                        st.caption(f"语速约 {r['speech_rate']} 字/分钟 · 口头禅 {r.get('filler_count', 0)} 次")
                elif r.get("error"):
                    st.caption(r["error"])
                if a.get("confidence") is not None:
                    st.caption(f"转写置信度参考：{a['confidence']}（可能受咬字、口音或环境影响）")
                if st.button("提交这段回答"):
                    if not transcript.strip():
                        st.session_state.error = "转写内容为空，请先录音或手动输入"
                        st.rerun()
                    try:
                        with st.spinner("正在生成反馈…"):
                            st.session_state.current_turn = interview.generate_feedback(
                                interviewer, rec, q["question"], transcript, q
                            )
                        st.session_state.current_turn["voice_input"] = {
                            "transcript": transcript,
                            "asr_engine": a.get("engine"),
                            "asr_confidence": a.get("confidence"),
                            "rhythm": r,
                        }
                        attach_face_stats(st.session_state.current_turn)
                    except LLMError as exc:
                        st.session_state.error = f"反馈生成失败：{exc}（进度未丢失，可重试）"
                        st.rerun()
                    rec["rounds"].append(st.session_state.current_turn)
                    st.session_state.stage = "feedback"
                    st.session_state.error = None
                    st.session_state.success_msg = "反馈已生成"
                    st.rerun()
        else:
            with st.container(border=True):
                st.markdown("#### 轮到你回答")
                answer = st.text_area(
                    "你的回答",
                    height=160,
                    key="answer_input",
                    placeholder="尽量用一个具体经历说明：当时是什么情况、你做了什么、结果如何。",
                )
                submit_answer = st.button("提交回答", type="primary", use_container_width=True)
            if submit_answer:
                if not answer.strip():
                    st.session_state.error = "回答不能为空，请先输入内容"
                    st.rerun()
                try:
                    with st.spinner("正在生成反馈…"):
                        st.session_state.current_turn = interview.generate_feedback(
                            interviewer, rec, q["question"], answer, q
                        )
                    attach_face_stats(st.session_state.current_turn)
                except LLMError as exc:
                    st.session_state.error = f"反馈生成失败：{exc}（进度未丢失，可重试）"
                    st.rerun()
                rec["rounds"].append(st.session_state.current_turn)
                st.session_state.stage = "feedback"
                st.session_state.error = None
                st.session_state.success_msg = "反馈已生成"
                st.rerun()
    else:
        turn = st.session_state.current_turn
        st.markdown("### 结构化反馈")
        st.caption("不生成综合分数；未通过原文及具体性核验的判断不会展示。")
        if interviewer.provider == "mock":
            st.info("当前为样例模式：反馈仅按简单文本规则演示流程，不代表真实 AI 判断。")
        with st.container(border=True):
            render_feedback(turn)

        render_face_stats(turn)

        st.markdown("### 表达成分")
        component_table(turn["components"])

        with st.expander("语音节奏参考（可选，上传本题 WAV 录音）"):
            audio_file = st.file_uploader("上传录音（仅 16-bit PCM WAV）", type=["wav"])
            if audio_file is not None:
                res = voice.analyze_audio(audio_file.getvalue(), reference_text=turn.get("answer", ""))
                if "error" in res:
                    st.caption(res["error"])
                else:
                    st.markdown(
                        f"时长 {res['duration_seconds']:.1f}s · 有效说话 {res['speech_seconds']:.1f}s · "
                        f"停顿 {res['pause_count']} 次 · 最长停顿 {res['longest_pause_seconds']:.1f}s"
                    )
                    if "speech_rate" in res:
                        st.caption(f"语速约 {res['speech_rate']:.0f} 字/分钟 · 口头禅 {res['filler_count']} 次")
                    turn["voice_check"] = {k: v for k, v in res.items() if k != "error"}

        improvement_targets = [
            comment.get("text", "").strip()
            for comment in turn.get("feedback", {}).get("comments", {}).values()
            if isinstance(comment, dict)
            and comment.get("kind") == "improvement"
            and comment.get("text", "").strip()
        ][:2]
        with st.container(border=True):
            st.markdown("### 重答此题 · 对比改进")
            st.caption("挑一条反馈作为练习重点，再写一版回答；原回答和重答都会保留。")
            with st.form("reanswer_form"):
                target_index = -1
                if improvement_targets:
                    target_index = st.selectbox(
                        "这次想重点练哪一条？",
                        options=[-1, *range(len(improvement_targets))],
                        index=1,
                        format_func=lambda i: "不指定目标" if i < 0 else improvement_targets[i],
                        key="reanswer_target",
                    )
                new_answer = st.text_area(
                    "再答一遍",
                    height=140,
                    key="reanswer_input",
                    placeholder="针对刚才的建议，补充具体行动、依据或结果。",
                )
                do_reanswer = st.form_submit_button(
                    "提交重答", type="primary", use_container_width=True
                )
        if do_reanswer and new_answer.strip():
            selected_target = (
                improvement_targets[target_index] if target_index >= 0 else ""
            )
            try:
                with st.spinner("正在核对重答反馈…"):
                    interview.add_reanswer(
                        rec,
                        len(rec["rounds"]) - 1,
                        new_answer,
                        interviewer,
                        practice_target=selected_target,
                    )
            except LLMError as exc:
                st.session_state.error = f"重答反馈生成失败：{exc}（原记录已保留，可重试）"
            st.rerun()
        reanswers = turn.get("reanswers") or ([turn["reanswer"]] if turn.get("reanswer") else [])
        if reanswers:
            st.caption("第一次回答的成分")
            component_table(turn["components"])
            for attempt, rea in enumerate(reanswers, 1):
                with st.expander(f"第 {attempt} 次重答", expanded=attempt == len(reanswers)):
                    if rea.get("practice_target"):
                        st.caption(f"练习目标：{rea['practice_target']}")
                    st.markdown(f"**重答内容**：{rea.get('reanswer', '')}")
                    component_table(rea.get("components", {}))
                    if rea.get("feedback"):
                        render_feedback({
                            "answer": rea.get("reanswer", ""),
                            "feedback": rea["feedback"],
                            "checks": rea.get("checks", {}),
                            "issues": rea.get("issues", []),
                            "retries": rea.get("retries", 0),
                            "answer_sufficient": rea.get("answer_sufficient"),
                        })

        done_rounds = len([t for t in rec["rounds"] if "answer" in t])
        c1, c2 = st.columns(2)
        with c1:
            if st.button("下一题"):
                try:
                    with st.spinner("正在生成下一题…"):
                        st.session_state.current_question = interview.generate_next_question(interviewer, rec)
                except LLMError as exc:
                    st.session_state.error = f"生成下一题失败：{exc}"
                    st.rerun()
                st.session_state.stage = "answering"
                st.session_state.success_msg = "下一题已准备好"
                for _k in ("voice_asr", "voice_rhythm", "voice_transcript", "voice_audio_id", "voice_audio"):
                    st.session_state[_k] = None
                clear_face_reference()
                st.rerun()
        with c2:
            if st.button("结束并保存", disabled=done_rounds < int(rec.get("min_rounds", cfg["min_rounds"]))):
                ok, msg = record_store.save_record(rec)
                if ok:
                    st.session_state.error = None
                    st.session_state.stage = "done"
                    st.session_state.success_msg = None
                    st.session_state.save_status = msg
                else:
                    # 保存失败必须留在当前反馈页：回答、反馈和重答都还在内存中，
                    # 用户可检查网络或登录状态后直接再次点击保存。
                    st.session_state.error = msg
                    st.session_state.success_msg = None
                    st.session_state.save_status = None
                st.rerun()


elif st.session_state.stage == "trend":
    st.title("跨次训练趋势")
    st.caption(
        "只比较表达成分的出现与缺失，不生成综合分数；"
        "按每轮首次回答统计，重答用于单题前后对比，避免重复计数。"
    )
    trend_error = None
    try:
        loaded_records = record_store.list_full_records(limit=10)
    except CloudStoreError as exc:
        loaded_records = []
        trend_error = str(exc)
    analysis = trends.build_training_trend(loaded_records, max_sessions=10)
    if trend_error:
        st.error(f"训练趋势读取失败：{trend_error}")
    elif analysis["total_sessions"] == 0:
        st.info("还没有可统计的训练记录。完成并保存一次训练后，这里会开始整理变化。")
    else:
        with st.container(border=True):
            st.markdown(
                f"**训练 {analysis['total_sessions']} 次** · "
                f"共 {analysis['total_rounds']} 轮 · 最近最多统计 {analysis['window_size']} 次"
            )
            st.caption("出现率是表达成分的记录统计，不是面试表现分数。")
        if analysis["total_sessions"] < 2:
            st.info("当前只有一次训练。再完成一次后，可以比较每次训练的变化。")
        st.markdown("### 四项表达成分出现率")
        for offset in (0, 2):
            metric_columns = st.columns(2)
            for column, name in zip(
                metric_columns, trends.COMPONENT_NAMES[offset:offset + 2]
            ):
                info = analysis["components"][name]
                with column:
                    with st.container(border=True):
                        st.markdown(f"**{name}**")
                        if info["rate"] is None:
                            st.caption("暂无可统计的判定数据")
                        else:
                            st.markdown(f"### {info['rate']:.1f}%")
                            st.caption(
                                f"出现 {info['present']} 次 · 缺失 {info['missing']} 次"
                            )
                            st.progress(int(round(info["rate"])))
        if analysis["repeated_missing"]:
            st.markdown("### 反复缺失的表达成分")
            missing_columns = st.columns(min(2, len(analysis["repeated_missing"][:4])))
            for index, item in enumerate(analysis["repeated_missing"][:4]):
                with missing_columns[index % len(missing_columns)]:
                    with st.container(border=True):
                        st.markdown(f"**{item['name']}**")
                        st.caption(
                            f"缺失 {item['missing_rounds']} 轮"
                            + (
                                f" · 占有效判定 {item['missing_rate']:.1f}%"
                                if item["missing_rate"] is not None
                                else ""
                            )
                        )
        else:
            st.success("当前统计范围内，四项成分没有出现反复缺失。")
        with st.expander("查看各次训练明细"):
            lines = ["| 时间 | 场景 | 轮次 | 具体经历 | 自己的行动 | 结果 | 数字 |", "|---|---|---:|---:|---:|---:|---:|"]
            for item in analysis["sessions"]:
                rates = [
                    "—" if item["presence_rate"][name] is None else f"{item['presence_rate'][name]:.0f}%"
                    for name in trends.COMPONENT_NAMES
                ]
                lines.append(
                    f"| {item['created_at'][:16]} | {item['scene'] or '未命名'} | {item['round_count']} | "
                    + " | ".join(rates)
                    + " |"
                )
            st.markdown("\n".join(lines))
    if st.button("返回开始页", key="trend_back"):
        reset()
        st.rerun()

elif st.session_state.stage == "done":
    rec = st.session_state.record
    st.title("本次训练已保存")
    if CLOUD_ENABLED:
        st.success(f"云端记录已保存并通过读回校验：{rec['session_id']}")
    else:
        st.success(f"记录已落盘：{rec['session_id']}.json")
    st.markdown(f"场景：{rec['scene']} · 轮次：{len(rec['rounds'])} · 模式：{mode_label()}")
    render_summary(rec)
    st.markdown("### 每轮成分一览")
    for i, t in enumerate(rec["rounds"], 1):
        st.markdown(f"**第 {i} 轮**：{t['question'][:40]}……")
        component_table(t["components"])
    c1, c2 = st.columns(2)
    with c1:
        if st.button("查看完整记录"):
            st.session_state.stage = "review"
            st.session_state.review_status = "已保存记录"
            st.rerun()
    with c2:
        if st.button("再练一次"):
            reset()
            st.rerun()


elif st.session_state.stage == "review":
    rec = st.session_state.record
    st.title("历史记录查看")
    st.caption(f"读取状态：{st.session_state.get('review_status') or 'ok'} · 场景：{rec['scene']} · 轮次：{len(rec['rounds'])}")
    if st.session_state.error:
        st.error(st.session_state.error)
    for i, t in enumerate(rec["rounds"], 1):
        st.markdown(f"### 第 {i} 轮")
        st.markdown(f"**问题**：{t.get('question', '')}")
        render_feedback(t)
        component_table(t.get("components", {}))
        reanswers = t.get("reanswers") or ([t["reanswer"]] if t.get("reanswer") else [])
        for attempt, rea in enumerate(reanswers, 1):
            st.markdown(f"**第 {attempt} 次重答**")
            if rea.get("practice_target"):
                st.caption(f"练习目标：{rea['practice_target']}")
            st.markdown(f"**重答**：{rea.get('reanswer', '')}")
            if rea.get("feedback"):
                render_feedback({
                    "answer": rea.get("reanswer", ""),
                    "feedback": rea["feedback"],
                    "checks": rea.get("checks", {}),
                    "issues": rea.get("issues", []),
                    "retries": rea.get("retries", 0),
                })
            component_table(rea.get("components", {}))
    render_summary(rec)
    c1, c2 = st.columns(2)
    with c1:
        if st.button("返回开始页"):
            reset()
            st.rerun()
    with c2:
        if st.button("继续此训练"):
            try:
                with st.spinner("正在准备下一题…"):
                    if (
                        rec.get("job_description")
                        and not rec.get("job_competencies")
                        and interviewer.provider != "mock"
                    ):
                        interview.extract_job_competencies(interviewer, rec)
                    st.session_state.current_question = interview.generate_next_question(interviewer, rec)
                st.session_state.stage = "answering"
                st.session_state.success_msg = "已继续训练，下一题已准备好"
                st.session_state.error = None
                for _k in ("voice_asr", "voice_rhythm", "voice_transcript", "voice_audio_id", "voice_audio"):
                    st.session_state[_k] = None
                clear_face_reference()
                st.rerun()
            except LLMError as exc:
                st.session_state.error = f"继续训练失败：{exc}"
                st.rerun()
