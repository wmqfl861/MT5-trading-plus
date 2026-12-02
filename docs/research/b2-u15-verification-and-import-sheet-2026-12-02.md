# B2 U15 验源表与导入到冻结操作单（2026-12-02，T256）

- **性质**：操作文档（验源表 + 操作单），写给 U15 到件后在主会话执行。**本文档不是演练结果**——隔离演练的实测读数见姊妹篇
  `docs/research/b2-u15-import-drill-2026-12-02.md`（T256 同日完成，全部用合成 tick，未打开任何真实数据）。
- **依据**：研究线裁决四《2026-11-30-b2-spread-input-codex-ruling.md》§1（选丙：tick 样本严格截在
  `2023-10-24 00:00 UTC` 之前、披露清单、纽约小时相对口径、覆盖不足 20 天按缺桶规则、转换须确认只含截止日前数据）；
  T252 预检裁决《2026-12-02-t252-a1-package-precheck-codex-ruling.md》H 线战略 (i)（U15 到件后先验源、冻结成本，
  再跑五项预筛；来回成本 >5 bp 记 `fail`，仅功效不足记 `waiting_data`）与 §3（纽约 08/08 是预筛代表小时，
  须验覆盖与相对全天 p90 的代表性）；裁决三 C（成本输入与 bar 同受研究上界约束）。
- **代码事实来源**（本表全部判据都落在现有代码上，T256 未改任何 `.py`）：
  `src/mt5data/ticks.py`（tick 库布局与 `tick_watermark`）、`scripts/build_cost_model.py`（模型构建）、
  `src/mt5quant/research/iterate/spread_input.py`（`load_spread_model` 水位/上界核对、`thin_hours`、
  `effective_model`、`spread_summary` 三指纹摘要）、`src/mt5quant/research/iterate/evaluator.py`
  （`build_costs` 去薄桶装配、`cost_version` 成本版本串）、`src/mt5quant/research/iterate/round1.py`
  （`trial_identity`：成本串进试次身份）、`scripts/run_backtest.py`（缓存四重校验与研究库语义）、
  `config/sessions.toml`（`[costs] min_days_per_hour = 20`）。
- **边界声明**：制作本文档期间未读取任何真实 tick、行情、锁箱段、留出段或生产台账；未连接终端；未运行
  `download_ticks.py`；未联网。演练全部在 `%TEMP%` 下自建目录完成并已按确切路径删除。

---

## 第一部分：验源表（U15 到件后逐项核）

「记录位」约定：`=凭据` 表示记入随件导出凭据声明的核对行；`=冻结记录` 表示记入冻结记录（操作单步 7 产物）；
`=台账/A1` 表示同时要进 A1 送审材料。真实文件路径一律以 `<原件>`、`<受控数据根>`、`<生产根>` 占位；
本机绝对路径不得入仓。

