# P 线效应锚核实（纸面，2026-12-01）

- **性质**：纸面核实记录，**未审核**。按 12-01 审查（`docs/reviews/2026-12-01-pline-t231-t232-codex-review.md` §1.2 末段与 1.3 第 2 项）核实十二个动作模板的效应锚。第一版设计稿（`pline-restart-designs-2026-12-01.md` §5）的文献线索没有核对过原文；本稿逐项补原研究、复现与反证、检索记录和换算链。
- **本稿做了什么、没做什么**：只读了仓库文档（候选报告、C101／C104 候选 `toml` 的 `search_log`）和联网文献网页（WebSearch 31 次；网页读取 19 次，其中读到全文 6 篇、摘要 2 篇；逐条记在 §3、§4）。**没有下载任何数据文件到本机**，没有读任何行情，没有算任何真实数据的统计。文中没有一篇文献的数字是靠记忆写的：凡是没有在本次检索里打开并读到的数字，一律不写，或明确标"检索摘要"。
- **标注**：**【已验证】** 本次打开原文读到的数字（标明读到摘要／正文／表）；**【记录】** 仓库里已有的陈述；**【检索摘要】** 只在搜索引擎返回的摘要里看到、没有打开原文；**【推断】** 本稿的判断；**【待核实】** 需要他人核实。时间一律 UTC，取自系统时钟。日期 2026-12-01。

## 0. 净结果

| 类别 | 个数 | 模板 |
| --- | ---: | --- |
| **有数值锚**（原研究给出了可换算到本项目目标 Δp 的固定括号赢率差） | **0** | — |
| **只有机制线索**（只有方向、只有收益、或数字对应的是另一个估计对象／市场／时钟／括号） | **11** | BR-1、BR-2、RT-1、RT-2、RT-3、RV-1、RV-2、RV-3、CT-1、CT-2、CT-3 |
| **什么都没有**（没有同行评审的直接研究，连方向证据也没有） | **1** | BR-3 |

三句话：

1. **价位类的"Osler 锚"是另一个估计对象。** Osler（2000，FRBNY EPR）给出的是"到达价位后 15 分钟价格仍在价位原侧"的**反弹频率**：发布价位 60.8% 对任意价位 56.2%（三个货币对平均差 4.6 个百分点）；Osler（2001，未发表稿，数字转引自 2003 年 JF 论文 Staff Report 125 版）对整数位给出同样的 4.6 个百分点。它不是固定止损止盈下的首达赢率差。对照是随机价位而不是配对的非触发日；市场是 1996–98 的美元兑马克、日元、英镑；时钟是纽约 9:00–16:00 任意时刻。从它到本项目目标 Δp 的换算链在**第一环（估计对象）就断**，后面四环（品种、时钟、对照、括号）也没有桥接数字。仓库自己的记录与此一致：C101 的 `published_effect` 写"未发表以固定止损止盈口径的赢率差数值"；旧候选的 `.05` 是把 4.6 个百分点粗取整后的**名义规划值**，乘 .42 得 .021，登记为 .02——这个数只能说明旧尺度有多难检验，不能移植给任何新模板。
2. **没有一篇文献给出黄金、纽约 09:00、SL 1×ATR／TP 2×ATR／K = 24 口径的赢率差。** 检索到的最接近的东西是：原油期货"开盘价阈值突破后当日收盘为正"的频率（Holmberg 等 2013，全样本 .60 对 .50，分时段不稳定、无止损止盈）、股指周末缺口"缺口内侧止盈对缺口外侧止损"的命中率（JRFM 2025，三个股指、对称点数括号、**无一致的回补偏向**）、美股个股日线形态的增量信息（Lo、Mamaysky、Wang 2000）。都不能换算成目标 Δp。审查点名的 RT-1（突破位首回踩）、RV-2（假突破收回）、CT-1（窄幅整理续行）：**RT-1 与 RV-2 没有任何直接研究**（只有 Osler 的订单聚集机制），CT-1 只有 Lo 等的形态线索。
3. **折算后要到 .03 或 .05，折算前分别需要约 .0714 或 .1190 的可比锚**（审查算例）；本次检索没有找到任何来源给出这个量级的固定括号赢率差。所以**首轮送零个模板**，与审查 1.3 第 8 项一致。

## 1. 什么算数值锚、换算链有几环

**数值锚的定义**【规则，审查 1.3 第 2 项】：每个拟送的局面、动作、方向，要有原研究、复现与反证、检索记录，以及从品种、时钟、比较组、障碍、期限到目标 Δp 的换算。只给方向或只给收益的，登记为机制线索。

**目标 Δp 的口径**（T231 v2 §2）：XAUUSD；纽约 09:00 决策时点、下一根开盘市价入场；对照 = 配对的非触发日（同方向、同纽约小时、同 ATR 档）；赢 = 24 根内先碰 2×ATR 止盈、输 = 先碰 1×ATR 止损；发表后按 ×.42 折算。

**换算链六环**，每一环要么"同一"，要么有发表的桥接数字，否则断：

| 环 | 原研究常见口径 | 目标口径 | 本次检索里的情形 |
| --- | --- | --- | --- |
| ① 估计对象 | 15 分钟反弹频率；当日收盘为正的频率；形态后的条件收益分布；止损止盈命中率（对称点数） | 24 根内先碰 ±k×ATR 的赢率差 | **没有一篇是目标口径** |
| ② 市场 | 外汇（1996–2000）、原油期货、美国股指与个股、英国股票 | 黄金 | 黄金只有"整数位存在心理壁垒"的日价研究，没有交易结局研究 |
| ③ 时钟 | 任意时刻到达价位；开盘后；首／末半小时 | 纽约 09:00 固定 | 没有一篇用固定决策小时 |
| ④ 比较组 | 随机价位；"公平游戏" .50；无条件基准 | 配对的非触发日（同方向、同小时、同 ATR 档） | 没有一篇用配对非触发日 |
| ⑤ 障碍与期限 | 无止损止盈；对称点数；日终 | 1×ATR／2×ATR／24 根 | 只有两篇有障碍（Osler 的 15 分钟反弹、JRFM 的对称点数），都不是目标括号 |
| ⑥ 发表后折算 | — | ×.42 | 旧候选用过一次（.05 → .021），来源是名义值 |

