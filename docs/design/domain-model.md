# PostgreSQL 领域模型

## 1. 标识与通用字段

- 主键统一使用 UUIDv7；数据库存储类型为 `uuid`。
- 时间统一使用 `timestamptz`，服务端按 UTC 写入。
- 用户可修改的实体包含 `created_at`、`updated_at`、`revision`。
- 软删除实体包含 `archived_at`；原件物理删除是独立管理操作。
- API 不暴露数据库自增 ID。
- 枚举第一版使用受约束 `text`，避免 PostgreSQL enum 迁移成本。

## 2. 主要实体关系

```mermaid
erDiagram
    SUBJECT ||--o{ COURSE : contains
    COURSE ||--o{ UNIT : contains
    UNIT ||--o{ CONCEPT : organizes
    CONCEPT ||--o{ CONCEPT_RELATION : source
    CONCEPT ||--o{ CONCEPT_RELATION : target
    KNOWLEDGE_SPACE ||--o{ SPACE_SCOPE : grants
    DOCUMENT ||--o{ DOCUMENT_VERSION : versions
    DOCUMENT_VERSION ||--o{ CHUNK : contains
    DOCUMENT ||--o{ DOCUMENT_ASSIGNMENT : classified_as
    COURSE ||--o{ DOCUMENT_ASSIGNMENT : receives
    CHUNK ||--o{ CHUNK_CONCEPT : discusses
    CONCEPT ||--o{ CHUNK_CONCEPT : supported_by
    LEARNER ||--o{ LEARNING_EVENT : produces
    CONCEPT ||--o{ LEARNING_EVENT : concerns
    LEARNER ||--o{ MASTERY_RECORD : owns
    CONCEPT ||--o{ MASTERY_RECORD : measures
```

## 3. 文档域

### `documents`

表示逻辑文档，例如“线性代数第五版”，不随文件修改而改变身份。

关键字段：`id`、`title`、`document_kind`、`language_codes`、`current_version_id`、`metadata jsonb`、`archived_at`。

### `document_versions`

表示某次不可变内容版本。

关键字段：

- `document_id`
- `version_number`
- `content_sha256`
- `source_file_id`
- `parser_name`、`parser_version`、`parser_config_hash`
- `status`
- `normalized_manifest_path`
- `page_count`
- `published_at`

约束：

- `unique(document_id, version_number)`
- `unique(document_id, content_sha256)`
- 已发布版本不可原位修改正文，只能创建下一版本。

### `stored_files`

表示内容寻址的物理文件。

字段：`sha256`、`size_bytes`、`mime_type`、`storage_path`、`original_filename`、`verified_at`。

`sha256` 全局唯一。多个逻辑文档或版本可以引用同一个物理文件。

### `document_sources`

保存本地来源的稳定身份：规范化绝对路径、关联逻辑文档、最后观测哈希、大小、修改时间和观测时间。同一路径的新哈希创建下一不可变版本；相同哈希只记录一次新导入观察，不复制版本。

### `chunks`

正文片段的权威记录。

关键字段：

- `document_version_id`
- `ordinal`
- `content`
- `content_sha256`
- `token_count`
- `heading_path jsonb`
- `page_start`、`page_end`
- `locator jsonb`
- `previous_chunk_id`、`next_chunk_id`
- `chunker_name`、`chunker_version`

约束：`unique(document_version_id, ordinal)`。

## 4. 分类域

### 层级

- `subjects`：数学、英语、计算机。
- `courses`：线性代数、大学英语、数据结构。
- `units`：课程内有序单元，可树形嵌套。
- `concepts`：稳定知识点，不等同于文档标题。
- `concept_relations`：`prerequisite`、`part_of`、`related`、`contrasts_with`。

### 文档归属

`document_assignments` 支持一个文档归属多个课程：

- `document_id`
- `subject_id`
- `course_id`（可空）
- `role`：`primary`、`supplementary`、`exercise`、`reference`
- `confidence`：自动建议可信度
- `confirmed_by`、`confirmed_at`

至少一个归属必须经确认，文档才能发布到正式课程空间。

`document_classification_suggestions` 保存本地模型给出的学科、课程、角色、置信度、理由、模型名和规范化结果哈希。建议状态为 `pending`、`accepted` 或 `rejected`。确认后写入 `document_assignments`；第一版 `confirmed_by` 固定为 `local_owner`。

## 5. 知识空间与访问范围

`knowledge_spaces` 类型：

- `subject`
- `course`
- `shared`
- `temporary`
- `private`

空间不复制文档，通过 `space_memberships` 关联文档、文档版本或临时材料。

客户端访问范围由 `client_grants` 表达：`client_id + space_id + capability`，能力包括 `search`、`read`、`record_learning`、`manage_documents`。

## 6. 任务和可靠事件

### `jobs`

字段包含 `job_type`、`status`、`priority`、`attempt_count`、`max_attempts`、`available_at`、`lease_owner`、`lease_expires_at`、`input jsonb`、`error jsonb`。

状态：`pending`、`running`、`succeeded`、`failed`、`cancelled`、`dead_letter`。

`job_attempts` 按 `(job_id, attempt_number)` 唯一记录每次领取的 Worker、起止时间、结果和结构化错误。租约过期的旧 attempt 标记为 `lease_expired`；旧 Worker 的迟到结果不能覆盖新租约。人工重试保留 `attempt_count`，通过增加 `max_attempts` 重新入队。

### `outbox_events`

保存必须传播到 Qdrant 或其他适配器的领域事件：`event_type`、`aggregate_id`、`payload`、`occurred_at`、`processed_at`、`attempt_count`。

### `index_revisions` 与 `index_operations`

`index_revisions` 描述一套可独立验证和切换的索引：

- `id`、`name`、`status`
- embedding/sparse/reranker 模型及版本
- chunker 配置哈希
- Qdrant collection/alias
- 期望 chunk 数、已索引数和校验结果
- `activated_at`、`retired_at`

状态：`building`、`validating`、`active`、`retired`、`failed`。

同一检索 profile 只能有一个活动 revision。新 revision 完整构建并通过评测后，通过 Qdrant alias 与 PostgreSQL 活动指针切换；失败时旧索引继续服务。

`index_operations` 记录每个 chunk 在某 revision 的 `upsert`/`delete` 结果，用于差异审计和修复。

### `retention_tombstones`

保存逻辑删除传播状态。归档只停止默认使用；物理删除请求需要依次撤销发布、清除索引、解除引用、按保留策略删除产物和原件。历史引用若因用户要求被物理删除，应返回稳定的 `source_removed` 状态，而不是指向其他版本。

## 7. 数据库约束优先

以下规则必须由数据库兜底：

- 哈希格式和文件大小有效。
- 页码及 chunk ordinal 非负。
- 掌握度位于 `[0, 1]`。
- 同一课程只能有一个同 slug 的活动知识点。
- 当前版本必须属于对应文档。
- 已归档课程不能接收新发布文档。
- 学习事件一旦接受不可更新，只能追加纠正事件。
- 被 tombstone 标记的版本不能重新发布，除非创建新的显式恢复操作。