| # | 核什么 | 怎么核 | 合格判据 | 记录位 |
|---|---|---|---|---|
| V1 | **券商与账户组**（与现用研究券商同源） | 对照导出凭据声明（券商名、服务器名、账户组/账户类型）与主库 tick meta 的 `server/login`（`<生产根>/ticks/XAUUSD/meta.json`，下载时记录）与 bars meta 的同名字段；口径是「同一家实体、同一账户组类型」（ECN/Standard 等），不要求同一具体账号 | 券商实体与账户组一致；不一致即停（换源须重走裁决，不是验源能豁免的） | `=凭据`＋`=冻结记录` |
| V2 | **合约规格（XAUUSD）** | 终端品种规格窗口逐项抄录：合约大小（黄金 100 oz/手）、报价位数、手数步长/上下限、交易时段；对照 `<生产根>/specs/latest.json` 里 XAUUSD 的 `contract_size/volume_min/volume_step/volume_max`（`runner.load_instrument` 的消费来源） | 与生产 specs 一致（contract_size 不同则成本折算错，必须停） | `=凭据`＋`=冻结记录` |
| V3 | **导出方式与文件格式** | 凭据声明写清：导出工具（终端「品种 → ticks 历史」窗口导出）、导出窗口（起止日期）、行数、分隔符、列名与日期时间格式；转换脚本按声明解析并做行数守恒核对（输入行数 = 落库行数，允许声明内去重） | 声明的格式可解析、行数守恒；任何静默丢行都不合格 | `=凭据`；行数守恒数 `=冻结记录` |
| V4 | **时间戳口径（服务器时间 vs UTC、DST）** | (a) 凭据声明服务器时区与 DST 约定（MT5 常见：UTC+2 冬 / UTC+3 夏且随美国 DST 切换，但**必须以该券商声明为准**，不能按惯例默认）；(b) 实证核验：按声明把导出折成 epoch 毫秒后构建模型，检查换日点差尖峰是否落在**纽约 17 时**（`spread_summary` 里 NY17 应为 p90 最大小时）——尖峰落点 16/17/18 时各对应不同的服务器偏移错法，一测即知；(c) 首/末时间戳与声明导出窗口一致 | 声明自洽且尖峰实证落在纽约 17 时；落点漂移说明偏移/DST 规则错，停（重新声明后重转，不得硬修时间戳） | 口径声明 `=凭据`；尖峰落点 `=冻结记录` |
| V5 | **首末水位** | 转换后 `mt5data.ticks.tick_watermark(<受控数据根>, "XAUUSD")` 读 `rows/first_msc/last_msc`，与凭据声明的导出窗口（折毫秒）逐项对照 | rows 与声明行数守恒一致；first/last 与声明窗口一致（容差 = 声明粒度） | `=冻结记录` |
| V6 | **缺段** | 按月分区清点有数据的日子；对照该券商节假日/维护窗声明，列出**非周末且非声明的零成交日**；周末与声明内休市是正常缺段，其余每段要原因 | 无未解释缺段；解释不了的停（宁可退件补导） | 缺段清单 `=冻结记录`＋`=台账/A1`（T241 缺口指纹同一纪律） |
| V7 | **整件 SHA-256** | 对每个原件文件先 `sha256sum <原件>`（或 `Get-FileHash -Algorithm SHA256`），**转换前**记下；传输/复制后再算一次比对 | 两次一致；字节级不同即重取原件 | `=凭据`＋`=冻结记录`＋`=台账/A1` |
| V8 | **严格早于 2023-10-24 00:00 UTC** | 水位门：`last_msc < 1698105600000`（毫秒 epoch，**严格小于，等于也算越界**——`spread_input.load_spread_model` 同一判据）；命令形态见操作单步 3 | 门通过且余量记录；不通过即停，**不得**构建模型 | `=冻结记录`＋`=台账/A1` |
| V9 | **纽约 24 小时覆盖天数** | `spread_summary(原始模型, info, "XAUUSD")` 的 `hours_ny`：逐小时 `n_days/n/p90`；原缺桶（`raw_missing_hours`，完全无统计）与覆盖达标小时分别列出 | 每小时要么 n_days ≥ 20，要么落进 V10/V11 的显式处理；覆盖表整体进冻结记录供 A1 审 | 覆盖表 `=冻结记录`＋`=台账/A1` |
| V10 | **薄桶（<20 天）剔除** | `thin_hours(model, symbol, min_days_per_hour=20)` 列出有统计但 n_days < 20 的纽约小时；`effective_model` 把它们剔除后当作缺桶（开仓禁入、平仓回退）。核对剔除清单是否都能解释（样本期首尾半小时段、节假日簇等） | 剔除后仍有有效小时（全薄则 `effective_model` 抛错拒装，代码已保证）；每个薄桶有解释 | `thin_hours_removed` `=冻结记录` |
| V11 | **纽约 08 时代表性**（预筛代表小时，C910 `declared.entry_hour_ny=8`、`exit_hour_ny=8`） | 读小时 8 的 `n_days`（覆盖判据同 V9：≥ 20 天）与 `p90`；算两个比值：p90(8 时) ÷ 有效小时 p90 中位、p90(8 时) ÷ 有效小时 p90 最大（= 回退 p90）。代码里没有硬性数值门——**这两个比值是给 A1 判代表性用的披露项** | 小时 8 覆盖 ≥ 20 天（否则预筛第 3 项的代表小时本身是薄桶，必须停并换声明小时或补样本）；两个比值如实记录 | `=冻结记录`＋`=台账/A1` |
| V12 | **向早年与两年段外推的假设** | 写明并让 A1 审（裁决四原话）：本模型用截止日前（如 2023 年）样本估点差结构，**代表** 2017 年起的开发折与 2023-10-24 → 2025-10-24 两年留出段的成本假设，不是逐折实测；假设是「点差的相对结构（纽约小时形态）在该券商该品种上跨年稳定」；×1.5 压力有正式否决力、×2 只报告、每侧 0.1×p90 滑点敏感性单列，用于吸收结构漂移风险 | 假设声明成文进冻结记录；A1 审「这一外推是否足以支撑首轮」（裁决四） | `=冻结记录`＋`=台账/A1` |
| V13 | **水位与模型内部自洽（RS6）** | `load_spread_model` 返回的 `watermark_check`：各小时样本数之和 ≤ tick 行数；任一小时覆盖的不同日期数 ≤ [first_msc, last_msc] 跨度的可能天数。这是对「水位被改早但模型仍是全量」的内部约束 | `watermark_check` 通过（不通过代码直接拒装）；两项读数记入冻结记录 | `=冻结记录` |

