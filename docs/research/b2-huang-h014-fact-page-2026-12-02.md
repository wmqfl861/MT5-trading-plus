# Huang 等原文事实页（H014 第 7 槽文献基础）：两条引文的身份核对、可定位出处与 H014 操作定义逐项对照（2026-12-02，T254）

- **性质与边界**：本文件是研究方按 codex 预检裁决（`docs/reviews/2026-12-02-t252-a1-package-precheck-codex-ruling.md`「第 1 步的两项缺口 (b)」与「U15 之前可安排的任务 T254」）交付的**原文事实页**：先核对两条引文各自是哪篇论文，再用可定位出处核到原文页码/表号/摘录，最后与 H014 的操作定义逐项对照。**本页只写文献事实，不改任何候选与卡的原文**（五项预筛绑定其 SHA）；正式的异同裁决由 A1 在第 8 步执行（草案 §9-3 待裁项），本页末节只列事实与问题。未下载任何行情数据集、未注册账号、未提交表单、未跑 `bt`/回测/预筛。
- **任务定位**：T254 交付之一；裁决原文：「正式卷应给出可定位的原文页码、表号或摘录，列出论文比较的问题，再与 H014 的『24 个完整月的筛选、至少 18 月、均值符号固定随后 6 个月、单一 XAUUSD、同手数与出场成本』逐项对照」。
- **查证时间**：2026-12-02 10:14–10:22 UTC（系统时钟取 UTC，逐项记录见 §6）。

## 1. 两条引文分别出现在哪里

| 引文 | 仓内位置（行号） | 角色 |
| --- | --- | --- |
| 甲："Huang, D., Li, F., Yu, L. & Zhou, G. (2020). Time Series Momentum Is Not Lost. Review of Asset Pricing Studies 10(1): 33-67" | `research/candidates/C910.toml` 第 31 行（`[literature] replications`）；`research/cards/H014-v1.toml` 第 19 行（`phenomenon`）与第 23 行（`graveyard_checked`）；`docs/research/b2-c910-declared-2026-12-01.md` §1.1/§1.3（"Huang, Li, Yu & Zhou 2020, RAPS 10(1)"） | C910 登记为**趋势族发表后证据**（replications）；H014 卡把它当作第 7 槽历史均值基准的文献出处 |
| 乙："Huang, Li, Wang & Zhou (2020), Time-series momentum: Is it there?, JFE 135(3): 774-794" | `research/candidates/C003.toml` 第 21 行（`[literature] rebuttals`）；同文件第 13 行（`mechanism`：蓝图 §6.6 要求的历史均值基准对照） | 蓝图指定的**反驳/对照**引文（C003 据此必须带历史均值基准） |

codex 裁决已指出这两处指向不同论文。下面逐条核对。

## 2. 引文甲的核对结果：未能定位到这篇论文

**四条独立检索路径都指向同一结论：Review of Asset Pricing Studies 10(1) 里没有这篇论文。**

