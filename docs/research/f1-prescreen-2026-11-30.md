# F1（跨资产趋势组合）预筛与送审包（2026-11-30）

> **送审材料——未审核。交 codex 裁决。本包不开轮、不请求 G5、不改门槛、不改代码。**
>
> - 任务：把 F1 方向做到"提交审核之前的全部准备"。分支 `f1-prescreen`（从 `main 9806f03` 建立）。
> - 配套文件：预注册草案 `docs/research/f1-prereg-draft-2026-11-30.md`；彩排报告（工具生成，未改动）`docs/research/rehearse-R4-20261130-103931.md`（失败的那一次）和 `docs/research/rehearse-R4-20261130-104021.md`（通过的那一次）。
> - 每条结论带一个标记：**已验证**（本次运行或实测得到，附原始输出）；**读码结论**（读仓库源码得出，给出文件与位置）；**推断**（由前两类推出，没有单独验证）；**待核实**（本次无法确认）。文档里转述的既有数字标"转录"。
> - 本包没有计算任何策略收益，没有下载，没有连接交易终端，没有任何计算用到锁箱段的数据（建快照时读主库 K 线只为按 `time < cutoff` 切开，见 §4.2、§10）。预筛的数字来自预筛工具自己的函数在 **cutoff（2025-10-24）之前**的数据上算出的品种性质（σ、事前成本、覆盖年数）。夏普锚全部是文献折算值。
> - **2026-11-30 修订（裁决二，问题 3 的第 21、28 项）**：更正两处——撤回"EURUSD 在公共窗里有六个月空洞"的断言（§3.2、§7 第 10 条、§9.4 第 21 项），澄清"三段样本"（§3.1、§9.6 第 28 项）。逐处标注"〔裁决二更正〕"，其余未改。依据 `docs/reviews/2026-11-30-f1-codex-ruling.md`。

## 1. 结论先行

1. **F1 停在"预筛之前"。** 候选没有登记，预筛没有做过，彩排没有做过，ρ 没有实测，§6.6 的两个对照没有写成规则，研究代码里没有时序动量策略类。蓝图 §5 的 G 行写的下一步是"按 D79、D107、D117：F3 → F1"的"预筛和开轮"；D117 把预筛提前到窗口未起算期间，开轮仍要 A1。**〔读码结论 + 转录〕**
2. **本次做了预筛（临时台账），结果是：charged 口径 fail，swap_free 口径 waiting_data。** F1 形状的草稿输入（四品种、D1、月度）经 `bt candidate check`：swap_free 口径事前成本倍数 10.18、单次检验力 7%（10.90 年）→ waiting_data；charged 口径成本倍数 0.29 → fail。工具按 `config/account-profile.toml` 以 swap_free 下结论。**〔已验证，§4.4〕**
3. **按 U5 的研究成本口径（charged），F1 的月度设计和周度设计在预筛的成本条件上都被否决。** 实测的隔夜费一项每月 15–75 个基点：按波动折算毛收益时，是 XAUUSD、EURUSD、USTEC 三条腿折算后每笔毛收益的 1.5–2.7 倍，四条腿的隐含夏普有三条为负；八条腿（两种设计 × 四个品种）的成本倍数全部小于 3。只有 swap_free 口径下成本才过。哪个口径管 F1，需要裁定。**〔已验证的输入 + 算术，§4.5、§5.3〕**
4. **实测输入下的检验力比 F1 功效测算的主锚行低 5–13 个百分点。** 覆盖年数与文献表一致（公共窗 10.90 年）；但月度设计的单腿隐含夏普实测是 0.157–0.163，对应 F1 报告的下界锚 0.17，而不是主锚 0.25 或乐观锚 0.29。组合要过 50%，平均两两相关要不高于 0.05–0.09。**〔算术，§5〕**
5. **ρ 仍然没有实测，本次也不该由我测。** D60 方案规定了规程（预注册文件先提交、T_design 定版、脚本带断言、另立任务独立审核）；D90 把"扩展与实测"放在 A5 之后，D117 只提前了下载和资格核验。**〔转录，§5.4〕**
6. **预筛工具自己不排除锁箱；排除靠的是只读 cutoff 之前的研究库。** 指向主库（须显式 `--main-store`）时，覆盖年数、σ、参考价都会读到锁箱段。本次用本工作树里一份裁到 cutoff 的最小快照跑，通过了导出脚本自带的自检，另加了一条独立断言。**〔读码结论 + 已验证，§4.1、§4.2〕**
7. **主库的点差缓存已过期，全量导出研究库现在会被拒绝。** `costs/spread_model.json` 建于 2026-10-28，四个品种的 tick 水位都对不上（tick 刷新到 2026-11-08）。**〔已验证，§3.4〕**
8. **D67 彩排：用命令行缺省的沙盒根目录时失败，换成绝对路径后端到端通过（22.3 秒）。** 失败是彩排工具的缺陷：`bt round rehearse` 的子进程以沙盒为工作目录，参数里的沙盒路径却是相对路径。测试全部传绝对路径，所以没有暴露。通过的那一次只覆盖了 bar 级轮次的通用命令链（买入持有策略 + 安慰剂数据），**不覆盖 F1 特有的任何东西**。**〔已验证，§6〕**
9. **现有研究代码跑不了 F1。** 没有 TSMOM 策略类；`bt gate` 只在卡的第一个品种上出主检验；预筛工具不算组合夏普；"历史均值基准"和"always-long 对照"没有实现；卡的 `evaluation_mode` 只接受 `standard` 和 `probability`（蓝图附录 A 写的 `pooled`、`event` 装载器不认）。开轮之前需要新代码、测试、独立评审，以及针对真实命令的彩排。**〔读码结论，§4.6〕**
10. **C003 的预筛在快照上复现了 2026-10-29 的留痕**：311 个叶子值里只有 5 个不同（时间戳、新增的 `candidate_sha256`、成本版本串、charged 口径的倍数与检验力因规格快照更新而略有变化）。这同时说明快照与当时的正式研究库在 C003 的输入上一致。**〔已验证，§4.3〕**

## 2. F1 停在哪一步、做了哪一步

### 2.1 依据（原文）

| 出处 | 原文 | 对 F1 的含义 |
| --- | --- | --- |
| 蓝图 D79 | "下一个研究候选从每年独立观测多的组合类设计里选（例如多品种日频跨资产趋势），先做 T154、T155；单一事件类候选暂停" | F1 是 D79 点名的方向 |
| 蓝图 D90 | "接受 T154、T155 与 F1 结论（D76 下无候选；F1 在 ρ ≥ 0.3 时不可达）" | 现状：没有候选满足 D76 |
| 蓝图 D107 | "A5 之后扩充数据，按 F3 → F1 预筛和开轮" | 顺序 F3 → F1 |
| 蓝图 D117 | "窗口未起算期间，允许……资格核验——不连交易终端，磁盘余量不低于 40 GB，不算收益，不开轮。……新品种的资格结论、预筛、彩排、开轮照旧要独立审核（D60、D67）" | 预筛可以现在做；要独立审核 |
| 蓝图 §2"研究" | "没有已批准、已开启的轮次时，不跑任何研究 screen 或 gate，不开新卡；未经彩排不开新轮次"；"候选机制在真实事件时间上的统计量只能在已开启的轮次内计算" | 本次不跑 screen/gate，不算策略收益 |
| 蓝图 §6.6 | "趋势类……只有在补上'历史均值基准'对照（Huang 等 2020）并通过多品种合并的检验力测算后，才考虑登记" | 两个前置：对照、合并检验力 |
| 蓝图 D67 | "开轮前彩排：同一条命令在安慰剂输入上端到端跑通（含诊断与临时台账写入），记录耗时；彩排报告是 A1 材料" | 彩排是送审材料 |
| F1 报告 §1、§10 | "ρ 是本测算的假设参数，不是实测——下一步只能靠 D60 品种池扩展任务用真实数据……实测"；"ρ 与锚的实测替换（T84 口径、D60 任务）是下一前置" | 测算里没有实测值 |
| F1 报告开头 | "'历史均值基准 + always-long 对照'是轮次内设计项（C003 登记的 mechanism (a)/(b)），不在离线公式测算范围内" | 两个对照没有写成规则 |
| T155 §4 | "F1 的下一步是离线补 §6.6 前置（多品种合并检验力的正式测算，用真实 σ 与成本模型按 T84 口径——仍是离线计算）" | §5 用实测 σ 与成本做了这一步 |
| 分诊 §1 | C003：单品种检验力 16% < 50%；"蓝图 §6.6 前置……未完成前不得开卡"。C004：24% < 50% | 两条单腿都是 waiting_data |
| STATUS"研究" | H 线无开着的轮次；F3 草案等外部审核；四个新币对数据未到位 | F1 的扩展品种不在范围 |

