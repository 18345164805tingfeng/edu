# 系统架构

## 1. 上下文

```mermaid
flowchart LR
    Files["本地文件与监听目录"] --> Core["knowledge-core API"]
    Admin["知识库管理界面"] --> Core
    Tutor["学科助教"] --> Core
    Pet["桌面宠物"] --> Core
    MAIC["OpenMAIC"] --> Core
    Core --> PG["PostgreSQL\n权威业务状态"]
    Core --> Store["本地对象存储\n原件与标准化产物"]
    Core --> QD["Qdrant\n派生检索索引"]
    Core --> Models["本地模型服务\nEmbedding / Reranker"]
```

## 2. 逻辑组件

| 组件 | 职责 | 禁止承担 |
|---|---|---|
| API | 鉴权、校验、幂等、资源接口 | 文档重解析等长任务 |
| Library | 文档、版本、文件和资产管理 | 向量检索 |
| Taxonomy | 学科、课程、单元、知识点与关系 | 自动生成最终课程 |
| Ingestion | 哈希、解析、分类建议、任务编排 | 直接发布未经确认的资料 |
| Indexing | 分块、Embedding、索引版本、同步 | 保存唯一正文副本 |
| Retrieval | 过滤、召回、融合、重排、引用 | 生成助教最终回答 |
| Context | 生成有证据边界的上下文包 | 长期持有完整聊天状态 |
| Learning | 事件、作答、掌握度和复习 | 助教人格 |
| Integration | OpenMAIC、MCP、目录同步适配 | 绕过核心服务访问数据库 |
| Worker | 领取并执行后台任务 | 暴露公网接口 |

## 3. 依赖方向

依赖始终从外向内：

```text
API / Worker / Integrations
        ↓
Application Services
        ↓
Domain Model + Ports
        ↓
PostgreSQL / Qdrant / Docling / Ollama Adapters
```

领域层不能导入 FastAPI、SQLAlchemy、Qdrant Client 或具体模型 SDK。解析器、向量库、对象存储和模型服务都通过端口接口替换。

## 4. 运行进程

第一版包含两个自有进程：

- `knowledge-api`：短请求、检索、管理接口。
- `knowledge-worker`：解析、OCR、分类、分块、Embedding、重建。

依赖服务：

- `postgres`：业务数据、任务队列、检索审计。
- `qdrant`：Dense/Sparse 向量及过滤载荷。
- `ollama` 或兼容服务：模型推理；可运行在宿主机。

第一版模型端口只配置回环地址上的本地服务，不实现云模型适配器或失败后的云端回退。第一版操作者和学习者固定为 `local_owner`，暂不增加多用户鉴权层。

## 5. 一致性模型

跨 PostgreSQL 与 Qdrant 不使用分布式事务，采用 Outbox：

1. PostgreSQL 事务写入 chunk/版本状态及 `outbox_events`。
2. 索引 Worker 消费事件并更新 Qdrant。
3. 成功后记录 `index_operations` 并确认事件。
4. 失败可安全重试；Qdrant upsert 以 `chunk_id` 保证幂等。
5. 只有当前索引版本完整时，文档版本才标记为 `published`。

## 6. 扩展边界

- 新解析器实现 `DocumentParser`。
- 新向量库实现 `SearchIndex`。
- 新 Embedding 模型实现 `EmbeddingProvider`。
- OpenMAIC 只通过 REST/MCP 获取 `context package` 并回写学习事件。
- 助教定义保存在上层；核心只认识 `client_id`、访问范围与能力。
