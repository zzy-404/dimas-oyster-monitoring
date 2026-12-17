# 传感器可信性知识库 v2.0 导入与验收说明

## 1. 应导入的文件

只将以下文件导入Dify传感器可信性知识库：

sensor_plausibility_expert_knowledge_v2.md

不要导入`sensor_plausibility_sources_v2.md`。来源审计用于论文引用、人工核查和答辩，不应与业务分段竞争召回。

建议新建知识库：

DI-MAS-传感器可信性知识库-v2

旧`sensor_plausibility_expert_knowledge.md`保留作历史版本，但不得继续连接最终B6。旧库使用已删除字段、旧状态、任意缺失率阈值和已替换硬件，并存在过度因果归因。

## 2. 分段设置

正文使用单独一行`---`分隔30个证据单元。建议设置：

- 索引方式：高质量
- 分段方式：自定义
- 分隔符：单独一行`---`
- 分段重叠：0
- 清洗：只移除连续空行，不删除`[SEGMENT_ID]`、`[QUERY_TERMS]`、`[SOURCE_KEYS]`
- 初始`top_k`：4
- 分数阈值：0.35
- 排序策略：使用内置权重设置，语义权重0.7、关键词权重0.3。当前Dify 1.16.0与通义插件0.0.26组合下，`gte-rerank`会返回空召回，不得用于正式实验。

导入预览必须确认每个`SEN-xx`只属于一个分段；若一段内出现两个`SEGMENT_ID`，应调整分隔符后重新导入。

## 3. 与当前B6的兼容性

本库严格匹配B6 v1.4的传感器质量上下文：

- 全局只读取窗口、水质、心率有效性，最大时钟偏差、迟到数、重复数和技术flags。
- 水质通道只读取均值、有效数、期望数、缺失率、质量标记和变化标记。
- 心率通道只读取O01至O08的有效分钟、缺失率、信号质量和质量标记。
- 不读取原始波形、BPM、事件标签、维护日志或其他智能体结果。
- 状态只允许`reliable`、`suspected_fault`、`fault`、`uncertain`。
- 模式只允许`none`、`missing`、`spike`、`stuck`、`drift`、`gross_range`、`cross_sensor_inconsistency`、`heart_rate_signal_quality`、`multiple`、`unknown`。

## 4. Dify召回验收查询

逐条运行下列查询，每条前4个结果至少包含目标段之一。

| 编号 | 测试查询 | 必须命中的目标段 |
|---|---|---|
| Q01 | sensor_context data_quality water_channel_quality heart_rate_channel_quality | SEN-00或SEN-01 |
| Q02 | fault只是数据质量失败 不能定位硬件根因 | SEN-02 |
| Q03 | QARTOD gap gross_range spike flat_line multivariate | SEN-03 |
| Q04 | suspect high interest 不能自动删除 | SEN-04 |
| Q05 | signal_quality missing_rate 阈值由预实验冻结 | SEN-05或SEN-21 |
| Q06 | timestamp_gap max_clock_skew_seconds NTP | SEN-06 |
| Q07 | late_record_count duplicate_record_count | SEN-07 |
| Q08 | valid_count expected_count missing_rate 缺失不是零 | SEN-08 |
| Q09 | 水温-2至60 pH 0至14 只是粗范围 | SEN-09 |
| Q10 | 十分钟均值不能确认单点尖峰 | SEN-10 |
| Q11 | drift 不等于 calibration drift | SEN-11 |
| Q12 | probe_stuck 平线 稳定水体 | SEN-12 |
| Q13 | 多变量一致不证明真实事件 单变量不证明故障 | SEN-13 |
| Q14 | 多参数探头共享供电 API 时间戳 | SEN-14 |
| Q15 | salinity conductivity TDS 非独立 PSS-78 | SEN-15 |
| Q16 | DO浓度 DO饱和度 温盐补偿 非独立 | SEN-16 |
| Q17 | pH scale temperature compensation 海水版 | SEN-17 |
| Q18 | water_quality_valid suspect_variables 变量级阻断 | SEN-18或SEN-28 |
| Q19 | VCNL4040 TCA9548A ESP32 Jetson 8路共享链路 | SEN-19 |
| Q20 | I2C 400kHz 8路分钟采样 带宽 | SEN-20 |
| Q21 | valid_minutes heart_rate_channels_below_minimum | SEN-22 |
| Q22 | 单路心率质量差 多路同时质量差 | SEN-23 |
| Q23 | 光学串扰 树脂 运动伪影 防水窗口 | SEN-24 |
| Q24 | 海水 biofouling cleaning maintenance drift | SEN-25 |
| Q25 | reliable suspected_fault fault uncertain 状态映射 | SEN-26 |
| Q26 | missing spike stuck drift gross_range multiple 模式映射 | SEN-27 |
| Q27 | block_ecological_interpretation blocked_domains | SEN-28 |
| Q28 | observations evidence_source 人工复核 原始日志 | SEN-29 |

