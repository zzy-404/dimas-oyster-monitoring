# DI-MAS 水质知识库 v2.0 来源审计

## 1. 审计目的

本文件记录`water_quality_expert_knowledge_v2.md`所依据的文献、证据层级、实验条件和禁止外推范围。它用于论文写作与人工复核，不建议导入 Dify 水质知识库，以免完整题录挤占业务条目的检索位置。

检索与核验日期：2026-07-23。

检索主题包括：

- `Crassostrea hongkongensis salinity hypoxia pH temperature`
- `Crassostrea hongkongensis salinity change`
- `Crassostrea hongkongensis ocean acidification`
- `Crassostrea hongkongensis marine heatwave`
- `marine hypoxia threshold dissolved oxygen`
- `coastal pH variability hypoxia acidification`

元数据通过 Crossref 核对；摘要通过 Europe PMC 与 OpenAlex 交叉核对；开放全文优先核对出版社页面。未取得全文或摘要的来源不承担具体数值和效应结论。所有 DOI 均按登记元数据核验，未凭题名猜测。

## 2. 证据层级

| 层级 | 含义 | 在知识库中的用途 |
|---|---|---|
| A | 香港牡蛎成体、直接测量相关水质因子 | 支持变量相关性、组合模式和外推边界 |
| B | 香港牡蛎其他生活史阶段或品系 | 仅支持“该因子可能相关”，不得转成体阈值 |
| C | 海洋或河口多物种综合研究 | 支持物理机制、术语和不确定性 |
| D | 测量标准或项目冻结协议 | 支持字段、单位、非独立性和流程规则 |

## 3. 香港牡蛎直接证据

### S01 | 盐度与周期性低氧，14 天，成体

