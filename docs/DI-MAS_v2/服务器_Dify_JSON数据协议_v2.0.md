# DI-MAS服务器—Dify JSON数据协议 v2.0

## 1. 目的

本协议定义Jetson/服务器与Dify B6、基线模型和消融模型之间的唯一数据接口。所有模型必须读取同一份“当前十分钟窗口 + 当前窗口之前60分钟摘要”对象，禁止各自查询数据库、重新聚合时间窗口或使用不同字段口径。

## 2. Dify调用方式

Dify工作流使用标准“开始”节点，不使用Webhook触发器。开始节点只保留一个必填段落变量：

```text
window_payload
```

`window_payload`的值是一个完整JSON对象序列化后的字符串。采用单一入口变量是为了稳定传递8只牡蛎数组和多层质量字段，避免Dify界面变量数量过多及数组字段丢失。

服务器调用形式为：

```json
{
  "inputs": {
    "window_payload": "{\"schema_version\":\"dimas.window.v2\", ...}"
  },
  "response_mode": "blocking",
  "user": "dimas-monitor"
}
```

API地址和工作流密钥只能保存在服务器环境变量或密钥管理中，不得写入Dify导出文件、测试样例、论文附件或代码仓库。

## 3. 时间与窗口约定

- 所有机器通过NTP校时。
- 内部时间使用UTC和ISO 8601格式，例如`2026-07-20T02:00:00Z`。
- 十分钟窗口采用左闭右开区间，例如`[02:00:00Z, 02:10:00Z)`。
- `window_start`必须严格早于`window_end`，窗口时长固定600秒。
- `history_60m`固定覆盖当前窗口之前的六个完整十分钟窗口。例如当前窗口为`[02:00:00Z, 02:10:00Z)`，历史区间必须为`[01:00:00Z, 02:00:00Z)`。
- 历史序列固定六个按时间升序的槽位。缺失窗口以`null`保留位置，不得压缩序列或用未来窗口补齐。
- `generated_at`是服务器生成窗口的时间，不得替代采集时间。
- 商家原始时间、Jetson接收时间和迟到标记保存在数据库原始层，不全部塞入Dify窗口。

## 4. 顶层对象

```json
{
  "schema_version": "dimas.window.v2",
  "window_id": "tank01_20260720T020000Z",
  "run_id": "formal_30d_01",
  "tank_id": "tank01",
  "data_source": "live",
  "force_full_analysis": false,
  "generated_at": "2026-07-20T02:10:05Z",
  "window": {},
  "water_quality": {},
  "heart_rate": {},
  "history_60m": {},
  "data_quality": {},
  "event_context": {}
}
```

字段语义：

| 字段 | 类型 | 必填 | 约束 |
|---|---|---|---|
| `schema_version` | 字符串 | 是 | 固定为`dimas.window.v2` |
| `window_id` | 字符串 | 是 | 全局唯一，重试不得生成新编号 |
| `run_id` | 字符串 | 是 | 标识正式实验、预实验或测试批次 |
| `tank_id` | 字符串 | 是 | 当前固定为单缸编号`tank01` |
| `data_source` | 枚举 | 是 | `live`或`replay`，不改变判断逻辑 |
| `force_full_analysis` | 布尔值 | 是 | 只用于定向复核或演示 |
| `generated_at` | 时间 | 是 | 服务器生成窗口的UTC时间 |
| `window` | 对象 | 是 | 窗口边界和聚合规则 |
| `water_quality` | 对象 | 是 | 水质统计 |
| `heart_rate` | 对象 | 是 | 8只个体心率及群体统计 |
| `history_60m` | 对象 | 是 | 当前窗口之前六个十分钟窗口的短期趋势摘要 |
| `data_quality` | 对象 | 是 | 跨源质量和时间同步信息 |
| `event_context` | 对象 | 是 | 事件登记及可见性控制 |

## 5. 窗口对象