## 5. 内容验收标准

必须全部满足：

1. 恰好30个分段，编号`SEN-00`至`SEN-29`。
2. 每段包含`SEGMENT_ID`、`DOMAIN`、`QUERY_TERMS`、`SOURCE_KEYS`、`EVIDENCE_LEVEL`。
3. 每段长度不超过1200字符。
4. 字段和输出枚举与B6 v1.4完全一致。
5. 不含旧字段、旧状态、旧硬件和任意固定缺失率阈值。
6. 明确区分观测异常、故障级数据质量与具体硬件根因。
7. 明确盐度、电导率、TDS的非独立性。
8. 明确DO浓度、DO饱和度及补偿变量的非独立性。
9. 明确多参数水质链和8路心率链各自存在共享故障域。
10. 明确大模型不得自行设置`signal_quality`阈值或重新执行原始序列测试。
11. 明确QARTOD可疑数据可能是真实高关注事件，不得自动删除。
12. 不虚构校准步骤，不诊断生态风险、生理应激、疾病或死亡。

本地专项检查：

```powershell
python tools/test_sensor_plausibility_kb_v2.py
```

完整回归检查：

```powershell
pytest
```

## 6. B6 v1.5必须处理的字段缺口

当前只有`block_ecological_interpretation`一个布尔值，不能区分：

- 仅心率领域失效而水质仍可靠；
- 仅水质领域失效而心率仍可靠；
- 只有某个具体变量不可用。

知识库只能在摘要和`suspect_variables`中说明范围，不能修复结构。B6 v1.5建议新增：

- `blocked_domains: []`，允许`water_quality`与`physiological`；或
- `blocked_variables: []`，记录具体通道。

在字段升级前，任何核心领域达到`fault`时采用全局阻断作为安全回退。这会牺牲部分可用数据，但比让失效通道参与跨域结论更可控。

## 7. 后续B6更新顺序

知识库完成Dify召回验收后：

1. 记录新知识库ID，不直接手改多个YAML副本。
2. 由B6构建脚本统一替换传感器检索`dataset_ids`。
3. 扩充`sensor_rag_query`，使其包含关键`flags`、失效领域及主要质量模式。
4. 将单布尔门控升级为领域级或变量级门控，同时更新解析器和仲裁节点。
5. 用正常、单通道缺失、多通道共享故障、盐度电导率冲突、心率信号差和时间错位样例做回归测试。
6. 正式30天实验开始后冻结知识库、阈值和算法版本，不临时改动定义。

## 8. 冻结记录

通过召回和运行测试后记录：

- 知识库名称与ID
- 正文文件SHA-256
- Dify分段数
- 嵌入模型、排序策略、`top_k`和分数阈值
- 28条验收查询的前4命中段
- `signal_quality`、有效分钟、时钟偏差和缺失率规则版本
- 冻结日期和操作者
