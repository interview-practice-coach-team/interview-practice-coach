"""面镜 —— AI 面试陪练与复盘 Streamlit 入口。

启动：streamlit run app.py
"""

from __future__ import annotations

import hashlib
import html as _html
import os
import re
import sys
import time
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

from core import (
    asr,
    face_tracker,
    interview,
    presentation as presentation_doc,
    repository,
    storage,
    timing,
    timer_audio,
    trends,
    voice,
)
from core.accounts import AuthError, SupabaseAuth, safe_account_label
from core.cloud_store import CloudStoreError
from core.config import load_config
from core.llm import LLMError, OpenAICompatInterviewer, build_interviewer
from core import scenes
from core.verification import (
    detect_vague_feedback,
    feedback_reports_off_topic,
    quote_context_is_present,
    verify_quote,
)

st.set_page_config(
    page_title="面镜 · AI 面试陪练与复盘",
    layout="wide",
    initial_sidebar_state="auto",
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

ASR_PROFILES = {
    "最快（tiny，准确率略低）": ("tiny", 1),
    "均衡（base，默认）": ("base", 3),
    "最准（small，首次下载和转写更慢）": ("small", 5),
}

if "account_session" not in st.session_state:
    st.session_state.account_session = None
if "auth_notice" not in st.session_state:
    st.session_state.auth_notice = None
if "logout_confirmation_pending" not in st.session_state:
    st.session_state.logout_confirmation_pending = False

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
    st.title("面镜")
    st.caption("AI 面试陪练与复盘")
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
    st.title("欢迎回到面镜")
    st.caption("AI 面试陪练与复盘 · 训练记录私密保存，跨重启可恢复。")
    if st.session_state.get("auth_notice"):
        st.info(st.session_state.auth_notice)

    auth = SupabaseAuth(str(cfg["supabase_url"]), str(cfg["supabase_anon_key"]))
    login_tab, register_tab = st.tabs(["登录", "注册"])
    with login_tab:
        with st.form("login_form"):
            identifier = st.text_input(
                "用户名",
                key="login_username",
                placeholder="4—24 位字母、数字或下划线；已有邮箱也可直接输入",
                autocomplete="username",
            )
            password = st.text_input(
                "密码",
                type="password",
                key="login_password",
                placeholder="输入注册时设置的密码",
                autocomplete="current-password",
            )
            submitted = st.form_submit_button("登录", type="primary", use_container_width=True)
        st.caption("用户名不区分大小写。浏览器若提示保存或填充密码，这是浏览器密码管理器，可直接忽略。")
        if submitted:
            try:
                with st.spinner("正在登录…"):
                    session = auth.sign_in_identifier(identifier, password)
            except AuthError as exc:
                st.error(f"登录失败：{exc}")
            else:
                st.session_state.account_session = session
                st.session_state.auth_notice = None
                st.rerun()
    with register_tab:
        with st.form("register_form"):
            new_username = st.text_input(
                "用户名（4—24 位字母、数字或下划线）",
                key="register_username",
                placeholder="例如：student_01",
                autocomplete="username",
            )
            new_password = st.text_input(
                "设置密码（至少 8 位）",
                type="password",
                key="register_password",
                placeholder="至少 8 位",
                autocomplete="new-password",
            )
            confirm_password = st.text_input(
                "确认密码",
                type="password",
                key="register_confirm",
                placeholder="再输入一次密码",
                autocomplete="new-password",
            )
            submitted = st.form_submit_button("注册", type="primary", use_container_width=True)
        if submitted:
            validation_errors = []
            canonical_username = str(new_username or "").strip().lower()
            if not re.fullmatch(r"[a-z0-9_]{4,24}", canonical_username):
                validation_errors.append(
                    "用户名需为 4—24 位，只能包含英文字母、数字和下划线"
                )
            if len(new_password) < 8:
                validation_errors.append("密码至少需要 8 位")
            if new_password != confirm_password:
                validation_errors.append("两次输入的密码不一致")
            if validation_errors:
                st.error(
                    "请修改以下内容后重试：\n\n"
                    + "\n".join(f"- {message}" for message in validation_errors)
                )
            else:
                try:
                    with st.spinner("正在创建账号…"):
                        result = auth.sign_up_username(new_username, new_password)
                except AuthError as exc:
                    st.error(f"注册失败：{exc}")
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


with st.sidebar.expander("AI API 设置", expanded=False):
    active_user_config = st.session_state.get("user_llm_config")
    session_in_progress = st.session_state.get("stage") in (
        "answering",
        "feedback",
        "exit_confirm",
    )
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
        active_record = st.session_state.get("record")
        completed = len(
            [
                turn
                for turn in (active_record or {}).get("rounds", [])
                if "answer" in turn
            ]
        )
        if completed:
            st.caption(
                f"本场已完成 {completed} 轮回答，展开或收起此设置不会清空进度。"
            )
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
        st.caption(
            "密钥保存在当前会话内存中，不写入训练记录或配置文件。"
            "请求会由本站服务端临时转发给你选择的模型服务商；"
            "应用不会主动保存或写入训练记录、配置文件。"
            "建议使用单独且设置限额的密钥，并可随时在服务商后台撤销。"
        )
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
            "请求会由本站服务端临时转发给你选择的模型服务商；"
            "应用不会主动保存或写入训练记录、配置文件。"
            "建议使用单独且设置限额的密钥，并可随时在服务商后台撤销。"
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
if "live_face_processor" not in st.session_state:
    st.session_state.live_face_processor = None
if "live_face_conn" not in st.session_state:
    st.session_state.live_face_conn = None
if "live_face_signalling_since" not in st.session_state:
    st.session_state.live_face_signalling_since = None
if "success_msg" not in st.session_state:
    st.session_state.success_msg = None
if "review_status" not in st.session_state:
    st.session_state.review_status = None
if "round_timer" not in st.session_state:
    st.session_state.round_timer = None
if "timer_sound_enabled" not in st.session_state:
    st.session_state.timer_sound_enabled = True
if "timer_audio_phase" not in st.session_state:
    st.session_state.timer_audio_phase = None
if "timer_last_tick_remaining" not in st.session_state:
    st.session_state.timer_last_tick_remaining = None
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
    st.session_state.live_face_processor = None
    st.session_state.live_face_conn = None
    st.session_state.live_face_signalling_since = None
    st.session_state.face_live_epoch += 1


def render_live_face_panel(epoch: int) -> None:
    """渲染稳定的 WebRTC 摄像头控件；状态与统计由独立 fragment 轮询。

    WebRTC 组件本身不能放在每秒重跑的 fragment 里，否则连接中的重绘会
    放大云端网络抖动、甚至让用户误以为摄像头反复掉线。
    """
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
    state = getattr(ctx, "state", None)
    st.session_state.live_face_processor = getattr(ctx, "video_processor", None)
    st.session_state.live_face_conn = {
        "playing": bool(getattr(state, "playing", False)),
        "signalling": bool(getattr(state, "signalling", False)),
        "updated_at": time.time(),
    }
    if st.session_state.live_face_processor is None:
        render_live_face_wait_status()
        return
    render_live_face_stats()


@st.fragment(run_every=1)
def render_live_face_wait_status() -> None:
    """在等待授权或建立 WebRTC 连接时给出可操作的状态说明。"""
    if st.session_state.get("live_face_processor") is not None:
        return
    conn = st.session_state.get("live_face_conn") or {}
    signalling = bool(conn.get("signalling"))
    if signalling:
        since = st.session_state.get("live_face_signalling_since")
        if not isinstance(since, (int, float)):
            since = time.time()
            st.session_state.live_face_signalling_since = since
        waited = max(0.0, time.time() - float(since))
        if waited >= 8:
            st.warning(
                "摄像头连接已等待超过 8 秒：校园网、公司网络或云端代理可能拦截了 WebRTC。"
                "请改选「拍照采样」，它同样会统计看镜头、低头/侧脸等参考指标。"
            )
        else:
            st.caption("正在连接摄像头并等待浏览器授权…连接成功后开始每约 0.3 秒采样一帧。")
    else:
        st.session_state.live_face_signalling_since = None
        st.info(
            "点击上方 START 并允许浏览器使用摄像头后开始采样。"
            "如果一直停在连接中，请改选「拍照采样」；不启用摄像头也可以正常完成文字训练。"
        )
    st.caption(
        "启动后约每秒采样 3 帧；照片和视频仅用于当前会话内存分析，"
        "应用不将其保存为文件、训练记录或 Supabase，只保留聚合统计指标。"
    )


@st.fragment(run_every=1)
def render_live_face_stats() -> None:
    """只轮询处理器的聚合统计，不重新声明 WebRTC 组件。"""
    processor = st.session_state.get("live_face_processor")
    if processor is None or st.session_state.get("stage") != "answering":
        return
    stats = processor.snapshot()
    st.session_state.live_face_stats = stats
    st.caption(
        f"已采样 {stats['frames']} 帧 · 检测到人脸 {_pct(stats['face_present_ratio'])} · "
        f"看镜头 {_pct(stats.get('looking_ratio'))} · 低头 {_pct(stats.get('head_down_ratio'))}"
    )
    st.caption(
        f"明显偏离镜头 {int(stats.get('away_events') or 0)} 次 · "
        f"最长连续偏离约 {float(stats.get('longest_away_seconds') or 0):.1f} 秒"
    )
    if stats.get("face_detector"):
        st.caption(f"当前人脸检测：{stats['face_detector']}")
    st.caption(
        "实时帧仅用于当前会话内存分析，应用不将其保存为文件、训练记录或 Supabase；"
        "提交回答时只保存聚合指标。不启用摄像头也可以正常完成文字训练。"
    )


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
    for key in ("record", "stage", "current_question", "current_turn", "error", "success_msg", "review_status", "voice_asr", "voice_rhythm", "voice_transcript", "voice_audio_id", "voice_audio", "round_timer", "timer_audio_phase", "timer_last_tick_remaining", "exit_return_stage"):
        st.session_state[key] = None if key != "stage" else "setup"
    clear_face_reference()


def training_in_progress() -> bool:
    """当前是否存在尚未保存、正在问答中的训练。"""
    return (
        st.session_state.get("stage") in ("answering", "feedback", "exit_confirm")
        and isinstance(st.session_state.get("record"), dict)
    )


def start_round_timer(record: dict | None = None) -> None:
    rec = record or st.session_state.get("record") or {}
    st.session_state.round_timer = timing.new_state(
        rec.get("time_limits"), time.time()
    )
    st.session_state.timer_audio_phase = None
    st.session_state.timer_last_tick_remaining = None


def ensure_round_timer(record: dict) -> dict:
    state = timing.advance_state(
        st.session_state.get("round_timer"),
        record.get("time_limits"),
        time.time(),
    )
    st.session_state.round_timer = state
    return state


def _timer_card_html(
    state: dict,
    limits: dict,
    remaining: int,
    audio_kinds: list[str],
) -> str:
    """生成与面镜配色一致的倒计时卡片和一次性提示音。"""
    phase = str(state.get("phase") or "answering")
    minutes, seconds = divmod(max(0, int(remaining)), 60)
    sound_on = bool(st.session_state.get("timer_sound_enabled", True))
    if phase == "thinking":
        total = max(1, int(limits.get("thinking_seconds") or 60))
        kicker = "思考时间"
        lead = "思考中 · 可提前开始回答"
        note = "先整理结构，不需要立即作答。"
        urgency = "warning" if remaining <= 10 else "thinking"
    elif phase == "expired":
        total = max(1, int(limits.get("answer_seconds") or 120))
        remaining = 0
        kicker = "时间到"
        lead = "本轮回答到时"
        note = "输入已停止。请提交到时前的内容，或记录本题未作答。"
        urgency = "expired"
    else:
        total = max(1, int(limits.get("answer_seconds") or 120))
        kicker = "回答时间"
        lead = "作答中 · 文字 / 口头可切换"
        if remaining <= 10:
            urgency = "critical"
            note = "最后 10 秒：优先收束到核心结论和结果。"
        elif remaining <= 30:
            urgency = "warning"
            note = "进入最后半分钟：准备收束回答。"
        else:
            urgency = "answering"
            note = "按正常节奏作答，文字和口头方式可随时切换。"
    ratio = max(0.0, min(1.0, remaining / total))
    degrees = round(ratio * 360)
    percent = round(ratio * 100)
    sound_text = "提示音仅最后 10 秒轻响" if sound_on else "提示音已关闭"
    audio_html = "".join(timer_audio.audio_tag(kind) for kind in audio_kinds)
    return (
        f'<div class="timer-hud timer-{urgency}" data-phase="{phase}" role="timer" '
        f'aria-label="{kicker}，剩余 {minutes} 分 {seconds} 秒">'
        f'<div class="timer-ring" style="--timer-progress:{degrees}deg">'
        f'<div class="timer-ring-inner"><span class="timer-kicker">{kicker}</span>'
        f'<span class="timer-value">{minutes:02d}:{seconds:02d}</span></div></div>'
        f'<div class="timer-copy"><div class="timer-head"><span class="timer-pip"></span>'
        f'<strong>{lead}</strong><span class="timer-sound-state">{sound_text}</span></div>'
        f'<p>{note}</p><div class="timer-track"><span style="width:{percent}%"></span></div>'
        f'</div></div>{audio_html}'
    )


@st.fragment(run_every=1)
def render_round_timer() -> None:
    record = st.session_state.get("record")
    if not isinstance(record, dict) or st.session_state.get("stage") != "answering":
        return
    limits = record.get("time_limits") or {}
    if not limits.get("enabled"):
        return
    previous_phase = (st.session_state.get("round_timer") or {}).get("phase")
    now = time.time()
    state = timing.advance_state(
        st.session_state.get("round_timer"), limits, now
    )
    st.session_state.round_timer = state
    remaining = max(0, int(float(state.get("deadline") or now) - now + 0.999))
    phase_changed = bool(previous_phase and state["phase"] != previous_phase)
    announced = st.session_state.get("timer_audio_phase")
    sound_on = bool(st.session_state.get("timer_sound_enabled", True))
    audio_kinds: list[str] = []
    # 阶段切换会立刻整页 rerun；把提示音留给 rerun 后的新页面播放，避免
    # 标签刚输出就被销毁。最后 10 秒的逐秒轻响只在作答阶段出现。
    if sound_on and not phase_changed:
        if announced != state["phase"]:
            kind = {
                "thinking": "thinking",
                "answering": "answering",
                "expired": "timeup",
            }.get(state["phase"])
            if kind:
                audio_kinds.append(kind)
            st.session_state.timer_audio_phase = state["phase"]
            st.session_state.timer_last_tick_remaining = None
        elif (
            state["phase"] == "answering"
            and 1 <= remaining <= 10
            and st.session_state.get("timer_last_tick_remaining") != remaining
        ):
            audio_kinds.append("tick")
            st.session_state.timer_last_tick_remaining = remaining
    st.markdown(
        _timer_card_html(state, limits, remaining, audio_kinds),
        unsafe_allow_html=True,
    )
    if state["phase"] == "thinking":
        if st.button("提前开始回答", key="btn_start_answer_early"):
            st.session_state.round_timer = timing.start_answering(
                state, limits, time.time()
            )
            st.rerun(scope="app")
    if phase_changed:
        st.rerun(scope="app")


def perform_logout() -> None:
    account = st.session_state.get("account_session")
    if account is not None:
        SupabaseAuth(
            str(cfg["supabase_url"]), str(cfg["supabase_anon_key"])
        ).sign_out(account.access_token)
    st.session_state.account_session = None
    st.session_state.auth_notice = None
    st.session_state.logout_confirmation_pending = False
    reset()


def save_training_progress(ended_early: bool = False) -> None:
    rec = st.session_state.get("record")
    if not isinstance(rec, dict):
        return
    rec["ended_early"] = bool(ended_early)
    ok, msg = record_store.save_record(rec)
    if ok:
        st.session_state.error = None
        st.session_state.stage = "done"
        st.session_state.success_msg = None
        st.session_state.save_status = msg
    else:
        st.session_state.error = msg
        st.session_state.success_msg = None
        st.session_state.save_status = None
    st.rerun()


def request_exit_training() -> None:
    current_stage = st.session_state.get("stage")
    if current_stage in ("answering", "feedback"):
        st.session_state.exit_return_stage = current_stage
    st.session_state.stage = "exit_confirm"
    st.session_state.error = None
    st.rerun()


st.sidebar.title("面镜")
st.sidebar.caption("AI 面试陪练与复盘")
st.sidebar.markdown(
    '<div class="mode-card"><span>当前模式</span>'
    f"<strong>{_html.escape(mode_label())}</strong></div>",
    unsafe_allow_html=True,
)

if CLOUD_ENABLED:
    account = st.session_state.get("account_session")
    st.sidebar.success(f"账号：{safe_account_label(account) if account else '已登录'}")
    if st.session_state.get("logout_confirmation_pending"):
        st.sidebar.warning("当前有尚未保存的训练。退出会放弃本场回答和反馈。")
        if st.sidebar.button(
            "确认退出并放弃训练",
            key="btn_logout_confirm",
            type="primary",
            use_container_width=True,
        ):
            perform_logout()
            st.rerun()
        if st.sidebar.button(
            "继续当前训练",
            key="btn_logout_cancel",
            use_container_width=True,
        ):
            st.session_state.logout_confirmation_pending = False
            st.rerun()
    elif st.sidebar.button("退出登录", key="btn_logout"):
        if training_in_progress():
            st.session_state.logout_confirmation_pending = True
            st.rerun()
        perform_logout()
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
    navigation_locked = training_in_progress()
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
        if navigation_locked:
            st.caption("当前有未保存训练；完成或保存前暂不能切换历史记录，避免覆盖进度。")
        choice = st.selectbox(
            "选择一条记录",
            options,
            key="hist_choice",
            disabled=navigation_locked,
        )
        picked = records[options.index(choice)]
        c_view, c_cont = st.columns(2)
        if c_view.button("查看", key="btn_view", disabled=navigation_locked):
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
        if c_cont.button("继续此训练", key="btn_cont", disabled=navigation_locked):
            loaded, status = record_store.load_record(picked["path"])
            if loaded:
                st.session_state.record = loaded
                planned = interview.planned_round_count(
                    loaded, int(cfg["min_rounds"])
                )
                completed = len(
                    [turn for turn in loaded.get("rounds", []) if "answer" in turn]
                )
                if completed >= planned:
                    st.session_state.stage = "review"
                    st.session_state.review_status = "计划轮数已完成"
                    st.session_state.success_msg = (
                        f"这条记录已完成计划 {planned} 轮，可查看，不会继续生成题目"
                    )
                    st.session_state.error = None
                    st.rerun()
                try:
                    with st.spinner("正在准备下一题…"):
                        if (
                            loaded.get("job_description")
                            and not loaded.get("job_competencies")
                            and interviewer.provider != "mock"
                        ):
                            interview.extract_job_competencies(interviewer, loaded)
                        st.session_state.current_question = interview.generate_next_question(interviewer, loaded)
                    start_round_timer(loaded)
                    st.session_state.stage = "answering"
                    st.session_state.success_msg = "已从历史记录继续，下一题已准备好"
                    st.session_state.error = None
                    st.rerun()
                except LLMError as exc:
                    st.session_state.error = f"继续训练失败：{exc}"
                    st.rerun()
            else:
                st.session_state.error = f"读取失败：{status}"

if st.sidebar.button(
    "查看训练趋势",
    key="btn_trend",
    disabled=training_in_progress(),
    help="当前训练尚未保存时，请先结束并保存，避免切换页面覆盖进度。",
):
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
                evidence = list(dict.fromkeys(info.get("evidence") or []))[:5]
                st.caption(f"{source} · {'、'.join(evidence) or '暂无原文线索'}")


def verified_feedback_comments(turn: dict) -> dict:
    """只返回通过原文、上下文、类型与具体性核验的评语。"""
    feedback = turn.get("feedback", {})
    if not isinstance(feedback, dict):
        feedback = {}
    comments = feedback.get("comments", {})
    if not isinstance(comments, dict):
        comments = {}
    if "answer_sufficient" in turn and turn.get("answer_sufficient") is not True:
        return {}
    answer = turn.get("answer", "")
    checks = turn.get("checks", {}) or {}
    if not isinstance(checks, dict):
        checks = {}
    verified: dict[str, dict] = {}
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
            verified[key] = comment
    return verified


def render_practice_focus(focus: dict) -> None:
    """重答前只保留一个最值得练的目标，降低“不知道从哪改”的负担。"""
    st.markdown("**本轮唯一练习重点**")
    st.markdown(f"#### {focus.get('title', '先把一件事讲完整')}")
    if focus.get("quote"):
        st.markdown(f"> 对应回答原句：{focus['quote']}")
    if focus.get("why"):
        st.write(focus["why"])
    if focus.get("template"):
        st.caption("写法提示：" + focus["template"])
    missing = focus.get("missing") or []
    if len(missing) > 1:
        st.caption("先只补这一项；其余待补：" + "、".join(missing[1:]))


def render_practice_target_result(
    target: str,
    result: dict,
    checks: dict | None = None,
) -> None:
    """在重答结果最上方明确回答：这次只练的那一件事做到了没有。"""
    status = result.get("status", "无法判断")
    st.markdown(f"**本次只练这一件事 · {status}**")
    if target:
        st.caption("练习目标：" + target)
    if result.get("note"):
        st.write(result["note"])
    quote = result.get("quote")
    quote_ok = (checks or {}).get("practice_target_quote_ok")
    if quote and quote_ok is not False:
        st.markdown(f"> 重答依据：**{quote}**")
    elif status == "尚未看到":
        st.caption("这次重答里还没有找到体现目标的原句，可以再改一版，只补这一项。")


def render_component_changes(changes: list[dict]) -> None:
    """把“补上了什么 / 丢了什么”直接摆在重答结果上方。"""
    if not changes:
        st.caption("成分变化：四项出现情况与第一次回答相同。")
        return
    parts = []
    removed = []
    for row in changes:
        source = "AI 标注" if row.get("by") == "ai" else "程序核对"
        arrow = "未出现 → 已出现" if row.get("direction") == "added" else "已出现 → 未出现"
        parts.append(f"{row['name']}（{source}）：{arrow}")
        if row.get("direction") == "removed":
            removed.append(row["name"])
    st.caption("成分变化 · " + "；".join(parts))
    if removed:
        st.warning("重答后反而少了：" + "、".join(removed) + "。下一版只把丢失的这一项补回来。")


def render_feedback(turn: dict, *, show_practice_target: bool = True):
    """按优点与改进点分组展示带原文引用的结构化反馈。"""
    feedback = turn.get("feedback", {})
    if not isinstance(feedback, dict):
        feedback = {}
    comments = feedback.get("comments", {}) if isinstance(feedback.get("comments", {}), dict) else {}
    answer = turn.get("answer", "")
    checks = turn.get("checks", {}) or {}
    if not isinstance(checks, dict):
        checks = {}
    if checks.get("integrity_preserved") is False:
        st.error(
            "诚信边界提醒：模型曾建议删除或弱化“虚构 / 模拟 / 练习”等真实性限定，"
            "这条建议已被隐藏。请保留真实说明，不要把它改成看似真实经历。"
        )
    verified_comments = verified_feedback_comments(turn)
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
    if feedback_reports_off_topic(qtext):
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
    if show_practice_target and isinstance(target_result, dict):
        render_practice_target_result(
            turn.get("practice_target", ""),
            target_result,
            checks,
        )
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
        columns = st.columns(3)
        columns[0].metric("正对摄像头参考", percent(stats.get("looking_ratio")))
        columns[1].metric(
            "明显偏离镜头",
            f"{int(stats.get('away_events') or 0)} 次",
        )
        columns[2].metric(
            "最长连续偏离",
            f"{float(stats.get('longest_away_seconds') or 0):.1f}s",
        )
        engine = stats.get("engine") or "未记录"
        st.caption(
            f"采样引擎：{engine}。低头 {percent(stats.get('head_down_ratio'))}，"
            f"侧脸 {percent(stats.get('side_ratio'))}。偏离统计按约 0.3 秒采样估算；"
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

    timing_summary = summary.get("timing") or {}
    if timing_summary.get("enabled"):
        st.markdown("### 限时表现")
        time_cols = st.columns(3)
        time_cols[0].metric(
            "平均思考",
            f"{timing_summary.get('average_thinking_seconds') or 0:.1f}s",
        )
        time_cols[1].metric(
            "平均回答",
            f"{timing_summary.get('average_answer_seconds') or 0:.1f}s",
        )
        time_cols[2].metric(
            "超时 / 未作答",
            f"{timing_summary.get('timed_out_count', 0)} / {timing_summary.get('unanswered_count', 0)}",
        )
        if timing_summary.get("hint"):
            st.info("时间反馈：" + timing_summary["hint"])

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
            away_events = sum(int(fs.get("away_events") or 0) for fs in face_stats)
            longest_away = max(
                [float(fs.get("longest_away_seconds") or 0) for fs in face_stats] or [0]
            )
            st.markdown("**仪态（多帧采样）**")
            st.caption(
                f"共 {len(face_stats)} 轮采样：看镜头占比约 {_pct(look)}，"
                f"低头占比约 {_pct(down)}；明显偏离镜头 {away_events} 次，"
                f"最长约 {longest_away:.1f} 秒。"
            )
        if voice_stats:
            rates = [r.get("speech_rate") for r in voice_stats if r.get("speech_rate") is not None]
            filler_rates = [r.get("filler_rate_per_minute") for r in voice_stats if r.get("filler_rate_per_minute") is not None]
            st.markdown("**口语节奏**")
            rate_avg = _avg(rates)
            filler_avg = _avg(filler_rates)
            pieces = []
            if rate_avg is not None:
                pieces.append(f"平均语速约 {rate_avg} 字/分钟")
            if filler_avg is not None:
                pieces.append(f"口头禅平均约 {filler_avg} 次/分钟")
            st.caption("，".join(pieces) + "。" if pieces else "旧记录未包含可汇总的节奏字段。")

    blessing = summary.get("blessing")
    if blessing:
        st.markdown(
            '<div class="blessing-card">'
            '<span>给你的一句话</span>'
            f"<p>{_html.escape(blessing)}</p>"
            "</div>",
            unsafe_allow_html=True,
        )


if st.session_state.stage == "setup":
    st.title("开始一次面试训练")
    st.caption("项目答辩以 PPT 为问题依据；每题可自由切换文字或口头回答。")
    if st.button(
        "查看训练趋势",
        key="main_trend_setup",
        use_container_width=True,
    ):
        st.session_state.stage = "trend"
        st.session_state.error = None
        st.rerun()
    with st.container(border=True):
        with st.form("setup_form"):
            st.markdown("#### 01 · 练习设置")
            scene_names = scenes.list_scenes()
            default_idx = scene_names.index(cfg["scene"]) if cfg["scene"] in scene_names else 0
            scene = st.selectbox("面试场景", options=scene_names, index=default_idx)
            role = st.text_input("你的角色", value="候选人")
            goal = st.text_input("这次想练什么", value="练习用具体事例回答问题，而不是空泛表态")
            background = st.text_area(
                "必要背景（可选）",
                value="",
                height="content",
                placeholder="例如：面试的是学生会宣传部，之前做过班级文体委员",
            )
            presentation_file = st.file_uploader(
                "项目答辩 PPT（选择项目答辩时必填，仅支持 .pptx）",
                type=["pptx"],
                accept_multiple_files=False,
                help="会读取每页文字、表格、原生图表和图片 OCR 文字；不上传原始文件到本项目的持久数据库。",
            )
            script_file = st.file_uploader(
                "答辩稿（可选，TXT / Markdown / DOCX）",
                type=["txt", "md", "markdown", "docx"],
                accept_multiple_files=False,
            )
            st.caption(
                "PPT 原始文件和图片不写入训练记录；只保存页码、文字摘要、图表数值与 OCR 文字，便于逐题核验。"
            )
            st.markdown("#### 02 · 轮数与限时")
            default_rounds = min(10, max(2, int(cfg["min_rounds"])))
            planned_rounds = st.number_input(
                "训练轮数",
                min_value=2,
                max_value=10,
                value=default_rounds,
                help="达到设置的计划轮数后不再生成下一题，并开放“结束并保存”。",
            )
            timed_enabled = st.checkbox(
                "启用思考与回答限时",
                value=False,
                help="关闭时仍记录实际用时，但不会倒计时或禁止输入。",
            )
            time_cols = st.columns(2)
            thinking_seconds = time_cols[0].number_input(
                "思考时间（秒）",
                min_value=10,
                max_value=600,
                value=60,
                step=10,
            )
            answer_seconds = time_cols[1].number_input(
                "回答时间（秒）",
                min_value=10,
                max_value=900,
                value=120,
                step=10,
            )
            timer_sound_enabled = st.checkbox(
                "开启限时提示音（最后 10 秒轻响）",
                value=bool(st.session_state.get("timer_sound_enabled", True)),
                help="建议保持开启；开启限时后，进入最后 10 秒才会每秒轻响，到时再给一次结束提示音。",
            )
            st.caption("回答方式不再提前锁死：每题都可以在文字回答与口头回答之间切换。")
            submitted = st.form_submit_button("开始训练", type="primary", use_container_width=True)
    if submitted:
        if not scene.strip():
            st.session_state.error = "场景不能为空"
            st.rerun()
        parsed_presentation = None
        script_text = ""
        try:
            if presentation_file is not None:
                with st.spinner("正在读取 PPT 页面、图表和图片文字…"):
                    parsed_presentation = presentation_doc.parse_presentation(
                        presentation_file.name,
                        presentation_file.getvalue(),
                        enable_ocr=True,
                    )
            if script_file is not None:
                script_text = presentation_doc.parse_script(
                    script_file.name, script_file.getvalue()
                )
        except presentation_doc.PresentationParseError as exc:
            st.session_state.error = f"文件读取失败：{exc}"
            st.rerun()
        if scene == "项目答辩" and parsed_presentation is None:
            st.session_state.error = "项目答辩必须先上传可读取的 .pptx 文件"
            st.rerun()
        time_limits = timing.normalize_limits(
            timed_enabled, thinking_seconds, answer_seconds
        )
        st.session_state.timer_sound_enabled = bool(timer_sound_enabled)
        st.session_state.record = interview.new_session(
            scene,
            role,
            goal,
            cfg,
            int(planned_rounds),
            background,
            presentation=parsed_presentation,
            defense_script=script_text,
            time_limits=time_limits,
        )
        st.session_state.record["input_mode"] = "逐题选择"
        try:
            with st.spinner("正在准备第一题…"):
                st.session_state.current_question = interview.generate_next_question(interviewer, st.session_state.record)
        except LLMError as exc:
            st.session_state.error = f"准备训练失败：{exc}"
            st.session_state.stage = "setup"
            st.rerun()
        start_round_timer(st.session_state.record)
        st.session_state.stage = "answering"
        st.session_state.error = None
        st.session_state.success_msg = "训练已开始，第一题已生成"
        st.rerun()


elif st.session_state.stage in ("answering", "feedback"):
    rec = st.session_state.record
    q = st.session_state.current_question
    st.title(rec["scene"])
    done_rounds = len([t for t in rec["rounds"] if "answer" in t])
    required_rounds = interview.planned_round_count(
        rec, int(cfg["min_rounds"])
    )
    with st.container(border=True):
        st.caption(f"角色：{rec['role']} · 练习目标：{rec['goal']}")
        st.progress(
            min(1.0, done_rounds / required_rounds),
            text=f"训练进度 · 已完成 {done_rounds}/{required_rounds} 轮",
        )
        st.caption(
            "当前未保存训练只保留在本次页面会话；刷新会丢失，"
            "完成计划轮数后可“结束并保存”，中途可先“退出训练”再选择保存或不保存。"
        )
        if rec.get("background"):
            st.caption(f"背景：{rec['background']}")
        if rec.get("presentation"):
            st.caption(
                f"项目 PPT：{rec['presentation'].get('slide_count', 0)} 页 · "
                f"{rec['presentation'].get('filename', '')}"
            )
            for warning in rec["presentation"].get("warnings", [])[:3]:
                st.caption(f"文件提示：{warning}")
        if rec.get("job_title"):
            st.caption(
                f"目标岗位：{rec['job_title']} · 经验阶段：{rec.get('experience_level') or '未指定'}"
            )
        if st.session_state.stage == "answering":
            if st.button(
                "退出训练",
                key="btn_exit_save_answering",
                help="退出后选择保存或不保存；当前尚未提交的题目不会算作一轮。",
            ):
                request_exit_training()
    if rec.get("job_competencies"):
        with st.expander("岗位能力地图 · 查看本次覆盖情况"):
            render_job_competency_map(interview.build_summary(rec)["job_coverage"])
    if st.session_state.error:
        st.error(st.session_state.error)
    if st.session_state.success_msg:
        st.success(st.session_state.success_msg)
    timer_state = None
    if st.session_state.stage == "answering":
        timer_state = ensure_round_timer(rec)
        render_round_timer()
    completed_turns = [
        turn for turn in rec.get("rounds", []) if "answer" in turn
    ]
    if completed_turns:
        with st.expander(
            f"已完成回答（{len(completed_turns)} 轮）· 查看进度",
            expanded=False,
        ):
            for index, turn in enumerate(completed_turns, 1):
                st.markdown(f"**第 {index} 轮**")
                st.caption(f"问题：{turn.get('question', '')}")
                st.markdown("**你的回答**")
                st.write(turn.get("answer", ""))

    round_label = done_rounds if st.session_state.stage == "feedback" else done_rounds + 1
    phase_label = "本轮反馈" if st.session_state.stage == "feedback" else "面试官提问"
    with st.container(border=True):
        st.markdown(f"#### 第 {round_label} 轮 · {phase_label}")
        st.markdown(f"### {q['question']}")
        basis_notes: list[tuple[str, str]] = []
        if q.get("fallback_used"):
            st.info(q.get("fallback_reason") or "本题已改用程序生成的安全追问。")
            if not q.get("requirement_quote") and not q.get("slide_number"):
                basis_notes.append(("程序说明", "本题由程序兜底承接，不是模型生成的岗位依据。"))
        if q.get("competency_name"):
            st.markdown(f"**本题考察能力：{q['competency_name']}**")
            basis_notes.append(("对应招聘要求", q.get("requirement_quote", "")))
        if rec.get("job_description"):
            if q.get("check", {}).get("requirement_quote_ok") is True:
                basis_notes.append(("岗位依据（已核验）", q.get("requirement_quote", "")))
            elif interviewer.provider == "mock":
                st.info("当前为样例模式，题目固定，未根据 JD 定制。")
            elif q.get("check", {}).get("requirement_quote_ok") is None:
                basis_notes.append(("岗位依据", "未找到可核验的 JD 原文依据；这道题按通用岗位问题参考。"))
            else:
                st.warning("这道问题给出的 JD 原文依据未通过核验，请先按通用练习题参考。")
        elif rec.get("job_title"):
            basis_notes.append((
                "岗位说明",
                "样例模式使用固定问题；没有提供 JD，无法验证岗位针对性。"
                if interviewer.provider == "mock"
                else "按岗位名称生成通用练习问题；没有提供 JD，不代表特定公司的面试题。",
            ))
        if q.get("followup_quote"):
            ok = q.get("check", {}).get("followup_quote_ok")
            mark = "已核验" if ok else "待核验"
            basis_notes.append(("追问承接上文", f"{q['followup_quote']}（{mark}）"))
        slide_checks = q.get("check", {}) or {}
        if (
            q.get("slide_number")
            and slide_checks.get("slide_number_valid") is True
            and slide_checks.get("presentation_quote_ok") is True
        ):
            focus = q.get("focus_dimension") or "核心主张"
            basis_notes.append((
                "问题依据",
                f"PPT 第 {q['slide_number']} 页 · 关注方向：{focus}",
            ))
            basis_notes.append((
                "该页原句（已核验）",
                q.get("presentation_quote", ""),
            ))
        elif q.get("slide_number"):
            st.warning("这道题的 PPT 页码或原句未通过核验，不能当作项目事实。")
        elif q.get("focus_dimension"):
            basis_notes.append(("本题关注方向", q["focus_dimension"]))
        if basis_notes:
            with st.expander("查看本题依据与承接说明", expanded=False):
                for label, detail in basis_notes:
                    st.caption(f"{label}：{detail}")

    if st.session_state.stage == "answering":
        limits = rec.get("time_limits") or {}
        timer_state = timing.advance_state(
            st.session_state.get("round_timer"), limits, time.time()
        )
        st.session_state.round_timer = timer_state
        timer_expired = bool(limits.get("enabled") and timer_state.get("phase") == "expired")
        waiting_to_answer = bool(limits.get("enabled") and timer_state.get("phase") == "thinking")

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
                st.caption(
                    "照片仅用于当前会话内存分析，应用不将其保存为文件、训练记录或 Supabase；"
                    "程序只聚合行为占比。请不要拍摄证件等敏感内容；"
                    "不启用摄像头也可以正常完成文字训练。"
                )
                photo_key = f"face_shot_{st.session_state.face_live_epoch}"
                photo = st.camera_input("拍一张参考照", key=photo_key)
                if photo is not None:
                    res = face_tracker.analyze_frame(photo.getvalue())
                    res["engine"] = res.get("engine") or "unknown"
                    st.session_state.face_last_result = res
                    if res.get("face_detected") and res.get("preflight_ok") is not False:
                        st.session_state.face_shots.append(res)
                        st.markdown(f"本张：{_frame_desc(res)}")
                    st.caption(face_tracker.preflight_message(res))
                shots = st.session_state.get("face_shots") or []
                if shots:
                    stats = face_tracker.summarize(shots)
                    st.markdown(f"**已拍 {len(shots)} 张有效参考**")
                    st.caption(
                        f"看镜头 {_pct(stats.get('looking_ratio'))} · "
                        f"低头 {_pct(stats.get('head_down_ratio'))} · "
                        f"侧脸 {_pct(stats.get('side_ratio'))}"
                    )
                if photo is not None or shots:
                    if st.button("清除并重新拍摄", key="clear_face_shots"):
                        clear_face_reference()
                        st.rerun()

        if waiting_to_answer:
            st.caption("当前是思考时间。倒计时结束后会自动显示文字和录音输入。")
        else:
            round_no = len(rec["rounds"])
            mode = st.radio(
                "回答方式（本题内可随时切换）",
                ["文字回答", "口头回答"],
                horizontal=True,
                key=f"answer_mode_{round_no}",
                disabled=timer_expired,
            )
            draft_key = f"answer_draft_{round_no}"
            voice_payload = None

            if mode == "口头回答":
                st.markdown("**口头回答**：录音后自动转写，转写会进入下方回答框，可继续修改。")
                configured_model = str(cfg.get("asr_model", "base"))
                profile_labels = list(ASR_PROFILES)
                default_profile = (
                    profile_labels[0]
                    if configured_model == "tiny"
                    else profile_labels[2]
                    if configured_model == "small"
                    else profile_labels[1]
                )
                profile_label = st.selectbox(
                    "语音识别模式",
                    profile_labels,
                    index=profile_labels.index(default_profile),
                    key=f"asr_profile_{round_no}",
                    disabled=timer_expired,
                    help="更快模式启动快但准确率略低；最准模式首次需要下载更大的本地模型。",
                )
                asr_model, asr_beam = ASR_PROFILES[profile_label]
                audio = st.audio_input(
                    "录音",
                    key=f"voice_recorder_{round_no}",
                    disabled=timer_expired,
                )
                if audio is not None:
                    data = audio.getvalue()
                    sig = hashlib.md5(data).hexdigest()
                    if st.session_state.get("voice_audio_id") != sig:
                        with st.spinner("正在转写并分析节奏…"):
                            asr_res = asr.transcribe(
                                data,
                                model_name=asr_model,
                                beam_size=asr_beam,
                            )
                            rhythm = voice.analyze_recorded_audio(
                                data, reference_text=asr_res.get("text", "")
                            )
                        st.session_state.voice_asr = asr_res
                        st.session_state.voice_rhythm = rhythm
                        st.session_state.voice_transcript = asr_res.get("text", "")
                        st.session_state.voice_audio_id = sig
                        st.session_state.voice_audio = (data, getattr(audio, "type", None))
                        st.session_state[draft_key] = asr_res.get("text", "")
                    if st.session_state.get("voice_audio"):
                        blob, mime = st.session_state.voice_audio
                        st.audio(blob, format=mime) if mime else st.audio(blob)
                    a = st.session_state.get("voice_asr") or {}
                    if a.get("engine") == "none":
                        st.info("未安装语音识别，可在下方手动输入；停顿和语速仍按录音计算。")
                    elif a.get("error"):
                        st.warning("本次语音识别没有成功。请重新录音，或直接在下方输入文字。")
                    r = st.session_state.get("voice_rhythm") or {}
                    if r and "error" not in r:
                        breakdown = "、".join(
                            f"{word} {count} 次"
                            for word, count in (r.get("filler_breakdown") or {}).items()
                        )
                        st.caption(
                            f"时长 {r.get('duration_seconds', 0)}s · 有效说话 {r.get('speech_seconds', 0)}s · "
                            f"停顿 {r.get('pause_count', 0)} 次 · 最长 {r.get('longest_pause_seconds', 0)}s"
                        )
                        if breakdown:
                            st.caption(f"口头禅拆分：{breakdown}")
                        if r.get("hint"):
                            st.info(f"节奏建议：{r['hint']}")
                    elif r.get("error"):
                        st.caption("暂未生成语音节奏数据，不影响在下方继续输入文字。")
                    if a.get("confidence") is not None:
                        st.caption(f"转写置信度参考：{a['confidence']}（受咬字、口音和环境影响的估计值）")
                    voice_payload = {
                        "asr_engine": a.get("engine"),
                        "asr_confidence": a.get("confidence"),
                        "rhythm": r,
                    }

            with st.container(border=True):
                st.markdown("#### 轮到你回答")
                answer = st.text_area(
                    "转写结果（可编辑）" if mode == "口头回答" else "你的回答",
                    height="content" if mode == "口头回答" else 150,
                    key=draft_key,
                    disabled=timer_expired,
                    placeholder=(
                        "录音转写会出现在这里，也可以手动输入。"
                        if mode == "口头回答"
                        else "先给结论，再用具体行动、依据或结果展开。"
                    ),
                )
                if timer_expired:
                    submit_label = "确认提交到时前的内容" if answer.strip() else "记录本题未作答"
                else:
                    submit_label = "提交回答"
                submitted_answer = st.button(
                    submit_label,
                    type="primary",
                    use_container_width=True,
                )
            if submitted_answer:
                if not answer.strip() and not timer_expired:
                    st.session_state.error = "回答不能为空，请先输入内容"
                    st.rerun()
                try:
                    if answer.strip():
                        with st.spinner("正在生成反馈…"):
                            st.session_state.current_turn = interview.generate_feedback(
                                interviewer, rec, q["question"], answer, q
                            )
                    else:
                        st.session_state.current_turn = interview.timeout_turn(q)
                    st.session_state.current_turn["answer_mode"] = mode
                    st.session_state.current_turn["timing"] = timing.finish_state(
                        timer_state, limits, time.time(), answer
                    )
                    if mode == "口头回答" and voice_payload is not None:
                        st.session_state.current_turn["voice_input"] = {
                            "transcript": answer,
                            **voice_payload,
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
        turn = st.session_state.current_turn
        st.markdown("### 结构化反馈")
        st.caption("不生成综合分数；未通过原文及具体性核验的判断不会展示。")
        if turn.get("timing"):
            tm = turn["timing"]
            st.caption(
                f"本题用时：思考 {tm.get('thinking_seconds', 0):.1f} 秒 · "
                f"回答 {tm.get('answer_seconds', 0):.1f} 秒"
                + (" · 回答超时" if tm.get("timed_out") else "")
            )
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
                    if res.get("filler_breakdown"):
                        st.caption(
                            "口头禅拆分："
                            + "、".join(
                                f"{word} {count} 次"
                                for word, count in res["filler_breakdown"].items()
                            )
                        )
                    if res.get("hint"):
                        st.info("节奏建议：" + res["hint"])
                    turn["voice_check"] = {k: v for k, v in res.items() if k != "error"}

        verified_for_retake = verified_feedback_comments(turn)
        improvement_comment = next(
            (
                verified_for_retake[key]
                for key in ("切题", "理由", "表达")
                if isinstance(verified_for_retake.get(key), dict)
                and verified_for_retake[key].get("kind") == "improvement"
                and str(verified_for_retake[key].get("text", "")).strip()
            ),
            None,
        )
        focus = interview.practice_focus(turn, improvement_comment)
        current_round_index = len(rec["rounds"]) - 1
        with st.container(border=True):
            st.markdown("### 重答此题 · 只改一件事")
            st.caption("程序根据缺失成分和已核验建议确定一个练习重点；原回答和每次重答都会保留。")
            render_practice_focus(focus)
            if focus.get("starter") and st.button(
                "把示范句式填进重答框",
                key=f"fill_reanswer_focus_{current_round_index}",
                help="填入的是带省略号的示范句式，请替换成你的真实经历；没有的内容不要编造。",
            ):
                st.session_state["reanswer_input"] = focus["starter"]
                st.rerun()
            with st.form("reanswer_form"):
                new_answer = st.text_area(
                    "再答一遍",
                    height=140,
                    key="reanswer_input",
                    placeholder="只改上面这一件事；用真实经历补充，没有的内容不要编造。",
                )
                do_reanswer = st.form_submit_button(
                    "提交重答", type="primary", use_container_width=True
                )
        if do_reanswer and new_answer.strip():
            try:
                with st.spinner("正在核对重答反馈…"):
                    interview.add_reanswer(
                        rec,
                        len(rec["rounds"]) - 1,
                        new_answer,
                        interviewer,
                        practice_target=focus["target"],
                        focus=focus,
                    )
            except LLMError as exc:
                st.session_state.error = f"重答反馈生成失败：{exc}（原记录已保留，可重试）"
            st.rerun()
        reanswers = turn.get("reanswers") or ([turn["reanswer"]] if turn.get("reanswer") else [])
        if reanswers:
            latest_reanswer = reanswers[-1]
            st.markdown("#### 最近一次重答结果")
            render_component_changes(
                interview.component_changes(
                    turn.get("components", {}),
                    latest_reanswer.get("components", {}),
                )
            )
            latest_target = latest_reanswer.get("feedback", {}).get(
                "practice_target_result"
            )
            if isinstance(latest_target, dict):
                render_practice_target_result(
                    latest_reanswer.get("practice_target", ""),
                    latest_target,
                    latest_reanswer.get("checks", {}),
                )
            st.markdown("**第一次回答原文**")
            st.write(turn.get("answer", ""))
            st.caption("第一次回答的成分")
            component_table(turn["components"])
            for attempt, rea in enumerate(reanswers, 1):
                with st.expander(f"第 {attempt} 次重答", expanded=attempt == len(reanswers)):
                    if rea.get("practice_target"):
                        st.caption(f"练习目标：{rea['practice_target']}")
                    st.markdown(f"**重答内容**：{rea.get('reanswer', '')}")
                    component_table(rea.get("components", {}))
                    if rea.get("feedback"):
                        render_feedback(
                            {
                                "answer": rea.get("reanswer", ""),
                                "feedback": rea["feedback"],
                                "checks": rea.get("checks", {}),
                                "issues": rea.get("issues", []),
                                "retries": rea.get("retries", 0),
                                "answer_sufficient": rea.get("answer_sufficient"),
                            },
                            show_practice_target=False,
                        )

        done_rounds = len([t for t in rec["rounds"] if "answer" in t])
        planned_reached = done_rounds >= required_rounds
        if planned_reached:
            st.info(
                f"已达到计划轮数（{done_rounds}/{required_rounds}）。"
                "本轮仍可查看反馈或重答，但不会继续生成下一题；"
                "请点击“结束并保存”。"
            )
        c1, c2 = st.columns(2)
        with c1:
            if not planned_reached and st.button("下一题"):
                try:
                    with st.spinner("正在生成下一题…"):
                        st.session_state.current_question = interview.generate_next_question(interviewer, rec)
                except LLMError as exc:
                    st.session_state.error = f"生成下一题失败：{exc}"
                    st.rerun()
                start_round_timer(rec)
                st.session_state.stage = "answering"
                st.session_state.success_msg = "下一题已准备好"
                for _k in ("voice_asr", "voice_rhythm", "voice_transcript", "voice_audio_id", "voice_audio"):
                    st.session_state[_k] = None
                clear_face_reference()
                st.rerun()
        with c2:
            if planned_reached:
                if st.button(
                    "结束并保存",
                    key="btn_finish_or_exit_save",
                    help="保存全部计划轮次。",
                ):
                    save_training_progress(ended_early=False)
            elif st.button(
                "退出训练",
                key="btn_exit_save_feedback",
                help="退出后选择保存或不保存已经完成的轮次。",
            ):
                request_exit_training()


elif st.session_state.stage == "exit_confirm":
    rec = st.session_state.get("record") or {}
    completed = len([turn for turn in rec.get("rounds", []) if "answer" in turn])
    planned = interview.planned_round_count(rec, int(cfg["min_rounds"]))
    st.title("退出本次训练？")
    st.caption("退出后可以选择保存已有进度或直接返回开始页。")
    if st.session_state.get("error"):
        st.error(st.session_state["error"])
    if completed:
        st.info(
            f"已完成 {completed}/{planned} 轮。保存后可在侧栏“历史记录”中继续此训练；"
            "当前尚未提交的作答不会计入。"
        )
    else:
        st.warning("尚未完成任何回答，目前没有可保存的训练进度。")
    save_col, discard_col, continue_col = st.columns(3)
    with save_col:
        if st.button(
            "保存并退出",
            type="primary",
            use_container_width=True,
            disabled=completed == 0,
        ):
            save_training_progress(ended_early=completed < planned)
    with discard_col:
        if st.button(
            "不保存退出",
            use_container_width=True,
        ):
            reset()
            st.rerun()
    with continue_col:
        if st.button(
            "继续训练",
            use_container_width=True,
        ):
            return_stage = st.session_state.get("exit_return_stage")
            st.session_state.stage = (
                return_stage
                if return_stage in ("answering", "feedback")
                else "answering"
            )
            st.session_state.error = None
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
    if rec.get("ended_early"):
        planned = interview.planned_round_count(rec, int(cfg["min_rounds"]))
        st.info(
            f"提前结束：已完成 {len(rec.get('rounds', []))}/{planned} 轮。"
            "已经保存，可在侧栏“历史记录”中继续此训练。"
        )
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
    review_planned = interview.planned_round_count(rec, int(cfg["min_rounds"]))
    review_completed = len(
        [turn for turn in rec.get("rounds", []) if "answer" in turn]
    )
    review_plan_complete = review_completed >= review_planned
    if st.session_state.error:
        st.error(st.session_state.error)
    for i, t in enumerate(rec["rounds"], 1):
        st.markdown(f"### 第 {i} 轮")
        st.markdown(f"**问题**：{t.get('question', '')}")
        st.markdown("**第一次回答原文**")
        st.write(t.get("answer", ""))
        render_feedback(t)
        component_table(t.get("components", {}))
        reanswers = t.get("reanswers") or ([t["reanswer"]] if t.get("reanswer") else [])
        for attempt, rea in enumerate(reanswers, 1):
            st.markdown(f"**第 {attempt} 次重答**")
            if rea.get("practice_target"):
                st.caption(f"练习目标：{rea['practice_target']}")
            st.markdown(f"**重答**：{rea.get('reanswer', '')}")
            render_component_changes(
                interview.component_changes(
                    t.get("components", {}),
                    rea.get("components", {}),
                )
            )
            target_result = rea.get("feedback", {}).get("practice_target_result")
            if isinstance(target_result, dict):
                render_practice_target_result(
                    rea.get("practice_target", ""),
                    target_result,
                    rea.get("checks", {}),
                )
            if rea.get("feedback"):
                render_feedback(
                    {
                        "answer": rea.get("reanswer", ""),
                        "feedback": rea["feedback"],
                        "checks": rea.get("checks", {}),
                        "issues": rea.get("issues", []),
                        "retries": rea.get("retries", 0),
                        "answer_sufficient": rea.get("answer_sufficient"),
                    },
                    show_practice_target=False,
                )
            component_table(rea.get("components", {}))
    render_summary(rec)
    c1, c2 = st.columns(2)
    with c1:
        if st.button("返回开始页"):
            reset()
            st.rerun()
    with c2:
        if st.button("继续此训练", disabled=review_plan_complete):
            try:
                with st.spinner("正在准备下一题…"):
                    if (
                        rec.get("job_description")
                        and not rec.get("job_competencies")
                        and interviewer.provider != "mock"
                    ):
                        interview.extract_job_competencies(interviewer, rec)
                    st.session_state.current_question = interview.generate_next_question(interviewer, rec)
                start_round_timer(rec)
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
        if review_plan_complete:
            st.caption(
                f"本记录已完成计划 {review_planned} 轮，不能继续追加题目；"
                "如需再练，请返回开始页新建训练。"
            )