---

## 第二部分：操作单（从原件到冻结，只写命令形态；真实执行在 U15 到件后）

**总原则**：
- **专用受控数据根** `<受控数据根>`（自建临时目录）承载转换产物与构建缓存，**绝不**把 2023 导出合并进
  `<生产根>/ticks/XAUUSD`——生产库含 2026 年 tick，合并后 `tick_watermark` 的 `last_msc` 会回到 2026，
  且 `build_cost_model.py` 按**数据根下全部月分区**构建（无 `--bound` 参数），混库即把锁箱期行情带进模型
  （正是裁决四否掉的乙方案）。冻结的只是缓存文件 `<受控数据根>/costs/spread_model.json`，它自带水位，
  四个入口按文件读，不需要 tick 库随行。
- 每一步标 **【失败即停】** 的分支；停了就地封存现场（保留全部中间文件与控制台输出），报主会话裁决，不修数据、不重导。
- 解释器一律 `<venv 解释器>`（仓库 venv），工作目录为工作树根；`-B` 不写字节码。转换/门脚本只放临时目录，不入库。

### 步 0　隔离准备

```text
mkdir <受控数据根>                       # 自建空目录，专用于本次 U15 导入
# 目录约定：<原件目录>/（用户导出的 CSV 原样）、<受控数据根>/ticks/XAUUSD/（转换产物）、
#          <受控数据根>/costs/（模型缓存）、<临时脚本目录>/（gen/convert/gate/summary 脚本）
```

【失败即停】`<受控数据根>` 非空、或只能落在 `<生产根>` 内 → 停（换目录）。

### 步 1　原件 SHA-256 与凭据归档

```text
sha256sum <原件目录>/<导出件>.csv          # 或 Get-FileHash -Algorithm SHA256
# 逐件记录：文件名、字节数、SHA-256；同件复制后再算一次比对
```

凭据声明随件归档（V1–V4、V7 的声明字段）：券商/服务器/账户组、合约规格、导出方式与窗口、
时间戳口径（服务器时区与 DST 规则）、行数。
【失败即停】两次 SHA 不一致 → 停（传输损坏，重取）；缺凭据声明 → 停（验源表 V1–V4 无从核起）。