```json
{
  "window_start": "2026-07-20T02:00:00Z",
  "window_end": "2026-07-20T02:10:00Z",
  "duration_seconds": 600,
  "boundary": "left_closed_right_open"
}
```

`boundary`固定为`left_closed_right_open`。不同模型不得对同一窗口重新划边界。

## 6. 水质对象

四个核心变量使用相同统计结构：

```json
{
  "temperature_c": {
    "mean": 25.1,
    "min": 24.9,
    "max": 25.3,
    "std": 0.12,
    "slope_per_min": 0.01,
    "valid_count": 10,
    "expected_count": 10,
    "missing_rate": 0.0,
    "quality_flag": "good",
    "baseline_robust_z": 0.2,
    "change_flag": "stable"
  }
}
```

必备核心字段：

- `temperature_c`
- `salinity_ppt`
- `ph`
- `dissolved_oxygen_mg_l`

可选辅助字段：

- `dissolved_oxygen_saturation_pct`
- `do_probe_temperature_c`
- `conductivity_ms_cm`
- `tds_mg_l`

`quality_flag`取值为`good`、`usable`、`poor`或`missing`。`change_flag`由服务器的确定性统计程序给出，取值为`stable`、`shift`、`spike`、`drift`、`stuck`或`unknown`。`baseline_robust_z`只能依据当前窗口之前的数据计算；基线尚未建立时为`null`。

电导率和TDS不得参与独立生态风险计权，只可用于传感器一致性判断。

## 7. 心率对象

```json
{
  "expected_oyster_count": 8,
  "minimum_valid_oyster_count": 6,
  "valid_oyster_count": 8,
  "abnormal_oyster_count": 0,
  "abnormal_ratio": 0.0,
  "median_robust_z": 0.1,
  "group_direction": "stable",
  "baseline_ready": true,
  "individuals": []
}
```

`individuals`必须包含`O01`至`O08`八个对象，即使某个通道缺失也不得省略该个体：

```json
{
  "oyster_id": "O01",
  "bpm_mean": 30.4,
  "bpm_min": 28.0,
  "bpm_max": 33.0,
  "bpm_std": 1.4,
  "valid_minutes": 10,
  "expected_minutes": 10,
  "missing_rate": 0.0,
  "signal_quality": 0.91,
  "quality_flag": "good",
  "baseline_bpm": 29.8,
  "baseline_mad": 1.2,
  "deviation_pct": 2.01,
  "robust_z": 0.34,
  "direction": "stable",
  "abnormal": false
}
```

当某个通道不可用时，数值字段使用`null`，`quality_flag="missing"`，`abnormal=false`。缺失和低质量不得被当成生理异常。群体异常比例的分母是当前质量合格的有效个体数，不是固定8；但当有效个体少于6时，`baseline_ready`或生理证据有效性必须置为假，系统不得输出可靠的群体生理结论。

## 8. 历史60分钟对象

`history_60m`由服务器根据已经封存的六个历史窗口生成，不包含当前窗口，也不包含六十条原始分钟数据：

```json
{
  "history_start": "2026-07-20T01:00:00Z",
  "history_end": "2026-07-20T02:00:00Z",
  "expected_window_count": 6,
  "valid_window_count": 6,
  "coverage_ratio": 1.0,
  "history_ready": true,
  "window_ids": ["...", "...", "...", "...", "...", "..."],
  "window_end_times": [
    "2026-07-20T01:10:00Z",
    "2026-07-20T01:20:00Z",
    "2026-07-20T01:30:00Z",
    "2026-07-20T01:40:00Z",
    "2026-07-20T01:50:00Z",
    "2026-07-20T02:00:00Z"
  ],
  "water_quality": {},
  "heart_rate": {},
  "data_quality": {}
}
```

`history_ready=true`要求至少五个总体有效历史窗口。实验启动不足一小时或历史覆盖不足时仍提交六个槽位，缺失位置使用`null`，并设置`history_ready=false`；历史不足本身不得触发生理或水质异常。

每个核心水质变量使用以下结构：

