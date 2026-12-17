# 生理专家知识库 v2.0 导入与验收说明

## 1. 应导入的文件

只将以下文件导入 Dify 生理专家知识库：

physiological_expert_knowledge_v2.md

不要将 physiological_sources_v2.md 一起导入。来源审计文件用于论文引用、人工核查和后续答辩，不适合作为 RAG 召回正文。

建议新建知识库：

DI-MAS-生理专家知识库-v2

旧 physiological_stress_expert_knowledge.md 保留为历史版本，但不得继续连接至最终 B6，因为其中含 pH 桥接变量、旧状态枚举、旧模式枚举和过度因果推断。

## 2. 分段设置

正文使用单独一行 --- 分隔 26 个证据单元。建议设置：

- 索引方式：高质量
- 分段方式：自定义
- 分隔符：单独一行 ---
- 分段重叠：0
- 清洗：只移除连续空行，不删除 [SEGMENT_ID]、[QUERY_TERMS]、[SOURCE_KEYS]
- 初始 top_k：4
- 分数阈值：0.35
- 排序策略：使用内置权重设置，语义权重0.7、关键词权重0.3。当前Dify 1.16.0与通义插件0.0.26组合下，`gte-rerank`会返回空召回，不得用于正式实验。

导入预览中必须确认每个 PHY-xx 只属于一个分段。如果一个分段同时含两个 SEGMENT_ID，应回到分段设置重新导入。

## 3. 与当前 B6 的兼容性

当前 B6 生理模块的输入是服务器处理后的每只牡蛎心率统计、质量字段、个体基线字段和群体触发字段。本知识库已按以下契约冻结：

- 只接收 O01 至 O08 的心率统计和质量信息。
- 不接收水质、天气、事件、设备开关或其他智能体结论。
- 初审 status 只允许 normal、watch、warning、uncertain。
- 初审 pattern 只允许 stable、group_elevated、group_depressed、mixed、insufficient_valid_individuals、unknown。
- 二审 review_status 只允许 resolved、unresolved、sensor_check_required。
- 二审 revised_pattern 只允许 stable、group_elevated、group_depressed、mixed、sensor_artifact_possible、insufficient_valid_individuals、unknown。

## 4. Dify 召回验收查询

在 Dify 知识库召回测试中逐条运行。每条查询的前 4 个结果至少应包含目标段之一。

| 编号 | 测试查询 | 必须命中的目标段 |
|---|---|---|
| Q01 | heart_rate bpm_mean robust_z abnormal_ratio 生理初审 | PHY-00 或 PHY-01 |
| Q02 | baseline_ready false 个体基线 未建立 | PHY-04 或 PHY-07 |
| Q03 | robust_z abnormal_ratio 项目门控规则 不是生物阈值 | PHY-05 |
| Q04 | valid_oyster_count 5 minimum_valid_oyster_count 6 | PHY-06 或 PHY-13 |
| Q05 | group_elevated group_direction elevated median_robust_z | PHY-10 |
| Q06 | group_depressed direction depressed 心率降低 | PHY-11 |
| Q07 | mixed 个体方向不一致 生理解释不稳定 | PHY-12 |
| Q08 | insufficient_valid_individuals missing_rate quality_flag | PHY-13 |
| Q09 | unknown schema_mismatch baseline_missing | PHY-14 |
| Q10 | status normal watch warning uncertain 输出枚举 | PHY-15 |
| Q11 | evidence_strength high moderate low | PHY-16 |
| Q12 | 心率响应 非单调 升高 降低 | PHY-17 |
| Q13 | feeding circadian individual_variability 不归因 | PHY-18 |
| Q14 | water_quality_forbidden cause_forbidden cross_domain | PHY-19 或 PHY-23 |
| Q15 | physio_second_pass review_status sensor_check_required | PHY-20 |
| Q16 | sensor_artifact_possible signal_quality bpm_spike | PHY-21 |
| Q17 | memory_candidate pending_review 人工审核 | PHY-22 |
| Q18 | no_retrieval_hit fallback uncertain | PHY-25 |

## 5. 内容验收标准

必须全部满足：

1. 恰好 26 个分段，编号 PHY-00 至 PHY-25。
2. 每段包含 SEGMENT_ID、DOMAIN、QUERY_TERMS、SOURCE_KEYS、EVIDENCE_LEVEL。
3. 每段长度不超过 1200 字符。
4. 生理初审状态只出现 normal、watch、warning、uncertain。
5. 生理初审模式只出现 stable、group_elevated、group_depressed、mixed、insufficient_valid_individuals、unknown。
6. 生理二审模式包含 sensor_artifact_possible，但不把它用于初审。
7. 不包含旧 pH 桥接逻辑、旧状态和旧模式。
8. 不包含水质、天气、疾病、死亡、污染来源或阀门状态诊断。
9. 明确说明 robust_z 和 abnormal_ratio 是项目门控规则，不是通用生物损伤阈值。
10. 明确说明群体异常比例分母是当前有效个体数。
11. 明确说明大模型不能重新计算或推翻服务器异常标记。
12. 明确说明低质量、缺失通道不能算异常。

本地自动检查命令：

python tools/test_physiological_kb_v2.py

完整测试命令：

pytest

## 6. 后续 B6 更新提醒

导入 Dify 后先记录新知识库 ID，不要手动替换多个 YAML 文件。到 B6 v1.5 阶段，由构建脚本统一完成：

1. 替换生理知识检索 dataset_ids。
2. 改进 physiological_rag_query，使查询包含 baseline_ready、abnormal_ratio、group_direction、valid_oyster_count 和主要 pattern。
3. 保持生理初审与生理二审共用同一冻结知识库快照。
4. 在正式 30 天实验和论文评估期间不再临时修改知识库正文。

## 7. 冻结记录

通过召回测试后记录：

- 知识库名称与 ID
- 文件 SHA-256
- Dify 分段数
- 嵌入模型、排序策略、top_k 和分数阈值
- 18 条验收查询的前 4 命中段
- 冻结日期和操作者
