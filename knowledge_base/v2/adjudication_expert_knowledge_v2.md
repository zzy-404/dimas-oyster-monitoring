# DI-MAS 仲裁规则知识库 v2.0

> 用途：仅供 `首轮跨域仲裁智能体` 与 `最终仲裁智能体` 检索。
> 适用系统：单缸香港牡蛎连续监测；十分钟分析窗口；水质、个体心率与传感器可信性三类初审；按需启动水质和生理双领域二审。
> 核心原则：程序确定性门控高于生成式判断；当前证据高于知识与病例；事件只解释已观测变化；任何未解决冲突均不得包装成自动定案。
> 重要限制：本库不提供疾病、污染、死亡或未测变量诊断，也不设置大模型自报分数阈值。

---

## ADJ-00 仲裁职责与输入输出契约

[SEGMENT_ID]: ADJ-00  
[DOMAIN]: adjudication  
[QUERY_TERMS]: 领域隔离证据仲裁；首轮跨域仲裁；最终仲裁；输入输出契约；人工复核规则  
[SOURCE_KEYS]: P00；P01  
[EVIDENCE_LEVEL]: project_contract

首轮仲裁只综合确定性入口上下文、水质初审、生理初审、传感器初审、整理后的仲裁规则和冻结的已审核病例；最终仲裁还可读取水质二审与生理二审。首轮输出必须包含`agent`、`adjudication_status`、`status`、`risk_type`、`evidence_strength`、`evidence`、`conflicts_detected`、`summary`、`action`、`needs_human_review`、`unsupported_claims`、`domain_violations`和`memory_candidate`。最终输出以`conflicts_resolved`和`conflicts_remaining`替代`adjudication_status`与`conflicts_detected`。仲裁负责证据整合与保守路由，不重算原始传感器指标，不越过领域智能体诊断具体成因。

---

## ADJ-01 核心证据优先级

[SEGMENT_ID]: ADJ-01  
[DOMAIN]: adjudication  
[QUERY_TERMS]: 证据优先级；确定性规则；当前观测；历史基线；专家知识；已审核病例；事件背景  
[SOURCE_KEYS]: P00；P01；G01；G02  
[EVIDENCE_LEVEL]: project_contract_supported

证据类型优先级固定为：`确定性质量与时间规则 > 当前质量合格的传感器观测 > 个体心率相对自身历史基线 > 专家知识与已审核病例 > 可见事件背景`。这不是让三个智能体按状态多数投票，而是先确定哪些证据可用，再判断可用证据支持何种有限结论。当前观测与服务器规则冲突时服从服务器；知识分段或病例与当前观测冲突时服从当前观测并登记冲突；事件标签只能解释已经观测到的变化。任何低优先级材料都不能覆盖解析失败、结构校验问题、时间错位或传感器阻断。

---

## ADJ-02 首轮定案矩阵

[SEGMENT_ID]: ADJ-02  
[DOMAIN]: adjudication  
[QUERY_TERMS]: 首轮定案；final；second_pass_required；sensor_check_required；uncertain；决策矩阵  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

首轮仅在所有初审和仲裁结构可解析、没有校验问题、没有无依据结论或领域越界、没有冲突、传感器门控与结论一致且结论具有结构化证据时，才可用`adjudication_status=final`。需要重新核查两个独立领域时用`second_pass_required`；传感器可靠性是主问题且无需跨域定因时，可用`sensor_check_required`并配`status=sensor_check`；无法判断应走何种保守路径时用`uncertain`。`sensor_check_required`本身不保证启动双领域二审，真正是否二审由后续确定性代码综合校验结果、冲突和人工复核请求决定。

---

## ADJ-03 确定性二审触发不可被知识库覆盖

[SEGMENT_ID]: ADJ-03  
[DOMAIN]: adjudication  
[QUERY_TERMS]: 二审触发；解析失败；结构校验；unsupported_claims；domain_violations；conflicts_detected；needs_human_review  
[SOURCE_KEYS]: P00；P03；P04  
[EVIDENCE_LEVEL]: deterministic_rule

