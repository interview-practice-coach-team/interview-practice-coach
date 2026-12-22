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
from core.llm import LLMError, build_interviewer
from core import scenes

st.set_page_config(page_title="面试陪练官", layout="wide")

ROOT = Path(__file__).resolve().parent
# 锚定项目根读取配置，避免从其他目录启动时静默退回默认值（密钥/访问码会丢失）
CONFIG_PATH = Path(os.environ.get("INTERVIEW_COACH_CONFIG") or (ROOT / "config.ini"))
cfg = load_config(CONFIG_PATH)
# 数据目录锚定到项目根目录，避免随启动目录漂移。
DATA_DIR = (ROOT / cfg["data_dir"]).resolve() if not Path(cfg["data_dir"]).is_absolute() else Path(cfg["data_dir"]).resolve()
CLOUD_ENABLED = repository.cloud_configured(cfg)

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
    st.caption("登录后，训练记录会保存到你的个人账号，其他用户无法查看。")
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
        return f"真实调用 · {cfg.get('model', '')}"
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
    # 用 Markdown 表格而不是 st.table：st.table/st.dataframe 依赖 pyarrow
    # 原生库，在部分 Windows 环境会被应用控制策略拦截，导致崩溃。
    lines = ["| 成分 | 有无 | 判定 | 证据 |", "|---|---|---|---|"]
    for name, info in components.items():
        mark = "有" if info["present"] else "缺"
        by = "程序" if info["by"] == "program" else "AI 标注"
        ev = "、".join(info["evidence"]) or "—"
        lines.append(f"| {name} | {mark} | {by} | {ev} |")
    st.markdown("\n".join(lines))


def render_feedback(turn: dict):
    """按优点与改进点分组展示带原文引用的结构化反馈。"""
    comments = turn.get("feedback", {}).get("comments", {})
    answer = turn.get("answer", "")
    quotes = [c.get("quote", "") for c in comments.values() if isinstance(c, dict)]
    if answer and any(q for q in quotes if q):
        with st.container(border=True):
            st.caption("可核验证据")
            st.markdown("**回答原文（可核验证据）** · 高亮部分是程序确认存在过的原句")
            st.markdown(highlight_answer(answer, quotes), unsafe_allow_html=True)
    qcomment = comments.get("切题") if isinstance(comments.get("切题"), dict) else {}
    qtext = qcomment.get("text", "") if qcomment else ""
    if any(k in qtext for k in ("偏离", "跑题", "没有回应", "未回应", "答非所问", "偏题")):
        st.warning("疑似偏离主题：请紧扣问题重新组织回答")
    checks = turn.get("checks", {})
    groups = (
        ("做得好的地方", "strength"),
        ("可以加强的地方", "improvement"),
        ("未分类的反馈", None),
    )
    for title, kind in groups:
        selected = []
        for key in ("切题", "理由", "表达"):
            comment = comments.get(key)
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
        if not selected:
            continue
        with st.container(border=True):
            st.markdown(f"**AI 判断 · {title}**")
            for key, c in selected:
                qok = checks.get(f"{key}_quote_ok")
                vague = checks.get(f"{key}_vague")
                kind_valid = checks.get(f"{key}_kind_valid")
                status = "引用核验通过" if qok is True else "引用核验失败" if qok is False else "引用核验未记录"
                st.markdown(f"**{key}** · {status}")
                st.write(c.get("text", ""))
                if c.get("quote"):
                    st.markdown(f"> 引用的原话：**{c.get('quote')}**")
                if vague:
                    st.warning("该条为空泛表扬，已被程序拦下要求重写")
                if kind_valid is False:
                    st.warning("反馈类型未通过核验，请结合原文谨慎参考")
    if turn.get("issues"):
        st.warning("仍有反馈核验项未通过：" + "；".join(turn["issues"]))
    if turn.get("feedback", {}).get("suggestion"):
        with st.container(border=True):
            st.caption("下一步行动")
            st.markdown("**修改建议**：" + turn["feedback"]["suggestion"])
    job_alignment = turn.get("feedback", {}).get("job_alignment")
    if isinstance(job_alignment, dict):
        st.markdown(f"**岗位要求对照：{job_alignment.get('status', '无法判断')}**")
        requirement_ok = checks.get("job_requirement_quote_ok")
        answer_ok = checks.get("job_answer_quote_ok")
        if requirement_ok:
            st.markdown(f"> 招聘要求原文：**{job_alignment.get('requirement_quote', '')}**")
        else:
            st.caption("招聘要求引用未通过核验，请谨慎参考这条岗位对照。")
        if job_alignment.get("answer_quote") and answer_ok:
            st.markdown(f"> 回答中的依据：**{job_alignment['answer_quote']}**")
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


def render_job_competency_map(items: list[dict]):
    for item in items:
        label = item.get("name") or item["requirement"]
        st.markdown(f"- **{item['status']} · {label}**：{item['requirement']}")
        if item.get("answer_quote"):
            st.caption(f"第 {item['round']} 轮回答依据：{item['answer_quote']}")
        if item.get("note"):
            st.caption(item["note"])


