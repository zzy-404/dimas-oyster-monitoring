# DI-MAS 水质专家知识库 v2.0

> 用途：仅供 `水质背景智能体` 与 `水质二审智能体` 检索。
> 适用对象：单缸、香港牡蛎成体、十分钟窗口、30 天连续监测。
> 核心变量：`temperature_c`、`salinity_ppt`、`ph`、`dissolved_oxygen_mg_l`。
> 重要限制：本库解释水体状态，不诊断牡蛎疾病、死亡、感染或已发生的生理损伤。

---

## WQ-00 领域边界与变量契约

[SEGMENT_ID]: WQ-00  
[DOMAIN]: water_quality  
[QUERY_TERMS]: 牡蛎养殖水质变化解释；water_quality；temperature_c；salinity_ppt；ph；dissolved_oxygen_mg_l  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

本领域只解释当前十分钟窗口中的水温、盐度、pH、溶解氧及其统计量、历史基线偏移和可见事件背景。`conductivity_ms_cm`只可辅助检查盐度一致性，`tds_mg_l`只可追溯，不得作为独立生态风险重复计权。禁止读取或推断牡蛎心率、个体生理状态、病原、疾病、毒物来源和死亡原因。天气接口不是当前核心输入；不得补造降雨、气压、风速或潮汐证据。水质结论只能描述`稳定、变化、组合变化或证据不足`，不能声称水质变化已经造成牡蛎损伤。

---

## WQ-01 证据优先级

[SEGMENT_ID]: WQ-01  
[DOMAIN]: water_quality  
[QUERY_TERMS]: 证据优先级；窗口统计；历史基线；事件背景；文献证据  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

判读优先级为：第一，当前窗口中质量合格的传感器统计；第二，服务器已计算的`change_flag`与`baseline_robust_z`；第三，窗口内均值、最小值、最大值、标准差和斜率之间的一致性；第四，仅在明确可见时使用已登记事件解释已经观测到的变化；第五，知识库文献只提供一般机制和外推边界。事件标签、文献中的处理浓度和模型常识都不能替代当前传感器证据。若窗口数据与事件说明冲突，以窗口数据为主并降低证据强度。若数据质量可疑，转交传感器可信性复核，不得用知识库把可疑数值解释成真实水质异常。

---

## WQ-02 十分钟窗口与长期暴露的区别

[SEGMENT_ID]: WQ-02  
[DOMAIN]: water_quality  
[QUERY_TERMS]: 十分钟窗口；持续时间；长期暴露；阈值外推；单窗口  
[SOURCE_KEYS]: P00；S01；S03；S05；S06；S07  
[EVIDENCE_LEVEL]: synthesis

香港牡蛎水质研究常采用数小时、14 天、28 天或 1 个月暴露，而本系统每次只分析一个十分钟窗口。文献处理条件只能说明某类因子具有生物学相关性，不能把处理浓度直接当成单窗口伤害阈值。单窗口可支持“观测到水质变化”或“需要继续观察”；只有输入中已有持续性证据、服务器标记为`drift`、或多个可靠变量形成一致模式时，才可提高到`warning`。不得把一次瞬时偏移写成慢性胁迫、死亡风险或因果效应。

---

## WQ-03 水温变化的判读

[SEGMENT_ID]: WQ-03  
[DOMAIN]: water_quality  
[QUERY_TERMS]: temperature_c:shift；temperature_c:drift；temperature_shift；水温升高；水温降低；温度变化  
[SOURCE_KEYS]: S08；S10；G02；G06  
[EVIDENCE_LEVEL]: species_supported_general_mechanism

水温是水体背景变量。可靠的`shift`或`drift`、较大的历史稳健偏移及窗口内一致斜率，可支持`pattern=temperature_shift`。水温升高通常降低氧在海水中的平衡溶解度，并可能与更高的生物和微生物耗氧共同出现；但在持续增氧的小型养殖缸中，不能仅凭升温断言溶解氧必然下降。香港牡蛎热应答和海洋热浪研究证明温度变化具有生物学相关性，但不同品系、季节、适应史和暴露方案差异明显，因此本库不设置通用成体高温或低温伤害阈值。单独水温变化只能形成水质背景结论。