### 2.2 判断

F1 的位置：**预筛之前**。已有的是三份纸面材料（分诊、可行性清单、功效测算），全部只用文献折算值。缺的是：候选登记、用真实数据的预筛、ρ 的实测、两个对照的规则、策略与评估代码、彩排、预注册、A1。

用户 2026-11-30 指示研究线与执行链并行，审核由 codex 承担。据此，本次做的是"提交审核之前的准备"里**不需要先裁定就能做**的部分：

| 步骤 | 做了什么 | 没做什么、为什么 |
| --- | --- | --- |
| 数据资格盘点 | 四个品种的覆盖、资格记录、成本输入（§3） | 没有下载，没有碰主工作区 `data` 之外的目录 |
| 预筛 | `bt candidate check` 跑 C003 和一份 F1 形状的草稿输入，台账写在本工作树的临时台账（§4） | 没有写正式台账（不在我的写权限内）；没有登记候选（登记要审核方定编号与声明值） |
| 合并检验力的实测版 | 用预筛查出的 σ、成本、覆盖重算 F1 报告的表（§5） | 没有测 ρ（§5.4） |
| 彩排 | `bt round rehearse` 两次（§6） | F1 真实命令的彩排做不了（代码不存在） |
| 预注册草案 | `f1-prereg-draft-2026-11-30.md` | 没有写 `approved_by`，没有建轮次文件 |

## 3. 四个品种的数据覆盖与资格

### 3.1 主库（`data/`，含锁箱段；本次只读了元数据文件，没有载入任何数据行）

锁箱定义：`data/lockbox.json` 是 version 2，只有一个 `global_cutoff = 2025-10-24T00:00:00`。**待核实**：任务书说它定义"三段样本"，文件里只有这一个全局 cutoff，没有别的分段。〔裁决二更正，问题 3 第 28 项〕**只有一个全局锁箱**（`lockbox.json` v2 的 `global_cutoff`）。"三段"指 D60 的"设计期、检验期、锁箱"，或 P 线 D50 的"发现段、验证段、锁箱"；前两段都在开放侧（`time < cutoff`）。D60 对设计期的三等分只用于相关稳定性；D16 的 3 是使用次数。原任务书究竟意指哪一种，材料无法定源。

| 品种 / 周期 | 主库 `meta.json` 的首尾（含锁箱段） | 行数 | 说明 |
| --- | --- | --- | --- |
| XAUUSD D1 / H1 | 2014-01-14 → 2026-11-06 | 3,946 / 58,285 | |
| EURUSD D1 / H1 | 2021-05-17 → 2026-11-06 | 1,690 / 33,663 | `meta.json` 里没有 `known_gaps` 键。缺口报告说 EURUSD 2021-05-17 → 06-14 的 27 天服务器端缺口已登记 40 处；登记在哪里本次没有核对（**待核实**） |
| USTEC D1 / H1 | 2021-07-02 → 2026-11-06 | 1,667 / 31,018 | |
| BTCUSD D1 / H1 | 2021-06-17 → 2026-11-06（H1 到 11-07） | 1,967 / 47,129 | |

主库的外部序列也越过 cutoff：FRED 到 2026-10-26，CDD 到 2026-10-27，HistData 到 2025-12-31。**主库的任何序列都不能直接喂给预筛。**

### 3.2 cutoff 之前的覆盖（实测：预筛工具的 `coverage_segments`）

| 品种 / D1 | MT5 段（裁到 cutoff） | 外部段 | 合并覆盖（年） |
| --- | --- | --- | --- |
| XAUUSD | 2014-01-14 → 2025-10-23，3,622 根，11.77 年 | HistData 2009-05-01 → 2021-12-31，3,657 根；2009–2012 是按月回收段，切成 10 段、9 处超过 30 天的空洞 | **15.61** |
| EURUSD | 2021-05-17 → 2025-10-23，1,365 根，4.44 年 | HistData 2007-01-02 → 2025-10-23，5,636 根；被月级闸门丢弃的月份切成 5 段（2019-10、2023-02 → 07、2023-10、2024-10）。〔裁决二更正，问题 3 第 21 项〕2023-02 至 07 是 **HistData** 丢弃的月份；正式合并器只取 MT5 首根之前的外部段，EURUSD 的 MT5 段自 2021-05 起——**合并后**的序列里没有这六个月的空洞。另有券商端缺口 2021-05 至 06（§3.1、§3.3） | **18.72** |
| USTEC | 2021-07-02 → 2025-10-23，1,342 根，4.31 年 | FRED 1986-01-02 → 2025-10-23，10,033 根（包住 MT5 段） | **39.81** |
| BTCUSD | 2021-06-17 → 2025-10-23，1,588 根，4.35 年 | CDD 2014-11-28 → 2025-10-23，3,983 根（包住 MT5 段） | **10.90** |

四品种公共窗：2014-11-28 → 2025-10-23，**10.90 年**（BTCUSD 绑定）。H1 口径的 XAUUSD 是 15.63 年（C003 留痕同值）。

对照文献表：F1 报告与 T155 的 M=4 窗口 10.90 年、EURUSD 18.72 年、USTEC 39.81 年，与实测一致到小数点后两位；XAUUSD 的 15.63 年是 H1 口径，D1 口径是 15.61 年。外部段的根数与 ext §7.5、§9.4 记录的导出数（10,033 / 3,983 / 5,636 / 3,657 / 112,318 / 70,620）逐一相同。

### 3.3 资格核验记录（转录）

| 品种 | 记录 | 状态 |
| --- | --- | --- |
| USTEC（FRED） | ext §7.4、§7.5：第十二轮批准（D36）；指数官方收盘价，只有收盘；交易日历日期贴 UTC 00:00 标签 | 已核验，仅日线及以上有效 |
| BTCUSD（CDD/Bitstamp） | ext §7.5：第十二轮批准（D36） | 已核验，仅日线及以上有效 |
| EURUSD、XAUUSD（HistData） | ext §8、§9：第十三轮 §5 有条件批准；逐年口径闸门 + 定盘锚点闸；EURUSD 2003–2006 排除、2007 年起入库；XAUUSD 2005–2008 站点上已不可得；与 MT5 重叠期一致性（ext §8.4：H1 收益相关 0.998 / 0.995，D1 0.999 / 0.999） | 已核验 |
| MT5 段（四品种） | 缺口报告：普查后发现的长缺口只有 EURUSD 2021-05-17 → 06-14 一处，券商服务器端即无该段 | 已核验 |

三点局限（转录自 ext 报告）：

1. HistData 与 MT5 的重叠期只覆盖 2020–2022，只能直接核对 v3 年份；2013–2018 的对齐依据是口径检测、定盘锚点和夏令时边界测试，没有独立第二源交叉验证（ext §8.4）。
2. HistData 只有买价，早年点差用情景倍数。
3. **待核实**：ext §9.5 的覆盖表和一致性核对以"H1"列出 EURUSD、XAUUSD；D1 序列由 M1 重采样（"同主库算法"）。针对 D1 的显式资格结论是否存在，本次没有找到独立的记录。

### 3.4 成本输入

| 输入 | 主库里的文件 | 状态 |
| --- | --- | --- |
| 点差模型缓存 | `costs/spread_model.json`：version 2，相对口径，`bar_open_m1` 采样，`model_sha256 = abed3b8f…`，建于 2026-10-28T21:02 UTC | **已过期**：缓存里四个品种的 tick 水位与当前 tick 库对不上（例：BTCUSD 缓存 30,259,752 行，当前 31,622,404 行；其余三个品种同样不一致）。导出脚本的 `verify_cost_cache` 会因此拒绝导出 |
| 实测成本 | `costs/calibrated.json`：`account_kind = demo`，生成于 2026-11-02；四个品种的来回佣金实测 0；隔夜费实测 0（免隔夜费的模拟盘），工具不采用 | 齐全；工具按规则只采用佣金 |
| 合约规格与隔夜费 | `specs/latest.json`：采集于 2026-11-07T16:05 UTC；四个品种齐全 | 齐全。多头隔夜费为负、空头为 0：XAUUSD −49.34、EURUSD −5.60、USTEC −6.19、BTCUSD −17.32（每手每夜，账户货币）；三倍日：XAUUSD、EURUSD 周三，USTEC、BTCUSD 周五 |
| 账户画像 | `config/account-profile.toml`：四个品种 `swap_free`，用户 2026-10-29 确认 | 与 U5（研究口径保持 charged）不一致，见 §9 第 6 项 |
| 点差 p90（相对，纽约 19 时） | BTCUSD 1.80 bp；EURUSD 0.53；USTEC 0.68；XAUUSD 0.52 | 来自缓存；纽约 17 时 USTEC、XAUUSD 缺统计（禁入） |