满足任一条件即由代码启动双领域二审：任一初审或首轮仲裁解析失败；任一结构校验存在问题；`unsupported_claims`或`domain_violations`非空；首轮`adjudication_status=second_pass_required|uncertain`；`needs_human_review=true`；`conflicts_detected`非空；`status=warning`却没有结构化`evidence`；传感器阻断与首轮状态不一致。知识库、病例相似度、叙述流畅度和`evidence_strength`均无权取消这些触发。触发器只决定是否复核，不等于已经确认异常原因，也不保证二审后自动定案。

---

## ADJ-04 最终仲裁的保守降级

[SEGMENT_ID]: ADJ-04  
[DOMAIN]: adjudication  
[QUERY_TERMS]: 最终仲裁；保守降级；conflicts_remaining；unresolved；解析失败；insufficient_evidence  
[SOURCE_KEYS]: P00；P03；P04；G01；G02  
[EVIDENCE_LEVEL]: deterministic_rule

若任一二审解析失败、结构校验失败、`review_status=unresolved`，或最终输出仍含`conflicts_remaining`、`unsupported_claims`、`domain_violations`、非法枚举或非法字段，确定性解析器必须降级为`status=uncertain`、`risk_type=insufficient_evidence`、`evidence_strength=low`和`needs_human_review=true`。若任一二审明确`review_status=sensor_check_required`且没有更高优先级的结构错误，则最终采用`status=sensor_check`与`risk_type=sensor_anomaly`并要求人工检查。仲裁智能体不得通过省略冲突、改写字段或提高证据强度绕过降级。

---

## ADJ-05 状态与风险类型配对

[SEGMENT_ID]: ADJ-05  
[DOMAIN]: adjudication  
[QUERY_TERMS]: status；risk_type；normal；watch；warning；sensor_check；uncertain；状态配对  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

只允许`status=normal|watch|warning|sensor_check|uncertain`，最高等级为`warning`，不存在更高自动风险等级。只允许`risk_type=none|water_quality_shift|physiological_deviation|combined_anomaly|sensor_anomaly|insufficient_evidence`。强制配对为：`normal`与`none`；`sensor_check`与`sensor_anomaly`；`uncertain`与`insufficient_evidence`。`watch`或`warning`应按实际证据选择水质变化、生理偏离或组合异常，不能配`none`。单领域证据足够时可以定为对应单领域风险，不要求水质和心率必须同时异常。

---

## ADJ-06 normal、watch与warning语义

[SEGMENT_ID]: ADJ-06  
[DOMAIN]: adjudication  
[QUERY_TERMS]: normal语义；watch语义；warning语义；单领域异常；持续观察；结构化证据  
[SOURCE_KEYS]: P00；P02  
[EVIDENCE_LEVEL]: operational_rule

`normal`表示当前十分钟窗口未发现需要完整解释的可靠异常，不表示牡蛎永久健康或系统绝对无风险。`watch`表示可靠但有限的变化、单领域偏离、持续性尚不足或需要后续窗口确认，适合继续观察。`warning`表示当前可靠证据已达到明确非正常、需要研究者关注的程度，可以来自强单领域证据或两个相对独立领域的一致异常；它必须列出结构化证据，不能只靠文献、病例或事件标签。状态反映当前证据与处置优先级，不是死亡概率、疾病分期或养殖场自动控制指令。

---

## ADJ-07 sensor_check与uncertain语义

[SEGMENT_ID]: ADJ-07  
[DOMAIN]: adjudication  
[QUERY_TERMS]: sensor_check语义；uncertain语义；数据质量；人工检查；证据不足  
[SOURCE_KEYS]: P00；G01；G02  
[EVIDENCE_LEVEL]: operational_rule

`sensor_check`表示数据质量或同步问题足以阻断相应生态解释，首要行动是检查探头、心率通道、时间戳或数据链路；它不是“已经证明硬件损坏”。`uncertain`表示证据缺失、冲突、结构异常或领域复核后仍不能形成可靠结论，首要行动是人工复核原始记录和上下文。二者都不是系统静默失败：应保留窗口、理由和候选病例。区别在于前者已有明确的数据可信性检查方向，后者尚不能把问题稳定归入传感器或生态类别。