### 步 2　受控转换到 tick 库布局

布局按 `src/mt5data/ticks.py` 的实际约定：`<受控数据根>/ticks/XAUUSD/<YYYY>/<MM>.parquet`
（月份按 time_msc 日历月划分）+ `<受控数据根>/ticks/XAUUSD/meta.json`；六列
`time_msc(int64)/bid/ask/last/volume(float64)/flags(int64)`（终端导出通常只有 bid/ask，
`last/volume/flags` 置 0 补齐）。写盘走项目自身的 `mt5data.ticks.save_ticks`（原子写 + meta 重算），
保证与生产库同一物理约定。转换脚本形态（只放临时目录；完整可复现版见演练记录 §2）：

```python
import csv, datetime as dt, sys
from pathlib import Path
sys.path.insert(0, "<工作树>/src")
import pandas as pd
from mt5data.ticks import save_ticks, tick_watermark

def server_to_epoch_ms(date_s, time_s):        # 按凭据声明的偏移/DST 规则折毫秒
    ...                                        # 例：UTC+2 冬 / UTC+3 夏（随美国 DST）
rows = {"time_msc": [], "bid": [], "ask": []}  # 逐行解析 CSV；自检见下
# 自检 1：time_msc 单调不倒退（倒退即拒，对齐 ticks.py 的 DataIntegrityError 纪律）
# 自检 2：行数守恒（解析行数 = 文件数据行数）
df = ...                                       # 补 last/volume/flags 后：
save_ticks("<受控数据根>", "XAUUSD", df, server="<声明的服务器名>", login=<声明账号组>)
print(tick_watermark("<受控数据根>", "XAUUSD"))
```

【失败即停】解析错误、`time_msc` 倒退、行数不守恒 → 停（格式与声明不符，退件核对）。

### 步 3　水位核对（转换产物只含截止日前数据）

```text
<venv 解释器> -I -B <临时脚本目录>/check_watermark_gate.py <受控数据根> XAUUSD
```

门脚本形态（只读水位元数据，不读行情行）：

```python
import datetime as dt, sys
sys.path.insert(0, "<工作树>/src")
from mt5data.ticks import tick_watermark
BOUND_MS = 1698105600000          # 2023-10-24 00:00:00 UTC；严格小于，等于也算越界
wm = tick_watermark(sys.argv[1], sys.argv[2])
ok = wm is not None and wm["last_msc"] < BOUND_MS
print(wm, "PASS" if ok else "REJECT")
sys.exit(0 if ok else 2)
```

【失败即停】退出码 2（`last_msc ≥` 上界）→ 停：导出含截止日后数据（演练证实 2026 越界片正是被此门拦下，
见演练记录 §5）。**不得**进入步 4；也不得以「模型只用早段」为由绕过——`build_cost_model.py` 会吃掉
数据根下全部月分区。

### 步 4　构建点差模型（T259-G2 起：B2 构建必经截止门，代码强制）

```text
<venv 解释器> -B scripts/build_cost_model.py --data-root <受控数据根> --symbols XAUUSD \
    --spread-mode relative --sampling bar_open_m1 --b2 --bound-ms 1698105600000 \
    --out <受控数据根>/costs/spread_model.json
```

**T259-G2（2026-12-02 裁决）：B2 受控构建必须带 `--b2 --bound-ms 1698105600000`**
（两 flag 成对、截止必填——操作单的 B2 调用无法绕过）。门语义：先对全部指定品种核
tick 水位（只读月分区元数据、不载任何行情行），`last_msc` 严格早于上界（恰等也算
越界）且水位存在，才读任何月分区 tick 行；缺水位、恰等上界、混入越界片的数据根都在
读行、创建或覆盖缓存之前**整根退回**（不裁掉末段继续）。通用构建（无两 flag）行为
不变，只用于非 B2 轮次。门的放行行（`· [B2 截止门] … 放行逐月读取`）与拒收行（如有）
转录进冻结记录，作为 V8 的代码层凭证（与步 3 门脚本输出并列）。

