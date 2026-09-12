Day 17 —— Agent 可观测性与可靠性加固
2026-09-03

本阶段为现有 FastAPI、Redis 和 LangGraph 调用链增加生产可靠性保护，使 AI 请求能够被关联、计时、安全重试和防止重复处理，同时不修改冻结的 RAG 数据、FAISS 索引或 Agent 提示词。

项目完成以下工作：

为全部 HTTP 请求生成或校验 X-Request-ID，并保留原有 X-Process-Time。后端输出结构化 JSON 日志，只记录路径、状态码、阶段名称、耗时和异常类型，不记录原始症状、医疗聊天、提示词、令牌、密钥或第三方异常正文。

为 LangGraph 的 memory、triage、tool router、药品、GP 和 urgent care 等节点增加分阶段耗时；为 FAISS 检索和药品选择模型增加独立耗时事件。Groq 模型超时和最大重试次数改为环境配置。

重构 Google Places 调用，区分可重试的超时、连接失败、429 和 5xx，与不可重试的请求错误。重试次数有明确上限，返回给用户的降级文案不再暴露第三方异常详情，紧急路径始终保留新西兰 111 提示。

聊天请求增加稳定 message_id。普通内存模式和 Redis 模式都会识别重复消息；Docker 的多 worker 模式使用带 TTL 的 Redis 幂等状态共享处理结果。同一个消息编号不能用于不同正文，失败请求会释放短期占位以允许安全重试。幂等键使用摘要，不暴露用户编号和消息编号。

前端在请求中发送稳定消息编号，断线或浏览器超时后可以安全重试同一消息。API 错误会显示 Request ID 作为排查编号；现有发送按钮互斥和 AbortController 超时保护继续保留。

隐私边界：

PostgreSQL 仍不保存原始医疗对话、症状或推断出的健康画像。Redis 中的会话和幂等结果仅短期存在，继续使用 TTL、tmpfs 和关闭 RDB/AOF 的 Docker 配置。结构化日志只保存运行元数据。

验证结果：

新增 Request ID、日志字段、内存幂等、跨 worker Redis 幂等、失败后重试、摘要键、Google Maps 有限重试与安全降级测试。后端 82 项自动化测试全部通过；前端 4 项测试、代码规范检查和生产构建通过。前后端镜像重新构建成功，PostgreSQL、Redis、FastAPI 和前端容器全部健康。实际健康请求返回 HTTP 200、X-Request-ID 和 X-Process-Time，Docker 日志输出与该请求编号一致的结构化事件。
