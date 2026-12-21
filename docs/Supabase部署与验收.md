# Supabase 部署与验收

## 一、创建项目

1. 在 Supabase 新建项目，进入 **Project Settings → API**。
2. 记录 `Project URL` 和 `anon public key`。不要把 `service_role key` 放进 Streamlit。
3. 在 SQL Editor 中执行：`supabase/migrations/202612210001_training_records.sql`
4. 在 **Authentication → Providers → Email** 启用密码登录，并**关闭 Confirm email**。用户名账号使用内部虚拟邮箱，无法接收确认邮件。
5. 用户名规则为 4—24 位英文字母、数字或下划线，统一转换为小写。程序内部会映射成 `用户名@student.interview-practice-coach.invalid`，用户界面只显示用户名。

## 二、配置 Streamlit Cloud

在 Streamlit Community Cloud 的 **App settings → Secrets** 加入：

```toml
[supabase]
url = "https://你的项目编号.supabase.co"
anon_key = "anon public key"
records_table = "training_records"
```

原有 `[llm]`、`[app]`、`[asr]` 配置保持不变。保存后应用会重启。

本地测试时，把相同配置放入 `.streamlit/secrets.toml` 或未提交的 `config.ini`：

```ini
[supabase]
url = https://你的项目编号.supabase.co
anon_key = anon public key
records_table = training_records
```

一旦填入 `[supabase]` 的 `url` 和 `anon_key`，应用就会强制显示登录页，不会再退回共享本地数据。

## 三、必做验收

### 数据隔离

1. 注册用户名 `student_a` 并设置密码，完成一次训练并保存。
2. 在 Supabase Table Editor 确认 `training_records` 出现一条 `user_id=A` 的记录。
3. 退出登录，注册用户名 `student_b` 并设置密码。
4. 确认 B 的历史记录为空，也无法通过修改 `session_id` 查看 A 的记录。
5. 用浏览器开发者工具确认请求携带的是 B 的用户 JWT，仓库中没有 `service_role key`。

### 跨重启保存

1. A 退出登录后重新登录，仍能看到刚才的记录。
2. 等 Streamlit 应用休眠或手动 Reboot，再登录 A，记录仍存在。
3. 账号 B 始终看不到 A 的记录。

### 跨次趋势

1. A 至少保存两次训练，两次中四项成分的缺失情况应不同。
2. 打开“查看训练趋势”。
3. 核对出现率：`某成分出现率 = 出现轮数 ÷ 有该判定数据的轮数 × 100%`。
4. 核对“反复缺失”按缺失轮数从多到少排列。
5. 页面不得生成综合总分或把缺失解释为能力差。

### 失败恢复

- 断网或填错数据库密钥时，保存必须停留在反馈页并显示错误。
- 恢复网络后再次点击“结束并保存”可以成功。
- 追问引用连续两次不合法时，应使用程序生成的安全追问，并注明来源。

## 四、自动测试

以下测试不访问真实 Supabase，CI 可离线运行：

```powershell
python tests/test_accounts_cloud.py
python tests/test_repository.py
python tests/test_trends.py
python tests/test_account_ui.py
python tests/test_core.py
python tests/test_app.py
```

真实项目的 RLS 与跨重启验收必须在填入项目地址和密钥后人工完成。本地自动测试只能证明请求格式、数据路由和趋势计算正确，不能代替云端 RLS 实测。

## 五、常见问题

- **注册时提示未获得会话**：到 Supabase Authentication → Providers → Email，关闭 Confirm email 后再试。
- **看不到历史**：先确认当前邮箱和 `user_id`，再检查 SQL 迁移与 RLS。
- **保存提示登录过期**：退出后重新登录；课程演示会话有效期通常约一小时。用户名使用虚拟邮箱，找回密码邮件不可用，当前版本需由管理员在 Supabase 后台重置。
- **页面一直像没有记录**：在 Supabase Logs 查看 PostgREST 是否返回 401、403 或表不存在。
- **误填 service role key**：立即在 Supabase 轮换密钥；应用只需要 anon key。