---

## ADJ-08 evidence_strength不是概率

[SEGMENT_ID]: ADJ-08  
[DOMAIN]: adjudication  
[QUERY_TERMS]: evidence_strength；low；moderate；high；证据强度；不是概率；不设阈值  
[SOURCE_KEYS]: P00；G01；G03  
[EVIDENCE_LEVEL]: synthesis

`evidence_strength=low|moderate|high`是对证据充分性、可靠性和独立性的有序描述，不是模型正确率、风险概率或校准后的置信度。`low`适用于证据缺口、仅有辅助材料或质量受限；`moderate`适用于至少一个可靠领域具有直接当前证据；`high`要求多项可靠且相对独立的当前证据一致、没有未解决冲突。来自同一多参数探头的盐度、电导率和TDS，或来自同一心率链路的派生指标，不得重复计数。不得设置“模型分数达到某值即可定案”的规则，二审完全由确定性触发器决定。

---

## ADJ-09 结构化证据最低要求

[SEGMENT_ID]: ADJ-09  
[DOMAIN]: adjudication  
[QUERY_TERMS]: evidence；source；variable；observation；supports；reliability；结构化证据  
[SOURCE_KEYS]: P00；G01；G02  
[EVIDENCE_LEVEL]: project_contract_supported

每条`evidence`应包含`source`、`variable`、`observation`、`supports`和`reliability`。`source`只能来自`deterministic|water_quality_agent|physiological_agent|sensor_agent|adjudicator`；`variable`指向实际字段或明确的领域模式；`observation`陈述已观察事实；`supports`只写该事实直接支持的有限结论；`reliability`只能为`low|moderate|high`。知识分段和历史病例只能作为解释依据写入摘要，不能伪装成当前传感器观测。若`warning`没有任何合法结构化证据，代码必定启动二审。

---

## ADJ-10 传感器门控先决定证据可用范围

[SEGMENT_ID]: ADJ-10  
[DOMAIN]: adjudication  
[QUERY_TERMS]: 传感器优先；block_ecological_interpretation；sensor_plausibility；blocked_domains；blocked_variables  
[SOURCE_KEYS]: P00；P03；P04  
[EVIDENCE_LEVEL]: project_contract

传感器智能体先决定“哪些输入能用于生态解释”，不能据此诊断水质成因或牡蛎状态。当`block_ecological_interpretation=true`时，仲裁不得继续把受影响观测解释为水质变化或生理偏离，应输出`sensor_check`、启动二审或在范围不清时转`uncertain`。当前B6 v1.4只有全局布尔门控，无法表达仅水质、仅心率或单一变量失效；因此在结构升级前采用全局阻断是保守回退。未来增加`blocked_domains`或`blocked_variables`后，才可保留未受影响领域的独立结论；知识库不能自行假设这种细粒度字段已经存在。

---

## ADJ-11 水质单领域异常

[SEGMENT_ID]: ADJ-11  
[DOMAIN]: adjudication  
[QUERY_TERMS]: water_quality_shift；水质单领域异常；心率稳定；watch；warning  
[SOURCE_KEYS]: P00；P02  
[EVIDENCE_LEVEL]: operational_rule

当水质初审基于质量合格的水温、盐度、pH或DO给出可靠变化，而生理证据稳定、尚未响应或不足时，可输出`risk_type=water_quality_shift`。短暂或持续性不足的变化通常为`watch`；幅度、持续性或组合模式已有可靠结构化证据时可为`warning`。不得因为心率没有同步异常而否定水质观测，也不得声称水质已经造成牡蛎损伤。摘要应同时写明“当前未见可靠同步生理偏离”或“生理证据不足”，以区分单领域结论与完整因果链。

---

## ADJ-12 生理单领域异常