### 3.5 发现

- **已验证**：主库的点差缓存过期（见上表）。现有正式研究库是 2026-10-29 导出的（ext §9.5），用的是同一份缓存；本次的快照也用这份缓存，所以成本身份与 C003 留痕相同（`abed3b8f`）。重建成本模型会改变所有候选的成本版本串。
- **读码结论**：正式研究库 `data_research/` 是主工作区里 `data/` 的兄弟目录，不在本次的读权限内，**没有核对**它与本次快照是否一致。间接证据是 C003 的复现逐位一致（§4.3）。

## 4. 预筛

### 4.1 锁箱排除是怎么确认的（读码结论 + 已验证）

预筛入口 `bt candidate check`（`scripts/bt.py` 的 `cmd_candidate_check`）读数有三处，都直接调用 `mt5data.store.load_bars`：

- `candidates.coverage_segments`：读 `bars/<品种>/<周期>/meta.json` 的首尾和 parquet 的时间列；
- `candidates.unconditional_volatility`：算 σ；
- `bt._reference_price`、`bt._swap_ref_prices`：取最后一根收盘价。

`load_bars` 的实现是 `pd.read_parquet(p)`，没有任何 cutoff 过滤。**所以工具自己不排除锁箱。** 工具的设计是缺省只读研究库 `data_research`（导出时物理裁到 cutoff），读主库必须显式 `--main-store`（`_resolve_store` 的守卫）。如果把它指向主库 `data/`，覆盖年数、σ、参考价都会用到锁箱段。

结论：只要数据根是一份只含 cutoff 之前行的快照，预筛就不碰锁箱。本次这样做了，并做了两道机器检查（§4.2）。

### 4.2 快照怎么来的

本工作树里没有 `data/`、`data_research/`。全量导出（`scripts/export_research_store.py --include-ext`）会因为点差缓存过期而被拒（§3.4），而且要读写约 1.1 GB 的全部 84 个序列，与"只用日线、不加负载"的要求不符。所以用项目自己的函数在本工作树里建了一份**最小快照** `data/f1-rs/`（12 MB，`data/` 在 `.gitignore` 里）：

- K 线：四品种的 D1、H1，`load_bars` 读主库 → `df[df["time"] < cutoff]` → `mt5data.store.save_bars` 写快照（不带 `server`、`login`），meta 追加 `source_cutoff`、`data_sha256`、`exported_at_utc`——与导出脚本 `_export_snapshot` 同样的几行；
- 外部序列：把 D1、H1 的六个序列目录复制到一个临时视图，调用导出脚本自己的 `export_ext_series`（裁到 cutoff、manifest 追加 `research_cutoff`）；
- `costs/spread_model.json`、`costs/calibrated.json`、`specs/latest.json`：字节复制。

**没有做的**：导出脚本的点差缓存新鲜度闸门（`verify_cost_cache`）——它必然拒绝，本次有意绕开并把缓存原样复制。这不影响锁箱纪律，但意味着这份快照不满足"正式研究库"的新鲜度要求。脚本的完整文本在附录 C。

两道检查（已验证）：

```
$ python scripts/export_research_store.py --data-root <主工作区>/data --dest data/f1-rs --verify-only
✓ 研究库自检通过：所有序列 last_time < cutoff
exit=0
```

外加一条独立断言：快照里每个 parquet 的 `max(time) < 2025-10-24`，通过；全库最大时刻是 2025-10-23 23:00。源（主库）没有任何写入。

### 4.3 运行 1：C003 原样

命令（在 `<本工作树>` 下；`PY` 是主工作区的解释器，环境变量 `PYTHONUTF8=1`、`PYTHONDONTWRITEBYTECODE=1`）：

```
$ PY scripts/bt.py candidate check C003 --candidates-dir data/f1-scratch/candidates --data-root data/f1-rs --ledger data/f1-scratch/ledger.sqlite
⚠ 缓存无止损越幅表（no-table）：stop 出场不加越幅（A-1.5 行为）——重建加 --overshoot（scripts/build_cost_model.py）
✓ 成本：研究库缓存命中（导出时已对照主库 tick 水位）（rel@NY/bar_open_m1#abed3b8f p90×成交价）；comm0-calibrated；swap-snapshot[95fd080a]-demo-measured-not-adopted-relref[c999a9a6]；缺统计 1 个纽约小时（forbid 禁入）
⏳ 候选 C003 预筛结论：waiting_data
  事前成本倍数 30.61（门槛 ≥3）
  单次检验力 16%（门槛 ≥50%，研究段 15.63 年）
  双口径（T83）：charged 倍数 0.60/检验力 2%；swap_free 倍数 30.61/检验力 16%；决定按 swap_free（account-profile）
  - 检验力 16% < 50%（15.63 年、折算夏普 0.17）→ 待数据（铁律 18：检验力不足不开卡，延长研究段（T67）后重检）
  - 机制空缺：trend 是组合里还没有的类别（蓝图 §6.2 条件 5）
预筛结果：data\f1-scratch\candidates\C003.precheck.json；台账 data\f1-scratch\ledger.sqlite（candidate_checks 哈希链）
exit=2    （3.2 秒）
```

- `data/f1-scratch/candidates/` 是 `research/candidates/*.toml` 的副本（21 个文件，字节相同；C003.toml 的 sha256 是 `ede1fd2c…`），所以工具把结果写到临时目录，**仓库里的 `research/candidates/C003.precheck.json` 没有被改动**。
- 第二行"研究库缓存命中（导出时已对照主库 tick 水位）"是工具的固定提示，对这份快照不成立（§4.2）。
- 与 2026-10-29 留痕逐叶比对：311 个叶子值里 5 个不同——`checked_at_utc`；`candidate_sha256`（留痕没有这个字段，H-08 之后新增）；`cost_model_version`（`comm0-cli` → `comm0-calibrated`，`swap-snapshot[2152cda6]` → `swap-snapshot[95fd080a]-demo-measured-not-adopted`）；`swap_basis.charged.multiple` 0.60468 → 0.60060；`swap_basis.charged.power` 0.01628 → 0.01594。其余（15.63 年、全部覆盖分段、σ = 0.039831、隐含夏普 0.185、检验力 16.4%、swap_free 倍数 30.61、参考价 4121.799）逐位相同。

### 4.4 运行 2：F1 形状的草稿输入

草稿输入 `C006.toml`（全文见附录 A）：**不是候选登记**。`[literature]` 逐字转录 C003（没有做新的文献检索），`[declared]` 沿用 C003 的登记值（每年 12 次、每笔毛收益 0.0022、30 个计费夜、预期夏普 0.17），新取的只有：四个品种、`holding = "D1"`、`window_bars = 22`（一个月 ≈ 22 根 D1）、入出场纽约 19 时。

```
$ PY scripts/bt.py candidate check C006 --candidates-dir data/f1-scratch/candidates --data-root data/f1-rs --ledger data/f1-scratch/ledger.sqlite
⚠ 缓存无止损越幅表（no-table）：stop 出场不加越幅（A-1.5 行为）——重建加 --overshoot（scripts/build_cost_model.py）   （共打印 4 次，每个品种一次）
✓ 成本：研究库缓存命中（…）（rel@NY/bar_open_m1#abed3b8f p90×成交价）；comm0-calibrated；swap-snapshot[95fd080a]-demo-measured-not-adopted-relref[c999a9a6]；缺统计 1 个纽约小时（forbid 禁入）
✓ 成本：…swap-snapshot[5b169017]-demo-measured-not-adopted-relref[1b22b468]
✓ 成本：…swap-snapshot[ca6e9791]-demo-measured-not-adopted-relref[257d0355]；缺统计 1 个纽约小时（forbid 禁入）
✓ 成本：…swap-snapshot[37af5156]-demo-measured-not-adopted-relref[7e4a84bc]
⏳ 候选 C006 预筛结论：waiting_data
  事前成本倍数 10.18（门槛 ≥3）
  单次检验力 7%（门槛 ≥50%，研究段 10.90 年）
  双口径（T83）：charged 倍数 0.29/检验力 0%；swap_free 倍数 10.18/检验力 7%；决定按 swap_free（account-profile）
  - 检验力 7% < 50%（10.90 年、隐含夏普 0.05 < 声明 0.17——按较小者计，T80/G2：毛收益−成本按品种波动 σ 折算到不了声明的夏普）→ 待数据（铁律 18：检验力不足不开卡）
  - 机制空缺：trend 是组合里还没有的类别（蓝图 §6.2 条件 5）
预筛结果：data\f1-scratch\candidates\C006.precheck.json；台账 data\f1-scratch\ledger.sqlite（candidate_checks 哈希链）
exit=2    （3.1 秒）
```

