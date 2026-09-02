Day 15 —— Redis 临时会话与接口限流
2026-09-02

本阶段将 AI 临时会话从单进程内存扩展至 Redis，并为聊天、登录和注册接口增加可配置限流，使后端能够支持多个 worker，同时继续坚持不向 PostgreSQL 写入原始医疗对话和症状的隐私边界。

项目完成以下工作：

MediMatch 的 AI 对话原来保存在单个 FastAPI 进程的 Python 内存中。现在新增了
Redis 会话实现：每段会话按用户隔离，保留 30 分钟 TTL，并使用 Redis 分布式锁
避免同一会话被多个请求同时修改。多个 FastAPI worker 可以读取同一份临时上下文。

Redis 只承担短期运行状态，不替代 PostgreSQL。用户、收藏、反馈和审计日志继续存放
在 PostgreSQL；原始医疗对话、症状和推断出的健康信息仍不会写入 PostgreSQL。

新增基于 Redis 的固定窗口限流：

- AI 聊天按登录用户限制，默认每 60 秒 10 次。
- 登录按请求来源限制，默认每 60 秒 10 次。
- 注册按请求来源限制，默认每 300 秒 5 次。
- 超限返回 HTTP 429 和 `Retry-After`；Redis 故障时返回安全的 HTTP 503。
- 限流键只保存来源标识的 SHA-256 摘要，不直接把用户 ID 或 IP 写入 Redis 键名。

本地启用方式：

当前默认值仍是 `CHAT_SESSION_BACKEND=memory` 和 `RATE_LIMIT_ENABLED=false`，所以
没有 Redis 服务时不会影响原有本地启动。Redis 启动后，在 `backend/.env` 中设置：

```dotenv
REDIS_URL=redis://127.0.0.1:6379/0
CHAT_SESSION_BACKEND=redis
RATE_LIMIT_ENABLED=true
```

然后重新启动 FastAPI。下一阶段 Docker Compose 会一次性启动 PostgreSQL、Redis、
后端和前端，并明确关闭 Redis 磁盘持久化，以保持临时会话的隐私边界。

验证结果：

```powershell
cd "D:\AI project\Medimatch\backend"
uv run python -m pytest tests/services/test_redis_chat_service.py tests/services/test_rate_limiter.py tests/api/test_chat.py tests/api/test_users.py
```

测试覆盖跨 worker 会话共享、TTL、用户隔离、会话删除、Redis 故障、异常状态安全
降级、聊天限流、登录限流和注册限流。测试使用内存中的假 Redis，不需要修改本机服务。

面试表达：

这一步解决的是单机内存状态无法横向扩展，以及公开接口容易被高频调用的问题。
PostgreSQL 保存长期业务数据，Redis 保存带 TTL 的临时状态和限流计数，两者职责不同。
系统采用显式开关，选择 Redis 后若 Redis 不可用会安全失败，不会悄悄退回单进程内存，
从而避免多 worker 环境中出现会话忽然丢失或不一致。