- 文献：Xie, Z., Wei, S., Dong, H., et al. (2021). Hemocyte Responses of the Oyster *Crassostrea hongkongensis* Exposed to Diel-Cycling Hypoxia and Salinity Change. *Frontiers in Marine Science, 8*, 749623.
- DOI：[10.3389/fmars.2021.749623](https://doi.org/10.3389/fmars.2021.749623)
- 实验条件：盐度 10、25、35；常氧为 24 小时 6 mg/L；周期性低氧为 12 小时 6 mg/L与12小时2 mg/L；暴露14天，随后在6 mg/L和盐度25下恢复3天。
- 主要证据：盐度变化与周期性低氧对多项血细胞免疫指标存在交互影响；低盐与低氧组合影响明显，部分指标恢复后仍有残留差异。
- 可用于：支持`salinity_shift + do_shift`作为组合水质模式；支持长期或重复变化需要关注。
- 不可用于：把2 mg/L解释为十分钟个体伤害线；从单窗口推断免疫损伤或死亡。
- 层级：A。

### S02 | 鳃对盐度与周期性低氧的响应，成体

- 文献：Xie, Z., Shi, J., Shi, Y., et al. (2023). Physiological responses to salinity change and diel-cycling hypoxia in gills of Hong Kong oyster *Crassostrea hongkongensis*. *Aquaculture, 570*, 739443.
- DOI：[10.1016/j.aquaculture.2023.739443](https://doi.org/10.1016/j.aquaculture.2023.739443)
- 核验状态：Crossref与OpenAlex题录核验，未取得可用摘要或全文。
- 可用于：确认香港牡蛎鳃组织存在盐度与周期性低氧联合研究，作为S01、S03、S04的主题性旁证。
- 不可用于：承担任何具体浓度、方向、效应量或阈值结论。
- 层级：A，但内容使用受限。

### S03 | 盐度与周期性低氧，28 天，成体

- 文献：Xie, Z., Li, Y., Xiong, K., et al. (2023). Combined effect of salinity and hypoxia on digestive enzymes and intestinal microbiota in the oyster *Crassostrea hongkongensis*. *Environmental Pollution, 331*, 121921.
- DOI：[10.1016/j.envpol.2023.121921](https://doi.org/10.1016/j.envpol.2023.121921)
- 实验条件：盐度10、25、35；常氧6 mg/L；周期性低氧为每日12小时6 mg/L与12小时2 mg/L；暴露28天；盐度25和常氧为对照。
- 主要证据：盐度和周期性低氧改变消化酶、肠道微生物组成及预测功能，表现为复杂联合效应。
- 可用于：支持长期组合变化可能比孤立变化更有解释价值。
- 不可用于：从本项目十分钟窗口推断肠道微生物或消化功能已经改变。
- 层级：A。

### S04 | 盐度与周期性低氧，28 天，脂质代谢

- 文献：Gao, Y., Xie, Z., Qian, J., et al. (2023). Effects of diel-cycling hypoxia and salinity on lipid metabolism and fatty acid composition of the oyster *Crassostrea hongkongensis*. *Marine Environmental Research, 191*, 106124.
- DOI：[10.1016/j.marenvres.2023.106124](https://doi.org/10.1016/j.marenvres.2023.106124)
- 实验条件：摘要确认28天盐度与周期性低氧组合暴露，具体分组与同系列研究一致但知识库不依赖这一假设补足细节。
- 主要证据：盐度和低氧组合可改变脂肪酸组成与脂质代谢相关酶活性。
- 可用于：支持组合因子的长期生物学相关性。
- 不可用于：将脂质代谢结果作为本系统可观测终点。
- 层级：A。

### S05 | 盐度18转至6或30，6至48小时，成体

- 文献：Yue, C., Ran, Y., Yang, C., et al. (2024). The effects of salinity stress on *Crassostrea hongkongensis* gill morphology, cell proliferation, and apoptosis. *Aquaculture, 583*, 740621.
- DOI：[10.1016/j.aquaculture.2024.740621](https://doi.org/10.1016/j.aquaculture.2024.740621)
- 实验条件：由盐度18转移至低盐6或高盐30，在6、24、48小时取样。
- 主要证据：低盐与高盐方向均出现鳃结构和细胞响应，时间过程与方向并不完全相同。
- 可用于：说明“变化方向、幅度和持续时间”应同时考虑，且低盐和高盐均可能相关。
- 不可用于：把6、18、30设为本项目固定三级阈值。
- 层级：A。

### S06 | 盐度5、25、35，1个月，成体

- 文献：Li, W., Zhang, X., He, P., et al. (2024). Transcriptional responses of *Crassostrea hongkongensis* under high and low salinity stress. *Comparative Biochemistry and Physiology Part D: Genomics and Proteomics, 49*, 101188.
- DOI：[10.1016/j.cbd.2024.101188](https://doi.org/10.1016/j.cbd.2024.101188)
- 实验条件：盐度5、25、35，持续1个月，盐度25为正常处理。
- 主要证据：低盐和高盐均引起鳃组织转录差异，涉及代谢、凋亡和应激相关通路。
- 可用于：证明广盐性不等于长期极端盐度无响应。
- 不可用于：把25写成所有地区和季节的唯一最适值，或把5和35写成十分钟伤害阈值。
- 层级：A。

### S07 | 环境盐度15至20基础上正负10，4周，成体

- 文献：Yao, T., Masanja, F., Lu, J., et al. (2025). Lasting impacts of rapid salinity change on physiological energetics of estuarine oysters (*Crassostrea hongkongensis*). *Marine Environmental Research, 207*, 107076.
- DOI：[10.1016/j.marenvres.2025.107076](https://doi.org/10.1016/j.marenvres.2025.107076)
- 实验条件：环境盐度15至20基础上快速变化正负10个单位，并持续4周。
- 主要证据：两种方向均降低存活和生长余力，低盐方向后果更严重；摄食、呼吸和排泄发生变化。
- 可用于：支持快速且长期盐度改变的风险相关性，以及低盐与高盐效应可能不对称。
- 不可用于：把正负10直接写成单窗口报警条件；推断当前牡蛎已出现能量预算变化。
- 层级：A。

### S08 | 海洋热浪与生理能量学，成体

- 文献：Jiang, X., Zhang, X., Guan, J., et al. (2025). Physiological energetics of selectively bred oysters (*Crassostrea hongkongensis*) under marine heatwaves. *Marine Environmental Research, 204*, 106871.
- DOI：[10.1016/j.marenvres.2024.106871](https://doi.org/10.1016/j.marenvres.2024.106871)
- 主要证据：连续热浪事件影响摄食、耗氧、排氨和生长余力，选育品系与野生群体耐受性不同。
- 可用于：支持温度变化具有物种相关性，并强调品系与适应史影响。
- 不可用于：在未取得完整处理温度时建立数值阈值；把选育品系结果直接套用市场成体。
- 层级：A。

### S09 | pH 8.1与7.4，幼虫变态期

- 文献：Lim, Y.-K., Cheung, K., Dang, X., et al. (2021). DNA methylation changes in response to ocean acidification at the time of larval metamorphosis in the edible oyster, *Crassostrea hongkongensis*. *Marine Environmental Research, 163*, 105214.
- DOI：[10.1016/j.marenvres.2020.105214](https://doi.org/10.1016/j.marenvres.2020.105214)
- 实验条件：幼虫变态期，对照pH 8.1，处理pH 7.4。
- 主要证据：生长率无显著差异，pH 7.4组变态率升高，但超过三分之一幼虫未附着到有生物膜的适宜基质，并出现DNA甲基化差异。
- 可用于：说明低pH反应可能复杂，且生活史阶段必须明确。
- 不可用于：把pH 7.4作为本项目成体警戒或损伤阈值。
- 层级：B。
- 元数据说明：Crossref与PubMed还存在同题名、同作者、同卷的DOI `10.1016/j.marenvres.2020.105217`。本库采用较早登记、带PMID且引用记录更多的`105214`；正式论文定稿前应再以出版社页面核对一次，参考文献中不得同时保留两条。

### S10 | 香港牡蛎热应答分子证据

- 文献：Zhang, Z., & Zhang, Q. (2012). Molecular cloning, characterization and expression of heat shock protein 70 gene from the oyster *Crassostrea hongkongensis* responding to thermal stress and exposure of Cu2+ and malachite green. *Gene, 497*(2), 172-180.
- DOI：[10.1016/j.gene.2012.01.058](https://doi.org/10.1016/j.gene.2012.01.058)
- 主要证据：热处理后多个组织的HSP70转录在3至6小时增加，24小时回到对照水平。
- 可用于：说明温度应答具有时间依赖性。
- 不可用于：摘要未提供处理温度，因此不能承担数值温度阈值；污染物部分不进入当前水质库。
- 层级：A，但数值使用受限。

## 4. 通用机制与判读边界

### G01 | 低氧阈值跨物种差异

- 文献：Vaquer-Sunyer, R., & Duarte, C. M. (2008). Thresholds of hypoxia for marine biodiversity. *Proceedings of the National Academy of Sciences, 105*(40), 15452-15457.
- DOI：[10.1073/pnas.0803833105](https://doi.org/10.1073/pnas.0803833105)
- 证据：跨海洋底栖物种比较显示低氧反应阈值差异很大，常用2 mg/L定义低氧水体可能低于半数物种的经验亚致死和致死阈值。
- 用法：2 mg/L可作水体描述界线，但不能作跨物种安全线或本项目个体伤害线。
- 层级：C。

### G02 | 温度、耗氧和氧补给机制

- 文献：Breitburg, D., Levin, L. A., Oschlies, A., et al. (2018). Declining oxygen in the global ocean and coastal waters. *Science, 359*(6371), eaam7240.
- DOI：[10.1126/science.aam7240](https://doi.org/10.1126/science.aam7240)
- 证据：升温降低水中氧溶解度，人类活动和营养输入可增强微生物耗氧，并影响氧补给。
- 用法：支持温度与DO组合变化的物理方向；不支持单缸特定成因归因。
- 层级：C。

### G03 | 低pH与低DO的共现和不确定交互

- 文献：Gobler, C. J., & Baumann, H. (2016). Hypoxia and acidification in ocean ecosystems: coupled dynamics and effects on marine life. *Biology Letters, 12*(5), 20150976.
- DOI：[10.1098/rsbl.2015.0976](https://doi.org/10.1098/rsbl.2015.0976)
- 证据：低pH与低DO在沿海可共现，组合效应可能是加和、协同或拮抗，当前无法普遍预测。
- 用法：支持`ph_shift + do_shift`作为组合观察，同时要求避免强行预测生物后果。
- 层级：C。

### G04 | 沿海pH具有高频和场地特异波动

- 文献：Hofmann, G. E., Smith, J. E., Johnson, K. S., et al. (2011). High-Frequency Dynamics of Ocean pH: A Multi-Ecosystem Comparison. *PLoS ONE, 6*(12), e28983.
- DOI：[10.1371/journal.pone.0028983](https://doi.org/10.1371/journal.pone.0028983)
- 证据：多个生态系统的连续高频pH记录显示变化幅度、周期和随机性高度依赖场地。
- 用法：支持建立本缸历史基线和报告时间尺度，反对使用单一全球pH阈值。
- 层级：C。

### G05 | 河口碳酸盐体系不能由pH单变量完整表征

- 文献：Waldbusser, G. G., & Salisbury, J. E. (2014). Ocean Acidification in the Coastal Zone from an Organism's Perspective: Multiple System Parameters, Frequency Domains, and Habitats. *Annual Review of Marine Science, 6*(1), 221-247.
- DOI：[10.1146/annurev-marine-121211-172238](https://doi.org/10.1146/annurev-marine-121211-172238)
- 证据：淡水输入、多种酸碱反应和不同时间尺度共同改变沿海碳酸盐体系。
- 用法：支持只把pH作为水化学变化方向，不从pH单变量确认CO2、总碱度或污染来源。
- 层级：C。

### G06 | 海水氧溶解度受温度和盐度影响

- 文献：Garcia, H. E., & Gordon, L. I. (1992). Oxygen solubility in seawater: Better fitting equations. *Limnology and Oceanography, 37*(6), 1307-1312.
- DOI：[10.4319/lo.1992.37.6.1307](https://doi.org/10.4319/lo.1992.37.6.1307)
- 用法：支持水温、盐度与DO饱和条件之间的物理联系；不用于手工替代探头的补偿算法。
- 层级：C。

### M01 | 盐度与电导率的测量关系

- 来源：IOC, SCOR and IAPSO. (2010). *The international thermodynamic equation of seawater - 2010: Calculation and use of thermodynamic properties*. UNESCO Manuals and Guides No. 56；以及Practical Salinity Scale 1978相关技术文件。
- 官方入口：[TEOS-10](https://www.teos-10.org/)
- 用法：支持实用盐度通常基于电导率比与温度计算，因而同一探头的盐度与电导率不应作为独立生态证据重复计权。
- 层级：D。

### P00 | 项目冻结协议

- 来源：`docs/DI-MAS_v2/单缸连续监测实验协议_v2.0.md`与`docs/DI-MAS_v2/服务器_Dify_JSON数据协议_v1.0.md`。
- 用法：定义单缸、30天、十分钟窗口、四个核心水质变量、事件可见性、输出枚举和领域边界。
- 层级：D。

## 5. 明确排除或降级的材料

1. `生蚝养殖环境与水质检测技术.pdf`为演示型材料，包含若干案例数值，但没有提供足以追溯每个数值的完整参考文献，因此未用于设置阈值。
2. 仅有题名但无摘要或全文的2026年高盐研究未用于具体结论。
3. 其他牡蛎物种、幼体、运输和离水保活研究未被用于建立本项目成体连续水中监测阈值。
4. 国家或行业水质标准可用于说明监管背景，但当前B6判断的是本缸相对变化，不应把监管限值直接写成个体伤害阈值，因此本版未将其写入智能体状态规则。
5. 外部天气、降雨、潮汐和径流文献未进入本库，因为最新版项目协议不把天气API作为核心输入。

## 6. 仍需实测后冻结的内容

- 正式养殖水温设定范围和冷水机控制带宽。
- 购入海水的常态盐度、pH和DO分布。
- 多参数探头DO补偿、饱和度算法、单位和异常码。
- 每个核心变量的历史窗口长度、`change_flag`规则和`baseline_robust_z`触发条件。
- DO接近2 mg/L时的复测、增氧核查与安全停止程序。

这些内容应由硬件预实验和养殖安全要求确定，不能由文献检索替代。
