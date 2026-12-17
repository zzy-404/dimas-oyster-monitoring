# DI-MAS 设备至 Jetson 内部原始数据协议 v0.1

## 1. 适用范围

本协议定义水质探头和 ESP32 八路心率系统进入 DI-MAS 服务器后的统一数据格式。它位于厂商接口与数据库之间，不直接提交给 Dify。厂商字段、单位和时间格式必须先由设备适配器转换，后续数据库、十分钟聚合和网页只读取本协议。

对应的机器校验文件为：

- `schemas/dimas_water_raw_v1.schema.json`
- `schemas/dimas_heart_raw_v1.schema.json`
- `schemas/dimas_heart_edge_result_v1.schema.json`
- `schemas/dimas_heart_optical_capture_manifest_v1.schema.json`

真实设备报文尚未取得时，可使用模拟适配器生成相同格式；模拟数据仅用于软件测试和演示，不作为论文中的生物学证据。

## 2. 通用约定

- 内部时间统一采用 UTC、ISO 8601 和结尾 `Z`，例如 `2026-07-27T00:00:05Z`。
- `observed_at` 是设备对应观测周期的时间，用于后续分钟归属；`received_at` 是 Jetson 收到报文的时间，只用于延迟和时钟审计。
- `record_id` 是幂等键。同一记录重试时编号和内容都必须保持不变。
- `run_id` 标识预实验或正式实验批次，`tank_id` 当前固定使用 `tank01`。
- 缺测必须使用 `null` 和对应质量标记，不得使用 `-1`、`9999`、空字符串或直接删除字段。
- 物理上可疑但可解析的有限数值仍保留，后续质量控制负责标记，不在接入层静默删除。
- `raw_payload` 保存设备原始报文，供追溯使用，不直接进入 B6 推理。
- 内部协议拒绝未知字段。协议需要新增字段时必须发布新版本。
- `dimas.heart.edge-result.v1` 是心率边缘计算结果协议，位于原始光学采样帧与 `dimas.heart.raw.v1` 之间；它不改变原始数据的审计用途。

## 3. 水质记录

### 3.1 记录语义

`dimas.water.raw.v1` 的每条记录表示多参数海水探头的一次观测。四个核心槽位为水温、盐度、pH 和溶解氧；辅助槽位包括溶解氧饱和度、溶解氧探头温度、电导率和 TDS。所有槽位必须存在，但允许使用 `null` 表示缺测。

### 3.2 示例

```json
{
  "schema_version": "dimas.water.raw.v1",
  "record_id": "water-probe-01:20260727T000005Z:1",
  "run_id": "pretest_001",
  "tank_id": "tank01",
  "device_id": "water-probe-01",
  "observed_at": "2026-07-27T00:00:05Z",
  "received_at": "2026-07-27T00:00:06Z",
  "sequence_number": 1,
  "measurements": {
    "temperature_c": 25.1,
    "salinity_ppt": 28.4,
    "ph": 8.03,
    "dissolved_oxygen_mg_l": 6.7,
    "dissolved_oxygen_saturation_pct": 91.2,
    "do_probe_temperature_c": 25.0,
    "conductivity_ms_cm": 43.8,
    "tds_mg_l": 28000.0
  },
  "quality": {
    "time_basis": "device",
    "clock_skew_seconds": 1.0,
    "flags": []
  },
  "raw_payload": {
    "vendor_temperature": "25.10"
  }
}
```

### 3.3 质量规则

- `time_basis` 取 `device` 或 `server_received`。
- 设备时间不可确认时，适配器使用 Jetson 接收时间作为 `observed_at`，并加入 `device_time_untrusted`。
- 任一核心水质值为 `null` 时，顶层质量标记必须包含 `partial_measurement`。
- 可用标记为 `partial_measurement`、`clock_skew` 和 `device_time_untrusted`。

## 4. 八路心率记录

### 4.1 记录语义

`dimas.heart.raw.v1` 的每条记录表示一个完整心率测量周期。当前约定周期为 60 秒，但协议保留 `measurement_window_seconds` 以记录真实算法设置。记录必须包含 O01 至 O08 八个牡蛎对象及 0 至 7 八个唯一物理通道；某通道不可用时仍保留其位置。

