# 网页 AI 聊天：启动与验收

> 历史实现记录。当前范围、运行方式和验收标准以
> [MediMatch-PRD-v1.md](../MediMatch-PRD-v1.md) 为准；Streamlit 原型已移除。

这次只添加 React → FastAPI → 现有 LangGraph 的连接层。原有的 AI
工作流、提示词、药品检索、地图工具和 Streamlit 页面不需要改动。
Streamlit 不需要和网页同时启动。

## 本地启动

保留现有 .env 配置，不要覆盖密钥。需要原有 PostgreSQL 正常运行。
后端继续使用已有的 GROQ_API_KEY、GOOGLE_API_KEY、DATABASE_URL 和 JWT_SECRET_KEY。

终端一：

```powershell
cd "D:\AI project\Medimatch\backend"
uv run uvicorn medimatch.server:app --reload --host 127.0.0.1 --port 8000
```

终端二：

```powershell
cd "D:\AI project\Medimatch\frontend\web"
pnpm.cmd dev
```

打开 http://localhost:3000 ，登录后点击 **Open health navigator**。
若两个终端本来就在运行，保存后的自动重载通常足够；遇到旧页面可刷新。

## 可见功能

- 发送消息后显示等待状态，然后显示原有 AI 的回复。
- 后端校验 JWT，浏览器不接触模型或地图 API 密钥。
- 同一聊天中自动携带上下文，支持原来的多轮追问。
- 侧栏显示原有分诊状态以及模型提取的症状、时长、程度、位置。
- 地图/药品 Markdown 链接可点击；不执行 AI 返回的 HTML。
- New conversation 清空当前聊天和临时上下文。
- 返回账户、退出、刷新会清空页面内容，并尝试删除后端临时会话。
- Token 过期时返回登录界面；AI 或网络异常时显示错误，不伪造回复。

## 手动验收（使用虚构样例，不输入个人隐私）

1. 注册并登录，点击入口，确认显示消息输入框，按钮不再是灰色。
2. 发送 `I have a headache.`，确认出现真实回复而非 Test assistant received。
3. 继续发送 `It started two days ago. It is mild and I have no other symptoms. I am in Newmarket.`。
   检查侧栏能将这两轮信息结合起来。回复和状态由原有 AI 决定，不要求固定措辞。
4. 点击 New conversation，确认消息和症状信息恢复为空白初始状态。
5. 发送 `Please find a GP near Newmarket, Auckland.`，若现有 Google Maps 配置可用，
   应显示医疗机构和可点击链接；权限/额度不足时原工具会提示错误。
6. 退出，再次登录，应看不到上次医疗聊天。

这是功能连通性验收，不代表已验证医疗建议的准确性或可用于临床。

## 本次真实调用发现的原 AI 限制

- 症状提问及后续追问均成功经过新接口得到真实回复。
- 使用 `Please find a GP near Newmarket, Auckland.` 时，Groq 返回过
  `400 tool_use_failed: Tool choice is required, but model did not call a tool`。
  跳过 HTTP 连接层直接调用原工作流也复现；单独调用原地图工具可以返回诊所链接。
  网页会显示错误提示，而不会把失败伪装成成功。
- 追问时发现原模型可能将先前的症状字段返回为 null，即使连接层传入了历史记录
  和上一轮 PatientContext。页面忠实显示原工作流的输出，不自行编造或合并医疗事实。
- 以上属于原模型结构化输出/记忆行为，不是网页入口或 JWT 故障。
  本次遵照“不动 AI 核心”的范围保留原逻辑，后续可单独修复。

## 隐私与边界

- 不新增医疗聊天数据库表，不把消息或症状写到文件、浏览器存储或 LangSmith。
- 网页聊天记录只在 React 内存中；后端上下文只在单个服务进程内存中。
- Groq 会接收生成回复所需的消息，位置检索会发送给 Google Maps；
  本项目“不持久保存”不等于外部服务没有数据处理或留存政策。
- 会话按已验证的用户 ID 隔离，不接受其他用户的 session_id。
- 后端会话闲置 30 分钟失效，每分钟清理；服务重启会丢失会话。
  关闭页面时删除请求属于尽力执行，断网/Token 过期时可能要等闲置清理。
- 每个会话最多 20 轮；每用户最多 5 个临时会话；全局最多 100 个，
  同时最多 4 个 AI 请求。到限额时明确提示，不静默丢失历史。
- 目前采用单个 Uvicorn worker，不要加 --workers；这是本地原型，不是分布式会话存储。
- 刷新/返回账户/重新登录不会恢复医疗聊天。注册账户和密码仍保存在 PostgreSQL。
- 前端请求超时/中断不保证已经发出的模型请求被取消，因此要求新开聊天，避免自动重复提交。

## 检查命令

```powershell
cd "D:\AI project\Medimatch\backend"
uv run python -m unittest discover -s tests -v

cd "D:\AI project\Medimatch\frontend\web"
pnpm.cmd test
pnpm.cmd exec tsc --noEmit --incremental false
pnpm.cmd lint
pnpm.cmd build
```

自动化测试中的 AI/地图调用使用替身，覆盖接口、上下文、权限、清空、
过期、并发、失败恢复；真实模型需要单独做连通性测试。
