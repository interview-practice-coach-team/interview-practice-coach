# Codex × Claude 协作约定

## 分工边界

- **Codex 主责**：`app.py`、`core/`、`tests/`、`supabase/`、依赖、部署、代码验收和最终合并。
- **Claude 主责**：只写 `collab/inbox/claude/<任务编号>/`。不修改应用代码、测试、数据库迁移、README 或已有文档，不执行 Git 提交和推送。
- **三个人类成员主责**：真实问卷、真实试用、20 条人工标注和答辩表达。Claude 和 Codex 都不能替代人工证据。

## 交接方式

每个任务完成后，Claude 必须在自己的任务目录写入：

1. `result.md`：给人看的分析或稿子。
2. `manifest.json`：给 Codex 读取的机器交接单。

`manifest.json` 格式：

```json
{
  "task_id": "A1",
  "status": "complete",
  "owner": "claude",
  "outputs": ["collab/inbox/claude/A1/result.md"],
  "facts_to_verify": ["需要人工或 Codex 核对的事实"],
  "blocked_by": [],
  "source_paths": ["实际读取的输入路径"],
  "completed_at": "2026-12-21T00:00:00+08:00"
}
```

如果缺少问卷导出、真实一致率或最终 UI 截图，将任务标成 `partial`，在 `blocked_by` 中写清楚，不能猜测或编造数字。

## 推荐启动顺序

1. **A1 证据与语料审计**：现在就可以做。
2. **B1 最终答辩 PPT 叙事与页面草稿**：与 Codex 开发并行。
3. **C1 文献证据表**：可并行，完成后由 Codex 核对引用。
4. **B2 可用性测试方案**：可并行，实际试用必须由人完成。

不要把整份原始 WorkBuddy 语料、问卷个人信息或聊天记录复制进仓库；只写聚合结果、必要短摘录和来源路径。

## Codex 如何接 Claude 的成果

用户只要告诉 Codex：“读取 `collab/inbox/claude/A1/manifest.json` 并继续整合。”

Codex 会核对来源和数字，再把结果整合进 PPT、报告或答辩提纲。代码相关结论以仓库实际代码和测试为准。