1. **Crossref 题名检索**（2026-12-02 10:15 UTC，`api.crossref.org`）：`query.title=Time Series Momentum Is Not Lost` + `query.container-title=Review of Asset Pricing Studies` → 返回的命中是 RAPS 其他动量论文（如 "Time-Varying Skewness and Momentum Crashes"，RAPS 16(4), 2026），没有 Huang/Li/Yu/Zhou 的该题名论文。
2. **Crossref 作者检索**（同上）：`query.author=Dashan Huang … Guofu Zhou` + 题名关键词 "Time Series Momentum" → 只命中引文乙（JFE 135(3): 774–794）与其 SSRN 工作稿（10.2139/ssrn.3165284，2018）以及 Guofu Zhou 的其他论文；没有 RAPS 条目。
3. **OpenAlex 卷期过滤**（2026-12-02 10:16 UTC，`api.openalex.org`）：按 RAPS ISSN + 卷 10 期 1 过滤返回 0 条（索引口径问题，不作为独立依据）。
4. **出版社期次页**（2026-12-02 10:18 UTC，抓取 `https://academic.oup.com/raps/issue/10/1`）：OUP 官网 Volume 10, Issue 1, February 2020, Pages 1–198 的**完整目录**只有 5 篇文章加 1 篇勘误：
   - Preventing Controversial Catastrophes（Steven D Baker 等），pp. 1–60，DOI 10.1093/rapstu/raz001；
   - Learning, Fast or Slow（Brad M Barber 等），pp. 61–93，DOI 10.1093/rapstu/raz006；
   - Real Exchange Rates and Currency Risk Premiums（Pierluigi Balduzzi, I-Hsuan Ethan Chiang），pp. 94–121，DOI 10.1093/rapstu/raz002；
   - First to "Read" the News: News Analytics and Algorithmic Trading（Bastian von Beschwitz 等），pp. 122–178，DOI 10.1093/rapstu/raz007；
   - Annual Report of the Society for Financial Studies for 2018–2019，pp. 179–197，DOI 10.1093/rapstu/raz009；
   - Erratum，p. 198。

   没有任何 Huang、Li、Yu 或 Zhou 的论文，也没有题为 "Time Series Momentum Is Not Lost" 的文章。引文甲所标页码 33–67 与该期实际文章区间（1–60、61–93、94–121、122–178、179–197）中的任何一篇起止都对不上。

**事实层结论（按本页核到的证据表述，正式勘误措辞留给 A1/勘误页）**：按公开书目渠道，题为 "Time Series Momentum Is Not Lost" 的 Huang, Li, Yu & Zhou 论文**不存在于所引期刊 RAPS 10(1)**，也未在 Crossref/OpenAlex 定位到任何期刊/载体下的同名论文。与引文甲最接近的真实论文是引文乙：题名相近（"Is it there?"）、作者三姓重合（Huang、Li、Zhou）、年份同为 2020、"组合与逐资产口径"的结论内容与 C910 引注文字（"组合层面延续，但逐资产信号弱"）在主题上对应。引文甲很可能是对引文乙的一次书目讹变——但**这一判断是研究方的事实性推断，不代 A1 签字**；候选与卡的原文一字不改，勘误以独立事实页（即本文件）保留原件。

**对对照表的含义**：引文甲没有可核的原文，§4 的逐项对照只能对引文乙做；H014 操作定义与「引文甲」之间的对照项一律标「原文未能定位，无从对照」。

## 3. 引文乙的核对结果：已定位并核到原文

### 3.1 书目身份（Crossref DOI 记录，2026-12-02 10:15 UTC）

| 项 | 记录 |
| --- | --- |
| 题名 | Time series momentum: Is it there? |
| 作者 | Dashan Huang（Lee Kong Chian School of Business, Singapore Management University）；Jiangyuan Li（School of Economics, SMU）；Liyao Wang（SMU）；Guofu Zhou（Olin Business School, Washington University in St. Louis；兼 CAFR）——作者单位取自原文首页（§3.2） |
| 期刊卷期页 | Journal of Financial Economics 135(3): 774–794 |
| 年月 | 2020 年 3 月期；在线 2019-08-09（Crossref issued 2020-03） |
| DOI | 10.1016/j.jfineco.2019.08.004 |
| 工作稿 | SSRN 10.2139/ssrn.3165284（2018，题名 "Time-Series Momentum: Is it There?"） |

与 C003 第 21 行所引完全一致（作者、题名、刊名缩写、卷期、页码全对）。**注意作者第二人**：Crossref 记录为 Jiangyuan Li，不是 "F. Li"；第三作者为 Liyao **Wang**（引文乙写法正确）。

### 3.2 原文与核读范围

