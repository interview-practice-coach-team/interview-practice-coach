# Presentation Defense, Timing, and Coaching Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 交付 PPT 驱动的项目答辩、场景化题目调度、限时与逐轮输入切换，以及摄像头/语音反馈增强。

**Architecture:** 文档解析、题库、计时、语音/摄像头分别放在独立核心模块；`core/interview.py` 统一校验模型问题并执行确定性兜底；`app.py` 只负责上传、状态展示和交互。

**Tech Stack:** Python 3.10+、Streamlit、`python-pptx`、`python-docx`、RapidOCR（可选加载）、现有 faster-whisper/OpenCV/MediaPipe。

**Spec:** `docs/superpowers/specs/2026-12-24-presentation-defense-timing-design.md`

## Global Constraints

- 所有生产代码先写失败测试，再最小实现。
- 原始 PPT、图片、录音和录屏不写入训练记录或数据库。
- 模型返回页码/原句不通过核验时不能展示为已核验依据。
- 同一关注点最多两个问题；回答充分后不得继续钻同一活动。
- 不用“紧张、自信、颜值、台风”等不可靠判断。
- 现有学生组织体验不能被项目答辩逻辑破坏。

## Review Focus

- 旧训练记录没有 `time_limits`、`presentation` 时必须继续可读。
- 上传含图片但 OCR 依赖缺失时，正文仍能解析并明确提示图片未识别。
- 计时从思考切到回答、再切文字/口头时不能重置或丢草稿。
- 第一张摄像头照片无人脸时必须出现可重拍入口。
- 题库/PPT 调度在模型坏输出、重复题或空回答时仍能继续。

### Task 1: PPT 解析与页码证据

**Files:** Create `core/presentation.py`, `tests/test_presentation.py`

**Interfaces:** `parse_presentation(filename, data, enable_ocr=True, ocr_engine=None) -> dict`; `parse_script(filename, data) -> str`; `presentation_candidates(record, presentation) -> list[dict]`; `safe_presentation_question(history, target) -> tuple[str, str]`

- [ ] 写失败测试：用 `python-pptx` 构造两页 PPT，验证页码、标题、正文、表格和原生图表数值。
- [ ] 写失败测试：OCR 注入假引擎，验证图片文字进入 `searchable_text`，且原图字节不进入结果。
- [ ] 写失败测试：已问两次的 `(slide_number, focus_dimension)` 不再成为优先候选；安全兜底题使用真实页原文。
- [ ] 实现解析器、页面优先级、关注方向与候选过滤。
- [ ] 运行 `python tests/test_presentation.py`。

### Task 2: 学生组织题库与场景语气

**Files:** Create `core/question_bank.py`, `tests/test_question_bank.py`; modify `core/scenes.py`

**Interfaces:** `select_student_org_target(record) -> dict`; `safe_bank_question(target) -> tuple[str, str]`; scene 增加 `role_prompt`、`blessings`、`question_policy`

- [ ] 写失败测试：题库包含常见、部门/组织特定、假设情境；同一主题不会连续超过两次。
- [ ] 写失败测试：项目答辩角色提示明确是高校答辩老师，学生组织是学长学姐式招新面试官。
- [ ] 实现至少 24 条学生组织问题及确定性选题。
- [ ] 场景祝福语按 session_id 稳定选择，不调用模型。

### Task 3: 计时与输入方式状态

**Files:** Create `core/timing.py`, `tests/test_timing.py`

**Interfaces:** `normalize_limits(enabled, thinking_seconds, answer_seconds) -> dict`; `new_state(limits, now) -> dict`; `advance_state(state, limits, now) -> dict`; `finish_state(state, now, answer="") -> dict`; `summarize(rounds, limits) -> dict`

- [ ] 写失败测试：思考超时自动进入回答；回答超时进入 expired；提前开始不重置回答上限。
- [ ] 写失败测试：总结返回平均思考/回答、超时数和未作答数；旧记录无 timing 不崩溃。
- [ ] 实现纯函数状态机，不依赖 Streamlit。

### Task 4: 语音与摄像头可用性增强

**Files:** Modify `core/asr.py`, `core/voice.py`, `core/face_tracker.py`, `core/live_face.py`, `tests/test_voice.py`, `tests/test_face_tracker.py`

**Interfaces:** `transcribe(..., beam_size=3)`; voice 结果增加 `filler_breakdown`、`filler_rate_per_minute`、`first_speech_delay_seconds`、`speech_ratio`、`hint`；face 结果增加 `brightness`、`preflight_ok`、`preflight_reason`，累加器增加 `away_events`、`longest_away_seconds`

- [ ] 写失败测试锁定新增客观字段，不测主观“台风”。
- [ ] 实现更快默认解码与更可行动语音反馈。
- [ ] 实现拍摄自检和连续偏离统计；微笑降为次要字段。

### Task 5: 训练调度整合

**Files:** Modify `core/interview.py`, `core/llm.py`, `tests/test_core.py`, `tests/test_round_budget.py`

**Interfaces:** `new_session(..., presentation=None, defense_script="", time_limits=None)`；下一问 JSON 增加可选 `slide_number`、`presentation_quote`、`focus_dimension`、`topic_id`；每轮保存 `timing`、`answer_mode`、`focus_id`

- [ ] 写失败测试：项目答辩问题必须绑定真实页码/原句；坏引用重试一次，再失败由安全页题兜底。
- [ ] 写失败测试：同一 PPT 关注点最多两问；充分回答后切到新页或新维度。
- [ ] 写失败测试：学生组织自我介绍最多两问，随后切题库中的其他主题。
- [ ] 实现模型提示、校验、兜底、总结祝福与用时汇总。

### Task 6: Streamlit 界面、依赖与文档

**Files:** Modify `app.py`, `assets/brand.css`, `requirements.txt`, `.github/workflows/ci.yml`, `README.md`, `docs/演示脚本.md`, `docs/项目报告.md`, `docs/数据契约说明.md`

**Interfaces:** 项目答辩上传 PPT/答辩稿；设思考/回答时间；每题切文字/口头；显示 PPT 页码、关注方向和倒计时；总结显示用时与祝福。

- [ ] AppTest 先失败：项目答辩无 PPT 不能开始；有 PPT 可进入并显示页码依据。
- [ ] AppTest 先失败：同一轮文字/口头切换保留草稿；到时后输入禁用但仍可提交。
- [ ] 修复首张坏照片无法重拍，始终提供清除重拍。
- [ ] 更新依赖、CI 与文档，运行全部离线测试、compileall、diff check。
