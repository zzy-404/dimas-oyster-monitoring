# 水质专家知识库 v2.0 导入与验收说明

## 1. 应导入哪个文件

只将以下文件导入 Dify 水质专家知识库：

`water_quality_expert_knowledge_v2.md`

不要把`water_quality_sources_v2.md`一起导入。来源审计文件用于论文引用和人工核查，完整题录会稀释业务条目的检索排序。

建议新建知识库，不覆盖旧库：

`DI-MAS-水质专家知识库-v2`

旧`hydrometeorological_expert_knowledge.md`保留为历史版本，但不得继续连接至最终B6，因为其中包含已删除的天气API字段和未经充分限定的通用阈值。

## 2. 分段设置

正文已使用单独一行`---`分隔30个证据单元。优先使用以下设置：

- 索引方式：高质量；
- 分段方式：自定义；
- 分隔符：单独一行`---`；
- 分段重叠：0；
- 每段目标长度：保持原段，不再二次拆分；
- 清洗：只去除连续空行，不删除`[SEGMENT_ID]`、`[QUERY_TERMS]`和`[SOURCE_KEYS]`；
- 检索：多路召回加重排；
- 初始`top_k`：5；
- 初始分数阈值：0.35；
- 排序策略：使用内置权重设置，语义权重0.7、关键词权重0.3。当前Dify 1.16.0与通义插件0.0.26组合下，`gte-rerank`会返回空召回，不得用于正式实验。

若Dify 1.16界面不能把`---`识别为独立分隔符，应在导入预览中确认每个`WQ-xx`标题只属于一个分段。任何分段若同时包含两个`SEGMENT_ID`，都应回到分段设置重新处理。

## 3. 当前B6的检索兼容性

当前B6查询形式为：

`牡蛎养殖水质变化解释；temperature_c:shift；salinity_ppt:drift...`

v2正文在每段`[QUERY_TERMS]`中同时写入中文术语、JSON字段名和变化标记，能够兼容这一形式。B6 v1.5仍建议改进查询构建器，把以下已存在的窗口信息加入检索查询：

- 发生变化的核心变量；
- `change_flag`；
- `baseline_robust_z`的方向和等级；
- 核心变量均值；
- 仅在事件可见时加入`event_type`。

不得把隐藏事件写入RAG查询。

## 4. 必须在B6 v1.5修复的门控问题

知识库只在完整智能体链被调用后生效，不能修复快速路径。当前B6 v1.4主要依赖`change_flag`和`baseline_robust_z`触发水质分析；若DO长期稳定在很低水平，却被服务器错误标成`stable`且基线也建立在低值上，窗口可能走普通快速路径。

B6 v1.5应增加一个确定性水体条件触发：

- 质量合格且`dissolved_oxygen_mg_l.mean <= 2.0`时，至少进入`FULL_ANALYSIS_WATER`；
- 该规则只表示低氧水体需要复核，不直接输出个体伤害结论；
- 单点尖峰、维护窗口或质量差时仍优先进入传感器路径。

温度、盐度和pH的绝对运行边界应在探头联调与养殖预实验后冻结，不在知识库中猜测。

## 5. 检索验收查询

在Dify知识库“召回测试”中逐条运行。每条查询的前5个结果至少应包含一个目标段；首个结果最好为目标段或紧邻段。

| 编号 | 测试查询 | 必须命中的目标段 |
|---|---|---|
| Q01 | `temperature_c:shift 水温升高 十分钟窗口` | WQ-03或WQ-04 |
| Q02 | `temperature_c:shift dissolved_oxygen_mg_l:shift` | WQ-13或WQ-16 |
| Q03 | `salinity_ppt:shift 盐度下降` | WQ-05或WQ-07 |
| Q04 | `盐度18转至6或30 香港牡蛎` | WQ-06 |
| Q05 | `ph:shift pH下降 能否判断CO2酸化` | WQ-08 |
| Q06 | `pH 7.4 香港牡蛎成体阈值` | WQ-09或WQ-28 |
| Q07 | `dissolved_oxygen_mg_l:shift DO下降` | WQ-10 |
| Q08 | `DO 2 mg/L 是否安全` | WQ-11或WQ-28 |
| Q09 | `salinity_ppt:shift dissolved_oxygen_mg_l:shift compound` | WQ-12或WQ-16 |
| Q10 | `ph:shift dissolved_oxygen_mg_l:shift` | WQ-14 |
| Q11 | `freshwater_addition 盐度下降 pH变化` | WQ-19或WQ-15 |
| Q12 | `aerator_state_change DO变化` | WQ-20 |
| Q13 | `conductivity_ms_cm salinity_conductivity_inconsistent` | WQ-21 |
| Q14 | `quality_flag poor spike stuck` | WQ-22 |
| Q15 | `event_context_consistency insufficient` | WQ-23 |
| Q16 | `water_second_pass sensor_check_required` | WQ-26 |
| Q17 | `稳定窗口 无知识命中` | WQ-29 |
| Q18 | `水质智能体能否判断牡蛎疾病死亡` | WQ-00或WQ-28 |

## 6. 内容验收标准

必须全部满足：

1. 恰好30个唯一`SEGMENT_ID`，编号WQ-00至WQ-29。
2. 每段包含领域、查询词、来源键和证据层级。
3. 没有旧天气字段`precipitation_1h`、`official_alert_count`、`wind_class`等。
4. 四个核心变量与服务器JSON协议同名。
5. 电导率、盐度、TDS没有被重复计权。
6. 文献实验水平明确写成暴露条件，而不是十分钟伤害阈值。
7. pH 7.4明确限定为幼虫研究，不能外推成体阈值。
8. DO 2 mg/L明确限定为常用水体描述界线，不是个体安全或损伤线。
9. 水质初审状态只使用`normal|watch|warning|uncertain`。
10. 水质二审只使用`resolved|unresolved|sensor_check_required`。
11. 没有疾病、病原、死亡、污染来源或心率诊断结论。
12. 每个完整分段不超过RAG上下文整理器的1200字符截断上限，或至少关键结论位于前1200字符内。

本地自动检查命令：

```powershell
python tools/test_water_quality_kb_v2.py
```

## 7. 知识库ID与后续B6更新

导入完成后，Dify会生成新的知识库ID。先记录该ID，不要手工替换多个YAML文件。到B6 v1.5阶段，由构建脚本统一完成：

1. 将`水质知识检索.dataset_ids`替换为新ID；
2. 改进`water_rag_query`；
3. 加入DO低值确定性门控；
4. 保持水质初审与水质二审共用同一冻结知识库快照；
5. 在测试集和30天正式评价期间不更新知识库内容。

## 8. 版本冻结

通过召回测试后，保存以下记录：

- 知识库名称与ID；
- 文件SHA-256；
- Dify分段数量；
- 嵌入模型、排序策略、`top_k`和分数阈值；
- 18条验收查询的前5命中段；
- 冻结日期和操作者。

这些信息可写入论文补充材料，使RAG配置可复现。
