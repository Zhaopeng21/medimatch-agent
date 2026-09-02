Day 16 —— Docker Compose 一键运行架构
2026-09-02

本阶段将前端、后端、PostgreSQL、Redis 和数据库迁移组成一套可重复启动的本地容器环境，使项目不再依赖开发者电脑上各自不同的 Python、Node.js 和数据库安装状态。

项目完成以下工作：

新增前后端分层 Docker 构建和根目录 Compose 编排。Compose 包含 PostgreSQL、
无持久化 Redis、一次性 Alembic 迁移、双 worker FastAPI 和 Vinext/Wrangler 前端。
迁移服务复用后端镜像，避免首次构建重复安装整套 AI 依赖。

PostgreSQL 使用命名卷保存普通业务数据；Redis 使用 tmpfs、关闭 RDB/AOF，并启用
128 MB 内存上限和 TTL 淘汰策略。Redis 不对宿主机发布端口，前后端端口也只绑定
到本机回环地址。

启动顺序：

```text
PostgreSQL healthy ----> Alembic migration completed ----> FastAPI healthy ----> Frontend
Redis healthy ------------------------------^
```

这样可以避免数据库尚未准备好时后端先启动，以及后端尚不可用时前端先显示。

验证结果：

- Compose YAML 可以解析出五个服务和 Redis 隐私参数。
- 前端锁文件可复现安装。
- 前端 lint 通过。
- 前端 4 项测试通过。
- Vinext 生产构建通过。
- Wrangler 生产构建在独立测试端口返回 HTTP 200。
- Docker Desktop WSL2 引擎安装完成，数据目录位于 `D:\DockerData`。
- PostgreSQL、Redis、FastAPI 和前端容器均达到 healthy。
- Alembic 迁移容器以状态码 0 完成全部迁移。
- Redis 返回 PONG，后端实际启用 Redis 会话与限流。
- 前后端容器分别通过 8000 和 3000 端口返回 HTTP 200。
- Redis 的 RDB/AOF 均关闭，内存上限为 128 MB，淘汰策略为 volatile-ttl。

面试表达：

使用 Docker Compose 编排 PostgreSQL、Redis、数据库迁移、FastAPI 与 React/Vinext
前端，通过健康检查和依赖条件保证启动顺序。PostgreSQL卷持久化长期业务数据，Redis
关闭磁盘持久化并只保存有 TTL 的敏感临时状态，从部署层面落实数据职责和隐私边界。
