# DI-MAS · 牡蛎养殖多智能体监测与预警系统

> **Dify 多智能体工作流 + FastAPI 数据服务 + Vue 3 可视化控制台**
> 面向牡蛎（生蚝）连续养殖的水质与个体生理信息联合监测：确定性计算负责“可信”，大模型负责“解释与仲裁”，全链路可审计、可复现。

> 说明：本项目为校级大学生创新训练项目的方法验证原型。心率硬件链路仍在验收中，当前演示使用**合成回放数据**，不构成真实生物学结论。

## 这是什么

水产养殖预警通常依赖单变量阈值，误报与滞后难以兼顾；牡蛎个体心率又难以直接用于自动预警；大语言模型擅长解释与归纳，但直接用于监测容易说不清依据。

DI-MAS 的思路是**分工**：

- **确定性代码**负责：数据校验、时间对齐、窗口聚合、滚动个体基线、质量判定、路由门控、病例准入、人工复核规则；
- **大语言模型**只在被限定的领域内负责：解释、证据归纳、跨域仲裁与生成结构化结论；
- **人**通过“待审核病例”和人工复核队列闭环：未经确认的结论不会进入已审核病例库。

输入协议 `dimas.window.v2`：十分钟窗口统计 + 此前 60 分钟六槽历史 + 滚动个体基线 + 数据质量 + 事件上下文；输出协议 `dimas.result.v1`：`analysis_route`、`status`、`risk_type`、`evidence`、`processing.llm_call_count` 等全链审计字段。

## 核心亮点

| 模块 | 内容 |
|---|---|
| 多智能体工作流 | Dify B6 v1.6.1，**43 个节点 / 54 条连线**，含 7 个大模型角色 |
| 三领域初审 | 水质、生理（个体心率）、传感器可信性，三个智能体并行，**领域隔离**（禁答跨域问题） |
| 条件二审 | 首轮仲裁无法定案时，由确定性规则触发水质/生理双领域复审，再由终审仲裁统一裁决 |
| 确定性快速路径 | 质量合格且无异常信号的窗口 **0 次大模型调用**直接返回；完整分析首轮 4 次、二审 7 次调用 |
| RAG 知识检索 | 四类 v2 知识库（水质 / 生理 / 传感器可信性 / 仲裁规则）+ 已审核病例库；待审核与已审核隔离 |
| 确定性病例准入 | 只有 `warning` 的水质/生理/复合异常才写入待审核病例；**传感器异常永不进入病例库** |
| 服务端 | FastAPI + SQLite：分钟/十分钟聚合、60 分钟历史、滚动基线、幂等落库、结果与预警/待办存储 |
| 控制台 | Vue 3 + TypeScript + Vite + ECharts：水质趋势、分析摘要、预警、人工复核待办、八通道心率档案 |
| 工程验证 | 后端 196 项回归测试；前端 27 项测试；B6 连续回放 30/30；v1.6.1 病例策略回放 4/4；服务 API 联调 5/5 |

## 系统架构

```mermaid
flowchart LR
    W[多参数水质探头<br/>温度/盐度/pH/溶解氧] --> S[服务器 FastAPI + SQLite]
    H[8 通道心率传感器<br/>VCNL4040 + ESP32] -. 待验收 .-> S
    S --> A[10 分钟聚合<br/>60 分钟历史 / 滚动基线]
    A --> P[dimas.window.v2]
    P --> B[Dify 多智能体工作流<br/>B6 v1.6.1]
    B --> R[dimas.result.v1]
    R --> S2[预警 / 人工复核 / 待审核病例]
    S2 --> C[Vue 3 控制台]
    S2 -. 人工审核 .-> V[(已审核病例库)]
```

## B6 多智能体工作流

入口由**确定性代码门控**（`DI-MAS入口门控`），按质量与信号分流：

| 路由 | 触发条件 | 大模型调用 |
|---|---|---:|
| `FAST_PATH_NORMAL` | 质量合格、无异常信号/质量标记/可见事件 | 0 |
| `BASELINE_BUILDING` | 个体基线未就绪，只观察不判定 | 0 |
| `INPUT_ERROR` | 输入协议不合法，直接拒绝 | 0 |
| `FULL_ANALYSIS_WATER` / `PHYSIO` / `SENSOR` / `COMBINED` / `EVENT` / `FORCED` | 对应领域证据或控制触发 | 4（首轮）/ 7（二审） |

完整分析链路：

1. **三领域初审**（水质 / 生理 / 传感器）并行：各自只看领域内上下文 + 对应知识库检索；
2. **首轮跨域仲裁**：综合三域结构化输出、确定性触发理由、仲裁规则与已审核病例；
3. **确定性二审触发**：解析失败、校验问题、冲突未消解、warning 无结构化证据、传感器阻断冲突等任一命中即触发；
4. **双领域二审**（水质、生理各自拿受限简报）→ **终审仲裁**；
5. **确定性病例构建器**：仅对符合准入的结论写成紧凑中文病例卡，写入待审核知识库；HTTP 写失败不影响本次分析结论。

完整 DSL 与历次验证记录见 `dify/`。

## 仓库结构

