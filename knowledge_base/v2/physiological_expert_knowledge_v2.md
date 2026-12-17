# DI-MAS 生理专家知识库 v2.0

> 用途：仅供 '生理初审智能体' 与 '生理二审智能体' 检索。  
> 适用对象：单缸、香港牡蛎成体、8 只心率个体、十分钟窗口、30 天连续监测。  
> 核心输入：服务器已计算的每只牡蛎 BPM 统计、个体基线偏移、稳健 Z 分数、异常标记、群体异常比例和信号质量。  
> 重要限制：本库只解释心率证据强弱，不诊断水质成因、天气事件、疾病、感染、污染来源、死亡原因或阀门状态。

---

## PHY-00 领域边界与变量契约

[SEGMENT_ID]: PHY-00  
[DOMAIN]: physiological  
[QUERY_TERMS]: 生理初审；physiological；heart_rate；bpm_mean；robust_z；abnormal_ratio；status；pattern  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

生理领域只能读取服务器为心率模块准备的字段：O01 至 O08 的 bpm_mean、bpm_min、bpm_max、bpm_std、valid_minutes、missing_rate、signal_quality、quality_flag、baseline_bpm、baseline_mad、deviation_pct、robust_z、direction、abnormal，以及群体字段 expected_oyster_count、minimum_valid_oyster_count、valid_oyster_count、abnormal_oyster_count、abnormal_ratio、median_robust_z、group_direction、baseline_ready。不得读取水质、事件、设备开关、其他智能体结论或病例库结论。输出只能使用 status=normal|watch|warning|uncertain，pattern=stable|group_elevated|group_depressed|mixed|insufficient_valid_individuals|unknown，evidence_strength=low|moderate|high。

---

## PHY-01 证据优先级

[SEGMENT_ID]: PHY-01  
[DOMAIN]: physiological  
[QUERY_TERMS]: 证据优先级；baseline_ready；quality_flag；valid_oyster_count；abnormal；median_robust_z  
[SOURCE_KEYS]: P00；H06  
[EVIDENCE_LEVEL]: project_contract

判读优先级为：第一，baseline_ready 是否为 true；第二，当前窗口是否有足够有效个体和足够有效分钟；第三，每只牡蛎的 quality_flag、missing_rate 与 signal_quality；第四，服务器已计算的 abnormal、robust_z、direction、abnormal_ratio 和 median_robust_z；第五，知识库文献只提供心率作为生理指标的依据和外推边界。大模型不能重新计算或推翻服务器的异常标记，不能把低质量或缺失通道补成异常，也不能为了形成结论而引入未输入的环境变量。证据冲突时优先降低 evidence_strength，并输出 uncertain 或提交二审。

---

## PHY-02 心率是生理代理指标而非原因诊断

[SEGMENT_ID]: PHY-02  
[DOMAIN]: physiological  
[QUERY_TERMS]: 心率；生命体征；生理状态；cardiac activity；biosensor；cause_forbidden  
[SOURCE_KEYS]: H01；H05；H06；H07  
[EVIDENCE_LEVEL]: synthesis

牡蛎和其他双壳类的心脏活动可反映个体代谢状态、外界扰动响应和整体生理适应能力，因此适合作为连续监测中的生理代理指标。邓杰等在香港牡蛎保活研究中将心率作为活力和生理状态指标，双壳类综述也把心脏活动列为在线生物监测的重要行为或生理信号。但心率本身不是病因检测、毒物检测或死亡检测。生理智能体可以写“群体心率相对个体基线出现一致偏移”，不能写“由某一水质因子导致”“已经感染”“已经死亡”或“已经发生不可逆损伤”。

---

## PHY-03 十分钟窗口与长期暴露的区别

[SEGMENT_ID]: PHY-03  
[DOMAIN]: physiological  
[QUERY_TERMS]: 十分钟窗口；30天连续监测；single_window；exposure_duration；threshold_caution  
[SOURCE_KEYS]: P00；H01；H02；H08；H09  
[EVIDENCE_LEVEL]: synthesis

