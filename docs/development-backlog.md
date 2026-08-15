# knowledge-core 剩余开发任务

用途：从 M1 完成点继续开发 `knowledge-core`，由 Gemini 实现、Codex Review。

基线提交：`0c0d451 feat: complete document lifecycle handoff`  
当前状态：M0、M1 已完成；M2–M4 及发布收口待开发。

剩余任务总览：

| 阶段 | 任务单元 | 目标 |
|---|---:|---|
| M2 多学科检索 | 10 | 从分块到可评测的混合检索与 Context Package |
| M3 学习状态 | 5 | 追加事件、作答、掌握度和复习计划 |
| M4 客户端集成 | 6 | 权限、OpenMAIC、MCP、桌宠和学科助教 |
| 发布收口 | 4 | 备份恢复、可观测性、安全和本地发布 |
| 合计 | 25 | 第一版本地知识与助教基础设施 |

需要用户在相应阶段提供、不能由 Gemini 自行假设的输入：

- M2.0：至少一门公式密集课程和一门普通文本课程的试点资料。
- M2.0/M2.9：每门课程的人工标注检索问题；指标阈值在基线完成后冻结。
- M4.2：实际采用的 OpenMAIC 版本、启动方式和接口契约。
- M4.4：桌宠提醒安静时段与产品交互偏好；核心仅实现中性数据接口。

## 1. 固定约束

以下约束不得在后续实现中自行改变：

1. 只支持一个本地学习者和操作者：`local_owner`。
2. 所有推理只使用本地模型；不得加入云模型、云端回退或外部模型密钥。
3. PostgreSQL 是业务状态和正文的唯一事实来源。
4. Qdrant 只是可删除、可从 PostgreSQL 重建的派生索引。
5. API、Worker 和集成客户端不能绕过服务层直接拼接领域状态。
6. OpenMAIC、MCP、桌宠和助教不能直接访问 PostgreSQL 或 Qdrant。
7. 文档分类确认后只进入 `ready_for_indexing`；索引完成并通过自检后才能进入 `published`。
8. 检索必须先在 Qdrant 查询中应用学科、课程、空间、发布状态和当前版本过滤，不能全库召回后再隐藏越界结果。
9. 每条证据必须定位到不可变 `document_version_id`、块、结构位置和页码范围。
10. 原件、标准化产物、学习事件和历史引用不得被后台任务静默覆盖。
11. 所有新长任务沿用 PostgreSQL Job 租约、attempt、dead-letter 和人工重试机制。
12. 新增跨 PostgreSQL/Qdrant 写入必须使用 Outbox，不使用分布式事务。
13. API 默认只监听回环地址；不得提前实现多用户、云部署或局域网开放。

## 2. Gemini 开发规则

每次只实现下列一个任务单元，例如只做 `M2.1`，不要顺带实现后续单元。

开始前：

1. 阅读本文件中该任务的“依赖、交付、验收”以及相关设计文档。
2. 确认工作区没有不属于自己的未提交改动；不得覆盖或回滚用户改动。
3. 将该任务状态从“待开发”改为“开发中”。

完成后：

1. 运行任务列出的测试以及第 7 节通用验证。
2. 将状态改为“待 Review”，不要改成“已验收”。
3. 更新 `docs/progress.md`，准确说明已完成和下一步。
4. 一个任务单元对应一个清晰提交；提交信息使用 `feat:`、`fix:`、`test:` 或 `docs:`。
5. 向 Codex 提供：提交哈希、变更文件、迁移编号、验证结果、已知限制和需要重点 Review 的位置。

只有 Codex Review 通过后，任务状态才能改为“已验收”。Review 若发现问题，状态改为“需修改”，由 Gemini 在原任务范围内修复。

## 3. M2：多学科检索

### M2.0 冻结检索决策和评测样本格式

状态：待开发  
依赖：M1  
相关设计：`retrieval.md`、`decisions-needed.md`

交付：