**本稿的判定规则**【提案】：①–⑤ 全部"同一"或有桥接数字的才算数值锚；① 不同但其余可比的，记"另一个估计对象的数字"，归机制线索并在记录里把数字留下；连方向都没有的归"什么都没有"。

## 2. 逐模板记录

每条记录的格式：原研究（作者、年份、市场、周期、比较组、障碍、期限；读到哪一层）→ 复现与反证 → 换算链 → 分类。读到的层次标在括号里：〔全文〕〔摘要〕〔检索摘要〕。

### 2.1 RT-1 突破位首回踩（审查点名先做）

- **直接研究**：**查不到**。检索 S29（§3）的结论是"没有专门检验突破→回踩→延续入场的同行评审或 SSRN 论文"；网上的 55–65% 赢率是没有方法的自述回测。
- **机制**：Osler（2003，JF 58(5)；读的是 NY Fed Staff Report 125 版，2001-03）〔全文〕——一家大型外汇交易银行 1999-09-01 至 2000-04-11 的 9,667 笔止损与止盈委托（美元兑日元 43%、欧元兑美元 33%、英镑兑美元 24%）：止盈委托在 00 结尾的价位上占 9.3%，止损委托只占 4.4%（自助法边际显著水平 1.1%）；止损买单集中在整数位**上方**（01–10 占 14.4%，90–99 占 7.4%；边际显著水平 .029），止损卖单集中在下方。论文结论明说："对市场效率问题保持沉默，没有评估这些模式是否产生风险调整后的利润"。Osler（2000，FRBNY EPR 6(2)）〔全文，表 8〕——六家公司每天发布给客户的支撑阻力位，1996-01 至 1998-03，美元兑马克／日元／英镑，路透 1 分钟指示性报价，纽约 9:00–16:00；"触及" = 买价（卖价）到达价位 0.01% 以内，"反弹" = 15 分钟后仍在原侧；发布价位 60.8%、任意价位 56.2%；马克 +4.2、日元 +5.6、英镑 +4.0 个百分点；16 个公司-货币对里 13 个在 5% 水平显著；后半段（波动恢复）一半不再显著；最好的一格（公司 1 日元）66.5% 对 57.3%，触及 4,558 次。没有策略赢利检验。Kavajecz 与 Odders-White（2004，RFS 17(4)）〔检索摘要〕——支撑阻力位与限价订单簿的深度峰正相关，报价离开后倾向回到价位；这是"回踩会回来"的机制，不是回踩后结局的证据。
- **复现与反证**：机制复现有（Lallouache 与 Vandeweyer 2014，arXiv:1307.5440，EBS 订单簿的价格聚集〔检索摘要〕；Chung 与 Bellotti 2021，arXiv:2101.07410：日内支撑阻力位能显著反转趋势、先前反弹越多的价位越可能再反弹、随时间衰减〔摘要〕）。回踩本身的反证：没有找到，因为没有人测过。
- **换算链**：① 估计对象不同（15 分钟反弹 ≠ 回踩后 24 根首达）；事件（回踩）没有研究；② 外汇非黄金；③ 任意时刻非 09:00；④ 随机价位非配对非触发日；⑤ 无括号。**全断。**
- **分类**：机制线索。

### 2.2 RV-2 假突破收回（审查点名先做）

- **直接研究**：**查不到**。检索 S16 只返回 practitioner 页面与论坛（"真突破只占 15%"是 anecdote）。
- **机制**：Osler（2003）〔全文〕——止损单在整数位外侧聚集，穿越后触发、走势加速；这是"有效突破会延续"的机制，对"突破失败后的反转"没有预测。Osler（2001，数字转引自 SR125）——触及且未反弹后的 30 分钟平均走势，整数位比任意价位大 0.0014%（基数 0.0063%），仍是加速而非失败后的反转。Osler（2005，JIMF 24(2)）〔检索摘要〕——止损单触发的价格级联；级联之后"反转概率异常高"；没有读原文，不能作数字。Curcio、Goodhart、Guillaume、Payne（1997，IJFE 2(3)）〔检索摘要，经他人转述〕——日内路透外汇上的支撑阻力与区间突破规则，毛利在计入买卖价差后基本消失；价位靠肉眼画。Bhattacharya、Holden、Jacobsen（2012，Management Science 58(2)）〔检索摘要〕——美国股票整数位的买卖不平衡，整数位交易者每年向他人转移逾 8.5 亿美元（这个数字是 Bloomfield 等 2024 转引的）；说的是在整数价挂单成交的人吃亏，不是 H1 收回事件。Neely 与 Weller（2003，JIMF 22(2)）〔检索摘要〕——日内技术规则（遗传规划与线性预测模型，半小时数据自 1996 年）样本外：有样本外超额收益的证据，但"现实交易成本消除了利润"（Neely 2011 转述）；仓库 T121 预注册已记为 C105 的锚不适用。
- **复现与反证**：对"假突破反转"没有直接复现也没有直接反证；对"整数位处的方向性交易"的反证是成本（Curcio 等 1997；Neely 与 Weller 2003）和整数位交易者吃亏（Bhattacharya 等 2012）。
- **换算链**：① 事件（收回）没有研究；② 外汇／美国股票；③ 任意时刻；④ 无配对对照；⑤ 无括号。**全断。**
- **分类**：机制线索。

