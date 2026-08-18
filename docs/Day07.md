Day 07 —— PostgreSQL 本地环境与数据库开发准备
2026-08-19

为 MediMatch 完成本地 PostgreSQL 开发环境准备，并将 Python 后端操作关系型数据库所需的依赖纳入项目管理，为后续实现用户、会话与聊天消息持久化打下基础。

项目完成以下工作：

在 Windows 本机安装 PostgreSQL 18，并保留 PostgreSQL Server、pgAdmin 4 和 Command Line Tools。数据库服务 postgresql-x64-18 已配置为自动启动，监听本机 5432 端口。创建 medimatch 开发数据库，并使用 psql 验证数据库可访问。数据库文件和服务仅保留在本机，不纳入 Git 仓库。

在 backend/pyproject.toml 中新增 SQLAlchemy、Alembic 和 psycopg[binary] 依赖，并更新 uv.lock。SQLAlchemy 将作为 Python ORM，用于把数据库表映射为 Python 模型；Alembic 将用于记录和执行数据库结构迁移；psycopg 是 Python 连接 PostgreSQL 的驱动。已在 backend/.venv 中验证三个包可正常导入。

明确数据库相关文件的版本管理边界：依赖声明、连接配置模板、ORM 模型和 Alembic 迁移脚本应提交至 Git；真实的 PostgreSQL 数据目录、数据库内容和任何数据库密码均不得提交。后续会以 .env 保存本机连接字符串，以 .env.example 提供不含密码的配置示例。

当前限制：

项目目前仅完成数据库环境和依赖准备，FastAPI 尚未连接 PostgreSQL。backend/medimatch/database 目前仍是预留目录，尚未创建数据库 Session、SQLAlchemy Base、User、ChatSession 或 ChatMessage 模型，也没有生成 Alembic 初始化迁移。medimatch 数据库由 postgres 管理账号创建；下一步应创建后端专用的 medimatch_app 数据库账号，再将连接字符串安全地写入本机 .env，随后实现数据库连接层和第一张用户表。
