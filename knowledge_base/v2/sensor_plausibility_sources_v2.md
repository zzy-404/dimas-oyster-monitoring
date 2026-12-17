# DI-MAS 传感器可信性知识库 v2.0 来源审计

## 1. 审计目的

本文件记录`sensor_plausibility_expert_knowledge_v2.md`的项目契约、官方质量控制规范、硬件数据手册和光学心率文献。它用于论文引用、人工复核与版本冻结，不建议导入Dify，以免题录和长篇限制条款挤占业务分段的召回位置。

检索与核验日期：2026-07-24。

核验主题包括：

- 连续温度、盐度、DO和pH数据的实时质量控制测试；
- 质量标记、尖峰、平线、变化率、时间缺口和多变量检查；
- 海水长期部署中的生物附着、清洁、漂移与记录复核；
- 实用盐度与电导率关系、分布式节点时间同步；
- VCNL4040与TCA9548A的I²C能力和8路采集结构；
- 双壳类光学心率测量及信号伪影边界。

## 2. 证据层级

| 层级 | 含义 | 在知识库中的用途 |
|---|---|---|
| A | NOAA/IOOS、USGS、TEOS-10、IETF等官方规范 | 支持质量控制测试族、标记语义、维护与时间同步原则 |
| B | 芯片制造商官方数据手册 | 支持接口、带宽、通道结构和硬件能力边界 |
| C | 同行评议的双壳类光学心率论文 | 支持信号处理与伪影可能性，不提供本项目阈值 |
| D | 当前B6和服务器冻结契约 | 支持字段、枚举、门控和项目拓扑，不作为普适科学规律 |

## 3. 项目契约

### P00 | DI-MAS B6 v1.4与当前采集架构

- 工作流：`基线模型和消融模型/最终版/DI-MAS-B6-v1.4-dify-1.16-compatible.yml`。
- 水质链路：海水多参数探头及其API，由服务器生成一分钟记录和十分钟窗口质量摘要。
- 心率链路：8路VCNL4040，经TCA9548A、ESP32和上传链路进入Jetson服务器，由服务器输出每路有效分钟数、缺失率、信号质量及质量标记。
- 智能体可见范围：只见质量摘要，不见原始波形、BPM、事件标签、维护日志或其他智能体结论。
- 输出契约：`status=reliable|suspected_fault|fault|uncertain`及固定pattern枚举。
- 用法：定义项目字段、共享故障域、门控与禁止推理范围。
- 层级：D。

## 4. 官方质量控制与连续监测规范

### Q01 | IOOS QARTOD温度与盐度手册