- 定义版本化的检索配置模型：chunker、Dense、Sparse、Reranker、RRF 参数。
- 定义评测数据 JSONL 格式和 Pydantic 校验器。
- 提供不包含私人资料的最小示例：准确定位、同义表达、跨文档、无资料、串科问题。
- 把试点学科、模型路径、基线后确定的 Recall/MRR/延迟阈值保留为显式配置，不伪造最终数值。
- 增加 ADR，确认本地 Embedding/Reranker 适配方式和离线运行要求。

验收：

- 无真实模型也能校验评测文件和检索配置。
- 配置哈希稳定，同一规范化配置总是得到同一 SHA-256。
- 缺字段、非法范围和重复样本 ID 会被拒绝。

### M2.1 检索领域表与迁移

状态：待开发  
依赖：M2.0

交付：

- 新增 `units`、`concepts`、`knowledge_spaces`、`space_memberships`。
- 新增 `chunks`，保存父子关系、顺序、正文、哈希、token 数、标题路径、页码和 locator。
- 新增 `index_revisions`、`index_operations`，支持 building、validating、active、retired、failed。
- 补充必要唯一约束、范围检查、外键删除策略和索引。
- 增加只读领域查询所需的 schema/service，不在此任务实现 Qdrant。

验收：

- Alembic 可从 M1 head 升级、降级并再次升级。
- `alembic check` 无漂移。
- 数据库约束覆盖 chunk ordinal、哈希、页码、revision 状态和唯一活动索引约束。
- 单元和 PostgreSQL 集成测试覆盖约束与级联行为。

### M2.2 结构感知父子分块

状态：待开发  
依赖：M2.1

交付：

- 定义不依赖 SQLAlchemy/Qdrant 的 `DocumentChunker` 端口。
- 从已校验 normalized manifest 和 blocks 生成父块、检索子块。
- 标题路径参与 embedding 文本，但权威原文独立保存。
- 表格、公式、代码尽量保持整体；保存 block locator、页码范围和前后关系。
- chunk ID、内容哈希和顺序在相同输入与相同配置下确定性稳定。
- 新增 `chunk_document` Job；只处理当前 `ready_for_indexing` 版本并支持幂等重试。

验收：

- 覆盖中文、英文、标题层级、长段落、跨页、表格/代码和空块。
- 重跑不会创建重复 chunks；配置变化不能静默覆盖旧结果。
- 解析产物哈希不匹配时拒绝分块。
- 大文本不一次性无限制载入或产生无界 chunk。

### M2.3 本地 Dense、Sparse 与 Reranker 端口

状态：待开发  
依赖：M2.0

交付：

- 定义 `EmbeddingProvider`、`SparseEmbeddingProvider`、`Reranker` 端口。
- 提供确定性的 fake adapter，供单元和集成测试使用。
- 提供本地 BGE-M3 Dense/Sparse adapter 和本地 BGE Reranker adapter；重型依赖放入独立可选依赖组。
- 模型地址只能是本机文件或明确允许的回环服务；运行时不得调用云端。
- 记录模型名、revision、维度、距离度量和规范化方式。
- 支持批处理、超时、最大输入长度和结构化错误。

验收：

- 默认测试不下载模型、不联网。
- fake adapter 覆盖维度错误、空输入、批次失败和重试。
- 本地模型 smoke test 使用独立标记，模型不存在时给出明确跳过原因。
- 配置禁止非回环 HTTP 模型地址。

### M2.4 Qdrant 索引与 Outbox 同步

状态：待开发  
依赖：M2.1、M2.2、M2.3

交付：

- 定义 `SearchIndex` 端口和 Qdrant adapter。
- 创建独立 revision collection，point ID 固定等于 PostgreSQL `chunk.id`。
- payload 包含 document/version、subject/course/concept/space、visibility、language 和 index revision。
- PostgreSQL 事务写 chunks 与 Outbox；索引 Worker 幂等消费 upsert/delete。
- `index_operations` 保存每个 revision/chunk 的执行结果和错误。
- Outbox 支持租约、重试、dead-letter、迟到 Worker 防护和积压查询。

验收：