### 2.3 RV-1 边缘拒绝

- **原研究**：Osler（2000）〔全文〕与 Osler（2001，转引）〔全文〕——同 §2.1 的 4.6 个百分点；这是十二个模板里唯一有"数字"的机制。Garzarelli、Cristelli、Pompa、Zaccaria、Pietronero（2014，Scientific Reports 4:4487）〔全文，PMC 版〕——伦敦证交所 9 只股票 2002 年全年逐笔数据；价位 = 多个时间尺度的局部极值，带宽 = 该尺度的平均绝对价格变动；反弹 = 进入带内又不穿越；给定先前反弹次数的条件反弹概率显著高于打乱序列的 1/2（χ² 检验 p < .001 到 45 秒尺度），**效应在约 150–180 秒以上消失**；没有策略检验。Chung 与 Bellotti（2021）〔摘要〕——见 §2.1。Zapranis 与 Tsinaslanidis（2012，Applied Financial Economics 22(19)）〔检索摘要〕——美国股票的水平支撑阻力位；结论没有从摘要里看到。
- **黄金的价位本身**：Aggarwal 与 Lucey（2007，Review of Financial Economics 16(2)）〔检索摘要〕——黄金日价在 $X00 整数位有心理壁垒的证据；Lucey 与 O'Connor（2016，Finance Research Letters 17:135–140）〔检索摘要〕——40 年黄金与白银日价，证据"弱且不一致"（检索摘要的转述，未读原文）。两篇都是日价、关于价格停留在整数位附近，与交易结局无关。Bloomfield、Chin、Craig（2024，Georgetown CRI WP 2024-02）〔全文〕——美国股票，FINRA／SEC 的 Electronic Blue Sheets，2019-07 至 2020-06，约 1.34 亿笔、2,000 万账户：整数价成交占 3.73%（无偏应为 1%），0／5 结尾占 21.34%（应为 20%）；个人比机构更偏向整数价，年轻、男性更明显；**论文本身不测收益**，只是转引 Bhattacharya 等（2012）与 Kuo、Lin、Zhao（2015，RFS，台湾期货）的"整数位交易者表现更差"。
- **复现与反证**：反弹频率的复现有 Osler 自己的两篇；反证是 Osler（2000）后半段不再显著、Curcio 等（1997）与 Neely 与 Weller（2003）的成本结论、Bhattacharya 等（2012）的整数位交易者亏损。
- **换算链**：① 15 分钟反弹频率 ≠ 24 根首达赢率（一个反弹可以仍然先碰到 −1 ATR 再到 +2 ATR，映射未知）；② 外汇非黄金；③ 任意时刻非 09:00；④ 随机价位非配对非触发日；⑤ 无括号；⑥ 若硬把 4.6 个百分点当作可比锚：.046 × .42 = .019 → .02，这就是旧候选走过的路——每一环都是假设。
- **分类**：机制线索（留有"另一个估计对象的数字"：+4.6 个百分点，15 分钟反弹频率，外汇 1996–98）。

### 2.4 BR-1 前日区间突破

- **原研究**：Holmberg、Lönnbark、Lundström（2013，Finance Research Letters 10(1):27–33；读的是 Umeå 工作论文 845 版）〔全文，表 2〕——美国原油期货**日线** OHLC，1983-03-30 至 2011-01-26（6,976 日）；规则 = 开盘价 ±ρ（ρ 由日内收益分布的分位而定，全样本估计）；当日最高越过 (1+ρ)×开盘则做多、最低跌破 (1−ρ)×开盘则做空，**当日收盘平仓，没有止损止盈，没有任何资金管理**；成功率 = 收盘相对入场为正的比例；假定在阈值价完美成交、零点差、零佣金（估计来回成本 .08%）。全样本（α = 10%）多头 738 笔、成功率 60.6%、平均 +.2019%、自助法 p = .0000；空头 826 笔、54.2%、+.1439%。分子期间：1983–1992 多头 49.2%（不显著）；1992–2001 多头 56.6%、+.037%；2001–2011 多头 66.1%、+.281%。作者结论："整个样本的成功不随时间稳健，很大程度上由最近、波动最大的期间解释"。Tsai、Wu、Syu、Lei、Wu、Ho、Wang（2019，IEEE Access 7:32061–32071）〔检索摘要〕——道指、纳斯达克、标普、恒生、台湾股指期货 1 分钟数据，"及时"开盘区间突破，五个市场年收益都超过 8%；没有读原文。Zarattini、Barbon、Aziz（2024，SFI RP 24-98／SSRN 4729284）〔检索摘要〕——2016–2023 年 7,000 多只美国股票，只做"Stocks in Play"的开盘区间突破，止损 + 大止盈（约 10:1），赢率约 26–27%（检索摘要自述出自原文，本稿未读）；CXO Advisory 对前一篇（QQQ 2016–2023）独立复核得 24% 赢率、1,795 笔〔检索摘要〕。
- **复现与反证**：Fetna（2026，SSRN 7428398，预注册，16 年期货数据 225 格）——"简单的开盘区间突破变体在现实交易成本下都不存活"〔检索摘要；SSRN 返回 403，没有读到〕；Concretum 的复核：原油开盘区间突破 2006–2009 盈利，之后减弱〔检索摘要〕。注意模板是"前一交易日区间在纽约 09:00 被收盘突破"，**不是**开盘区间突破；文献测的是开盘价阈值，与模板的事件不同。
- **换算链**：① 当日收盘为正的频率 ≠ 24 根首达赢率；② 原油／股指／美股非黄金；③ 开盘后非 09:00；④ "公平游戏" .50 非配对非触发日；⑤ 无括号（Holmberg）或 10:1 止盈（Zarattini 等）；⑥ —。**全断。**
- **分类**：机制线索（只有收益；分时段不稳定）。