（上面五行"成本"是原样的节录，省略号处与运行 1 相同。）

工具查出的逐品种数值（`C006.precheck.json`，swap_free 口径记录；charged 一列是用工具自己的 `_ex_ante_cost_per_symbol` 补算的）：

| 品种 | 参考价（2025-10-23 收盘） | 合约大小 | σ（22 根 D1） | 来回点差 | 来回滑点 | 来回成本 swap_free | 隔夜费（30 夜） | 来回成本 charged | 成本倍数 swap_free / charged | 隐含夏普（共用毛收益 0.0022） |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| XAUUSD | 4121.799 | 100 | 3.830% | 0.518 bp | 0.104 bp | 0.622 bp | 35.91 bp | 36.53 bp | 35.36 / 0.602 | 0.193 |
| EURUSD | 1.162 | 100,000 | 1.959% | 0.529 bp | 0.106 bp | 0.635 bp | 14.46 bp | 15.10 bp | 34.65 / 1.457 | 0.378 |
| USTEC | 25171.460 | 1 | 5.599% | 0.677 bp | 0.135 bp | 0.813 bp | 73.81 bp | 74.62 bp | 27.07 / 0.295 | 0.131 |
| BTCUSD | 110102.120 | 1 | 13.827% | 1.802 bp | 0.360 bp | 2.162 bp | 47.20 bp | 49.36 bp | 10.18 / 0.446 | 0.050 |

其它实测值：覆盖年数 XAUUSD/D1 15.611、EURUSD/D1 18.719、USTEC/D1 39.806、BTCUSD/D1 10.902（工具取最小值 10.902）；10.90 年下 80% 检验力的最小可检测夏普 0.890。

σ 的其它窗长（同一函数，品种性质）：7 根 D1 是 2.18% / 1.14% / 3.23% / 7.52%（BTCUSD 的 7.52% 与 C004 留痕相同）；30 根 D1 是 4.39% / 2.31% / 6.55% / 16.48%。

### 4.5 解读

1. **工具的结论是 waiting_data，但只在 swap_free 口径下成立。** 工具按 `account-profile.toml` 的状态取口径，四个品种都是 `swap_free`，于是取 swap_free 那一组数下结论。同一份输入在 charged 口径下成本倍数是 0.29（USTEC 最紧），结论是 **fail**（`swap_basis.charged.decision = "fail"`）。
2. **charged 口径下，隔夜费一项就超过了全部折算毛收益。** 每笔毛收益 0.0022 = 22 bp；charged 来回成本是 15–75 bp。这不是参数问题，是月度持仓加上这几个品种的隔夜费率的结构性结果。
3. **swap_free 口径下，检验力的瓶颈是"共用一个毛收益 + 取最弱腿"。** 0.0022 对 XAUUSD 是月波动的 5.7%，对 BTCUSD 只有 1.6%，于是 BTCUSD 的隐含夏普被压到 0.05，整份登记按它算出 7%。这是工具口径的产物，不是设计意图（MOP 的设计是按波动定仓，各腿的波动归一夏普相同）。按波动折算毛收益之后，四条腿的隐含夏普都在 0.16 附近（§5.2）。
4. **两种口径、两种算法，F1 都不过预筛。** swap_free：成本过，检验力 7%（工具口径）或 8–18%（组合口径，取决于 ρ 和 N），不到 50%。charged：成本不过。

### 4.6 工具与代码的局限（读码结论）

| # | 事实 | 位置 | 后果 |
| --- | --- | --- | --- |
| 1 | 预筛的检验力是"最弱品种 × 最短覆盖"：隐含夏普取各品种最小值，年数取各品种最小值，按单次检验算 | `src/mt5quant/research/candidates.py` 的 `precheck` | 不算组合夏普；多品种候选在工具里没有入口（F3 草案 §6.5 第 1 条的同一发现） |
| 2 | 登记表只有一个 `gross_return_per_event`，所有品种共用 | 蓝图附录 C；`candidates._validate_declared` | 跨资产（波动相差一个量级）不适用 |
| 3 | σ 只从 `bars/` 算，不含外部段 | `candidates.unconditional_volatility` 调 `load_bars` | EURUSD、USTEC、BTCUSD 的 σ 只反映 2021–2025 |
| 4 | 预筛不计三倍日的隔夜费 | `candidates._ex_ante_cost_per_symbol`：夜数 × 较不利的每夜费率 | 30 夜的声明是否已含三倍日，由登记人自己把握 |
| 5 | 没有 TSMOM 策略类 | `src/mt5quant/strategies/library/`（唐奇安突破、开盘区间突破、均值回归、波动定仓多头、月末对冲、FOMC、买入持有） | 卡的 `strategy` 字段无从填 |
| 6 | `bt gate` 只在卡的第一个品种上出主检验；`bt screen` 逐品种各跑一次 | `scripts/bt.py` 模块说明"gate：在卡的主品种上跑"；`symbol = card.symbols[0]` | 没有组合级评估 |
| 7 | 事件模式有多品种合并（`aggregate_daily`：同日等权聚合） | `src/mt5quant/validation/events.py` | 事件种类只有 `month_end`、`london_fix`、`fomc_calendar`，没有月度时序动量；事件模式卡不得申请 G5（D65） |
| 8 | 卡的 `evaluation_mode` 只接受 `standard`、`probability` | `src/mt5quant/research/cards.py` 的 `_EVALUATION_MODES` | 蓝图附录 A 模板里的 `event`、`pooled` 与装载器不一致（事件模式由轮次的 `[evaluation]` 决定） |
| 9 | "历史均值基准对照"和"always-long 对照"没有任何实现；冻结关卡里"买入持有超额"一项只对纯多头策略生效 | `config/gates.toml` 的 `buyhold_excess_veto`；C003 的 `mechanism` (a)/(b) | 两个 §6.6 前置要新写 |
| 10 | G3 的 walk-forward 窗口对 H1 及以上是训练 24 个月、测试 6 个月 | `config/gates.toml` 的 `[g3]`；`validation/walkforward.py` | D1 卡的样本外从样本起点 24 个月之后才开始（**待核实**：D1 是否确实套用"hourly"一档） |

## 5. 与 F1 功效测算的对照

方法：把 F1 报告（`f1-power-analysis-2026-11-13.md`）的表用同一套函数（`scripts/research/f1_power.py`、`mt5quant.research.power`）重算，只把输入换成 §4.4 的实测值。ρ 仍是假设参数。脚本全文在附录 D，只读两个 JSON 文件，不读价格数据。

### 5.1 输入的对照

| 输入 | F1 报告（文献表） | 本次实测 | 差多少 |
| --- | --- | --- | --- |
| 公共窗 T | 10.90 年（BTCUSD 绑定） | 10.902 年 | 一致 |
| XAUUSD 覆盖 | 15.63 年 | 15.611 年（D1）；15.63 年（H1） | 一致（口径差 0.02 年） |
| EURUSD 覆盖 | 18.72 年 | 18.719 年 | 一致 |
| USTEC 覆盖 | 39.81 年 | 39.806 年 | 一致 |
| XAUUSD 的月波动 | σ₁月 ≈ 4.5%（C003 登记时的外部常识口径）；σ(500×H1) = 3.98%（留痕） | σ(22×D1) = 3.83%；σ(30×D1) = 4.39% | 22 根比外部口径低 15%；30 根低 2% |
| EURUSD、USTEC、BTCUSD 的月波动 | 没有登记值 | 1.96%、5.60%、13.83% | 新增 |
| 月度设计的单腿夏普锚 | 0.17（C003）/ 0.25（T155 均值）/ 0.29（C004） | 隐含 0.157–0.163（swap_free）；−0.294 → +0.044（charged） | 与 0.17 相差不到 8%；0.25、0.29 分别是实测值的 1.5–1.6 倍、1.8–1.9 倍 |
| 来回成本 | C003：swap_free 0.72 bp，charged 36.6 bp | XAUUSD 0.62 / 36.5 bp；EURUSD 0.64 / 15.1；USTEC 0.81 / 74.6；BTCUSD 2.16 / 49.4 | XAUUSD 一致（入场上小时不同：17 时 → 19 时）；其余新增 |
| ρ | 0.3 / 0.5 / 0.7 三档假设 | 没有实测 | 不变 |

