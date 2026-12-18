# 牡蛎养殖智能监测与分析平台

一个面向水产养殖实验场景的全栈智能应用原型，串联水质数据接入、服务端处理、Dify 多智能体分析、结果存储和网页展示。

项目重点是把大模型能力接进一条可运行、可查看、可复现的软件链路：确定性代码负责数据校验、时间聚合和流程分支；多个领域智能体负责检索、分析与复核；分析结果返回服务端后进入监测页面、预警和人工审核队列。

## 能做什么

- **多智能体分析**：通过 Dify 工作流组织水质、生理和传感器领域分析，并在需要时进行跨领域仲裁与复核。
- **数据服务**：使用 FastAPI 接收和整理监测数据，以 SQLite 保存历史记录、分析结果和待办事项。
- **监测界面**：使用 Vue 3 展示水质趋势、心率档案、分析结果、预警及人工审核任务。
- **可复现演示**：提供合成回放案例，可先查看完整界面；配置 Dify 后，也可演示“网站提交数据 → 工作流分析 → 结果回到网站”的调用链。

## 技术组成

| 部分 | 技术 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Vite、ECharts |
| 服务端 | Python、FastAPI、SQLite |
| 智能体编排 | Dify 工作流、知识检索、条件分支、结构化结果校验 |
| 数据处理 | 分钟级对齐、十分钟窗口、历史上下文、来源隔离 |

```mermaid
flowchart LR
    A[水质探头] --> B[FastAPI 数据服务]
    H[心率数据上传接口] -. 真实设备待验收 .-> B
    B --> C[校验、聚合与历史上下文]
    C --> D[Dify 多智能体工作流]
    D --> E[结构化分析结果]
    E --> F[SQLite、预警与审核队列]
    F --> G[Vue 监测页面]
```

## 快速体验

需要 Python 3.10 及以上、Node.js 18 及以上。

```powershell
python -m pip install -r server/requirements.txt
cd frontend
npm ci
npm run build
cd ..
python -m server.dimas_server.demo_cli --database data/dashboard-demo.sqlite3 --run-id software_demo_001
powershell -ExecutionPolicy Bypass -File server/run_dashboard_demo.ps1 -PythonPath python -Port 8000
```

打开 <http://127.0.0.1:8000/>。该模式展示预置的合成回放结果，不调用 Dify。若需演示真实工作流调用，请按[项目演示指南](docs/项目演示指南.md)导入工作流并配置本机密钥。

## 目录导航

- [Dify 工作流与导入说明](dify/README.md)
- [项目演示与录屏流程](docs/项目演示指南.md)
- `server/`：数据服务与 Dify 接口调用
- `frontend/`：监测与心率档案页面
- `knowledge_base/v2/`：领域知识及来源材料
- `schemas/`：数据接口结构定义
- `demo_data/`：合成回放案例
- `tests/`：服务端和前端测试
- `docs/DI-MAS_v2/`：接口、数据处理和历史设计记录
- `dify/models/`：早期工作流和历史版本，当前演示入口见 `dify/README.md`

## 验证

```powershell
python -m unittest discover -s tests/server -t . -q
cd frontend
npm test -- --run
npm run build
```

## 当前状态

水质数据适配、服务端存储、网页展示和 Dify 工作流调用链已经实现。心率上传接口与档案页面已经具备，但真实八通道心率算法及其稳定性仍待硬件验收；回放模式中的心率和示例分析均为合成演示数据，不代表真实牡蛎测量或生物学结论。

## 作者

朱梓杨 · 广东海洋大学（信息与计算科学）

GitHub：[zzy-404](https://github.com/zzy-404)
