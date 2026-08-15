# 开发进度

## M0：契约和骨架 — 完成

- FastAPI、PostgreSQL、Qdrant
- SQLAlchemy、Alembic、UUIDv7
- 健康检查和请求追踪
- Ruff、mypy、pytest

## M1：可靠文档库 — 完成

已完成：

- 允许目录内的本地路径导入
- `Idempotency-Key` 幂等入队
- PostgreSQL `SKIP LOCKED` 任务租约
- SHA-256 流式计算
- 内容寻址原子存储
- 重复内容物理复用
- 逻辑文档和不可变首版本
- 导入、任务和文档查询 API
- 真实 PostgreSQL 纵向集成测试
- 解析器端口、纯文本解析器与 Docling 适配器
- 标准化 Markdown、JSON、块级定位信息和 manifest
- 解析产物原子写入、完整性校验和配置哈希隔离
- 导入后自动创建解析任务
- 最大文件大小和最大页数资源限制
- 持久化任务 attempt 历史和结构化错误
- dead-letter 查询、attempt 查询和人工重试 API
- 过期 Worker 完成结果的并发隔离
- 重试时恢复导入和解析领域状态
- 本地 Ollama 结构化分类适配器（默认 `qwen3.6:latest`）
- 分类建议、模型标识和结果哈希持久化
- 分类建议查询、人工确认和学科课程自动创建
- 单本地学习者 `local_owner` 决策
- 本地路径稳定身份和来源观察记录
- 同路径未变检测、历史版本复用和新内容版本递增
- 文档版本历史查询 API
- 集中式文档版本状态机和非法跃迁保护
- 人工确认后的 `ready_for_indexing` 发布交接状态
- 追加式生命周期审计事件
- 文档归档、恢复、默认可见性过滤与幂等 API

下一步：

- M2 结构感知分块
- Dense/Sparse 本地嵌入和 Qdrant 索引
- 索引可检索性自检通过后发布

M2–M4 的可执行任务、验收标准及 Gemini/Codex 协作规则见 [development-backlog.md](development-backlog.md)。
