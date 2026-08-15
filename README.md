# knowledge-core

`knowledge-core` 是一个本地优先、API 优先的个人知识与学习状态服务。

它负责管理电子文档的完整生命周期、组织多学科知识空间、提供可引用的混合检索，并保存跨助教共享的学习记录。OpenMAIC、普通聊天助教、桌面宠物和管理界面都是它的客户端。

当前仓库已完成 M1 可靠文档库，下一阶段进入 M2 多学科检索，设计入口见 [docs/design/README.md](docs/design/README.md)。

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
- 本地路径导入 API、幂等入队和 PostgreSQL 任务租约
- SHA-256 内容寻址存储与重复内容复用
- 逻辑文档及不可变首版本创建
- 纯文本与 Docling 文档解析器适配
- Markdown、结构化 JSON、可定位块和校验 manifest 的原子化存储
- 导入任务完成后自动创建解析任务
- 持久化任务尝试历史、租约过期保护和 dead-letter 人工重试 API
- 本地 Ollama 学科分类建议与 `local_owner` 人工确认
- 同一本地路径的未变检测、历史内容复用和不可变版本递增
- 文档版本状态机、生命周期审计及归档/恢复
- 分类确认后的 `ready_for_indexing` 交接，禁止未索引版本提前发布

## 本地启动

要求：Python 3.11+、uv、Docker Desktop。

```powershell
Copy-Item .env.example .env
$env:UV_CACHE_DIR = "$PWD\.uv-cache"
uv sync --extra documents
docker compose up -d postgres qdrant
uv run alembic upgrade head
uv run uvicorn knowledge_core.main:app --reload --host 127.0.0.1 --port 8100
```

另开一个终端启动后台 Worker：

```powershell
cd G:\edu
$env:UV_CACHE_DIR = "$PWD\.uv-cache"
uv run knowledge-worker
```

提交本地文件导入：

```powershell
$body = @{
  source = @{ type = "local_path"; path = "G:\edu-data\inbox\book.pdf" }
  document_hint = @{ title = "示例教材" }
} | ConvertTo-Json -Depth 5

Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8100/api/v1/imports `
  -Headers @{ "Idempotency-Key" = "import-book-001" } `
  -ContentType "application/json" `
  -Body $body
```

只有 `KC_IMPORT_ROOTS` 中的文件可以导入。API 只创建任务，文件读取、内容寻址存储与解析由 Worker 完成。PDF、Office、HTML、EPUB 和图片等格式需要上面的 `documents` 可选依赖；如果只处理 Markdown/纯文本，可使用 `uv sync`。

解析产物位于 `KC_DATA_DIR/normalized/<document-version>/<parser-config-hash>/`，包含 `document.md`、`document.json`、`blocks.jsonl` 和带内容哈希的 `manifest.json`。单文件大小与页数分别受 `KC_MAX_IMPORT_SIZE_BYTES` 和 `KC_MAX_PARSE_PAGES` 限制。

查看 dead-letter 任务及重新入队：

```powershell
Invoke-RestMethod "http://127.0.0.1:8100/api/v1/jobs?status=dead_letter"
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8100/api/v1/jobs/<job-id>/retry" `
  -ContentType "application/json" `
  -Body '{"additional_attempts":1}'
```

每一次 Worker 领取都记录在 `/api/v1/jobs/<job-id>/attempts`。人工重试不会清零历史计数，而是增加允许尝试次数。

解析完成后 Worker 会调用 `KC_LOCAL_MODEL_BASE_URL` 上的本地 Ollama，默认模型为 `KC_CLASSIFICATION_MODEL=qwen3.6:latest`。系统没有云端模型回退；本地模型失败会进入任务重试。分类结果可通过以下接口审核：

```text
GET  /api/v1/documents/{document_id}/classification
POST /api/v1/documents/{document_id}/classification/confirm
GET  /api/v1/subjects
```

第一版只有一个本地学习者/操作者，确认记录固定使用 `local_owner`。

同一路径再次导入时，内容未变会返回 `unchanged` 且不重复解析；内容变化会在原逻辑文档下创建新版本。版本历史可通过 `GET /api/v1/documents/{document_id}/versions` 查询。

人工确认分类后，版本进入 `ready_for_indexing`，不会直接标为 `published`。只有 M2 的索引任务完成并通过可检索性自检后才能发布。生命周期与归档接口：

```text
GET  /api/v1/documents/{document_id}/lifecycle
POST /api/v1/documents/{document_id}/archive
POST /api/v1/documents/{document_id}/restore
```

文档列表默认排除归档项；需要管理归档内容时使用 `GET /api/v1/documents?include_archived=true`。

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

PostgreSQL 集成测试默认跳过；本地基础设施运行时可执行：

```powershell
$env:KC_RUN_INTEGRATION = "1"
uv run pytest -m integration
```

当前服务仅监听回环地址；不要在尚未加入认证前暴露到局域网。