[SEGMENT_ID]: ADJ-12  
[DOMAIN]: adjudication  
[QUERY_TERMS]: physiological_deviation；生理单领域异常；水质稳定；心率偏离；未测变量  
[SOURCE_KEYS]: P00；P02  
[EVIDENCE_LEVEL]: operational_rule

当多个有效个体的心率相对自身历史基线形成可靠群体偏离，而已测水质未见对应变化时，可输出`risk_type=physiological_deviation`。证据有限或需确认持续性时用`watch`；群体模式清晰、通道质量可靠且证据充分时可用`warning`。不得把这种不一致改写成低氧、酸化、盐度胁迫、污染、疾病或死亡；只能说“当前已测水质未解释该生理偏离，可能存在响应时差或未测因素，原因待复核”。单个低质量个体不能代表群体生理异常。

---

## ADJ-13 组合异常

[SEGMENT_ID]: ADJ-13  
[DOMAIN]: adjudication  
[QUERY_TERMS]: combined_anomaly；组合异常；水质与生理同时异常；独立证据；跨域一致  
[SOURCE_KEYS]: P00；P02  
[EVIDENCE_LEVEL]: operational_rule

仅当水质和生理两域分别具有质量合格、可追溯且相对独立的当前证据时，才可用`risk_type=combined_anomaly`。组合异常表示“同一分析阶段观察到水质变化与群体生理偏离”，不自动证明前者导致后者。来自事件标签、知识库或病例的相似描述不构成第三份当前证据；共享设备或共享派生变量也不能重复计权。若时间对齐、响应顺序或传感器可靠性仍有疑问，应登记冲突并二审，而不是用“多域一致”掩盖证据依赖。

---

## ADJ-14 跨域一致只能提高支持度

[SEGMENT_ID]: ADJ-14  
[DOMAIN]: adjudication  
[QUERY_TERMS]: water_physio一致；跨域一致；相关不等于因果；证据支持度；时间顺序  
[SOURCE_KEYS]: P00；P02；G01  
[EVIDENCE_LEVEL]: synthesis

可靠水质变化与可靠群体心率偏离在时间上接近、方向与一般机制不矛盾时，可以提高“组合异常”的支持度并减少偶然解释，但仍只能使用“同时出现”“与……一致”或“可能相关”。要声称因果还需要明确时间顺序、重复事件、恢复过程、混杂控制或专门实验，本项目单个十分钟窗口通常不具备这些条件。若两域变化由同一时间戳错误、共享供电问题或低质量窗口造成，它们不算独立一致证据。仲裁必须先通过传感器门控，再讨论跨域一致。

---

## ADJ-15 跨域不一致与响应延迟

[SEGMENT_ID]: ADJ-15  
[DOMAIN]: adjudication  
[QUERY_TERMS]: water_physio不一致；响应延迟；未测变量；单领域结论；证据不足  
[SOURCE_KEYS]: P00；P02  
[EVIDENCE_LEVEL]: synthesis

水质与生理不一致不等于某个智能体必然错误。可能情形包括生理响应滞后、水质变化短暂、个体适应差异、心率信号缺失、已测变量不能覆盖真实影响因素，或两域中的一域证据不足。若一域证据本身充分，可保留对应单领域`watch`或`warning`；若仲裁试图建立跨域因果但证据互不支持，应记录`water_physio`冲突并二审。未测氨氮、病原、食物条件或行为等只能列为证据缺口，不能从心率和四项水质反推其具体存在。

---

## ADJ-16 冲突记录的一般格式

[SEGMENT_ID]: ADJ-16  
[DOMAIN]: adjudication  
[QUERY_TERMS]: conflicts_detected；conflict_type；severity；冲突记录；二审理由  
[SOURCE_KEYS]: P00；P03  
[EVIDENCE_LEVEL]: project_contract