### 5.2 组合的检验力（M = 4，T = 10.90 年；每格是 N=1 / N=2 / N=3）

| 单腿夏普 SR_a | 来源 | ρ = 0.3 | ρ = 0.5 | ρ = 0.7 |
| --- | --- | --- | --- | --- |
| 0.25 | F1 报告主锚 | 31.4% / 21.2% / 16.7% | 26.6% / 17.3% / 13.4% | 23.4% / 14.9% / 11.3% |
| 0.29 | F1 报告乐观锚 | 37.7% / 26.5% / 21.3% | 31.8% / 21.5% / 17.0% | 27.9% / 18.4% / 14.3% |
| 0.17 | F1 报告下界锚（C003 声明） | 20.0% / 12.3% / 9.2% | 17.3% / 10.4% / 7.7% | 15.5% / 9.2% / 6.7% |
| **0.157** | **实测隐含，月度设计，最弱腿（EURUSD）** | **18.3% / 11.2% / 8.3%** | **15.9% / 9.5% / 6.9%** | **14.4% / 8.4% / 6.1%** |
| 0.128 | 实测隐含，周度设计，最弱腿 | 15.0% / 8.8% / 6.4% | 13.2% / 7.6% / 5.5% | 12.1% / 6.9% / 4.9% |

（前三行是用同一套函数对 F1 报告 M=4 行的复现，数字与报告一致。）

- 实测行比主锚行低 5–13 个百分点（N=1、ρ=0.3 处差得最多），比下界锚行低约 1 个百分点。结论与 F1 报告相同：**全部不到 50%**。
- 扣除 12 个月回看和 24 个月训练窗（T ≈ 7.9 年）后，实测行是 15.6% / 9.2% / 6.7%（ρ = 0.3）。

### 5.3 单腿的隐含夏普（算术；毛收益按各品种自己的 σ 折算：0.4 × σ ÷ √n × 0.42）

| 设计 / 口径 | XAUUSD | EURUSD | USTEC | BTCUSD |
| --- | --- | --- | --- | --- |
| 月度，swap_free | 0.162 | 0.157 | 0.163 | 0.163 |
| 月度，charged | −0.162 | −0.099 | −0.294 | 0.044 |
| 周度，swap_free | 0.147 | 0.128 | 0.150 | 0.147 |

对应的成本倍数（毛收益 ÷ 来回成本）：月度 swap_free 29.9 / 15.0 / 33.4 / 31.0；月度 charged 0.51 / 0.63 / 0.36 / 1.36；周度 charged 0.56 / 0.66 / 0.42 / 1.33。**charged 口径下没有一个到 3。**

### 5.4 临界相关 ρ\*（M → ∞ 也刚过 50% 的平均两两相关上限）

| SR_a | T | N=1 | N=2 | N=3 | 出处 |
| --- | --- | --- | --- | --- | --- |
| 0.25 | 10.90 | 0.221 | 0.146 | 0.119 | F1 报告主锚在 10.9 年一端 |
| 0.17 | 10.90 | 0.102 | 0.068 | 0.055 | F1 报告下界锚 |
| **0.157** | 10.90 | **0.087** | **0.058** | **0.047** | 实测隐含 |
| 0.157 | 7.90 | 0.060 | 0.038 | 0.031 | 再扣回看期与训练窗 |

读法：F1 报告的结论是"过 50% 的唯一路径是 ρ 显著低于 0.3"；换成实测锚之后更严：**ρ 要低于 0.05–0.09**。D60 方案"过闸"一档的门槛是 0.12，也在它之上。ρ 仍然没有实测：

- D60 方案 §4、§5.1 的规程：`research/pool/D60.toml`（含 T_design 定版值）提交且工作区干净之后才能开始任何相关计算；ρ 用原始资产 D1 对数收益；脚本对输入做 ≤ T_design 的硬断言；另立任务、独立审核；彩排先行。
- 时点：D90 把"扩展与实测"放在 A5 之后；D117 只把下载和资格核验提前。
- 设计期/检验期：按含 BTC 的公共窗代入 D60 方案的公式，T_design ≈ 2022-02-28，检验期只剩约 3.6 年，任何锚都到不了 50%。

以上三条怎么适用于"现有四品种、不扩池"的 F1，需要裁定（§9 第 11、12 项）。

## 6. 彩排（D67）

工具：`bt round rehearse R#`（T153）。它在沙盒里自建迷你 git 仓库、安慰剂数据根和影子台账，用子进程跑真实的 `scripts/bt.py`：`round open → screen → gate → ledger verify`，逐阶段计时。安慰剂是 800 根 XAUUSD/D1 零漂移随机游走。

彩排需要一份能被 `rounds.load_round` 装载的轮次文件，而装载器要求 `approved_by` 非空。本次的夹具 `R4.toml`（全文见附录 B）只放在本工作树的 `data/`（不入库），不进 `research/rounds/`；`approved_by` 写的是"REHEARSAL FIXTURE ONLY - NOT AN APPROVAL"，候选号 `C006`、轮次号 `R4` 都是占位。评估方式按 F1 的形状写成 bar 级（`mode = "standard"`、`primary = "dsr_v0"`）——仓库里的 R1、R2、R3 都是事件模式，bar 级轮次的命令链还没有被任何轮次走过。

### 6.1 第一次：缺省调用，失败（已验证）

```
$ PY scripts/bt.py round rehearse R4 --rounds-dir data/f1-rehearsal/rounds --formal-ledger data/f1-rehearsal/NO-FORMAL-LEDGER-IN-THIS-WORKTREE.sqlite --report-dir docs/research
— round_open：rc=1，耗时 2.692s
— 正式台账无污染断言：一致（…只读快照前后对比）；影子台账 data\rehearse\R4-20261130T103931Z\ledger.sqlite
— 沙盒保留：data\rehearse\R4-20261130T103931Z（事后删除该目录即清理）
— 彩排报告（A1 材料）：docs\research\rehearse-R4-20261130-103931.md；原始 JSON：data\rehearse\R4-20261130T103931Z\rehearsal-report.json
✗ 彩排结论：fail（T153/D67：未经彩排不开新研究轮次）
exit=1    （共 5.6 秒）
```

子进程的输出尾部（取自沙盒里的 `rehearsal-report.json`）：

```
✗ 轮次预注册文件不存在：data\rehearse\R4-20261130T103931Z\repo\rounds\R4.toml
```

**原因（读码结论）**：`run_rehearsal` 用 `sandbox_root / <tag>` 拼出沙盒路径，再把 `repo/rounds`、`store`、影子台账的**相对**路径写进子进程参数，同时让子进程以沙盒为工作目录（`_run_stage(…, cwd=sandbox)`）。命令行缺省的 `--sandbox-root` 是相对路径 `data/rehearse`，于是子进程在沙盒里面再找一次 `data/rehearse/…`，必然找不到。`tests/test_rehearse.py` 的每一次调用都传绝对的 `--sandbox-root`（`str(tmp_path / "rehearse")`），所以这个缺陷没有被测试暴露。修法是在 `cmd_round_rehearse` 或 `run_rehearsal` 里把 `sandbox_root` 解析成绝对路径（一处 `.resolve()`）；本次不改代码，另列为事项。

### 6.2 第二次：同一命令，`--sandbox-root` 给绝对路径，通过（已验证）

```
$ PY scripts/bt.py round rehearse R4 --rounds-dir data/f1-rehearsal/rounds --sandbox-root <本工作树>/data/rehearse --formal-ledger data/f1-rehearsal/NO-FORMAL-LEDGER-IN-THIS-WORKTREE.sqlite --report-dir docs/research
— round_open：rc=0，耗时 2.744s
— screen：rc=0，耗时 3.776s
— gate：rc=1，耗时 10.137s
— ledger_verify：rc=0，耗时 2.550s
— 关卡（安慰剂上只报告）：G0=过、G1=不过、G2=不过、G3=不过、G4=不过
— 沙盒已自动清理
— 彩排报告（A1 材料）：docs\research\rehearse-R4-20261130-104021.md
✓ 彩排结论：pass（T153/D67：未经彩排不开新研究轮次）
exit=0    （共 22.3 秒；夹具阶段 0.468 秒）
```

影子台账的行数：runs 2、gates 5、rounds 1、trial_reservations 1、candidate_checks 1、lockbox_uses 0。G1–G4 在零漂移的安慰剂上不过，属于预期（"关卡实质通过与否只报告"）。

### 6.3 这次彩排覆盖了什么、没覆盖什么