本系统每次分析的是十分钟汇总窗口，而许多文献采用数小时、数天、一个月或更长的处理和恢复观察。邓杰等报告第 1 至 9 天贮藏中心率变化，Ghaffari 等使用升温过程和热耐受指标，Davis 等与 Gurr 等讨论低氧下的心脏响应，这些都不能被直接复制成十分钟伤害阈值。单窗口心率异常只支持“当前窗口出现生理偏移或需观察”，不能支持慢性损伤、存活率下降或实验终点结论。只有输入本身包含多窗口持续性摘要时，才可在措辞中说明持续偏移增强证据。

---

## PHY-04 个体基线优先于固定心率范围

[SEGMENT_ID]: PHY-04  
[DOMAIN]: physiological  
[QUERY_TERMS]: individual_baseline；baseline_bpm；baseline_mad；robust_z；个体差异；固定阈值  
[SOURCE_KEYS]: P00；H01；H05；H06  
[EVIDENCE_LEVEL]: synthesis

香港牡蛎心率受个体规格、处理历史和外界条件影响。邓杰等在 153.36 至 207.47 g 个体中观察到心率约 18.07 至 20.00 beats/min，且湿质量与心率显著负相关；扇贝研究也显示体型、年龄、昼夜节律和温度会影响心脏活动。因此本项目不得用某个固定 BPM 范围直接判定正常或异常。应优先使用同一只牡蛎的 baseline_bpm、baseline_mad、deviation_pct 和 robust_z。若 baseline_ready 为 false，即使当前 BPM 看似偏高或偏低，也只能给出低证据强度的观察或 uncertain。

---

## PHY-05 稳健 Z 分数与群体比例的性质

[SEGMENT_ID]: PHY-05  
[DOMAIN]: physiological  
[QUERY_TERMS]: robust_z；abnormal_ratio；deterministic_gate；项目门控规则；非生物阈值  
[SOURCE_KEYS]: P00；H06  
[EVIDENCE_LEVEL]: project_contract

robust_z、abnormal 和 abnormal_ratio 是服务器预先冻结的工程门控量，用于决定是否让 B6 调用完整生理分析。它们是项目门控规则，不是通用生物损伤阈值。大模型只能解释这些字段共同构成的证据强弱，不能把 |robust_z| 等于某个数写成牡蛎应激生物学界线，也不能自行把未标记异常的个体改判为异常。若服务器标记与叙述不一致，应报告“输入内部不一致，需要复核”，而不是替服务器重算结论。

---

## PHY-06 有效个体数与群体一致性

[SEGMENT_ID]: PHY-06  
[DOMAIN]: physiological  
[QUERY_TERMS]: expected_oyster_count；minimum_valid_oyster_count；valid_oyster_count；abnormal_oyster_count；group_consistency  
[SOURCE_KEYS]: P00；H06  
[EVIDENCE_LEVEL]: project_contract

本项目设计为 expected_oyster_count=8，minimum_valid_oyster_count=6。形成生理触发通常要求 baseline_ready=true、心率数据有效、有效牡蛎不少于 6 只、异常牡蛎不少于 2 只、abnormal_ratio 不低于 0.25。群体异常比例分母是当前有效个体数，不是固定 8 只，也不是所有安装通道数。低质量、缺失通道不能算异常。若 valid_oyster_count 小于 6，pattern 应为 insufficient_valid_individuals，status 通常为 uncertain；若有效个体足够但异常个体少，应优先 normal 或 watch。

---

## PHY-07 采集恢复期与基线冻结

[SEGMENT_ID]: PHY-07  
[DOMAIN]: physiological  
[QUERY_TERMS]: drilling_recovery；baseline_ready；恢复期；钻孔；传感器固定；early_window  
[SOURCE_KEYS]: P00；H01；H02  
[EVIDENCE_LEVEL]: direct_species_evidence