```json
{
  "window_means": [6.9, 6.6, 6.3, 6.0, 5.7, 5.4],
  "valid_window_count": 6,
  "slope_per_hour": -1.5,
  "temporal_pattern": "progressive_fall",
  "consecutive_shift_windows": 4
}
```

水质`temporal_pattern`只允许`stable`、`progressive_rise`、`progressive_fall`、`persistent_shift`、`variable`和`insufficient_history`。

心率历史同时保存六个群体中位心率、群体异常比例、有效个体数，以及O01至O08各自的六点心率均值、每小时斜率和连续异常窗口数。心率`temporal_pattern`只允许`stable`、`persistent_elevated`、`persistent_depressed`、`mixed`、`recovering`和`insufficient_history`。

三个时间尺度不得混淆：当前十分钟用于即时状态，前60分钟用于短期趋势，滚动个体基线用于判断每只牡蛎相对自身长期水平的偏移。时间同步或先后出现只能作为时间关联证据，不能写成因果证明。

## 9. 数据质量对象

```json
{
  "window_valid": true,
  "water_quality_valid": true,
  "heart_rate_valid": true,
  "max_clock_skew_seconds": 1.2,
  "late_record_count": 0,
  "duplicate_record_count": 0,
  "flags": []
}
```

`flags`只允许客观技术标记，例如：

- `timestamp_gap`
- `clock_skew`
- `duplicate_records`
- `water_channel_missing`
- `heart_rate_channels_below_minimum`
- `salinity_conductivity_inconsistent`
- `probe_stuck`
- `heart_rate_signal_poor`

不得在`flags`中提前写入`hypoxia`、`stress`或`disease`等解释性标签。

## 10. 事件上下文对象

```json
{
  "present": false,
  "visible_to_agents": false,
  "event_id": null,
  "event_type": "none",
  "phase": "none",
  "event_start": null,
  "event_end": null,
  "note": ""
}
```

允许的`event_type`包括：`none`、`feeding`、`partial_water_change`、`freshwater_addition`、`aerator_state_change`、`chiller_state_change`、`filter_maintenance`、`sensor_maintenance`、`oyster_handling`和`other`。

当`visible_to_agents=false`时，入口代码不得把`event_type`、`phase`、时间或`note`写入任何大模型上下文、RAG查询或仲裁输入。此时事件对象只在Dify结果返回后由服务器与结果关联。

当`visible_to_agents=true`时，工作流可以使用事件上下文进行解释，但输出必须包含：

```json
{
  "event_context_used": true,
  "eligible_for_detection_metric": false
}
```

事件可见不能单独作为养殖风险证据。若需要在水质仍正常时进行事件解释，应同时设置`force_full_analysis=true`，并在论文中将其归入解释任务而非自动检测。

## 11. 确定性入口路由

入口代码输出以下内部路由之一：

| 路由 | 条件 | 是否调用大模型 |
|---|---|---:|
| `INPUT_ERROR` | JSON、版本、时间或核心结构无效 | 否 |
| `BASELINE_BUILDING` | 心率基线不足且没有独立水质/传感器异常 | 否 |
| `FAST_PATH_NORMAL` | 数据质量合格且无确定性异常证据 | 否 |
| `FULL_ANALYSIS_FORCED` | `force_full_analysis=true` | 是 |
| `FULL_ANALYSIS_EVENT` | 事件可见且需解释 | 是 |
| `FULL_ANALYSIS_WATER` | 核心水质变化规则触发 | 是 |
| `FULL_ANALYSIS_PHYSIO` | 至少达到预设比例的有效牡蛎心率偏移 | 是 |
| `FULL_ANALYSIS_SENSOR` | 缺失、突跳、卡死、跨源不一致或质量可疑 | 是 |
| `FULL_ANALYSIS_COMBINED` | 两类及以上证据同时触发 | 是 |

入口分支只能由确定性字段、质量标记和`force_full_analysis`控制。任何大模型自报的`confidence`不得反向控制是否进入完整分析。