| 覆盖了 | 没覆盖 |
| --- | --- |
| bar 级轮次的通用命令链在安慰剂上端到端跑通：开轮的全部前置核对、screen、G0–G4、影子链校验；逐阶段耗时 | F1 特有的全部内容：时序动量策略类、四个品种的组合、两个对照——代码不存在，"同一条命令"现在组不出来 |
| 彩排工具在缺省调用下的一个机械故障（§6.1） | 真实运行不带 `--allow-unbounded-data`、不带 `--costs zero`，这两处与彩排不同（工具自己的"覆盖边界"声明） |
| | 彩排里的"正式台账无污染断言"是空的：本工作树没有正式台账，我传的路径不存在，前后快照都是空值。对正式台账的不污染由另一条证据保证：主工作区正式台账的 sha256 在全部操作前后相同（§10） |

## 7. 证据局限

| # | 局限 | 影响 |
| --- | --- | --- |
| 1 | 预筛写在临时台账上，不是正式留痕；`candidate_sha256` 与结论没有进哈希链 | 数字可供裁定用；正式留痕要由有权限的一方在正式研究库和正式台账上重跑，或明确追认 |
| 2 | 没有读主工作区的正式研究库 `data_research/`（不在读权限内） | 它与本次快照是否一致未核对；间接证据是 C003 逐位复现 |
| 3 | 快照绕开了点差缓存新鲜度闸门；缓存是 2026-10-28 的 | 成本身份与全部既有留痕相同，但不代表当前 tick 库 |
| 4 | F1 形状的草稿输入是本次构造的：`[declared]` 沿用 C003，新取的四个值（品种、D1、22 根、19 时）没有经过登记环节 | 换一组声明值，工具的结论数字会变；§4.4 的 σ、成本、覆盖不随声明值变（除窗长与小时） |
| 5 | 单腿夏普锚是文献折算，不是实测；真实效应量在开轮前不可知 | §5 的全部检验力数字都是"若真实夏普等于折算锚"的条件值 |
| 6 | ρ 没有实测 | 组合检验力只以三档假设给出 |
| 7 | Lo 的独立同分布近似：不计 12 个月回看的重叠、厚尾、跨源报价差异；T 没扣回看期与训练窗 | 真实检验力只会更低 |
| 8 | σ 只取 MT5 段；BTC 一个月有 30 根 D1，按 30 根算 σ 是 16.5%，比 22 根的 13.8% 高 19% | 按波动折算毛收益时只影响成本拖累项，BTCUSD 的隐含夏普几乎不变（月度 swap_free 0.163 → 0.164）；共用毛收益的工具口径下从 0.050 降到 0.042 |
| 9 | 彩排只覆盖通用命令链；"无污染断言"为空 | 见 §6.3 |
| 10 | USTEC 的 2021-07 之前是指数收盘、之后是差价合约日线；EURUSD 在公共窗里有六个月空洞〔裁决二更正，问题 3 第 21 项：这一句撤回，见 §3.2——合并后的序列没有 2023 年六个月的空洞，有的是 2021-05 至 06 的券商端缺口〕；D1 的显式资格记录待核实 | 设计里的接缝规则和缺月规则要先定（预注册草案 §3.3）；缺月清单按冻结日历和**合并后**的序列生成（裁决二） |
| 11 | 本包里的"读码结论"基于分支基点 `9806f03` 的代码 | 主分支此后若有改动，需复核 |

## 8. 给 codex 的送审说明

请审的材料：

1. 本报告（预筛记录、数据资格、功效对照、彩排）。
2. `docs/research/f1-prereg-draft-2026-11-30.md`（预注册草案：假设、设计、样本、检验、功效、成本口径、停止条件、待裁事项）。
3. `docs/research/rehearse-R4-20261130-104021.md`（通过）与 `docs/research/rehearse-R4-20261130-103931.md`（失败），工具原样输出。

请先裁三件事（编号是预注册草案 §11.1 的编号；本报告 §9 的编号不同），其余事项的答案都依赖它们：

- **成本口径（草案第 1 项；本报告 §9 第 6 项）。** 维持 charged，则 F1 的两种设计在预筛的成本条件上已被否决，后面的问题大多不必讨论。
- **检验力门的口径与锚（草案第 2、3、12 项；本报告 §9 第 9、10、14 项）。** 用工具现在的"最弱腿 × 最短覆盖"，F1 不可能过；用组合口径，实测锚下要 ρ ≤ 0.05–0.09。
- **评估路径与新代码（草案第 6、15 项；本报告 §9 第 16、23 项）。** 不先定这一条，预注册的"检验"一节写不死，真实命令的彩排也做不了。

本包**没有**请求：开轮、G5、登记候选、改门槛、改代码、下载、测 ρ。

## 9. 待裁事项清单

### 9.1 流程与留痕

| # | 事项 | 本次的做法 | 请裁定 |
| --- | --- | --- | --- |
| 1 | 预筛的正式留痕 | 写在本工作树的临时台账；仓库里的 `C003.precheck.json` 未改动 | 由主会话在正式研究库与正式台账上重跑 `bt candidate check`，还是追认本次数字 |
| 2 | 研究库快照的资格 | 本工作树里的最小快照（§4.2），过了导出脚本的自检 | 是否接受为送审证据；正式预筛用哪一份研究库 |
| 3 | 点差缓存过期 | 沿用 2026-10-28 的缓存（`abed3b8f`） | F1 用这个成本身份，还是先重建成本模型再导出（会改变全部候选的成本版本串） |
| 4 | F3 → F1 的先后（D107） | 用户 11-30 让研究线并行，本次先做了 F1 的准备 | 顺序是否维持；F3 先跑过主规格则 F1 的 N 是 4 |
| 5 | 彩排夹具的 `approved_by` | "不是批准"的说明文字；夹具不入库 | 是否接受 |

### 9.2 成本与口径

| # | 事项 | 数字 | 请裁定 |
| --- | --- | --- | --- |
| 6 | **成本口径**：charged（U5）还是 account-profile 的 swap_free | charged：四腿成本倍数 0.29–1.46（共用毛收益）或 0.36–1.36（按波动折算），fail。swap_free：10.2–35.4，过 | 以哪个为准；维持 charged 时 F1 是否就此结案 |
| 7 | 计费夜的声明（30 夜；预筛不计三倍日） | — | 声明口径 |
| 8 | 入场成交的小时（服务器日 00:00 = 纽约 19/20 时） | 19 时与 20 时的点差 p90 相差不超过 0.03 bp | 设计值 |

### 9.3 检验力与设计期

| # | 事项 | 数字 | 请裁定 |
| --- | --- | --- | --- |
| 9 | **检验力门**：工具的"最弱腿 × 最短覆盖"还是组合夏普 | 工具：7%（swap_free）。组合：8–18% | 口径；用组合口径则预筛工具要加入口（登记表也要能逐品种声明） |
| 10 | **单腿夏普锚** | 0.17 / 0.25 / 0.29；实测隐含 0.157–0.163（月度）、0.128–0.150（周度） | 取哪一档 |
| 11 | **ρ 的实测**：时点与规程 | ρ\* = 0.05–0.09 | 是否现在按 D60 规程另立任务；D90 与 D117 以哪个为准；原始资产收益相关算不算"候选机制的统计量" |
| 12 | **设计期/检验期切分**是否约束现有四品种上的 F1 | 若约束，检验期约 3.6 年 | 裁定 |
| 13 | T 的口径 | 10.90 年未扣 12 个月回看与 24 个月训练窗（扣后约 7.9 年） | 功效按哪个 T 报 |
| 14 | D76 条件 2 不满足时 F1 怎么走 | 实测锚下任何 ρ ≥ 0.3 都不可达 | 进"待数据"、归入 U12 的判断时点，还是换设计 |
| 15 | D76 条件 3 的分段是否作为否决 | — | 裁定 |

### 9.4 设计项（详见预注册草案 §11.1）

| # | 事项 | 草案默认 |
| --- | --- | --- |
| 16 | **评估路径**：A bar 级逐品种 / B 事件模式月度事件 + 多品种合并 / C 新写组合级关卡 | 倾向 B |
| 17 | **历史均值基准对照**：定义、是否否决、扩展窗起点 | 作为否决项；定义待文献核对 |
| 18 | **always-long 对照**：是否否决、增量的形式 | 增量截距 > 0，作为否决 |
| 19 | 权重：按波动定仓还是等权；σ 估计量 | 按波动定仓，60 根 D1 |
| 20 | 月末与日历：各品种自己的日历还是共同日历 | 各品种自己的 |
| 21 | 缺口与缺月规则（EURUSD 2023-02 → 07） | 缺月平仓；回看窗允许缺月；接缝只记录。〔裁决二更正，问题 3 第 21 项〕撤回"组合必缺 2023 年六个月"的断言：那六个月是 HistData 丢弃的月份，正式合并器只取 MT5 首根之前的外部段，EURUSD 的 MT5 段自 2021-05 起；另有材料明确记录 2021-05 至 06 的券商端缺口。按冻结日历和**合并后**的序列生成缺月清单。重启时要求连续 13 个合格月末，缺失则停止该腿新信号。旧仓在缺失已可知后的首个真实可成交时点处理，并计费用。不能回填到月初平仓。接缝按 D74 做时间与价格测试 |
| 22 | D1 的显式资格记录；F1 是否需要显式交易日历工件 | 待核实 |

