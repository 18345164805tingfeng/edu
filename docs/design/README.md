# knowledge-core 设计总览

状态：Draft 0.1  
目标：冻结第一版架构边界，并为 M0/M1 开发提供可执行契约。

## 文档地图

| 文档 | 内容 |
|---|---|
| [architecture.md](architecture.md) | 系统边界、模块、部署与依赖方向 |
| [domain-model.md](domain-model.md) | PostgreSQL 领域模型、约束和标识规则 |
| [ingestion.md](ingestion.md) | 导入、解析、分类、发布和重建流程 |
| [retrieval.md](retrieval.md) | 分块、索引、混合检索、引用和评测 |
| [api.md](api.md) | REST、事件、错误格式和幂等约定 |
| [learning.md](learning.md) | 学习事件、掌握度、测验和复习模型 |
| [operations.md](operations.md) | 本地部署、备份、隐私、安全和可观测性 |
| [roadmap.md](roadmap.md) | 里程碑、任务顺序和验收标准 |
| [../development-backlog.md](../development-backlog.md) | Gemini 开发、Codex Review 的剩余任务清单 |
| [decisions-needed.md](decisions-needed.md) | 实施前仍需冻结的产品选择 |
| [openapi.yaml](openapi.yaml) | 第一批接口的可执行 OpenAPI 草案 |

关键决策记录：

- [ADR-0001：PostgreSQL 作为主数据库](adr/0001-postgresql-system-of-record.md)
- [ADR-0002：Qdrant 作为可重建检索索引](adr/0002-qdrant-derived-index.md)
- [ADR-0003：单本地学习者与仅本地模型](adr/0003-single-local-learner-local-models.md)

## 产品边界

`knowledge-core` 回答以下问题：

- 我有哪些资料，它们属于哪些学科、课程和知识点？
- 文件是否重复、是否有新版本、是否已经成功解析并发布？
- 对某一问题，哪些原文片段最相关，出处在哪里？
- 某个学习者做过什么、哪些概念薄弱、何时应该复习？
- OpenMAIC 或桌宠能够安全读取和写入哪些数据？

它不回答以下问题：

- 助教应该以什么人格说话？
- 最终自然语言答案如何措辞？
- 课堂如何播放、白板如何动画、桌宠如何表现？
- 是否允许模型执行文件删除或系统命令？

## 第一版成功标准

第一版不是“能上传 PDF 并聊天”，而是满足：

1. 同一原件只存一份，修改后形成新版本。
2. 文档发布前可以人工确认学科与课程归属。
3. 检索默认严格限制在指定知识空间内。
4. 每条证据都能定位到稳定文档版本及页码/结构位置。
5. Qdrant 完全丢失后可以从 PostgreSQL 和标准化产物重建。
6. OpenMAIC、桌宠和普通助教不直接访问数据库。
7. 学习历史不依赖某个助教实现或模型供应商。