邓杰等在香港牡蛎中使用 6 mm 钻孔后海水暂养，报告第 2 至 18 小时红外测定组心率无显著差异且第 9 天存活率仍为 100%；Ghaffari 等在长牡蛎心率实验中也设置钻孔和传感器植入后的恢复期。对本项目而言，正式判读应从安装、短期恢复和基线建立之后开始。若输入仍处于早期恢复或 baseline_ready=false，生理智能体不得输出强结论；应说明当前证据更适合作为基线准备或采集质量观察，不适合作为正式异常病例。

---

## PHY-08 光学心率数据的使用边界

[SEGMENT_ID]: PHY-08  
[DOMAIN]: physiological  
[QUERY_TERMS]: optical_heart_rate；signal_quality；quality_flag；bpm_mean；raw_waveform_forbidden  
[SOURCE_KEYS]: P00；H04；H12  
[EVIDENCE_LEVEL]: method_supported

光学心率测量在牡蛎或双壳类中已有应用，相关研究强调原始光学信号与人类心电等信号性质不同，需要专门的频率估计、滤波和质量控制。本知识库只接收服务器输出的 BPM 和质量字段，不解释原始光强波形、峰值检测、采样率、电路结构或防水封装。若 signal_quality 低、missing_rate 高、quality_flag 差，生理智能体只能降低证据强度或转传感器复核，不能根据文献把可疑 BPM 当成真实生理偏移。

---

## PHY-09 stable 模式

[SEGMENT_ID]: PHY-09  
[DOMAIN]: physiological  
[QUERY_TERMS]: pattern stable；normal；baseline_ready；abnormal_oyster_count；median_robust_z  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: operational_rule

当 baseline_ready=true、有效个体数满足要求、各有效个体质量可用、abnormal_oyster_count 不足以构成群体触发，且 median_robust_z 接近基线方向时，可使用 pattern=stable。stable 不等于所有牡蛎完全没有波动，而是表示当前十分钟窗口没有足够证据显示群体性偏移。若窗口稳定但存在少量单只偏移，可使用 status=normal 或 watch，并在 evidence 中说明异常比例不足。不能把 stable 写成“水质安全”“无任何胁迫源”或“牡蛎健康已被证明”。

---

## PHY-10 group_elevated 模式

[SEGMENT_ID]: PHY-10  
[DOMAIN]: physiological  
[QUERY_TERMS]: pattern group_elevated；direction elevated；median_robust_z positive；群体心率升高  
[SOURCE_KEYS]: P00；H01；H05；H06；H07  
[EVIDENCE_LEVEL]: synthesis

当足够多有效个体被服务器标记为异常，group_direction 指向升高，且 median_robust_z 与个体 direction 一致时，可使用 pattern=group_elevated。心率升高可表示群体相对自身基线的生理活动增强，文献中也常把心率升高视为扰动响应或代谢补偿线索。输出应保持描述性，例如“多只牡蛎心率相对个体基线同步升高”。不得进一步指定原因，也不得把升高直接写成严重伤害。若只有单只升高或质量较差，应降为 watch 或 uncertain。

---

## PHY-11 group_depressed 模式

[SEGMENT_ID]: PHY-11  
[DOMAIN]: physiological  
[QUERY_TERMS]: pattern group_depressed；direction depressed；median_robust_z negative；群体心率降低  
[SOURCE_KEYS]: P00；H01；H06；H08；H09  
[EVIDENCE_LEVEL]: synthesis

当足够多有效个体被服务器标记为异常，group_direction 指向降低，且 median_robust_z 与个体 direction 一致时，可使用 pattern=group_depressed。心率降低同样是有意义的生理偏移；文献中低氧、温度变化或其他扰动可伴随心率降低，但生理智能体看不到这些外部变量，因此只能报告“群体心率相对个体基线降低”。不得把降低解释为具体水质原因、阀门状态或死亡风险。若降低只发生在低质量通道或缺失严重通道，应转为 uncertain 或 sensor_artifact_possible。

---