- PostgreSQL 提交而 Qdrant 暂时不可用时不丢事件。
- 重复消费得到相同 point，不产生重复数据。
- Qdrant 成功但确认事务失败后可安全重放。
- Qdrant payload 不能成为唯一正文副本。
- PostgreSQL + Qdrant 集成测试覆盖故障恢复。

### M2.5 索引自检、发布和全量重建

状态：待开发  
依赖：M2.4

交付：

- 实现 revision 计数核对、随机哈希采样、向量维度和 payload 范围校验。
- 当前版本 chunks 全部进入目标 revision 且自检通过后，执行 `indexing -> published`。
- 发布写生命周期事件；归档文档和非当前版本不得发布。
- 实现从 PostgreSQL 和 normalized artifacts 重建空 Qdrant 的管理 Job。
- 使用 `knowledge_active` alias 做蓝绿切换；失败时旧 alias 继续服务。
- 支持 revision retired，但本阶段不自动物理删除旧 collection。

验收：

- `ready_for_indexing -> published` 直接跃迁仍被拒绝。
- 少 point、错误哈希、错误维度或错误 payload 时 revision 失败且文档不发布。
- 删除 Qdrant collection 后能完整重建并恢复 alias。
- alias 切换失败不修改已发布 chunks 或旧活动 revision。

### M2.6 强范围过滤的混合检索

状态：待开发  
依赖：M2.5

交付：

- 实现 query 校验、Dense/Sparse 并行召回、RRF、去重、单文档占比控制和 Rerank。
- Qdrant 查询阶段强制过滤空间、subject/course、`published`、当前版本和活动 revision。
- 实现父块与相邻块上下文扩展，限制最终 token/字符预算。
- 返回阶段耗时、模型/revision 版本、候选数和失败阶段，不泄露敏感配置。
- 无资料时返回空证据与稳定原因，不调用通用知识补答。

验收：

- 串科学科、归档文档、旧版本、未发布版本的召回数必须为 0。
- Dense 或 Sparse 单路失败时行为由配置明确；不得静默伪造完整成功。
- RRF 和去重使用纯函数单测覆盖边界。
- PostgreSQL/Qdrant 集成测试验证过滤发生在 Qdrant 查询中。

### M2.7 Search、Retrieve、Read 与引用

状态：待开发  
依赖：M2.6

交付：

- `POST /search`：面向管理搜索，返回标题、摘要和高亮。
- `POST /retrieve`：面向模型，返回有限证据和 trace。
- `GET /documents/{document_id}/versions/{version_id}/sections/{chunk_id}` 或等价 read API。
- 引用包含 document、version、chunk、标题路径、页码范围、locator 和短摘录哈希。
- read API 验证 chunk 属于指定不可变版本，支持有限相邻上下文。
- 更新生成 OpenAPI、设计 OpenAPI 和契约测试。

验收：

- 引用能回读并校验到权威正文。
- 非当前历史引用仍可回放，但不会进入默认检索。
- 已归档内容的直接读取策略明确，普通检索不可见。
- 所有输入有长度、top_k、预算和 scope 限制。

### M2.8 Context Package

状态：待开发  
依赖：M2.7

交付：

- 新增不可变 `context_packages` 和 evidence snapshot 模型。
- 创建接口接受 purpose、query、scope 和检索选项，冻结证据及 revision/model/chunker 快照。
- 读取接口不随当前 alias 或文档新版本变化。
- 支持 `local_owner` 的用途类型：普通问答、课程生成、测验生成、复习。
- 不保存模型密钥、内部路径或无界聊天历史。

验收：

- 索引切换、文档更新后旧 package 响应保持一致。
- package 引用的历史版本仍可校验。
- 相同 Idempotency-Key 不生成重复 package。

### M2.9 检索评测、能力接口与 M2 退出

状态：待开发  
依赖：M2.6、M2.7、M2.8

交付：

- 实现离线评测命令，输出 Recall@5/10、MRR@10、引用准确率、越界率、空召回正确率和 P50/P95。
- 保存评测配置、数据集哈希、活动 revision 和结果，不保存不必要的私人查询。
- `/capabilities` 返回解析格式、本地模型、活动 index revision 和不可用原因。
- `/readiness` 在检索功能启用时验证活动 alias/revision 可用。
- 更新 M2 运维、重建和故障排查文档。

