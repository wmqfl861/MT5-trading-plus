# B2 U15 导入到冻结隔离演练记录（2026-12-02，T256，全合成数据）

- **性质**：隔离演练记录。用**合成双边 tick** 把验源表与操作单
  （`docs/research/b2-u15-verification-and-import-sheet-2026-12-02.md`）的整条链走通一遍：
  导出凭据 → 原件 SHA → 受控转换 → 严格水位 → 纽约 24 小时覆盖 → 薄桶剔除 → 有效小时最大 p90 →
  冻结 → 越界片拒收。**全程未打开任何真实 tick、行情、锁箱段、留出段或生产台账；未连接终端；
  未 `import MetaTrader5`；未运行 `download_ticks.py`；未联网。**
- **演练现场**：`%TEMP%` 下自建目录（下文记 `<临时目录>`，已按确切路径删除，见 §8）。目录结构：
  `<临时目录>/original`（两份合成「终端导出件」）、`<临时目录>/scripts`（生成/转换/门/摘要脚本，不入库）、
  `<临时目录>/work`、`<临时目录>/out`（干净路径）与 `<临时目录>/work_bad`、`<临时目录>/out_bad`
  （越界污染路径）。解释器为仓库 venv Python 3.12.10（pandas 3.0.6 / pyarrow 26.0.0），
  工作目录为工作树根 `t256-u15-import-drill`（`main@3b6a61e`）。
- **对应任务**：T252 预检裁决「U15 之前可安排的任务」表 T256 行——用带 2026 时间戳的合成件演练拒收
  验证边界，无需打开真实锁箱期 tick。

## 1. 合成件设计与导出凭据（模拟件）

合成券商「合成-ExBroke-Server01」（占位名，非真实机构）：XAUUSD，合约 100 oz/手、报价 2 位；
服务器时区声明 **UTC+2（冬）/UTC+3（夏，随美国 DST，2023-03-12 切换）**，服务器午夜 = 纽约 17:00。
两份导出件（模拟终端 tick 历史导出，`;` 分隔，表头 `date;time;bid;ask`，服务器墙钟，每分钟一笔双边报价）：

| 件 | 内容 | 行数 | 字节数 | SHA-256 |
|---|---|---:|---:|---|
| `<原件目录>/XAUUSD_ticks_2023H1.csv` | 2023-01-03 → 2023-03-31（UTC 周一至周五）；纽约 20 时整段无行情（缺桶设计）；纽约 22/23 时只在最后 8 个纽约日历日有行情（薄桶设计）；换日尖峰固定在服务器 00:00 | 81,360 | 3,335,779 | `5a3f9ec0865ee35e39d1f2d9815f1d2b88131984556980affbc1960ce5bc47dd` |
| `<原件目录>/XAUUSD_ticks_extra_2026.csv` | **越界片**：2026-01-05 → 2026-01-09（同一结构） | 6,900 | 282,919 | `f711d9271c8e9d51d4396883c47b8f4f70ca010e1411e00610f59bf4caa04f03` |

设计意图：主件覆盖合格判据的所有分支（覆盖充足的小时、原缺桶小时 20、薄桶小时 22/23、
换日尖峰小时 17）；越界片用于演练 V8 水位门与消费端拒收。点差按纽约小时给常值结构
（NY17 ≈ 1.90 美元 ≈ 相对 10.0 bp，其余 0.26–0.42 美元 ≈ 1.4–2.2 bp），中价 1900 附近确定性小漂移。

## 2. 受控转换（原件 → tick 库布局，临时目录）

生成器（标准库，可复现；真实 U15 时此脚本由转换脚本替代）核心：

```python
import csv, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
UTC = dt.timezone.utc; NY = ZoneInfo("America/New_York")
def server_offset(t):     # 合成券商声明：纽约 EDT → UTC+3，EST → UTC+2
    return dt.timedelta(hours=3 if t.astimezone(NY).dst() else 2)
def gen_rows(start, end, thin_last_ny_dates=8, thin=(22,23), missing=(20,)):
    # 逐 UTC 分钟：跳过周六周日；跳过纽约 20 时（缺桶）；
    # 纽约 22/23 时只保留最后 8 个纽约日历日（薄桶）；bid/ask = mid ∓ spread/2
    ...
def write_csv(path, rows):   # 写服务器墙钟 CSV：date;time;bid;ask
    ...
```

转换脚本（写盘复用项目 `mt5data.ticks.save_ticks`，物理布局与生产库同约定；
`sys.path.insert(0, "<工作树>/src")`）核心：

