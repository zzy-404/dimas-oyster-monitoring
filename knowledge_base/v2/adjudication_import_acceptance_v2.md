# 仲裁规则知识库 v2.0 导入与验收说明

## 1. 应导入的文件

只将以下文件导入Dify仲裁规则知识库：

```text
adjudication_expert_knowledge_v2.md
```

不要导入`adjudication_sources_v2.md`。来源审计用于论文引用、答辩和人工核查，不应与业务规则竞争召回。

建议新建知识库：

```text
DI-MAS-仲裁规则知识库-v2
```

旧`adjudication_expert_knowledge.md`只保留作历史版本，不得继续连接最终B6。旧库含已删除智能体、旧状态、旧路由、旧硬件和模型自报分数阈值。

## 2. 分段与检索设置

正文以单独一行`---`分隔34个证据单元。建议设置：

- 索引方式：高质量
- 分段方式：自定义
- 分隔符：单独一行`---`
- 分段重叠：0
- 清洗：只移除连续空行，不删除`[SEGMENT_ID]`、`[QUERY_TERMS]`、`[SOURCE_KEYS]`
- `top_k`：6，与B6 v1.4仲裁检索节点一致
- 分数阈值：0.35
- 排序策略：使用内置权重设置，语义权重0.7、关键词权重0.3。当前Dify 1.16.0与通义插件0.0.26组合下，`gte-rerank`会返回空召回，不得用于正式实验。

导入预览必须确认每个`ADJ-xx`恰好属于一个分段；若同一分段出现两个`SEGMENT_ID`，应重新设置分隔符后导入。

## 3. 与B6 v1.4的兼容性

本库匹配以下当前契约：

- 首轮仲裁输入：确定性入口、三个规范化初审、整理后的仲裁RAG和冻结已审核病例RAG。
- 首轮状态：`normal|watch|warning|sensor_check|uncertain`。
- 首轮裁决状态：`final|second_pass_required|sensor_check_required|uncertain`。
- 风险类型：`none|water_quality_shift|physiological_deviation|combined_anomaly|sensor_anomaly|insufficient_evidence`。
- 冲突类型：`sensor_plausibility|water_physio|event_water|knowledge_conflict|memory_conflict`。
- 二审状态：`resolved|unresolved|sensor_check_required`。
- 最终输出使用`conflicts_resolved`和`conflicts_remaining`。
- 任何解析、结构、无依据结论、领域越界或剩余冲突均由代码保守触发或降级，知识库不能覆盖。

## 4. 固定查询的最低召回验收

B6 v1.4当前仲裁查询固定为：

```text
领域隔离证据仲裁、证据不足、传感器优先和人工复核规则
```

以该原句测试，前6个结果至少应满足：

1. 命中`ADJ-00`或`ADJ-01`之一；
2. 命中`ADJ-03`或`ADJ-04`之一；
3. 命中`ADJ-10`或`ADJ-17`之一；
4. 命中`ADJ-31`或`ADJ-33`之一；
5. 上述核心集合合计至少4段。

若固定查询只召回概述而无法覆盖确定性触发，应先调整分段索引或查询词，不要通过提高大模型自由度补偿。

## 5. 逐段召回验收查询

逐条运行下列查询，每条前6个结果至少包含目标段之一。

| 编号 | 测试查询 | 必须命中的目标段 |
|---|---|---|
| Q01 | 首轮跨域仲裁 最终仲裁 输入输出字段契约 | ADJ-00 |
| Q02 | 确定性质量规则 当前观测 历史基线 RAG 病例 事件优先级 | ADJ-01 |
| Q03 | final second_pass_required sensor_check_required uncertain 首轮矩阵 | ADJ-02 |
| Q04 | 解析失败 结构校验 unsupported_claims domain_violations 冲突触发二审 | ADJ-03 |
| Q05 | 二审unresolved conflicts_remaining 最终保守降级 | ADJ-04或ADJ-30 |
| Q06 | normal watch warning sensor_check uncertain risk_type配对 | ADJ-05 |
| Q07 | normal不等于永久健康 watch继续观察 warning结构化证据 | ADJ-06 |
| Q08 | sensor_check不是硬件损坏 uncertain证据不足 | ADJ-07 |
| Q09 | evidence_strength不是概率 不使用模型分数阈值 | ADJ-08 |
| Q10 | evidence source variable observation supports reliability | ADJ-09 |
| Q11 | block_ecological_interpretation blocked_domains blocked_variables | ADJ-10 |
| Q12 | 只有水质异常 心率未响应 water_quality_shift | ADJ-11 |
| Q13 | 只有群体心率异常 水质稳定 physiological_deviation | ADJ-12 |
| Q14 | 水质心率两域独立证据 combined_anomaly | ADJ-13 |
| Q15 | 跨域一致 相关不等于因果 时间顺序 | ADJ-14 |
| Q16 | 水质生理不一致 响应延迟 未测变量 | ADJ-15 |
| Q17 | conflicts_detected conflict_type description severity | ADJ-16 |
| Q18 | sensor_plausibility冲突 质量门控与生态结论矛盾 | ADJ-17 |
| Q19 | water_physio冲突 双领域隔离二审 | ADJ-18 |
| Q20 | event_water 可见事件与水质观测不一致 | ADJ-19 |
| Q21 | knowledge_conflict 文献条件不适用 当前数据优先 | ADJ-20 |
| Q22 | memory_conflict 冻结病例与当前窗口不一致 | ADJ-21 |
| Q23 | visible_to_agents false 隐藏事件 eligible_for_detection_metric | ADJ-22 |
| Q24 | 专家RAG召回不是事实证明 来源回指 | ADJ-23 |
| Q25 | verified已审核病例 相似模式不能复制标签 | ADJ-24 |
| Q26 | 无RAG命中 空病例 安全回退 | ADJ-25 |
| Q27 | unsupported_claims 未测变量 无依据因果 | ADJ-26 |
| Q28 | domain_violations 水质生理传感器领域越界 | ADJ-27 |
| Q29 | water_second_pass 水质二审受限简报 | ADJ-28 |
| Q30 | physiological_second_pass 生理二审 O01 O08 | ADJ-29 |
| Q31 | resolved unresolved sensor_check_required conflicts_remaining | ADJ-30 |
| Q32 | needs_human_review 异步待办 action 不自动控制 | ADJ-31 |
| Q33 | memory_candidate pending verified candidate_id 连续事件段合并 | ADJ-32 |
| Q34 | 不诊断疾病污染死亡 安全措辞 人工复核 | ADJ-33 |