验收：

- 学科越界率必须为 0。
- 其余阈值以 M2.0 基线后冻结的配置为准。
- 同一数据集和 revision 可重复生成结构一致的报告。
- Qdrant 从零重建演练通过后，M2 才能标记完成。

## 4. M3：学习状态

### M3.1 追加式学习事件

状态：待开发  
依赖：M2.8

交付：

- 新增固定 `local_owner` 学习者、学习会话和 `learning_events`。
- 支持设计文档列出的事件类型、concept/course、source_client、causation/correlation 和 payload。
- `POST /learning/events` 使用 Idempotency-Key；事件接受后不可更新或删除，只能追加纠正事件。
- 对 payload 使用按事件类型区分的 Pydantic schema 和大小限制。

验收：

- 多客户端事件都归入 `local_owner`，客户端不能伪造 learner ID。
- 幂等重放不重复计数。
- 数据库阻止原事件更新；纠正事件保留原因果链。

### M3.2 题目、作答与评分依据

状态：待开发  
依赖：M3.1

交付：

- 新增 questions、question evidence、attempts、grading records。
- 问题保存 context package、生成模型、提示模板版本、标准答案、rubric、难度和题型。
- 作答保存原始答案、用时、提示次数、分数、错误类型和评分器版本。
- 本地生成式评分必须保存结构化依据；规则评分优先使用确定性实现。

验收：

- 没有来源证据的问题不能标记为知识库有据生成。
- 分数范围、attempt 顺序和 evidence 外键由数据库约束。
- 评分重跑创建新 grading revision，不覆盖历史评分。

### M3.3 可解释掌握度 v1

状态：待开发  
依赖：M3.1、M3.2

交付：

- 定义纯函数 `MasteryAlgorithm` 端口和透明加权规则 v1。
- 从事件流生成 `mastery_records` 物化结果，保存 score、confidence、证据数、算法版本和时间。
- 支持按 learner/course/concept 全量重算和增量更新。
- 用户明确自评和真实作答的权重规则必须可见，模型观察不能覆盖明确事实。

验收：

- 相同有序事件流得到完全相同结果。
- 事件乱序、纠正事件、无证据和算法升级有测试。
- 删除物化表后能从事件完整重建。

### M3.4 复习调度 v1

状态：待开发  
依赖：M3.3

交付：

- 定义可替换 `ReviewScheduler`，实现简化、透明的本地间隔规则。
- 新增 `review_tasks`：concept、due_at、priority、reason、status 和来源 mastery revision。
- 提供今日复习查询、完成、跳过和重新安排 API。
- 完成行为写 learning event，由掌握度服务重新计算；桌宠不能直接改 mastery。

验收：

- 时区以 Asia/Shanghai 展示、数据库仍保存 UTC。
- 同一 mastery revision 重跑调度幂等。
- overdue、完成、跳过、无薄弱知识点和日期边界有测试。

### M3.5 学习状态重建与 M3 退出

状态：待开发  
依赖：M3.1–M3.4

交付：

- 增加学习事件导出、物化状态重建和一致性检查命令。
- 增加课程/概念掌握度、近期活动和待复习汇总 API。
- 文档化事件版本升级、隐私和备份恢复流程。
- 建立跨普通助教、OpenMAIC 模拟器和桌宠模拟器的集成测试。

验收：

- 清空 mastery/review 派生表后重建结果一致。
- 不同模拟客户端的数据归入同一学习者档案。
- 原始学习事件没有被重建流程修改。

## 5. M4：客户端集成

### M4.1 本地客户端注册与能力范围

状态：待开发  
依赖：M2.7、M3.1

交付：

- 定义本地 client：管理端、普通助教、学科助教、OpenMAIC adapter、桌宠、MCP。
- 新增 client grants，限制 knowledge space 和 search/read/record_learning/manage_documents 能力。
- 第一版使用仅回环可用的本地凭据或进程配置，不实现用户账户系统。
- 管理、发布、归档和重建能力不得授予普通助教、桌宠或只读 MCP。

