# DI-MAS 传感器可信性知识库 v2.0

> 用途：仅供 `传感器可信性智能体` 检索。
> 适用系统：单缸香港牡蛎连续监测；十分钟分析窗口；水质多参数探头与 8 路 VCNL4040 光学心率链路。
> 核心任务：判断当前数据是否足以支持后续水质与生理解释，不诊断具体硬件根因。
> 重要限制：本库不解释生态风险、牡蛎应激、疾病、死亡或事件成因。

---

## SEN-00 领域边界与输入输出契约

[SEGMENT_ID]: SEN-00  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: 传感器可信性；sensor_context；data_quality；water_channel_quality；heart_rate_channel_quality；输出枚举  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

本智能体只读取服务器生成的质量上下文。全局字段为`window_valid`、`water_quality_valid`、`heart_rate_valid`、`max_clock_skew_seconds`、`late_record_count`、`duplicate_record_count`和`flags`；每个水质通道只含`mean`、`valid_count`、`expected_count`、`missing_rate`、`quality_flag`、`change_flag`；O01至O08只含`oyster_id`、`valid_minutes`、`missing_rate`、`signal_quality`、`quality_flag`。智能体看不到原始波形、BPM、窗口标准差、斜率、事件标签或其他智能体结论。输出字段为`agent`、`status`、`pattern`、`suspect_variables`、`observations`、`block_ecological_interpretation`、`evidence_strength`、`summary`、`unsupported_claims`和`domain_violations`。只能使用`status=reliable|suspected_fault|fault|uncertain`及`pattern=none|missing|spike|stuck|drift|gross_range|cross_sensor_inconsistency|heart_rate_signal_quality|multiple|unknown`。

---

## SEN-01 证据优先级与服务器规则优先

[SEGMENT_ID]: SEN-01  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: 证据优先级；deterministic；quality_flag；flags；RAG；服务器规则  
[SOURCE_KEYS]: P00；Q01；Q02；Q03；Q04  
[EVIDENCE_LEVEL]: project_contract

判读优先级为：第一，服务器确定性质量门控与`flags`；第二，通道`quality_flag`、有效数、缺失率及时间完整性；第三，服务器已生成的`change_flag`；第四，知识库只用于解释质量标记的含义和外推边界。大模型不能重新计算或推翻服务器的质量标记，也不能凭知识库示例覆盖冻结规则。若检索结果与输入字段冲突，以当前输入和服务器规则为准；若关键字段缺失、枚举不明或证据互相冲突，输出`uncertain`，而不是补造数值或根因。

---

## SEN-02 数据异常、数据失效与硬件根因必须分开

[SEGMENT_ID]: SEN-02  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: 数据异常；数据失效；硬件根因；fault；suspected_fault；因果边界  
[SOURCE_KEYS]: P00；Q04；Q05  
[EVIDENCE_LEVEL]: synthesis

数值变化不等于数据失效，数据失效也不等于已经定位具体硬件根因。`spike`、`stuck`、`drift`或跨变量不一致首先是观测模式；只有服务器质量规则表明数据不可接受时，才能使用`fault`。这里的`fault`表示故障级数据质量结论，不是具体硬件根因结论。窗口统计不能证明探头损坏、导线进水、I²C总线故障、供电中断、API错误或服务器算法错误。具体根因需要原始记录、通信日志、维护检查或独立比对。

---

## SEN-03 实时质量控制测试族

[SEGMENT_ID]: SEN-03  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: QARTOD；gap；gross_range；spike；rate_of_change；flat_line；multivariate  
[SOURCE_KEYS]: Q01；Q02；Q03；Q04  
[EVIDENCE_LEVEL]: authoritative_standard

QARTOD对温盐、DO和pH连续数据采用相近的测试族：到达时间或缺口、语法完整性、粗范围、尖峰、变化率、平线及多变量一致性。粗范围只筛除传感器或运营者定义范围外的数据；尖峰关注相邻点之间的孤立突变；变化率关注过快升降；平线关注连续重复值；多变量测试只提供辅助一致性证据。本项目的原始测试由服务器完成，本智能体只读取其汇总标记，不能在缺少原始序列时重新执行这些测试。

---

## SEN-04 质量标记不是自动删除规则

[SEGMENT_ID]: SEN-04  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: quality_flag；pass；suspect；fail；missing；high_interest；保留数据  
[SOURCE_KEYS]: Q04  
[EVIDENCE_LEVEL]: authoritative_standard

