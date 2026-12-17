# DI-MAS 服务器与实验控制台

本目录保存设备数据进入个人电脑或 Jetson 后的服务器端代码。当前链路已经完成至：

- 数据底座 v0.1；
- 分钟与十分钟聚合 v0.2；
- 历史 60 分钟与长期基线 v0.3（当前策略 `baseline-pretest-0.2-independent-spans`）；
- 水质开放平台适配器 v0.4；
- `dimas.heart.edge-result.v1` 心率结果协议、严格适配器和受保护上传接口骨架；
- FastAPI 最终服务接口 v0.7；
- Vue 双视图实验控制台 v0.7。

完整服务协议见 `docs/DI-MAS_v2/最终服务接口与双视图控制台_v0.7.md`；历史、基线与 v2 装配当前协议见 `docs/DI-MAS_v2/服务器_历史基线与v2装配协议_v0.4.md`。

## 技术栈

- Python 3.10 及以上；
- SQLite 结构版本 5；
- FastAPI 与 Uvicorn；
- Vue 3、TypeScript、Vite 与 ECharts；
- Dify B6 v1.6.1 工作流 API。

Vue 只调用 `/api/v1`，不会接触 SQLite、厂商账号、厂商令牌或 Dify 密钥。个人电脑可完成全部开发与预实验，Jetson 是后续现场部署载体，不是网页开发的前置条件。

## 目录职责

```text
server/dimas_server/contracts.py          两类设备原始协议与严格解析
server/dimas_server/database.py           SQLite 初始化、事务、幂等和冲突检测
server/dimas_server/aggregation.py        一分钟对齐和十分钟聚合
server/dimas_server/context.py            历史 60 分钟、长期基线和 v2 装配
server/dimas_server/pipeline.py           聚合与上下文顺序编排
server/dimas_server/water_adapter.py      厂商字段、单位和历史报文转换
server/dimas_server/water_vendor.py       只读客户端与令牌生命周期
server/dimas_server/water_collector.py    分页补采、幂等入库和同步审计
server/dimas_server/heart_adapter.py      心率边缘结果校验、规范化和幂等入库
server/dimas_server/optical_capture_archive.py 原始光学采集清单生成与搬运复核
server/dimas_server/water_cli.py          独立水质采集进程
server/dimas_server/dify_client.py        Dify 阻塞式工作流客户端
server/dimas_server/dashboard_service.py  分析编排、仪表盘和确定性副作用
server/dimas_server/api.py                FastAPI 路由与静态站点托管
server/dimas_server/api_cli.py            正式接口服务入口
server/dimas_server/demo_cli.py           无心率的软件演示数据库生成器
server/run_dashboard_demo.ps1             无密钥演示启动脚本
server/start_dashboard_detached.py         Windows 隐藏后台演示启动器
```

## 安装与构建

在项目根目录执行：

```powershell
python -m pip install -r server/requirements.txt
Set-Location frontend
npm install
npm run build
Set-Location ..
```

`npm run build`先执行 Vue、TypeScript 和 Vite 配置类型检查，再生成 `frontend/dist`。FastAPI 检测到 `dist/index.html` 后会在根路径提供网页，API 路由仍保持更高优先级。

## 正式运行

`.env.example`只列出变量名称和非敏感默认值。当前程序不自动读取 `.env`，应由终端、部署工具或进程守护器把变量注入进程环境。

水质采集与网页接口使用两个独立长期进程：

```powershell
python -m server.dimas_server.water_cli run
python -m server.dimas_server.api_cli
```

本机联调时，将真实密钥写入已被 Git 忽略的`.env.local`，再使用联网启动脚本；脚本只把变量注入后端进程，不会把密钥发送到 Vue 前端：

```powershell
powershell -ExecutionPolicy Bypass -File server/run_dashboard_connected.ps1 `
  -PythonPath D:\python\python.exe `
  -Port 8000
```

启用心率结果上传时，还需向服务器进程注入 `DIMAS_HEART_DEVICE_ID` 和 `DIMAS_HEART_INGEST_TOKEN`。上传接口为 `POST /api/v1/ingest/heart-results`，通过 `X-DIMAS-Heart-Token` 鉴权；令牌不要写入前端、固件示例、命令行历史或日志。当前接口只接收已经完成确定性计算的 `dimas.heart.edge-result.v1`，不能把 `prox_raw` 等原始光学字段直接当作 BPM。

心率算法开始前，先对串口采集批次生成并复核原始文件清单：

```powershell
python -m server.dimas_server.optical_capture_archive create `
  <采集批次目录> `
  --capture-id <唯一批次编号> `
  --run-id <运行编号> `
  --device-id <设备编号> `
  --firmware-version <诊断日志中的固件版本> `
  --board-model <开发板型号> `
  --serial-baud 115200

