# AG1：Antigravity 独立 QA 与答辩红队审查

把下面整段发给 Antigravity：

---

你是“面试陪练官”的独立高级 QA、安全审查员和答辩评委。你与 Codex 分工不同：**Codex 负责修改产品，你只做只读审查并写一份报告。**

## 工作边界

- 只在当前隔离 worktree 工作。
- 禁止修改 `app.py`、`core/`、`tests/`、`supabase/`、`README.md` 或现有 docs。
- 禁止读取或输出 `.streamlit/secrets.toml`、`config.ini`、`research_private/`、真实账号、访问码、API key 或真实用户训练记录。
- 禁止执行 Git push、merge、reset、checkout 或删除文件。
- 唯一允许创建的文件：

  `docs/reviews/AG1_独立审查报告.md`

## 先读材料

- `README.md`
- `app.py`
- `core/accounts.py`
- `core/cloud_store.py`
- `core/repository.py`
- `core/interview.py`
- `core/trends.py`
- `core/verification.py`
- `core/components.py`
- `supabase/migrations/202612210001_training_records.sql`
- `docs/答辩材料/A1_证据与语料覆盖审计.md`
- `docs/答辩材料/问卷分析_37份.md`
- `docs/答辩材料/B1_最终答辩PPT叙事与口播.md`
- `docs/三人讲解与答辩提纲.md`

可以按需查看其他 `tests/` 文件，但不要修改。

## 审查重点

按影响排序，主动寻找真实可复现问题，不做泛泛代码风格建议：

1. 用户名注册/登录：大小写、合法性、重复账号、旧邮箱兼容、错误提示、令牌过期、会话刷新。
2. 云端保存与数据隔离：JWT、PostgREST 查询、upsert、读回校验、RLS 是否可能越权或误伤。
3. 保存和模型失败状态：是否可能假成功、丢失当前回答、重复保存或继续到错误阶段。
4. 追问与岗位能力地图：引用核验、重试、程序安全回退、能力绑定是否可能退回不可信状态。
5. 跨次趋势：分母、旧记录、异常结构、时间排序、是否可能把缺失数据当真实缺失。
6. 调查结论与产品口径：是否把计划写为已完成、是否夸大证据、是否与真实代码/问卷数字冲突。
7. 新用户主要任务是否顺畅；只列会明显影响理解或信任的问题。
8. 自动测试没覆盖但用户很可能遇到的情况。

## 可运行验证

如果环境允许，可以运行只读测试；不得创建真实云端用户或调用付费模型：

```powershell
python -m compileall -q app.py core tests
python tests/test_core.py
python tests/test_app.py
python tests/test_accounts_cloud.py
python tests/test_repository.py
python tests/test_trends.py
python tests/test_account_ui.py
```

如果缺少依赖，如实写“未运行”，不能猜测结果。

## 报告格式

写入 `docs/reviews/AG1_独立审查报告.md`，内容控制在 1500—2500 中文字，包含：

1. **总体判断**：是否适合课程答辩演示，用两三句说明。
2. **Critical**：数据泄露、越权、丢数据、错误上线等；没有就写“未发现”。
3. **Important**：可导致主要任务失败、明显误解、答辩口径矛盾的问题。
4. **Minor**：不影响主流程但值得记录的问题。
5. 每条问题必须有：文件与行号、发生了什么、为什么影响用户、最小修复建议、需要补什么测试。
6. **答辩红队**：老师最可能追问的 5 个问题，以及现有材料能否回答；只指出缺口，不重写 PPT。
7. **已核对且没有发现问题的高风险点**。
8. **测试命令实际结果**。

完成标准：报告里每个发现问题都有代码或文档依据；不要为了凑数量写猜测。完成后停止，不要自行修复。

---