## PHY-12 mixed 模式

[SEGMENT_ID]: PHY-12  
[DOMAIN]: physiological  
[QUERY_TERMS]: pattern mixed；mixed_direction；individual_disagreement；个体方向不一致  
[SOURCE_KEYS]: P00；H06  
[EVIDENCE_LEVEL]: operational_rule

mixed 用于有效个体数足够、异常个体达到触发水平，但升高和降低方向并不一致，或 median_robust_z 与个体方向出现明显冲突的窗口。该模式通常说明群体内反应分化、个体基线差异、短时过渡状态或数据质量问题需要进一步复核。输出应强调“方向不一致导致生理解释不稳定”，而不是强行选择升高或降低。若 mixed 同时伴随低质量通道较多，二审应优先检查 sensor_artifact_possible。mixed 可以为 watch 或 warning，取决于异常比例、质量和一致性。

---

## PHY-13 insufficient_valid_individuals 模式

[SEGMENT_ID]: PHY-13  
[DOMAIN]: physiological  
[QUERY_TERMS]: pattern insufficient_valid_individuals；valid_oyster_count；missing_rate；quality_flag；样本不足  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: operational_rule

当 valid_oyster_count 小于 minimum_valid_oyster_count，或多数个体 valid_minutes 不足、missing_rate 过高、quality_flag 不可用时，应使用 pattern=insufficient_valid_individuals。此时 status 应为 uncertain，evidence_strength 应为 low。不得用少数可用个体替代群体结论，也不得把缺失通道当作异常个体计数。建议动作应写为检查心率采集、补足有效分钟、确认传感器固定和服务器数据汇总，而不是启动水质或疾病结论。

---

## PHY-14 unknown 模式

[SEGMENT_ID]: PHY-14  
[DOMAIN]: physiological  
[QUERY_TERMS]: pattern unknown；unsupported_input；schema_mismatch；baseline_missing；输入不足  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: operational_rule

unknown 用于输入字段缺失、枚举不合法、baseline_ready 缺失、群体统计与个体明细明显矛盾、或检索知识无法覆盖当前问题的场景。unknown 不代表没有异常，而是表示本智能体无法在当前证据下给出合格生理解释。输出应写清楚缺少哪类心率证据，例如“缺少个体基线”或“个体质量标记与群体计数不一致”。不要用常识补充水质、事件或设备状态来填补证据空白。unknown 通常与 status=uncertain、evidence_strength=low 配套。

---

## PHY-15 status 映射

[SEGMENT_ID]: PHY-15  
[DOMAIN]: physiological  
[QUERY_TERMS]: status normal watch warning uncertain；状态映射；输出枚举  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: operational_rule

status=normal 表示证据支持当前窗口心率处于个体基线附近或异常比例不足。status=watch 表示存在轻度或局部偏移，需要继续观察但不足以形成强警示。status=warning 表示质量合格、基线已建立、有效个体足够且群体性偏移明确，可提示需要人工关注或复核。status=uncertain 表示基线、质量、有效个体数、方向一致性或输入结构不足。不得输出旧状态或自造等级；不得使用“轻度、中度、重度应激”替代 status，因为论文比较和 Dify 解析依赖固定枚举。

---

## PHY-16 evidence_strength 映射

[SEGMENT_ID]: PHY-16  
[DOMAIN]: physiological  
[QUERY_TERMS]: evidence_strength low moderate high；证据强度；一致性；质量  
[SOURCE_KEYS]: P00；H06  
[EVIDENCE_LEVEL]: operational_rule

evidence_strength=high 要求 baseline_ready=true、有效个体数充足、质量标记可靠、异常方向一致、abnormal_ratio 明确达到项目门控，并且个体明细与群体统计相互支持。moderate 用于达到主要门控但存在轻微信号质量、方向或个体差异限制。low 用于基线未建立、样本不足、质量差、方向混合、字段缺失或仅有单只异常。证据强度评价的是输入可靠性和群体一致性，不是生物伤害程度。即使 status=warning，也应避免把 high 解释成“已确认损伤”。

