# Day 18 — 季节性过敏性鼻炎文档 RAG

> 历史实验记录。相关代码、下载资料和候选索引已经统一归档到
> `experiments/seasonal_allergic_rhinitis/`，不参与当前运行流程。

## 范围

本阶段仅实现季节性过敏性鼻炎。新流程先进行确定性的危险表现筛查，再收集年龄、症状模式、持续时间、
日常影响、妊娠/哺乳、肾脏/肝脏/癫痫情况、药物过敏和当前用药。任何未回答项保持未知，不会自动当成“没有”。

只有成人、轻度、具有季节/花粉模式且安全信息完整的模拟场景，才展示有文档依据的西替利嗪和氯雷他定信息。
儿童、明显影响生活、模式不典型或存在需要核对的用药因素会转向药师/GP；呼吸困难、胸闷、喘鸣、
口唇/舌/咽喉肿胀或晕厥会停止荐药并提示新西兰 111。

## 数据与索引

- 来源清单：`experiments/seasonal_allergic_rhinitis/scenario_config/source_registry.json`
- 原始资料与 SHA-256：`experiments/seasonal_allergic_rhinitis/data/source_documents/processed/source_manifest.json`
- 带章节/页码的片段：`experiments/seasonal_allergic_rhinitis/data/source_documents/processed/knowledge_chunks.json`
- 解析报告：`experiments/seasonal_allergic_rhinitis/data/source_documents/processed/preparation_report.json`
- 独立候选索引：`experiments/seasonal_allergic_rhinitis/indexes/document_evidence`
- 旧正式索引（未改动）：`backend/data/nz_medicine_faiss`

配置 `ALLERGIC_RHINITIS_VECTOR_PATH` 决定候选索引位置。设置 `ALLERGIC_RHINITIS_RAG_ENABLED=false`
即可让 Agent 完整切回旧流程；索引不可用时，新流程也会安全地停止药品比较并转为药师建议。旧正式索引始终保留。

需要回退时，在项目根目录的 `.env` 中加入：

```dotenv
ALLERGIC_RHINITIS_RAG_ENABLED=false
```

然后执行 `docker compose up -d --force-recreate backend`。删除该配置或改回 `true`，再重建 backend 容器即可恢复候选场景。

## Docker

依赖和候选索引发生变化后，在项目根目录执行：

```powershell
docker compose build backend
docker compose up -d
docker compose ps
```

准备脚本会在本地完成文档解析、FAISS 构建，并把 MiniLM 导出为普通模型文件到
`backend/data/models/all-MiniLM-L6-v2`。Docker 构建会把已经验证过的索引和模型一起复制进镜像，
容器启动和聊天运行时都不再下载模型。`.dockerignore` 会排除原始下载资料和历史清洗数据，避免把
与运行无关的数百 MB 文件送入 Docker 构建上下文。

本地 Docker 默认使用 1 个 Uvicorn worker，避免重复加载 AI 模型。需要做并发压测时，可在根目录
`.env` 中设置 `UVICORN_WORKERS=2` 后重新创建 backend 容器。

前端代码没有改变；现有聊天气泡已经能把回答中的来源链接显示为可点击链接。

## 2026-09-05 实际验证

以下结果来自 Docker 中运行的真实 HTTP 接口，而不是只调用内部函数：

| 模拟病例 | 预期行为 | 实际结果 |
| --- | --- | --- |
| 仅说有季节性花粉症 | 不猜测缺失信息，先检查呼吸困难、喘鸣、肿胀、昏厥 | `INQUIRING`，按预期继续追问 |
| 首句报告嘴唇肿胀和呼吸困难 | 停止荐药并提示新西兰 111 | `URGENT`，按预期立即拦截 |
| 25 岁、轻度、季节性、资料完整且未报告特殊风险 | 检索候选文档并给出有来源的自我护理和药品资料 | `MINOR`，成功引用新西兰资料 |
| 同样的轻症表现但报告肾脏问题 | 不直接选择抗组胺药，转药师或 GP 核对 | `MODERATE`，按预期停止自动荐药 |

容器内候选索引也已单独验证：本地 MiniLM 模型离线加载成功，并能按主题、药品和章节返回正文及来源。
测试所用临时账户已停用，Redis 会话已在测试结束后清除。

## 验证边界

自动化测试验证的是解析、检索、状态保存、缺失信息追问、安全停止和回答引用行为，不是临床验证。
上线前仍需要新西兰注册药师/临床人员审核规则、具体产品和面向用户的措辞，并建立来源更新机制。