QARTOD把质量标记区分为通过、未评价、可疑或高关注、失败和缺失。可疑标记既可能表示质量问题，也可能表示真实而少见、需要人工关注的事件，因此不能自动删除或改写成设备故障；失败标记才表示未通过关键实时质量检查、当前不宜用于解释；缺失是占位状态，不等于零值。DI-MAS不直接照搬QARTOD数值编码，而是保留这一语义：`suspected_fault`要求复核，`fault`阻止依赖该数据作结论，历史原始数据和原始质量标记均应保留。

---

## SEN-05 阈值必须来自本地预实验与冻结规则

[SEGMENT_ID]: SEN-05  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: threshold；missing_rate；signal_quality；本地阈值；预实验；冻结规则  
[SOURCE_KEYS]: P00；Q01；Q02；Q03  
[EVIDENCE_LEVEL]: operational_rule

QARTOD明确要求运营者依据设备能力、本地历史统计和监测目的设定并记录阈值，手册示例不是通用阈值。本知识库不自行设置`signal_quality`阈值，不新增缺失率、尖峰、平线、变化率或时钟偏差界线。上述判据应在预实验后由服务器规则统一冻结，并保存版本号。智能体只能服从输入中的`quality_flag`、有效性布尔值和技术`flags`；若服务器尚未给出规则，不得让大模型临场决定阈值。

---

## SEN-06 时间戳与窗口对齐

[SEGMENT_ID]: SEN-06  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: timestamp_gap；clock_skew；max_clock_skew_seconds；window_valid；NTP；时间对齐  
[SOURCE_KEYS]: P00；Q01；Q02；Q03；Q07  
[EVIDENCE_LEVEL]: synthesis

十分钟窗口内的跨通道比较必须建立在统一时间基准上。`window_valid=false`、`timestamp_gap`或服务器判定超限的`clock_skew`会降低同步解释的可信性。NTP可用于同步Jetson、ESP32上游服务器及其他计算节点，但RFC 5905不替本项目规定允许偏差；是否超限仍由服务器冻结规则决定。`max_clock_skew_seconds`只是观测到的最大偏差，不能单独定位是哪台设备时钟错误。时间完整性失败时，不得把不同时间的数据拼成同步水质与心率响应。

---

## SEN-07 迟到记录与重复记录

[SEGMENT_ID]: SEN-07  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: late_record_count；duplicate_record_count；重复记录；迟到数据；窗口统计偏差  
[SOURCE_KEYS]: P00；Q01；Q02；Q03  
[EVIDENCE_LEVEL]: operational_rule

`late_record_count`表示记录未在预期窗口处理时到达，`duplicate_record_count`表示相同记录被重复接收或写入；`duplicate_records`是对应的服务器技术标记。二者都属于数据管道质量问题，可能改变有效计数、均值或窗口归属，但不能证明探头本体故障。若服务器已经去重并重新归窗，智能体不得再次扣除；若`flags`表明问题足以使窗口无效，应使用`missing`或`multiple`并阻断解释。具体原因可能位于采集、传输、API、数据库或重试逻辑，当前上下文不能定位。

---

## SEN-08 缺失率与有效计数

[SEGMENT_ID]: SEN-08  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: missing；missing_rate；valid_count；expected_count；water_channel_missing；数据完整性  
[SOURCE_KEYS]: P00；Q01；Q02；Q03；Q04  
[EVIDENCE_LEVEL]: operational_rule

每个水质通道应联合读取`valid_count`、`expected_count`和`missing_rate`，心率通道应联合读取`valid_minutes`、`missing_rate`和`quality_flag`。缺失表示未取得可用观测，不能当作数值零，也不能解释为水质下降或牡蛎心率停止。单通道缺失、多通道同时缺失和全窗口失效对应不同影响范围，但缺失率是否超限必须服从服务器规则。若仍有足够独立有效通道，可标记具体变量为`suspected_fault`；若关键领域被判无效，则使用`fault`或`uncertain`。

---

## SEN-09 粗范围只用于结构性筛查

[SEGMENT_ID]: SEN-09  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: gross_range；物理范围；temperature_c；salinity_ppt；ph；dissolved_oxygen_mg_l  
[SOURCE_KEYS]: P00；Q01；Q02；Q03  
[EVIDENCE_LEVEL]: project_contract