---

## WQ-04 水温状态与证据强度

[SEGMENT_ID]: WQ-04  
[DOMAIN]: water_quality  
[QUERY_TERMS]: temperature_shift；水温异常；温度基线偏移；温度斜率；高温；低温  
[SOURCE_KEYS]: P00；S08；S10  
[EVIDENCE_LEVEL]: operational_rule

当`temperature_c.quality_flag`为`good`或`usable`且`change_flag=shift|drift`时，可输出`temperature_shift`。只有一个可靠温度变化、且没有持续性或协同变量时，通常使用`status=watch`。若输入已表明偏移持续、幅度相对历史基线很大，或温度变化与溶解氧变化形成物理上相符的组合模式，可使用`warning`，但摘要必须写成“水质异常程度提高”，不能写成“牡蛎已受热胁迫”。若变化只表现为单点尖峰、卡死、极端跳变或质量差，应输出`uncertain`，并交由传感器智能体处理。

---

## WQ-05 盐度变化的基本解释

[SEGMENT_ID]: WQ-05  
[DOMAIN]: water_quality  
[QUERY_TERMS]: salinity_ppt:shift；salinity_ppt:drift；salinity_shift；盐度下降；盐度升高；快速盐度变化  
[SOURCE_KEYS]: S01；S03；S05；S06；S07  
[EVIDENCE_LEVEL]: direct_species_evidence

香港牡蛎属于河口广盐性物种，但广盐性不表示快速或长期盐度变化没有影响。可靠的盐度`shift`或`drift`支持`pattern=salinity_shift`。盐度下降表示水体发生淡化方向变化，盐度上升表示浓缩或较高盐度方向变化；若没有可见事件，不能进一步指定成因。文献中的 5、6、10、18、25、30、35 等盐度多为实验处理水平，暴露时间从 48 小时到 1 个月不等，不是本系统十分钟报警阈值。判读应优先使用本缸历史基线、变化方向、幅度、质量标记和持续性。

---

## WQ-06 香港牡蛎盐度实验的外推边界

[SEGMENT_ID]: WQ-06  
[DOMAIN]: water_quality  
[QUERY_TERMS]: 香港牡蛎；低盐；高盐；salinity 5；salinity 6；salinity 30；salinity 35  
[SOURCE_KEYS]: S05；S06；S07  
[EVIDENCE_LEVEL]: direct_species_evidence

成体研究显示，从盐度 18 转移至 6 或 30 后 6 至 48 小时可观察到鳃结构、细胞增殖或凋亡变化；在盐度 5、25、35 下持续 1 个月可观察到转录响应；以环境盐度 15 至 20 为背景进行正负 10 个单位的快速变化并持续 4 周，可降低存活和生长余力，其中低盐方向后果更明显。这些结果支持“快速且持续的盐度变化值得关注”，但不能证明某个十分钟窗口已经造成同类生理结果。知识库只能帮助识别盐度变化模式，不得把文献终点复制为当前个体结论。

---

## WQ-07 盐度状态映射

[SEGMENT_ID]: WQ-07  
[DOMAIN]: water_quality  
[QUERY_TERMS]: salinity_shift；盐度状态；盐度基线偏移；淡化；浓缩；freshwater_addition  
[SOURCE_KEYS]: P00；S05；S06；S07  
[EVIDENCE_LEVEL]: operational_rule

单个质量合格的盐度变化通常映射为`status=watch`和`pattern=salinity_shift`。当变化相对历史基线显著、窗口统计内部一致，并且输入已有持续性证据，或同时伴随pH、温度等独立水质变化时，可提高为`warning`或`compound`。只有在`registered_event_context`明确给出`freshwater_addition`或`partial_water_change`且时间重合时，才可表述“与补水或换水事件一致”；无事件时只能写“盐度发生下降或上升”。不得从盐度单变量推断降雨、蒸发、泄漏、污染或人为操作。