当前窗口规则之外，历史就绪时还可由以下短期时间证据触发：

- 水质变量为渐进升高、渐进下降，或至少两个连续窗口保持偏移；
- 群体心率至少两个连续窗口保持升高或降低；
- 水质与心率历史条件同时成立时进入组合分析；
- `variable`、`recovering`和`insufficient_history`默认不自动触发，只能在当前证据触发或`force_full_analysis=true`时进入解释。

具体数值阈值在心率预实验和探头联调后冻结到入口代码版本中。阈值用于触发复核，不直接等同于物种伤害阈值或因果结论。

## 12. Dify精简输出

所有结束路径统一返回六个变量：

| 变量 | 类型 | 用途 |
|---|---|---|
| `window_id` | 字符串 | 与输入窗口一一对应 |
| `analysis_route` | 字符串 | 实际执行路径 |
| `status` | 字符串 | 面向用户的标准状态 |
| `summary` | 字符串 | 一至三句证据摘要 |
| `action` | 字符串 | 核查或监测建议 |
| `result_json` | 字符串 | 完整机器可读结果 |

`status`固定为：

- `normal`
- `watch`
- `warning`
- `sensor_check`
- `uncertain`
- `not_assessed`
- `input_error`

不得使用`critical`。当前单缸方法验证没有足够依据把大模型输出直接定义为紧急致死风险。

## 13. 完整结果对象

`result_json`解析后遵循`dimas.result.v1`：

```json
{
  "schema_version": "dimas.result.v1",
  "window_id": "tank01_20260720T020000Z",
  "analysis_route": "FAST_PATH_NORMAL",
  "status": "normal",
  "risk_type": "none",
  "evidence_strength": "high",
  "summary": "当前窗口数据质量合格，未触发水质、生理或传感器复核规则。",
  "action": "保持常规监测。",
  "needs_human_review": false,
  "event_context_used": false,
  "eligible_for_detection_metric": true,
  "trigger_reasons": [],
  "evidence": [],
  "agent_outputs": {},
  "memory_candidate": null,
  "processing": {
    "data_source": "live",
    "force_full_analysis": false,
    "llm_invoked": false,
    "llm_call_count": 0
  }
}
```

`risk_type`固定为`none`、`water_quality_shift`、`physiological_deviation`、`combined_anomaly`、`sensor_anomaly`或`insufficient_evidence`。

`evidence_strength`是根据证据完整性和跨源一致性形成的分级描述，取`low`、`moderate`或`high`。它不得用于入口门控，也不得被解释为统计概率。

## 14. 病例候选持久化

B6不包含知识库写入HTTP节点。服务器解析`result_json.memory_candidate`：

1. 值为`null`时不写入；
2. 非空时以`window_id`和结果版本作为幂等键追加到`pending`表或文件；
3. 重试调用只更新同一幂等记录的技术状态，不生成重复候选；
4. 人工审核后写入`verified`，并保留审核人、时间、决定和理由；
5. 主评价期间Dify检索的`verified`快照保持冻结。

## 15. 错误与重试

- 相同`window_id`重试时必须提交相同窗口内容；若内容变化，应提升修订号并保留原版本。
- Dify超时、网络失败或非200响应属于工程错误，不生成生物风险状态。
- 服务器应保存调用开始时间、结束时间、HTTP状态、Dify工作流运行编号、重试次数和最终结果。
- 阻塞调用超时后可重试，但不得因为重试而将同一窗口计为多个评价样本。
- 输入含未知顶层字段时拒绝处理，避免不同程序悄悄扩展出不一致含义。

## 16. 版本兼容

`schema_version`发生变化时必须新建Schema和工作流版本。B6 v1.6只接受`dimas.window.v2`，不对`dimas.window.v1`、旧的单心率、MySQL查询结果、Webhook字段或`production/experiment`模式做隐式兼容。旧窗口必须由服务器补算历史摘要并显式转换后才能回放。