B6入口采用水温-2至60℃、盐度0至60、pH 0至14、DO 0至30 mg/L作为宽松的结构性粗范围。它们用于发现单位、解析或明显不可能值，不是香港牡蛎养殖安全线、损伤线、报警线或校准标准。若服务器给出`gross_range`或相应质量失败，智能体应质疑该变量；若数值位于粗范围内，也不能据此宣布传感器准确或生态条件安全。更窄的运营范围只能由本地历史和冻结协议确定。

---

## SEN-10 尖峰不能仅靠十分钟均值确认

[SEGMENT_ID]: SEN-10  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: spike；single_point；change_flag；相邻数据；十分钟均值；原始序列缺失  
[SOURCE_KEYS]: P00；Q01；Q02；Q03；Q04  
[EVIDENCE_LEVEL]: synthesis

标准尖峰测试需要比较相邻观测，孤立尖峰还可能是值得保留的真实事件。当前传感器上下文只提供十分钟均值和服务器生成的`change_flag`，不提供逐分钟原始序列，因此大模型不能自行确认尖峰幅度、方向或发生时刻。只有`quality_flag`、`flags`或`change_flag`明确承载服务器尖峰结论时，才可使用`pattern=spike`。没有该证据时，异常均值只能标为`unknown`或交由其他领域解释，不能反推单点故障。

---

## SEN-11 漂移模式不等于校准漂移

[SEGMENT_ID]: SEN-11  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: drift；change_flag；calibration_drift；长期趋势；维护记录；参考比对  
[SOURCE_KEYS]: P00；Q01；Q02；Q03；Q05  
[EVIDENCE_LEVEL]: synthesis

`change_flag=drift`表示服务器在时间序列中检测到持续方向变化，但这种数据趋势可能来自真实水体变化、探头污染、补偿输入变化或仪器漂移。它不能单独证明校准漂移。确认校准漂移通常需要清洁前后检查、独立参考测量、维护记录或原始响应复核。智能体可输出`pattern=drift`并降低可信度，但摘要应写“持续趋势需核查”，不得写“传感器已失准”，除非输入中的确定性质量规则已经将其判为失败。

---

## SEN-12 平线与卡死的保守解释

[SEGMENT_ID]: SEN-12  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: stuck；flat_line；重复值；probe_stuck；稳定水体；数值精度  
[SOURCE_KEYS]: P00；Q01；Q02；Q03  
[EVIDENCE_LEVEL]: synthesis

连续完全相同的值可能来自探头或数据采集平台卡死，但小型恒温、增氧养殖缸也可能在有限显示精度下长时间稳定。平线判定必须考虑重复次数、容差、采样分辨率和窗口长度，这些由服务器完成。当前上下文没有原始序列，只有`probe_stuck`或质量标记明确时才可使用`pattern=stuck`。单个十分钟均值不变化不能证明卡死；即使判为卡死，也不能仅凭窗口统计区分探头、缓存、数据库或接口故障。

---

## SEN-13 跨变量一致性只能作辅助证据

[SEGMENT_ID]: SEN-13  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: cross_sensor_inconsistency；multivariate；单通道突变；多通道一致；独立证据  
[SOURCE_KEYS]: P00；Q01；Q02；Q03  
[EVIDENCE_LEVEL]: synthesis

QARTOD把多变量检查列为建议性测试，并要求根据本地变量关系谨慎建模。单变量独自变化可能是局部真实变化、响应时间差或传感器问题，不能直接证明故障；多个变量同向变化可能是真实水体事件，也可能来自共享探头、供电、时间戳或计算链路，不能直接证明环境变化。只有关系明确、变量来源相对独立且服务器已给出一致性规则时，才能提高证据强度。否则使用`cross_sensor_inconsistency`或`unknown`并说明证据局限。

---

## SEN-14 水质多参数链路存在共享故障域

[SEGMENT_ID]: SEN-14  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: 多参数探头；shared_failure_domain；API；供电；时间戳；多通道同时异常  
[SOURCE_KEYS]: P00；Q02；Q03；Q05  
[EVIDENCE_LEVEL]: project_specific_synthesis

