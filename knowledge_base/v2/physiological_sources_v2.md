# 生理专家知识库 v2.0 来源审计

本文件用于人工审计和论文引用，不建议导入 Dify 知识库。导入时只导入 physiological_expert_knowledge_v2.md。

## 1. 来源使用原则

- 项目契约优先：输出枚举、输入字段、门控规则和领域隔离来自 B6 当前契约，不由文献临时改变。
- 文献只提供生理学依据和外推边界：文献中的处理浓度、暴露时间和实验对象不能直接变成十分钟窗口阈值。
- 心率证据只支持“生理偏移”层面的观察，不支持疾病、死亡、水质成因或阀门状态诊断。
- 中文邓杰论文以本地 PDF 全文抽取为准；英文文献优先核验 DOI、期刊、题名、摘要和方法要点。

## 2. 项目契约来源

### P00 | DI-MAS B6 当前工作流契约

- 文件：基线模型和消融模型/最终版/DI-MAS-B6-v1.4-dify-1.16-compatible.yml
- 用法：定义生理初审和生理二审的可见输入、输出枚举、项目门控规则、草稿病例写入逻辑和领域隔离。
- 关键约束：生理初审只能输出 status=normal|watch|warning|uncertain，pattern=stable|group_elevated|group_depressed|mixed|insufficient_valid_individuals|unknown；生理二审只能输出 review_status=resolved|unresolved|sensor_check_required 与受限 revised_pattern。
- 证据层级：项目冻结规则。

## 3. 直接或强相关生理来源

### H01 | 邓杰等，2024，香港牡蛎红外心率测定

- 题名：红外心率测定技术在香港牡蛎保活运输过程中的应用
- 期刊：渔业现代化，2024，51(2): 93-101
- DOI：10.3969/j.issn.1007-9580.2024.02.012
- 本地文件：E:/我的作业/北斗智民/大学生创新项目/生蚝养殖/论文/参考/红外心率测定技术在香港牡蛎保活运输过程中的应用_邓杰__.pdf
- 主要证据：香港牡蛎心率可反映活力水平和生理状态；6 mm 钻孔后海水暂养第 9 天存活率仍为 100%；红外测定组第 2 至 18 小时心率无显著差异；个体规格、干露、盐度和温度均显著影响心率。
- 用法：支持心率作为香港牡蛎生理代理指标；支持安装后恢复和个体基线的重要性；不用于设置绝对 BPM 报警阈值。

### H02 | Ghaffari et al., 2019, Crassostrea gigas 热耐受与心率

- 题名：Thermotolerance Divergence Revealed by the Physiological and Molecular Responses in Two Oyster Subspecies of Crassostrea gigas in China
- 期刊：Frontiers in Physiology, 10:1137
- DOI：10.3389/fphys.2019.01137
- 主要证据：研究使用代谢率、心率和分子指标评价两个长牡蛎亚种的热耐受差异；心率测量包含钻孔、红外传感器、恢复期和连续升温记录；温度升高显著影响心率和代谢表现。
- 用法：支持牡蛎心率作为热相关生理性能指标；支持恢复期和逐个体测量；不外推为香港牡蛎十分钟阈值。

### H03 | Domnik et al., 2016, 牡蛎幼体非侵入视频心率

- 题名：Automated Non-invasive Video-Microscopy of Oyster Spat Heart Rate during Acute Temperature Change: Impact of Acclimation Temperature
- 期刊：Frontiers in Physiology, 7:236
- DOI：10.3389/fphys.2016.00236
- 主要证据：建立实时视频显微方法检测牡蛎幼体心脏收缩，测量心率和心率变异；急性温度变化和适应温度会影响心率、心率变异和停搏发生。
- 用法：支持心率和心率变异对环境变化敏感；由于对象为幼体，不用于成体阈值。

### H04 | Hellicar et al., 2015, 牡蛎心率传感信号算法

- 题名：An Algorithm for the Automatic Analysis of Signals From an Oyster Heart Rate Sensor
- 期刊：IEEE Sensors Journal, 15(8): 4480-4487
- DOI：10.1109/JSEN.2015.2422375
- 主要证据：原位光学牡蛎心率传感信号需要不同于人类 ECG 和语音的频率估计方法；机器学习与中值滤波自相关方法均能较好估计心率；提出心率变异估计方法。
- 用法：支持服务器端先做算法和质量控制；不把原始光学波形交给生理智能体解释。

### H05 | Xing et al., 2019, 栉孔扇贝心脏活动影响因素

- 题名：Development of Novel Cardiac Indices and Assessment of Factors Affecting Cardiac Activity in a Bivalve Mollusc Chlamys farreri
- 期刊：Frontiers in Physiology, 10:293
- DOI：10.3389/fphys.2019.00293
- 主要证据：红外方法可监测双壳类心脏活动；体型、年龄、昼夜节律和温度会影响心率、心幅和率幅积；心率可作为热极限指标，心幅和率幅积提供额外解释。
- 用法：支持个体差异、节律和温度影响；支持不要把固定 BPM 当普适阈值。

### H06 | Vereycken and Aldridge, 2023, 双壳类水质生物传感综述