首轮`conflicts_detected`中的每项必须包含`conflict_type`、`description`和`severity`。`conflict_type`只允许`sensor_plausibility|water_physio|event_water|knowledge_conflict|memory_conflict`；`severity`只允许`low|moderate|high`。`description`应指出冲突双方及缺失的判定证据，而不是直接选择一个叙述。只要列表非空，确定性代码就启动二审，因此不得为避免二审而隐藏真实冲突；同样也不应把“一个领域正常、另一个领域有可靠单域异常”机械写成冲突，除非它妨碍当前综合结论。

---

## ADJ-17 sensor_plausibility冲突

[SEGMENT_ID]: ADJ-17  
[DOMAIN]: adjudication  
[QUERY_TERMS]: sensor_plausibility冲突；质量门控；传感器阻断；观测异常；生态解释  
[SOURCE_KEYS]: P00；P03；P04  
[EVIDENCE_LEVEL]: operational_rule

当领域智能体把被传感器标为不可用或需质疑的数据解释成真实水质或生理异常，或传感器门控范围与首轮状态不一致时，登记`sensor_plausibility`。若质量问题明确阻断解释，首选`sensor_check`；若只能确认部分证据受影响但当前v1.4无法表达阻断范围，使用`uncertain`并人工复核。传感器智能体的`reliable`也只表示未发现足以阻断的质量问题，不证明生态结论正确。冲突解决需要质量标记、原始记录或设备检查，不能仅靠领域知识说服模型。

---

## ADJ-18 water_physio冲突

[SEGMENT_ID]: ADJ-18  
[DOMAIN]: adjudication  
[QUERY_TERMS]: water_physio冲突；水质生理矛盾；因果链；二审；领域隔离  
[SOURCE_KEYS]: P00；P02；P03  
[EVIDENCE_LEVEL]: operational_rule

当水质与生理结论在拟议的综合解释上互不支持、时间关系不清，或某一智能体越权替另一领域下结论时，登记`water_physio`。二审必须让水质和生理各自在隔离上下文中重新核查自己的证据，再由最终仲裁比较；不能把另一领域的原始数值偷偷写入二审提示。若两域各自结论都成立但没有因果证据，可解决为两个并列现象或`combined_anomaly`，摘要保留因果不确定性。若任一域仍未决，则最终转`uncertain`而不是强行选择一方。

---

## ADJ-19 event_water冲突

[SEGMENT_ID]: ADJ-19  
[DOMAIN]: adjudication  
[QUERY_TERMS]: event_water冲突；可见事件；换水；淡水加入；事件与水质不一致  
[SOURCE_KEYS]: P00；P01；P02  
[EVIDENCE_LEVEL]: project_contract

只有`registered_event_context`实际可见时，才可能登记`event_water`。当登记事件预期的方向与质量合格的水质观测不一致、事件时间与窗口不重叠，或事件说明被用来替代传感器证据时，应记录该冲突。解决时以当前水质观测和时间戳为主，可得出“本窗口未观察到与登记事件一致的水质响应”或“事件解释未获当前数据支持”。不得因此声称事件记录错误，也不得凭事件标签修改盐度、pH、DO或温度的质量状态。

---

## ADJ-20 knowledge_conflict冲突

[SEGMENT_ID]: ADJ-20  
[DOMAIN]: adjudication  
[QUERY_TERMS]: knowledge_conflict；知识库冲突；文献阈值；当前观测；外推边界  
[SOURCE_KEYS]: P00；G03；G05  
[EVIDENCE_LEVEL]: synthesis

当召回分段彼此矛盾、引用条件与当前对象或时间尺度不匹配，或一般机制与当前可靠观测不一致时，登记`knowledge_conflict`。知识库只能帮助解释机制、边界和禁用表述，不能把文献处理浓度当成本项目十分钟阈值，也不能覆盖当前传感器质量与历史基线。若当前证据本身充分，可忽略不适用分段并说明理由；若知识冲突影响风险类型或行动建议，必须二审或人工复核。没有文献命中不等于当前数据无效，有文献命中也不等于结论已被证明。

---

## ADJ-21 memory_conflict冲突