```python
def server_to_epoch_ms(date_s, time_s):    # 服务器墙钟 → epoch 毫秒（按声明偏移反折）
    naive = dt.datetime.strptime(f"{date_s} {time_s}", "%Y.%m.%d %H:%M:%S.%f")
    off = dt.timedelta(hours=3 if naive.replace(tzinfo=UTC).astimezone(NY).dst() else 2)
    return int((naive - off).replace(tzinfo=UTC).timestamp() * 1000)
# 自检：time_msc 单调不倒退（倒退 SystemExit 拒写）；行数守恒
df = pd.DataFrame(rows)                    # 补 last/volume/flags 六列规范
save_ticks("<临时目录>/work", "XAUUSD", df, server="<合成券商-Server01>", login=0)
```

实际命令形态与读数（干净路径，只转主件）：

```text
<venv 解释器> -I -B <临时目录>/scripts/convert_csv_to_ticks.py <临时目录>/work <原件目录>/XAUUSD_ticks_2023H1.csv
· XAUUSD_ticks_2023H1.csv: 81360 行，首 2023-01-03T00:00:00+00:00 末 2023-03-31T23:59:00+00:00
✓ 写入 <临时目录>/work/ticks/XAUUSD（月分区 + meta.json）；水位 rows=81,360
  first=2023-01-03T00:00:00+00:00 last=2023-03-31T23:59:00+00:00（共 81,360 行输入）
```

行数守恒 81,360 = 81,360；落库为 `2023/01.parquet…2023/03.parquet` 三个月分区 + `meta.json`。

## 3. 水位门与模型构建（干净路径）

水位门（`tick_watermark` 只读月分区元数据；上界 epoch ms `1698105600000` = 2023-10-24 00:00 UTC，
严格小于）：

```text
<venv 解释器> -I -B <临时目录>/scripts/check_watermark_gate.py <临时目录>/work XAUUSD
水位：rows=81,360  first=2023-01-03T00:00:00+00:00  last=2023-03-31T23:59:00+00:00
上界：2023-10-24T00:00:00+00:00（epoch ms 1698105600000，严格小于，等于也算越界）
✓ 通过：末笔严格早于上界（余量 206.0 天）——放行构建            （退出码 0）
```

模型构建：

```text
<venv 解释器> -B scripts/build_cost_model.py --data-root <临时目录>/work --symbols XAUUSD \
    --spread-mode relative --sampling bar_open_m1 --out <临时目录>/out/spread_model.json
· XAUUSD: 81,360 条 tick，逐月流式读取（3 个月分区，口径 bar_open_m1）…
✓ XAUUSD: 23/24 个纽约小时有统计，n_days 最小 6（低于 20 的小时 [22, 23]，回测按 forbid 禁入）
✓ 点差模型缓存已写 <临时目录>/out/spread_model.json（1 品种 / 81,360 条 tick / 口径 relative
  / 采样 bar_open_m1 / version 2 / sha256 a7132fe955f7…）
```

## 4. 模型核对与三个摘要（干净路径）

`load_spread_model(<临时目录>/out/spread_model.json, "XAUUSD", bound=HOLDOUT_START)`
（`HOLDOUT_START` = `2023-10-24T00:00:00`，`src/mt5quant/research/iterate/data.py` 常数）通过。
覆盖表（原始模型，p90 为相对点差；`spread_summary` 口径）：

```text
 NY时  n_days       n       p90    median  thin  可开      |  NY时  n_days      n      p90    median thin 可开
   0      64    3840  0.000168  0.000168  F    T        |    13      64   3840  0.000189  0.000189  F   T
   1      64    3840  0.000158  0.000158  F    T        |    14      64   3840  0.000200  0.000200  F   T
   2      64    3840  0.000147  0.000147  F    T        |    15      64   3840  0.000211  0.000210  F   T
   3      64    3840  0.000137  0.000137  F    T        |    16      64   3840  0.000221  0.000221  F   T
   4      64    3840  0.000137  0.000137  F    T        |    17      64   3840  0.006000  0.005997  F   T
   5      64    3840  0.000158  0.000158  F    T        |    18      64   3840  0.000316  0.000316  F   T
   6      64    3840  0.000179  0.000179  F    T        |    19      64   3840  0.000211  0.000210  F   T
   7      64    3840  0.000189  0.000189  F    T        |    20    None   None         -         -  F   F
   8      64    3840  0.000179  0.000179  F    T        |    21      64   3840  0.000158  0.000158  F   T
   9      64    3840  0.000168  0.000168  F    T        |    22       6    360  0.000179  0.000179  T   F
  10      64    3840  0.000158  0.000158  F    T        |    23       6    360  0.000200  0.000200  T   F
  11      64    3840  0.000158  0.000158  F    T        |
  12      64    3840  0.000179  0.000179  F    T        |
```

读数逐项对上设计意图，也验证了判据行为：