### 4.2 通道字段

- `bpm`：当前周期的心率估计值。尚未形成可信估计时为 `null`。
- `signal_quality`：0 至 1 的算法质量分数。最终计算方法需在真实波形预实验后冻结。
- `status`：取 `valid`、`low_quality` 或 `missing`。
- `flags`：通道技术标记，取 `signal_low_quality` 或 `channel_missing`。

`status="missing"` 时，`bpm` 与 `signal_quality` 必须同时为 `null`，并包含 `channel_missing`。`status="low_quality"` 时必须包含 `signal_low_quality`。算法发生实质改变时必须更新 `algorithm_version`。

### 4.3 示例

```json
{
  "schema_version": "dimas.heart.raw.v1",
  "record_id": "esp32-heart-01:20260727T000000Z:1",
  "run_id": "pretest_001",
  "tank_id": "tank01",
  "device_id": "esp32-heart-01",
  "observed_at": "2026-07-27T00:00:00Z",
  "received_at": "2026-07-27T00:01:01Z",
  "sequence_number": 1,
  "measurement_window_seconds": 60,
  "sample_rate_hz": 10.0,
  "algorithm_version": "hr-pretest-0.1",
  "channels": [
    {
      "oyster_id": "O01",
      "sensor_channel": 0,
      "bpm": 28.0,
      "signal_quality": 0.95,
      "status": "valid",
      "flags": []
    },
    {
      "oyster_id": "O02",
      "sensor_channel": 1,
      "bpm": 29.0,
      "signal_quality": 0.94,
      "status": "valid",
      "flags": []
    }
  ],
  "quality": {
    "time_basis": "device",
    "clock_skew_seconds": 1.0,
    "flags": []
  },
  "raw_payload": {
    "firmware": "esp32-pretest"
  }
}
```

上例为便于阅读只展示两个通道；实际合法报文必须同时包含 O01 至 O08 八个通道。

### 4.4 边缘结果上传边界

ESP32 和 VCNL4040 当前能够提供的是原始光学采样帧，例如 `prox_raw`、`als_raw` 和 `white_raw`。这些字段可用于硬件验收、波形保存和后续算法研究，但不能直接填写为 `bpm`，也不能直接调用心率结果上传接口。只有在边缘端完成确定性心率计算，并能说明算法版本、测量窗口、通道身份和质量状态后，才可形成 `dimas.heart.edge-result.v1`。

边缘结果协议要求一次报文保留 O01 至 O08 与物理通道 0 至 7 的一一对应关系。暂时无法计算的通道必须保留位置并使用 `status="missing"`、`bpm=null`、`signal_quality=null` 及相应标记；低质量结果不得伪装成有效结果。`signal_quality` 是质量协变量，不是准确率或统计概率，具体计算方法仍须在取得真实牡蛎波形并完成参考一致性验证后冻结。

服务器接收地址为 `POST /api/v1/ingest/heart-results`，通过请求头 `X-DIMAS-Heart-Token` 进行设备级鉴权。首次写入返回 `201`，同一 `result_id` 的相同内容重传返回 `200` 并复用首次接收时间；协议错误返回 `422`，内容冲突返回 `409`，未配置服务令牌返回 `503`。令牌只注入服务器运行环境，不写入 ESP32 固件示例、前端代码、论文或日志。

## 5. 真实设备适配要求

水质探头适配器和心率边缘结果适配器分别只承担以下职责：

1. 保存收到的原始报文。
2. 将厂商字段映射到固定字段和单位。
3. 明确设备观测时间与 Jetson 接收时间。
4. 把缺失和传输问题转换为规定的空值及质量标记。
5. 调用内部解析器完成严格校验后再写入数据库；原始光学帧不能绕过边缘结果协议直接写入心率观测表。