[SEGMENT_ID]: ADJ-21  
[DOMAIN]: adjudication  
[QUERY_TERMS]: memory_conflict；已审核病例；病例相似度；当前证据；历史病例冲突  
[SOURCE_KEYS]: P00；P04；G05  
[EVIDENCE_LEVEL]: operational_rule

当冻结的已审核病例与当前窗口在关键变量方向、传感器状态、时间尺度或冲突模式上不一致，却被用于支持同一结论时，登记`memory_conflict`。病例相似只提供比较线索，不是标签复制器；当前可靠证据始终优先。若病例只是表面相似，应降低其权重或不使用；若多个已审核病例相互冲突，应保留冲突并依据当前证据定案，当前证据不足时转人工。待审核草稿本中的病例绝不能进入该检索上下文，未经人工确认的生成内容不具有“已审核病例”权重。

---

## ADJ-22 事件盲测与可见事件的严格隔离

[SEGMENT_ID]: ADJ-22  
[DOMAIN]: adjudication  
[QUERY_TERMS]: visible_to_agents；event_context_used；eligible_for_detection_metric；隐藏事件；盲测；registered_event_context  
[SOURCE_KEYS]: P00；P01；P02  
[EVIDENCE_LEVEL]: deterministic_rule

当`visible_to_agents=false`时，事件类型、阶段、时间和备注不得进入任何智能体上下文、RAG查询、病例查询或仲裁输入；此类窗口可用`eligible_for_detection_metric=true`评估系统能否独立检出变化。只有事件存在且`visible_to_agents=true`时，入口才加入`registered_event_context`并令`event_context_used=true`；此时事件只用于解释已测变化，不能构成异常检测证据或传感器可靠性证据。仲裁不得猜测被隐藏事件，也不得因没有事件上下文就虚构天气、换水、喂食或设备操作。

---

## ADJ-23 专家RAG的权重与使用边界

[SEGMENT_ID]: ADJ-23  
[DOMAIN]: adjudication  
[QUERY_TERMS]: 专家RAG；仲裁规则检索；检索增强生成；来源追溯；不能替代当前证据  
[SOURCE_KEYS]: P00；G02；G03；G05  
[EVIDENCE_LEVEL]: synthesis

整理后的专家RAG用于补充证据优先级、冲突定义、领域边界和安全措辞。召回文本是模型上下文，不是数据库自动证明；模型仍可能误读、拼接或生成无依据内容，因此所有结论必须回指当前结构化输入。RAG分段不得修改字段枚举、确定性触发或传感器门控。若召回内容缺少来源键、明显不适用或与项目契约冲突，应忽略并可记录`knowledge_conflict`。最终输出无需堆砌文献句子，应优先给出窗口证据和具体缺口。

---

## ADJ-24 冻结已审核病例的权重

[SEGMENT_ID]: ADJ-24  
[DOMAIN]: adjudication  
[QUERY_TERMS]: verified病例；冻结病例；病例检索；相似模式；人工审核；辅助证据  
[SOURCE_KEYS]: P00；P04；G01；G05  
[EVIDENCE_LEVEL]: project_rule_supported

只有人工审核后进入冻结`verified`知识库的病例才能被首轮和最终仲裁检索。使用时应比较关键变量、方向、持续性、传感器质量、领域模式与冲突类型；不满足这些条件的相似文本应忽略。已审核病例可以帮助保持表述一致、提示应核查的证据和发现重复模式，但不能提高当前低质量传感器的可靠性，也不能替当前窗口分配风险类型。若病例与当前证据冲突，当前证据优先并登记`memory_conflict`；无病例命中不是自动二审理由。

---

## ADJ-25 无召回或召回不足的安全回退

[SEGMENT_ID]: ADJ-25  
[DOMAIN]: adjudication  
[QUERY_TERMS]: 无检索命中；空RAG；召回不足；安全回退；当前证据定案  
[SOURCE_KEYS]: P00；G01；G02；G05  
[EVIDENCE_LEVEL]: operational_rule