## 6. 内容验收标准

必须全部满足：

1. 恰好34个分段，编号`ADJ-00`至`ADJ-33`连续且不重复。
2. 每段包含`SEGMENT_ID`、`DOMAIN`、`QUERY_TERMS`、`SOURCE_KEYS`和`EVIDENCE_LEVEL`。
3. 每段长度不超过1200字符。
4. 字段、状态、风险类型、冲突类型和二审状态与B6 v1.4一致。
5. 明确程序确定性规则高于大模型、RAG和病例。
6. 明确`evidence_strength`不是概率且不参与数值阈值触发。
7. 明确单领域异常可独立形成`watch`或`warning`。
8. 明确跨域一致不证明因果，跨域不一致不必然代表模型错误。
9. 明确隐藏事件不得进入任何智能体或检索上下文。
10. 明确RAG和已审核病例只能辅助，待审核病例不得检索或自动晋升。
11. 明确二审`unresolved`和最终剩余冲突必须保守降级。
12. 不含旧智能体、旧字段、旧状态、旧路由、旧硬件或固定模型分数阈值。
13. 不诊断疾病、病原、污染来源、毒物、死亡或未测氨氮。
14. 人工复核为异步待办，不虚构Dify内部暂停或自动处置。

本地专项检查：

```powershell
python tools/test_adjudication_kb_v2.py
```

完整回归检查：

```powershell
python -m pytest
```

## 7. B6 v1.5建议处理的三个结构缺口

### 7.1 仲裁查询过于固定

当前固定查询难以按具体冲突召回34段中的专门规则。建议让查询至少包含：

- `trigger_reasons`
- 三个初审的`status`与`pattern`
- 主要质量`flags`
- `event_context_used`
- 首轮已识别的`conflict_type`

可选方案是在首轮仲裁前使用动态通用查询，并在首轮发现冲突后增加一次按冲突类型的专门检索。任何改动都要记录额外时延和调用成本。

### 7.2 传感器门控只有全局布尔值

当前`block_ecological_interpretation`不能区分只阻断水质、只阻断心率或只阻断某个变量。建议增加：

- `blocked_domains: []`；或
- `blocked_variables: []`。

升级前保留全局阻断作为保守回退，知识库不能自行模拟不存在的字段。

### 7.3 待审病例持久化和连续段合并未统一

当前v1.4在Dify中通过HTTP写入待审核草稿本；未来可由服务器持久化并驱动网页待办。两者应统一`candidate_id`、`case_type`、`evidence_window_ids`与`review_status`，并在人工审核前按连续事件段去重或合并。不得让待审病例自动进入冻结已审核库。

验收时应确认相邻十分钟候选能够按同一连续异常段或同一登记事件归并，且合并前保留全部原始`window_id`，避免重复病例夸大样本量。

## 8. 更新B6的顺序

1. 在Dify新建并导入仲裁规则库v2，完成34条逐段召回与固定查询验收。
2. 记录新知识库ID，不直接手改多个YAML副本。
3. 由构建脚本统一替换`DATASET_IDS["adjudication"]`并重新生成最终DSL。
4. 先只替换知识库，使用构造样例回归首轮定案、五类冲突、二审未决、传感器阻断和无召回路径。
5. 再独立开发动态查询、细粒度传感器门控和病例持久化，避免一次改动过多而无法定位回归原因。
6. 正式30天实验开始前冻结DSL、知识库、阈值、模型渠道和重排设置。

## 9. 冻结记录

通过召回和运行测试后记录：

- 知识库名称与ID
- 正文文件SHA-256
- Dify分段数
- 嵌入模型、排序策略、`top_k`和分数阈值
- 固定查询与34条验收查询的前6命中段
- B6构建脚本版本和最终DSL哈希
- 待审核库ID与已审核库ID的隔离检查
- 冻结日期、操作者和任何人工修改