- **换日尖峰实证落在纽约 17 时**（p90 = 0.006000，为全天最大）——服务器午夜经 UTC+2/+3 转换后
  恰为纽约 17:00，V4 的时区/DST 实证核验方法成立（DST 切换日 2023-03-12 前后偏移从 +2h 变 +3h，
  尖峰未漂移，规则自洽）。
- **原缺桶**（完全无统计）= `[20]`（设计：该小时无任何 tick）；`load_spread_model` 的
  `missing_hours_ny = [20, 22, 23]`（min_days=20 口径下薄桶并入缺桶）。
- **薄桶剔除**：`thin_hours_removed = [22, 23]`（n_days 6 < 20，设计为最后 8 个纽约日历日，
  落在小时 22/23 上的实际不同日期数为 6）；`effective_model` 剔除后有效小时 21 个，未触发
  「全薄拒装」。
- **可开小时** 21 个：`[0..19, 21]`；20 禁入（缺桶）、22/23 禁入（薄桶）。
- **回退 p90**（有效小时最大 p90）= `0.006000`（即 NY17 尖峰小时）——缺桶与薄桶小时平仓成本取它，
  薄桶不能按自己的 p90（0.000179/0.000200）平仓。`hour_table` 数组前 6 项
  `[0.000168, 0.000158, 0.000147, 0.000137, 0.000137, 0.000158]`（缺桶小时位填回退值）。
- **纽约 08 时代表性**（预筛代表小时）：覆盖 64 天 ≥ 20；p90(8 时) = 0.000179，
  ÷ 有效小时 p90 中位（0.000179）= **1.000**，÷ 有效小时 p90 最大（0.006000）= **0.030**。
  合成结构里 8 时是普通小时，两比值如实披露给 A1 判代表性。
- **RS6 水位自洽**：`watermark_check = {hour_samples_total: 81360, max_hour_n_days: 64,
  watermark_span_days: 88}`——样本和 81,360 ≤ tick 行数 81,360（bar_open_m1 逐分钟采样恰每分钟
  一笔）；最大小时覆盖 64 ≤ 跨度 88 天。通过。

**三个摘要与成本版本串**（同文件两次独立装载逐位一致）：

```text
模型负载  spread_model_sha256 = a7132fe955f73cc038b9d8ddae8e10af7006697119ab47d24235056bfa9132e7
模型+水位 spread_input_sha256 = 8aa702bfea42164567aa9e30548315d234722ecac592fb32da770a083c056d91
整份文件  spread_file_sha256  = 43e417fcf9ce2a0cf0a890cf021ce93c14c567db2a4918a009e2f24485b1a8f5
cost_version = spread-only(ask-leg full p90 by fill NY hour);swap=0;commission=0;
               extra_slippage=0;thin_hour=missing(no entry,exit at max valid p90);
               spread_sha=8aa702bfea421645;scale=1.0;slip=0.0
```

## 5. 越界片拒收演练（2026 时间戳合成件）

**第一层：转换端水位门**（污染库 = 主件 + 越界片一起转入 `<临时目录>/work_bad`）：

```text
<venv 解释器> -I -B <临时目录>/scripts/convert_csv_to_ticks.py <临时目录>/work_bad <原件目录>/XAUUSD_ticks_2023H1.csv <原件目录>/XAUUSD_ticks_extra_2026.csv
· XAUUSD_ticks_2023H1.csv: 81360 行，首 2023-01-03T00:00:00+00:00 末 2023-03-31T23:59:00+00:00
· XAUUSD_ticks_extra_2026.csv: 6900 行，首 2026-01-05T00:00:00+00:00 末 2026-01-09T23:59:00+00:00
✓ 写入 <临时目录>/work_bad/ticks/XAUUSD（4 个月分区）；rows=88,260 last=2026-01-09T23:59:00+00:00
<venv 解释器> -I -B <临时目录>/scripts/check_watermark_gate.py <临时目录>/work_bad XAUUSD
水位：rows=88,260  first=2023-01-03T00:00:00+00:00  last=2026-01-09T23:59:00+00:00
✗ 拒收：末笔 2026-01-09T23:59:00+00:00 不早于上界——失败即停，不得用该库构建成本模型
                                                          （退出码 2）✔ 拒收生效
```

**第二层（纵深）：消费端 `load_spread_model` 拒收**。为演示「即使跳过门、模型已建出来」的后果，
对污染库照常跑了构建——**构建本身不拒**（`build_cost_model.py` 无上界参数，照常产出缓存
`<临时目录>/out_bad/spread_model.json`，model sha `4d9f5389d3d4…`；且污染片把薄桶小时 22/23 的
n_days 从 6 抬到 11、各小时统计全部变化），随后装载被拒：

```text
✓ SpreadInputError： XAUUSD 的点差缓存 tick 水位到 2026-01-09T23:59:00+00:00，不早于研究上界
  2023-10-24T00:00:00——这份成本输入用了上界之后的行情，拒绝装载（裁决三 C / 裁决四）
```