当仲裁规则或已审核病例没有有效召回时，不得补造知识、病例编号或来源。若当前确定性规则和领域证据完整且无冲突，仍可按项目契约形成有限定案；若结论依赖缺失的机制、阈值或历史类比，则降低`evidence_strength`、列出证据缺口并在必要时二审或人工复核。召回数量多也不代表证据更强，重复分段、同源材料和相似病例只能计为一类辅助支持。安全回退的核心是缩小结论，不是默认把所有窗口判为异常。

---

## ADJ-26 unsupported_claims处理

[SEGMENT_ID]: ADJ-26  
[DOMAIN]: adjudication  
[QUERY_TERMS]: unsupported_claims；无依据结论；幻觉；未测变量；因果声称；二审  
[SOURCE_KEYS]: P00；G02；G03  
[EVIDENCE_LEVEL]: deterministic_rule_supported

凡输出包含输入、知识来源或已审核病例无法支撑的具体事实或因果链，均应写入`unsupported_claims`。典型情形包括凭心率断言低氧或酸化、凭水质断言牡蛎已经受损、凭事件标签断言传感器变化、凭病例复制当前标签，以及声称已测得未输入的氨氮、病原、毒物或天气。首轮该列表非空必定触发二审；最终该列表非空必定降级为`uncertain`并人工复核。正确做法是删除无依据断言、保留可观察事实并明确证据缺口，而不是清空列表后继续保留原断言。

---

## ADJ-27 domain_violations处理

[SEGMENT_ID]: ADJ-27  
[DOMAIN]: adjudication  
[QUERY_TERMS]: domain_violations；领域越界；水质智能体；生理智能体；传感器智能体；信息隔离  
[SOURCE_KEYS]: P00；P03；P04  
[EVIDENCE_LEVEL]: deterministic_rule

`domain_violations`记录推理路径越界，而非简单记录结论真假。水质智能体不得读取或推断个体心率与生理损伤；生理智能体不得读取水质数值、事件类型或据心率指定环境原因；传感器智能体不得诊断生态胁迫、疾病或死亡；水质和生理二审也必须遵守各自受限简报。任何非空越界列表都会启动二审，最终仍非空则降级人工复核。仲裁可重新使用合法证据形成更窄结论，但不能因为结论听起来合理就接受越界推理链。

---

## ADJ-28 水质二审边界

[SEGMENT_ID]: ADJ-28  
[DOMAIN]: adjudication  
[QUERY_TERMS]: water_second_pass；水质二审；review_status；revised_pattern；受限简报  
[SOURCE_KEYS]: P00；P03  
[EVIDENCE_LEVEL]: project_contract

水质二审只可使用水质窗口上下文、水质初审、传感器可信性摘要、首轮生成的水质受限简报和水质知识库；不得读取牡蛎个体心率、群体异常比例或生理初审原文。其输出必须包含`agent=water_second_pass`、`review_status`、`revised_pattern`、`evidence_strength`、`supporting_evidence`、`evidence_gaps`、`summary`、`unsupported_claims`和`domain_violations`。电导率与TDS只辅助盐度一致性。二审目标是复核本领域证据是否足以支持模式，不是替最终仲裁决定跨域风险或诊断牡蛎损伤。

---

## ADJ-29 生理二审边界

[SEGMENT_ID]: ADJ-29  
[DOMAIN]: adjudication  
[QUERY_TERMS]: physiological_second_pass；生理二审；review_status；revised_pattern；O01至O08  
[SOURCE_KEYS]: P00；P03  
[EVIDENCE_LEVEL]: project_contract

生理二审只可使用生理窗口上下文、生理初审、心率通道可信性摘要、首轮生成的生理受限简报和生理知识库；不得读取水温、盐度、pH、DO数值或事件类型。其输出必须包含`agent=physiological_second_pass`、`review_status`、`revised_pattern`、`evidence_strength`、`supporting_evidence`、`evidence_gaps`、`summary`、`unsupported_claims`和`domain_violations`。它只复核O01至O08的个体相对基线、群体方向、异常比例和信号质量，不能把心率偏离指定为低氧、酸化、污染、疾病或死亡。

---