- **所用原文**：`https://down.aefweb.net/WorkingPapers/w717.pdf`（2026-12-02 10:17 UTC 下载，19 页）。该文件内容是 **JFE 出版版排印**：每页页眉为 "Journal of Financial Economics 135 (2020) 774–794"，首页含 DOI 10.1016/j.jfineco.2019.08.004 与版权行 "© 2019 Elsevier B.V. All rights reserved."，作者单位与 Crossref 一致。托管站是该工作论文系列的第三方镜像（Australasian Economic Forum w717），URL 是工作论文系列、文件本体是出版版排印——如实注明这一差异。
- **核读范围**：全文 19 页逐页核读，覆盖 JFE p. 774–792（摘要、§1 引言、§2 数据、§3 逐资产回归、§4 pooled regression、§5 交易策略比较与 Table 1–11）。**该排印件止于 p. 792**（Table 11 之后），JFE p. 793–794 的 §6 结论与参考文献部分未在此件内——如实标注「§6 结论页未核到排印件」；本页所有页码/表号定位都指 JFE 排印页码。RFS 性质的期刊网页正文未另开（ScienceDirect 付费墙未越过，也没有需要）。

### 3.3 论文比较的问题（§1，p. 775–776）

论文把 "时间序列动量（TSM）是否存在" 拆成三层比较：

1. **逐资产口径**：过去 12 个月收益是否预测下一个月收益——逐资产时间序列回归（Eq. (1)，p. 778：`r_{t+1,i} = α + β r_{t−12:t,i} + ε`）。
2. **组合口径（pooled regression）**：MOP 式堆叠全部品种的回归得到的大 t 统计量（4.34）是否统计可靠——用参数化 wild bootstrap 与非参数 pairs bootstrap 重算 5% 临界值（§4.3，p. 782–783）。
3. **策略口径**：TSM 策略的盈利是否需要"可预测性"——与一个**不需要可预测性**的替代策略比较：TSH（time series history），按**历史样本均值的符号**持仓（§5.1，Eq. (17)，p. 788）。

### 3.4 数据与样本（§2，p. 776；Table 1，p. 777）

- 55 个品种：24 商品期货 + 9 发达国家股指期货 + 13 发达国家政府国债期货 + 9 货币远期——与 Moskowitz, Ooi & Pedersen (2012, "MOP") Table 1 同一清单（p. 776：「We collect futures prices for 24 commodities, nine developed country equity indexes, 13 developed government bonds, and nine currency forwards from MOP's Table 1」）。
- 频率与口径：日超额收益（近月/次近月合约）复利成月度累计收益指数；回归用月度。
- 样本期：全样本 1985 年 1 月–2015 年 12 月（p. 776：「The sample period is from January 1985 to December 2015」）；样本外评估期 2000 年 1 月–2015 年 12 月（前 15 年估参数，p. 780）；策略比较的投资期 1986.01–2015.12（Table 9、Table 10 表注）。
- 黄金在 Table 1 Panel A（商品期货）：起点 1985 年 1 月，年化均值 1.54%、年化波动 13.65%、一阶自相关 −0.12。

### 3.5 主要结论（页码/表号/摘录级定位）