读控制台读数并转录进冻结记录：`· [B2 截止门] …`、`✓ XAUUSD: <h>/24 个纽约小时
有统计，n_days 最小 <d>`（含低于 20 的小时清单）与缓存落盘行（sha 前 12 位）。口径
锁定 relative / bar_open_m1（`load_spread_model` 拒绝其它口径）。【失败即停】非零退出
（含 `[B2 截止门]` 拒收——整根退回，不得手工裁段重试）；有统计小时数异常（如
< 20/24 且无解释）；薄桶清单解释不了（V10）。

### 步 5　模型核对（覆盖表、可开小时、回退 p90）

```python
# <临时脚本目录>/model_checks.py 形态（完整版见演练记录 §3）
from mt5quant.research.iterate.data import HOLDOUT_START        # 2023-10-24 00:00（留出段首根）
from mt5quant.research.iterate.spread_input import (
    load_spread_model, spread_summary, effective_model, thin_hours)
model, info = load_spread_model("<受控数据根>/costs/spread_model.json", "XAUUSD",
                                bound=HOLDOUT_START)
summary = spread_summary(model, info, "XAUUSD")   # 24 小时表 + 缺桶/薄桶/可开/回退 p90
effective, thin_removed = effective_model(model, "XAUUSD")
```

核对点：`raw_missing_hours`（完全无统计）与 `thin_hours_removed`（<20 天剔除）都有解释；
`tradable_hours` 非空；`fallback_p90` = 有效小时 p90 最大值（缺桶与薄桶的平仓成本取它）；
`watermark_check`（V13）通过。**此处代码会自动拒收**：水位越上界、封装哈希不符、口径不对、
品种缺失、水位与覆盖矛盾（RS6）均抛 `SpreadInputError`。【失败即停】任何 `SpreadInputError`；
小时 8 是薄桶或缺桶（V11，预筛代表小时失效）。

### 步 6　三个摘要与成本版本串

同一冻结候选文件**两次**独立装载，转录并比对三个指纹（`spread_summary` 尾部字段）：

| 摘要 | 字段 | 覆盖内容 |
|---|---|---|
| 模型负载 | `spread_model_sha256` | 模型负载（per_symbol 统计 + overall_median + 口径键）的规范 JSON sha |
| 模型 + 水位 | `spread_input_sha256` | `{"model":负载, "mode":口径, "watermarks":水位}` 的规范 JSON sha（RS6：改水位元组即改身份） |
| 整份文件 | `spread_file_sha256` | 缓存文件原始字节 sha（含 built_at_utc 等封装字段） |

成本版本串（进试次身份）形态：

```python
from mt5quant.research.iterate.evaluator import cost_version
cost_version(info)
# => "spread-only(ask-leg full p90 by fill NY hour);swap=0;commission=0;extra_slippage=0;"
#    "thin_hour=missing(no entry,exit at max valid p90);spread_sha=<input_sha 前 16 位>;scale=1.0;slip=0.0"
```

【失败即停】两次装载指纹不一致（非确定性或文件被改）→ 停。注意 `spread_file_sha256` 含
`built_at_utc`：**冻结后文件一字节不动**；重跑步 4 会改变整份 sha（model/input 两个指纹不变），
故冻结后禁重建。

### 步 7　冻结（落点与指纹去向）

1. 缓存文件以**字节同一**的副本落到四个入口各自读取的位置：B2 开发/正式入口读
   `<生产根>/costs/spread_model.json`（`runner.run_round1` 与 `bt` 的 B2 身份复算都按
   `data_root/costs/spread_model.json` 取件）；预筛入口读研究库
   `<研究库根>/costs/spread_model.json`（`run_backtest.build_costs(research_store=True)` 只信缓存文件，
   新鲜度由导出/冻结方把关；研究库经 `scripts/export_research_store.py` 导出时随 costs 一起走）。
   每处落点各算一次文件 sha，与 `spread_file_sha256` 比对。