本项目水温、盐度、pH、DO及辅助电导率、TDS来自同一套多参数采集系统，可能共享同一探头、供电、API和时间戳链路。多项同时缺失、同时跳变或时间戳同时异常时，证据数量不能按变量个数简单累加；这既可能是共同水体变化，也可能是共享链路问题。智能体应在`observations`中注明共享故障域，并避免声称“多个独立传感器相互验证”。只有存在独立设备或人工比对时，才可把它当作额外独立证据。

---

## SEN-15 盐度、电导率与TDS不是三份证据

[SEGMENT_ID]: SEN-15  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: salinity_conductivity_inconsistent；salinity_ppt；conductivity_ms_cm；tds_mg_l；PSS-78  
[SOURCE_KEYS]: P00；Q01；Q05；Q06  
[EVIDENCE_LEVEL]: authoritative_synthesis

实用盐度PSS-78本质上与海水电导率测量相关，商用多参数探头中的盐度和TDS也常由电导率及温度补偿派生。因此盐度、电导率和TDS不是三份独立证据，不能因三者同时变化就把可信度计算三次。当前B6只允许电导率辅助检查盐度一致性，TDS只作追溯。当服务器给出`salinity_conductivity_inconsistent`时，可使用`cross_sensor_inconsistency`并质疑盐度链路；没有该标记时，智能体不能凭未知商家公式自行复算盐度。

---

## SEN-16 DO浓度、饱和度与补偿变量存在依赖

[SEGMENT_ID]: SEN-16  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: dissolved_oxygen_mg_l；dissolved_oxygen_saturation_pct；do_probe_temperature_c；温盐补偿；DO质量  
[SOURCE_KEYS]: P00；Q02；Q05  
[EVIDENCE_LEVEL]: authoritative_synthesis

DO浓度受探头技术、温度、盐度及补偿设置影响，DO饱和度又由DO浓度和温度、盐度、气压等信息计算或换算。DO浓度与DO饱和度不是两份独立证据，`do_probe_temperature_c`也只是补偿或核查辅助量。本智能体当前只看到DO核心通道的均值和质量摘要，不能验证商家补偿公式。若服务器已发现DO与温盐补偿关系不一致，应质疑DO；若没有一致性标记，不能仅因DO随温度变化就判定探头故障或真实低氧。

---

## SEN-17 pH质量受测量口径与补偿影响

[SEGMENT_ID]: SEN-17  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: pH；pH_scale；temperature_compensation；salinity_compensation；quality_flag；海水版探头  
[SOURCE_KEYS]: P00；Q03；Q05  
[EVIDENCE_LEVEL]: authoritative_synthesis

海水pH测量可能受温度、盐度、压力补偿、传感器技术及pH标度影响。QARTOD要求数据提供者明确测量和处理口径，但当前B6上下文不含标度、补偿参数或原始电位，因此只能服从服务器`quality_flag`和一致性检查。pH突变不能自动解释为电极漂移，稳定读数也不能证明准确。实验记录应如实保存商家海水版设置、清洁、检查和实际比对，不得在未实施时写成“经标准液校准后使用”。

---

## SEN-18 水质领域有效性与变量级影响范围

[SEGMENT_ID]: SEN-18  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: water_quality_valid；water_channel_missing；suspect_variables；变量级阻断；核心水质通道  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

`water_quality_valid=false`表示当前水质领域整体不具备可靠解释条件，应输出阻断；若整体仍有效但某一核心通道质量差，应在`suspect_variables`中只列该变量，并避免把其结论扩展到其他可靠通道。辅助电导率或TDS异常只影响盐度一致性评估，不能自动使所有水质变量失效。当前工作流只有全局`block_ecological_interpretation`，无法精确表达每个变量的阻断范围，因此摘要必须写明“哪些变量不可用、哪些仍可用”，并在后续版本改为变量级门控。

---

## SEN-19 八路光学心率链路的共享结构

[SEGMENT_ID]: SEN-19  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: VCNL4040；TCA9548A；ESP32；Jetson；O01；O08；共享链路  
[SOURCE_KEYS]: P00；D01；D02；H01；H02  
[EVIDENCE_LEVEL]: project_specific_synthesis

O01至O08各使用VCNL4040光学通道，经TCA9548A选择后由ESP32采集，再上传至Jetson服务器计算心率及质量指标。每只牡蛎具有局部光学耦合、安装和运动伪影风险，但8路共享多路开关、主控、供电、上传链路和算法版本。单路质量变差更支持“局部通道需检查”，多路同时变差则必须同时考虑共享链路问题；然而多路同步变化也可能来自共同操作或环境影响。传感器智能体看不到事件和原始波形，不能在这些解释之间定案。