| # | 结论 | 定位 | 摘录/数值 |
| --- | --- | --- | --- |
| 1 | 逐资产回归：TSM 证据弱 | Table 2（p. 779）、Fig. 1 Panel B（p. 778） | 55 个资产里仅 8 个的斜率在 10% 水平显著（≈15%，正文 p. 778）；样本外平均 R²_OS = −0.67%、仅 3 个资产显著为正。**黄金行（Table 2）**：β̂ = 0.29、t = 1.43、R² = 0.42%、R²_OS = −0.38——黄金的逐资产 12 月动量回归在任何惯常水平都不显著 |
| 2 | pooled regression 的大 t 统计量不可靠 | §4.3、Table 4（p. 783）、正文 p. 775 与 p. 784 | 收益对收益的 t = 4.34；wild bootstrap 5% 临界 12.53、pairs bootstrap 5% 临界 4.83，「They are larger than 4.34, thus this finding is robust to all alternative cases」。符号回归版 t = 3.11 vs 临界 9.26/3.63。限 MOP 样本期 1985.01–2009.12 亦不显著（Table 7，p. 786）；控制固定效应后 t 降为 3.37（Table 8，p. 787；正文 p. 786「the most important result is that the t-statistic is 3.37 when controlling for fixed effects」） |
| 3 | TSM 与 TSH 逐资产表现几乎相同 | §5.1、Table 9（p. 789） | 55 个资产里仅 5 个的 TSM 平均收益高于 TSH；按夏普比较结果不变。**黄金行（Table 9，投资期 1986.01–2015.12）**：TSM 月均收益 0.55 vs TSH 0.66（差 −0.50，标 *、p = 0.10）；TSM 夏普 0.12 vs TSH 0.03（差 0.11，p = 0.10）——两个方向的差异都不在 5% 水平显著 |
| 4 | 组合层面：等权下两策略差异不显著；部分加权方案下例外 | §5.2、Table 10（p. 791–792）、正文 p. 790 | 等权（Panel A）：TSM−TSH 月均收益差 0.14%（p = 0.19）；FF4 alpha：TSM 0.15%（t = 1.94）vs TSH 0.05%（t = 0.80），alpha 差 0.10%（p = 0.29）；AMP 三因子 alpha 差 −0.02%（p = 0.84）。**保留原文细分（正文未强调）**：按 MOP 式波动率加权（Panel B）均差 0.42%（标 *、p = 0.07）；零投资约束（Panel D）均差 0.45%（标 **、p = 0.03）——这两种加权下组合层面 TSM 优于 TSH 达到 10%/5% 水平。两条腿分解（正文 p. 790）：业绩主要来自长腿，短腿收益与零无异 |
| 5 | 预测斜率：TSM 预测几乎不比 TSH 预测多含信息 | §5.3、Table 11（p. 792） | TSM 预测对 TSH 预测回归的斜率 0.19–0.30、t < 1（总体 0.19/t=0.61，商品 0.15/t=0.42）；反向斜率 0.99–1.04、t 很大（总体 1.09***/t=18.56） |
| 6 | 摘要总括 | p. 774 摘要 | "While the t-statistic in a pooled regression appears large, it is not statistically reliable as it is less than the critical values of parametric and nonparametric bootstraps. From an investment perspective, the TSM strategy is profitable, but its performance is virtually the same as that of a similar strategy that is based on historical sample mean and does not require predictability. Overall, the evidence on TSM is weak, particularly for the large cross section of assets." |

**本页不引的两处**：正文 §1 的 "predictive slope" 脚注与 §5.3 提到的某 2015 年作者名，排印件文字识别不确切，本页只引 Table 11 的数值事实，不引该名字；§6 结论与参考文献（p. 793–794）未在排印件内，未核。

## 4. H014 操作定义逐项对照表

**H014 操作定义的来源**（本对照只引用，不改原文）：

- 草案 §6「第 7 槽的定义」（`docs/research/b2-prereg-draft-round1-2026-11-30.md` 第 73 行）；
- `research/cards/H014-v1.toml` 第 20 行（`mechanism`）与第 26–28 行（`[rules]`）。

**对照基准**：H014 的引文是引文甲（RAPS），而引文甲未能定位原文——凡与引文甲对照的项目标「原文未能定位，无从对照」。能核到原文的是引文乙（JFE 论文的 TSH 策略与逐资产/组合证据），对照按 H014 操作定义 vs 引文乙的对应做法做。

