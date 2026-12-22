# 面试陪练官

![offline-ci](https://github.com/tippingpoint2026git/interview-practice-coach/actions/workflows/ci.yml/badge.svg)

一个能追溯反馈依据的 AI 面试训练应用。面向大一学生准备社团、班委与学生组织面试。

核心主张：AI 负责"说什么"，Python 负责"算不算数"。每轮回答（无论长短）都会交给面试官判断证据是否足够；证据不足时明确说明并暂不生成能力评语，不以字数阈值代替判断。反馈引用由程序校验，核验失败的评语会隐藏；不生成综合分数。

## 目录结构

```
app.py                  # Streamlit 入口
.streamlit/config.toml  # 服务器配置：监听 0.0.0.0，允许外部访问
启动-局域网.ps1          # 让同一网络的设备访问（双击/右键运行）
启动-公网隧道.ps1        # 生成公网 https 地址，任何网络可访问（答辩演示用）
core/
  config.py             # 读取 config.ini
  llm.py                # 真实调用（OpenAI 兼容）+ 离线样例模式
  interview.py          # 流程控制：核验、重试、状态流转
  scenes.py             # 面试场景配置：开场题/追问/反馈侧重/语气
  expression.py         # YuNet 人脸框检测；不可用时回退 Haar
  face_tracker.py       # MediaPipe Face Landmarker 仪态指标 + 多帧聚合
  live_face.py          # streamlit-webrtc 连续帧处理（只保存统计）
  assets/               # YuNet 与 MediaPipe 官方模型文件
  asr.py                # 语音转写（可选）：faster-whisper 本地识别 + 繁转简
  voice.py              # 语音节奏分析（可选）：停顿/语速/口头禅
  verification.py       # 引用核验、空泛拦截
  components.py         # 四项表达成分检测
  storage.py            # JSON 落盘、读回校验、损坏恢复
tests/
  test_core.py          # 核心逻辑自测（无界面）
  test_app.py           # 界面流程自测（Streamlit AppTest）
docs/
  数据契约说明.md        # JSON 契约、字段表、30 分钟学习清单（给组员看）
  云端部署.md            # Streamlit Community Cloud 部署步骤与限制
  岗位面试设计依据.md    # 公开的结构化面试依据及其适用范围
.streamlit/secrets.toml.example  # 云端配置示例（真实 secrets.toml 已被 .gitignore）
config.example.ini      # 配置模板（不含真实值）
samples/demo_record.json# 一次样例训练的落盘记录
```

## 安装与启动

1. 环境：Python 3.10+（开发用 3.12 验证）
2. 安装依赖：`pip install -r requirements.txt`
3. 配置：复制 `config.example.ini` 为 `config.ini`。
   - 只想先看流程：保持 `provider = mock`，全程离线可跑。
   - 想真实调用：改 `provider = openai_compat`，填 `api_key`、`api_base`、`model`。
   - 也可在页面侧栏「AI API 设置」选择 DeepSeek、OpenAI 或 Moonshot，填写密钥并测试连接；个人密钥仅保存在当前会话内存中。
4. 启动：`streamlit run app.py`
5. 自测：`python tests/test_core.py`

## 三人协作与答辩

仓库已经包含 GitHub Actions 离线测试、Issue/PR 模板、VS Code Live Share 推荐扩展和 Codespaces 配置。

- 三人实时共同编辑：使用 VS Code 的 Live Share 扩展。
- 日常代码合并：每人建立功能分支，通过 Pull Request 合并到 `main`。
- 分工与学习：计划上每人有一个主责模块；实操按 Issue 认领，三人共同掌握完整流程，采用“70% 主责深学 + 30% 系统通学”。
- 最终答辩：优先部署到 Streamlit Community Cloud，并准备本地 Mock 模式和公网隧道作为备用。

完整操作、文件归属、合并规则和答辩双保险见 **`docs/团队协作与答辩部署.md`**。

## 让组员/答辩评委访问（不在同一网络也能用）

先分清两种场景：

- **组员各自开发**：最省事的是每个人本地跑一份——拿到源码包，各自建 `config.ini` 填自己的密钥。互不依赖网络，也不消耗别人的 API 额度。
- **统一演示/联调**：由一台机器跑应用，其他人用浏览器访问。按下面两种方式选一种。

### 方式一：局域网直连（同宿舍 WiFi / 手机热点）

```powershell
powershell -ExecutionPolicy Bypass -File .\启动-局域网.ps1
```

脚本会放行防火墙端口并打印 `http://192.168.x.x:8501` 这类地址，同一网络的设备直接打开即可。

局限：**校园网普遍有 AP 隔离和跨网段限制**，不同设备之间经常连不通；而且 `http://` 地址属于非安全上下文，**浏览器会禁用摄像头和麦克风**，口头回答和仪态参考不可用，文字训练流程正常。

### 方式二：公网 HTTPS 隧道（推荐答辩演示用）

```powershell
powershell -ExecutionPolicy Bypass -File .\启动-公网隧道.ps1
```

脚本启动应用后，用 Cloudflare 临时隧道生成一个 `https://xxxx.trycloudflare.com` 地址，**任何网络都能打开，且支持摄像头/麦克风**。首次运行会自动下载 `cloudflared.exe` 到 `tools\`（约 50MB）。

注意：

- 地址每次启动都会变；关掉窗口服务即停止。这是演示工具，不适合当长期服务。
- **链接等于把应用公开到互联网**，任何人拿到链接都能消耗你的 API 额度。分享前务必在 `config.ini` 的 `[app]` 里设置 `access_code`，访问者需输入访问码；脚本检测到没设访问码时会要求你确认。
- 应用仍是本机运行、本机保存记录，密钥不会发送给访问者；但对方能看到历史记录列表，演示前建议清空 `data\`（或用一个干净的演示目录）。

> 如果学校网络封了 Cloudflare，可换 ngrok 等同类工具，或用校园网内的方式一；原理都是"本机跑应用 + 一条对外通道"。

### 方式三：部署到 Streamlit Community Cloud（长期固定网址，推荐）

前两种都是"本机运行、链接临时"。要一个**长期固定、任何网络都能打开**的网址，把仓库推到 GitHub 后部署到 Streamlit Community Cloud 即可，免费。

- 配置改由 **Streamlit Secrets** 提供（仓库里不放 `config.ini`），`core/config.py` 自动读取。
- 依赖已按平台适配：Linux 云端用 `opencv-python-headless`，MediaPipe 只在 Windows 装，云端仪态参考用 YuNet + Haar 回退。
- 语音可正常使用；云端建议在 Secrets 里设 `[asr] model = "tiny"`，冷启动更快。
- **限制**：未配置 `[supabase]` 时，云端文件系统仍是临时的，历史记录会在休眠/重启后清空。配置 Supabase 并把仓库迁移中的 RLS 策略执行到项目后，登录用户的记录可跨重启保存，与其他账号隔离。

完整步骤、Secrets 模板、验证清单与排错见 **`docs/云端部署.md`**。Secrets 示例在 `.streamlit/secrets.toml.example`。

## 两种模式

- 样例模式（mock）：不联网、确定性、可复现，用于演示流程与自测；界面明确标注"样例模式"。
- 真实调用：走 OpenAI 兼容的 `/chat/completions`，仅用 `requests`，无额外 SDK；每次调用记入调用证据，失败自动重试一次，再失败明确提示且不丢进度。

## 真实模型质量评测（开发者可选）

`evals/model_accuracy/` 使用 Promptfoo 调用应用本身的反馈与核验流程，检查回答引用是否可追溯、岗位要求引用是否一致，以及没有相关经历时模型是否能避免误判为已具备能力。评测输入是合成样例，不要替换成真实用户记录。

本评测不是 Streamlit 运行依赖，不会在公网应用里执行，也不会自动消耗模型额度。安装 Node.js 后，在本地准备好未提交的 `config.ini`（`provider = openai_compat`），再运行：

```powershell
npx --yes promptfoo@latest eval -c evals/model_accuracy/promptfooconfig.yaml
```

此命令会调用真实模型并产生 API 费用；无真实模型配置时，评测会明确失败，不会静默退回 mock。离线逻辑测试仍使用 `python tests/test_core.py` 和 `python tests/test_app.py`。

## 账号、云端保存与跨次趋势

- 配置 `[supabase]` 后，应用显示“用户名＋密码”注册/登录；用户名由程序映射为内部虚拟邮箱交给 Supabase Auth，用户不需要提供真实邮箱。训练记录保存到 PostgreSQL，不再依赖 Streamlit 临时文件系统。
- 训练记录表启用行级安全策略（RLS），`auth.uid()` 必须等于记录的 `user_id`，用户只能查看、保存或继续自己的训练。
- 没有 Supabase 配置时继续使用本地 JSON，方便离线 Mock、课堂演示和自动测试。
- 登录后侧边栏可打开“跨次训练趋势”，查看最近最多 10 次训练中四项表达成分的出现率与反复缺失项；不生成综合分数。
- 数据库迁移、Secrets 配置、两账号隔离与重启验收步骤见 `docs/Supabase部署与验收.md`。
- 三个人的原理讲解、现场演示和答辩问题见 `docs/三人讲解与答辩提纲.md`。

## 面试场景（同一套核验引擎，多类教练配置）

在开始页选择面试类型，每类场景是一份独立配置（见 `core/scenes.py`）：

- 学生组织面试（核心）：亲和、直接，侧重具体经历和责任心。
- 求职实习面试：正式，侧重 STAR 结构与可量化成果。
- 研究生复试/项目答辩：严谨，侧重逻辑、依据和诚实说明不确定处。

场景配置决定开场题、反馈侧重点和语气；追问结合回答缺口生成，并检查是否与历史问题重复。引用核验、空泛拦截、成分对比这套引擎对所有场景通用。想加新场景，在 `scenes.py` 里加一段配置即可，不改核验代码。

求职者可选填目标岗位、经验阶段和招聘描述（JD）。配置真实 AI 后，应用会先把 JD 归纳成最多 8 个可观察的岗位能力点，只保留能在 JD 中找到原文依据的条目；每道题绑定一个能力点，反馈对照该要求和回答原文，程序核验引用。总结列出已覆盖与未覆盖的能力点及下一步练习重点，不把它当作完整胜任力评估。未提供 JD 时只给岗位名称相关的通用练习题，不代表任何公司的内部题库；样例模式按简单规则生成通用问题，不会按岗位定制。公开设计依据及其适用限制见 **`docs/岗位面试设计依据.md`**。

提供 JD 时，训练会把已核验的题目依据传入本轮反馈，要求反馈评估同一项岗位要求；下一题参考上轮的回答证据、反馈建议和表达缺口，优先追问未充分体现的部分；结束总结只汇总本次实际覆盖的要求与下一步练习重点，不把它说成完整的岗位胜任力评估。具体字段和边界见 **`docs/数据契约说明.md`**。

## 摄像头仪态参考

作答时展开"仪态参考"，可选择拍照采样或连续摄像头采样。每轮反馈页显示采样帧数、人脸检测率及正脸/低头/侧脸/微笑等行为参考比例；实时帧只在内存中分析，不保存照片或视频，训练记录只包含聚合数值。

- 优先用 MediaPipe Face Landmarker Tasks 提取面部关键点；关键点几何计算仍是经验指标，不用于情绪或能力判断。
- MediaPipe 不可用时用 [OpenCV Zoo YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) 检测人脸框，并用 Haar 级联提供有限的微笑/眼睛可见参考（YuNet 模型 MIT 许可），模型随项目放在 `core/assets/`。
- 连续采样由 `streamlit-webrtc` 驱动，约每 0.3 秒分析一帧；摄像头需浏览器授权，跨网络部署时还依赖 WebRTC 网络连通性。
- 只做客观、可解释的行为指标，不做"紧张/自信"之类的情绪判断；阈值是经验值，报告里如实说明。
- MediaPipe Face Landmarker 使用 [MediaPipe](https://github.com/google-ai-edge/mediapipe) 官方模型（Apache-2.0）；不可用时，核心文字流程不受影响，仪态参考自动降级。

## 语音节奏参考（可选拓展）

答完一题后展开"🎤 语音节奏参考"，上传本题的 WAV 录音，本地算出总时长、有效说话时长、停顿次数、最长停顿；结合该题文本再算语速（字数/分钟）和口头禅（嗯/然后/那个）次数。

- 节奏分析本身纯标准库实现，无 ffmpeg 依赖，离线可用；只存数值、不存音频文件。
- 手动上传仅支持 16-bit PCM WAV；浏览器麦克风录音（webm/ogg）由口头回答流程经 faster-whisper/av 解码后直接分析节奏，无需手工转 WAV。

## 口头回答（语音输入，可选拓展）

在开始页把"回答方式"切换为"口头回答"，对着麦克风说，录音会自动转成文字，转写结果可修改后再提交，之后走同一套引用核验、成分对比流程；同时显示口语节奏。

- 语音识别用本地 faster-whisper（离线、无需额外密钥），模型默认缓存在 `D:\面试陪练官\models`，D 盘不可用时回退到项目内 `models/`。
- 转写统一为简体中文：识别时加简体提示词，再用 OpenCC 做繁转简兜底（依赖 `opencc-python-reimplemented`）。
- 口语节奏：总时长、有效说话时长、停顿次数、最长停顿、语速、口头禅（近似）、转写置信度参考。
- 咬字只给"转写置信度参考"，可能受咬字、口音或环境影响，不做发音评分。
- 录音只在本次会话使用，不落盘音频；文字输入始终保留作兜底。
- 安装依赖：`pip install faster-whisper av==13.1.0`（av 必须 13.x，19.x 与 faster-whisper 1.2 不兼容）。国内下载慢可加 `-i https://pypi.tuna.tsinghua.edu.cn/simple`，模型下载走 `HF_ENDPOINT=https://hf-mirror.com`。

## 关键设计（对应课程要求）

- Python 承担关键处理：引用核验、空泛拦截、成分统计、会话状态、落盘读回校验。
- AI 返回内容经过检查：反馈 JSON 的每条 quote 逐字核验，失败重试一次并标记。
- 数据保存与恢复：写后读回校验，损坏时从 `.bak` 恢复，保存失败明确提示。
- 界面状态：处理中 / 完成 / 需纠正输入均有明确提示，失败后可从当前步骤继续。
- 演示样例与真实调用区分：模式在界面与记录里都标注。

## 已知限制（如实报告）

- 四项成分中只有"具体经历"由 AI 标注（存在波动），"数字""自己的行动""结果"三项由程序按标记词确定性判定；建议用 20 条人工标注样例计算"具体经历"标注一致率并写进报告。
- 空泛拦截基于词表 + 解释标记，存在误判可能，测试时统计误拦率。
- 样例模式的提问与反馈由简单规则生成，只用于演示和自测，不代表真实模型效果或个性化判断。

## 组员必读

如果对 JSON 没把握，先读 `docs/数据契约说明.md`——里面说清了 JSON 在本项目里只用于"AI 输出格式"和"记录存储"两处，并给了字段表和 30 分钟学习清单。

## 常见问题

- 界面中文显示异常：先按 Ctrl+F5 强制刷新页面；应用已强制使用微软雅黑字体栈并移除 emoji。若仍异常，请把异常文字原样贴出来排查。
- 终端日志乱码：在 PowerShell 先执行 `set PYTHONUTF8=1` 或 `chcp 65001`，再启动应用。
- 首次"口头回答"很慢：第一次要下载语音模型到 `D:\面试陪练官\models`（base 约 140MB）。想快点可在 `config.ini` 加 `[asr]` 并设 `model = tiny`。
- 麦克风没反应：检查浏览器地址栏的麦克风授权，以及系统"声音设置"里的默认输入设备。