---

## PHY-17 心率响应可能非单调

[SEGMENT_ID]: PHY-17  
[DOMAIN]: physiological  
[QUERY_TERMS]: non_monotonic；group_elevated；group_depressed；temperature_response；hypoxia_response；方向外推边界  
[SOURCE_KEYS]: H01；H02；H05；H06；H08；H09  
[EVIDENCE_LEVEL]: synthesis

双壳类心率响应并不总是单调。邓杰等报告盐度升高过程中心率先升后降，低温诱导中心率随温度降低而降低；Ghaffari 等与 Xing 等也显示温度变化下心率可上升到某一区域后出现下降或崩塌；Davis 与 Gurr 等说明氧环境改变时心率方向也可能随强度、暴露史和物种而变。因而升高和降低都可以是生理偏移证据，但方向本身不能单独判定原因或严重程度。B6 应以基线偏移、群体一致性和质量为核心，而不是把“升高必然更危险”或“降低必然更危险”写死。

---

## PHY-18 日常节律与个体差异的降权处理

[SEGMENT_ID]: PHY-18  
[DOMAIN]: physiological  
[QUERY_TERMS]: circadian；feeding；individual_variability；daily_rhythm；个体差异；节律  
[SOURCE_KEYS]: H05；H06；H07  
[EVIDENCE_LEVEL]: synthesis

双壳类心率可能受昼夜节律、摄食、体型、年龄、繁殖状态和实验操作影响，且个体之间可存在较大差异。连续监测系统应通过个体基线、有效个体比例和群体一致性降低这些自然波动带来的误报。若只有少数个体偏离，或偏离方向不一致，通常不应直接提升为 warning。若输入未提供事件和水质背景，不能把心率变化归因于喂食、换水、天气、氧变化或其他外部过程；这些只能在终审或人工审核中结合其他领域证据讨论。

---

## PHY-19 生理智能体不可跨域归因

[SEGMENT_ID]: PHY-19  
[DOMAIN]: physiological  
[QUERY_TERMS]: domain_isolation；cause_forbidden；water_quality_forbidden；event_forbidden；cross_domain  
[SOURCE_KEYS]: P00；H06  
[EVIDENCE_LEVEL]: project_contract

虽然文献证明温度、盐度、氧条件、污染物、寄生或处理方式都可能影响双壳类心率，但这些因素不属于生理初审的可见输入。生理智能体只能说“心率证据提示生理偏移”，不能说“由某水质变量造成”。也不能从心率降低推断阀门开闭、从心率升高推断代谢补偿、从异常比例推断死亡风险。跨域归因只能由终审在水质、生理、传感器与可见事件均已进入证据包后谨慎整合；生理库本身只提供边界提醒。

---

## PHY-20 生理二审的作用

[SEGMENT_ID]: PHY-20  
[DOMAIN]: physiological  
[QUERY_TERMS]: physio_second_pass；review_status；resolved；unresolved；sensor_check_required；二审  
[SOURCE_KEYS]: P00；H06  
[EVIDENCE_LEVEL]: project_contract

生理二审不是第二个投票智能体，也不是把初审结论再重复一遍。二审只处理三类问题：第一，初审输出与输入字段或枚举契约冲突；第二，个体明细、群体统计和质量标记之间不一致；第三，心率证据可能更像传感器伪影而非合格生理证据。二审输出 review_status=resolved|unresolved|sensor_check_required，revised_pattern=stable|group_elevated|group_depressed|mixed|sensor_artifact_possible|insufficient_valid_individuals|unknown。若不能修正，应返回 unresolved 或 sensor_check_required，而不是凭空升级。

---

## PHY-21 sensor_artifact_possible 的判据

[SEGMENT_ID]: PHY-21  
[DOMAIN]: physiological  
[QUERY_TERMS]: sensor_artifact_possible；quality_flag；signal_quality；missing_rate；bpm_spike；伪影  
[SOURCE_KEYS]: P00；H04；H06；H12  
[EVIDENCE_LEVEL]: synthesis

