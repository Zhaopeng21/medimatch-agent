Day 08 —— PostgreSQL 正式接入与用户注册模块
2026-08-25

为 MediMatch 完成 FastAPI 与 PostgreSQL 的正式连接、数据库迁移体系和第一项真实持久化业务功能，使后端能够接收用户注册请求并将账号安全写入数据库，同时明确医疗对话数据的最小化存储边界。

项目完成以下工作：

创建 PostgreSQL 后端专用账号 medimatch_app，并将 medimatch 数据库所有权交给该账号，避免应用日常运行时使用 postgres 超级管理员权限。在 backend/.env 中配置本机 DATABASE_URL，并新增不含真实秘密的 .env.example 模板。实现 backend/medimatch/database/session.py，统一创建 SQLAlchemy Engine、SessionLocal、ORM Base 和供 FastAPI 依赖注入使用的 get_db。通过只读 SQL 验证后端实际连接到 medimatch 数据库，连接用户为 medimatch_app。

初始化 Alembic 数据库迁移体系，使迁移工具从 .env 读取数据库地址并复用 SQLAlchemy Base。新增 User ORM 模型，字段包含 UUID 主键、唯一邮箱、密码哈希、可选显示名、账号启用状态以及创建和更新时间。生成并执行首个 create users table 迁移，在 PostgreSQL 中创建 users 与 alembic_version 表，并验证邮箱唯一索引和迁移 head 状态。

完成用户注册接口 POST /api/v1/users/register。使用 Pydantic 验证邮箱、密码长度和显示名；按照 API、Schema、Service、Repository 和 Database 分层实现邮箱规范化、重复邮箱检查、用户写入与公开响应。引入 pwdlib 的 Argon2 推荐配置处理单向密码哈希，数据库不保存明文密码，接口响应也不暴露 password 或 password_hash。重复邮箱返回 409，参数验证错误返回 422，注册成功返回 201 和用户公开信息。

新增隔离的用户注册自动化测试，使用内存测试数据库验证注册成功、邮箱规范化、密码哈希、重复邮箱冲突、无效邮箱和短密码场景，不向本机开发数据库写入测试账号。完整测试套件由 21 项增加至 25 项并全部通过。通过 FastAPI Swagger UI 对真实 PostgreSQL 执行手工注册测试，成功创建 test@example.com 用户并获得 201 响应。

根据当前产品定位重新区分 AI 会话记忆与数据库持久化：现有 PatientContext 和 Streamlit session_state 只负责一次问诊中的短期上下文；数据库当前只保存账号数据，不默认保存症状、原始医疗对话或 AI 内部推理。后续如需跨会话记忆，应由用户主动选择保存结构化问诊摘要，而不是默认长期保存全部聊天内容。

为下一阶段登录认证准备 PyJWT 依赖，并在本机 .env 配置 JWT 签名密钥、HS256 算法和 30 分钟访问令牌有效期；公开模板仅提供占位值，真实数据库密码、Google Places Key、Groq Key 和 JWT Secret 均不进入 Git。

当前限制：

当前仅完成用户注册，尚未实现登录、JWT 生成与验证、当前用户接口、退出登录、密码重置和邮箱验证。PyJWT 与本机 JWT 配置已经准备，但代码尚未读取和使用这些配置。现有 /api/v1/chat 仍是测试回显接口，尚未调用 LangGraph AI；Streamlit 原型仍直接调用 AI 工作流，尚未通过 FastAPI，也未与用户账号关联。React 正式前端尚未创建。数据库不保存聊天记录是当前的隐私优先设计选择，而不是缺失迁移。Swagger 中创建的 test@example.com 仅存在于本机开发数据库。