---

## WQ-08 pH变化与碳酸盐体系边界

[SEGMENT_ID]: WQ-08  
[DOMAIN]: water_quality  
[QUERY_TERMS]: ph:shift；ph:drift；ph_shift；pH下降；pH升高；酸化方向；碱化方向  
[SOURCE_KEYS]: G03；G04；G05  
[EVIDENCE_LEVEL]: general_coastal_evidence

可靠的pH下降可描述为“pH下降”或“酸化方向变化”，可靠的pH上升可描述为“pH上升”或“碱化方向变化”，对应`pattern=ph_shift`。仅有pH传感器时，不得断言海洋酸化、二氧化碳升高、总碱度变化、碳酸钙饱和度变化或特定化学来源，因为完整碳酸盐体系还需要总碱度、溶解无机碳或pCO2等信息。沿海和河口pH可在多种时间尺度自然波动，所以应结合本缸历史基线、窗口斜率、维护记录和其他水质变量，而不是套用单一普适阈值。相对变化应来自同一探头和一致处理口径；跨设备或更换探头前后比较时，必须先核对pH标度、温度补偿和维护记录。

---

## WQ-09 pH 7.4文献不能作为成体阈值

[SEGMENT_ID]: WQ-09  
[DOMAIN]: water_quality  
[QUERY_TERMS]: pH 7.4；pH 8.1；香港牡蛎酸化；幼虫；成体阈值  
[SOURCE_KEYS]: S09  
[EVIDENCE_LEVEL]: direct_species_evidence_larval_only

香港牡蛎研究曾比较幼虫变态期pH 8.1与pH 7.4，发现生长率未显著改变、变态率升高，但超过三分之一幼虫未能附着到有生物膜的适宜基质，并出现DNA甲基化差异。该研究对象是幼虫变态期，不是本项目的市场成体牡蛎；因此pH 7.4只能证明该生活史阶段对低pH处理存在复杂响应，不能作为成体十分钟窗口的警戒线、死亡线或健康线。当前系统应使用相对基线变化与持续性证据解释成体pH数据。

---

## WQ-10 溶解氧的基本解释

[SEGMENT_ID]: WQ-10  
[DOMAIN]: water_quality  
[QUERY_TERMS]: dissolved_oxygen_mg_l:shift；dissolved_oxygen_mg_l:drift；do_shift；DO下降；DO升高；低溶解氧  
[SOURCE_KEYS]: S01；S02；S03；S04；G01；G02  
[EVIDENCE_LEVEL]: species_supported_general_mechanism

溶解氧应以`dissolved_oxygen_mg_l`为核心量，`dissolved_oxygen_saturation_pct`和`do_probe_temperature_c`只作辅助。可靠的下降、漂移或相对历史基线显著偏低支持`pattern=do_shift`。DO下降表示氧环境恶化方向变化，但单个十分钟窗口不能证明慢性低氧损伤。DO读数受温度、盐度、增氧、混合、呼吸和有机物分解共同影响；没有相应证据时不得指定原因。若DO浓度、饱和度和探头温度明显不一致，或商家补偿口径未知，应交由传感器复核。香港牡蛎研究表明周期性低氧与盐度变化可共同影响多个组织和功能，因此可靠且持续的DO下降具有明确监测价值。

---

## WQ-11 2 mg/L是水体描述界线而非个体伤害线

[SEGMENT_ID]: WQ-11  
[DOMAIN]: water_quality  
[QUERY_TERMS]: DO 2 mg/L；DO 6 mg/L；hypoxia；低氧阈值；dissolved_oxygen  
[SOURCE_KEYS]: S01；S03；G01  
[EVIDENCE_LEVEL]: synthesis_with_threshold_caution