```text
.
├── dify/                          # Dify 工作流 DSL 与验证记录
│   ├── DI-MAS-B6-v1.6.1-memory-policy-hardening.yml   # 主模型（冻结版）
│   ├── models/                    # 基线模型、消融模型、历史版本
│   └── validation/                # 连续回放与版本验证记录
├── knowledge_base/v2/             # 四类 v2 知识库与来源
├── server/                        # FastAPI 数据服务（协议/聚合/上下文/Dify 调用）
│   └── dimas_server/
├── frontend/                      # Vue 3 + TypeScript + ECharts 控制台
├── schemas/                       # 数据协议 JSON Schema
├── tests/                         # 服务端回归测试与 fixtures
├── tools/                         # 工作流构建与回放分析脚本
├── docs/DI-MAS_v2/                # 协议与方法文档
├── demo_data/B6_v1.6/             # 合成回放演示包（非真实数据）
├── .env.example
└── README.md
```

## 快速开始

### 0. 准备

- Python ≥ 3.10（服务端依赖见 `server/requirements.txt`）
- Node.js ≥ 18（仅前端构建需要）
- Dify（Docker 部署；本工作流在 Dify 1.16 上验证）

### 1. Dify 工作流

1. 在 Dify 导入 `dify/DI-MAS-B6-v1.6.1-memory-policy-hardening.yml`；
2. 在 Dify 新建 4 个知识库并导入 `knowledge_base/v2/` 中的 `*_expert_knowledge_v2.md` 与 `*_sources_v2.md`；
3. **DSL 的知识检索节点仍引用作者环境中的 dataset_id**，导入后请在知识检索节点重新绑定你新建的知识库；
4. 在工作流环境变量中配置：`DIFY_SERVICE_API_BASE_URL`、`PENDING_MEMORY_DATASET_ID`（待审核病例库）、`PENDING_MEMORY_API_KEY`（Dify 知识库 API 密钥，secret）。

### 2. 服务端

```powershell
python -m pip install -r server/requirements.txt

# 复制 .env.example 为 .env.local 并按需填写：
#   DIMAS_DIFY_BASE_URL=http://127.0.0.1/v1
#   DIMAS_DIFY_API_KEY=<你的 Dify 应用 API Key>
#   DIMAS_REPLAY_MANIFEST=demo_data/B6_v1.6/manifest.json
```

生成演示数据库并启动（无需联网）：

```powershell
python -m server.dimas_server.demo_cli --database data/dashboard-demo.sqlite3 --run-id software_demo_001
powershell -ExecutionPolicy Bypass -File server/run_dashboard_demo.ps1 -PythonPath python -Port 8000
```

联网模式（会调用 Dify 工作流）：

```powershell
powershell -ExecutionPolicy Bypass -File server/run_dashboard_connected.ps1 -PythonPath python -Port 8000
```

打开 http://127.0.0.1:8000/ ，切到“演示回放”并运行分析。

### 3. 前端构建（如需修改前端）

```powershell
cd frontend
npm install
npm run build
```

构建产物 `frontend/dist` 由 FastAPI 在根路径托管；本仓库不包含 `node_modules` 与构建产物。

## 验证与测试

```powershell
# 服务端回归测试（196 项）
python -m unittest discover -s tests/server -t . -q

# 前端测试（需先 npm install）
cd frontend
npm test -- --run
```

B6 工作流验证记录（见 `dify/validation/`）：

- v1.6 连续回放：28 个连续窗口 + 2 个非法输入 = **30/30 执行成功**，`dimas.result.v1` 协议校验 30/30，自动审计问题 0；
- v1.6.1 病例策略端到端回放：水质/生理/复合/纯传感器异常 **4/4 成功**；
- 服务 API 联调：**5/5 代表窗口成功**，快速路径 0 次调用，首轮完整分析 4 次/窗口，传感器二审 7 次。

## 演示数据

`demo_data/B6_v1.6/` 提供 **9 个精选独立案例**（正常、DO 渐进下降、DO 持续下降、群体心率异常、水温+心率复合、恢复、传感器质量异常、可见事件、非法协议输入）与一组 DO 连续下降—恢复剧情窗口。用法见 `demo_data/B6_v1.6/README_演示说明.md`：

1. 打开 Dify 中的 B6 v1.6.1 工作流；
2. 在 `window_payload` 粘贴任一 JSON 文件全文；
3. 运行并查看 `analysis_route / status / risk_type / summary / action / trigger_reasons`。

> 这些 JSON 是**合成回放数据**，仅用于软件验证与演示，不能作为真实养殖结果。

## 边界与诚实声明

- 本项目是**方法验证原型**：回答“确定性编排 + 领域隔离 + 知识检索 + 病例治理的组合能否产生可解释、可审计的预警”，而非已投产的养殖系统。
- 八通道心率硬件（VCNL4040 + TCA9548A）的稳定性与海水封装仍在验收中；当前心率相关演示数据均为回放/合成，**不代表真实牡蛎心率**。
- 相关研究论文正在撰写（拟投 *Smart Agricultural Technology*），论文内容不在本仓库中。
- 最终价值需要真实连续监测、专家盲评与消融实验来检验。

## 作者

朱梓杨 · 广东海洋大学（信息与计算科学）

GitHub: [@zzy-404](https://github.com/zzy-404) · 项目仓库: https://github.com/zzy-404/dimas-oyster-monitoring