| # | H014 / 草案 §6 的操作定义 | 引文乙（JFE 论文）的对应做法 | 判定 | 依据 |
| --- | --- | --- | --- | --- |
| 1 | **24 个完整月的筛选**：训练窗 = 此前 24 个日历月；只取完整月（月初锚在上一日历月内、月内有 bar、该月已走完、月内 bar 数 ≥ 各月 bar 数中位数的 50%）；不完整月记缺月不补零；逐折报有效月数与缺月原因 | TSH 用**从投资期起点起累计的样本均值**（r̃_{t,1} = t 月起的累计收益；Eq. (17) p. 788「the historical sample mean」），不是 24 个月滚动窗；全文无完整月筛选/缺月门槛的表述 | **不同**（窗口长度与月度筛选机制都不同；且引文甲原文未能定位） | Eq. (17)、§5.1、Table 9 表注 |
| 2 | **至少 18 月**：完整月 < 18 → 该折整段空仓并记原因（首折可能只有 23 个完整月） | 原文无对应（无最小月数门槛；投资期起点 1986.01 由数据决定） | **原文无对应** | Table 9/10 表注 |
| 3 | **均值符号固定随后 6 个月**：训练窗均值符号 → 测试窗 6 个月恒定方向（正 +1/负 −1/零 0），从测试窗首根生效，折末平仓 | TSH 的符号**每月重估**：sign(历史累计均值) 决定**下一个月**的方向（Eq. (17)），持有期 1 个月、逐月更新；非"一次拟合冻结 6 个月" | **不同**（更新频率与持有期：月度重估/单月 vs 折内冻结/6 个月） | Eq. (17)、Eq. (18)（p. 788） |
| 4 | **单一 XAUUSD**（symbols = ["XAUUSD"]，H1） | 55 个期货品种横截面；策略逐资产实现（TSH per asset），另有组合层四类加权比较；黄金是其中之一，黄金行数据可直接对照 | **不同**（单品种 vs 55 品种；但原文提供了黄金单品种行，可逐位对照 Table 2 与 Table 9 的 Gold 行） | §2、Table 2、Table 9 |
| 5 | **同手数与出场成本**：统一 0.01 手、SL 2×ATR14、TP 3×ATR14、点差单一口径（B2 §3/§4） | 原文无 SL/TP/固定手数概念；组合层面权重四类（等权/波动率加权/过去 12 月收益加权/2·10 约束）。交易成本：**在本次核读范围（p. 774–792）内未见到成本设定或扣费口径**——如实写「未能核到成本处理」，不推断 | **原文无对应**（成本）；**原文无对应**（SL/TP/手数） | Table 10 各 Panel；§3.2 核读范围说明 |
| 6 | **逐折重新拟合（fitted）**：滚动 24 个月训练窗 / 6 个月测试窗 / 6 个月步长 | TSH 的均值是递推的全历史累计（每过一月样本 +1 个月），非滚动窗重置 | **不同** | Eq. (17) |
| 7 | 角色定位：第 7 槽是**对照**（"对照基准，不是独立假设"、无独立通过诉求，H014 卡第 19 行） | 论文把 TSH 用作**质疑 TSM 证据的替代策略**（"does not require predictability"，摘要与 §5）——两者角色同为"漂移/对照基准" | **一致（角色层面）** | p. 774 摘要、§5 开头 |

逐项小结：五项裁决点名对照里，"24 个完整月""至少 18 月""同手数与出场成本"三项在引文乙里**不同或无对应**；"均值符号固定随后 6 个月"与原文 TSH 的月度重估**不同**；"单一 XAUUSD"与原文 55 品种**不同**（但原文黄金行可对照）。与引文甲（RAPS）则**全部无从对照**。这一事实结构正好落进裁决的话——"接受由 A1 列明最终异同"：本页只提供逐项依据。

## 5. 留给 A1 的异同列明（只列事实与问题，不代 A1 下结论）