### 9.5 代码与轮次

| # | 事项 | 说明 |
| --- | --- | --- |
| 23 | 新代码的立项与评审：TSMOM 策略类、评估路径、两个对照 | 都要测试与独立评审；评审分工按 D70 |
| 24 | 彩排工具的缺陷：缺省相对 `--sandbox-root` 使 `round_open` 必败 | 一行修复；需立项 |
| 25 | 针对真实命令的彩排 | 代码落地后重做 |
| 26 | 轮次号、候选号、`lockbox_uses_max`（bar 级填 1；事件模式不得申请）、开轮时的 N | 占位 R4、C006 |
| 27 | 台账层锁箱预算缺省值仍是 5（T219） | 开轮前核对预算行按 3 登记 |

### 9.6 数据

| # | 事项 | 说明 |
| --- | --- | --- |
| 28 | `lockbox.json` 只有全局 cutoff | 请确认"三段样本"指什么。〔裁决二更正，问题 3 第 28 项〕只有一个全局锁箱；"三段"指 D60 的设计期、检验期、锁箱，或 P 线的发现段、验证段、锁箱（§3.1） |
| 29 | 蓝图附录 A 的 `evaluation_mode` 枚举与装载器不一致 | 文档或代码择一修正 |

## 10. 执行过的命令与约束核对

全部命令在 `<本工作树>`（分支 `f1-prescreen`）下执行，解释器是主工作区的 `.venv`（只执行，未改动），环境变量 `PYTHONUTF8=1`、`PYTHONDONTWRITEBYTECODE=1`。`PY` 代表该解释器；`<主工作区>/data` 只作为参数传入，只读。

| # | 命令 | 写到哪里 | 耗时 |
| --- | --- | --- | --- |
| 1 | 只读查看：`data/lockbox.json`、`bars/*/{D1,H1}/meta.json`（只打印时间字段，不打印 `server`、`login`）、`ext/*/*/{D1,H1}/manifest.json`（敏感键不打印）、`costs/*.json`、`specs/latest.json` 的结构与非敏感值；`tick_watermark`（只读 parquet 元数据）与缓存水位比对 | 无 | 秒级 |
| 2 | `sha256sum`、`stat`：正式台账与 `lockbox.json` 的基线 | 无 | — |
| 3 | `PY data/f1-scratch/build_rs.py <主工作区>/data`（附录 C） | `data/f1-rs/`、`data/f1-ext-view/`（后者随即删除） | 5.2 秒 |
| 4 | `PY scripts/export_research_store.py --data-root <主工作区>/data --dest data/f1-rs --verify-only` | 无 | 秒级 |
| 5 | 复制 `research/candidates/*.toml` 到 `data/f1-scratch/candidates/`；写草稿 `C006.toml` | `data/f1-scratch/` | — |
| 6 | `PY scripts/bt.py candidate check C003 --candidates-dir data/f1-scratch/candidates --data-root data/f1-rs --ledger data/f1-scratch/ledger.sqlite` | `data/f1-scratch/candidates/C003.precheck.json`、`data/f1-scratch/ledger.sqlite` | 3.2 秒 |
| 7 | `PY scripts/bt.py candidate check C006 …`（同上） | `…/C006.precheck.json`、同一临时台账 | 3.1 秒 |
| 8 | 内联脚本：用 `bt._merged_costs`、`cand._ex_ante_cost_per_symbol`、`cand.unconditional_volatility` 取 charged 逐品种成本与各窗长 σ | `data/f1-scratch/f1_measured_inputs.json`、`f1_sigma_by_window.json` | 秒级 |
| 9 | `PY data/f1-scratch/f1_measured_power.py`（附录 D）及一段同口径的内联算术 | 无 | 秒级 |
| 10 | 写彩排夹具 `data/f1-rehearsal/rounds/R4.toml` | `data/f1-rehearsal/` | — |
| 11 | `PY scripts/bt.py round rehearse R4 --rounds-dir data/f1-rehearsal/rounds --formal-ledger data/f1-rehearsal/NO-FORMAL-LEDGER-IN-THIS-WORKTREE.sqlite --report-dir docs/research` | `data/rehearse/R4-20261130T103931Z/`、`docs/research/rehearse-R4-20261130-103931.md` | 5.6 秒 |
| 12 | 删除失败彩排的沙盒 `data/rehearse/R4-20261130T103931Z`（自己建的） | — | — |
| 13 | `PY scripts/bt.py round rehearse R4 --rounds-dir data/f1-rehearsal/rounds --sandbox-root <本工作树>/data/rehearse --formal-ledger … --report-dir docs/research` | `data/rehearse/R4-20261130T104021Z/`（成功后由工具自动清理）、`docs/research/rehearse-R4-20261130-104021.md` | 22.3 秒 |
| 14 | 清理：删除 `data/f1-rs`、`data/f1-scratch`、`data/f1-rehearsal`、`data/rehearse`（全部是本次自建的临时目录；`data/` 在 `.gitignore` 里） | — | — |

| 硬约束 | 怎么遵守的 | 证据 |
| --- | --- | --- |
| 不碰锁箱 | 预筛只读裁到 cutoff 的快照；主库只读了元数据文件（meta、manifest、规格、成本、tick 水位）；建快照时读主库 K 线是为了按 `time < cutoff` 切开，切完才落盘 | 导出脚本自检"所有序列 last_time < cutoff"；独立断言全库最大时刻 2025-10-23 23:00；预筛输出里的每一段 `last` 都不晚于 2025-10-23 |
| 不开轮、不请求 G5、不改 `config/gates.toml`、不改回测语义、不改 P 线 | 没有运行 `round open`（正式台账）、`screen`、`gate`（正式）；`git status` 只有新增的文档；`config/gates.toml` 的 sha256 `9144cf5c…` 未变 | 本节的命令清单；`git diff --stat` |
| 不下载、不连终端、不 `pip install`、不动计划任务与终端、不碰生产根目录 | 没有这类命令；彩排的子进程只读 `config/gates.toml` 和沙盒 | 命令清单 |
| 机器负载 | 全部单进程；最重的一步 22 秒；没有跑测试套件 | 耗时列 |
| 正式台账 | 读写都发生在本工作树的临时台账；主工作区正式台账只做过 `sha256sum` | sha256 在全部操作前后都是 `daab68f3…a57d`，2,170,880 字节，修改时间 2026-11-07 21:28（+08:00）未变；主工作区 `data/` 下没有最近修改的文件 |
| 主工作区其它目录不读不写 | 只读了 `data/` 子树 | 命令清单 |
| 四个新币对不在范围 | 没有读取、没有使用 | — |
| 不出现账号、服务器名、本机绝对路径 | 文档里用 `data/...` 相对路径和 `<占位符>`；没有打印或抄录 `server`、`login`；快照的 meta 不带这两个字段；`calibrated.json` 含账号字段，只存在于已删除的临时目录 | 对三份入库文档做了绝对路径与用户目录扫描，无命中 |
| 只删除自己建的临时目录 | 删除清单见命令 14 | — |

## 附录 A　草稿输入 `C006.toml`（未登记；`candidate_sha256 = aa9418c827b71c92aecbc55b465312a7ba80319d88b3787f9b4d3a712bfe2dc3`）

