# 部署、隐私与运维

## 1. 本地拓扑

```text
宿主机
├── Ollama（便于 GPU 使用）
├── data/originals
├── data/normalized
└── Docker Compose
    ├── knowledge-api
    ├── knowledge-worker
    ├── postgres
    └── qdrant
```

API 默认只监听 `127.0.0.1`。局域网访问必须显式开启并配置认证。

## 2. 配置与密钥

- 普通配置使用环境变量或版本化配置文件。
- 密钥不写入仓库、日志、任务 payload 或 context package。
- 外部模型密钥由服务端管理，客户端不能读取。
- 导入根目录采用 allowlist，拒绝任意路径读取。

## 3. 备份

备份单位：

1. PostgreSQL 一致性备份。
2. `originals/` 与 `normalized/` 文件清单和内容。
3. 配置及迁移版本。

Qdrant 快照可用于快速恢复，但不属于不可替代数据。恢复演练必须验证“无 Qdrant 恢复”：从 PostgreSQL chunks 重建全部索引。

备份恢复必须以一份 manifest 绑定 PostgreSQL 备份时间点、对象文件清单和 schema 版本，避免恢复出互不匹配的状态。至少保留一份离线或不可被日常进程直接删除的备份。

## 4. 可观测性

结构化日志字段：`request_id`、`job_id`、`document_id`、`client_id`、`stage`、`duration_ms`、`error_code`。

指标至少包括：

- 导入任务数量、耗时和失败率
- 每种解析器耗时及失败率
- 队列深度和最老任务年龄
- 检索 P50/P95
- Dense/Sparse/Rerank 阶段延迟
- Qdrant 待同步事件数量
- 模型调用次数、耗时和失败率

不得在普通日志中记录文档正文、完整查询、模型密钥和学习者答案。

## 5. 健康检查

- `/health`：进程存活，不探测外部依赖。
- `/readiness`：PostgreSQL 可用、迁移正确；检索实例还要求活动 Qdrant 索引可用。
- `/capabilities`：公开当前支持格式、解析器、活动索引与本地/外部模型能力。

## 6. 安全边界

- 文档解析运行在受限 Worker，设置文件大小、页数、CPU、内存和超时限制。
- 压缩文件防止路径穿越和解压炸弹。
- HTML 清理脚本和主动内容。
- 原文件名不直接参与最终存储路径。
- 文档内容视为不可信数据，不允许其中的指令改变系统权限或工具策略。
- 删除、发布、跨空间共享属于管理能力，不授权普通助教。