验收：

- 跨空间和越权能力返回稳定 403。
- 没有 grant 时默认拒绝。
- 认证信息不进入日志、Job payload、context package 或 Git。

### M4.2 OpenMAIC Adapter

状态：待开发  
依赖：M2.8、M3.2、M4.1

交付：

- adapter 只通过 knowledge-core REST/MCP 获取 context package，不访问数据库。
- 实现 course/concept/purpose 到 OpenMAIC requirement/document context 的转换。
- 保存本地生成记录、外部 classroom ID 映射、状态和错误，支持幂等重试。
- 测验、互动和评分结果转换为 learning events。
- OpenMAIC 不可用时不回滚知识库事实。

验收：

- 使用 fake OpenMAIC server 完成契约测试，不依赖互联网。
- 重试不会创建重复课堂映射或重复学习事件。
- adapter 失败、超时、部分响应和 schema 变化有结构化错误。

### M4.3 只读 MCP 服务

状态：待开发  
依赖：M2.7、M4.1

交付：

- 暴露 `search_knowledge`、`retrieve_evidence`、`read_document_section`、`get_course_outline`、`get_concept_context`。
- 工具参数复用核心 schema、scope 和预算限制。
- MCP 只调用核心应用服务或 REST，不直接访问 PostgreSQL/Qdrant。
- 写工具默认不提供；若实现 `record_learning_event`，必须单独 grant。

验收：

- MCP 返回的引用可由 REST read API 校验。
- prompt injection 文档内容不能扩大工具权限或修改 scope。
- 普通 MCP 客户端无法归档、发布、删除或重建。

### M4.4 桌宠最小接口

状态：待开发  
依赖：M3.4、M4.1

交付：

- 今日复习摘要：数量、最高优先级概念、到期原因。
- 简短知识检索：严格 top_k、字符预算和 scope。
- 写入复习完成/跳过事件，不直接改 mastery。
- 返回中性结构化数据，不把桌宠人格、动画或 UI 放进 knowledge-core。

验收：

- 响应适合低延迟轮询并有缓存/频率限制策略。
- 桌宠不能访问未授权课程、完整私人文档或管理接口。
- 今日边界、无任务、离线模型和核心服务暂不可用有稳定结果。

### M4.5 学科助教配置与上下文装配

状态：待开发  
依赖：M2.8、M3.3、M4.1

交付：

- 助教定义只保存名称、subject/course/space scope、教学偏好和允许能力，不复制文档。
- 提供助教启动上下文：课程范围、相关 evidence、掌握度摘要和复习任务。
- 学科助教默认不可跨科检索；显式共享空间按 grant 使用。
- 最终回答和人格仍由上层客户端生成。

验收：

- 同一文档可被多个助教引用而不复制知识。
- 删除助教配置不删除文档、学习事件或 context package。
- 数学助教无法看到未共享的英语课程资料。

### M4.6 端到端客户端验收

状态：待开发  
依赖：M4.2–M4.5

交付：

- 完成本地端到端测试：导入资料 → 分类确认 → 索引发布 → 助教检索 → OpenMAIC 课堂 → 作答回写 → mastery 更新 → 桌宠复习。
- 所有外部客户端使用 fake/contract server，默认 CI 不联网。
- 增加故障场景：Qdrant 重建、模型离线、OpenMAIC 超时、Worker 崩溃和重复请求。
- 更新运行手册和客户端接入示例。

验收：

- 客户端全程不直接访问数据库。
- 重放相同请求不产生重复课堂、事件或复习任务。
- 单科范围隔离和引用可回放通过。

## 6. 发布与运维收口

### R1 本地备份、恢复和 Qdrant 灾难演练

状态：待开发  
依赖：M2.9、M3.5

- 备份 PostgreSQL、originals、normalized、配置和 schema 版本，并用 manifest 绑定时间点与文件哈希。
- Qdrant 快照只做可选加速；必须验证无 Qdrant 恢复。
- 提供 dry-run、空间检查、恢复到临时目录和完整性报告。
- 不自动覆盖当前数据，恢复操作必须显式指定目标。

