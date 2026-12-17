# DI-MAS-B6 v1.5 最终验证记录

验证日期：2026-07-25

## 最终对象

- Dify 应用：`DI-MAS-B6-v1.5-dynamic-adjudication-rag`
- 应用编号：`b948e2c1-cc20-45a4-a21a-90e56a16453f`
- 本机地址：`http://127.0.0.1/app/b948e2c1-cc20-45a4-a21a-90e56a16453f/workflow`
- DSL：`DI-MAS-B6-v1.5-dynamic-adjudication-rag.yml`
- SHA256：`1B10DE279D97EFA1EEF67F18936EB219E76F988E2B23DC928C6FB54CAC0FD334`
- 发布状态：未发布

## 本轮修复

1. 七个大模型输出解析器现可提取 Markdown 代码块或说明文字中的首个合法 JSON 对象，同时兼容裸 JSON。
2. 水质智能体及水质二审可以引用水质字段 `baseline_robust_z`；领域隔离仍禁止其引用心率字段与牡蛎个体编号。
3. 六个知识检索节点均绑定当前工作区真实知识库编号，并使用权重检索、语义权重 0.7、关键词权重 0.3、阈值 0.35。
4. 待审核病例服务 API 密钥仅保存在最终应用的 Secret 环境变量中，未写入 DSL 或本文档。
5. Dify SSRF 代理仅放行 `host.docker.internal`，未开放整个私有网络。
6. Dify 沙箱 Python 路径使用 `/opt/python/bin/python3`，代码节点可正常执行。

## 端到端验证

| 用例 | 路由 | 状态 | 大模型调用 | 关键结论 |
|---|---|---|---:|---|
| 普通窗口 | `FAST_PATH_NORMAL` | `normal` | 0 | 快速结束，不进入多智能体链路 |
| 溶解氧下降 | `FIRST_PASS_FINAL` | `warning` | 4 | 水质异常、心率稳定、传感器可信，首轮直接定案 |
| 盐度传感器故障 | `SECOND_PASS_FINAL` | `sensor_check` | 7 | 触发二审、阻断生态解释、升级人工复核 |

传感器故障用例的待审核病例写入返回 `200`，结果字段为：

```json
{"attempted": true, "status_code": 200, "target": "pending_case_memory", "written": true}
```

测试生成的合成病例已在验证后删除，待审核知识库恢复为原有 2 个文档，避免污染真实病例记忆。

## 自动化验证

执行命令：

```powershell
E:\code\anaconda\python.exe -m pytest tools -q
```

结果：`116 passed in 3.26s`

## 外部运行配置

- `E:\software\docker\dify-1.16.0\docker\.env`
  - `SSRF_PROXY_ALLOW_PRIVATE_IPS=`
  - `SSRF_PROXY_ALLOW_PRIVATE_DOMAINS=host.docker.internal`
- `E:\software\docker\dify-1.16.0\docker\volumes\sandbox\conf\config.yaml`
  - `python_path: /opt/python/bin/python3`

Dify 升级或重新部署后，应复核上述两处配置以及最终应用中的 `PENDING_MEMORY_API_KEY` Secret 环境变量。