### 2.5 BR-2 开盘区间突破

- **原研究**：同 §2.4 的 Holmberg 等、Tsai 等、Zarattini 等——这个模板与文献的事件最贴近，但它的决策时点不是纽约 09:00（v1 提案是伦敦时钟 08:00–10:00 的开盘区间，决策时点 10:00），已留到另版（T231 v2 §2 第 4 项）。
- **复现与反证**：同 §2.4；反证更强——成本后的存活是这组文献的核心争议。
- **换算链**：①–⑤ 同 §2.4。**全断。**
- **分类**：机制线索。

### 2.6 BR-3 压缩区间突破

- **原研究**：**查不到**同行评审的直接研究。Crabel（1990，Traders Press）是 practitioner 书，Holmberg 等只是引用它的"收缩—扩张"原则作为动机；检索 S22 的结论："专门针对 NR7／窄幅／内包日线突破的同行评审实证研究看来很少"，其余是 practitioner 回测（"内包日线出现后约 78% 突破前日区间"之类的网页统计，没有方法）。波动率聚集是风格化事实，但**不给方向**。
- **复现与反证**：无。
- **换算链**：连方向都没有，无从换算。
- **分类**：什么都没有。

### 2.7 RT-2 趋势均线回踩

- **原研究**：Han、Zhou、Zhu（2016，JFE 122(2):352–375）〔检索摘要〕——用多条移动平均（3 到 400 日）做横截面趋势因子，美国股票，多空组合月均约 1.5%（动量约 .7%）；是因子研究，不是回踩研究。Kavajecz 与 Odders-White（2004）〔检索摘要〕——移动平均规则与限价订单簿深度**负相关**（均线附近是簿子薄的地方）；这对"回踩均线会守住"是**反向**的机制线索（簿子薄，价格更容易穿过去）。检索 S23："没有找到直接检验价格触及均线后收益的论文"。
- **复现与反证**：对回踩事件没有复现也没有反证；对均线因子的反证见仓库对趋势类的既有记录（Huang 等 2020）。
- **换算链**：① 横截面月频因子 ≠ 回踩后的首达赢率；② 美股非黄金；③ 日频非 09:00；④ 无配对对照；⑤ 无括号。**全断**，且方向未定。
- **分类**：机制线索（弱；方向未定）。

### 2.8 RT-3 区间边界转支撑或阻力

- **原研究**：**查不到**。检索 S30："没有找到直接检验'跌破的支撑变成阻力'（极性／角色反转）的同行评审研究"。Osler（2000）的结论把"趋势在支撑阻力位被决定性穿越后延续"列为未来研究；Osler（2003）的机制——穿越触发外侧的止损单、走势加速——对"穿越后马上角色反转"是**反向**的；Kavajecz 与 Odders-White 的"报价离开后倾向回到价位"只说明回踩会发生，不说结局。
- **复现与反证**：无直接证据；间接方向与模板相反（加速）与相同（回报价位）都有。
- **换算链**：无从换算。
- **分类**：机制线索（方向未定）。按审查，RT-3 的延迟入场改变标签，它与 RV-2 是两笔不同的交易（T231 v2 §4.3）。

### 2.9 RV-3 隔夜缺口回补

- **原研究**："Price Gaps and Volatility: Do Weekend Gaps Tend to Close?"（Journal of Risk and Financial Management 18(3):132，2025）〔全文，表 1〕——道指、纳斯达克、德国 DAX 的 5 分钟数据，2013–2023，周末缺口 205／270／406 个；缺口 = 周一开盘与周五收盘之差超过 20 点；止盈放在缺口内侧距开盘 d 点、止损放在缺口外侧等距；"回补" = 止盈命中率高于止损命中率。道指 d = 10：止盈 91.71% 对止损 92.68%；d = 190：30.73% 对 44.88%；纳斯达克 d = 10：85.56% 对 85.93%，d = 190：11.85% 对 21.11%；DAX d = 10：94.09% 对 91.38%，d = 190：20.20% 对 17.98%。摘要："没有强烈的、普遍的偏向于很快回补缺口"；道指与纳斯达克在多数距离上**止损（延续）命中率高于止盈（回补）**。"Price gap anomaly in the US stock market: The whole story"（NAJEF 2020，1928–2018）〔检索摘要〕。Sodikov（2026）〔检索摘要〕——美国股指期货的隔夜缺口中点在 11:00 ET 前到达的比例 70.26%（2,825／4,021 日）。黄金与外汇：检索 S15 明确"没有找到外汇周日开盘缺口回补或黄金期货缺口延续的学术研究"。
- **复现与反证**：对"缺口回补"的反证就是 JRFM 2025 本身（股指、多数距离上延续 > 回补）。
- **换算链**：① 对称点数括号的命中率 ≠ 1:2 ATR 括号的首达赢率（但这是全部检索里最接近"有障碍的命中率"的研究）；② 股指非黄金；③ 周一开盘非纽约 09:00；④ 无配对对照；⑤ 对称 1:1 点数。
- **分类**：机制线索，方向与模板**相反**（对股指）；黄金没有研究。

### 2.10 CT-1 窄幅整理续行（审查点名：缺直接锚）