2. 冻结记录文档（`docs/research/` 新增，主会话写）收录：凭据声明核对行（V1–V4、V7）、原件 SHA 与字节数、
   转换脚本文本与行数守恒读数、水位读数（V5）、缺段清单（V6）、水位门输出（V8）、24 小时覆盖表与
   `spread_summary` 全量 JSON（V9/V10）、纽约 08 时代表性与两比值（V11）、外推假设声明（V12）、
   `watermark_check`（V13）、三个指纹、`cost_version` 串。
3. 指纹的消费点（引用现状代码，不改接线）：`evaluator.cost_version(spread_info)` 以
   `spread_input_sha256` 前 16 位进成本版本串 → `round1.trial_identity` 的 `identity["cost"]` →
   正式台账 `runs.cost_model_version` 与试次键 `trial_key`；`bt` 的 B2 重放路径
   （`_b2_replay_identity`）会从缓存**现算**同一串并逐位比对（`REPLAY_MISMATCH` 即拒）；
   预筛把 `precheck.json` 的成本身份绑定同一文件（预筛装载语义见下节检查点）。

【失败即停】任一落点文件 sha ≠ 冻结件 sha → 停（分发的不是同一快照）。

### 步 8　四入口共用同一快照的检查点（怎么核；逐入口实测归 T257）

四个入口——预筛（`bt candidate check`）、开发（B2 编排器 `b2_iterate`/`runner.run_round1`）、
正式 `bt`（B2 名额 screen/gate）、历史复核（G3 复核的引擎成本路径）——共用性核法：

- **核身份串**：每入口产出的成本身份（B2 路径 = `cost_version(spread_info)`；预筛 = `precheck.json`
  的成本版本串；引擎路径 = `runs.cost_model_version`）都应能追溯到**同一个** `spread_input_sha256`
  （或整份文件 sha）；任何一处出现不同 sha 前缀即不同快照，停。
- **核上界（T259-G3 起预筛为代码强制）**：B2 消费路径的拒收都在代码里
  （`load_spread_model(bound=HOLDOUT_START)`，等于也算越界）。**T259 之前的口径差已闭**：
  T257 实测确认旧预筛入口（`run_backtest.build_costs(research_store=True)`）只做缓存自洽校验、
  不核上界；T259-G3 起正式预筛经 `bt candidate check C910 --b2-freeze <冻结记录 JSON>` 走
  `mt5quant.research.iterate.b2_entry.assemble_b2_prescreen`——与编排器同一装载语义
  （封装/品种/口径/水位严格早于上界/RS6 覆盖自洽全部代码强制），并对**独立冻结记录**
  逐项核对三摘要（模型负载 / 模型+水位 / 整件）、水位三元组与上界；等界、越界、改水位、
  换成另一份自洽快照都在读行情、写预筛 JSON、追加 `candidate_checks` 之前拒绝。
  预筛成本 = 有效模型 spread-only（T260-②③④：薄桶当缺桶、平仓回退有效小时最大 p90、
  装配级三零断言、基准额外滑点 0、声明进/出小时资格门——08 时缺桶或覆盖不足 20 天停在第 6 步）。
  历史复核/引擎路径的 `load_spread_model_cache` 缺省还做「缓存水位 vs 当前 tick 库」四重校验，
  B2 语义（缓存自带水位、无 tick 库随行）只在 research_store 语义下免对照。
