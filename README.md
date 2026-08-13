# knowledge-core

`knowledge-core` 是一个本地优先、API 优先的个人知识与学习状态服务。

它负责管理电子文档的完整生命周期、组织多学科知识空间、提供可引用的混合检索，并保存跨助教共享的学习记录。OpenMAIC、普通聊天助教、桌面宠物和管理界面都是它的客户端。

当前仓库处于设计阶段，设计入口见 [docs/design/README.md](docs/design/README.md)。

## 核心原则

1. PostgreSQL 是业务状态的唯一事实来源。
2. 原始文件和标准化解析产物必须可长期保存。
3. Qdrant 是可删除、可重建的派生检索索引。
4. 助教配置不复制知识，助教只声明可访问的知识范围。
5. 所有回答证据都必须能定位回文档版本和原文位置。
6. 学习事件追加写入，掌握度是可重新计算的派生状态。
7. `knowledge-core` 不负责最终人格化回答和教学表现层。

## 当前实现

M0 工程骨架已经包含：

- FastAPI 应用与 `/api/v1/health`、`/api/v1/readiness`
- PostgreSQL 17 与 Qdrant 1.19 的本地 Compose
- SQLAlchemy 2 异步数据库层
- Alembic 初始迁移
- 文档、文档版本、物理文件、学科、课程、任务和 Outbox 模型
- UUIDv7 应用层标识
- 请求追踪 `X-Request-Id`
- Ruff、mypy 和 pytest 质量检查

## 本地启动

要求：Python 3.11+、uv、Docker Desktop。

```powershell
Copy-Item .env.example .env
$env:UV_CACHE_DIR = "$PWD\.uv-cache"
uv sync
docker compose up -d postgres qdrant
uv run alembic upgrade head
uv run uvicorn knowledge_core.main:app --reload --host 127.0.0.1 --port 8100
```

验证：

```powershell
Invoke-RestMethod http://127.0.0.1:8100/api/v1/health
Invoke-RestMethod http://127.0.0.1:8100/api/v1/readiness
```

开发检查：

```powershell
uv run ruff format --check src tests migrations
uv run ruff check src tests migrations
uv run mypy src
uv run pytest
```

当前服务仅监听回环地址；不要在尚未加入认证前暴露到局域网。