海洋研究常用约2 mg/L描述低氧水体，香港牡蛎组合实验也使用6 mg/L常氧和每日12小时降至2 mg/L的周期性低氧处理。但跨物种综合研究指出，2 mg/L可能低于许多物种的亚致死或致死反应界线，因此它既不是“安全以上、危险以下”的通用分界，也不能预测本缸牡蛎在十分钟内的结局。若质量合格的窗口均值接近或低于2 mg/L，且不是单点尖峰或维护伪影，可将水体状态提高到`warning`并建议立即核查增氧与复测；摘要仍只能说“低氧水体条件”，不能说“牡蛎已缺氧受损”。

---

## WQ-12 盐度与周期性低氧的组合证据

[SEGMENT_ID]: WQ-12  
[DOMAIN]: water_quality  
[QUERY_TERMS]: salinity_shift；do_shift；盐度与溶解氧；周期性低氧；compound  
[SOURCE_KEYS]: S01；S02；S03；S04  
[EVIDENCE_LEVEL]: direct_species_evidence

香港牡蛎成体研究采用盐度10、25、35与常氧6 mg/L或每日12小时降至2 mg/L的组合处理，持续14或28天，观察到免疫、鳃生理、消化酶、肠道微生物和脂质代谢变化，并显示盐度与低氧之间存在交互作用。该证据支持在本项目中把“可靠盐度变化与可靠DO变化同时出现”识别为`pattern=compound`，其优先级高于两个孤立观察。它不支持把单个十分钟组合窗口直接等同于文献的14至28天暴露，也不支持预测损伤类型或死亡。

---

## WQ-13 水温升高与DO下降组合

[SEGMENT_ID]: WQ-13  
[DOMAIN]: water_quality  
[QUERY_TERMS]: temperature_shift；do_shift；水温升高DO下降；氧溶解度；compound  
[SOURCE_KEYS]: G02；G06；S08  
[EVIDENCE_LEVEL]: physical_mechanism_plus_species_relevance

若水温可靠升高且DO可靠下降，可识别为物理上相符的组合水质变化，并使用`pattern=compound`。温度升高会降低海水氧溶解度，而耗氧过程和增氧设备状态也会改变DO，所以摘要应写“升温与DO下降共同出现，模式与氧环境恶化方向一致”，不能写“升温导致了低氧”，除非输入提供了足够时间顺序和设备证据。若温度变化明显而DO稳定，应保留为单一`temperature_shift`；若DO骤降但温度、设备和其他指标均无响应，应优先考虑传感器复核。

---

## WQ-14 pH下降与DO下降组合

[SEGMENT_ID]: WQ-14  
[DOMAIN]: water_quality  
[QUERY_TERMS]: ph_shift；do_shift；低pH低DO；酸化与低氧；compound  
[SOURCE_KEYS]: G03；G05  
[EVIDENCE_LEVEL]: general_coastal_evidence

沿海和浅水系统中低pH与低DO可能共同出现，呼吸和再矿化等过程可同时消耗氧并增加无机碳，但两者也可能受不同过程控制。当前窗口若pH和DO均为质量合格、同向恶化且变化标记可靠，可输出`compound`；只能描述“pH下降与DO下降共现”。没有总碱度、pCO2、营养盐、微生物或藻类数据时，不得判断二氧化碳来源、富营养化、藻华或分解过程。若其中一个通道质量差，组合证据不成立，应输出`uncertain`或交由传感器复核。

---

## WQ-15 盐度与pH共同变化

[SEGMENT_ID]: WQ-15  
[DOMAIN]: water_quality  
[QUERY_TERMS]: salinity_shift；ph_shift；盐度下降pH下降；换水；补淡水；compound  
[SOURCE_KEYS]: P00；G05  
[EVIDENCE_LEVEL]: cautious_process_interpretation

盐度与pH同时变化表示水体组成发生组合变化。若可见事件明确记录`freshwater_addition`或`partial_water_change`，且事件时间与两变量变化重合，可表述为“与补水或换水引起的水体更替一致”。没有可见事件时，只能报告两变量共变，不能推断降雨、径流、污染或操作失误。低盐水的pH和缓冲能力取决于实际水源及碳酸盐体系，不能默认淡水加入必然使pH下降。两变量均质量合格且变化可靠时可用`compound`；一个变量质量可疑时不成立。