---

## SEN-20 I²C带宽足够但总线根因不可由窗口统计确认

[SEGMENT_ID]: SEN-20  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: I2C；IIC；400kHz；VCNL4040；TCA9548A；带宽；总线故障  
[SOURCE_KEYS]: D01；D02；P00  
[EVIDENCE_LEVEL]: hardware_specification

VCNL4040和TCA9548A均支持最高400 kHz的I²C快速模式；VCNL4040输出为12或16位接近数据，TCA9548A可依次选择8个下游通道。即使计入选通、寄存器地址、应答和重试，8路分钟级轮询的数据量远低于总线容量，因此“数据量太大导致I²C必然不够”不成立。实际可靠性仍取决于上拉、电压、布线、电容、轮询程序、超时和复位。B6没有ACK、超时、通道选择或总线复位日志，故不能仅凭多路缺失宣称I²C故障。

---

## SEN-21 signal_quality只接受服务器定义

[SEGMENT_ID]: SEN-21  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: signal_quality；heart_rate_signal_poor；质量指标；预实验；原始波形不可见  
[SOURCE_KEYS]: P00；H01；H02  
[EVIDENCE_LEVEL]: project_contract

`signal_quality`应由服务器根据预实验冻结的波形质量算法产生，可综合有效脉冲、峰间稳定性、信噪特征或伪影比例，但具体公式和阈值必须在方法中公开。本智能体只读取该结果，不自行设置`signal_quality`阈值，也不能从数值猜测原始波形形态。若`quality_flag`或`heart_rate_signal_poor`表明质量不足，应使用`heart_rate_signal_quality`并标记对应O编号；低质量只表示该通道心率不可可靠解释，不表示牡蛎生理异常。

---

## SEN-22 有效分钟数与有效个体数门控

[SEGMENT_ID]: SEN-22  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: valid_minutes；heart_rate_valid；heart_rate_channels_below_minimum；O01-O08；missing_rate  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

每路心率的`valid_minutes`、`missing_rate`、`signal_quality`和`quality_flag`共同决定该个体能否进入当前窗口的生理分析。8路是计划监测数量，不代表每个窗口必须把8路全部当作有效，也不允许把低质量或缺失通道算成异常个体。若`heart_rate_channels_below_minimum`或`heart_rate_valid=false`，当前群体生理解释应被阻断；若只有少数通道质量差但服务器仍判整体有效，应剔除相应通道并保留其O编号，不能把其缺失补成群体响应。

---

## SEN-23 单路与多路心率质量异常

[SEGMENT_ID]: SEN-23  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: 单通道；多通道；O01；O08；heart_rate_signal_quality；shared_failure_domain  
[SOURCE_KEYS]: P00；D01；D02；H02  
[EVIDENCE_LEVEL]: synthesis

当仅一个O通道质量差而其余通道正常时，可优先检查该通道的光学耦合、安装和个体运动，但这些只是待核查假设，不是根因结论。当多个O通道同窗变差时，共享多路开关、ESP32、供电、上传或算法链路的可能性上升，但共同扰动也可能让多个真实信号同时变差。智能体应列出受影响通道和同时性，使用`heart_rate_signal_quality`或`multiple`，不得把“单路”等同于局部硬件故障，也不得把“多路”等同于真实生理事件。

---

## SEN-24 光学测量伪影与防水结构边界

[SEGMENT_ID]: SEN-24  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: optical_artifact；VCNL4040；运动伪影；光学串扰；树脂；窗口；安装  
[SOURCE_KEYS]: D01；H01；H02；P00  
[EVIDENCE_LEVEL]: synthesis

反射式光学心率信号可能受传感器与壳体距离、安装松动、牡蛎运动、环境光、窗口污染及发射端到接收端的直接反射影响。VCNL4040具备背景光抑制和串扰消除功能，但不能替代合适的机械遮光、光学窗口和实测验证。透明树脂是否产生不可接受串扰必须通过空载、固定反射面和活体对照试验确认。B6看不到原始光强和波形，最多根据`signal_quality`标记数据不可用，不能判断具体是树脂、防水、位置还是个体运动造成。

---

## SEN-25 海水长期部署的清洁、附着与记录