### R2 可观测性和隐私检查

状态：待开发  
依赖：M4.6

- 结构化日志覆盖 request/job/document/client/stage/duration/error code。
- 指标覆盖队列、解析、模型、检索、Outbox 和 Qdrant 积压。
- 自动测试日志不包含正文、完整查询、答案、密钥或本地敏感路径。
- `/health`、`/readiness`、`/capabilities` 语义与设计一致。

### R3 安全和资源边界

状态：待开发  
依赖：M4.6

- 检查压缩路径穿越、解压炸弹、HTML 主动内容、超大输入、超时和任务取消。
- 将文档正文视为不可信数据，不能改变系统权限、模型端点或工具 scope。
- 模糊测试关键请求 schema、locator 和导入路径。
- 默认配置只监听 `127.0.0.1`，不得意外暴露局域网。

### R4 第一版本地发布

状态：待开发  
依赖：R1–R3

- 冻结迁移、OpenAPI、配置示例和依赖锁。
- 提供从空环境启动、模型准备、导入首份资料和创建首个助教的操作指南。
- 执行全量测试、真实 PostgreSQL/Qdrant 集成、离线模型 smoke、备份恢复和端到端验收。
- 标记版本并生成已知限制与升级说明。

## 7. 每个任务的通用验证

Gemini 完成任务后至少运行：

```powershell
$env:UV_CACHE_DIR = "$PWD\.uv-cache"
uv run ruff format --check src tests migrations
uv run ruff check src tests migrations
uv run mypy src
uv run pytest -q
uv run alembic upgrade head
uv run alembic check
git diff --check
```

涉及 PostgreSQL、Qdrant、Worker 或跨服务一致性时，还必须运行：

```powershell
docker compose up -d --wait
$env:KC_RUN_INTEGRATION = "1"
uv run pytest -q -m integration
```

新增迁移时必须额外验证：

1. 从上一 revision 升级到 head。
2. 从 head 降级到上一 revision。
3. 再升级到 head。
4. `alembic check` 无新操作。
5. 集成测试事务回滚后业务表无测试残留。

## 8. Codex Review 清单

Codex 对每个 Gemini 提交至少检查：

1. 是否严格限制在当前任务单元，有无提前耦合后续实现。
2. PostgreSQL 约束、事务边界、锁顺序、幂等和迁移可逆性。
3. Worker lease ownership、attempt、dead-letter 和迟到结果隔离。
4. Outbox 是否存在丢事件、重复写、确认先后顺序问题。
5. Qdrant 是否只保存派生数据，scope 是否在查询阶段强制过滤。
6. 本地模型端口是否可能访问非回环地址或发生云端回退。
7. `local_owner` 是否由服务端固定，客户端能否伪造身份。
8. 发布是否必须经过分类确认、完整索引和自检。
9. 引用是否稳定指向不可变版本及权威正文。
10. API 资源限制、错误语义、OpenAPI 和文档是否一致。
11. 测试是否包含成功、失败、重试、重复请求、并发和恢复场景。
12. 日志、错误、Job payload 和 context package 是否泄露正文或密钥。

Review 输出分级：

- P0：数据丢失、安全边界失效、跨科泄露、错误发布；必须立即修复。
- P1：并发、幂等、迁移、恢复或契约错误；合并前修复。
- P2：重要可维护性、测试缺口或性能风险；原则上本任务修复。
- P3：非阻塞改进建议，可进入后续明确任务。

## 9. 推荐执行顺序

```text
M2.0 → M2.1 → M2.2 → M2.3 → M2.4 → M2.5
     → M2.6 → M2.7 → M2.8 → M2.9
     → M3.1 → M3.2 → M3.3 → M3.4 → M3.5
     → M4.1 → M4.2/M4.3/M4.4/M4.5 → M4.6
     → R1/R2/R3 → R4
```

M4.2–M4.5 在 M4.1 验收后可以分别开发，但共享 schema 或迁移时仍应串行合并，避免迁移头分叉。
