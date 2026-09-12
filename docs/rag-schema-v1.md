# MediMatch RAG Knowledge Schema v1（设计稿）

## 1. 目标

本 Schema 用于把“原始药名、标准成分、药品—疾病关系、新西兰分类资料和本地商品证据”分开表达，避免模型把名称匹配误当作临床适应症，或把一个分类记录误当作所有制剂的分类。

本设计不使用单一 `rag_eligible` 开关。系统分别判断：能否参与检索、药品身份是否明确、临床证据处于什么等级，以及是否存在经过页面验证的新西兰商品链接。

Schema 只描述事实和证据状态，不直接规定用户一定能否收到药名。输出策略采用分级展示。

## 2. 记录边界

离线处理中生成三个规范化数据集，再生成一个用于 FAISS 的检索文档集：

1. `drug_identities.jsonl`：每个原始唯一药名一条身份记录。
2. `drug_condition_evidence.jsonl`：每个药品—疾病关系一条证据记录。
3. `nz_product_evidence.jsonl`：每个已抓取并核对的本地商品一条记录。
4. `rag_documents.jsonl`：每个可检索药品—疾病关系一条文档，用 ID 引用前三类记录。

不把同一成分的多个剂型、多个商品或多个分类条件压缩成一个真假字段。

## 3. 公共来源结构 `SourceReference`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---:|---|
| `source_id` | string | 是 | 稳定来源编号 |
| `source_type` | enum | 是 | `dataset`、`medsafe_classification`、`pharmac_schedule`、`retailer_product_page` |
| `source_name` | string | 是 | 来源名称 |
| `source_file` | string/null | 否 | 本地来源文件相对路径 |
| `source_url` | string/null | 否 | 原始页面 URL |
| `source_location` | string/null | 否 | 行号、XML 节点、页面章节等定位 |
| `snapshot_date` | date/string/null | 否 | 来源快照日期；未知时为 null，不猜测 |
| `retrieved_at` | datetime/null | 否 | 网页获取时间 |
| `sha256` | string/null | 否 | 原始文件或页面校验值 |

## 4. 药品身份 `DrugIdentity`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---:|---|
| `schema_version` | string | 是 | 固定为 `1.0` |
| `drug_id` | string | 是 | 稳定药品身份编号 |
| `source_drug_name` | string | 是 | Drugs.com 原始名称，原样保留 |
| `normalized_drug_name` | string | 是 | 仅用于精确匹配的规范化键 |
| `name_type` | enum | 是 | `ingredient`、`brand`、`combination`、`unknown` |
| `canonical_ingredients` | list[string] | 是 | 已核实成分；未知用空列表，不用模型补齐 |
| `is_combination` | boolean/null | 否 | 只有证据充分时写 true/false，否则 null |
| `identity_status` | enum | 是 | `exact_unique`、`ambiguous`、`unmatched`、`not_checked` |
| `identity_match_methods` | list[string] | 是 | 如 `medsafe_ingredient_exact`、`pharmac_brand_exact` |
| `identity_evidence_ids` | list[string] | 是 | 指向来源证据 |
| `identity_notes` | list[string] | 是 | 歧义、缺失和人工核对原因代码 |

规则：

- 字符串相似建议不能把 `identity_status` 改成 `exact_unique`。
- 复方药必须保留全部已知成分；只匹配其中一个成分不能确认整体身份。
- `source_drug_name` 不能直接复制到 `canonical_ingredients`，除非本地资料精确确认它就是成分名。

## 5. 药品—疾病证据 `DrugConditionEvidence`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---:|---|
| `schema_version` | string | 是 | 固定为 `1.0` |
| `relation_id` | string | 是 | 稳定关系编号，复用现有 `pair_id` |
| `drug_id` | string | 是 | 指向 `DrugIdentity` |
| `source_condition` | string | 是 | 原始疾病标签 |
| `normalized_condition` | string | 是 | 保守清洗后的检索标签 |
| `condition_normalization_action` | string | 是 | `unchanged`、明确修复规则或排除原因 |
| `evidence_type` | enum | 是 | 当前数据为 `patient_review_association` |
| `evidence_count` | integer | 是 | 唯一评论数量，必须大于等于 0 |
| `source_row_count` | integer | 是 | 合并的原始行数 |
| `clinical_status` | enum | 是 | `patient_reported_unverified`、`source_document_supported`、`review_required`、`rejected` |
| `source_record_ids` | list[string] | 是 | 原始记录追溯编号 |
| `source_evidence_ids` | list[string] | 是 | 指向数据集来源 |

