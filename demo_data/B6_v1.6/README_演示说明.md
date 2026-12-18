# B6 v1.6 连续窗口演示包

本目录中的 JSON 均直接复制自通过最终审计的 B6 v1.6 连续回放套件，没有改写数据。它们用于本人熟悉工作流和向教师展示软件方法，不能当作真实养殖实验结果。

## 一、在 Dify 中运行

1. 导入 `dify/oyster-monitoring-workflow.yml`，并打开名称为 `oyster-monitoring-workflow` 的工作流。
2. 点击“运行”，找到唯一输入变量 `window_payload`。
3. 打开一个 JSON 文件，全选其完整内容并粘贴到 `window_payload`。
4. 运行后重点查看 `analysis_route`、`status`、`risk_type`、`summary`、`action`、`trigger_reasons`和`needs_human_review`。

普通快速路径通常不到 1 秒；完整分析通常约 15 至 30 秒。大模型可能因真实冲突而在首轮和二审之间变化，但确定性入口路由、协议错误处理和传感器硬门控不应漂移。

## 二、推荐教师演示顺序

时间有限时依次展示：

1. `01_精选独立案例/01_历史充分_正常窗口.json`：说明普通窗口零模型调用。
2. `01_精选独立案例/02_DO渐进下降_观察.json`：说明前 60 分钟趋势可以触发完整分析。
3. `01_精选独立案例/05_水温与心率复合异常.json`：说明水质、生理和传感器三域协作。
4. `01_精选独立案例/06_异常后恢复_继续观察.json`：说明系统能区分历史异常与当前恢复。
5. `01_精选独立案例/07_传感器质量异常_人工复核.json`：说明二审、人工升级和防止错误生态解释。

第 5 个案例会向待审核病例知识库写入一条名称以 `待审核病例_CONT_B6_23_`开头的合成病例。演示后应在 Dify 待审核知识库中删除该测试文档，不要移动到已审核病例库。

## 三、精选独立案例

| 顺序 | 来源案例 | 预期入口 | 最近验证状态 | 典型模型调用 | 展示重点 |
| ---: | --- | --- | --- | ---: | --- |
| 1 | `C13_AFTER_DO_RECOVERY` | `FAST_PATH_NORMAL` | `normal` | 0 | 快速正常路径，不调用大模型 |
| 2 | `C08_DO_DECLINE_4` | `FULL_ANALYSIS_WATER` | `watch` | 4 | 前60分钟趋势首次触发完整水质分析 |
| 3 | `C10_DO_DECLINE_6` | `FULL_ANALYSIS_WATER` | `warning` | 4 | 当前偏离与历史下降同时存在 |
| 4 | `C15_HEART_TEMP_RISE_2` | `FULL_ANALYSIS_PHYSIO` | `warning` | 4 | 多只牡蛎相对个体基线偏离 |
| 5 | `C18_COMBINED_2` | `FULL_ANALYSIS_COMBINED` | `warning` | 4 | 水质背景与群体生理证据联合仲裁 |
| 6 | `C19_RECOVERY_1` | `FULL_ANALYSIS_COMBINED` | `watch` | 4 | 识别当前回落和心率异常比例下降 |
| 7 | `C23_SENSOR_QUALITY` | `FULL_ANALYSIS_SENSOR` | `sensor_check` | 7 | 传感器硬门控、二审、人工升级和待审病例 |
| 8 | `C25_VISIBLE_EVENT` | `FULL_ANALYSIS_EVENT` | `normal` | 4 | 可见事件进入分析但不计入异常检测指标 |
| 9 | `I02_SCHEMA_ERROR` | `INPUT_ERROR` | `input_error` | 0 | 入口协议错误，零模型调用 |

## 四、DO 连续下降与恢复剧情

按文件名前缀 01 至 07 依次运行。每个文件都自带此前 60 分钟六槽摘要，因此可以连续演示，也可以单独运行。

| 顺序 | 来源案例 | 预期入口 | 最近验证状态 | 典型模型调用 | 窗口含义 |
| ---: | --- | --- | --- | ---: | --- |
| 1 | `C07_DO_DECLINE_3` | `FAST_PATH_NORMAL` | `normal` | 0 | 下降尚未达到触发条件 |
| 2 | `C08_DO_DECLINE_4` | `FULL_ANALYSIS_WATER` | `watch` | 4 | 前60分钟渐进下降触发观察 |
| 3 | `C09_DO_DECLINE_5` | `FULL_ANALYSIS_WATER` | `warning` | 4 | 当前偏离与历史趋势叠加 |
| 4 | `C10_DO_DECLINE_6` | `FULL_ANALYSIS_WATER` | `warning` | 4 | 持续下降后的警告窗口 |
| 5 | `C11_DO_RECOVERY_1` | `FULL_ANALYSIS_WATER` | `watch` | 4 | 当前值回升但历史异常仍在窗口内 |
| 6 | `C12_DO_RECOVERY_2` | `FAST_PATH_NORMAL` | `normal` | 0 | 恢复后返回快速路径 |
| 7 | `C13_AFTER_DO_RECOVERY` | `FAST_PATH_NORMAL` | `normal` | 0 | 历史充分的稳定窗口 |

## 五、心率档案回放

网页切换到“演示回放”后进入“心率档案”，服务端会通过带有 `mode=replay` 的接口生成八只牡蛎的合成心率序列、个体基线、偏离量和信号质量。该数据用于展示八路当前值、群体偏离图、单只趋势图和质量条，不写入 SQLite，也不会覆盖真实心率档案。

回放档案中 O04 和 O07 被设置为两个方向相反的演示偏离个体，便于展示异常比例、稳健偏离和单只切换。页面会明确标注“软件演示数据”；切换到“真实监测”后仍显示未接入的空状态。

## 六、解读边界

- `expected_entry_route`是独立测试清单给出的确定性预期，不是工作流自己生成的答案。
- `verified_status`来自 2026-07-26 最终连续回放，仅用于说明最近一次验证结果。
- 合成窗口能证明输入契约、路由、智能体协作和输出协议可运行，不能证明 DO 或心率变化已经造成某种牡蛎生理效应。
- 非法输入案例应输出 `INPUT_ERROR`并保持零模型调用，这属于正确拒绝，而不是系统故障。

完整来源、哈希和最近验证结果见 `manifest.json`。