```toml
id = "C006"
title = "【预筛草稿输入，未登记】跨资产 12 个月符号 TSMOM 组合（四品种，月度再平衡，D1）"
mechanism_class = "trend"
status = "registered"
symbols = ["XAUUSD", "EURUSD", "USTEC", "BTCUSD"]
holding = "D1"
observed_in_sample = "C901/H002 唐奇安通道突破（XAUUSD+BTCUSD H1 标定样品，台账 97 次运行，2026-10-27 只读查证）——同为趋势机制、同品种，其样本内结果在本项目已被查看（T61/D30 改标定样品，结果只作测量证据）；本候选（12 个月符号 TSMOM）与唐奇安突破是不同信号，但盲检已失效的影响按 K3 如实登记，确认只能靠锁箱与前向样本"
mechanism = "时间序列动量（MOP 2012）：过去 12 个月收益为正则做多、为负则做空，持有 1 个月、每月再平衡；四个品种各自出信号。送钱方（MOP 的解释）：反应不足与新信息缓慢扩散下逆势提供流动性的对冲者；42% 折算后的残余优势为其让渡。谱系必带设计（蓝图 §6.6）：(a) Huang et al. (2020) 历史均值基准对照；(b) always-long（符号恒 +1）对照；(c) 多品种合并的检验力测算。"

[literature]
# [literature] 逐字转录 research/candidates/C003.toml（original / replications / rebuttals / search_log /
# published_effect / expected_effect 六个键与取值），这里不重复抄录；expected_effect 末尾加了一句
# 说明"登记表只有一个毛收益值、隐含夏普取最小是工具口径"。C003.toml 的 sha256 是 ede1fd2cf81572faf4ac9a68cbfbc625eceb0b25f29fcbee4027bee87254a52f。

[declared]
events_per_year = 12                # 每月一次再平衡（每品种 12/年）
gross_return_per_event = 0.0022     # 沿用 C003 登记值
window_bars = 22                    # 持仓 1 个月 ≈ 22 根 D1 bar
entry_hour_ny = 19                  # 服务器日 00:00 ≈ 纽约 19 时（冬令）
exit_hour_ny = 19
overnight_nights = 30.0             # 沿用 C003 登记值（保守申报）
expected_sharpe = 0.17              # 沿用 C003 登记值
```

## 附录 B　彩排夹具 `R4.toml`（sha256 `74053658682f9d8132fffc3096a78c7812ba9f0d017b7f235dc954ba091354d6`；不入库）

```toml
id = "R4"
opened = "2026-11-30"
candidates = ["C006"]
trial_budget = 2
lockbox_uses_max = 1
dsr_trial_scope = "rounds_lineage"
approved_by = "REHEARSAL FIXTURE ONLY - NOT AN APPROVAL（T153/D67 彩排夹具：装载器要求本字段非空；本字段不构成任何批准）"
advance_rule = "【彩排夹具占位文字】主规格一次；判定规则以正式预注册为准，本文件不定义任何规则。"
close_rule = "【彩排夹具占位文字】预算用尽或候选有结论即关闭；以正式预注册为准，本文件不定义任何规则。"

[evaluation]
C006 = { mode = "standard", primary = "dsr_v0" }
```

（文件开头另有 12 行注释，说明它是彩排夹具、不是预注册、不得用于 `bt round open`。）

## 附录 C　建快照的脚本 `build_rs.py`（临时文件，未入库）

```python
import os, sys, shutil, glob
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, 'src'); sys.path.insert(0, 'scripts')
import pandas as pd
from mt5data.lockbox import load_config
from mt5data.store import load_bars, save_bars
from mt5quant.backtest.report import data_sha256
import export_research_store as ex   # 仓库里的导出脚本模块，未改动

SRC = sys.argv[1]            # 主库 data/（只读）
DEST = Path('data/f1-rs')    # 本工作树
VIEW = Path('data/f1-ext-view')
SYMS = ('XAUUSD', 'EURUSD', 'USTEC', 'BTCUSD')
TFS = ('D1', 'H1')
EXT_SERIES = (('fred', 'USTEC', 'D1'), ('cdd', 'BTCUSD', 'D1'),
              ('histdata', 'EURUSD', 'D1'), ('histdata', 'EURUSD', 'H1'),
              ('histdata', 'XAUUSD', 'D1'), ('histdata', 'XAUUSD', 'H1'))

assert not DEST.exists()
cut = pd.Timestamp(load_config(SRC).global_cutoff)
now_iso = datetime.now(timezone.utc).isoformat()

for sym in SYMS:
    for tf in TFS:
        df = load_bars(SRC, sym, tf)
        seg = df[df['time'] < cut].reset_index(drop=True)
        assert len(seg) and seg['time'].max() < cut
        save_bars(str(DEST), sym, tf, seg)          # 不带 server / login
        ex._merge_meta(str(DEST), sym, tf, {
            'source_root': 'main-store (read-only; absolute path not recorded)',
            'source_cutoff': cut.isoformat(), 'data_sha256': data_sha256(seg),
            'exported_at_utc': now_iso})
for rel in ('costs/spread_model.json', 'costs/calibrated.json', 'specs/latest.json'):
    (DEST / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(os.path.join(SRC, rel), DEST / rel)
for src_name, sym, tf in EXT_SERIES:
    d = VIEW / src_name / sym / tf
    d.mkdir(parents=True, exist_ok=True)
    for f in ('data.parquet', 'manifest.json'):
        shutil.copyfile(os.path.join(SRC, 'ext', src_name, sym, tf, f), d / f)
ex.export_ext_series(str(VIEW), str(DEST), cut, now_iso=now_iso)
viol = ex.verify_research_store(str(DEST), cut) + ex.verify_ext_research_store(str(DEST), cut)
assert not viol, viol
worst = None
for pq in glob.glob('data/f1-rs/**/*.parquet', recursive=True):
    t = pd.to_datetime(pd.read_parquet(pq, columns=['time'])['time'])
    assert len(t) and t.max() < cut, pq
    worst = t.max() if worst is None or t.max() > worst else worst
print('ok; max(time) =', worst, '< cutoff', cut)
```

运行输出（节录）：`bars XAUUSD/D1: source rows 3,946 -> kept 3,622`、`EURUSD/D1 1,690 -> 1,365`、`USTEC/D1 1,667 -> 1,342`、`BTCUSD/D1 1,967 -> 1,588`（H1 同理：52,146 / 27,210 / 24,884 / 38,024）；外部序列 6 个全部导出、0 跳过、0 拒绝；`sanctioned verify violations: 0`；`independent assertion passed; max(time) over store = 2025-10-23 23:00:00`。

## 附录 D　实测输入的检验力重算 `f1_measured_power.py`（临时文件，未入库）

```python
import json, math, sys
sys.path.insert(0, 'scripts/research'); sys.path.insert(0, 'src')
import f1_power as fp                      # scripts/research/f1_power.py，未改动
from mt5quant.research import power as pw

m = json.load(open('data/f1-scratch/f1_measured_inputs.json'))          # §4.4 的 σ 与成本
sig_all = json.load(open('data/f1-scratch/f1_sigma_by_window.json'))    # 7 / 22 / 30 根的 σ
pre = json.load(open('data/f1-scratch/candidates/C006.precheck.json', encoding='utf-8'))
years = pre['checks']['power']['years_detail']
SYMS = ('XAUUSD', 'EURUSD', 'USTEC', 'BTCUSD')
SR_GROSS, DECAY = 0.4, 0.42                 # C003 的登记折算链
T_COMMON = min(years.values())              # 10.902

def legs(window, n_per_year, nights):
    out = {}
    for s in SYMS:
        sig = sig_all[str(window)][s]
        g = SR_GROSS * sig * DECAY / math.sqrt(n_per_year)
        cf = m[s]['rt_free']
        cc = cf + (m[s]['rt_charged'] - cf) * nights / 30.0
        out[s] = (g / cf, g / cc, (g - cf) / sig * math.sqrt(n_per_year),
                  (g - cc) / sig * math.sqrt(n_per_year))
    return out

for name, window, n, nights in (('monthly', 22, 12, 30), ('weekly', 7, 52, 7)):
    rows = legs(window, n, nights)
    for s in SYMS:
        mf, mc, i_f, i_c = rows[s]
        print(name, s, 'mult %.2f / %.3f  implied %.3f / %.3f  power(own T) %.1f%%' % (
            mf, mc, i_f, i_c, 100 * pw.power_one_sided(i_f, years[s + '/D1'])))
    sr_a = min(v[2] for v in rows.values())
    for rho in fp.RHOS:
        srp = fp.portfolio_sharpe(sr_a, 4, rho)
        print(name, 'rho', rho, 'SR_p %.3f' % srp,
              ['%.1f%%' % (100 * fp.power_one_sided(srp, T_COMMON, k)) for k in (1, 2, 3)],
              'T50(N=3) %.1f' % fp.years_to_50(srp, 3))
    print('rho*', [round(fp.rho_max_feasible(sr_a, T_COMMON, k), 3) for k in (1, 2, 3)])
```

§5.2 前三行（文献锚）是对 `fp.ANCHORS` 的三个值跑同一个组合循环得到的；§5.2 末尾的 T = 7.9 年一行是把 `T_COMMON` 换成 7.902 的同一循环。