- **原研究**：Lo、Mamaysky、Wang（2000，Journal of Finance 55(4):1705–1765）〔检索摘要〕——美国股票 1962–1996 **日线**，核回归平滑后自动识别头肩、旗形、三角、双顶底等形态，若干形态含增量技术信息，纳斯达克最强；估计的是形态后的条件收益分布，没有止损止盈。Dawson 与 Steeley（2003，JBFA 30(1–2):263–293）〔检索摘要〕——英国 1986–2001 复制，结果与 Lo 等不同（弱）；没有读到具体结论。Gao、Han、Li、Zhou（2018，JFE 129(2):394–414）〔摘要，RePEc〕——标普 500 ETF 高频数据 1993–2013：从前收盘算起的首半小时收益预测末半小时收益，波动日、成交量日、衰退日、宏观数据发布日更强；"另外十个最活跃的国内外 ETF 也有"；检索摘要称含黄金与原油的 ETF／期货，**摘要没有点名，未核实**。
- **复现与反证**：Dawson 与 Steeley（弱化）；Bulkowski 的形态统计是 practitioner。
- **换算链**：① 日线形态后的条件收益 ≠ 回踩后的首达赢率；② 美股／英股非黄金；③ 日频非 09:00；④ 无配对对照；⑤ 无括号。**全断。**
- **分类**：机制线索。审查说的"CT-1 缺直接锚"属实。

### 2.11 CT-2 回调后再破局部极值

- **原研究**：Brock、Lakonishok、LeBaron（1992，JF 47(5)）、Sullivan、Timmermann、White（1999，JF 54(5)）、Moskowitz、Ooi、Pedersen（2012，JFE 104(2)）、George 与 Hwang（2004）、Huang 等（2020）——都是仓库里已登记的文献（候选报告 §1、T121 预注册 §4 的勘误：Moskowitz 等是 1–12 个月的时序动量，不能写成 N 根极值后的条件概率）；**本次没有重新打开**。Szakmary、Shen、Sharma（2010，Journal of Banking & Finance 34(2):409–426）〔检索摘要〕——28 个商品期货市场 48 年**月度**数据的趋势跟随；黄金的单项结果没有从摘要里看到。Park 与 Irwin（2004，综述）〔检索摘要〕——交易成本后多数期货净收益为正，**黄金、白银与标普除外**。
- **复现与反证**：STW 的数据挖掘修正；Park 与 Irwin 对黄金的总结；Huang 等（2020）。
- **换算链**：① 日／月频规则收益 ≠ 局部极值再破后的首达赢率；② 多为股指；③ 非 09:00；④ 无配对对照；⑤ 无括号。**全断。**
- **分类**：机制线索；"回调后再破局部极值"这个具体事件没有人测过。

### 2.12 CT-3 缺口守住后续行

- **原研究**：JRFM 2025（同 §2.9）——道指与纳斯达克多数距离上延续 > 回补，是"缺口延续"的数字；Gao 等（2018）——日内动量；Zarattini、Aziz、Barbon（2025，SSRN 7290621）〔检索摘要〕——SPY 日内动量策略。黄金：没有研究（同 §2.9）。
- **复现与反证**：DAX 的结果较弱；对黄金没有证据。
- **换算链**：同 §2.9。
- **分类**：机制线索（方向与模板一致，但只在股指）。

## 3. 检索记录

工具：WebSearch（搜索引擎，返回摘要与链接）、WebFetch（读取网页并由小模型按提问抽取；不支持 PDF）、网页读取器（读取 PDF 全文为文本）。**没有下载任何文件到本机**：PDF 只以文本形式读入内存。时刻：第一批 2026-12-01 03:54–04:10 UTC（使用上限中断前），第二批 07:05–07:13 UTC（恢复后）。