- 题名：Bivalve molluscs as biosensors of water quality: state of the art and future directions
- 期刊：Hydrobiologia
- DOI：10.1007/s10750-022-05057-7
- 主要证据：双壳类在线预警常使用固定时间窗口和历史学习期；个体基线通常比单纯群体平均更有信息量；心脏活动可反映健康、应激和生理状态，但心率可升高也可降低，且受物种、个体、体型、年龄、节律和实验条件影响。
- 用法：支持个体基线、群体一致性和保守归因；支持二审和质量降权。

### H07 | Dvoretsky and Dvoretsky, 2023, 贝类在线监测综述

- 题名：Shellfish as Biosensors in Online Monitoring of Aquatic Ecosystems: A Review of Russian Studies
- 期刊：Fishes, 8(2):102
- DOI：10.3390/fishes8020102
- 主要证据：贝类在线监测主要包括阀动记录和光电容积法心脏活动记录；心率、应激指数、心率变异和恢复时间可反映外界扰动，但反应受物种和条件影响。
- 用法：支持心率作为在线生物监测信号；不用于单独因果诊断。

### H08 | Davis et al., 2023, 东方牡蛎低氧与心率

- 题名：Intraspecific patterns of mortality and cardiac response to hypoxia in the eastern oyster, Crassostrea virginica
- 期刊：Journal of Experimental Marine Biology and Ecology, 566:151921
- DOI：10.1016/j.jembe.2023.151921
- 主要证据：低氧暴露可伴随东方牡蛎死亡增加和心率降低；既往低氧暴露史会影响心脏响应但不必然提高后续低氧挑战下的存活。
- 用法：说明心率降低可以具有生理意义；由于物种和实验条件不同，不用于本项目原因诊断或伤害阈值。

### H09 | Gurr et al., 2018, 海湾扇贝周期性低氧心脏响应

- 题名：Cardiac responses of the bay scallop Argopecten irradians to diel-cycling hypoxia
- 期刊：Journal of Experimental Marine Biology and Ecology, 500:18-29
- DOI：10.1016/j.jembe.2017.12.011
- 主要证据：使用非侵入红外传感器在原位和实验室测量海湾扇贝对周期性低氧的心脏响应；心率在氧下降初期可升高，严重低氧下可降低或停搏，恢复供氧后可回到基础水平。
- 用法：支持心率响应非单调；不从心率单独推断氧条件。

### H10 | Bakhmet et al., 2019, 紫贻贝寄生与心率

- 题名：Influence of Himasthla elongata metacercariae on heart rate in blue mussels Mytilus edulis
- 期刊：Journal of Invertebrate Pathology, 166:107220
- DOI：10.1016/j.jip.2019.107220
- 主要证据：原位监测显示寄生负荷可影响紫贻贝心率和生长，感染组心率和特定节律可发生改变。
- 用法：说明生物因子可影响心率；本项目没有病原或寄生证据，因此禁止疾病或感染诊断。

### H11 | Depledge et al., 1996, AIDA 心脏节律方法

- 题名：Automated Interpulse-Duration Assessment AIDA: a new technique for detecting disturbances in cardiac activity in selected macroinvertebrates
- 期刊：Marine Biology, 126:313-319
- DOI：10.1007/BF00347455
- 主要证据：自动脉冲间期评估可检测心脏节律扰动；单纯平均心率可能掩盖心脏活动模式变化。
- 用法：支持质量控制和心率变异价值；当前 B6 只输入 BPM 统计，因此不要求大模型分析原始节律。

### H12 | Seo et al., 2016, 双壳类便携红外光电容积法

- 题名：A portable infrared photoplethysmograph: heartbeat of Mytilus galloprovincialis analyzed by MRI and application to Bathymodiolus septemdierum
- 期刊：Biology Open, 5:1752-1757
- DOI：10.1242/bio.020909
- 主要证据：红外光电容积法可用于双壳类心跳记录，壳体和足部运动可能造成慢波或基线漂移，但可从间隔估计心率；方法具有低成本、实时和连续记录潜力。
- 用法：支持光学心率测量与质量控制边界；不用于香港牡蛎阈值。

## 4. 明确不进入新版生理库的旧内容

- 旧库中的 pH 桥接变量和 pH 相关生理模式全部删除。
- 旧状态 caution、stress、severe_stress 全部删除。
- 旧模式 heart_rate_elevation、heart_rate_depression、unstable_heart_rate、pH_associated_stress 全部删除。
- CNY70、PowerLab、LabChart 等旧硬件不作为当前 B6 生理智能体的输入；只在来源审计中说明文献方法。
- 心率降低不再解释为具体阀门状态；心率异常不再解释为具体水质原因。

## 5. 仍需实测后冻结的内容

- 每只牡蛎安装后的最低恢复时长和正式基线开始时间。
- 服务器端 BPM 算法、signal_quality、quality_flag 和 missing_rate 的计算口径。
- abnormal 和 robust_z 的具体工程规则。
- 正式 30 天数据中 normal、watch、warning、uncertain 的人工专家一致性样本。