def render_summary(rec: dict):
    summary = interview.build_summary(rec)
    st.markdown("### 本次训练总结")
    st.caption("总结按每轮首次回答统计；重答用于单题前后对比，避免重复计数。")
    if summary["top_missing"]:
        st.markdown("**反复缺失的成分**：" + "、".join(f"{n}（{c} 次）" for n, c in summary["top_missing"]))
    if summary["job_coverage"]:
        st.markdown("**岗位能力地图**")
        render_job_competency_map(summary["job_coverage"])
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
        st.markdown(f"**第 {it['round']} 轮**：{it['question'][:40]}")
        if it["suggestion"]:
            st.markdown("建议：" + it["suggestion"])
        if it["missing"]:
            st.caption("缺失成分：" + "、".join(it["missing"]))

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
    st.caption("同一套核验引擎，按面试类型切换教练配置：开场题、追问方式、反馈侧重和语气。")
    with st.form("setup_form"):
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
                "提供 JD 后，真实 AI 会先提炼岗位能力地图，每道题对应一项已核验的 JD 要求，"
                "并根据回答证据更新覆盖情况。岗位资料会发送给模型服务，请勿粘贴联系方式等敏感信息。"
            )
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
    st.caption(f"角色：{rec['role']} · 目标：{rec['goal']}")
    st.progress(
        min(1.0, done_rounds / required_rounds),
        text=f"训练进度：已完成 {done_rounds}/{required_rounds} 轮",
    )
    if rec.get("background"):
        st.caption(f"背景：{rec['background']}")
    if rec.get("job_title"):
        st.caption(
            f"目标岗位：{rec['job_title']} · 经验阶段：{rec.get('experience_level') or '未指定'}"
        )
    if rec.get("job_competencies"):
        with st.expander("岗位能力地图（练习进度）"):
            render_job_competency_map(interview.build_summary(rec)["job_coverage"])
    if st.session_state.error:
        st.error(st.session_state.error)
    if st.session_state.success_msg:
        st.success(st.session_state.success_msg)

    st.markdown("### 面试官提问")
    st.markdown(f"**{q['question']}**")
    if q.get("fallback_used"):
        st.info("模型给出的追问引用未通过核验，本题已由程序使用上一轮已核验原话生成安全追问。")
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
                if st.button("提交这段回答", type="primary", use_container_width=True):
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
            answer = st.text_area("你的回答", height=120, key="answer_input")
            if st.button("提交回答", type="primary", use_container_width=True):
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
        st.caption("不生成综合分数；每条反馈都对应回答原文，并区分做得好与可加强之处。")
        render_feedback(turn)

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

        st.markdown("### 重答此题（前后对比）")
        improvement_targets = [
            comment.get("text", "").strip()
            for comment in turn.get("feedback", {}).get("comments", {}).values()
            if isinstance(comment, dict)
            and comment.get("kind") == "improvement"
            and comment.get("text", "").strip()
        ][:2]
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
            new_answer = st.text_area("再答一遍", height=100, key="reanswer_input")
            do_reanswer = st.form_submit_button("提交重答", type="primary", use_container_width=True)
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
                        })

        done_rounds = len([t for t in rec["rounds"] if "answer" in t])
        c1, c2 = st.columns(2)
        with c1:
            if st.button("下一题", type="primary", use_container_width=True):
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
            if st.button(
                "结束并保存",
                disabled=done_rounds < int(rec.get("min_rounds", cfg["min_rounds"])),
                use_container_width=True,
            ):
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
        st.markdown(
            f"**训练 {analysis['total_sessions']} 次** · "
            f"共 {analysis['total_rounds']} 轮 · 最近最多统计 {analysis['window_size']} 次"
        )
        if analysis["total_sessions"] < 2:
            st.info("当前只有一次训练。再完成一次后，可以比较每次训练的变化。")
        st.markdown("### 四项表达成分出现率")
        for offset in (0, 2):
            cols = st.columns(2)
            for col, name in zip(cols, trends.COMPONENT_NAMES[offset:offset + 2]):
                info = analysis["components"][name]
                with col:
                    with st.container(border=True):
                        st.markdown(f"**{name}**")
                        if info["rate"] is None:
                            st.caption("暂无可统计的判定数据")
                        else:
                            st.markdown(f"### {info['rate']:.1f}%")
                            st.progress(int(round(info["rate"])))
                            st.caption(
                                f"出现 {info['present']} 次 · 缺失 {info['missing']} 次"
                            )
        if analysis["repeated_missing"]:
            st.markdown("### 反复缺失的表达成分")
            for item in analysis["repeated_missing"][:4]:
                st.markdown(
                    f"- **{item['name']}**：缺失 {item['missing_rounds']} 轮"
                    + (
                        f"（{item['missing_rate']:.1f}%）"
                        if item["missing_rate"] is not None
                        else ""
                    )
                )
        else:
            st.success("当前统计范围内，四项成分没有出现反复缺失。")
        st.markdown("### 各次训练的出现率")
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