| # | 检索式（逐字） | 时刻（UTC） | 看到了什么 |
| --- | --- | --- | --- |
| S1 | Osler 2000 "Support for Resistance: Technical Analysis and Intraday Exchange Rates" reversal probability support resistance levels | 03:54–04:10 | FRBNY EPR 页、SSRN 888805、RePEc；摘要级 |
| S2 | Osler 2003 "Currency Orders and Exchange Rate Dynamics" Journal of Finance abstract stop-loss take-profit orders clustering | 同上 | Wiley、JSTOR、NY Fed SR 125、RePEc、SSRN 923370；摘要级 |
| S3 | Lallouache Vandeweyer round numbers order clustering EBS foreign exchange replication Osler | 同上 | Osler 2005 为 SR 150；Lallouache 与 Vandeweyer 2014 = arXiv:1307.5440；Lallouache 2015 博士论文 |
| S4 | Bloomfield 2024 round number traders foreign exchange retail "round numbers" losses paper | 同上 | 实为 Bloomfield、Chin、Craig 2024，美国股票（不是外汇）；另有 Spaenjers 等 SSRN 5043925、Baule 2024 |
| S5 | Holmberg Lönnbark Lundström 2013 "opening range breakout" crude oil futures profitability intraday | 同上 | FRL 10(1):27–33；工作论文 845 |
| S6 | Aggarwal Lucey 2007 "Psychological barriers in gold prices" Review of Financial Economics round numbers | 同上 | RFE 16(2):217–230；后续 Lucey 与 O'Connor 2016 |
| S7 | "Allure of Round Number Prices for Individual Investors" Bloomfield Chin Craig abstract performance returns limit orders round numbers | 同上 | Georgetown CRI WP 2024-02；摘要开头 |
| S8 | Holmberg Lönnbark Lundström opening range breakout crude oil futures success rate 50% results sample period NYMEX | 同上 | 只有摘要级："显著高于零收益、成功率高于公平游戏"；没有数字 |
| S9 | Neely Weller 2003 "Intraday Technical Trading in the Foreign Exchange Market" Journal of International Money and Finance abstract evidence excess returns transaction costs | 同上 | JIMF 22(2):223–237；Neely 2011 转述"现实成本消除利润" |
| S10 | Bhattacharya Holden Jacobsen 2012 "Penny Wise, Dollar Foolish" buy-sell imbalances round numbers Management Science abstract returns | 同上 | Management Science 58(2):413–431；摘要只到"stock traders focus on round…" |
| S11 | arXiv 1307.5440 Lallouache Vandeweyer "Tick Size Reduction and Price Clustering in a FX Order Book" abstract findings round numbers EBS | 同上 | 摘要片段：EBS 欧元兑美元、美元兑日元；最小变动价位缩小十倍导致强烈价格聚集 |
| S12 | Gao Han Li Zhou 2018 "Market Intraday Momentum" Journal of Financial Economics gold crude oil E-mini S&P first half-hour last half-hour | 同上 | JFE 129(2):394–414；SSRN 2440866 |
| S13 | Lo Mamaysky Wang 2000 "Foundations of Technical Analysis" Journal of Finance abstract head-and-shoulders flags conditional distribution results; Dawson Steeley 2003 UK visual technical patterns | 同上 | JF 55(4):1705–1765；JBFA 30(1–2):263–293 |
| S14 | Kavajecz Odders-White 2004 "Technical analysis and liquidity provision" Review of Financial Studies support resistance depth limit order book abstract | 同上 | RFS 17(4):1043–1071 |
| S15 | overnight gap fill continuation "gap-and-go" academic study intraday returns after opening gap forex gold futures profitability | 同上 | "gap-and-go"无同行评审用法；NAJEF 2020；JRFM 2025（MDPI）；Sodikov 2026；Fetna 2026；黄金／外汇无研究 |
| S16 | "failed breakout" OR "false breakout" trading strategy academic study win rate stop loss take-profit support resistance | 同上 | 只有 practitioner 页面与论坛 |
| S17 | gold XAUUSD intraday technical trading rules profitability study H1 support resistance breakout stop-loss take-profit academic | 同上 | 一篇 SSRN 黄金日内框架（VWAP＋EMA）、一篇 MACD 参数模拟、Park 与 Irwin 2004；其余为 practitioner；没有黄金 H1 支撑阻力研究 |
| S18 | Zapranis Tsinaslanidis 2012 "Identifying and evaluating horizontal support and resistance levels" Applied Financial Economics abstract findings US stock markets | 同上 | AFE 22(19):1571–1585；结论未见 |
| S19 | Curcio Goodhart Guillaume Payne 1997 "Do technical trading rules generate profits? Conclusions from the intraday foreign exchange market" support resistance results | 同上 | IJFE 2(3):217–236；结果来自他人转述 |
| S20 | Garzarelli Cristelli Pompa Zaccaria Pietronero 2014 "Memory effects in stock price dynamics" support resistance Scientific Reports probability bounce | 同上 | Sci Rep 4:4487 |
| S21 | Garzarelli Cristelli Pompa Zaccaria Pietronero arXiv "Memory effects in stock price dynamics: evidences of technical trading" support resistance conditional probability bounce Yahoo daily 10 years | 同上 | arXiv:1110.5197；PMC3967202 |
| S22 | "narrow range" OR "volatility compression" OR "NR7" OR "inside day" breakout trading rule empirical study returns volatility expansion academic | 同上 | 同行评审稀缺；Zarattini 与 Aziz 2024、Lundström 2017、Concretum |
| S23 | moving average pullback "buy the dip" trend following "pullback" academic paper returns after touching moving average intraday OR daily evidence | 同上 | "没有找到直接检验触及均线后收益的论文" |
| S24 | Tsai 2019 opening range breakout machine learning futures markets "ORB" ORB trading strategy with machine learning abstract results | 同上 | IEEE Access 7:32061–32071；后续 LSTM／遗传算法变体 |
| S25 | Han Zhou Zhu 2016 "A trend factor: Any economic gains from using information over investment horizons?" Journal of Financial Economics abstract moving averages | 同上 | JFE 122(2):352–375 |
| S26 | Zarattini Aziz 2024 "A Profitable Day Trading Strategy For The U.S. Equity Market" ORB Qullamaggie results win rate average return per trade sample period 2016-2023 | 同上 | SFI RP 24-98／SSRN 4729284；CXO Advisory 复核 |
| S27 | Szakmary Shen Sharma 2010 "Trend-following trading strategies in commodity futures: A re-examination" Journal of Banking & Finance gold results abstract | 同上 | JBF 34(2):409–426；黄金单项未见 |
| S28 | Lucey Lucey Tully 2016 "Mind the gap: Psychological barriers in gold and silver prices" Finance Research Letters abstract findings round numbers 100 50 | 同上 | 作者实为 Lucey 与 O'Connor；FRL 17:135–140 |
| S29 | "breakout retest" OR "retest of breakout" OR "pullback after breakout" trading strategy empirical study academic SSRN win rate | 07:05–07:13 | 没有专门论文；只有 practitioner 的 55–65% 自述 |
| S30 | "support becomes resistance" OR "role reversal" OR "polarity principle" support resistance levels empirical evidence stock prices study | 同上 | 没有直接检验角色反转的同行评审研究；另有 arXiv:2101.07410 |
| S31 | Osler 2005 "Stop-loss orders and price cascades in currency markets" Journal of International Money and Finance abstract findings | 同上 | JIMF 24(2):219–241；SR 150 |

网页读取（19 次）：