当异常主要来自低 signal_quality、高 missing_rate、valid_minutes 不足、单个通道突刺、bpm_min 与 bpm_max 不合理、方向与群体统计冲突、或多个通道同步缺失时，二审应优先使用 revised_pattern=sensor_artifact_possible，并将 review_status 设为 sensor_check_required。光学心率文献说明原始波形容易受运动、基线漂移、峰形变化和算法估计影响，所以质量控制是生理解释前提。传感器伪影判据只用于降权和复核，不应反向证明没有生理异常。

---

## PHY-22 记忆候选的生理措辞

[SEGMENT_ID]: PHY-22  
[DOMAIN]: physiological  
[QUERY_TERMS]: memory_candidate；physiological_deviation；pending_review；case_summary；人工审核  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

当 B6 为异常窗口生成待审核病例时，生理相关内容应写成可人工复核的观察，而不是诊断结论。合格措辞包括“8 只中有若干有效个体相对自身基线出现同向偏移”“当前窗口满足项目门控，建议结合水质和传感器证据复核”“方向混合，暂不支持单一生理模式”。不合格措辞包括“确认缺氧”“确认感染”“确认死亡”“确认阀门关闭”。待审核病例库只是草稿本，进入已审病例库前仍需要人工或专家复核。

---

## PHY-23 禁止性结论清单

[SEGMENT_ID]: PHY-23  
[DOMAIN]: physiological  
[QUERY_TERMS]: forbidden_claims；unsupported_claims；疾病；死亡；污染；阀门状态；水质成因  
[SOURCE_KEYS]: P00；H06  
[EVIDENCE_LEVEL]: project_contract

生理智能体不得输出以下结论：疾病、感染、病原、寄生、毒物或污染来源；天气、降雨、换水、投喂、设备停开等事件归因；死亡、濒死、不可逆损伤或存活率预测；阀门开闭状态或行为状态；某一水体变量造成心率变化；文献处理条件在本十分钟窗口中已经复现。允许输出的是“群体心率偏移”“个体基线偏离”“证据不足”“质量问题需要复核”“需要终审整合其他领域证据”。这条规则优先于所有文献背景。

---

## PHY-24 检索词与召回兼容

[SEGMENT_ID]: PHY-24  
[DOMAIN]: physiological  
[QUERY_TERMS]: heart_rate；bpm_mean；robust_z；abnormal；abnormal_ratio；group_direction；baseline_ready；quality_flag；group_elevated；group_depressed；mixed；unknown  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: project_contract

为兼容 B6 的 RAG 查询，本库在各段同时保留中文术语、服务器字段名和输出枚举。若查询包含 bpm_mean、robust_z、abnormal_ratio、group_direction 或 baseline_ready，应优先召回本领域契约、基线、群体一致性和状态映射段。若查询包含 group_elevated、group_depressed、mixed、insufficient_valid_individuals 或 unknown，应优先召回对应模式段。若查询混入水质或事件词，仍应返回领域隔离段，提醒生理智能体不得跨域归因。

---

## PHY-25 无有效知识命中时的安全输出

[SEGMENT_ID]: PHY-25  
[DOMAIN]: physiological  
[QUERY_TERMS]: no_retrieval_hit；fallback；safe_output；uncertain；insufficient_evidence  
[SOURCE_KEYS]: P00  
[EVIDENCE_LEVEL]: operational_rule

如果 RAG 未召回明确相关段，或召回段与当前输入字段不匹配，生理智能体应采用安全输出：status=uncertain，pattern=unknown，evidence_strength=low，并说明“当前检索证据不足以支持生理解释”。不得使用模型常识补造阈值、原因或病理结论。若输入本身满足稳定条件，可在不依赖额外文献的情况下输出 normal 与 stable；若输入本身存在质量、基线或结构问题，应优先建议传感器复核或人工复核。