- **预筛命令形态（T259-G3；签出模板 §2.6 的 B2 扩展）**：
  `python -B scripts/bt.py candidate check C910 --data-root <研究库根> --ledger <台账 sqlite> --b2-freeze <冻结记录 JSON>`
  ——冻结记录 JSON 由冻结流程产出（`spread_input.freeze_record` 形态：`kind/version/bound/
  symbols.<品种>.{三摘要, watermark}`，与步 6「三个摘要」同口径、逐落点文件 sha 可互核）；
  **不带 `--b2-freeze` 的预筛是通用研究口径**（缺省 slip 0.1、不核上界），不得用于 B2 签出。
- **错快照可检性**：换任一早期文件（哪怕一字节）→ `spread_file_sha256` 变；换水位或模型 →
  `spread_input_sha256` 变 → 成本串变 → 台账身份/重放核对必不一致（T247 已证明只比
  `runs.cost_model_version` 字符串相等不够，须比对串内容来源）。

【失败即停】任一入口读到不同快照、或身份串含不明来源的 sha → 停（找回冻结件原字节，不重算迁就）。

---

## 第三部分：演练中确认的断点与缺口（如实记录；T256 未改代码）

演练用合成件把上面整条链走通（读数见姊妹篇），确认的缺口如下。**T259/T260 处置更新
（2026-12-02 裁决后）**：G2、G3 已代码闭合（见「处置」列）；G1/G4/G5 仍按操作单执行：

| # | 缺口 | 现状与替代 | 处置 |
|---|---|---|---|
| G1 | **没有 CSV → tick 库的入库工具** | 裁决四明示「需现有导入方式或受控的临时转换路径，此处不需要改仓库文件」——操作单步 2 的临时脚本就是这条受控路径；写盘复用 `mt5data.ticks.save_ticks`，物理布局与生产库同约定 | **T259 操作单（非代码阻断）**：U15 到件时把实际用过的转换脚本全文附进冻结记录（脚本不入库）；若将来导入常态化，再立任务收进 `scripts/` 并配测试 |
| G2 | **`build_cost_model.py` 无上界参数** | 演练证实：对含 2026 片的库它照常建出模型（只是该模型在装载端被拒） | **已闭合（T259-G2，代码强制）**：`--b2 --bound-ms` 必经截止门——先核全部品种水位（缺水位/恰等上界/越界片在读行、写缓存前整根退回），见步 4；专用受控数据根仍是操作前提（步 0） |
| G3 | **预筛入口不执行 2023-10-24 上界比对** | T257 逐入口实测确认旧预筛只做缓存自洽四重校验 | **已闭合（T259-G3 + T260-②③④，代码强制）**：`--b2-freeze` 走编排器同一装载语义（bound=HOLDOUT_START）+ 独立冻结记录核对 + 有效模型三零装配 + 声明小时资格门，见步 8 的预筛命令形态；上界仍只限 B2（通用预筛不带 flag、行为不变） |
| G4 | **`tick_watermark` 是被动报告器** | 它只报 `rows/first_msc/last_msc`，不判断上界；拦截逻辑在门脚本（步 3）、构建门（步 4）与消费端 | **T259 操作单（非代码阻断）**：冻结记录必须附门脚本/构建门的实际输出行，A1 对照 |
| G5 | **缓存整份 sha 含 `built_at_utc`** | `spread_file_sha256` 随每次重建变化（model/input 两指纹稳定）；冻结后重跑步 4 会造出「指纹不同但内容等价」的文件，容易被误判为新模型 | **T259 操作单（非代码阻断）**：操作单已写死「冻结后禁重建」；如需重建必须重走步 5–8 全链并出**新版**冻结记录，不得原位覆盖 |

## 边界与 hygiene

本文档不含任何本机绝对路径、账号或服务器名；`<原件目录>`、`<受控数据根>`、`<生产根>`、`<研究库根>`、
`<临时脚本目录>`、`<venv 解释器>`、`<工作树>` 均为占位符。T256 未改任何 `.py`、配置、候选或卡；
未运行真实数据；未联网。