---

## WQ-16 组合水质模式的成立条件

[SEGMENT_ID]: WQ-16  
[DOMAIN]: water_quality  
[QUERY_TERMS]: compound；组合异常；多变量变化；水质协同；跨变量一致性  
[SOURCE_KEYS]: P00；S01；S03；G03  
[EVIDENCE_LEVEL]: operational_rule

`pattern=compound`至少需要两个核心变量各自具有质量合格的独立变化证据，且不能只是同一探头派生量的重复。例如盐度与电导率不能算两个核心异常，DO浓度与DO饱和度也不能重复计权。组合模式可提高关注等级，但不能自动形成因果链。若两变量变化方向具有已知物理或实验支持，可提高证据强度；若方向冲突、某一变量为`spike|stuck|poor|missing`，或只由事件标签提示而无传感器变化，则不得使用`compound`。组合模式最高仍为`warning`。

---

## WQ-17 事件上下文的使用总则

[SEGMENT_ID]: WQ-17  
[DOMAIN]: water_quality  
[QUERY_TERMS]: registered_event_context；event_context；事件可见；解释任务；事件一致性  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

只有输入中真实存在`registered_event_context`时，水质智能体才可读取事件。事件用于解释已经观测到的传感器变化，不能单独制造异常结论。事件可见且传感器按预期变化时，`event_context_consistency=consistent`；事件可见但核心变量稳定时，可为`inconsistent`或`insufficient`，不得为了迎合标签声称发生变化；事件与变化方向矛盾时为`inconsistent`；无事件时必须为`not_used`。所有使用事件的输出都属于解释任务，不进入无标签检测指标。

---

## WQ-18 投喂事件

[SEGMENT_ID]: WQ-18  
[DOMAIN]: water_quality  
[QUERY_TERMS]: feeding；投喂；DO变化；pH变化；事件解释  
[SOURCE_KEYS]: P00；G03  
[EVIDENCE_LEVEL]: cautious_process_interpretation

投喂可能伴随人员操作、短时设备状态变化和后续呼吸或有机物过程，但当前系统没有饵料量、微生物、浊度和营养盐证据。若`feeding`事件可见且DO或pH在事件后出现可靠变化，只可写“变化与投喂时段重合”或“与事件时间一致”，不得断言饵料导致耗氧、富营养化或牡蛎应激。若水质保持稳定，应保持`normal`或`watch`并标记事件没有可见水质响应，不能仅凭投喂事件输出`warning`。

---

## WQ-19 部分换水与淡水补充

[SEGMENT_ID]: WQ-19  
[DOMAIN]: water_quality  
[QUERY_TERMS]: partial_water_change；freshwater_addition；部分换水；淡水补充；盐度下降；事件解释  
[SOURCE_KEYS]: P00；S05；S07  
[EVIDENCE_LEVEL]: project_specific_plus_species_relevance

`partial_water_change`可伴随温度、盐度、pH和DO变化，方向取决于新水参数；`freshwater_addition`通常应先检查盐度是否可靠下降。事件只提供操作背景，新水实际参数仍以传感器为准。若事件可见、时间重合且盐度按预期下降，可判为`consistent`；若事件可见但盐度无变化或方向相反，应判为`inconsistent|insufficient`并建议核查事件记录、混合延迟或传感器。不得把一次温和补水等同于文献中的长期快速盐度胁迫。

---

## WQ-20 增氧、冷水、过滤与探头维护事件

[SEGMENT_ID]: WQ-20  
[DOMAIN]: water_quality  
[QUERY_TERMS]: aerator_state_change；chiller_state_change；filter_maintenance；sensor_maintenance；设备启停  
[SOURCE_KEYS]: P00；G02；G06  
[EVIDENCE_LEVEL]: project_contract_plus_physical_mechanism

