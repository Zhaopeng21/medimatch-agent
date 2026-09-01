Day 06 —— 项目分层重构与 FastAPI 后端基础
2026-0812-0814

为 MediMatch 完成前后端与 AI 模块的目录边界重构，并建立 FastAPI 后端基础服务，将原先由 Streamlit 直接调用 LangGraph 的原型逐步调整为可供独立前端通过 HTTP 调用的后端架构，为后续接入 React、数据库、用户体系和真实 AI 会话服务做好准备。

项目完成以下工作：

重新梳理项目目录，将现有 Streamlit 原型迁移至 frontend/legacy_streamlit，将未来 React + TypeScript 用户端预留在 frontend/web；将全部 Python 服务端代码、药物数据、构建脚本和测试迁移至 backend，并统一使用 medimatch 作为后端 Python 主包。将 LangGraph 工作流、Prompt、FAISS 检索、药物工具和 Google Maps 工具集中至 backend/medimatch/ai，使 AI 能力明确作为后端内部模块存在；同时预留 api、schemas、services、database 和 core 等后端分层目录。完成全部 Python import、FAISS 数据路径、Streamlit 启动路径、测试路径和项目文档的同步调整，原有 13 个 AI 单元测试全部通过，迁移后的 Streamlit 入口加载成功。清理不再使用的 legacy FAISS 构建脚本和重复的 .gitignore 规则，确认 .env、虚拟环境、uv 缓存和 archive 历史数据不会进入 Git。项目结构重构通过独立分支和 Pull Request 合并至 GitHub main 分支。

在新结构上引入 FastAPI 与 Uvicorn，建立 backend/medimatch/server.py 作为唯一后端服务入口。新增 /health 健康检查接口，以及用于学习和验证 HTTP 行为的会话路径参数接口、消息查询参数接口和测试聊天接口。使用 Pydantic 定义 ChatRequest 与 ChatResponse，完成消息长度、可选 session_id、响应字段等请求与响应合同；通过 HTTP 状态码、HTTPException、Query 校验和 Depends 依赖注入验证 200、404 与 422 等基础场景。新增请求耗时中间件，在响应头中提供 X-Process-Time。

进一步将集中在 server.py 中的代码拆分为模块化结构：api/health.py 负责健康检查，api/dependencies.py 负责公共依赖，api/v1/chat.py、messages.py 和 sessions.py 分别负责对应业务路由，api/v1/router.py 统一组装 /api/v1 路由，schemas/chat.py 负责聊天请求与响应模型。server.py 目前仅负责创建 FastAPI 应用、注册全局中间件和装配路由。完成 Python 语法、模块导入和 OpenAPI 路径验证，/health、/api/v1/chat、/api/v1/messages 与 /api/v1/sessions/{session_id} 均已正确注册。FastAPI 基础与模块化改动已提交并推送至 GitHub feature/fastapi-foundation 分支。

当前限制：

当前 /api/v1/chat 仍为测试回显接口，尚未调用现有 LangGraph 分诊工作流、药物 RAG 或 Google Maps 工具。session_id 仅在请求时临时生成，会话、消息与患者上下文尚未写入数据库，服务重启后不会保留数据。会话和消息查询接口目前为学习用途的模拟实现，不代表正式业务行为。项目尚未接入 PostgreSQL、SQLAlchemy、Alembic、用户登录、JWT 权限、CORS、限流和完整的 API 自动化测试。React + TypeScript 用户端与管理员端尚未创建，当前仍由 Streamlit 作为遗留原型界面。FastAPI 功能分支已推送但尚未合并至 main，后续应在完成接口测试和 AI Service 接入后再通过 Pull Request 合并。MediMatch 当前仍定位为医疗导航与技术演示项目，而非临床诊断或临床决策产品。
