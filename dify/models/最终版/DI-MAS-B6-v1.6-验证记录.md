# DI-MAS-B6 v1.6 历史一小时上下文验证记录

## 1. 验证范围

本记录验证 B6 工作流对 `dimas.window.v2` 输入协议的支持，重点检查当前十分钟窗口与其之前六个完整十分钟窗口（前 60 分钟）能否被确定性门控、领域上下文和动态检索共同使用。验证对象是论文方法验证用的 Dify 草稿工作流，不等同于真实传感器连续运行结果。

## 2. 已实现内容

1. 服务器提交协议新增 `history_60m`，固定保存六个时间槽位；缺失槽位使用 `null`，历史区间严格排除当前窗口。
2. 入口门控根据前 60 分钟的水质模式、群体心率模式和当前质量规则选择快速路径或完整分析路径；历史覆盖不足本身不构成异常。
3. 水质、生理和传感器智能体分别接收本领域历史上下文，不允许跨领域读取未经授权的历史变量。
4. 三个领域解析器在历史有效时确定性补入一条 `history_60m` 观察，保证稳定历史也能在结构化证据中留下可追溯记录。
5. 首轮和最终仲裁解析器对空动作提供中文保底值，并将 `persistent_elevated` 等时间模式枚举翻译为中文观察文本。
6. 只有历史趋势触发、当前窗口没有独立强异常证据时，终审等级确定性上限为 `watch`，避免相同回放因大模型措辞差异在 `watch` 与 `warning` 之间波动。
7. B6 节点和连线拓扑保持 v1.5.1 不变；工作流不直接查询数据库，历史摘要由服务器在入口前完成聚合。

## 3. Dify 草稿

- 应用编号：`d922f626-1d42-42d9-accb-27e82bbbc23f`
- 工作流地址：`http://127.0.0.1/app/d922f626-1d42-42d9-accb-27e82bbbc23f/workflow`
- 导入状态：`completed-with-warnings`
- 导入警告数量：0
- 当前状态：草稿，未发布
- DSL 文件：`DI-MAS-B6-v1.6-temporal-context.yml`

## 4. 端到端回归结果

使用 7 类合成回放场景，共执行 9 次。所有输入均由已归档的 `tests/归档/b6_v1_6_temporal_matrix/` 生成，不能替代真实养殖数据。

| 场景 | 预期入口 | 实际入口 | 实际状态 | 风险类型 | 大模型调用次数 |
| --- | --- | --- | --- | --- | ---: |
| 当前与前一小时均稳定 | `FAST_PATH_NORMAL` | `FAST_PATH_NORMAL` | `normal` | `none` | 0 |
| 前一小时溶解氧渐进下降（重复 2 次） | `FULL_ANALYSIS_WATER` | `FULL_ANALYSIS_WATER` | `watch` | `water_quality_shift` | 4/次 |
| 前一小时群体心率持续升高（重复 2 次） | `FULL_ANALYSIS_PHYSIO` | `FULL_ANALYSIS_PHYSIO` | `watch` | `physiological_deviation` | 4/次 |
| 前一小时升温伴心率持续升高 | `FULL_ANALYSIS_COMBINED` | `FULL_ANALYSIS_COMBINED` | `watch` | `combined_anomaly` | 4 |
| 单次盐度波动后恢复 | `FAST_PATH_NORMAL` | `FAST_PATH_NORMAL` | `normal` | `none` | 0 |
| 强制完整分析的恢复窗口 | `FULL_ANALYSIS_FORCED` | `FULL_ANALYSIS_FORCED` | `normal` | `none` | 4 |
| 历史覆盖不足 | `FAST_PATH_NORMAL` | `FAST_PATH_NORMAL` | `normal` | `none` | 0 |

机器审计结果：

- 执行成功：9/9
- 结果协议校验：9/9 符合 `dimas.result.v1`
- 结构化解析、未支持主张和领域越界：0 项
- 空摘要、空动作和英文自由文本：0 项
- 人工复核标记：9 条均为 `false`；本组场景未刻意触发人工升级分支，原有 v1.5.1 单元测试仍覆盖该分支的拓扑与输出标准化
- 历史证据进入对应领域：水质、生理、传感器领域均通过
- 重复场景结构稳定：溶解氧 2/2、心率 2/2
- 时间先后被写成未经证实因果：0 项
- 合成待审核病例残留：0 条

## 5. 可重复验证命令

```text
E:\code\anaconda\python.exe -m pytest tools -q
```

结果：`146 passed in 5.04s`。

回归结果审计命令：

```text
E:\code\anaconda\python.exe -X utf8 tools\analyze_b6_v1_6_regression.py tests\归档\b6_v1_6_regression\raw_results.json tests\归档\b6_v1_6_temporal_matrix\manifest.json schemas\dimas_result_v1.schema.json --output tests\归档\b6_v1_6_regression\validation_summary.json
```

## 6. 文件哈希

- DSL：`f57050a5fe9dac0969da1c3561ea41b6858ef3906701466e0f7ec22df2ef1e17`
- 原始回归结果：`fea6067d2c1c1a4b2f341e5ba75769d47b294043d4793e4c8c3d910b07f94b1a`
- 回归审计报告：`bfa48b45115ffa27bef5dc6fef322885f853047c4ebdf499fb9029985166fb43`

## 7. 尚未由本记录覆盖的事项

1. Jetson/服务器端仍需依据真实五合一、溶解氧和八路心率设备的原始字段生成 `dimas.window.v2`，包括十分钟窗口均值、六槽历史摘要、时间戳对齐和长期个体基线。
2. 网站历史折线图、审核待办界面和通知功能尚未实现；它们不属于本次 B6 工作流内的历史分析功能。
3. 基线模型和消融模型尚未同步改造成 v2 输入协议；后续模型比较必须让各模型使用同一份服务器生成的 v2 回放数据。
4. 本次 Dify 验证使用合成回放，不能据此宣称传感器测量准确性、牡蛎生理效应或真实养殖预警性能。
