# 季节性过敏性鼻炎候选知识库

这是 MediMatch 的第一套“新西兰健康指导 + 药品说明书”文档型 RAG。它与旧的
`data/nz_medicine_faiss` 分开，当前只覆盖季节性过敏性鼻炎，不代表其他疾病也经过了同等核对。

`source_registry.json` 固定记录允许抓取的来源、文档身份、日期依据、主题和药品标签。
运行准备脚本后会在 `data/external/seasonal_allergic_rhinitis/` 保存原始文件、校验值、解析结果和问题报告，
并在 `data/allergic_rhinitis_faiss_candidate/` 建立候选索引。原始文件、解析全文和索引默认不进入 Git，
避免把药企发布的 Data Sheet/CMI 当成项目自有数据再次分发。

在 `backend` 目录运行：

```powershell
uv run python scripts/prepare_allergic_rhinitis_rag.py --refresh
uv run python scripts/verify_allergic_rhinitis_retrieval.py "seasonal allergic rhinitis treatment" --limit 4
uv run python scripts/verify_allergic_rhinitis_retrieval.py "kidney contraindication" --medicine cetirizine
uv run python scripts/verify_allergic_rhinitis_retrieval.py "solid oral pack" --section "General Sale"
```

解析过程不调用大模型。若某页无法解析，会写入 `preparation_report.json`，不会静默丢弃。
CMI 由药企编写、Medsafe 代为发布；分类记录也只证明满足完整条件时的法律分类，不能单独证明适应症、
库存、资助或某个具体制剂适合某位用户。
