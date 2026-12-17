from pathlib import Path
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from docx.oxml.ns import qn


ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "论文"
MD_PATH = OUT_DIR / "DI-MAS_论文大纲_v4_0_连续监测版.md"
DOCX_PATH = OUT_DIR / "DI-MAS_论文大纲_v4_0_连续监测版.docx"


CONTENT = """# 论文大纲 v4.0：连续监测版

目标期刊：Smart Agricultural Technology（Elsevier）
建议英文题名：DI-MAS: A Domain-Isolated Multi-Agent Framework for Continuous Physiological Early Warning in Oyster Aquaculture
建议中文题名：DI-MAS：面向牡蛎养殖连续生理预警的领域隔离多智能体框架
版本定位：采购后重定版；替代 v3.0 的受控胁迫实验大纲；不覆盖旧稿。

## 0. 本版相对 v3.0 的根本修改

- 研究主线从“五类人工胁迫场景 + 基线”改为“主桶 30 天连续养殖监测 + 离线时间顺序回放 + 短时在线演示”。
- 实验系统从“四个水槽/多组胁迫”改为“两桶方案”：主桶作为正式数据源，备用桶只用于维持备用牡蛎和替补，不作为主分析数据源。
- 主变量锁定为牡蛎心率、水温、盐度、pH。电导率和 TDS 只作为探头附带字段，用于盐度一致性和传感器可信性辅助，不作为独立生态因子。
- 溶解氧、低氧、CO2 酸化、N2 降氧和多场景人工胁迫全部从核心实验中删除，只能写入限制与未来工作。
- 心率设计改为主桶 8 只牡蛎接入心率，最低保留 6 只有效个体；所有心率分析先建立个体基线，再做群体异常比例统计。
- 评价重点从“识别人工胁迫场景的分类准确率”改为“连续数据流中环境变化、生理偏离和传感器异常的可解释预警能力”。
- 论文贡献不再声称发明心率传感器，只写“整合已验证的红外心率测定方法作为生理证据层”。

## 1. 论文核心论证句

在牡蛎连续养殖监测中，本文构建并验证 DI-MAS：一个将温度、盐度、pH 与多只牡蛎个体心率基线相结合的领域隔离多智能体框架。该框架通过确定性代码完成窗口统计和数据质量控制，通过水质背景、生理应激和传感器可信性三个隔离智能体进行证据解释，再由仲裁智能体输出 normal、watch、warning、sensor_check 或 uncertain 状态。研究证据来自主桶 30 天连续监测数据、时间顺序离线回放、短时在线演示、基线模型比较、消融实验和人工事件日志/专家标注。

## 2. 写作红线

- 不写“本研究证明温度、盐度、pH 对牡蛎造成了完整因果胁迫效应”。本研究证明的是一个预警框架在连续监测数据流中的可运行性、解释性和相对优势。
- 不写“系统能够识别低氧风险”。当前版本没有 DO 传感器，不能验证低氧预警。
- 不写“一个月全程实时大模型在线推理”，除非实际做到了。应写“长期记录阶段采用连续传感器记录与时间顺序离线回放，另补充 2-6 小时短时在线演示验证工程可运行性”。
- 不把心率当作真值标签。心率是模型输入和生理证据，真值/事件依据应来自人工事件日志、维护记录、专家标注和规则标注。
- 不把电导率写成独立养殖风险变量。电导率只用于盐度换算、一致性检查和传感器可信性判断。
- 不以单主桶实验外推到大规模养殖场部署。本文是方法验证和小规模连续监测验证。

## 3. 术语账本

- DI-MAS：Domain-Isolated Multi-Agent System，领域隔离多智能体系统。
- continuous physiological early warning：连续生理预警，不等同于已发生死亡或确定病害诊断。
- physiological evidence layer：生理证据层，主要由牡蛎个体心率及其相对基线偏移构成。
- water-quality context：水质背景，当前核心变量为温度、盐度和 pH。
- sensor plausibility：传感器可信性，用于识别缺失、突跳、卡死、漂移和通道不一致。
- individual baseline：个体基线，每只牡蛎独立建立，不用简单群体平均替代。
- group abnormality ratio：群体异常比例，8 只中心率偏离基线的个体数量/比例。
- offline chronological replay：离线时间顺序回放，按真实时间顺序把历史窗口输入系统推理。
- short online demonstration：短时在线演示，用于证明采集、入库和推理链路可实时运行。

## 4. Highlights 建议

- A domain-isolated multi-agent framework is designed for oyster physiological early warning.
- Oyster heart rate is integrated as an individual-level physiological evidence layer.
- Continuous monitoring is evaluated using 30-day sensor records and chronological replay.
- Sensor plausibility reasoning separates data artifacts from biological warning signals.
- Ablation studies quantify the roles of heart rate, domain isolation, and plausibility checks.

## 5. Abstract 写作框架

### 5.1 背景与问题

牡蛎养殖风险预警通常依赖温度、盐度、pH 或溶解氧等水质阈值，但阈值报警难以解释亚阈值波动、传感器异常和生物体自身状态变化。牡蛎心率已被文献证明可作为生理状态指标，但现有智慧养殖预警系统很少把个体生理信号纳入多源推理框架。

### 5.2 方法

本文提出 DI-MAS，一个面向牡蛎连续养殖监测的领域隔离多智能体框架。系统以 1 分钟水质记录和牡蛎心率结果为原始输入，生成 10 分钟窗口特征；水质背景、生理应激和传感器可信性智能体分别在受限数据和知识范围内解释证据；仲裁智能体根据证据层级输出预警状态和可追溯解释。

### 5.3 实验

在两桶养殖系统中，主桶放置 10-12 只牡蛎，其中 8 只接入红外心率传感器；正式阶段连续记录 30 天。长期验证采用传感器记录导出、数据库导入和时间顺序离线回放；另开展短时在线演示验证实时采集、入库和推理链路。

### 5.4 评价

评价包括数据完整性、预警事件与人工日志/专家标注的一致性、基线模型比较、消融实验、领域越权率、传感器异常识别能力、推理延迟和运行成本。占位结果不提前虚构，所有数字在实验后填写。

### 5.5 边界

本文不验证低氧预警，不证明所有水质因子的因果胁迫机制，也不声称已完成养殖场规模部署。DO 接入、多桶并行和真实养殖场验证作为未来工作。

## 6. Introduction 大纲

### 6.1 牡蛎养殖连续预警的现实需求

- 开头从牡蛎养殖的经济价值和水环境波动风险切入，强调养殖者需要早于明显死亡或大面积异常的连续预警。
- 风险不只来自单一水质越阈，也可能来自缓慢漂移、短时突变、设备异常和生物体反应不一致。
- 传统水质阈值系统虽然便宜和直观，但只能解释“水变了”，不能解释“牡蛎是否已经表现出生理偏离”。

### 6.2 现有 IoT、机器学习和大模型方法的缺口

- IoT 阈值报警：实时性强，但缺乏生理证据和跨源解释能力。
- 传统机器学习/异常检测：可从时序中发现异常，但通常依赖稳定训练分布，解释链弱，且难区分传感器故障与真实生物风险。
- 大语言模型和 RAG：知识整合与自然语言解释能力强，但无约束情况下容易产生跨域因果归因，把传感器噪声写成生物胁迫。
- 引出架构问题：真正需要的是“数值计算由确定性代码完成，领域解释由受限智能体完成，跨域结论由仲裁机制控制”。

### 6.3 为什么引入牡蛎心率

- 参考邓杰等和国际贝类生理研究，说明红外反射法获取牡蛎心率是已有可参考方法。
- 心率不是本研究的硬件原创点，而是作为生理状态证据层。
- 个体间差异大，因此不能只看群体平均；应建立 individual baseline，再用偏移、Z 分数和群体异常比例进入模型。
- 本文的谨慎表述：心率可能为连续预警提供独立生理证据，而不是保证一定早于所有水质变化。

### 6.4 本文方法和贡献

- 贡献 1：提出面向牡蛎连续监测的 DI-MAS 框架，将水质背景、生理证据和传感器可信性拆分到不同智能体。
- 贡献 2：构建个体心率基线和群体异常比例特征，把红外心率测定方法集成到连续养殖预警链路。
- 贡献 3：设计证据仲裁和领域越权检查，降低无证据跨域归因。
- 贡献 4：通过 30 天主桶连续数据、离线回放、短时在线演示、基线比较和消融实验验证框架。

## 7. Related Work 大纲

### 7.1 牡蛎养殖水质风险与连续监测

- 综述温度、盐度、pH、溶解氧等因子对牡蛎养殖的重要性。
- 写法上承认 DO 重要，但明确本文当前实验未接入 DO，核心验证只覆盖温度、盐度和 pH 背景下的生理预警框架。
- 小结缺口：水质连续监测成熟，但多停留在阈值报警和单点解释。

### 7.2 贝类心率与生物哨兵

- 总结红外心率测定、心率对温度/盐度/干露/低氧等应激的响应、心率作为活力指标的文献。
- 强调本文不是提出新心率测定硬件，而是把已验证的生理指标纳入智能预警系统。
- 小结缺口：已有研究多关注受控生理实验或运输保活，较少进入连续养殖监测和多智能体推理框架。

### 7.3 水产异常检测和智能预警

- 归纳阈值规则、传统机器学习、深度时序模型和无监督异常检测。
- 重点讨论可解释性、样本量、跨场景泛化和传感器故障区分问题。
- 小结缺口：仅靠数据驱动异常分数很难给出“是环境变化、生理反应，还是传感器问题”的证据链。

### 7.4 大语言模型、RAG 与农业智能体

- 综述农业问答、种植决策、温室管理、水产知识系统等应用。
- 强调 LLM 适合解释和知识整合，但不适合承担原始数值计算和无约束因果判断。
- 小结缺口：多数农业 LLM 系统依赖提示词或 RAG 约束，缺少架构层面的信息屏障。

### 7.5 多智能体与 LLM-定量模型混合框架

- 归纳多智能体任务分工、LLM-agent 工作流和“LLM + 确定性模型”的混合系统。
- 对比本文差异：DI-MAS 的核心不是智能体数量，而是领域隔离、证据仲裁和传感器可信性防线。

### 7.6 Related Work 总结表

- 表 1 建议列：研究类别、典型输入、是否包含生理信号、是否处理传感器异常、是否有领域隔离、主要限制、本文对应改进。

## 8. Problem Definition and Research Hypotheses 大纲

### 8.1 连续生理预警任务定义

- 输入：过去 k 分钟的温度、盐度、pH、可选电导率/TDS、8 只牡蛎心率及质量标记、维护/换水/断电等事件日志。
- 输出：risk_state、risk_type、evidence_chain、confidence、recommended_action。
- risk_state 建议包括 normal、watch、warning、sensor_check、uncertain。
- 任务不是疾病诊断，也不是单一水质因子因果归因，而是在连续数据流中生成可解释的早期预警状态。

### 8.2 窗口样本和事件样本

- 原始水质数据 1 分钟记录一次。
- 心率原始光电信号经滤波和峰值检测后，每 1 分钟输出每只牡蛎心率。
- 主模型每 10 分钟生成一次窗口特征并推理。
- 事件窗口由人工日志、维护记录、异常突变、专家标注或规则标注共同确定。

### 8.3 隐性风险的新版操作性定义

- 生理偏离型：多只牡蛎心率相对各自个体基线出现持续偏移，但水质指标未明显越阈。
- 环境波动型：温度、盐度或 pH 出现突变、漂移或异常波动，并与心率变化存在时间对应。
- 传感器异常型：单通道突跳、卡死、缺失、漂移，或盐度与电导率/TDS 的一致性异常。
- 证据不一致型：水质背景、生理证据和传感器可信性输出互相冲突，需要仲裁或人工复核。

### 8.4 研究假设

- H1：个体心率基线特征可为连续预警提供独立生理证据；与仅使用温度、盐度和 pH 的版本相比，加入心率后系统与人工事件/专家标注的一致性提高。
- H2：领域隔离架构可降低无证据跨域归因；与单体 LLM 或无隔离多智能体相比，DI-MAS 的领域越权率更低。
- H3：传感器可信性智能体可降低把数据异常误判为生物风险的概率；移除该模块后 sensor_check 相关误判增加。
- H4（次要/探索性）：人工审核门控的情景记忆可改善重复相似事件的解释一致性。若 30 天内重复事件不足，H4 降级为案例分析，不作为强统计结论。

## 9. Materials and Methods 大纲

### 9.1 两桶实验系统

- 主桶：正式数据源，放置 10-12 只牡蛎，其中 8 只接入心率；接入五合一海水探头、冷水器、过滤器、打氧机和供电系统。
- 备用桶：放置 8-10 只备用牡蛎，不接心率，不作为主分析数据源；平时维持打氧、换水和必要短时过滤/降温。
- 预运行/适应期：3-5 天，用于检查探头、心率防水、供电、导出和入库流程。
- 正式监测期：30 天。

### 9.2 水质传感器和变量

- 主变量：temperature、salinity、pH。
- 附属字段：conductivity、TDS、probe_status、battery_voltage（如有）。
- 电导率/TDS 的用途：盐度一致性检查、传感器漂移辅助判断、原始数据归档。
- DO 不进入当前核心输入，不写低氧识别结果。

### 9.3 牡蛎心率采集

- 采用 CNY-70 红外反射式心率采集思路，参考邓杰等方法。
- 方法表述：在心脏对应位置钻孔，让 CNY-70 正面窗口面对钻孔区域读取组织反射变化；不是红外照穿贝壳。
- 防水原则：封背面、焊点和线缆出口，避免透明树脂覆盖正面光学窗口造成发射端到接收端串扰。
- 工程实现：正式实验不使用面包板，采用焊接小板或洞洞板；电子部分置于干燥盒。
- 信号处理：模拟放大/滤波后由 STM32 ADC 采样；数字带通和峰值检测输出每分钟心率结果。若实际采样率不是 1 kHz，论文按真实设置写。

### 9.4 数据导出、入库与回放

- 探头软件若只能导出 Excel，可以接受。
- 推荐流程：连续记录 -> 每天/每周导出 Excel 备份 -> 清洗并导入数据库 -> 按时间顺序离线回放。
- 论文表述：系统支持实时链路；长期评估采用连续记录数据的时间顺序回放；额外用短时在线演示验证实时能力。
- 数据库表建议：water_quality_observation、heart_rate_observation、oyster_baseline、event_log、dimas_window_features、dimas_run_log。

### 9.5 特征工程

- 水质窗口特征：均值、中位数、最大值、最小值、标准差、斜率、10 分钟变化率、突跳标记、缺失率。
- 心率窗口特征：每只牡蛎均值、标准差、相对个体基线偏移、Z 分数、信号质量、群体中位偏移、异常个体数量和异常比例。
- 传感器可信性特征：missing_rate、stuck_flag、spike_flag、out_of_range、drift_flag、salinity_conductivity_consistency、heart_rate_signal_quality。

### 9.6 DI-MAS 架构

- 水质背景智能体：只解释温度、盐度、pH 趋势和事件日志，不输出低氧风险。
- 生理应激智能体：只解释心率个体基线偏移、群体异常比例和心率质量，不推断污染物来源或病原体。
- 传感器可信性智能体：判断探头和心率通道是否缺失、突跳、卡死、漂移或不一致。
- 仲裁智能体：综合三个智能体输出，按证据等级给出最终状态，证据不足时输出 uncertain 或 sensor_check。
- 情景记忆：仅人工审核通过的事件进入 verified_memory，避免错误案例污染系统。

### 9.7 领域隔离实现

- 每个智能体只接收本领域允许字段。
- 每个智能体挂载独立知识库。
- 输出采用结构化 JSON，包括 claims、evidence、unsupported_claims、domain_violations、confidence。
- 仲裁阶段检查 domain_violations，发现越权推理时降权或驳回该智能体结论。

## 10. Experimental Setup and Dataset 大纲

### 10.1 牡蛎来源与驯化

- 写明品种、来源、规格范围、运输方式、暂养盐度和温度。
- 钻孔/传感器固定后建议恢复不少于 24 小时，正式记录前剔除信号质量不稳定个体。
- 记录死亡、脱落、传感器失效和替换情况。

### 10.2 30 天正式监测流程

- 第 0 阶段：3-5 天预运行，不作为主分析。
- 第 1 阶段：30 天连续监测，水质 1 分钟记录，心率每分钟输出。
- 第 2 阶段：数据清洗、个体基线建立、10 分钟窗口生成。
- 第 3 阶段：时间顺序离线回放 DI-MAS 和基线模型。
- 第 4 阶段：2-6 小时短时在线演示。

### 10.3 事件日志

- 必须记录换水、加水、设备断电、打氧机状态、冷水器启停、过滤器维护、探头校验、心率传感器脱落、异常天气或实验室环境变化。
- 事件日志是后续标注和案例分析的关键证据，不能只依赖模型输出。

### 10.4 标注策略

- 事件标签：由人工日志确定事件发生时间。
- 风险/状态标签：由规则初筛 + 专家复核生成。
- 心率不作为标签来源，只作为输入证据。
- 若专家资源不足，可采用“规则标签 + 人工复核典型窗口 + 案例研究”的分层评价，避免虚构强监督真值。

### 10.5 数据集描述

- 报告总记录条数、有效天数、缺失率、有效心率个体数、最终窗口样本数、事件窗口数、正常窗口数。
- 报告每只牡蛎的心率有效率和剔除原因。
- 报告水质探头的校验方式和异常数据处理规则。

## 11. Evaluation Design 大纲

### 11.1 基线模型

- Baseline 1：静态阈值规则，仅基于温度、盐度和 pH。
- Baseline 2：传统机器学习或异常检测模型，根据最终标签情况选择 Random Forest、XGBoost、Isolation Forest 或 One-Class SVM。
- Baseline 3：时序异常检测模型，如 LSTM-AE；若样本量不足，应作为探索性基线或删减。
- Baseline 4：单体 LLM，接收完整窗口摘要，无领域隔离。
- Baseline 5：LLM + RAG，接入知识库但无领域隔离和仲裁。
- DI-MAS：完整模型。

### 11.2 消融实验

- A1-NoDomainIsolation：去除字段隔离和领域边界，观察领域越权率和误归因变化。
- A2-NoHeartRate：移除心率输入，观察与专家标注一致性、warning/watch 事件检出变化。
- A3-NoSensorPlausibility：移除传感器可信性智能体，观察 sensor_check 相关误判。
- A4-NoIndividualBaseline：用群体平均代替个体基线，观察心率异常个体识别能力。
- A5-NoMemory（可选）：移除 verified_memory，若重复事件不足则只做案例分析。

### 11.3 评价指标

- 数据链路指标：有效记录率、缺失率、心率有效个体数、传感器脱落次数、数据库导入成功率。
- 预警指标：Precision、Recall、F1、False Alarm Rate、False Negative Rate。只有在标签足够可靠时使用。
- 解释指标：领域越权率、unsupported_claim_rate、证据完整性评分、输出 JSON 有效率。
- 传感器可信性指标：已知故障/维护窗口中 sensor_check 的识别率。
- 工程指标：单窗口推理延迟、API 调用成本、短时在线演示稳定性。

### 11.4 统计与可视化

- 30 天水质时序图：温度、盐度、pH。
- 8 只牡蛎心率热图和个体 Z 分数图。
- 事件案例图：水质、心率、传感器标记和 DI-MAS 输出同轴展示。
- 基线和消融结果柱状图/雷达图。
- 领域越权率和 unsupported claim 对比图。

## 12. Results 预期章节结构

### 12.1 平台稳定性与数据完整性

- 报告 30 天内有效记录率、缺失率、心率通道保留情况。
- 这是论文可信度的第一关；如果数据链路不稳，后面模型结果会被审稿人质疑。

### 12.2 连续水质变化与心率响应概览

- 展示温度、盐度、pH 的连续变化。
- 展示 8 只牡蛎心率的个体基线、日内波动和群体异常比例。
- 注意：这一节报告观察，不直接下强因果结论。

### 12.3 典型预警事件案例

- 选择 3-5 个典型事件：如换水后盐度突变、探头卡死、心率群体异常但水质稳定、设备维护导致数据缺失。
- 每个案例必须给出时间线、原始证据、三个智能体输出、仲裁结论和人工解释。

### 12.4 基线模型比较

- 比较静态阈值、传统模型、单体 LLM、LLM+RAG 和 DI-MAS。
- 若标签不足，不要强行堆分类指标；可以改为专家一致性、案例正确解释率和越权率。

### 12.5 消融实验

- 分别报告去除心率、去除领域隔离、去除传感器可信性、去除个体基线后的性能变化。
- 关键图：完整 DI-MAS 相对各消融版本在哪些事件类型上减少误报/漏报。

### 12.6 短时在线演示

- 报告 2-6 小时在线链路：采集、入库、窗口生成、推理、输出延迟。
- 这部分证明工程可运行，不承担 30 天全程实时推理的证据压力。

## 13. Discussion 大纲

### 13.1 心率证据层的价值

- 讨论心率相对个体基线的偏移如何补充水质传感器。
- 强调心率价值不是“替代水质”，而是提供生理响应证据。
- 主动讨论个体差异、传感器固定、信号质量和恢复期对结果的影响。

### 13.2 领域隔离为何必要

- 对比单体 LLM 或无隔离智能体容易把数据异常写成生物风险。
- 说明 DI-MAS 通过字段隔离、知识库隔离、结构化输出和仲裁降低越权。

### 13.3 连续监测验证与受控胁迫实验的差异

- 连续监测更接近真实养殖管理，但因果控制弱。
- 受控胁迫能提供清晰标签，但设备、资金和伦理成本更高。
- 本文定位为第一阶段方法验证，为后续多桶、多因子、真实场地实验打基础。

### 13.4 工程部署启示

- Excel 导出并不致命，关键是时间戳完整、数据可追溯、能导入数据库回放。
- 太阳能供电、传感器防水和心率通道稳定性是长期部署瓶颈。
- 小规模实验系统应先把数据链路和证据链做扎实。

### 13.5 Limitations

- 未接入 DO，不能验证低氧预警。
- 单主桶、单地点、小样本牡蛎，外推能力有限。
- 心率传感器为自制工程链路，存在脱落、防水和光学噪声风险。
- 长期评估以离线回放为主，不等同于 30 天全程在线大模型推理。
- 连续监测数据中的事件标签不如人工胁迫实验清晰，部分结论应以趋势和案例形式呈现。

### 13.6 Future Work

- 接入 DO、浊度、氨氮等变量。
- 多桶并行和真实养殖场部署。
- 改进心率封装小板和低功耗采集。
- 建立跨季节、跨规格、跨场地的牡蛎生理基线库。

## 14. Conclusion 大纲

- 一句话重申贡献：DI-MAS 提供了一个把牡蛎心率生理证据、水质背景和传感器可信性分离解释并仲裁的连续预警框架。
- 一句话重申证据：30 天主桶连续数据、离线回放、短时在线演示、基线比较和消融实验共同支持其可运行性和解释优势。
- 一句话重申边界：当前版本不覆盖低氧因子和养殖场规模部署。
- 结束句：该框架为低成本、小规模起步的智慧牡蛎养殖预警系统提供了可复现的工程和论文路径。

## 15. 图表规划

- Figure 1：DI-MAS 总体架构图，展示数据层、特征层、三个隔离智能体、仲裁层和记忆层。
- Figure 2：两桶实验系统与传感器部署图，突出主桶和备用桶功能差异。
- Figure 3：30 天水质和心率连续数据总览。
- Figure 4：8 只牡蛎个体心率基线、Z 分数和群体异常比例。
- Figure 5：典型事件案例时间线，叠加水质、心率、传感器标记和系统输出。
- Figure 6：基线模型与 DI-MAS 比较。
- Figure 7：消融实验结果。
- Table 1：相关工作对比表。
- Table 2：输入变量、采样频率和论文用途。
- Table 3：事件日志和标注规则。
- Table 4：基线模型和消融模型设置。
- Table 5：限制与未来扩展。

## 16. 旧 v3.0 内容处理清单

- 删除或重写：五类受控胁迫场景、CO2 酸化、N2 降氧、低氧场景、四桶平台、28 只实验牡蛎、DO 作为核心变量。
- 保留但改写：领域隔离、多智能体、仲裁、记忆、基线模型、消融实验、心率作为生理证据。
- 降级为限制/未来工作：DO、低氧预警、多桶并行、养殖场部署、多水质因子完整生态效应。
- 重点新增：两桶连续监测、30 天主桶数据、1 分钟原始采样、10 分钟窗口、Excel 导入数据库、离线回放、短时在线演示、事件日志和专家/规则标注。

## 17. Claim-Evidence Map

- Claim：DI-MAS 能在连续牡蛎养殖数据流中输出可解释预警。Evidence：30 天主桶数据、离线回放、短时在线演示、事件案例。Status：待实验支持。
- Claim：心率个体基线提供独立生理证据。Evidence：8 只牡蛎心率、个体 Z 分数、NoHeartRate 消融。Status：待实验支持。
- Claim：领域隔离降低无证据跨域归因。Evidence：domain_violation_rate，对比单体 LLM、LLM+RAG、NoDomainIsolation。Status：可通过软件实验验证。
- Claim：传感器可信性智能体减少数据异常误报。Evidence：已知维护/脱落/卡死窗口，NoSensorPlausibility 消融。Status：待事件记录支持。
- Claim：系统具备工程运行可能性。Evidence：短时在线演示的采集、入库、推理延迟和稳定性。Status：待演示支持。

## 18. 当前缺失输入

- 牡蛎品种、来源、规格范围和正式实验开始日期。
- 五合一探头最终字段名、量程、导出 Excel 格式和时间戳格式。
- 心率硬件最终采样率、滤波参数、有效通道数和信号质量标准。
- 事件日志模板和专家标注人员安排。
- 数据库表结构和 Excel 导入脚本。
- 短时在线演示的运行时长和实际链路截图/日志。

## 19. 建议后续写作顺序

1. 先写 Materials and Methods，因为采购和实验方案已经定下来了。
2. 同步改软件数据结构，删掉 DO 核心输入，保留 conductivity/TDS 为辅助字段。
3. 画 Figure 1 和 Figure 2，先把论文故事讲清楚。
4. 设备到货后做 3-7 天预实验，决定心率有效通道和信号质量阈值。
5. 正式 30 天记录结束后，先做 Figure 3 和 Figure 4，再决定 Results 的强弱写法。
6. 最后写 Abstract 和 Conclusion，不要在结果出来前提前写死性能数字。
"""