当前服务器已完成 `dimas.heart.edge-result.v1` 的模式文件、确定性字段适配器、幂等入库和受保护接口；这不等于真实心率算法已经完成。正式接入前仍需取得 ESP32 八路真实上传样例、稳定的通道映射、实际采样率、心率算法说明和 `signal_quality` 形成规则，并通过真实波形与参考结果的一致性验收。设备或厂商格式变化只能修改对应适配器，不得修改数据库中的稳定语义。

## 6. 原始光学采集批次清单

### 6.1 作用与边界

串口采集工具把八通道诊断流分卷保存为 `samples/part_NNN.csv`，并同时保存 `summary.json` 与 `diagnostics.log`。采集结束后，归档工具根据这三个文件生成 `manifest.json`，协议版本为 `dimas.heart.optical-capture-manifest.v1`。该清单是原始波形搬运和后续算法处理前的完整性边界，不是心率结果，也不向数据库或 B6 直接提供 BPM。

清单固定记录以下信息：

1. `capture_id`、`run_id` 和当前单缸 `tank_id`；
2. ESP32 设备编号、开发板型号、串口波特率及各自的信息来源；
3. 从诊断日志读取的固件版本和 `0:O01` 至 `7:O08` 通道映射；
4. 设备相对时间 `sample_time_us` 与服务器 UTC 接收时间的首末边界；
5. 汇总状态、原始记录数、帧号范围、各分卷文件的字节数、行数和 SHA-256；
6. `algorithm_status="not_computed"` 和 `data_semantics="raw_optical_counts_only"`。

设备编号和开发板型号当前由采集配置人员登记，不能宣称为固件自动证明的信息；固件版本和通道映射必须能在 `diagnostics.log` 中复核。清单中严禁出现 `bpm` 或 `signal_quality`，也不能把 `prox_raw`、`als_raw`、`white_raw` 解释为心率。

### 6.2 生成与搬运后复核

在项目根目录执行以下命令生成清单。示例中的编号和版本必须替换为本次真实采集登记值：

```powershell
python -m server.dimas_server.optical_capture_archive create `
  _device_tmp/vcnl4040_8ch_test_v02/captures/<采集批次目录> `
  --capture-id pretest-20260901-001 `
  --run-id pretest_001 `
  --device-id esp32-heart-01 `
  --firmware-version dimas-vcnl4040-8ch-pretest-0.2 `
  --board-model esp32-s3-devkitc-1 `
  --serial-baud 115200
```

在完整项目目录中，`_device_tmp/vcnl4040_8ch_test_v02/tools/capture_serial.py` 提供可选的 `--create-manifest` 一键流程。显式提供本次真实的 `capture_id`、`run_id`、`device_id`、`firmware_version` 和 `board_model` 后，采集器会在写完 `summary.json` 后自动生成 `manifest.json` 并在采集端复核。该流程不会覆盖非空输出目录；清单失败时保留原始批次，仍须人工处理。无论是否使用一键流程，搬运到 Jetson 后都必须再次执行 `verify`。

生成成功后，将整个采集批次目录连同 `manifest.json` 搬运到 Jetson；在 Jetson 目录中执行：

```powershell
python -m server.dimas_server.optical_capture_archive verify <采集批次目录>
```

只有出现“复核通过”才允许进入后续确定性心率算法。这里的“复核通过”只表示清单、文件和原始字段彼此一致，不表示采集质量通过；例如缺少某一路时，只要原始 CSV、诊断日志和 `summary.json` 一致，仍可归档为 `capture_status="fail"`，但不得进入心率算法。文件缺失、增加未登记文件、内容修改、CSV 表头变化、通道映射不一致、汇总行数不一致或清单声称已经计算算法时，复核必须失败。历史批次若没有可复核的固件和通道诊断日志，只能作为原始过程记录，不能事后补写成已验证的归档批次。

### 6.3 与心率结果协议的先后关系

原始采集清单和 `dimas.heart.edge-result.v1` 是两个不同阶段：前者只封存原始光学计数，后者只接收已经由确定性算法计算并经过质量判定的分钟心率结果。获得清单复核通过，不代表心率算法、牡蛎心率有效性或参考一致性通过；这些结论仍须按实验前验收方案独立验证。