规则：

- 字段不再命名为 `treats`，避免把评论关联表述成“该药治疗该病”。
- `evidence_count` 只表示数据量，不表示疗效、安全性或推荐强度。
- 名称匹配成功不能改变 `clinical_status`；药品身份和临床用途是两种证据。

## 6. 新西兰分类证据 `NZClassificationEvidence`

同一成分可以有多条分类记录，必须逐条保存：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---:|---|
| `classification_id` | string | 是 | 稳定分类证据编号 |
| `drug_id` | string | 是 | 指向药品身份 |
| `ingredient` | string | 是 | 分类记录中的成分 |
| `classification` | enum/string | 是 | `Prescription`、`Restricted`、`Pharmacy Only`、`General Sale` 或原文值 |
| `conditions_text` | string | 是 | 完整条件原文，不简化成单一类别 |
| `formulation` | string/null | 否 | 剂型条件 |
| `route` | string/null | 否 | 给药途径条件 |
| `strength` | string/null | 否 | 强度条件 |
| `population_limits` | string/null | 否 | 年龄等限制 |
| `source_evidence_id` | string | 是 | 指向 Medsafe/PHARMAC 来源 |

汇总字段 `classification_summary` 只能为 `unknown`、`single_record`、`multiple_records` 或 `requires_product_review`，不能因为存在一条 General Sale 记录就把整个成分标为 General Sale。

## 7. 新西兰商品证据 `NZProductEvidence`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---:|---|
| `schema_version` | string | 是 | 固定为 `1.0` |
| `product_id` | string | 是 | 由规范 URL 生成的稳定编号 |
| `drug_id` | string | 是 | 指向标准药品身份 |
| `product_name` | string | 是 | 商品页实际标题 |
| `ingredients_text` | string | 是 | 商品页成分原文 |
| `parsed_ingredients` | list[string] | 是 | 仅保存确定解析结果；否则为空 |
| `formulation` | string/null | 否 | 商品页明确说明的剂型 |
| `route` | string/null | 否 | 商品页明确说明的给药途径 |
| `strength` | string/null | 否 | 商品页明确说明的强度 |
| `warnings_text` | string | 是 | 商品页警示原文 |
| `uses_text` | string | 是 | 商品页一般信息/用途原文 |
| `product_url` | string | 是 | 经过域名和路径校验的真实商品 URL |
| `identity_verification_status` | enum | 是 | `exact_supported`、`ambiguous`、`unsupported` |
| `verification_method` | string | 是 | 标题精确匹配或全部成分证据匹配 |
| `source_evidence_id` | string | 是 | 指向网页快照证据 |

不保存或承诺实时库存。商品页查找失败不是药品在新西兰不存在的证明。

## 8. FAISS 文档 `MedicineRAGDocument`

### `page_content`

`page_content` 只写可用于语义召回、且不会夸大证据的文本：

```text
Medicine candidate: Loratadine
Patient-reported condition association: Allergic Rhinitis
Unique review count: 41
Evidence type: patient-review association; not a clinically verified indication.
Canonical ingredient identity: loratadine (exactly matched in local medicine records).
```

### `metadata`

| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | string | Schema 版本 |
| `document_id` | string | 稳定文档编号 |
| `relation_id` | string | 关系证据编号 |
| `drug_id` | string | 药品身份编号 |
| `source_drug_name` | string | 原始药名 |
| `normalized_condition` | string | 检索疾病标签 |
| `canonical_ingredients` | list[string] | 已核实成分 |
| `identity_status` | enum | 身份状态 |
| `is_combination` | boolean/null | 是否复方 |
| `evidence_type` | enum | 证据类型 |
| `evidence_count` | integer | 评论/证据数量 |
| `clinical_status` | enum | 临床证据状态 |
| `classification_summary` | enum | 分类汇总状态 |
| `classification_evidence_ids` | list[string] | 完整分类证据引用 |
| `nz_product_status` | enum | `verified`、`ambiguous`、`not_found`、`not_checked`、`lookup_unavailable` |
| `nz_product_ids` | list[string] | 已验证商品引用 |
| `retrieval_status` | enum | `searchable`、`searchable_with_warning`、`excluded_data_quality` |
| `warning_codes` | list[string] | 不确定性和审核原因 |
| `source_dataset` | string | 原始关系数据集 |
| `source_record_ids` | list[string] | 原始记录追踪 |
| `build_id` | string | 索引构建批次 |

## 9. 分级输出策略（不属于 Schema 的事实字段）

| 条件 | 允许行为 |
|---|---|
| `retrieval_status=searchable`，身份未知 | 可以展示“数据集检索候选”，不声称成分或本地商品 |
| `identity_status=exact_unique`，无商品证据 | 可以展示原药名和已确认成分，不生成具体商品链接 |
| `nz_product_status=verified` | 可以展示经过页面核对的商品名、成分和真实 URL |
| `identity_status=ambiguous` | 保留候选并说明歧义，不让模型自行选择身份 |
| `retrieval_status=excluded_data_quality` | 不进入普通检索结果，保留在质量报告中 |

没有任何一个未知字段会自动导致整条记录消失。只有明确的数据质量排除原因才设置 `excluded_data_quality`。

## 10. 真实示例：Loratadine / Allergic Rhinitis

现有文件支持以下事实：

```json
{
  "relation_id": "4135db2f6e66e998913e",
  "source_drug_name": "Loratadine",
  "canonical_ingredients": ["loratadine"],
  "identity_status": "exact_unique",
  "identity_match_methods": [
    "medsafe_ingredient_exact",
    "pharmac_ingredient_exact"
  ],
  "normalized_condition": "Allergic Rhinitis",
  "evidence_type": "patient_review_association",
  "evidence_count": 41,
  "clinical_status": "patient_reported_unverified",
  "classification_summary": "requires_product_review",
  "nz_product_status": "not_checked",
  "retrieval_status": "searchable_with_warning"
}
```

这里“成分身份精确匹配”和“疾病关联未经临床验证”可以同时成立。现有分类包含多种条件，不能把 Loratadine 的所有制剂统一描述成 General Sale。

## 11. 数据迁移规则

1. 复用现有清洗结果，不重新处理 21 万条评论正文。
2. `pair_id` 继续作为关系稳定 ID。
3. 原 `medicine` 映射到 `source_drug_name`，不直接映射成成分。
4. 原 `condition` 映射到 `source_condition`；保守清洗结果进入 `normalized_condition`。
5. 原 `rag_eligible=false` 不直接迁移为不可检索；根据质量原因生成 `retrieval_status`。
6. 新西兰名称匹配只填充身份字段，不提升临床证据等级。
7. 分类资料逐条保存，不压缩丢失条件。
8. 商品证据只来自成功解析和核对的真实页面，不由模型写入已验证字段。
9. 所有输出顺序稳定，并保存输入校验值、Schema 版本和构建批次。

## 12. 实施前验收条件

- 每个字段有唯一、无歧义的定义。
- 每个非空字段都能追溯到输入文件、网页或确定性处理规则。
- 未知值保持 null、空列表或明确的 `unknown/not_checked` 状态。
- 关系证据、药品身份、分类证据和商品证据不会互相替代。
- 没有单一总开关导致部分信息完整的药品全部不可见。
- 复方药、多分类记录和一对多商品关系不会在汇总中丢失。
- Schema 通过评审后，再编写迁移脚本和重建候选 FAISS；旧索引保留用于回退。
