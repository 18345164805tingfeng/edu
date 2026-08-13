# 学习状态模型

## 1. 原则

- 聊天记录不等于学习记录。
- 原始事件不可变，算法状态可重建。
- 全局偏好与分科能力分离。
- 不同学科可以使用不同掌握度策略。
- 模型推断不能覆盖用户明确反馈或真实作答结果。

## 2. 事件模型

`learning_events` 是追加式事实表，典型类型：

- `material_opened`
- `concept_explained`
- `question_presented`
- `answer_submitted`
- `hint_requested`
- `answer_graded`
- `self_assessment`
- `review_completed`
- `misconception_observed`

事件包含：`learner_id`、`course_id`、`concept_ids`、`source_client`、`session_id`、`occurred_at`、`payload jsonb`、`causation_id`、`correlation_id`。

`source_client` 用于区分 OpenMAIC、桌宠、普通助教和管理端。

## 3. 题目与作答

题目保存生成来源和证据：

- 来源文档/知识点
- 生成模型与提示模板版本
- 标准答案与评分规则
- 难度和题型
- 是否经过人工确认

作答保存：

- 原始答案
- 是否正确及得分
- 提示次数
- 用时
- 错误类型
- 评分器版本

生成式评分必须保留评分依据，不能只保存一个分数。

## 4. 掌握度

`mastery_records` 是物化结果：

- `learner_id`
- `concept_id`
- `score` `[0,1]`
- `confidence` `[0,1]`
- `evidence_count`
- `last_evidence_at`
- `algorithm`、`algorithm_version`
- `computed_at`

M1 可使用透明的加权规则；后续可替换为 BKT、IRT 或学科专用模型。任何算法升级都从事件流重新计算，不修改历史事件。

## 5. 复习计划

`review_tasks` 包含概念、到期时间、优先级、来源和状态。第一版采用简化间隔规则，但调度器必须通过接口隔离，以便替换为 FSRS 等算法。

桌宠只读取“今天需要复习什么”和写入完成事件，不直接调整掌握度。

## 6. 隐私

- 学习数据默认仅本机保存。
- 用户可以删除某次会话的内容，但事实纠正应保留审计事件。
- 对外模型调用前必须按配置进行内容最小化。
- 敏感课程空间可声明 `local_model_only`，禁止发送到外部模型供应商。