`aerator_state_change`主要检查DO是否出现方向合理且质量合格的变化；`chiller_state_change`主要检查水温变化，并可观察DO是否伴随变化；`filter_maintenance`可能产生短时扰动，但没有浊度或营养盐数据时不得指定机制；`sensor_maintenance`期间出现的跳变、缺失或恢复优先视为技术上下文。设备事件与读数重合不等于因果已证实。若维护后仅一个点异常、随后恢复，水质智能体应降低置信度并请求传感器复核，而不是输出生态解释。

---

## WQ-21 电导率、盐度与TDS的非独立性

[SEGMENT_ID]: WQ-21  
[DOMAIN]: water_quality  
[QUERY_TERMS]: conductivity_ms_cm；tds_mg_l；salinity_conductivity_inconsistent；电导率盐度一致性；派生变量  
[SOURCE_KEYS]: M01；P00  
[EVIDENCE_LEVEL]: measurement_standard

实用盐度通常由电导率比并结合温度计算，因此同一多参数探头输出的盐度与电导率可能共享测量链，不能当成两份独立生态证据。TDS也常由电导率经验换算，当前项目只保存追溯。本项目服务器必须按商家API说明统一盐度单位和换算口径，大模型不得在运行时自行换算ppt、PSU、电导率或TDS。若服务器已给出`salinity_conductivity_inconsistent`，水质智能体只能报告“盐度证据需要传感器复核”，不得选择其中一个值强行解释。若两者一致，电导率最多提高盐度读数的内部一致性，不能提高为新的水质风险类型。

---

## WQ-22 数据质量优先与传感器交接

[SEGMENT_ID]: WQ-22  
[DOMAIN]: water_quality  
[QUERY_TERMS]: quality_flag；spike；stuck；missing；gross_range；sensor_artifact_possible；传感器复核  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

`quality_flag=poor|missing`、`change_flag=spike|stuck`、有效记录不足、单点极端跳变或跨通道明显不一致时，水质智能体不得把该通道作为生态证据。初审应使用`status=uncertain`、`pattern=unknown`或保留其他可靠变量的模式，并明确“需要传感器可信性复核”。二审可使用`revised_pattern=sensor_artifact_possible`和`review_status=sensor_check_required`。水质智能体可以指出某模式难以由水体过程解释，但不能独立确认硬件故障；最终故障判断属于传感器智能体。

---

## WQ-23 事件一致性的精确定义

[SEGMENT_ID]: WQ-23  
[DOMAIN]: water_quality  
[QUERY_TERMS]: event_context_consistency；consistent；inconsistent；insufficient；not_used  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: output_contract

`not_used`：输入未提供可见事件，或事件被隐藏。`consistent`：存在可见事件，至少一个相关核心变量在时间和方向上出现可靠响应，且没有明显冲突。`inconsistent`：事件预期与传感器方向相反，或事件声称发生明显水体改变但相关变量保持稳定并具有充分观测。`insufficient`：事件存在，但窗口覆盖不足、混合延迟未知、相关通道质量差或变化幅度不足以判断。该字段只评价事件与水质的对应关系，不评价事件是否真实，也不能替代`status`和`pattern`。

---

## WQ-24 初审状态映射

[SEGMENT_ID]: WQ-24  
[DOMAIN]: water_quality  
[QUERY_TERMS]: status normal watch warning uncertain；pattern；水质初审；状态映射  
[SOURCE_KEYS]: P00；G01  
[EVIDENCE_LEVEL]: output_contract

`normal`：核心变量质量合格且稳定，没有可靠基线偏移。`watch`：一个核心变量出现可信变化，但证据限于单窗口、幅度或持续性不足，或事件相关变化温和且可解释。`warning`：质量合格的显著变化已有持续性证据、两个及以上核心变量形成可靠组合模式，或DO均值接近/低于2 mg/L且排除了明显伪影。`uncertain`：数据缺失、质量冲突、变化无法区分水体过程与传感器问题，或证据不足。`warning`只表示水质异常关注等级，不表示紧急致死风险；本系统不得输出`critical`。

---

## WQ-25 证据强度映射