[SEGMENT_ID]: SEN-25  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: biofouling；cleaning；maintenance；drift；海水；维护记录；长期监测  
[SOURCE_KEYS]: Q05；Q01；Q02；Q03；P00  
[EVIDENCE_LEVEL]: authoritative_synthesis

USGS连续监测指南指出，海水环境中的生物附着、沉积、腐蚀和高湿度会影响长期传感器记录；清洁、检查、参考比对和维护记录是区分真实变化与仪器漂移的重要证据。知识库不能假定本项目已经实施某项校准，也不能因没有校准液就自动判数据无效。论文只能如实记录实际完成的商家设置、部署前检查、运行中清洁、异常复测和独立比对。维护记录缺失会降低根因判断能力，但不自动把所有窗口判为`fault`。

---

## SEN-26 status状态映射

[SEGMENT_ID]: SEN-26  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: reliable；suspected_fault；fault；uncertain；status映射；质量门控  
[SOURCE_KEYS]: P00；Q04  
[EVIDENCE_LEVEL]: operational_rule

`reliable`用于窗口和相关领域均有效、无实质质量标记且各关键通道满足冻结规则的情况。`suspected_fault`用于非关键质量告警、个别通道可疑但仍有足够有效数据，或质量标记要求复核但尚未达到失败级的情况。`fault`只用于服务器确定性规则已把相关领域或关键变量判为不可用的情况；它不证明具体硬件根因。`uncertain`用于输入不完整、标记冲突、规则尚未冻结或现有字段无法区分真实变化与数据问题。`evidence_strength=high`通常要求确定性门控或多项相互支持的可见质量事实，`moderate`用于单项明确但未失败的质量证据，`low`用于缺失、冲突或主要依赖一般知识的判断；它不是故障概率。不得使用旧状态或任何自创状态。

---

## SEN-27 pattern模式映射

[SEGMENT_ID]: SEN-27  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: pattern；none；missing；spike；stuck；drift；gross_range；multiple；unknown  
[SOURCE_KEYS]: P00；Q01；Q02；Q03  
[EVIDENCE_LEVEL]: operational_rule

无质量问题时使用`none`；缺失或有效数不足使用`missing`；服务器明确标记尖峰、卡死、漂移或粗范围失败时分别使用`spike`、`stuck`、`drift`、`gross_range`；盐度与电导率等关系不一致时使用`cross_sensor_inconsistency`；心率通道信号质量不足时使用`heart_rate_signal_quality`；同时存在两类以上实质问题时使用`multiple`；证据不足或无法映射时使用`unknown`。模式描述观测质量类型，不编码设备根因、生态原因或风险等级。

---

## SEN-28 全局阻断字段的保守用法与结构缺口

[SEGMENT_ID]: SEN-28  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: block_ecological_interpretation；blocked_domains；blocked_variables；water_quality_valid；heart_rate_valid  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract_limitation

当前B6只有`block_ecological_interpretation`一个全局布尔值，不能区分“只阻断心率”“只阻断水质”或“只阻断某变量”。现版本的安全回退是：当`water_quality_valid=false`、`heart_rate_valid=false`或任一核心领域达到`fault`时设为true，并在`suspect_variables`和摘要中明确实际影响范围；个别心率通道可疑但群体门控仍有效时不必全局阻断。此做法可能过度阻断，但可避免用失效数据形成跨域结论。B6后续应新增`blocked_domains`或`blocked_variables`，知识库本身不能修复字段粒度。

---

## SEN-29 证据输出、禁区与人工升级

[SEGMENT_ID]: SEN-29  
[DOMAIN]: sensor_plausibility  
[QUERY_TERMS]: observations；suspect_variables；evidence_source；unsupported_claims；domain_violations；人工复核  
[SOURCE_KEYS]: P00；Q04  
[EVIDENCE_LEVEL]: project_contract

`suspect_variables`只能列输入中实际存在的水质变量或O01至O08；每条`observations`应写明变量、可见质量事实及`evidence_source=quality_flag|cross_sensor|rag`，不得写未观测根因。`summary`只能概括可见事实、受影响范围和核查需求；无法支持的主张写入`unsupported_claims`，领域越界写入`domain_violations`。智能体不得诊断疾病、牡蛎应激或死亡，不得把事件标签当作传感器证据，不得解释污染来源、天气原因或最终风险等级。无法解决的冲突使用`uncertain`并要求人工核查原始数据、通信日志或维护记录。