1. **书目事实**：RAPS 10(1)（2020 年 2 月，pp. 1–198）没有 "Time Series Momentum Is Not Lost"，四条独立检索渠道一致；JFE 135(3): 774–794 存在且已核到出版版排印全文（p. 774–792）。仓内 C910、H014、declared 文档三处引文甲；C003 引文乙。**问题**：C910 `replications` 与 H014 `phenomenon` 引注的论文身份如何处理（候选与卡原文按预筛绑定不动，由正式卷勘误页与 A1 裁定）。
2. **"组合层面延续，但逐资产信号弱"这句话的可核性**：引文乙的摘要与正文支持"逐资产弱"（8/55 显著、样本外 R²_OS 均值 −0.67%、黄金行 t = 1.43）；"组合层面延续"在引文乙里的对应物是"TSM 策略盈利、但与不需要可预测性的 TSH 几乎相同（等权差异不显著）"——即组合层面的盈利**未与历史均值对照区分开**。**问题**：C910 用它当"发表后证据（replications）"时，"延续"一词按哪个口径成立，需要 A1 列明。
3. **H014 与引文乙 TSH 的六处结构性差异**（§4 表）：窗口（24 个完整月滚动 vs 全历史累计）、月度筛选（有 vs 无）、更新频率（折内冻结 6 个月 vs 月度重估）、持有期（6 个月 vs 1 个月）、品种（1 个 vs 55 个）、执行层（0.01 手 + SL/TP + 点差 vs 原文无成本/无止损概念）。**问题**：这些差异里哪些仍算"引文的对照实现"、哪些已构成独立设计——由 A1 列明；本项目预写规则不变。
4. **引文乙自身的内部细分**：等权与过去收益加权下 TSM−TSH 不显著（p = 0.19 / 0.12），但波动率加权（p = 0.07）与零投资约束（p = 0.03）下 TSM 组合层面优于 TSH（Table 10 Panel B/D）。**问题**：引用该文支持"历史均值基准足以对照趋势"时，如何对待这两个对结论不利的格子。
5. **发表后缺口**：引文乙样本止于 2015.12（月频、期货横截面）；本项目 XAUUSD H1、2017 年起。2016 年以后单一黄金市场月收益均值延续性的已核实证据，本次检索没有找到（机制证据页 §1 的检索记录）。**问题**：第 7 槽对照在留出段（2023-10 → 2025-10）上的意义如何表述，由 A1 在正式卷处理。
6. **MOP (2012) 的角色**：引文乙与引文甲都以 MOP 为被检验对象；C910 `original` 与 C003 都引 MOP（JFE 104(2): 228–250，Crossref 10.1016/j.jfineco.2011.11.003，2026-12-02 10:15 UTC 核对）。MOP 原文的逐合约核对（含 Gold=COMEX、工作稿表 2/表 3 数值）在 `research/candidates/C003.toml` `search_log`（2026-10-29）已有登记，本页不重复。

## 6. 查证方式与时间（UTC，系统时钟）

| 时间（2026-12-02） | 动作 | 渠道/结果 |
| --- | --- | --- |
| 10:14 | 取系统时钟（UTC 基准） | 本地时区 UTC+8，`date -u` |
| 10:15 | Crossref DOI 直查与题名/作者检索（引文甲、引文乙、MOP 2012） | `api.crossref.org`；引文甲无命中；引文乙命中 10.1016/j.jfineco.2019.08.004 |
| 10:16 | OpenAlex DOI 记录与卷期过滤 | `api.openalex.org`；引文乙记录 W3122587675 确认；RAPS 卷期过滤 0 条 |
| 10:17 | 下载引文乙排印件 | `down.aefweb.net/WorkingPapers/w717.pdf`（19 页，出版版排印，止于 p. 792） |
| 10:18 | 抓取 OUP 期次页 | `academic.oup.com/raps/issue/10/1`；RAPS 10(1) 完整目录 5 篇 + 勘误，无引文甲 |
| 10:19 | 下载 Nagel (2012) NBER 工作稿（供机制证据页用） | `nber.org/system/files/working_papers/w17653/w17653.pdf` |
| 10:19–10:21 | 全网页面检索（ER24 路由证据、黄金单资产 TSM 复现）——记录见机制证据页 §3/§4 | 聚合检索；无正式学术证据论文命中 |
| 10:22 | 复核 Crossref：Nagel 2012（10.1093/rfs/hhs066，RFS 25(7): 2005–2039）、Hurst-Ooi-Pedersen 2017（10.3905/jpm.2017.44.1.015，JPM 44(1): 15–29）、McLean-Pontiff 2016（10.1111/jofi.12365，JF 71(1): 5–32） | `api.crossref.org` |

