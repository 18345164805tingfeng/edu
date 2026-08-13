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
- 解析器端口、纯文本解析器与 Docling 适配器
- 标准化 Markdown、JSON、块级定位信息和 manifest
- 解析产物原子写入、完整性校验和配置哈希隔离
- 导入后自动创建解析任务
- 最大文件大小和最大页数资源限制

下一步：

- 解析失败重试与 dead-letter 管理 API
- 分类建议和人工确认
- 文档发布状态机
- 文件修改后的新版本识别