def set_font(style, font_name="Microsoft YaHei", size=None, color=None, bold=None):
    style.font.name = font_name
    style._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    if size is not None:
        style.font.size = Pt(size)
    if color is not None:
        style.font.color.rgb = RGBColor(*color)
    if bold is not None:
        style.font.bold = bold


def add_runs_with_bold(paragraph, text):
    parts = re.split(r"(\*\*.*?\*\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        else:
            paragraph.add_run(part)


def add_markdown_line(doc, line):
    stripped = line.strip()
    if not stripped:
        return
    if stripped.startswith("# "):
        p = doc.add_paragraph(style="Title")
        add_runs_with_bold(p, stripped[2:])
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return
    if stripped.startswith("## "):
        doc.add_heading(stripped[3:], level=1)
        return
    if stripped.startswith("### "):
        doc.add_heading(stripped[4:], level=2)
        return
    if stripped.startswith("#### "):
        doc.add_heading(stripped[5:], level=3)
        return
    if stripped.startswith("- "):
        p = doc.add_paragraph(style="List Bullet")
        add_runs_with_bold(p, stripped[2:])
        return
    if re.match(r"^\d+\. ", stripped):
        p = doc.add_paragraph(style="List Number")
        add_runs_with_bold(p, re.sub(r"^\d+\. ", "", stripped))
        return
    p = doc.add_paragraph()
    add_runs_with_bold(p, stripped)


def build_docx():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)

    styles = doc.styles
    set_font(styles["Normal"], size=10.5)
    styles["Normal"].paragraph_format.space_after = Pt(6)
    styles["Normal"].paragraph_format.line_spacing = 1.15

    set_font(styles["Title"], size=18, color=(31, 58, 95), bold=True)
    styles["Title"].paragraph_format.space_after = Pt(12)

    set_font(styles["Heading 1"], size=15, color=(46, 116, 181), bold=True)
    styles["Heading 1"].paragraph_format.space_before = Pt(14)
    styles["Heading 1"].paragraph_format.space_after = Pt(7)

    set_font(styles["Heading 2"], size=12.5, color=(31, 77, 120), bold=True)
    styles["Heading 2"].paragraph_format.space_before = Pt(10)
    styles["Heading 2"].paragraph_format.space_after = Pt(5)

    set_font(styles["Heading 3"], size=11.5, color=(31, 77, 120), bold=True)
    styles["Heading 3"].paragraph_format.space_before = Pt(8)
    styles["Heading 3"].paragraph_format.space_after = Pt(4)

    set_font(styles["List Bullet"], size=10.5)
    styles["List Bullet"].paragraph_format.space_after = Pt(4)
    styles["List Bullet"].paragraph_format.left_indent = Inches(0.25)

    set_font(styles["List Number"], size=10.5)
    styles["List Number"].paragraph_format.space_after = Pt(4)
    styles["List Number"].paragraph_format.left_indent = Inches(0.25)

    for line in CONTENT.splitlines():
        add_markdown_line(doc, line)

    doc.core_properties.title = "DI-MAS 论文大纲 v4.0 连续监测版"
    doc.core_properties.subject = "牡蛎连续生理预警多智能体框架论文大纲"
    doc.core_properties.author = "Codex"
    doc.save(DOCX_PATH)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    MD_PATH.write_text(CONTENT, encoding="utf-8")
    build_docx()
    print(MD_PATH)
    print(DOCX_PATH)


if __name__ == "__main__":
    main()
