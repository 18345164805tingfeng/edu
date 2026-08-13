# ADR-0001：PostgreSQL 作为业务事实来源

状态：Accepted

## 背景

系统将同时运行 API、解析 Worker、索引 Worker，并被 OpenMAIC、桌宠和多个助教调用。长期数据包含文档版本、课程结构、任务状态和学习事件。

## 决策

从第一版开始使用 PostgreSQL，不提供 SQLite 正式运行模式。开发、测试和生产使用相同数据库语义。

## 理由

- 多 Worker 并发领取任务需要可靠行锁和 `SKIP LOCKED`。
- Outbox、学习事件和发布流程需要稳定事务。
- JSONB、递归关系、约束和索引适合持续演进的领域模型。
- 避免原型后期从 SQLite 迁移造成的行为差异。

## 后果

- 本地部署多一个常驻服务。
- 必须提供 Docker Compose、迁移和备份工具。
- 测试需要可快速创建和销毁 PostgreSQL 数据库。
- PostgreSQL 故障时写入和正式检索服务不可用，但原始文件不会丢失。