**结论**：边界成立。带 2026 时间戳的合成件在两处被拒——(a) 转换端水位门（操作单步 3，
程序性强制，退出码 2 即停）；(b) 消费端 `load_spread_model(bound=HOLDOUT_START)`（代码强制，
`SpreadInputError`）。~~污染模型即使被错误构建出来，也进不了任何 B2 消费入口。~~
**勘误（2026-12-02，codex H 线检查裁决一 G3 行；T263-a）**：末句「进不了任何 B2 消费入口」
不成立——当前 `bt candidate check C910`（预筛）经 `run_backtest.build_costs(research_store=True)`
仍可走只做缓存自洽校验、**不核 2023-10-24 上界**的研究库装配路径（缺口 **G3** → T259，P0，
阻断第 7 步）；演练实际证到的是上述 (a)(b) 两道拒收，消费入口的封堵以 T259 落地为准。
同时证实操作单缺口表 **G2**：构建脚本本身不设防，专用受控数据根是必要的程序性前提。

## 6. 冻结步演练（字节同一 + 指纹复验）

```text
cp <临时目录>/out/spread_model.json <临时目录>/out/spread_model_frozen.json
sha256sum <临时目录>/out/spread_model_frozen.json
→ 43e417fcf9ce2a0cf0a890cf021ce93c14c567db2a4918a009e2f24485b1a8f5  （= spread_file_sha256）
load_spread_model(<临时目录>/out/spread_model_frozen.json, "XAUUSD", bound=HOLDOUT_START)
→ input_sha = 8aa702bfea421645…（同）；file_sha = 43e417fcf9ce2a0c…（同）
→ cost_version 同串；spread_summary 同表
```

冻结副本逐位复验通过：三个指纹与 `cost_version` 全部不变（确定性成立）。按操作单步 7，
真实 U15 的冻结件落到四个入口各自读取的 `<数据根>/costs/spread_model.json` 并逐一比文件 sha；
指纹进成本版本串/试次身份的消费点（`evaluator.cost_version` → `round1.trial_identity` →
台账 `runs.cost_model_version`；`bt` B2 重放现算比对）引用现状代码，本演练未改动任何接线。
四入口逐入口的**实际装配值**对照归 T257（验源表步 8 只写核法）。

## 7. 断点/缺口清单（与操作单第三部分同源，演练实证）

1. **G1 无 CSV → tick 库入库工具**：转换走受控临时脚本（本记录 §2 即全文核心），写盘复用
   `save_ticks` 保证物理约定；裁决四明示此处不改仓库文件。真实 U15 时脚本全文附冻结记录。
2. **G2 `build_cost_model.py` 无上界参数**：演练 §5 实证——污染库照常建出模型，拦截只在
   消费端与程序性水位门。替代：专用受控数据根（操作单步 0）+ 强制门（步 3）。
3. **G3 预筛入口不执行上界比对**（代码调研结论，未实测）：预筛经
   `run_backtest.build_costs(research_store=True)` 只做缓存自洽校验（model_sha256/mode/
   bucket_tz/sampling/品种在表），2023-10-24 上界对预筛是程序性约束（冻结前 V8 + A1 对照）。
   逐入口实测归 T257；代码化属接线改动，须独立复审。
4. **G4 `tick_watermark` 是被动报告器**：只报水位不判上界；拦截靠门脚本与消费端。
   冻结记录应附门脚本实际输出行。
5. **G5 缓存整份 sha 含 `built_at_utc`**：重跑步 4 会改变 `spread_file_sha256`
   （model/input 两指纹不变）；操作单已写死冻结后禁重建，重建须重走全链出新版冻结记录。

## 8. 现场清理与边界自查

- 演练结束已删除 `<临时目录>`（`%TEMP%` 下自建的 `t256-u15-drill`，按确切路径整体删除；本文档及
  其它仓库文件一律以 `<临时目录>` 占位，不记本机绝对路径），含全部合成 tick、parquet、缓存与脚本；
  临时目录内无任何真实数据。
- 执行过的命令类别：venv Python（`-I -B`/`-B`）运行自写临时脚本与 `scripts/build_cost_model.py`
  及项目模块（`--data-root`/`--out` 全部指向 `<临时目录>`）；`mkdir`/`cp`/`sha256sum`/`wc`/`ls`
  限于临时目录与工作树只读。未改仓库 `.py`/配置/候选/卡；未 `pip install`；未联网；未连接终端；
  未启动后台任务；未结束任何进程。失败即停分支（步 2 解析错、步 3 退出码 2、步 5 SpreadInputError）
  在演练中以受控方式各触发一次并按预期停住。
