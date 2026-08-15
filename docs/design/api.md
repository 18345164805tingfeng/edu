# API 与集成契约

## 1. 通用规则

- 基础路径：`/api/v1`。
- JSON 字段使用 `snake_case`。
- 时间使用 RFC 3339 UTC。
- 资源 ID 使用 UUID 字符串。
- 写请求支持 `Idempotency-Key`。
- 追踪头：请求接受 `X-Request-Id`，响应始终返回该头。
- 分页使用不透明 cursor，不使用大 offset。
- 长任务返回 `202 Accepted` 和 `job_id`。

## 2. 错误格式

```json
{
  "error": {
    "code": "document_not_ready",
    "message": "Document has not been published",
    "details": {"status": "awaiting_review"},
    "request_id": "req_..."
  }
}
```

稳定错误码属于公共契约，日志堆栈不得返回客户端。

## 3. 资源组

```text
/documents             文档与版本
/imports               导入请求
/jobs                  后台任务
/subjects              学科
/courses               课程
/units                 单元
/concepts              知识点
/knowledge-spaces      检索空间
/search                人类搜索
/retrieve              模型证据检索
/context-packages      冻结证据包
/learning/events       学习事件
/learning/mastery      掌握度
/learning/reviews      复习任务
/health                 进程存活
/readiness              依赖就绪
/capabilities           当前解析器/模型/索引能力
```

## 4. 文档导入

导入本地路径：

```json
POST /api/v1/imports
{
  "source": {"type": "local_path", "path": "G:\\edu-data\\inbox\\book.pdf"},
  "document_hint": {"title": "线性代数"},
  "assignment_hints": [{"course_id": "...", "role": "primary"}]
}
```

返回 `202`：

```json
{
  "import_id": "...",
  "job_id": "...",
  "status": "pending"
}
```

## 5. 检索

```json
POST /api/v1/retrieve
{
  "query": "矩阵乘法为什么不满足交换律？",
  "scope": {
    "course_ids": ["..."],
    "include_shared": true,
    "allow_cross_subject": false
  },
  "options": {
    "top_k": 8,
    "mode": "hybrid",
    "expand_context": true
  }
}
```

响应包含 `evidence[]`、`citations[]` 和 `trace`。`trace` 只暴露模型/索引版本和耗时，不暴露内部敏感配置。

## 5.1 分类审核

- `GET /documents/{document_id}/classification`：读取当前版本的本地模型候选与已确认归属。
- `POST /documents/{document_id}/classification/confirm`：确认一个候选并创建或复用学科、课程。
- `GET /documents/{document_id}/versions`：按版本号倒序读取不可变内容版本和当前版本标记。
- `GET /documents/{document_id}/lifecycle`：读取当前状态和追加式生命周期审计事件。
- `POST /documents/{document_id}/archive`：归档逻辑文档；重复调用幂等。
- `POST /documents/{document_id}/restore`：恢复逻辑文档；重复调用幂等。
- `GET /documents?include_archived=true`：管理视图显式包含归档文档。
- `GET /subjects`：读取当前学科和课程树。

确认请求只包含 `suggestion_id`。第一版确认者固定为 `local_owner`，不接受客户端伪造学习者身份。确认后状态是 `ready_for_indexing`；模型建议和人工确认都不会绕过索引自检自行发布文档。

## 6. Context Package

Context Package 是 OpenMAIC 和助教间的稳定交接物：

```json
{
  "id": "...",
  "purpose": "lesson_generation",
  "query": "讲解矩阵乘法",
  "scope_snapshot": {},
  "evidence": [],
  "concept_ids": [],
  "retrieval_snapshot": {
    "index_version": "...",
    "embedding_model": "...",
    "reranker_model": "..."
  },
  "created_at": "..."
}
```

已生成的包不会随着索引更新而静默变化。需要新资料时创建新包。

## 7. OpenMAIC 适配

第一版不要求 OpenMAIC 理解核心数据库。适配器完成：

```text
course_id + concept_ids + learner_id
→ 创建 context package
→ 转换为 OpenMAIC requirement/document context
→ 保存外部 classroom_id 映射
→ 将 quiz/interaction 结果写成 learning events
```

OpenMAIC 失败不会回滚知识库数据；外部生成记录保存失败状态并允许重试。

## 8. 后台任务恢复

- `GET /jobs?status=dead_letter`：筛选需要人工处理的任务。
- `GET /jobs/{job_id}/attempts`：按新到旧读取每次执行结果。
- `POST /jobs/{job_id}/retry`：为 dead-letter 任务增加 1–10 次机会并重新入队。

重试接口只接受 `dead_letter` 状态；任务一旦进入 `pending`，重复请求返回 `409`。解析任务重试会同时把导入记录和文档版本恢复为 `parsing`。

## 9. MCP

MCP 第一批只读工具：

- `search_knowledge`
- `retrieve_evidence`
- `read_document_section`
- `get_course_outline`
- `get_concept_context`

写工具 `record_learning_event` 单独授权。文档删除、发布和重建不通过普通助教 MCP 暴露。