| # | 地址 | 方式 | 结果 |
| --- | --- | --- | --- |
| F1 | newyorkfed.org/research/epr/00v06n2/0007osle.html | WebFetch | 只有摘要与元数据 |
| F2 | newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf | 网页读取器 | **Osler 2000 全文与表 8–12** |
| F3 | newyorkfed.org/medialibrary/media/research/staff_reports/sr125.pdf | WebFetch | 不支持 PDF，失败 |
| F4 | ideas.repec.org/a/bla/jfinan/v58y2003i5p1791-1819.html | WebFetch | Osler 2003 摘要（转述） |
| F5 | onlinelibrary.wiley.com/doi/abs/10.1111/1540-6261.00588 | WebFetch | HTTP 403 |
| F6 | newyorkfed.org/research/staff_reports/sr125.html | WebFetch | SR 125 摘要（转述） |
| F7 | sr125.pdf | 网页读取器 | 第一次返回错误 |
| F8 | sr125.pdf（不走缓存） | 网页读取器 | **Osler 2003／SR 125 全文与表 I–IV** |
| F9 | econ.umu.se/ueslpnr/ues845.pdf | WebFetch | 证书校验失败 |
| F10 | econ.umu.se/ueslpnr/ues845.pdf | 网页读取器 | **Holmberg 等 2013 工作论文全文与表 2** |
| F11 | fdic.gov/consumer-research/working-papers | WebFetch | 只有引用信息 |
| F12 | cri.georgetown.edu/…/Bloomfield-Chin-Craig-2024-Georgetown-CRI-WP.pdf | 网页读取器 | **Bloomfield 等 2024 全文与表 1–2、S1–S2** |
| F13 | ideas.repec.org/a/eee/jfinec/v129y2018i2p394-414.html | WebFetch | Gao 等 2018 摘要（转述） |
| F14 | nature.com/articles/srep04487 | WebFetch | 重定向到登录页 |
| F15 | mdpi.com/1911-8074/18/3/132 | WebFetch | **JRFM 2025 周末缺口论文全文与表 1** |
| F16 | pubmed.ncbi.nlm.nih.gov/24671011 | WebFetch | 只有 cookie 提示 |
| F17 | pmc.ncbi.nlm.nih.gov/articles/PMC3967202 | WebFetch | **Garzarelli 等 2014 全文** |
| F18 | papers.ssrn.com/sol3/papers.cfm?abstract_id=7428398 | WebFetch | HTTP 403 |
| F19 | arxiv.org/abs/2101.07410 | WebFetch | Chung 与 Bellotti 2021 摘要 |

**没有做的检索**（如实）：没有重新打开 Brock 等 1992、STW 1999、Moskowitz 等 2012、George 与 Hwang 2004、McLean 与 Pontiff 2016、Sullivan 等——它们是仓库里已登记的反证／折算依据，本次没有重新核对；没有检索 Zhou、Zhu 等的均线择时、Han 等 2022 的商品趋势因子、Kuo 等 2015 原文、Aggarwal 与 Lucey 2007 原文、Lucey 与 O'Connor 2016 原文；没有检索黄金日内的日内动量或定盘时刻研究（只有 S15、S17 两条泛检索）。这些都是下一步可以补的。

## 4. 读过的文献逐篇（读到全文或摘要的）

| 文献 | 链接或 DOI | 读到 | 关键数字（按原文） |
| --- | --- | --- | --- |
| Osler, C. L. (2000). Support for Resistance: Technical Analysis and Intraday Exchange Rates. FRBNY Economic Policy Review 6(2), 53–68 | newyorkfed.org/research/epr/00v06n2/0007osle.html | 全文 | 发布价位反弹 60.8% 对任意 56.2%；马克 +4.2、日元 +5.6、英镑 +4.0 个百分点；反弹 = 15 分钟后仍在原侧；纽约 9:00–16:00，1 分钟报价，1996-01 至 1998-03；无策略检验 |
| Osler, C. L. (2003). Currency Orders and Exchange Rate Dynamics: An Explanation for the Predictive Success of Technical Analysis. Journal of Finance 58(5), 1791–1819；读的是 NY Fed Staff Report 125（2001-03） | DOI 10.1111/1540-6261.00588；newyorkfed.org/research/staff_reports/sr125.html | 全文（工作论文版） | 9,667 笔委托，1999-09-01 至 2000-04-11；止盈在 00 占 9.3%、止损 4.4%；止损买单 01–10 占 14.4% 对 90–99 占 7.4%；整数位反弹频率比任意价位高 4.6 个百分点（转引 Osler 2001）；穿越后 30 分钟平均走势大 0.0014%（基数 0.0063%）；"对市场效率保持沉默" |
| Holmberg, U., Lönnbark, C., Lundström, C. (2013). Assessing the profitability of intraday opening range breakout strategies. Finance Research Letters 10(1), 27–33；读的是 Umeå 工作论文 845 | econ.umu.se/ueslpnr/ues845.pdf | 全文 | 原油期货日线 1983-03-30 至 2011-01-26；全样本多头 738 笔 60.6%、空头 826 笔 54.2%；分子期间不稳定；无止损止盈；零成本 |
| Bloomfield, A., Chin, A., Craig, A. W. (2024). The Allure of Round Number Prices for Individual Investors. Georgetown CRI WP 2024-02 | cri.georgetown.edu | 全文 | 美国股票 EBS 2019-07 至 2020-06；整数价 3.73%（应为 1%）；0／5 结尾 21.34%（应为 20%）；不测收益 |
| (作者待补；检索摘要称为 Janse van Rensburg 等，未核实) (2025). Price Gaps and Volatility: Do Weekend Gaps Tend to Close? Journal of Risk and Financial Management 18(3), 132 | mdpi.com/1911-8074/18/3/132 | 全文 | 道指／纳斯达克／DAX，5 分钟，2013–2023；道指 d = 10 止盈 91.71% 对止损 92.68%，d = 190 30.73% 对 44.88%；无一致回补偏向 |
| Garzarelli, F., Cristelli, M., Pompa, G., Zaccaria, A., Pietronero, L. (2014). Memory effects in stock price dynamics: evidences of technical trading. Scientific Reports 4, 4487 | nature.com/articles/srep04487；PMC3967202 | 全文 | 伦敦证交所 9 只股票 2002 年逐笔；条件反弹概率显著高于 1/2 到 45 秒尺度；150–180 秒以上消失；无策略检验 |
| Gao, L., Han, Y., Li, S. Z., Zhou, G. (2018). Market intraday momentum. Journal of Financial Economics 129(2), 394–414 | DOI 10.1016/j.jfineco.2018.05.009 | 摘要 | 标普 500 ETF 1993–2013；首半小时预测末半小时；另十个 ETF |
| Chung, K., Bellotti, A. (2021). Evidence and Behaviour of Support and Resistance Levels in Financial Time Series | arXiv:2101.07410 | 摘要 | 日内支撑阻力位显著反转趋势；先前反弹越多越可能反弹；随时间衰减 |