**顺带的书目不一致登记（原文不改，供勘误页汇总）**：`docs/research/b2-c910-declared-2026-12-01.md` §1.1 写 "McLean & Pontiff (2016, JF 64(5))"——Crossref 记录为 **JF 71(1): 5–32**（10.1111/jofi.12365）；`research/cards/H005.toml` 第 2 行头注写 "RFS 25(5)"——Crossref 记录 Nagel (2012) 为 **RFS 25(7): 2005–2039**（10.1093/rfs/hhs066，C910 第 28 行写法一致）。两处均属引文栏笔误级差异，按"勘误以独立事实页保留原件"处理。

## 7. 红线声明

本文件不含本机绝对路径、账号、服务器名、主机名或令牌；来源清单里的域名都是公开文献站点，是给出可定位出处所必需的。日期一律 UTC。制作过程未下载任何行情数据集（仅下载两篇论文排印件/工作稿用于文献核对）、未连接任何交易终端、未计算任何策略收益、未运行任何回测/预筛/闸门、未请求 G5、未打开行情/锁箱/留出段、未改动候选与卡及任何仓内既有文件。§2/§4 的"未能定位/未能核到"均如实标注，不以摘要或二手转述充当日核实文。

## 8. 勘误记录（2026-12-02 追加，T264；codex 裁决 `docs/reviews/2026-12-02-hline-check-codex-ruling.md`「三、C910/H014 引文甲」选 B）

§1–§7 保持 T254 交付时的原文不变（其中 §1 表的"仓内位置（行号）"与 §6 的核对记录指**勘误前原件**，对应 §8.2 的旧 SHA）；本节是 T264 勘误的落地记录。

### 8.1 处置（勘误提交 `b1f20d6`，分支 `t264-t263-citation-errata`）

- **C910**（`research/candidates/C910.toml`）：引文甲移出 `replications`（勘误后计数**复现 0**）；引文乙 Huang, D., Li, J., Wang, L. & Zhou, G. (2020), Time-series momentum: Is it there?, JFE 135(3): 774–794（DOI 10.1016/j.jfineco.2019.08.004）列入 `rebuttals`（**反驳 1**），写明其逐资产弱证据与 TSH 历史均值对照两个角色；`search_log` 补 2026-12-02 核对记录；`published_effect`/`expected_effect` 与 `[declared]` 注记改指乙。
- **定稿材料**（`docs/research/b2-c910-declared-2026-12-01.md`）：McLean–Pontiff 改 **JF 71(1), 5–32**；逐资产弱证据出处改指乙；并加勘误记录节声明——15 bp、24 笔/年、夏普 0.2 全部是本项目事前设计折算与设计常量，**不能归作乙测得的黄金 H1 数值**（乙的黄金行是月频期货横截面的逐资产统计量）；**ER24 相对无路由的增益仍无独立复现**（机制证据页 §3.4 的结论性措辞不变）。
- **H014-v1**（`research/cards/H014-v1.toml`）：仅 `phenomenon` 与 `graveyard_checked` 两字段改引乙的 TSH 对照动机，并标明 **24 个月完整月筛选、至少 18 月、方向冻结 6 个月、单一 XAUUSD、统一执行成本（0.01 手 + SL/TP + 点差口径）均属本项目定义**，不是乙的做法（其 TSH 为全历史累计均值、月度重估、单月持有、55 品种横截面）。卡号、版本（仍 v1）、槽位与操作规则一字未动——字段级 diff 共 2 处修改（`phenomenon`、`graveyard_checked` 各 1 行替换），其余字段逐字节未动。继续用 `H014-v1` 不另建 `-v2`（另建会改变映射与按完整卡号 `crc32` 计算的 G0 种子，裁决原文）。最终方法异同仍留独立 A1 列明（草案 §9-3）。
- **H005 历史头注（不改原件，以绑定 SHA 的勘误结案）**：`research/cards/H005.toml` 第 2 行头注 "Nagel (2012) Evaporating Liquidity, RFS 25(5)" 系笔误，正确书目为 **RFS 25(7), 2005–2039**（DOI 10.1093/rfs/hhs066；C910 原件第 28 行写法一致，§6 已核）。**原件不改**——H005 已有历史运行，`ensure_card_precedes_run`（`src/mt5quant/research/cards.py`）比较卡文件最后提交时间与该卡首次运行时间，改头注会使原版本的后续调用触发 `CardLateCommitError`。本更正绑定 H005 原件字节：`git show main:research/cards/H005.toml` 原始字节 SHA-256 = **`4bfbe71abe6eb0d54f77ddfe60953f1967fe9ecfd6055d5841a1c2d07fb0bb3b`**（2,250 B）——语义即"该 SHA 所指字节内的 25(5) 应读作 25(7), 2005–2039"。