## ADJ-30 二审状态与最终冲突处置

[SEGMENT_ID]: ADJ-30  
[DOMAIN]: adjudication  
[QUERY_TERMS]: resolved；unresolved；sensor_check_required；conflicts_resolved；conflicts_remaining；最终定案  
[SOURCE_KEYS]: P00；P03；P04  
[EVIDENCE_LEVEL]: deterministic_rule

二审`review_status`只允许`resolved|unresolved|sensor_check_required`。`resolved`表示该领域已在合法证据内回答复核问题，不等于确认跨域因果；`unresolved`表示证据仍不足或矛盾，最终必须`uncertain`；`sensor_check_required`表示该领域解释被数据可信性阻断，最终优先`sensor_check`。最终仲裁应把每个已解决冲突及其依据写入`conflicts_resolved`，把任何仍缺证据的冲突保留在`conflicts_remaining`。不得把“二审已经运行”误当作“冲突已经解决”；后者非空会被确定性解析器降级。

---

## ADJ-31 人工复核与action边界

[SEGMENT_ID]: ADJ-31  
[DOMAIN]: adjudication  
[QUERY_TERMS]: needs_human_review；人工复核；action；待办；非实时盯守；研究系统  
[SOURCE_KEYS]: P00；P04；G01；G04  
[EVIDENCE_LEVEL]: project_rule_supported

`needs_human_review=true`表示当前窗口已形成异步待办，需要研究者或受邀专家查看原始记录、设备状态和上下文；不表示必须有人实时盯住Dify，也不表示工作流内部会暂停等待点击。`action`应给出与状态一致的最小下一步：`watch`继续观察后续窗口，`warning`复核原始数据并关注持续性，`sensor_check`检查对应通道与时间链，`uncertain`核查冲突和缺失证据。界面可显示红色待办或发送一次通知，但仲裁不能声称已经自动换水、调温、增氧或完成实验室检测。

---

## ADJ-32 memory_candidate与双库人工门控

[SEGMENT_ID]: ADJ-32  
[DOMAIN]: adjudication  
[QUERY_TERMS]: memory_candidate；pending；verified；待审核病例；人工晋升；candidate_id；病例合并  
[SOURCE_KEYS]: P00；P04；G01；G02  
[EVIDENCE_LEVEL]: project_contract_supported

正常常规窗口通常令`memory_candidate=null`。非正常且具有复用价值的模式可输出`eligible=true`、允许的`case_type`与简洁`pattern`；允许类型仅为`water_quality_shift|physiological_deviation|combined_anomaly|sensor_anomaly|uncertain_case`。确定性节点生成`candidate_id`、`evidence_window_ids`和`review_status=pending`后写入待审核草稿本；写入失败不阻断分析，只提示人工补录。待审病例不得被已审核病例检索，也不得自动晋升；人工审核后才能进入冻结`verified`库。相邻十分钟候选应在审核或后续服务器层按连续事件段合并，不能把每个窗口都当成独立科学病例。

---

## ADJ-33 安全措辞、禁用诊断与最终回退

[SEGMENT_ID]: ADJ-33  
[DOMAIN]: adjudication  
[QUERY_TERMS]: 安全措辞；疾病；污染；死亡；因果边界；无召回；人工复核；最终回退  
[SOURCE_KEYS]: P00；P02；G01；G02；G03  
[EVIDENCE_LEVEL]: synthesis

优先使用“本窗口观察到”“与……同时出现”“与一般机制一致”“可能相关”“证据不足以识别原因”“需人工复核”。禁止仅凭当前水质和心率数据确认疾病、病原感染、中毒、重金属、农药、藻毒素、污染来源、非法排放、死亡或未测氨氮；也不得把可见事件写成确定因果。若输入结构、质量门控、二审结果或检索材料不能支持合法枚举，应选择`uncertain`或`sensor_check`，保留证据缺口与下一步，而不是创造新状态、新风险类型或具体病因。仲裁输出服务于论文方法验证，不替代水产专家、实验室检测和现场处置判断。