python -m server.dimas_server.optical_capture_archive verify <采集批次目录>
```

`create` 只允许登记原始光学 CSV、诊断日志和汇总文件，并固定写入 `algorithm_status=not_computed`；`verify` 会在本地或 Jetson 上重新检查文件大小、行数、SHA-256、CSV 表头、八通道映射、时间范围和汇总一致性。部分通道缺失但原始文件内部一致时仍可归档为失败批次，清单复核通过只表示文件一致，不表示采集质量通过。设备编号、开发板型号和串口配置是登记信息，固件版本与通道映射必须来自诊断日志。SHA-256 不是数字签名，不能替代受控的原始目录和搬运记录。清单通过不等于已获得可信牡蛎心率。

需要关闭终端后继续运行时使用隐藏后台启动器：

```powershell
D:\python\python.exe server/start_dashboard_connected_detached.py `
  --python D:\python\python.exe `
  --port 8000
```

水质采集器也必须作为独立后台进程启动。它负责登录厂商只读接口、每 60 s 轮询并写入 SQLite；网页刷新不会替代这一步。采集器启动前，当前进程环境中必须已有 `DIMAS_WATER_ACCOUNT`、`DIMAS_WATER_PASSWORD`、`DIMAS_WATER_HOST_ID`、`DIMAS_EXPERIMENT_START`、`DIMAS_RUN_ID` 和 `DIMAS_DATABASE_PATH` 等变量，不要把密码写进前端或命令行参数。关闭终端后继续运行时使用：

```powershell
D:\python\python.exe -m server.start_water_collector_detached `
  --python D:\python\python.exe `
  --database data\dimas-live-connectivity-20260820.sqlite3 `
  --run-id live_connectivity_test_20260820 `
  --log data\live-water-collector.log
```

网页中的“刷新数据”只重新请求 FastAPI 并读取当前数据库，因此适合查看采集器已经写入的最新记录；它不会主动向厂商平台补采。网页本身还会每 30 s 自动刷新一次。若 API 后台或采集器退出，需要重新启动对应进程，而不是反复刷新浏览器。

默认网页地址：[http://127.0.0.1:8000/](http://127.0.0.1:8000/)

Dify 密钥未配置时：

- 水质卡、趋势、心率空状态、事件和历史查询照常可用；
- 真实监测与回放的“运行分析”按钮禁用；
- 健康接口明确返回 `dify_configured=false`。

## 软件演示

当前尚无可信心率数据时，可生成数据库中不含任何 BPM 的演示数据库：

```powershell
python -m server.dimas_server.demo_cli `
  --database data/dashboard-demo.sqlite3 `
  --run-id software_demo_001
```

然后启动无密钥演示服务：

```powershell
powershell -ExecutionPolicy Bypass -File server/run_dashboard_demo.ps1 `
  -PythonPath python `
  -Port 8000
```

需要关闭终端后仍保留演示服务时，可使用：

```powershell
python server/start_dashboard_detached.py D:\python\python.exe 8000
```

演示库包含 180 条脱敏合成水质记录、0 条心率记录和 1 条明确标记的回放分析。网页进入“演示回放 → 心率档案”后，服务层会按 `mode=replay` 临时生成八路合成心率序列和个体档案；这些数据不写入数据库，真实模式仍保持空状态。全部演示数据只能用于软件回归、网页验收和教师演示，不能作为论文生物学证据。

## 运行测试

```powershell
python -m unittest discover -s tests/server -t . -q
Set-Location frontend
npm test -- --run
npm run build
```

截至 2026-09-01：服务器全量回归测试 196 项全部通过，包含心率结果协议、原始光学采集清单、适配器、幂等入库和接口边界测试；联网采集脱离终端启动器已通过语法检查并在独立测试库完成历史/实时同步验证。前端 27 项测试和生产构建均已通过，生产构建不向 `frontend/src` 生成派生 JavaScript。

## 数据库查看

正式数据库路径由 `DIMAS_DATABASE_PATH` 指定，默认示例为：

```text
data/dimas.sqlite3
```

Navicat 可用 SQLite 连接直接查看。正式采集期间只做只读查询和导出，不应手工修改表内数据。水质厂商报文、网页字段和 B6 输入均通过稳定内部协议隔离，不能绕过适配器直接写表。

## 当前边界

- 水质设备重新上线后仍需完成不少于 30 分钟的连续真实轮询；
- VCNL4040 八通道稳定轮询、可信心率和信号质量算法尚未完成；服务器侧心率结果接入骨架已完成；
- 原始光学采集批次清单协议、确定性生成器和搬运后完整性复核已完成；当前历史批次尚未自动补生成清单，且清单层仍不计算 BPM；
- Dify 服务 API 已用隔离数据库完成真实调用联调，当前主控制台健康状态为`dify_configured=true`；真实监测模式仍需等待至少 6 只可信心率形成完整在线窗口；
- Jetson 进程守护和正式 5 d（当前暂拟）运行仍待现场阶段完成；最终周期以导师确认和实际记录为准。

心率可信算法形成前，网页固定显示八通道空状态，不得把模拟心率混入真实实验批次。