- 机构：U.S. Integrated Ocean Observing System。
- 题名：*Manual for Real-Time Quality Control of In-situ Temperature and Salinity Data, Version 2.1*。
- 年份：2020。
- DOI：[10.25923/x02m-m555](https://doi.org/10.25923/x02m-m555)。
- 主要证据：要求时间或缺口、语法、粗范围和气候学测试；强烈建议尖峰、变化率和平线测试；多变量测试为建议项。阈值应由运营者按本地条件确定。
- 可用于：支持温盐质量控制测试族、局部阈值和跨变量检查的保守解释。
- 不可用于：把手册示例阈值直接移植到本项目，或把异常质量模式解释成养殖风险。
- 层级：A。

### Q02 | IOOS QARTOD溶解氧手册

- 机构：U.S. Integrated Ocean Observing System。
- 题名：*Manual for Real-Time Quality Control of Dissolved Oxygen Observations, Version 2.1*。
- 年份：2018。
- DOI：[10.25923/q0m1-d488](https://doi.org/10.25923/q0m1-d488)。
- 主要证据：时间完整性优先于后续数值检查；DO采用粗范围、尖峰、变化率、平线和多变量测试；DO可结合温度或电导率作辅助一致性检查，但动态环境使阈值和因果判断均需谨慎。
- 可用于：支持DO质量控制、补偿变量依赖和不把单一变化直接判故障。
- 不可用于：把示例DO范围作为本缸报警线，或仅凭温度与DO关系确认根因。
- 层级：A。

### Q03 | IOOS QARTOD pH手册

- 机构：U.S. Integrated Ocean Observing System。
- 题名：*Manual for Real-Time Quality Control of pH Data, Version 1.0*。
- 年份：2019。
- DOI：[10.25923/111k-br08](https://doi.org/10.25923/111k-br08)。
- 主要证据：pH质量控制包括缺口、粗范围、尖峰、变化率、平线和多变量检查；阈值应基于历史或本地统计并记录；pH计算和传感器响应可能依赖温度、盐度、压力补偿及pH标度。
- 可用于：支持pH数据质量、补偿依赖和测量口径边界。
- 不可用于：声称本项目已经完成未实施的标准液校准，或从单窗口确认电极漂移。
- 层级：A。

### Q04 | IOOS QARTOD数据质量标记手册

- 机构：U.S. Integrated Ocean Observing System。
- 题名：*Manual for the Use of Real-Time Oceanographic Data Quality Control Flags, Version 1.2*。
- 年份：2020。
- DOI：[10.25923/w8y6-d298](https://doi.org/10.25923/w8y6-d298)。
- 主要证据：区分通过、未评价、可疑或高关注、失败及缺失；可疑数据应引起人工关注，可能是真实少见事件；实时质量控制需要自动化与人工干预共同完成。
- 可用于：支持DI-MAS的`reliable`、`suspected_fault`、`fault`、`uncertain`语义及保留原始记录原则。
- 不可用于：把QARTOD数字标记直接等同于DI-MAS枚举，或自动删除可疑数据。
- 层级：A。

### Q05 | USGS连续水质监测指南

- 文献：Wagner, R. J., Boulger, R. W., Jr., Oblinger, C. J., & Smith, B. A. (2006). *Guidelines and Standard Procedures for Continuous Water-Quality Monitors: Station Operation, Record Computation, and Data Reporting*. USGS Techniques and Methods 1-D3。
- DOI：[10.3133/tm1D3](https://doi.org/10.3133/tm1D3)。
- 主要证据：连续监测要求现场观察、清洁、检查、比对、漂移修正和记录复核；海水环境面临快速生物附着、腐蚀和高湿度；盐度通常由电导率及温度等信息计算；DO受温度、盐度、流动和污染附着影响。
- 可用于：支持维护记录、共享依赖和具体根因需要外部证据。
- 不可用于：把USGS的特定校准或修正规程冒充本项目已实施步骤。
- 层级：A。

### Q06 | TEOS-10官方页面与PSS-78说明

- 机构：IOC、SCOR、IAPSO；官方站点：[TEOS-10](https://www.teos-10.org/)。
- 主要证据：实用盐度是海水电导率测量的表达；TEOS-10区分实用盐度与绝对盐度，并要求报告时明确变量口径。
- 可用于：支持盐度与电导率非独立、避免将派生变量重复计权。
- 不可用于：在缺少原始电导率、温度和商家算法时自行重算本项目盐度。
- 层级：A。

### Q07 | NTPv4时间同步规范

- 文献：Mills, D., Martin, J., Burbank, J., & Kasch, W. (2010). *Network Time Protocol Version 4: Protocol and Algorithms Specification*. RFC 5905。
- DOI：[10.17487/RFC5905](https://doi.org/10.17487/RFC5905)。
- 主要证据：NTP用于分布式计算节点的系统时钟同步，并使用时钟偏差、往返时延、离散度和抖动评价时间质量。
- 可用于：支持多设备统一时间基准和记录时钟偏差。
- 不可用于：替本项目规定允许时钟偏差阈值，或从偏差数值定位故障设备。
- 层级：A。

## 5. 当前硬件官方资料

### D01 | Vishay VCNL4040数据手册

- 机构：Vishay Semiconductors。
- 题名：*VCNL4040 Fully Integrated Proximity and Ambient Light Sensor With Infrared Emitter, I2C Interface, and Interrupt Function*。
- 文档：84274，Rev. 2.0，2026-01-20。
- 官方链接：[VCNL4040 datasheet](https://www.vishay.com/docs/84274/vcnl4040.pdf)。
- 主要证据：集成红外发射、接近传感、环境光传感和信号调理；接近数据为12或16位；I²C频率10至400 kHz；具有背景光抑制和串扰消除功能。
- 可用于：支持接口带宽、数据宽度和光学伪影边界。
- 不可用于：证明当前封装、防水、安装或算法已经通过活体心率验证。
- 层级：B。

### D02 | Texas Instruments TCA9548A数据手册

- 机构：Texas Instruments。
- 题名：*TCA9548A Low-Voltage 8-Channel I2C Switch with Reset*。
- 文档：SCPS207H，2012-05发布，2024-09修订。
- 官方链接：[TCA9548A datasheet](https://www.ti.com/lit/ds/symlink/tca9548a.pdf)。
- 主要证据：一个上游I²C总线可选择8个下游通道；支持100 kHz标准模式和400 kHz快速模式；复位可从部分下游总线卡低状态恢复。
- 可用于：支持8路同地址VCNL4040的选通架构、共享多路开关故障域和总线能力。
- 不可用于：仅凭窗口缺失认定多路开关卡死；诊断需要ACK、超时、选通和复位日志。
- 层级：B。

## 6. 双壳类光学心率方法文献

### H01 | Hellicar et al., 2015, 牡蛎心率信号自动分析

- 文献：Hellicar, A. D., Rahman, A., Smith, D. V., et al. (2015). An Algorithm for the Automatic Analysis of Signals From an Oyster Heart Rate Sensor. *IEEE Sensors Journal, 15*(10), 5773-5780。
- DOI：[10.1109/JSEN.2015.2422375](https://doi.org/10.1109/JSEN.2015.2422375)。
- 主要证据：牡蛎心率传感信号需要自动化信号处理与质量判断，原始信号质量会影响心率结果。
- 可用于：支持服务器先做波形处理、智能体只读取质量摘要的架构。
- 不可用于：为VCNL4040直接设置信号质量阈值，或把算法输出当生理诊断。
- 层级：C。

### H02 | Seo et al., 2016, 便携式红外光电容积法

- 文献：Seo, E., Sazi, T., Togawa, M., et al. (2016). A portable infrared photoplethysmograph: heartbeat of *Mytilus galloprovincialis* analyzed by MRI and application to *Bathymodiolus septemdierum*. *Biology Open, 5*, 1752-1757。
- DOI：[10.1242/bio.020909](https://doi.org/10.1242/bio.020909)。
- 主要证据：红外光电容积法可连续记录双壳类心跳；壳体或足部运动可形成慢波、基线变化或伪影，需从信号间隔和形态中区分。
- 可用于：支持运动、安装和光学耦合可能影响信号质量。
- 不可用于：把贻贝结果变成香港牡蛎BPM阈值，或在没有原始波形时定位伪影来源。
- 层级：C。

## 7. 明确不进入新版传感器库的旧内容

- 删除`water_temp`、`ph_value`、`oyster_heart_rate`和`history_count`等旧字段。
- 删除`confirmed_fault`、`plausible_environmental_change`、`sensor_fault_score`和`should_block_risk_reasoning`等旧输出。
- 删除任意固定缺失率阈值，所有质量阈值服从服务器预实验后的冻结规则。
- 删除CNY70、STM32、LM358、PowerLab和LabChart等已被当前硬件替换的项目描述。
- 删除“单通道变化即证明故障”和“多通道一致即证明真实环境事件”的过度归因。
- 不写未实际执行的校准液流程；只允许记录真实完成的设置、清洁、检查、复测和比对。

## 8. 尚需预实验后冻结的内容

- `signal_quality`的计算公式、取值方向、有效范围和质量阈值。
- 每路心率每个十分钟窗口的最低`valid_minutes`及群体最少有效通道数。
- 各水质通道缺失率、尖峰、平线、变化率和漂移门控。
- `max_clock_skew_seconds`允许值及迟到记录重归窗策略。
- 探头清洁与检查频率、维护记录格式及独立比对方案。
- 光学封装的空载、固定反射面和活体对照验收标准。