（作者姓名按原文拼写；JRFM 2025 的作者名没有在读取结果里保留，标"待补"。）

## 5. 查不到的

- 黄金、纽约 09:00 决策时点、固定 ATR 括号的任何赢率差：**查不到**。
- 突破位首回踩（RT-1）的直接研究：**查不到**。
- 假突破收回（RV-2）的直接研究：**查不到**。
- 区间边界角色反转（RT-3）的直接研究：**查不到**。
- 压缩区间突破（BR-3）的同行评审研究：**查不到**。
- 均线回踩（RT-2）的"触及均线后收益"研究：**查不到**。
- 黄金或外汇的周末／隔夜缺口回补或延续研究：**查不到**。
- "回调后再破局部极值"（CT-2）这个具体事件的研究：**查不到**（只有日／月频的通道与动量规则）。
- 折算前 ≥ .0714 的固定括号赢率差（任何市场）：**查不到**。

## 6. 要 codex 定的问题

〔12-01 第三份裁决（`docs/reviews/2026-12-01-pline-round3-codex-ruling.md` 第三部分）已逐项裁定，结果附在各项末尾；正文不改。总结果：接受"本轮所查材料中，数值锚 0、机制线索 11、无合格方向线索 1（BR-3）"；十一条线索可以排后续功课和合成实现的先后，正式 P1 首轮仍送零个。〕

1. **"数值锚"的判定规则**（§1 末）：①–⑤ 全部同一或有桥接数字才算——是否接受；Osler 的 +4.6 个百分点是否允许以"另一个估计对象的数字"形式留在记录里（本稿留在 §2.3）。
   〔裁决：**判定规则通过**。原估计对象、市场、决策时钟、对照、障碍与期限须相同，或逐环有可审查的定量桥接，再做发表后折算；保留原研究、复现／反证和阅读层次。Osler 的 60.8% 对 56.2% 可以原数保留，旁注"外汇发布价位与随机价位，15 分钟后仍在原侧"；它未测黄金配对日的 24 根首达差。旧 `.05 × .42 ≈ .021` 只能说明旧规划尺度，不能为十二项分别赋 `.02`。〕
2. **首轮送零个模板之后，效应锚功课的时点**：审查 1.3 第 2 项说"在 T233 前完成"——既然首轮送零个，T233 不开，锚功课是停在这里，还是继续补 §3 末列的未检索项（均线择时、商品趋势因子、黄金日内动量）。
   〔裁决：**本轮锚核实结案**。RT-1、RV-2 可以因问题清楚而优先写合成规格；弱、反向或只读过摘要的线索按各自性质标注，不能统称"有正向支持的十一项"；以后出现能接上目标首达结果、可比对照或严格桥接的具体来源再重开，不继续泛搜均线、商品动量来补篇数；BR-3 的结论限于这次检索范围。〕
3. **JRFM 2025 的对称点数括号**：它是全部检索里唯一"有障碍的命中率"研究（股指周末缺口）；是否允许作为 RV-3／CT-3 的"反方向机制线索"登记（本稿这样登记），还是因为市场与括号都不同而不登记。
   〔裁决：**JRFM 2025 可登记为反方向线索**。道指和纳指若干距离下延续侧触及更多，对"缺口普遍回补"的 RV-3 构成反向线索，对 CT-3 仅是市场受限的同向线索，DAX 另列。稿中部分两侧命中率相加超过 100%，显然不能当作一笔互斥交易的 TP／SL 首达分布。不得据此反转黄金的预设方向。〕
4. **Bloomfield 等 2024 的引用方式**：v1 与候选报告把它写成"整数位交易者收益更差"，实为"个人投资者在整数价交易的普遍性"并转引他人的亏损结果；是否在候选报告的前向勘误里改措辞（本稿不改旧文件）。
   〔裁决：**前向勘误已出**（主会话已加到旧候选报告 `candidates-P1-2026-10-29.md` 和 v1 设计稿 `pline-restart-designs-2026-12-01.md` 的页首）。可用文字："Bloomfield、Chin、Craig（2024）研究美国股票投资者在整数价成交的普遍性和投资者差异。文中关于整数价交易者表现较差的结论转引其他研究，本文没有自行检验交易收益。"勘误指向旧候选报告及 v1 的相关措辞，保留原候选、原登记时间和当时的裁决。〕

## 7. 本稿没有做的事

没有读真实行情，没有计数，没有下载任何文件到本机（PDF 只以文本读入内存），没有运行 `propose_split()`／`coverage_segments()` 或任何测试套件（只按任务说明在最后跑一次文档与卫生测试），没有改代码、配置、蓝图、STATUS、T232 预注册、旧候选文件。所有标"检索摘要"的条目都还没有打开原文；§3 末列的文献没有检索。
