"""B2 迭代线：首轮协议的编排（单进程；只读隔离研究库的**开发视图**）。

一条命令（scripts/research/b2_iterate.py）做下面这些事，顺序固定：

1. 模式与台账（评审 RR2、TS2、裁决五第 10 项）：``mode="real"`` 只走正式台账适配层，拒绝
   影子台账、拒绝 ``rehearse_all``（强制全槽只是彩排开关）、拒绝带合成标记的库；
   ``mode="rehearsal"`` 要求库带 ``synthetic.json`` 标记，并且只有在显式给出
   ``allow_official_in_rehearsal`` 时才允许指向正式台账（避免把彩排误指到生产库）。预算必须
   是首轮的 8，且从台账读，调用方改不了。正式模式下卡号映射必须覆盖**全部可评估名额**，
   缺一个就在任何占位之前拒绝。
2. 开发视图（data.load_dev_view：钉住期望上界、留出段与锁箱段的行不进返回帧）；
   H1 数据资格起点；开发段内容指纹；meta 里的已知数据缺口（折内分段复位的依据）。
3. 点差输入（spread_input.load_spread_model）：tick 水位必须严格早于留出段首根，
   否则拒绝；水位与模型互相核对；只算点差的成本装配**先去薄桶**（build_costs），换日
   禁入窗 ∪ 缺桶小时（薄桶并入）；对装配出的 costs 对象本身断言佣金 / 隔夜费 / 滑点为 0
   （评审 TS1）；24 小时的原始覆盖、剔除、可开小时、回退 p90、指纹进汇总（裁决六 B6）。
4. 先写既往暴露留痕（影子台账的 observed_in_sample；正式台账写进每条运行的
   metrics），再算任何数字。
5. 按预写顺序评估名额：**计算前 reserve**，算完主指标推进到 reached_primary，落结果
   （正式库：run + 三条诊断关卡），completed。中途异常按阶段机处理：未达主检验 → voided
   （名额释放）；已达主检验后的落盘失败 → 停在 reached_primary（续跑时重算、核对后补落
   缺的 run / 关卡，**不**推成 failed；裁决六 A 节"续跑补关卡"）。
6. **续跑与重放**（评审 RR2、TR2）：同一条命令再跑一次——已 completed 的名额重算一遍并与
   台账里存的结果逐项核对（不写行、不占额度；不一致即拒绝）；停在 started /
   reached_primary 的名额（崩溃后）接着算；failed 是终态：按预注册的停止规则，同身份
   不得重跑，命令拒绝并要求人工裁决。正式主检验 N 的起点按正式身份只取一次去重并集
   （不含本轮自己的 run），干净跑 / 续跑 / 重放相同；每个名额的多重检验诊断落台账
   （影子台账 trial_diag 行 / 正式库 B2.diagnostics 关卡），重放时逐项核对。
7. **G0 是推进的必要条件**（评审 TR1、裁决六 B1）：封存、以及"首规格是否达标、要不要
   评估改进规格"都要求本名额与对照的 G0 通过；对照 G0 不过 → 本轮停止推进（不评估候选、
   不递补）；候选 G0 不过 → 不封存、不递补 0.50，其余诊断名额照评估。编排器自己的 G0
   不是正式 G0 的预演（评审 TS3）。
8. 多重检验诊断（DSR(N, V₀) 只用 G3 口径序列；N 的主口径 = 正式主检验 N 起点 + 既往
   暴露 74 + 本轮已用，保守口径把 74 换成 296，两者并列不相加；三部分分别对账）、封存判定
   （首个按预写顺序达标的路由规格；两套收益口径下的开发段标准都报，分歧按裁决六 B8 处理）、
   汇总 JSON。

行数说明（D71）：本模块超过 300 行（约 630 行）——编排的每一步都要有前置检查与留痕（预算、
模式、卡号映射、窗口口径、数据资格、水位、既往暴露、续跑核对、关卡补齐、诊断落盘），加上
汇总 JSON 的装配；拆成更多文件会让"一次运行做了哪几步"不再一目了然。

本模块不读留出段、不碰锁箱、不写 G5；那些只在独立保管方流程里经台账领取凭证
发生。开发段上算出来的一切都是探索证据（裁决三 B、裁决五第 13 项：用来改进策略的
滚动测试结果一律记作探索证据）。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

import mt5quant
from mt5data.sessions import load_session_policy
from mt5quant.backtest.report import data_sha256
from mt5quant.research.iterate import round1 as proto
from mt5quant.research.iterate.data import is_synthetic, load_dev_view, qualified_start
from mt5quant.research.iterate.devview import gaps_list_sha256
from mt5quant.research.iterate.devview_freeze import FreezeError, verify_freeze
from mt5quant.research.iterate.official import code_fingerprint
from mt5quant.research.iterate.evaluator import (
    COST_BASIS,
    EVALUATOR_VERSION,
    build_costs,
    cost_version,
    entry_policy,
    make_spec,
)
from mt5quant.research.iterate.spread_input import load_spread_model, spread_summary
from mt5quant.research.iterate.stats import (
    daily_returns_compounded,
    multiple_testing,
    sharpe_difference,
)
from mt5quant.validation.gates import load_gates, v3_primary_dsr_null_variance

REPO_ROOT = Path(mt5quant.__file__).resolve().parents[2]
SESSIONS_PATH = REPO_ROOT / "config" / "sessions.toml"
WHO = "research subagent (b2-iteration)"
MODES = ("real", "rehearsal")
OFFICIAL_KIND = "official-sqlite"
PRIOR_EXPOSURE_NOTE = (
    "既往暴露（裁决四）：aee36de 的探索在真实历史上评估了 37 个配置（加敏感性 74 次），"
    "用的是 2026 年点差模型与中间价各半的成本口径；唐奇安 20/4、均值回归 20/2σ、"
    "状态→策略路由、买入持有都已暴露。本轮全部名额是既往暴露后的延续开发，"
    "结果不得宣称为未暴露的确认性结果；正式主检验 N 保守计入 B2 暴露增量 74"
    "（保守口径 296 = 同一批行按行内 3 个成本敏感性口径各算一次，并列报告、不相加）。")
G0_NOTE = ("编排器自己的 G0（card_id = slot.slot_id，种子 = crc32(slot_id)；100 个随机探针 + 500 根连续"
           "比对 + 截断 + 静态扫描；T238 之后主仓抽样器补足、run_g0 记 probes / probes_available / "
           "probes_run 并对偏离 fail-closed）只是开发段上的诊断，不是正式 bt gate 的预演：正式 G0 由 bt "
           "对正式卡以 crc32(card.id) 为种子运行、有否决力（bt 侧传 card_id 的接线由主会话另立任务——"
           "此前缺省取 DEFAULT_G0_SEED=0）。推进判定另核实跑 ≥ 100 个有效探针（probes_run ≥ 100；值域"
           "不足如实 shortfall 但不能推进）；封存与改进规格的评估把 G0 通过当必要条件，不换种子求过")
REPLAY_MISMATCH = "同身份重放的结果与台账里存的结果不一致"


class ProtocolError(RuntimeError):
    """协议前置条件不满足（预算、模式、卡号映射、合约规格、续跑核对等）。"""


def code_version(git: dict) -> dict:
    return {"branch": git.get("branch"), "commit": git.get("commit"),
            "dirty_tracked": bool(git.get("dirty"))}


def load_instrument(data_root: str, symbol: str) -> dict:
    """{data_root}/specs/latest.json 里该品种的合约大小与手数上下限（必填，不猜）。"""
    path = os.path.join(str(data_root), "specs", "latest.json")
    if not os.path.exists(path):
        raise ProtocolError(f"研究库没有 specs/latest.json——{symbol} 的 contract_size 无从得知")
    with open(path, encoding="utf-8") as f:
        snap = json.load(f)
    entry = snap.get(symbol)
    if not isinstance(entry, dict):
        raise ProtocolError(f"specs/latest.json 里没有 {symbol}")
    missing = [k for k in ("contract_size", "volume_min", "volume_step", "volume_max")
               if not isinstance(entry.get(k), (int, float))]
    if missing:
        raise ProtocolError(f"{symbol} 的规格缺 {missing}")
    return {k: float(entry[k]) for k in ("contract_size", "volume_min", "volume_step", "volume_max")}


def validate_volume(volume_lots: float, instrument: dict) -> None:
    lo, step, hi = instrument["volume_min"], instrument["volume_step"], instrument["volume_max"]
    steps = round((volume_lots - lo) / step, 9)
    if volume_lots < lo - 1e-12 or volume_lots > hi + 1e-12 or abs(steps - round(steps)) > 1e-6:
        raise ProtocolError(
            f"手数 {volume_lots} 不符合品种手数规则（最小 {lo}、步长 {step}、最大 {hi}）")


def validate_card_map(card_map: dict | None) -> dict:
    """正式模式：卡号映射须覆盖全部可评估名额，每项是 (card_id, card_version)。"""
    if not card_map:
        raise ProtocolError("正式台账的 runs 行必须带正式登记的卡号：缺 card_map（名额→卡号/版本）")
    missing = [s for s in proto.EVALUABLE_SLOTS if s not in card_map]
    if missing:
        raise ProtocolError(f"card_map 没有覆盖全部可评估名额，缺 {missing}——任何占位之前拒绝")
    out = {}
    for slot_id, entry in card_map.items():
        try:
            card_id, version = entry
        except (TypeError, ValueError) as e:
            raise ProtocolError(f"card_map[{slot_id}] 须是 (card_id, card_version)") from e
        if not isinstance(card_id, str) or not card_id or isinstance(version, bool) \
                or not isinstance(version, int) or version < 1:
            raise ProtocolError(f"card_map[{slot_id}] = {entry!r} 非法（card_id 非空串、版本正整数）")
        out[slot_id] = (card_id, int(version))
    return out


def check_mode(mode: str, ledger, rehearse_all: bool, *, synthetic: bool,
               allow_official_in_rehearsal: bool = False) -> None:
    """模式前置条件（任一不符即拒绝，发生在任何计算之前）。"""
    if mode not in MODES:
        raise ProtocolError(f"未知模式 {mode!r}（合法 {MODES}）")
    kind = getattr(ledger, "ledger_kind", "shadow-jsonl")
    if mode == "real":
        if kind != OFFICIAL_KIND:
            raise ProtocolError("真实入口只走正式台账——拒绝影子台账模式")
        if rehearse_all:
            raise ProtocolError("真实入口拒绝强制全槽（rehearse_all 只是彩排开关）")
        if synthetic:
            raise ProtocolError("真实入口拒绝带合成标记的库")
    else:
        if not synthetic:
            raise ProtocolError("彩排模式只跑带 synthetic.json 标记的合成库")
        if kind == OFFICIAL_KIND and not allow_official_in_rehearsal:
            raise ProtocolError(
                "彩排模式指向正式台账须显式确认（--allow-official-in-rehearsal）——拒绝（评审 TS2）")


def assert_spread_only(costs, symbol: str) -> None:
    """对**装配出的 costs 对象本身**断言三个零分项（评审 TS1：只看成交记录加总会漏掉整笔
    被滤掉的成交）：佣金 / 隔夜费 / 滑点全是 0，否则拒绝（COST_BASIS 声称 spread-only）。"""
    rule = costs.swap.rule(symbol)
    slip = costs.slippage_model
    bad = {}
    if float(costs.commission_per_lot(symbol)) != 0.0:
        bad["commission_per_lot"] = float(costs.commission_per_lot(symbol))
    if float(rule.long_per_day) != 0.0 or float(rule.short_per_day) != 0.0:
        bad["swap_per_day"] = [float(rule.long_per_day), float(rule.short_per_day)]
    if float(slip.spread_fraction) != 0.0 or float(slip.fixed_price) != 0.0:
        bad["slippage"] = [float(slip.spread_fraction), float(slip.fixed_price)]
    if slip.event_hours:
        bad["slippage_event_hours"] = sorted(slip.event_hours)
    if bad:
        raise ProtocolError(f"成本口径声称 spread-only，但装配出的 costs 有非零分项 {bad}")


def assert_records_spread_only(slot, out: dict) -> None:
    """成交记录加总的分项（两套成交：测试窗内入场 / 测试窗内仍持仓）也须全 0——与对 costs 对象的
    断言互为印证：记录说有佣金 / 隔夜费 / 滑点而装配说没有，说明哪里错了，拒绝。"""
    keys = ("commission_total", "swap_total", "slippage_total",
            "open_commission_total", "open_swap_total", "open_slippage_total")
    bad = {k: float(out["oos"][k]) for k in keys if k in out["oos"] and abs(float(out["oos"][k])) > 0.0}
    if bad:
        raise ProtocolError(f"{slot.slot_id}：成本口径声称 spread-only，但成交记录里有非零分项 {bad}")


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [_jsonable(v) for v in obj.tolist()]
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        return float(obj) if np.isfinite(obj) else None
    if isinstance(obj, (pd.Timestamp,)):
        return obj.isoformat()
    if isinstance(obj, pd.DataFrame):
        return None                      # 逐 bar 序列不进 JSON（体量）；可由台账重放
    if isinstance(obj, bytes):
        return obj.decode("utf-8", "replace")
    return obj


def _canonical(obj) -> str:
    return json.dumps(_jsonable(obj), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load_known_gaps(data_root: str, symbol: str, timeframe: str, times: pd.Series) -> list:
    """开发视图 meta 的已知数据缺口 [(start, end), …]，换成与 bar 时间同一时区口径；
    只保留与开发段相交的。没有 known_gaps 键 → 空列表；**条目非法 → ProtocolError**
    （第四轮评审 MR1：缺口清单是折内分段复位的唯一依据，读错了的后果是整折不做分段复位、
    跳变进了收益、汇总还说能与正式 G3 对账——fail-closed，与主仓 read_known_gaps 的
    "宁可拒读也不静默丢弃"同一方向）。"""
    from mt5data.quality import read_known_gaps
    try:
        raw = read_known_gaps(data_root, symbol, timeframe)
    except OSError as e:                       # 文件读不出来：按没有键处理（有键时主仓本就返回条目）
        raise ProtocolError(f"{symbol}/{timeframe} 的 known_gaps 读不出来（{type(e).__name__}: {e}）"
                            "——缺口清单是折内分段复位的唯一依据，拒绝猜测") from e
    except ValueError as e:                    # 条目非法：主仓宁可拒读，这里同样拒绝
        raise ProtocolError(f"{symbol}/{timeframe} 的 known_gaps 条目非法（{e}）——拒绝运行"
                            "（不能当成没有缺口：折内分段复位会整折失效）") from e
    out = []
    for g_start, g_end in raw or ():
        s, e = pd.Timestamp(g_start), pd.Timestamp(g_end)
        if times.dt.tz is None:
            s = s.tz_convert("UTC").tz_localize(None) if s.tzinfo is not None else s.tz_localize(None)
            e = e.tz_convert("UTC").tz_localize(None) if e.tzinfo is not None else e.tz_localize(None)
        else:
            s = s.tz_localize("UTC") if s.tzinfo is None else s.tz_convert("UTC")
            e = e.tz_localize("UTC") if e.tzinfo is None else e.tz_convert("UTC")
        if e > times.iloc[0] and s < times.iloc[-1]:
            out.append((s, e))
    return out


FROZEN_SYMBOL = "XAUUSD"                 # 预注册的交易范围（裁决 A1 预审表：冻结交易范围与试次身份）
FROZEN_TIMEFRAME = "H1"
# 本轮组合候选延续的双谱系（裁决 A1 预审表：评审员点 5，空谱系的验收；
# 与组合候选登记 research/candidates/C910.toml 的 continues_families 同一声明）
FROZEN_CONTINUES_FAMILIES = ("H002", "H005")
# 本轮组合候选的登记 id（codex B-2：正式 bt 的 candidate check 与七卡入口
# 对这一个 id 强制"声明 = 冻结双谱系"——空声明/缺族/多族在读行情、占位前拒绝）
FROZEN_COMPOSITE_CANDIDATE = "C910"
FROZEN_SPEC_NOTE = ("trial_identity 固定登记 0.01 手、10000 初资、XAUUSD/H1；真实路径的实跑规格必须与"
                    "登记身份相同，偏离在产生任何足迹（留痕、占位、run）之前拒绝（T240 项 3）")


def check_frozen_spec(symbol: str, timeframe: str, volume_lots: float,
                      initial_capital: float) -> None:
    """真实入口的冻结规格检查（T240 项 3）：品种 / 周期 / 手数 / 本金与登记身份一致——偏离在
    读行情、占位之前拒绝。影子 / 合成路径不受影响（可用别的参数做沙盒）。"""
    if symbol != FROZEN_SYMBOL:
        raise ProtocolError(f"品种 {symbol!r} ≠ 预注册的 {FROZEN_SYMBOL!r}——真实入口拒绝")
    if timeframe.upper() != FROZEN_TIMEFRAME:
        raise ProtocolError(f"周期 {timeframe!r} ≠ 预注册的 {FROZEN_TIMEFRAME!r}——真实入口拒绝")
    if abs(float(volume_lots) - proto.VOLUME_LOTS) > 1e-12:
        raise ProtocolError(f"手数 {volume_lots!r} ≠ 试次身份登记的 {proto.VOLUME_LOTS!r} 手——真实入口拒绝")
    if abs(float(initial_capital) - proto.INITIAL_CAPITAL) > 1e-9:
        raise ProtocolError(f"本金 {initial_capital!r} ≠ 试次身份登记的 {proto.INITIAL_CAPITAL!r}——真实入口拒绝")


def check_frozen_lineage(continues_families) -> tuple:
    """真实入口的冻结双谱系检查（T242/裁决点 5）：本轮组合候选延续 H002、H005
    两个谱系——空声明、漏一族、多一族或元素非法都在读数与占位之前拒绝（与
    check_frozen_spec 同一位点）。返回归一化后的谱系元组。"""
    from mt5quant.research.cards import normalize_continues_families
    try:
        fams = normalize_continues_families(continues_families)
    except ValueError as e:
        raise ProtocolError(f"延续谱系声明非法：{e}——真实入口拒绝（读数、占位之前）") from e
    frozen = set(FROZEN_CONTINUES_FAMILIES)
    if set(fams) != frozen:
        missing = sorted(frozen - set(fams))
        extra = sorted(set(fams) - frozen)
        raise ProtocolError(
            f"延续谱系声明 {list(fams) or '（空）'} ≠ 本轮组合候选冻结的双谱系 "
            f"{list(FROZEN_CONTINUES_FAMILIES)}"
            + (f"——漏 {missing}" if missing else "")
            + (f"——多 {extra}" if extra else "")
            + "——空声明或漏一族在读数与占位之前拒绝（裁决点 5，fail-closed）")
    return fams


def run_round1(*, data_root: str, ledger, sessions_path: str, out_path: str | None = None,
               log=print, git: dict, symbol: str = "XAUUSD", timeframe: str = "H1",
               volume_lots: float = proto.VOLUME_LOTS,
               initial_capital: float = proto.INITIAL_CAPITAL,
               probes: int = proto.G0_PROBES, rehearse_all: bool = False,
               card_map: dict | None = None, mode: str = "real",
               allow_official_in_rehearsal: bool = False,
               continues_families=None, frozen_view: str | None = None) -> dict:
    """跑首轮协议。ledger 是 TrialGate（影子或正式适配层），已由调用方打开。
    continues_families：组合候选延续的谱系声明（与候选登记同一声明；真实入口
    在冻结规格检查同一处核它，并把双谱系传进正式 N 的起点）。
    frozen_view：freeze.json 路径（T241 / 评审员点 3）——真实入口必须带；在读行情、占位之前核对
    视图内容 sha256、规范化缺口清单 sha256、逐折表（与日历）工件 sha256，不符即拒绝。"""
    t_start = time.perf_counter()
    if mode == "real":
        # T240 项 3：在读行情、占位之前核冻结规格；T241-b A-5：真实入口强制带冻结件
        check_frozen_spec(symbol, timeframe, volume_lots, initial_capital)
        fams = check_frozen_lineage(continues_families)   # T242/裁决点 5：空声明或漏一族在这里拒绝
        if not frozen_view:
            raise ProtocolError("真实入口必须带 --frozen-view（冻结件位于 --data-root 内）"
                                "——拒绝运行")
    else:
        # 彩排/沙盒：不核冻结值（可用别的谱系做沙盒），但声明原样进 N 起点
        from mt5quant.research.cards import normalize_continues_families
        fams = normalize_continues_families(continues_families)
    check_mode(mode, ledger, rehearse_all, synthetic=is_synthetic(data_root),
               allow_official_in_rehearsal=allow_official_in_rehearsal)
    if ledger.budget() != proto.TRIAL_BUDGET:
        raise ProtocolError(
            f"台账预算 {ledger.budget()} ≠ 首轮预注册的 {proto.TRIAL_BUDGET}——拒绝运行")
    frozen = None                       # T241：冻结核对在读任何行情、任何占位之前
    if frozen_view:
        try:
            # T241-b A-5：核到**实际要读的视图**（--data-root）——冻结件必须就在该目录内，
            # 且核该目录的 parquet 字节 SHA 与 meta 缺口端点 SHA，防"验 A 目录、运行 B 目录"
            frozen = verify_freeze(frozen_view, view_dir=data_root)
        except FreezeError as e:
            raise ProtocolError(f"frozen-view 冻结核对失败：{e}") from e
        if (symbol, timeframe.upper()) != (frozen["symbol"], frozen["timeframe"]):
            raise ProtocolError(f"frozen-view 冻结的是 {frozen['symbol']}/{frozen['timeframe']}，"
                                f"请求却是 {symbol}/{timeframe}——拒绝")
        log(f"[frozen-view] 冻结核对通过：视图 {frozen['view']['content_sha256'][:16]}…、"
            f"缺口清单 {frozen['gaps']['sha256'][:16]}…（{frozen['gaps']['count']} 段）、"
            f"逐折表 {frozen['folds']['sha256'][:16]}…（冻结于 {frozen['freeze_utc']}）")
    is_official = getattr(ledger, "ledger_kind", "shadow-jsonl") == OFFICIAL_KIND
    cards = validate_card_map(card_map) if is_official else (card_map or {})
    cfg, gates_hash = load_gates()                    # 只读；冻结指纹由 load_gates 核对
    if (int(cfg.train_months_hourly), int(cfg.test_months_hourly)) != (
            proto.TRAIN_MONTHS, proto.TEST_MONTHS):
        raise ProtocolError(
            "gates.toml [g3] 的 H1 滚动口径与协议常量不符——拒绝运行（窗口只有一个来源）")

    # 1) 开发视图与数据资格
    view = load_dev_view(data_root, symbol, timeframe, expect_synthetic=(mode == "rehearsal"))
    times_all = pd.to_datetime(view.bars["time"])
    q_start, q_info = qualified_start(times_all)
    bars = view.bars[times_all >= q_start].reset_index(drop=True)
    data_sha = data_sha256(bars)
    times = pd.to_datetime(bars["time"])
    known_gaps = load_known_gaps(data_root, symbol, timeframe, times)
    gaps_sha = gaps_list_sha256(known_gaps)     # T241：规范化缺口清单 sha（进试次身份）
    if frozen is not None and frozen["gaps"]["sha256"] != gaps_sha:
        raise ProtocolError(
            f"frozen-view：本库 meta 的 known_gaps 与冻结清单不符（冻结 "
            f"{frozen['gaps']['sha256'][:16]}… ≠ 现算 {gaps_sha[:16]}…）——拒绝运行")
    n_folds_expected = len(proto.plan_monthly_windows(times))
    log(f"[{mode}] 开发视图：{len(bars)} 根 [{times.iloc[0]} → {times.iloc[-1]}]（H1 资格起点 "
        f"{q_start.date()}，剔除 {q_info['excluded_years']}）；上界 {view.holdout_start}；"
        f"折数 {n_folds_expected}；已知数据缺口 {len(known_gaps)} 处（清单 sha {gaps_sha[:16]}…）；"
        f"留出段/锁箱段未读")

    # 2) 点差输入（R3）与成本装配（先去薄桶，RS5 / 裁决五）
    spread_path = os.path.join(data_root, "costs", "spread_model.json")
    spread_model, spread_info = load_spread_model(spread_path, symbol, bound=view.holdout_start)
    costs = build_costs(spread_model, symbol)            # 内部先去薄桶：costs.spread 是有效模型
    assert_spread_only(costs, symbol)                    # 评审 TS1：对 costs 对象本身断言
    spread_table = spread_summary(spread_model, spread_info, symbol)
    policy = entry_policy(load_session_policy(sessions_path), symbol, costs.spread)
    cost_ver = cost_version(spread_info)
    instrument = load_instrument(data_root, symbol)
    validate_volume(volume_lots, instrument)
    spec = make_spec(None, symbol=symbol, timeframe=timeframe,
                     contract_size=instrument["contract_size"], volume_lots=volume_lots,
                     initial_capital=initial_capital, session_policy=policy)
    log(f"点差输入：tick {_ms(spread_info['tick_first_utc'])} → {_ms(spread_info['tick_last_utc'])}"
        f"（早于 {_ms(spread_info['bound'])}），缺桶小时 {spread_info['missing_hours_ny']}，"
        f"薄桶小时 {spread_info['thin_hours_ny']}（并入禁入；平仓取有效小时最大 p90）；"
        f"成本口径：{COST_BASIS}")

    # 3) 既往暴露留痕先于任何数字
    strategy_sha = code_fingerprint(REPO_ROOT)
    observed = {"who": WHO, "code_version": code_version(git), "symbol": symbol,
                "segment": f"dev [{times.iloc[0].isoformat()} → {view.holdout_start.isoformat()})",
                "metrics_seen": ["g0", "rolling_oos", "pressure", "state_profile"],
                "note": PRIOR_EXPOSURE_NOTE}
    if hasattr(ledger, "append_observed_in_sample"):
        ledger.append_observed_in_sample(**observed)
    # 正式主检验 N 的起点：按正式身份只取一次去重并集，不含本轮自己的 run（评审 TR2）；
    # T242：编排器把候选声明的双谱系传进去（修复此前漏传导致 lineage_n_dedup=0 的调用）
    n_outside = (ledger.primary_n_outside_round(fams) if hasattr(ledger, "primary_n_outside_round")
                 else {"n": 0, "project_n_dedup_rounds": 0, "lineage_n_dedup": 0,
                       "lineage_rounds_intersection": 0,
                       "continues_families": list(fams or ()),
                       "this_round_dedup_runs": 0})
    n0 = int(n_outside["n"])

    # 4) 逐名额：reserve → （续跑/重放分支）→ 评估 → reached_primary → 落结果 + 关卡 → completed
    results: dict[str, dict] = {}
    runs: dict[str, int] = {}
    replayed: list[str] = []
    resumed: list[str] = []
    stopped: dict = {}

    def slot_key(slot, ident) -> str:
        return cards[slot.slot_id][0] if is_official else ident["trial_key"]

    def payload_of(slot, ident, out):
        return _slot_payload(slot, ident, out, data_sha, cost_ver, strategy_sha, gates_hash,
                             instrument, symbol, timeframe, initial_capital, volume_lots)

    def finish_out(out, rid, ident, payload, replay: bool) -> None:
        out["identity"] = payload["identity"]
        out["reservation"] = {"reservation_id": rid, "trial_key": ident["trial_key"]}
        out["payload"] = payload

    def record(slot, out, rid, ident) -> None:
        payload = payload_of(slot, ident, out)
        finish_out(out, rid, ident, payload, replay=False)
        if is_official:
            card_id, version = cards[slot.slot_id]
            if not ledger.has_run(card_id):
                run_id = ledger.record_run(
                    card_id=card_id, card_version=version,
                    strategy=f"{slot.strategy_cls.__module__}:{slot.strategy_cls.__name__}",
                    params=slot.params, symbol=symbol, timeframe=timeframe,
                    data_first=times.iloc[0].isoformat(), data_last=times.iloc[-1].isoformat(),
                    data_sha256=data_sha, engine_version=EVALUATOR_VERSION,
                    cost_model_version=cost_ver, gates_hash=gates_hash, metrics=payload,
                    strategy_sha=strategy_sha)
                runs[slot.slot_id] = run_id
            else:                                   # run 已在（中断后续跑）：只核对不重写
                run_id = ledger.run_id_of(card_id)
                runs[slot.slot_id] = run_id
                if _canonical(ledger.stored_payload(card_id)) != _canonical(payload):
                    raise ProtocolError(f"{slot.slot_id}：{REPLAY_MISMATCH}（续跑补落的核对）")
            write_gates(slot, out, run_id)         # 诊断性的关卡行；缺哪条补哪条（裁决六 A 节）
        else:
            if ledger.stored_payload(ident["trial_key"]) is None:
                ledger.record_trial(rid, payload)
            elif _canonical(ledger.stored_payload(ident["trial_key"])) != _canonical(payload):
                raise ProtocolError(f"{slot.slot_id}：{REPLAY_MISMATCH}（续跑补落的核对）")
        ledger.advance(rid, "completed")
        results[slot.slot_id] = out
        m = out["oos"]
        log(f"  [{ledger.used()}/{ledger.budget()}] {slot.slot_id:<20} 滚动测试净值(B2 口径) "
            f"{m['total_return']:+.4f} 夏普 {_f(m['sharpe'])} G0 {'过' if out['g0']['passed'] else '不过'} "
            f"（G0 {out['timings'].get('g0_s')}s，折 {out['timings'].get('folds_s')}s）")

    def write_gates(slot, out, run_id: int) -> None:
        """诊断关卡（不是正式 V3 判决；正式判决由 bt 对正式卡运行）：B2.g0、B2.dev_segment 在落结果
        时写，已存在的原样保留（不重录、不改写）——run 落盘后、关卡写全前中断的续跑由此补齐；
        B2.diagnostics 在收尾时写（write_diags）。"""
        existing = ledger.gates_of(run_id)
        if "B2.g0" not in existing:
            ledger.record_gate(run_id, "B2.g0", bool(out["g0"]["passed"]), out["g0"])
        if "B2.dev_segment" not in existing:
            dev = _dev_standard(out, results.get(proto.NO_ROUTE))
            ledger.record_gate(run_id, "B2.dev_segment", dev["passed"], dev)

    def run_slot(slot) -> None:
        ident = proto.trial_identity(slot, strategy_sha=strategy_sha, data_sha256=data_sha,
                                     cost_version=cost_ver, gaps_sha256=gaps_sha)
        prior = ledger.reservation(ident["trial_key"])          # 这次命令之前台账里的状态
        stage = None if prior is None else str(prior["stage"])
        if stage == "voided":                                   # 未达主检验的取消：名额已释放，当作新试次
            stage = None
        res = ledger.reserve(ident["trial_key"], identity_digest=ident["trial_key"][:16])
        rid = int(res["reservation_id"])
        if stage == "failed":                      # 终态：预注册的停止规则，不重跑同身份
            raise ProtocolError(
                f"名额 {slot.slot_id} 的同身份试次已是 failed（终态）——按预注册停止规则不得重跑；"
                "需要人工裁决（新身份 = 新代码/新数据/新成本，且占新额度）")
        if stage == "completed":                   # 同身份重放：重算核对，不写行、不占额度
            out = proto.evaluate_slot(slot, bars, spec, costs, spread_model, symbol, probes=probes,
                                      known_gaps=known_gaps)
            assert_records_spread_only(slot, out)
            payload = payload_of(slot, ident, out)
            stored = (ledger.stored_payload(cards[slot.slot_id][0]) if is_official
                      else ledger.stored_payload(ident["trial_key"]))
            if stored is None or _canonical(stored) != _canonical(payload):
                raise ProtocolError(f"{slot.slot_id}：{REPLAY_MISMATCH}")
            finish_out(out, rid, ident, payload, replay=True)
            out["replayed"] = True
            results[slot.slot_id] = out
            replayed.append(slot.slot_id)
            if is_official:                        # 关卡缺行也在这里补齐（续跑补关卡）
                write_gates(slot, out, ledger.run_id_of(cards[slot.slot_id][0]))
            log(f"  [重放核对一致] {slot.slot_id}")
            return
        if stage in ("started", "reached_primary"):
            resumed.append(slot.slot_id)
        reached = stage == "reached_primary"
        try:
            out = proto.evaluate_slot(slot, bars, spec, costs, spread_model, symbol, probes=probes,
                                      known_gaps=known_gaps)
            assert_records_spread_only(slot, out)
            reached = True
            ledger.advance(rid, "reached_primary")
            record(slot, out, rid, ident)
        except Exception:
            try:                      # 未达主检验 → voided（释放名额）；已达主检验 → 停在
                if not reached:       # reached_primary，续跑补落，不推 failed（评审 RR2）
                    ledger.advance(rid, "voided")
            except Exception as e:    # noqa: BLE001 —— 留痕失败不掩盖原始异常
                log(f"  阶段留痕失败（{type(e).__name__}: {e}）")
            raise

    def standard(slot_id: str) -> dict:
        """本名额的开发段标准（含 G0 必要条件；对照未评估时只报净收益）。"""
        if slot_id not in results:
            return {"passed": False, "g0_passed": False, "net_return_positive": False,
                    "daily_sharpe_diff_vs_no_route": None, "series": "oos_series"}
        return _dev_standard(results[slot_id], results.get(proto.NO_ROUTE))

    def write_diags(diags: dict) -> None:
        """诊断落盘与核对（评审 TR2）：没写过 → 写（影子台账 trial_diag 行 / 正式库
        B2.diagnostics 关卡）；写过（重放 / 续跑）→ 与重算的逐项核对，不一致即拒绝。"""
        from mt5quant.research.iterate.official import DIAG_GATE
        for sid, diag in diags.items():
            stored, where = None, None
            if is_official:
                card_id = cards[sid][0]
                stored, where = ledger.stored_diag(card_id), card_id
            else:
                key = results[sid]["payload"]["trial_key"]
                stored, where = ledger.stored_diag(key), key[:12]
            if stored is None:
                if is_official:
                    run_id = runs.get(sid) or ledger.run_id_of(cards[sid][0])
                    ledger.record_gate(run_id, DIAG_GATE, True, diag)
                else:
                    ledger.record_diag(results[sid]["payload"]["trial_key"], diag)
            elif _canonical(stored) != _canonical(diag):
                raise ProtocolError(
                    f"{sid}：重放的多重检验诊断（N 的组成或 DSR）与台账里存的不一致（{where}）")

    order = proto.evaluation_order(include_improvement=False)
    for slot in order:
        run_slot(slot)
        if slot.slot_id == proto.NO_ROUTE and not results[slot.slot_id]["g0"]["passed"]:
            stopped = {"reason": "g0_failed:no_route",         # 对照无效：整轮停止推进
                       "detail": "无路由对照的 G0 没过——开发段标准无从比较，停止推进（不评估候选、不递补）"}
            break
        if slot.slot_id == proto.ROUTING_FIRST:
            # T240 项 4：通用 passed 只看违规——实跑少于 100 个有效探针也视为 G0 不过
            g0_not_ok = (not results[slot.slot_id]["g0"]["passed"])
            if int(results[slot.slot_id]["g0"].get("probes_run", 0)) < proto.G0_PROBES:
                g0_not_ok = True
            if g0_not_ok:
                stopped = {"reason": "g0_failed:route_er035",   # 候选 G0 失败：不封存、不递补 0.50
                           "detail": "首规格的 G0 没过——不封存、不递补改进规格（裁决六 B1）；其余诊断名额照评估"}
            elif not standard(proto.ROUTING_FIRST)["passed"]:
                run_slot(proto.SLOT_BY_ID[proto.ROUTING_IMPROVEMENT])
    if rehearse_all and proto.ROUTING_IMPROVEMENT not in results and stopped.get("reason") != "g0_failed:no_route":
        run_slot(proto.SLOT_BY_ID[proto.ROUTING_IMPROVEMENT])

    # 5) 多重检验诊断（G3 口径序列）、封存判定、汇总
    used = int(ledger.used())
    # codex B-3（裁决 2026-12-01）：两列 N——判定列 N_j = 并集 + 296 + u、
    # 披露列 N_d = 并集 + 74 + u（并集 = primary_composition 的跨轮 ∪ 两族
    # 轮外成功研究身份；u = 本轮非 voided 占位数；N_eff = max(2, N)）。
    # 14（成本口径版本数）不作乘数，74 与 296 不叠加；两列各报 DSR，结论
    # 分歧按 N_j 判。
    n_judgment = max(2, n0 + proto.PRIOR_EXPOSURE_CONSERVATIVE_N + used)
    n_disclosure = max(2, n0 + proto.PRIOR_EXPOSURE_N + used)
    series_b2 = {k: v["oos_series"] for k, v in results.items()}
    series_g3 = {k: v["oos_series_g3"]["ret"].to_numpy() for k, v in results.items()}
    mt = multiple_testing(series_g3, n_trials=n_judgment)
    mt_disclosure = multiple_testing(series_g3, n_trials=n_disclosure)
    diags: dict[str, dict] = {}
    for k, v in results.items():
        dsr_j = v3_primary_dsr_null_variance(series_g3[k], n_trials=n_judgment, cfg=cfg)
        dsr_d = v3_primary_dsr_null_variance(series_g3[k], n_trials=n_disclosure, cfg=cfg)
        dev_b2 = _dev_standard(v, results.get(proto.NO_ROUTE))
        dev_g3 = _dev_standard(v, results.get(proto.NO_ROUTE), series_key="oos_series_g3")
        v["diagnostic"] = {
            "dsr_v0_judgment": dsr_j, "dsr_v0_disclosure": dsr_d,
            "n_trials_judgment": n_judgment, "n_trials_disclosure": n_disclosure,
            "formal_primary_n_outside_round": n0,
            "dsr_series_convention": "g3(equity pct_change, stitched)",
            "sharpe_diff_vs_no_route": (None if k == proto.NO_ROUTE else
                                        sharpe_difference(series_b2[k], series_b2[proto.NO_ROUTE])),
            "sharpe_diff_vs_no_route_g3": (None if k == proto.NO_ROUTE else sharpe_difference(
                v["oos_series_g3"], results[proto.NO_ROUTE]["oos_series_g3"],
                daily=daily_returns_compounded)),
            "dev_standard": dev_b2, "dev_standard_g3": dev_g3,
            "dev_standard_agrees_across_conventions": dev_b2["passed"] == dev_g3["passed"],
            "cost_x15_positive_expectancy": v["pressure"]["x1.5"]["expectancy_per_trade"],
            "delay_1_bar_net_positive": v["pressure"]["delay"]["net_total"] > 0
            if v["pressure"]["delay"]["trades"] else None,
            # 正式规则（裁决六 A8）：实际有成交且全部为多头 → 须以夏普胜过同期买入持有；零成交不算
            "buyhold_excess": ((v["oos"]["sharpe"] > results["buy_hold"]["oos"]["sharpe"])
                               if v["pure_long"] and "buy_hold" in results
                               and v["oos"]["sharpe"] is not None
                               and results["buy_hold"]["oos"]["sharpe"] is not None else None)}
        diags[k] = _diag_record(v)
    write_diags(diags)
    sealed = None
    if not str(stopped.get("reason") or "").startswith("g0_failed"):   # 第四轮评审 S3：G0 失败
        for sid in (proto.ROUTING_FIRST, proto.ROUTING_IMPROVEMENT):   # 停止推进后不递补、也不封存
            if sid in results and standard(sid)["passed"]:
                sealed = sid
                break
    disagreements = sorted(k for k, v in results.items()
                           if k != proto.NO_ROUTE and not v["diagnostic"]["dev_standard_agrees_across_conventions"])
    gaps_in_folds = any(f["post_gap_segments"] > 0 for v in results.values() for f in v["folds"])
    summary = {
        "protocol": proto.PROTOCOL_VERSION, "mode": mode, "code_version": code_version(git),
        "evaluator_version": EVALUATOR_VERSION, "cost_basis": COST_BASIS,
        "return_conventions": {
            "b2": "delta_equity / initial_capital (fixed-lot development comparison; dev standard; daily sum)",
            "g3": "equity pct_change stitched via the same pandas call as bt (formal G3; all DSR/V3-labelled "
                  "diagnostics; daily returns compounded for its dev-standard column)"},
        "prior_exposure": {"note": PRIOR_EXPOSURE_NOTE,
                           "n_increment_disclosure": proto.PRIOR_EXPOSURE_N,
                           "n_increment_judgment": proto.PRIOR_EXPOSURE_CONSERVATIVE_N,
                           "formal_primary_n_outside_round": {
                               k: n_outside[k] for k in ("n", "project_n_dedup_rounds", "lineage_n_dedup")},
                           "continues_families": list(n_outside.get("continues_families") or []),
                           "lineage_rounds_intersection": int(
                               n_outside.get("lineage_rounds_intersection", 0)),
                           "this_round_dedup_runs_at_start": int(n_outside.get("this_round_dedup_runs", 0)),
                           "this_round_non_voided": used, "not_stacked": True,
                           "n_columns_note": ("判定列 N_j = 并集 + 296 + u；披露列 N_d = 并集 + 74 + u；"
                                              "14 不作乘数、74 与 296 不叠加；两列各报 DSR，"
                                              "结论分歧按 N_j 判（codex B-3）"),
                           "n_trials_judgment": n_judgment, "n_trials_disclosure": n_disclosure,
                           "n_eff_judgment": max(2, n_judgment),
                           "n_eff_disclosure": max(2, n_disclosure)},
        "data": {**view.describe(), "rows_used": int(len(bars)), "data_sha256": data_sha,
                 "qualification": q_info,
                 "known_gaps": [[a.isoformat(), b.isoformat()] for a, b in known_gaps],
                 "known_gaps_count": len(known_gaps), "known_gaps_sha256": gaps_sha,
                 "frozen_view": bool(frozen)},
        "spread_input": spread_info, "spread_table": spread_table, "instrument": instrument,
        "volume_lots": volume_lots, "initial_capital": initial_capital,
        "windows": {"train_months": proto.TRAIN_MONTHS, "test_months": proto.TEST_MONTHS,
                    "step_months": proto.TEST_MONTHS, "probes": probes,
                    "n_folds": n_folds_expected,
                    "list": proto.window_table(proto.plan_monthly_windows(times)),
                    "gates_hash": gates_hash},
        "g0_note": G0_NOTE,
        "g0_coverage": {k: v["g0"].get("coverage") for k, v in results.items()},
        "g0_failed_slots": sorted(k for k, v in results.items() if not v["g0"]["passed"]),
        "ledger": {"kind": getattr(ledger, "ledger_kind", "shadow-jsonl"),
                   "round_id": getattr(ledger, "round_id", None), "budget": ledger.budget(),
                   "used": used, "remaining": ledger.remaining(),
                   "holdout_claims": len(ledger.claims()) if hasattr(ledger, "claims") else 0,
                   "g5_uses": 0, "lockbox_reads": 0,
                   "replayed_slots": replayed, "resumed_slots": resumed},
        "card_map": {k: list(v) for k, v in cards.items()} if cards else None,
        "slots": results, "runs": runs, "multiple_testing": mt,
        "multiple_testing_disclosure": mt_disclosure,
        "reconciliation_with_formal_g3": {
            "applicable": not gaps_in_folds,
            "note": ("无折内缺口：G3 口径的逐折序列与正式 run_g3 的分段是同一个 pandas 调用；"
                     "有折内缺口时 B2 分段复位，不能与正式 G3 逐位对账") if not gaps_in_folds else
                    ("有折内缺口：这些折按缺口分段复位，G3 口径序列不与正式 run_g3 对账")},
        "decision": {"sealed_routing_spec": sealed,
                     "improvement_evaluated": proto.ROUTING_IMPROVEMENT in results,
                     "rehearse_all": rehearse_all,
                     "stopped": stopped or None,
                     "convention_disagreements": disagreements,
                     "convention_rule": "B2 失败 / G3 通过 → 按 B2 失败走预写顺序；B2 通过 / G3 失败 → "
                                        "保留封存结果与分歧标记，不改分母、不重选（裁决六 B8）",
                     "sealing_rule": "first routing spec in pre-written order (0.35 then 0.50) passing the "
                                     "dev standard with its own and the control's G0 passed; improvement only "
                                     "if first fails its dev standard with G0 passed; no sealing once a G0 "
                                     "failure stopped the routing line (review round 4, S3)"},
        "elapsed_s": round(time.perf_counter() - t_start, 3)}
    summary = _jsonable(summary)
    tail = (f"预算 {used}/{ledger.budget()}；重放 {len(replayed)}、续跑 {len(resumed)}；封存 {sealed}；"
            f"停止 {stopped or '无'}；N 判定 {n_judgment} / 披露 {n_disclosure}；"
            f"留出段领取 {summary['ledger']['holdout_claims']}；G5 0；耗时 {summary['elapsed_s']}s")
    if out_path:
        d = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(d, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=1)
        log(f"汇总 → {os.path.basename(out_path)}；{tail}")
    else:
        log(f"汇总（未落文件）；{tail}")
    return summary


def _diag_record(v: dict) -> dict:
    d = v["diagnostic"]
    return {"n_trials_judgment": d["n_trials_judgment"],
            "n_trials_disclosure": d["n_trials_disclosure"],
            "formal_primary_n_outside_round": d["formal_primary_n_outside_round"],
            "dsr_v0_judgment": d["dsr_v0_judgment"],
            "dsr_v0_disclosure": d["dsr_v0_disclosure"],
            "n_oos": int(v["oos_g3"]["bars"]), "sharpe_g3": v["oos_g3"]["sharpe_g3"]}


def _dev_standard(out: dict, control: dict | None, *, series_key: str = "oos_series") -> dict:
    """裁决三 E（开发段）+ 评审 TR1：扣点差净收益 > 0、相对无路由对照的日净夏普差 > 0，
    **且**本名额与对照的 G0 都通过（G0 是推进的必要条件）。缺省用 B2 口径序列（固定手数的
    开发比较口径，日收益按日求和）；series_key="oos_series_g3" 时用正式 G3 口径（日收益按日
    复合），只作对账与分歧报告。两个不等式都是严格的。"""
    g0_ok = bool(out["g0"]["passed"]) and (control is None or bool(control["g0"]["passed"]))
    # T240 项 4：通用 passed 只看违规，值域不足时可能实跑少于 100 仍为绿——推进判定另核
    # 实跑至少 100（probes_run ≥ G0_PROBES）；值域不足如实 shortfall，但不能推进。
    if int(out["g0"].get("probes_run", 0)) < proto.G0_PROBES:
        g0_ok = False
    if series_key == "oos_series":
        net_positive = out["oos"]["total_return"] > 0
        daily = None
    else:
        net_positive = out["oos_g3"]["total_return_g3"] > 0
        daily = daily_returns_compounded
    diff = None
    if control is not None:
        kw = {} if daily is None else {"daily": daily}
        diff = sharpe_difference(out[series_key], control[series_key], **kw)["difference"]
    passed = bool(g0_ok and net_positive and diff is not None and diff > 0)
    return {"g0_passed": g0_ok, "net_return_positive": bool(net_positive), "series": series_key,
            "daily_sharpe_diff_vs_no_route": diff, "passed": passed,
            "note": ("对照尚未评估时只报净收益" if control is None else "")
                   + ("" if g0_ok else "；G0 没过——不推进")}


def _slot_payload(slot, ident, out, data_sha, cost_ver, strategy_sha, gates_hash, instrument,
                  symbol, timeframe, initial_capital, volume_lots) -> dict:
    """落进台账的结果（影子台账的 trial 行 / 正式台账 runs 行的 metrics）。"""
    return {"slot": slot.describe(), "identity": dict(ident["identity"]),
            "trial_key": ident["trial_key"], "g0": out["g0"],
            "oos": out["oos"], "oos_g3": out["oos_g3"], "n_folds": out["n_folds"],
            "pressure": out["pressure"], "folds": out["folds"],
            "g3_reconciliation_not_applicable": bool(out.get("g3_reconciliation_not_applicable")),
            "segments_total": out["segments_total"],
            "state_profile": out.get("state_profile"), "pure_long": out["pure_long"],
            "prior_exposure": PRIOR_EXPOSURE_NOTE, "all_dev_numbers_are_exploratory": True,
            "data_sha256": data_sha, "cost_model_version": cost_ver,
            "strategy_sha": strategy_sha, "gates_hash": gates_hash,
            "instrument": instrument, "volume_lots": volume_lots,
            "initial_capital": initial_capital, "symbol": symbol, "timeframe": timeframe}


def _ms(iso: str) -> str:
    return iso[:19].replace("T", " ")


def _f(x) -> str:
    return "—" if x is None else f"{x:+.2f}"
