# 检索、引用与评测

## 1. 检索目标

检索必须同时优化：相关性、范围隔离、来源可验证性和可重复性。系统不能只返回一段看似正确的文本。

## 2. 分块

第一版使用结构感知的父子分块：

- 父块：完整章节或小节，用于补充上下文。
- 子块：用于检索，目标约 300–700 tokens。
- 标题路径作为正文前缀参与 Embedding，但原文单独保存。
- 表格、公式、代码块尽量保持整体。
- 每个子块最多跨相邻两页，并保存页码区间。
- 片段间保存前后关系，以便扩展上下文。

具体 token 阈值属于可版本化配置，必须通过评测集确定。

## 3. 索引结构

Qdrant point ID 等于 PostgreSQL `chunk.id`。载荷至少包含：

```json
{
  "document_id": "uuid",
  "document_version_id": "uuid",
  "subject_ids": ["uuid"],
  "course_ids": ["uuid"],
  "concept_ids": ["uuid"],
  "space_ids": ["uuid"],
  "visibility": "published",
  "language_codes": ["zh-CN"],
  "index_version": "bge-m3-v1"
}
```

正文权威副本保存在 PostgreSQL，Qdrant payload 可以保存预览文本，但不得成为唯一副本。

## 4. 查询流水线

1. 校验客户端对目标空间的授权。
2. 规范化查询并识别语言，不改写专有名词、公式或编号。
3. 构造强制过滤：空间、发布状态、当前文档版本。
4. 并行进行 Dense 与 Sparse/词法召回。
5. 使用 RRF 融合候选。
6. 去除近重复片段并控制单文档占比。
7. 使用跨编码 Reranker 重排。
8. 根据父块和相邻块补齐必要上下文。
9. 返回证据、来源定位和检索追踪信息。

任何时候都先过滤范围，再计算最终候选；不能召回全库后仅在应用层隐藏越界结果。

## 5. 检索接口语义

- `search`：面向人类搜索页，返回标题、摘要和高亮。
- `retrieve`：面向模型，返回有限的证据片段和引用。
- `context-packages`：冻结一次检索结果，供课堂生成或可复现实验使用。
- `read`：按文档版本和 locator 获取原文附近内容。

## 6. 引用模型

引用必须包含：

- `document_id`
- `document_version_id`
- `chunk_id`
- 文件标题
- 章节路径
- 页码区间
- 结构 locator
- 原文短摘录的哈希

页码只是展示定位，不是唯一定位；EPUB、网页和动态 Office 文档需要结构路径与 block ID。

## 7. 可重复性

每次检索记录：

- 原始查询和过滤范围
- embedding/reranker 模型版本
- chunker/index 版本
- 候选和最终分数
- 延迟与失败阶段
- 调用客户端

默认不长期保存可能敏感的完整查询正文；由本地隐私设置控制保存期限。

## 8. 离线评测集

每门试点课程至少准备：

- 20 个准确定位问题
- 10 个同义表达问题
- 5 个跨文档综合问题
- 5 个应当拒答/无资料问题
- 5 个容易串科的问题

核心指标：

- Recall@5、Recall@10
- MRR@10
- 引用定位准确率
- 学科越界率（目标为 0）
- 无依据问题的空召回正确率
- P50/P95 检索延迟

任何模型、chunker 或融合参数变更都必须跑回归评测后才能成为活动索引版本。

## 9. 索引升级

索引升级采用蓝绿方式：

1. 创建新的 `index_revision` 和独立 Qdrant collection。
2. 从 PostgreSQL 当前已发布 chunks 全量构建。
3. 对比期望数量、随机哈希采样并运行离线评测。
4. 通过后切换稳定 alias，例如 `knowledge_active`。
5. 新检索请求记录新 revision；已有 context package 保留旧快照。
6. 观察期结束后将旧 revision 标记为 retired，再按空间预算清理。

切换失败时不得把文档状态回滚或修改 chunks；恢复 alias 即可。
