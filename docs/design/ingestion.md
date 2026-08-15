# 文档导入与发布

## 1. 输入方式

第一版支持：

- API 上传单文件。
- 导入本地绝对路径；仅允许配置的导入根目录。
- 扫描 Inbox 目录。

目录实时监听延后到 M2；第一版以显式扫描避免 Windows 文件未写完时被提前处理。

## 2. 状态机

```mermaid
stateDiagram-v2
    [*] --> discovered
    discovered --> hashing
    hashing --> duplicate
    hashing --> stored
    stored --> parsing
    parsing --> failed_parse
    parsing --> classifying
    classifying --> awaiting_review
    classifying --> failed_classification
    awaiting_review --> ready_for_indexing: confirm classification
    ready_for_indexing --> indexing
    indexing --> published
    indexing --> failed_index
    failed_parse --> parsing: retry
    failed_classification --> classifying: retry
    failed_index --> indexing: retry
    published --> archived
```

`duplicate` 表示物理内容已存在，不一定意味着逻辑导入无效：用户可以选择关联到已有文档，或者创建新的逻辑文档引用同一原件。

## 3. 导入步骤

1. 校验路径、扩展名、MIME、大小和文件稳定性。
2. 流式计算 SHA-256，不把整个文件读入内存。
3. 写入内容寻址存储并二次校验哈希。
4. 创建逻辑文档或新文档版本。
5. 选择解析器并记录解析配置哈希。
6. 输出不可变 `document.json`、`document.md`、`chunks-source.jsonl` 和资产清单。
7. 生成分类建议，等待用户确认；确认后进入 `ready_for_indexing`。
8. 按结构分块并写入 PostgreSQL。
9. 生成 Dense/Sparse 表示并通过 Outbox 写入 Qdrant。
10. 执行可检索性自检，通过后发布。

人工确认只代表知识归属已确定，不代表索引可用。`ready_for_indexing` 是 M1 向 M2 的明确交接点；禁止从 `awaiting_review` 或 `ready_for_indexing` 直接跳到 `published`。每次状态迁移都写入追加式生命周期事件。

## 4. 解析器策略

定义统一结果：

```text
ParsedDocument
├── metadata
├── outline
├── blocks[]
│   ├── stable block id
│   ├── kind
│   ├── text
│   ├── page
│   └── bounding box / locator
└── assets[]
```

默认路由：

- Docling：PDF、Office、EPUB、HTML、Markdown、图片。
- MinerU：中文复杂排版、公式和表格质量不合格时的可选解析器。
- 原生文本解析：TXT、Markdown 等无需重型模型的格式。

解析器选择和回退必须记录，不能静默替换结果。

分类器只读取通过 manifest 哈希校验的标准化 Markdown 节选。第一版默认调用本机 Ollama，使用 JSON 输出并由 Pydantic 严格校验；不配置任何云端回退。建议保存模型名和结果哈希，必须由 `local_owner` 确认后才能形成正式归属。

## 5. 版本规则

- 相同路径、不同哈希：默认为同一逻辑文档的新候选版本。
- 相同路径、相同哈希：返回 `unchanged`，不创建解析和分类任务。
- 相同路径恢复为历史哈希：复用对应不可变版本并返回 `reused_version`。
- 不同路径、相同哈希：复用 `stored_files`，由用户决定逻辑归属。
- 新版本发布后，旧版本保留但退出默认检索。
- 归档是逻辑文档可见性状态，不覆盖版本处理状态；归档文档默认不参与列表与检索，恢复后可继续使用已有产物。
- 历史回答和学习记录仍引用旧版本，确保出处可回放。
- 重解析同一原件不会创建内容版本，而创建新的 `processing_revision`；选定结果后再切换当前解析产物。

## 6. 失败与恢复

- 所有阶段幂等，可从最后成功检查点重试。
- Worker 使用租约；崩溃后过期任务可被其他 Worker 领取。
- 大文件每阶段记录进度，但进度不参与业务正确性。
- 达到最大尝试次数后进入 `dead_letter`，保留结构化错误和日志关联 ID。
- 每次领取都写入独立 attempt 记录；租约过期、失败和成功历史不被后续尝试覆盖。
- 最后一次允许尝试若租约过期，任务直接进入 `dead_letter`，不会绕过上限继续领取。
- 人工重试只允许从 `dead_letter` 发起，通过增加最大尝试次数保持 attempt 编号单调。