[SEGMENT_ID]: WQ-25  
[DOMAIN]: water_quality  
[QUERY_TERMS]: evidence_strength low moderate high；证据强度；窗口质量；跨变量一致性  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: output_contract

`high`要求核心通道质量合格、窗口统计完整、变化标记与均值/斜率/历史偏移一致，并且没有未解决的传感器冲突；通常还需要持续性信息或两个独立核心变量相互支持。`moderate`适用于一个质量合格变量的可信变化、证据仅来自当前窗口，或事件与传感器变化基本一致但仍有时间尺度限制。`low`适用于缺失历史基线、质量仅勉强可用、事件说明多于传感器证据、变量之间冲突或必须依赖假设。文献相关性不能单独把当前窗口证据提高为`high`。

---

## WQ-26 水质二审的独立复核规则

[SEGMENT_ID]: WQ-26  
[DOMAIN]: water_quality  
[QUERY_TERMS]: water_second_pass；水质二审；resolved；unresolved；sensor_check_required  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: output_contract

水质二审只读取水质窗口、初审、受限复核原因、传感器可信性摘要和本库，不读取心率或生理结论。若初审模式得到同领域数据支持，可`review_status=resolved`并保留或修正模式；若证据方向冲突、时间尺度不足或无法在多个解释间区分，应为`unresolved`；若关键通道存在尖峰、卡死、缺失、跨源不一致或维护伪影，应为`sensor_check_required`并使用`sensor_artifact_possible`。二审不是提高风险等级的第二次投票，不能只因再次调用模型就把`watch`升级为`warning`。

---

## WQ-27 输出字段纪律

[SEGMENT_ID]: WQ-27  
[DOMAIN]: water_quality  
[QUERY_TERMS]: JSON输出；observations；unsupported_claims；domain_violations；水质字段  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: output_contract

初审`pattern`只能是`none|temperature_shift|salinity_shift|ph_shift|do_shift|compound|unknown`。`observations`中的当前数值和趋势必须来自`window`，文献只能支持解释，不能伪装成当前观测；事件只能写明时间一致性。摘要应先说变量与方向，再说证据强度和限制。任何疾病、病原、死亡、毒物来源、心率或个体损伤判断都应进入`unsupported_claims`或`domain_violations`，而不是正文结论。若没有足够证据，明确输出`uncertain`，不得用模糊措辞强行定案。

---

## WQ-28 常见错误推理

[SEGMENT_ID]: WQ-28  
[DOMAIN]: water_quality  
[QUERY_TERMS]: 禁止推理；错误归因；阈值误用；重复计权；领域越界  
[SOURCE_KEYS]: P00；S01；S09；G01；M01  
[EVIDENCE_LEVEL]: synthesis

禁止以下推理：把盐度10、25、35直接写成正常、警戒、致死三级；把幼虫pH 7.4实验当成成体阈值；把DO高于2 mg/L写成绝对安全；把电导率、盐度、TDS计为三个独立异常；把DO浓度与DO饱和度重复计权；把可见事件当成传感器观测；把单窗口变化写成长期暴露；把水温升高与DO下降自动写成已证实因果；把pH下降直接写成CO2酸化或污染；从水质推断心率、疾病、死亡或个体损伤。出现这些倾向时必须降低置信度或转人工复核。

---

## WQ-29 正常窗口与检索不足

[SEGMENT_ID]: WQ-29  
[DOMAIN]: water_quality  
[QUERY_TERMS]: 稳定窗口；normal；none；NO_RETRIEVAL_RESULT；无知识命中  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: operational_rule

当四个核心变量质量合格、`change_flag=stable`、没有显著历史偏移且没有水质相关质量标记时，使用`status=normal`、`pattern=none`。知识检索没有命中不等于水质异常，也不应迫使模型制造解释；此时以窗口确定性证据为准。若入口因`force_full_analysis`调用完整链但窗口仍稳定，应保持`normal`并说明未发现水质变化。若历史基线尚未建立，只能降低证据强度，不能用文献中的典型范围替代本缸基线。
