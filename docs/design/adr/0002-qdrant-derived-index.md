# ADR-0002：Qdrant 作为可重建检索索引

状态：Accepted

## 背景

多学科中文资料需要 Dense、Sparse、元数据过滤、融合和重排。向量模型和分块策略会持续变化。

## 决策

Qdrant 保存活动检索索引；PostgreSQL 保存 chunk 正文、元数据、索引版本和同步状态。Qdrant 不保存不可替代业务事实。

## 理由

- Qdrant 对 Dense/Sparse 和过滤检索支持清晰。
- 独立索引便于蓝绿重建与模型版本切换。
- PostgreSQL 保持稳定业务模型，不被向量实现细节污染。

## 后果

- 存在跨数据库最终一致性，需要 Outbox 和修复任务。
- 本地部署增加一个服务。
- 必须实现全量重建、差异审计和活动索引原子切换。
- 若后续评测证明单 PostgreSQL/pgvector 已足够，可新增 `SearchIndex` 适配器而不改变领域层。

