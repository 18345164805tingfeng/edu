# 开发进度

## M0：契约和骨架 — 完成

- FastAPI、PostgreSQL、Qdrant
- SQLAlchemy、Alembic、UUIDv7
- 健康检查和请求追踪
- Ruff、mypy、pytest

## M1：可靠文档库 — 进行中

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

下一步：

- Docling 解析器端口与适配器
- 标准化 manifest 和资产目录
- 解析失败重试与 dead-letter 管理 API
- 分类建议和人工确认
- 文档发布状态机
- 文件修改后的新版本识别