### 8.2 新旧指纹对照表（裁决交付物；哈希均按 `git show <提交>:<路径>` 原始字节以标准库复算，三个旧值与裁决所记逐位相符）

| 对象 | 旧（勘误前——继续指向历史证据） | 新（勘误后——预筛/送审绑定对象） |
| --- | --- | --- |
| `research/candidates/C910.toml` | `bdec09267021d445cfe8d1553de060a6ca2a30b81121bca397c9cdb6a6a1cebd`（8,500 B；提交 `34928c6`，main） | `f2a832b0ae48d3f618068815a02a703cda4668e8e4fccb10fb28cf888c389344`（10,953 B；提交 `b1f20d6`，本分支） |
| `research/cards/H014-v1.toml` | `9c8010d34a2aa12e14c72f30f3add277cd33da75371f84626c34eab9a39c7d6c`（5,180 B；提交 `0d34335`，main） | `48159261cfbdbf6afb144e680ec756cfc5f9304ec87b98f6fee45f859937289e`（5,939 B；提交 `b1f20d6`，本分支） |
| `docs/research/b2/round1-a1-freeze-20261202.json` | `e2533b53e0db4bb6d6ed8d6b1ed66f58395076237130f93cf747dddbff2fd67a`（7,810 B；提交 `facf432`，分支 `t252-a1-package`） | `c3ef9e15bdf2fea1178860cbb9d1187d1f1d87f5ca649640b53c9437e4013c51`（9,818 B；提交 `dfd0a98`，本分支） |
| （同批连带）`docs/research/b2-c910-declared-2026-12-01.md` | `20d12da5f34e5afc6899b7c3b53d16c34f6bc1b145076f595a48ebbc57dfa996`（7,603 B；提交 `34928c6`） | `448d08f6fa7ed22f71f8d30a362ebd8dac9645e4d8a1488f12119d0e4d297e3e`（10,022 B；提交 `b1f20d6`） |

绑定与语义（裁决口径）：

1. **H-08 `candidate_sha256` 绑定新 C910 原件**（`f2a832b0…`）；**H014 由七卡冻结表绑定**（冻结 JSON `card_files_sha256` 的勘误后值 `48159261…`；JSON 的 `erratum_2026_12_02` 节同记）。
2. **旧 SHA 继续指向历史证据**：`bdec0926…`/`9c8010d3…`/`e2533b53…` 对应的字节是 T244/T252/T253 批次已评审、已被既有文档引用的历史记录，不删除、不改写；引用旧 SHA 的既有表述继续有效（指历史证据），但**不作为正式预筛（H-08）与第 8 步材料绑定的对象**。
3. **两处 A1 签认位留空**：冻结件 `countersign.a1_signoff` 仍为 `null`；送审包整体签认仍未发生（截至本勘误）。
4. 每次再勘误都产生新 SHA 并重走预筛绑定；本表为 2026-12-02 批次的快照。
