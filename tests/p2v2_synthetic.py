"""T237-1：P2 决策系统 v2 离线工程的研究侧合成样例与可重放夹具。

规格：docs/research/t237-p2-offline-engineering-spec-2026-12-01.md §11（实现
任务书）。本模块是**纯函数生成器 + 夹具装配**，只服务 tests/ 下的 T237-1/2/4
测试——不读任何真实行情（parquet/sqlite/csv/tick 一律不碰）、不联网、不
import MetaTrader5；模型全部手写，不经任何拟合（规格 §11"不要做的事"）。

内容（对应规格 §11 交付物清单）：
1. 合成行情生成器：固定种子常量、synth_* 纯函数——单品种 XAUUSD、H1、
   UTC、唯一有序、逐根合法（OHLC 关系 + 逐小时连续，无缺口）；含 ATR14
   与 2,000 根排名的就绪边界（第 2,013 根首次可能有排名、第 2,100 根已
   就绪——用例 5(i)）；价格路径按确定性分段工程出局面/动作触发（固定
   种子的随机成分只分流到 tick_volume 等不影响决策的列）。
2. 基准样例（用例 7）：触发表、决策时点表（全部候选各一行 + 恰一行
   最终决定——决定列留"待适配器"，由 T237-4 填）、信号序列（V1 旧卡
   锚）、模型文件（经 artifact.save_model，文件名 = SHA-256）、装配指纹
   （experiment_fingerprint）；regenerate_all() 重生成两次逐字节相同。
3. 用例 1 的三份模型变体（甲/乙/丙）：只在 S1:A3 一格的 p_win/p_loss
   不同（p_time 同为 .07），各带自己的 SHA；规格的手算期望
   .1705/.2605/.0505R 由 case1_expectations() 提供。
4. 小/中/大 D* 接口夹具（d_star_interface）：**仅接口尺寸样例，不授予
   任何日数区间的产品资格**（裁决⑦）。
5. 用例 5(ii)(iii)(iv) 与用例 8 的占位变体夹具：合格时点的特征提供者
   故障注入场景、非法 OHLC 样例、预热样例、待入场占位报价（两个边际
   与无条件下界两种形态——适配器不得相乘）、不同入场规则的同向占位
   动作对（演示同向择优非零）。

**接口约定（T237-2 如何消费）**：决策适配器只消费本模块产出的候选行
（quote dict，字段见 build_timepoint_table）。行内概率与 ev_lower 由现有
v1 代码（ProbTable.lookup / decision.ev_lower）从手写模型算出；trade_key
字段按规格 §3.2 的 15 字段清单逐行给出（trade_key_fields），trade_key_ref
只是**参考串**（tk-v1 + 规范 JSON 哈希前 16 位），权威 trade_key() 实现
归 T237-2——若其规范形不同，由 T237-2/T237-4 重算基准夹具。alias_of 与
reference_counts 同为参考折叠（fold_aliases），不是权威决策逻辑；适配器
行为断言全部归 T237-2/T237-4 的测试。

依赖方向：本模块只读 src/（D45 不改 src/），被 tests/ 导入。
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from mt5quant.prob.artifact import _canonical_bytes
from mt5quant.prob.decision import ev_lower
from mt5quant.prob.decision_v2 import trade_key as authoritative_trade_key
from mt5quant.prob.tables import ProbTable
from mt5quant.strategies import RequiredData
from mt5quant.strategies.library.prob.actions import ActionParams, action_triggers
from mt5quant.prob.counting import level_rows_for_situation
from mt5quant.strategies.library.prob.features import atr_pct_2000, trend_sma200
from mt5quant.strategies.library.prob.level_decision import LevelDecisionV1
from mt5quant.strategies.library.prob.situations import (
    Approach,
    find_level_events,
)

# --------------------------------------------------------------------------
# 身份与种子常量（规格 §4 用例 7：夹具带 synthetic 标记与 purpose）
# --------------------------------------------------------------------------

SYNTH_KIND = "synthetic"
SYNTH_PURPOSE = "T237-offline-engineering"
SYMBOL = "XAUUSD"
TIMEFRAME = "H1"
SYNTH_START = "2024-11-04 00:00:00"   # 纯合成日历起点（EST 全程，无 DST 切换）
N_BARS = 2800
SEED_BASE = 20261201                  # 种子基（格式与 T234 的裁定一致；仅用于非决策列）


def stream_seed(*parts: object) -> int:
    """固定种子的随机成分分流：规范串 → SHA-256 前 16 字节（大端整数）。

    哈希流而非随机数生成器——不依赖 numpy 版本的流稳定性，任何环境重算
    字节一致。只用于不影响决策的列（tick_volume）；价格路径是确定性分段
    工程，不用随机数——保证触发工程可逐字节复核。
    """
    payload = json.dumps([SEED_BASE, [str(p) for p in parts]],
                         ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(payload.encode("utf-8")).digest()
    return int.from_bytes(digest[:16], "big")


# --------------------------------------------------------------------------
# 卡常量（合成卡 P900-v1——全部写死，不进参数网格；蓝图附录 A 的 [prob]）
# --------------------------------------------------------------------------

CARD_ID = "P900-v1"
CARD_TOML = f'''id = "{CARD_ID}"
version = 1
strategy = "tests.p2v2_synthetic:LevelDecisionV1P2V2"
symbols = ["{SYMBOL}"]
timeframe = "{TIMEFRAME}"
segment = "validation"
primary_statistic = "synthetic_only"
session = "synthetic only"
phenomenon = "synthetic fixture (T237-1)"
mechanism = "synthetic fixture (T237-1)"
should_fail_when = "synthetic fixture (T237-1)"
falsified_if = "synthetic fixture (T237-1)"
graveyard_checked = []
[rules]
entry = "synthetic only: candidates from tests/p2v2_synthetic quote fixtures"
exit = "sl_atr=1.0 / tp_atr=2.0 / signal flat after horizon_bars"
stop = "sl_atr=1.0 (signal bar ATR)"
[expected]
delta_p = "synthetic fixture; no phenomenon claim"
triggers_per_year = "synthetic fixture; no claim"
[prob]
situations = ["S1"]
hypotheses = ["S1:A3:fade>base"]
bracket = {{ sl_atr = 1.0, tp_atr = 2.0, horizon_bars = 24 }}
level_grid = {{ {SYMBOL} = 2.0 }}
approach = {{ lookback_bars = 12, min_distance_atr = 1.0, touch_atr = 0.25 }}
breakout_atr = 0.25
retest_window_bars = 4
features = ["trend_sma200", "atr_pct_2000"]
prior_strength = 100
min_cell = 100
lb_z = 1.0
entry_threshold_cost_mult = 2.0
'''
CARD_WHITELIST = ("S1:A3",)          # 基准卡获准（局面×动作）集合
CARD_SITUATIONS = ("S1",)
BRACKET = {"sl_atr": 1.0, "tp_atr": 2.0, "horizon_bars": 24}
POLICY = {"z": 1.0, "threshold_mult": 2.0}
LEVEL_GRID_STEP = 2.0                # 合成网格（与 T78 演示卡同量级）
APPROACH = Approach(lookback_bars=12, min_distance_atr=1.0, touch_atr=0.25)
ACTION_PARAMS = ActionParams(breakout_atr=0.25, retest_window_bars=4)
FEATURE_NAMES = ("trend_sma200", "atr_pct_2000")
WARMUP_END_BAR = 2100                # 用例 5(iv)：前 2,100 根为预热（不入分母）
PROB_VERSION = "1.0.0"
SCHEMA_VERSION = 1
COST_R_BY_PAIR = {"S1|A3": 0.05}     # 手写成本 c_j（R），门 = threshold_mult × c_j
COST_MODEL_VERSION = "synthetic-cost-v1"

# trade_key 的卡级常量（规格 §3.2 字段清单；entry_kind=market_next_open 时
# entry_rule_hash 为常量——规格 §3.2）
KEY_RULES = "tk-v1"
ENTRY_KIND_IMMEDIATE = "market_next_open"
ENTRY_RULE_HASH_IMMEDIATE = "mkt-next-open-v1"
ENTRY_POLICY_HASH = "synthetic-policy-v1"
SL_RULE = "sl=1.0*ATR(signal-bar)"
TP_RULE = "tp=2.0*ATR(signal-bar)"
EXPIRY_RULE_IMMEDIATE = "flat-after-24-bars"
CANCEL_RULE_IMMEDIATE = "none-immediate"
GAP_RULE = "next-open-fill"
REENTRY_RULE = "after_signal_change"


class LevelDecisionV1P2V2(LevelDecisionV1):
    """基准样例的 V1 卡绑定子类（合成卡 P900-v1）——只供夹具与测试：

    作用有二：(a) 用现有 V1 决策骨架在合成行情 + 手写模型上产出**旧卡
    信号锚**（用例 9 的"旧卡逐位不变"参照，也是用例 1 三变体的 V1 侧
    重放输入）；(b) 为装配指纹提供策略引用与代码闭包。它不是新产品卡，
    不授予任何研究或产品资格。"""

    SL_ATR = 1.0
    TP_ATR = 2.0
    HORIZON_BARS = 24
    SITUATIONS = CARD_SITUATIONS
    LEVEL_GRID = {SYMBOL: LEVEL_GRID_STEP}
    APPROACH = APPROACH
    BREAKOUT_ATR = 0.25
    RETEST_WINDOW_BARS = 4
    ALLOWED_HYPOTHESES = CARD_WHITELIST
    SYMBOLS = (SYMBOL,)
    TIMEFRAME = TIMEFRAME
    required_data = RequiredData(symbols=(SYMBOL,), timeframe=TIMEFRAME,
                                 lookback_bars=2100)


STRATEGY_REF = "tests.p2v2_synthetic:LevelDecisionV1P2V2"


# --------------------------------------------------------------------------
# synth_*：合成行情生成器（纯函数；确定性分段工程 + 种子只进非决策列）
# --------------------------------------------------------------------------

# 悬停段收盘微循环（周期 10、和为零、振幅 ±0.03——保证：任何 12 根回看窗
# 都含接近循环极值的 bar，从而 S2 回踩接近条件的"全部在带外同侧"恒不成立，
# 悬停段不会自发产生 S2 事件；S1 触及带也够不着网格价位）。
_CYCLE = (0.00, 0.01, 0.02, 0.03, 0.02, 0.01, 0.00, -0.01, -0.02, -0.03)
_BASE_PRE = 99.40                    # 预热段悬停基准
_BASE_POST = 99.60                   # 决策段悬停基准（SMA200 之上→trend=above）
_RAMP_START, _RAMP_END = 2095, 2104  # 99.40→99.60 的爬升段（TR 仍 0.30）
_RAMP_CLOSES = (99.44, 99.46, 99.48, 99.50, 99.52, 99.54, 99.56, 99.58,
                99.59, 99.60)

# 工程出的特殊 bar：{bar: (open, high, low, close)}——open 一律等于前一根
# close（无跳空）；close 与微循环一致（2050/2296 两个有意例外，各自跟一根
# 衔接 bar 归位）。触发的工程推导见 docs/research/t237-1-fixtures-2026-12-01.md。
# 预期触发集合（现有代码在此路径上的全部产出）：
#   S1: 2050:A3(+1) 2113:A3(−1) 2162:A3(−1) 2200:A3(−1) 2296:A3(−1)
#       2300:A1(+1|锚2296) 2300:A3(−1|锚2300@102) 2301:A4(−1|锚2296)
#   S2: 2200:A3(−1)（前市高点=2162 的 100.0 → 与 S1:A3 同向别名触点）
_SPECIAL: dict[int, tuple[float, float, float, float]] = {
    2050: (99.37, 99.47, 98.00, 99.30),    # 支撑 98 触及 → S1:A3(+1)，预热段样例
    2051: (99.30, 99.51, 99.10, 99.41),    # 衔接归位
    2113: (99.62, 100.00, 99.42, 99.63),   # 阻力 100 → S1:A3(−1)（用例 1 时点）
    2162: (99.61, 100.00, 99.41, 99.61),   # 阻力 100 → S1:A3(−1)（再触发；其
                                           #  会话高点 100.0 成为 2200 的 S2 前值）
    2199: (99.58, 99.58, 99.38, 99.57),    # 贴开低弹——2200 接近条件的 D 距离根
    2200: (99.57, 99.97, 99.37, 99.70),    # 阻力 100（S1）+ 前市高点 100.0（S2）
    2296: (99.61, 100.00, 99.41, 99.75),   # 阻力 100 → S1:A3(−1)
    2297: (99.75, 99.85, 99.55, 99.61),    # 衔接归位
    2300: (99.57, 102.00, 99.37, 100.20),  # mega 棒：102 锚 S1:A3(−1) + 100 事件 A1(+1)
    2301: (100.20, 100.20, 99.41, 99.61),  # 衔接归位
}


def _cycle_close(i: int) -> float:
    if _RAMP_START <= i <= _RAMP_END:
        return _RAMP_CLOSES[i - _RAMP_START]
    base = _BASE_PRE if i < _RAMP_START else _BASE_POST
    return base + _CYCLE[i % 10]


def synth_bars_p2_baseline() -> pd.DataFrame:
    """基准样例的合成 H1 行情（连续合法：UTC、唯一、有序、逐小时、OHLC 合法）。

    就绪边界（用例 5(i)）：ATR14 首个有效值在第 14 根（下标 13），故
    atr_pct_2000 的首个排名在第 2,013 根（下标 2012）；trend_sma200 首个
    值在第 200 根。第 2,100 根起两特征均已就绪（预热边界，用例 5(iv)）。
    随机成分只进 tick_volume（哈希分流 stream_seed("volume", i)，不依赖
    numpy 的流稳定性），不进价格。
    """
    opens: list[float] = []
    highs: list[float] = []
    lows: list[float] = []
    closes: list[float] = []
    prev_close = 99.40                    # 开盘价即第 0 根 open（无前收）
    for i in range(N_BARS):
        if i in _SPECIAL:
            o, h, lo, c = _SPECIAL[i]
        else:
            o = prev_close
            c = _cycle_close(i)
            h = o + 0.10                  # 模板 TR 恒 0.30（Wilder ATR 稳定）
            lo = o - 0.20
        opens.append(o)
        highs.append(h)
        lows.append(lo)
        closes.append(c)
        prev_close = c
    volumes = [10 + stream_seed("volume", "baseline", i) % 190
               for i in range(N_BARS)]
    bars = pd.DataFrame({
        "time": pd.date_range(SYNTH_START, periods=N_BARS, freq="h"),
        "open": opens, "high": highs, "low": lows, "close": closes,
        "tick_volume": volumes,
        "spread": 5, "real_volume": 0,
    })
    return bars


def synthetic_marker(bars: pd.DataFrame, *, label: str) -> dict:
    """T121 做法的合成标记：kind/purpose + payload_sha256（内容哈希）。"""
    payload = {
        "symbol": SYMBOL, "timeframe": TIMEFRAME, "label": label,
        "rows": int(len(bars)),
        "range_start": pd.Timestamp(bars["time"].iloc[0]).isoformat(),
        "range_end": pd.Timestamp(bars["time"].iloc[-1]).isoformat(),
        "columns": [str(c) for c in bars.columns],
        "prices": {
            c: [float(v) for v in bars[c]]
            for c in ("open", "high", "low", "close")
        },
        "tick_volume": [int(v) for v in bars["tick_volume"]],
    }
    return {
        "kind": SYNTH_KIND, "purpose": SYNTH_PURPOSE, "label": label,
        "payload_sha256": hashlib.sha256(json.dumps(
            payload, sort_keys=True, ensure_ascii=False,
            separators=(",", ":")).encode("utf-8")).hexdigest(),
    }


def ohlc_violations(bars: pd.DataFrame) -> list[int]:
    """返回 OHLC 关系非法的 bar 下标（high<max(o,c) / low>min(o,c) /
    high<low / 非有限 / 非正）。夹具自检用；决策链入口的输入校验以现有
    engine_a._validate_bars 为参照（用例 5(iii) 的"拒绝处"）。"""
    out: list[int] = []
    o = bars["open"].to_numpy(dtype="float64")
    h = bars["high"].to_numpy(dtype="float64")
    lo = bars["low"].to_numpy(dtype="float64")
    c = bars["close"].to_numpy(dtype="float64")
    for i in range(len(bars)):
        arr = (o[i], h[i], lo[i], c[i])
        if not all(math.isfinite(v) for v in arr) or min(arr) <= 0:
            out.append(i)
            continue
        if h[i] < max(o[i], c[i]) or lo[i] > min(o[i], c[i]) or h[i] < lo[i]:
            out.append(i)
    return out


def illegal_ohlc_sample() -> dict:
    """用例 5(iii)：非法 OHLC 输入样例——基准行情第 2500 根被改成 high<low。

    预期：在输入校验处被拒绝、不进入决策链（现有参照 engine_a._validate_bars
    对 high<low 抛 ValueError；V2 决策链入口的同类校验归 T237-4）。本样例
    只提供输入与结构标记，不实现校验。
    """
    bars = synth_bars_p2_baseline()
    bad = 2500
    bars.loc[bad, "high"] = 99.00
    bars.loc[bad, "low"] = 99.50
    return {
        "bars": bars,
        "violation_bar": bad,
        "violation_kind": "high<low",
        "expect": "rejected at input validation; never reaches the decision chain",
    }


# --------------------------------------------------------------------------
# 触发与特征（现有代码只读：situations/actions/features/counting）
# --------------------------------------------------------------------------

TRIGGER_COLUMNS = ("time", "situation", "action", "side", "level", "kind",
                   "anchor", "bar")


def collect_triggers(bars: pd.DataFrame, *,
                     situations: tuple[str, ...] = CARD_SITUATIONS) -> pd.DataFrame:
    """局面→事件→动作触发（现有代码，确定性）。不做白名单过滤、不打标签
    ——候选行的获准/弃权标注在 build_timepoint_table 里按卡配置旁注。"""
    atr = _atr(bars)
    frames = []
    for sit in situations:
        levels = level_rows_for_situation(
            bars, sit, grid_step=LEVEL_GRID_STEP if sit == "S1" else None,
            approach=APPROACH, atr=atr)
        events = find_level_events(bars, levels, situation=sit,
                                   approach=APPROACH, atr=atr)
        frames.append(action_triggers(bars, events, params=ACTION_PARAMS,
                                      atr=atr))
    if not frames:
        return pd.DataFrame(columns=list(TRIGGER_COLUMNS))
    out = pd.concat(frames, ignore_index=True)
    return out.sort_values(["bar", "action"], kind="stable").reset_index(drop=True)


def _atr(bars: pd.DataFrame) -> pd.Series:
    from mt5quant.backtest.engine_a import atr_series
    return atr_series(bars)


def features_at(bars: pd.DataFrame, bar: int) -> dict:
    """触发根的有界窗口特征（None→"na" 进格键，与 V1 的口径一致）。"""
    atr = _atr(bars)
    sma = trend_sma200(bars).to_numpy()
    pct = atr_pct_2000(atr).to_numpy()
    return {"trend_sma200": sma[bar] if sma[bar] is not None else "na",
            "atr_pct_2000": pct[bar] if pct[bar] is not None else "na"}


def readiness_boundary(bars: pd.DataFrame) -> dict:
    """用例 5(i) 的就绪边界（按根断言的输入）：由窗口尺寸决定的"首次可能"
    根与"已可能就绪"根，在连续合法行情上按实际特征序列核对。"""
    atr = _atr(bars)
    pct = atr_pct_2000(atr).to_numpy()
    sma = trend_sma200(bars).to_numpy()
    first_pct = next(i for i, v in enumerate(pct) if v is not None)
    first_sma = next(i for i, v in enumerate(sma) if v is not None)
    return {
        "first_atr_rank_bar_0based": int(first_pct),
        "first_atr_rank_bar_1based": int(first_pct + 1),   # 规格：第 2,013 根
        "ready_bar_1based": WARMUP_END_BAR,                # 规格：第 2,100 根已就绪
        "first_sma_bar_1based": int(first_sma + 1),
        "rank_ready_at_warmup_end": bool(pct[WARMUP_END_BAR - 1] is not None),
        "sma_ready_at_warmup_end": bool(sma[WARMUP_END_BAR - 1] is not None),
    }


# --------------------------------------------------------------------------
# 手写模型（不经 fit；schema v1——LevelDecisionV1.with_model 与 T78 v1 真
# 入口可装载；schema v2 的封装/校验归 T237-3，prob_table 块按 §2.3 原样进 v2）
# --------------------------------------------------------------------------

def _estimate(*, n: int, p_win: float, p_loss: float, p_time: float,
              se_win: float, se_loss: float) -> dict:
    """一格（或父级/基准）的手写估计：r̄ 三项为含成本净收益（R），全卡恒定。"""
    return {"n": int(n), "p_win": float(p_win), "p_loss": float(p_loss),
            "p_time": float(p_time), "r_win": 1.95, "r_loss": -1.05,
            "r_time": 0.10, "se_win": float(se_win), "se_loss": float(se_loss)}


# 父级/基准的"弱"估计：过不了 2c=0.10R 的门——格查不到而误回退时决策必变
# （与 T78 cells 用例同法：回退层隐射出相反决定，错用回退不可能通过）。
_WEAK = _estimate(n=1500, p_win=0.10, p_loss=0.80, p_time=0.10,
                  se_win=0.02, se_loss=0.02)
# 别名演示用的 S2:A3 父级估计（仅用于 case 2 的别名报价变体，不进基准模型）：
# 过门且 lower_net 高于甲的格（代表=lower_net 最低者 → S1:A3）。
_S2_A3_ALIAS = _estimate(n=800, p_win=0.40, p_loss=0.45, p_time=0.15,
                         se_win=0.02, se_loss=0.02)
# 用例 3 冲突演示的 S1:A1 格估计（仅用于冲突报价变体）：过门。
_S1_A1_CELL = _estimate(n=380, p_win=0.50, p_loss=0.40, p_time=0.10,
                        se_win=0.03, se_loss=0.03)

CASE1_CELL_N = 412                    # 规格 §2.3 示例行的 n
# 用例 1 三变体：只在 S1:A3 一格的 p_win/p_loss 不同（SE 均 .03，p_time 同 .07）
CASE1_VARIANTS: dict[str, dict[str, float]] = {
    "jia": {"p_win": 0.41, "p_loss": 0.52},
    "yi": {"p_win": 0.44, "p_loss": 0.49},
    "bing": {"p_win": 0.37, "p_loss": 0.56},
}
CASE1_EXPECTED_EV = {"jia": 0.1705, "yi": 0.2605, "bing": 0.0505}   # 规格手算
CASE1_SE = {"win": 0.03, "loss": 0.03}


def model_case1(variant: str) -> dict:
    """用例 1 的冻结模型（甲/乙/丙）：只差 S1:A3 一格的 p_win/p_loss。

    schema v1 键集与 fit() 的产出一致（附录 B 的代码形态）；fit_window 是
    合成训练窗（预热段），purge_bars 取规格示例 26。
    """
    if variant not in CASE1_VARIANTS:
        raise ValueError(f"未知变体 {variant!r}；合法：{sorted(CASE1_VARIANTS)}")
    pw, pl = CASE1_VARIANTS[variant]["p_win"], CASE1_VARIANTS[variant]["p_loss"]
    cell = _estimate(n=CASE1_CELL_N, p_win=pw, p_loss=pl, p_time=0.07,
                     se_win=CASE1_SE["win"], se_loss=CASE1_SE["loss"])
    return {
        "schema_version": SCHEMA_VERSION,
        "prob_version": PROB_VERSION,
        "symbols": [SYMBOL],
        "timeframe": TIMEFRAME,
        "fit_window": {"start": "2024-11-04T00:00:00",
                       "end": "2025-01-30T11:00:00"},   # 预热段末根（第 2,100
                                                        # 根，下标 2099）开盘
        "purge_bars": 26,
        "bracket": dict(BRACKET),
        "situations": list(CARD_SITUATIONS),
        "features": list(FEATURE_NAMES),
        "policy": dict(POLICY),
        "allowed_hypotheses": list(CARD_WHITELIST),
        "cost_r_by_situation_action": dict(COST_R_BY_PAIR),
        "cost_model_version": COST_MODEL_VERSION,
        "prob_table": {
            "schema_version": SCHEMA_VERSION,
            "group_by": list(FEATURE_NAMES),
            "prior_strength": 100,
            "min_cell": 100,
            "base_rates": {"A3": dict(_WEAK)},
            "parents": [{"situation": "S1", "action": "A3", **dict(_WEAK)}],
            "cells": [{"situation": "S1", "action": "A3",
                       "features": {"trend_sma200": "above",
                                    "atr_pct_2000": "high"},
                       **cell}],
        },
    }


MODEL_VARIANTS = ("jia", "yi", "bing")


def case1_expectations() -> dict:
    """用例 1 的手算输入与期望（规格 §4 注：Wald、z=1、c=.05R、门 .10R）。

    首次决定必须为入、入、A0 与持仓路径重放断言归 T237-2/T237-4；本夹具
    只提供三份模型变体、触发时点（bar 2113）与这些期望值。
    """
    out = {"trigger_bar": 2113, "c_j": 0.05, "threshold": 0.10,
           "expected_first_decisions": {"jia": "enter_A3", "yi": "enter_A3",
                                        "bing": "A0_ev_below"},
           "note": "首次决定与持仓路径重放断言归 T237-2/T237-4 的测试",
           "variants": {}}
    for name in MODEL_VARIANTS:
        cell = model_case1(name)["prob_table"]["cells"][0]
        est = ProbTable.from_dict(model_case1(name)["prob_table"]).lookup(
            "S1", "A3", {"trend_sma200": "above", "atr_pct_2000": "high"})
        ev = ev_lower(est, z=POLICY["z"])
        out["variants"][name] = {
            "cell": cell, "wald_ev_lower_expected": CASE1_EXPECTED_EV[name],
            "ev_lower_v1_reference": float(ev),
            "gate_pass_reference": bool(ev >= POLICY["threshold_mult"] * 0.05),
        }
    return out


# --------------------------------------------------------------------------
# trade_key 键字段与参考串（规格 §3.2 的 15 字段；权威实现 = T237-2 的
# mt5quant.prob.decision_v2.trade_key / TradeKey，本分支已合入）
# --------------------------------------------------------------------------

def _utc_z(value: str) -> str:
    """naive 时间串按 UTC 加 `Z` 后缀（RFC 3339 带偏移形）——权威
    decision_v2.trade_key 的 _normalize_timepoint 只接受带偏移的时间串或
    tz-aware datetime；本夹具的时点一律是 UTC naive，加 Z 即权威可解析。"""
    return value if value.endswith("Z") else value + "Z"


def trade_key_fields(*, timepoint_utc: str, side: int, bar_time_utc: str,
                     entry_kind: str = ENTRY_KIND_IMMEDIATE,
                     entry_rule_hash: str = ENTRY_RULE_HASH_IMMEDIATE) -> dict:
    """规格 §3.2 的键字段（可哈希的规范 dict）。不含未来开盘价与成交根 e′；
    两个时间字段一律带 `Z`（RFC 3339 UTC 偏移形，权威 trade_key 可解析）。"""
    return {
        "symbol": SYMBOL,
        "card_version": CARD_ID,
        "timepoint_utc": _utc_z(timepoint_utc),
        "side": int(side),
        "entry_kind": entry_kind,
        "entry_rule_hash": entry_rule_hash,
        "entry_policy_hash": ENTRY_POLICY_HASH,
        "atr_ref_bar_time": _utc_z(bar_time_utc),
        "sl_rule": SL_RULE,
        "tp_rule": TP_RULE,
        "horizon_bars": BRACKET["horizon_bars"],
        "expiry_rule": (EXPIRY_RULE_IMMEDIATE
                        if entry_kind == ENTRY_KIND_IMMEDIATE
                        else "max-wait-6-bars-then-cancel"),
        "cancel_rule": (CANCEL_RULE_IMMEDIATE
                        if entry_kind == ENTRY_KIND_IMMEDIATE
                        else "cancel-on-close-beyond-level"),
        "gap_rule": GAP_RULE,
        "reentry_rule": REENTRY_RULE,
    }


def trade_key_ref(fields: dict) -> str:
    """参考串 `tk:<sha256 前 16 hex>`（规范化键字段的规范 JSON 哈希）。

    **参考串，权威键以 `decision_v2.TradeKey` 元组为准**：本函数先经权威
    `decision_v2.trade_key(**fields)` 构造（构造成功本身即对接校验，
    fail-closed——naive 时间串/非法 entry_kind 在夹具生成期就炸），再对
    权威元组的规范化字段值（`_asdict()`，时间串已是 `…Z` 形）取哈希。
    NamedTuple 没有官方规范串；测试钉"全部夹具字段都能构造成功"与
    "同键别名 → 同一元组 → 同一参考串"。"""
    key = authoritative_trade_key(**fields)
    payload = json.dumps(key._asdict(), sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"))
    return "tk:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


# --------------------------------------------------------------------------
# 候选行与时点表（决策适配器的输入契约；最终决定列留"待适配器"）
# --------------------------------------------------------------------------

def _lookup_quote(model: dict, situation: str, action: str,
                  feats: dict) -> tuple[dict | None, str | None]:
    """手写模型 → (估计 dict, 回退层)。估计经现有 ProbTable.lookup；层由
    prob_table 的 dict 结构按同一格→父级→基准顺序推导（只读参考）。"""
    table = ProbTable.from_dict(model["prob_table"])
    try:
        est = table.lookup(situation, action, feats)
    except KeyError:
        return None, None
    group_by = table.group_by
    est_dict = {"n": int(est.n), "p_win": float(est.p_win),
                "p_loss": float(est.p_loss), "p_time": float(est.p_time),
                "se_win": float(est.se_win), "se_loss": float(est.se_loss),
                "r_win": float(est.r_win), "r_loss": float(est.r_loss),
                "r_time": float(est.r_time)}
    raw = model["prob_table"]
    layer = None
    for cell in raw["cells"]:
        if (cell["situation"] == situation and cell["action"] == action
                and all(cell["features"].get(g) == feats[g] for g in group_by)
                and cell["n"] >= raw["min_cell"]):
            layer = "cell"
            break
    if layer is None and any(p["situation"] == situation and p["action"] == action
                             for p in raw["parents"]):
        layer = "parent"
    if layer is None and action in raw["base_rates"]:
        layer = "base"
    return est_dict, layer


def _quote_row(bars: pd.DataFrame, model: dict, trig: dict, *,
               whitelist: tuple[str, ...]) -> dict:
    """一条候选行（§3.1 的列；概率与 ev_lower 来自现有 v1 代码）。"""
    bar = int(trig["bar"])
    time_utc = pd.Timestamp(bars["time"].iloc[bar]).isoformat()
    ny_hour = (pd.Timestamp(bars["time"].iloc[bar]).tz_localize("UTC")
               .tz_convert("America/New_York").hour)
    feats = features_at(bars, bar)
    in_card = (f"{trig['situation']}:{trig['action']}") in whitelist
    # 入场规则哈希按动作区分（规格 §3.2：绑定入场规则的哈希才进键）——
    # A1（突破跟进）与 A3/A4（价位反转/假突破反手）的入场规则不同 → 键
    # 不同；同动作不同局面（S1:A3 与 S2:A3）规则相同 → 同键（别名）。
    tk_fields = trade_key_fields(
        timepoint_utc=time_utc, side=int(trig["side"]),
        bar_time_utc=time_utc,
        entry_rule_hash=f"mkt-next-open-{trig['action']}-v1")
    est, layer = _lookup_quote(model, str(trig["situation"]),
                               str(trig["action"]), feats)
    pair = f"{trig['situation']}|{trig['action']}"
    c_j = (model.get("cost_r_by_situation_action") or {}).get(pair)
    row = {
        "candidate_id": f"bar{bar}-{trig['situation']}:{trig['action']}",
        "timepoint": {"bar": bar, "time_utc": time_utc, "ny_hour": int(ny_hour),
                      "weekday": pd.Timestamp(bars["time"].iloc[bar]).day_name()},
        "situation": str(trig["situation"]),
        "action": str(trig["action"]),
        "side": int(trig["side"]),
        "level": float(trig["level"]),
        "kind": str(trig["kind"]),
        "anchor": int(trig["anchor"]),
        "features": feats,
        "entry_kind": ENTRY_KIND_IMMEDIATE,
        "trade_key_fields": tk_fields,
        "trade_key_ref": trade_key_ref(tk_fields),
        "catalog_excluded": not in_card,
        "candidate_reason": None,
        "quote": None,
        "layer": None,
        "lower_net": None,
        "c_j": c_j,
        "threshold": (None if c_j is None
                      else POLICY["threshold_mult"] * float(c_j)),
        "passes_gate": None,
        "alias_of": None,
        "version": {"prob_row": "v1", "estimator": "wald-v1",
                    "planned_days": None},
    }
    if est is None:
        row["candidate_reason"] = "no_model_row"
        return row
    # ev_lower 只吃 CellEstimate——由估计 dict 重建（现有 v1 代码）
    from mt5quant.prob.tables import CellEstimate
    cell_est = CellEstimate(**{k: est[k] for k in
                               ("n", "p_win", "p_loss", "p_time", "r_win",
                                "r_loss", "r_time", "se_win", "se_loss")})
    ev = ev_lower(cell_est, z=POLICY["z"])
    row.update({
        "quote": est,
        "layer": layer,
        "lower_net": float(ev),
        "passes_gate": (None if c_j is None
                        else bool(ev >= POLICY["threshold_mult"] * float(c_j))),
    })
    if c_j is None:
        row["candidate_reason"] = "no_cost"
    if not in_card:
        # 白名单外候选只旁注（裁决⑤）：不产生时点级原因码，不抹掉时点
        row["catalog_excluded"] = True
    row["version"]["n"] = int(est["n"])
    row["version"]["layer"] = layer
    return row


def build_timepoint_table(bars: pd.DataFrame, model: dict, *,
                          whitelist: tuple[str, ...] = CARD_WHITELIST,
                          warmup_end_bar: int = WARMUP_END_BAR) -> dict:
    """决策时点表：全部候选各一行 + 恰一行最终决定（决定列"待适配器"）。

    每个合格时点最终只记一个决定（裁决⑤）——但决定/原因码由 T237-2 的
    decide_timepoint 产出；本夹具按规格 §11 把该列留空待填。
    """
    triggers = collect_triggers(
        bars, situations=tuple(model.get("situations", CARD_SITUATIONS)))
    rows = [_quote_row(bars, model, t, whitelist=whitelist)
            for t in triggers.to_dict("records")]
    fold_aliases(rows)
    timepoints: dict[int, dict] = {}
    for row in rows:
        tp = timepoints.setdefault(
            row["timepoint"]["bar"],
            {"timepoint": dict(row["timepoint"]), "candidates": [],
             "final_decision": {"decision": "待适配器（T237-4 填）",
                                "reason_code": None,
                                "selected_trade_key_ref": None,
                                "in_denominator": None}})
        tp["candidates"].append(row)
    for bar, tp in sorted(timepoints.items()):
        warmup = bar < warmup_end_bar
        tp["final_decision"]["in_denominator"] = None   # 权威值由适配器记
        tp["warmup"] = warmup
        tp["in_denominator_reference"] = not warmup      # 参考值：预热不入分母
    return {
        "kind": SYNTH_KIND, "purpose": SYNTH_PURPOSE,
        "card": {"id": CARD_ID, "whitelist": list(whitelist),
                 "situations": list(CARD_SITUATIONS),
                 "warmup_end_bar": warmup_end_bar,
                 "policy": dict(POLICY), "bracket": dict(BRACKET),
                 "trade_key_rules": KEY_RULES},
        "model_sha256_reference": "见 manifest.json（基准模型=甲）",
        "timepoints": [timepoints[bar] for bar in sorted(timepoints)],
    }


def fold_aliases(rows: list[dict]) -> None:
    """参考别名折叠（§3.3）：同一时点同 trade_key_ref 的候选全部留行，
    alias_of 指向代表（lower_net 最低者，平手按候选 id 冻结序）。**参考
    实现**——权威折叠是 T237-2 decide_timepoint 的一部分。缺价/未过门的
    候选不参与代表竞争（它们使整键关闭，由适配器判定）。"""
    groups: dict[tuple[int, str], list[dict]] = {}
    for row in rows:
        if row["lower_net"] is None:
            continue
        groups.setdefault(
            (row["timepoint"]["bar"], row["trade_key_ref"]), []).append(row)
    for members in groups.values():
        if len(members) < 2:
            continue
        rep = sorted(members, key=lambda r: (r["lower_net"],
                                             r["candidate_id"]))[0]
        for m in members:
            if m is not rep:
                m["alias_of"] = rep["candidate_id"]


def reference_counts(table: dict) -> dict:
    """用例 8 三个计数与分母记账的**参考值**（从全候选行重算；权威断言归
    T237-4）。基准样例（立即入场、同卡同括号）的同向择优计数结构性为零。"""
    counts = {"timepoints_total": len(table["timepoints"]),
              "candidates_total": 0,
              "warmup_timepoints": 0,
              "priced_distinct_actions_ge2": 0,
              "same_direction_two_open_keys": 0,
              "opposite_conflict": 0}
    for tp in table["timepoints"]:
        cands = tp["candidates"]
        counts["candidates_total"] += len(cands)
        if tp["warmup"]:
            counts["warmup_timepoints"] += 1
        priced = [c for c in cands if c["passes_gate"] is not None]
        actions = {c["action"] for c in priced}
        if len(actions) >= 2:
            counts["priced_distinct_actions_ge2"] += 1
        open_keys: dict[str, set[int]] = {}
        for c in priced:
            if c["passes_gate"] and not c["catalog_excluded"]:
                open_keys.setdefault(c["trade_key_ref"], set()).add(c["side"])
        for side in (1, -1):
            n_same = sum(1 for sides in open_keys.values() if side in sides)
            if n_same >= 2:
                counts["same_direction_two_open_keys"] += 1
        sides = {s for sides in open_keys.values() for s in sides}
        if 1 in sides and -1 in sides:
            counts["opposite_conflict"] += 1
    return counts


# --------------------------------------------------------------------------
# V1 旧卡信号锚（用例 9 的参照；也是用例 1 三变体的 V1 侧重放输入）
# --------------------------------------------------------------------------

def v1_anchor_signals(bars: pd.DataFrame, model: dict) -> list[int]:
    """LevelDecisionV1P2V2（基准卡）+ 手写模型 → 信号序列（int 列表）。

    调用现有 generate_signals（零改动）；装载期禁止 fit 由测试桩保证
    （见 tests/test_t237_1_p2v2_fixtures.py）。
    """
    strategy = LevelDecisionV1P2V2().with_model(model)
    sig = strategy.generate_signals(bars, {})
    return [int(v) for v in sig.tolist()]


def signal_segments(signals: list[int]) -> list[dict]:
    """非零信号段摘要（人读用；逐字节比对仍用完整序列）。"""
    out = []
    start = None
    for i, v in enumerate(signals):
        if v != 0 and start is None:
            start = i
        elif v == 0 and start is not None:
            out.append({"start_bar": start, "end_bar": i - 1,
                        "value": signals[start]})
            start = None
    if start is not None:
        out.append({"start_bar": start, "end_bar": len(signals) - 1,
                    "value": signals[start]})
    return out


# --------------------------------------------------------------------------
# 占位变体夹具（用例 2/3/4/8；抽象标签的占位目录，非 v1 动作目录）
# --------------------------------------------------------------------------

PLACEHOLDER_NOTE = ("占位候选只用抽象标签（PX*/PA*），不进 v1 动作目录、"
                    "不授予任何产品资格（规格 §1.1：v2 目录与待入场用占位"
                    "目录测适配器，真目录等 T231 冻结后另审）。")


def _placeholder_row(*, label: str, side: int, entry_kind: str,
                     entry_rule_hash: str, expiry_rule: str,
                     cancel_rule: str, quote: dict | None,
                     marginals: dict | None, c_j: float) -> dict:
    tk = trade_key_fields(timepoint_utc="2025-02-03T16:00:00", side=side,
                          bar_time_utc="2025-02-03T16:00:00",
                          entry_kind=entry_kind, entry_rule_hash=entry_rule_hash)
    tk["expiry_rule"] = expiry_rule
    tk["cancel_rule"] = cancel_rule
    return {
        "candidate_id": label,
        "timepoint": {"bar": 2200, "time_utc": "2025-02-03T16:00:00",
                      "ny_hour": 11, "weekday": "Monday"},
        "situation": "PX", "action": label, "side": int(side),
        "level": 100.0, "kind": "resistance", "anchor": 2200,
        "features": {"trend_sma200": "above", "atr_pct_2000": "high"},
        "entry_kind": entry_kind,
        "trade_key_fields": tk,
        "trade_key_ref": trade_key_ref(tk),
        "catalog_excluded": False,
        "candidate_reason": (None if quote is not None else "pending_unpriced"),
        "quote": quote,
        "marginals": marginals,
        "layer": "placeholder",
        "lower_net": (None if quote is None else float(quote["lower_net"])),
        "c_j": float(c_j),
        "threshold": POLICY["threshold_mult"] * float(c_j),
        "passes_gate": (None if quote is None
                        else bool(quote["lower_net"]
                                  >= POLICY["threshold_mult"] * c_j)),
        "alias_of": None,
        "version": {"prob_row": "placeholder", "estimator": "v2a-pending",
                    "planned_days": None},
    }


def pending_entry_variants() -> dict:
    """用例 4 的三个占位待入场候选（裁决③）：
    (a) 提供无条件下净 EV 下界 lower_net_uncond（按机会计价、含未成交质量，
        门上成本同一分母）→ 可过门；
    (b) 只有 p_fill_lower 与条件 lower_cond 两个边际——**即使乘积过门也不
        是联合有效**，候选记 A0_pending_unpriced（条件收益为正也弃权）；
    (c) 同 (b) 但条件收益为负。
    适配器从不计算 p_fill_lower × lower_cond；本夹具给 (b) 一个"乘积过门"
    的数值（.6×.30=.18 ≥ 门 .10），供 T237-2 断言它不过门。
    """
    return {
        "note": PLACEHOLDER_NOTE,
        "a_uncond_pass": _placeholder_row(
            label="PA1", side=-1, entry_kind="pending",
            entry_rule_hash="pnd-limit-retest-v1",
            expiry_rule="max-wait-6-bars-then-cancel",
            cancel_rule="cancel-on-close-beyond-level",
            quote={"quote_kind": "lower_net_uncond", "lower_net": 0.12},
            marginals=None, c_j=0.05),
        "b_marginals_positive": _placeholder_row(
            label="PA2", side=-1, entry_kind="pending",
            entry_rule_hash="pnd-limit-retest-v2",
            expiry_rule="max-wait-6-bars-then-cancel",
            cancel_rule="cancel-on-close-beyond-level",
            quote=None,
            marginals={"p_fill_lower": 0.6, "lower_cond": 0.30,
                       "product_would_pass": True},
            c_j=0.05),
        "c_marginals_negative": _placeholder_row(
            label="PA3", side=-1, entry_kind="pending",
            entry_rule_hash="pnd-limit-retest-v3",
            expiry_rule="max-wait-6-bars-then-cancel",
            cancel_rule="cancel-on-close-beyond-level",
            quote=None,
            marginals={"p_fill_lower": 0.8, "lower_cond": -0.05,
                       "product_would_pass": False},
            c_j=0.05),
    }


def alias_demo_quotes(bars: pd.DataFrame, model: dict) -> dict:
    """用例 2 的别名报价变体（同根 S1:A3 与 S2:A3 同向、同括号、同入场）。

    (i) 基准别名对：两行候选同 trade_key_ref，代表取 lower_net 最低者
        （S1:A3），键开放可执行；
    (ii) 异成本变体：同一键两个别名 c_j 不同，S2:A3 侧 c_j=.14R 使
         lower_net−2c<0 → **整键关闭**（不能"取最低净下界配较低成本"）；
    (iii) 缺价变体：S2:A3 缺概率行（键关闭），旁边存在合法的不同键候选
         （S1:A1，不同入场规则 → 不同键）仍可被选中。
    """
    trig_s1 = {"bar": 2200, "time": bars["time"].iloc[2200], "situation": "S1",
               "action": "A3", "side": -1, "level": 100.0, "kind": "resistance",
               "anchor": 2200}
    trig_s2 = {"bar": 2200, "time": bars["time"].iloc[2200], "situation": "S2",
               "action": "A3", "side": -1, "level": 100.0, "kind": "resistance",
               "anchor": 2200}
    row_s1 = _quote_row(bars, model, trig_s1, whitelist=("S1:A3", "S2:A3"))
    row_s2 = _quote_row(bars, model, trig_s2, whitelist=("S1:A3", "S2:A3"))
    # 基准模型的 S2:A3 无行 → 注入别名演示用的父级估计（过门且高于 S1:A3）；
    # 演示成本沿用卡的手写 c_j=.05R（同卡同括号）
    est, layer = dict(_S2_A3_ALIAS), "parent"
    from mt5quant.prob.tables import CellEstimate
    ev = ev_lower(CellEstimate(**est), z=POLICY["z"])
    row_s2.update({"quote": est, "layer": layer, "lower_net": float(ev),
                   "c_j": 0.05, "threshold": POLICY["threshold_mult"] * 0.05,
                   "passes_gate": bool(ev >= POLICY["threshold_mult"] * 0.05),
                   "candidate_reason": None,
                   "version": {"prob_row": "v1-alias-demo", "estimator": "wald-v1",
                               "planned_days": None, "n": est["n"],
                               "layer": layer}})
    fold_aliases([row_s1, row_s2])
    row_s1_ii = dict(row_s1)
    row_s2_ii = dict(row_s2)
    row_s2_ii["c_j"] = 0.14
    row_s2_ii["threshold"] = POLICY["threshold_mult"] * 0.14
    row_s2_ii["passes_gate"] = bool(row_s2_ii["lower_net"]
                                    - POLICY["threshold_mult"] * 0.14 >= 0)
    row_s2_iii = dict(row_s2)
    row_s2_iii.update({"quote": None, "layer": None, "lower_net": None,
                       "passes_gate": None, "candidate_reason": "no_model_row",
                       "alias_of": None})
    # 缺价变体旁边的合法异键候选（S1:A1，同根、同向、不同入场规则→不同键）
    row_a1 = _quote_row(bars, model,
                        {"bar": 2200, "time": bars["time"].iloc[2200],
                         "situation": "S1", "action": "A1", "side": -1,
                         "level": 100.0, "kind": "resistance", "anchor": 2200},
                        whitelist=("S1:A3", "S2:A3", "S1:A1"))
    from mt5quant.prob.tables import CellEstimate as _CE
    ev_a1 = ev_lower(_CE(**_S1_A1_CELL), z=POLICY["z"])
    row_a1.update({"quote": dict(_S1_A1_CELL), "layer": "cell",
                   "lower_net": float(ev_a1),
                   "c_j": 0.05, "threshold": POLICY["threshold_mult"] * 0.05,
                   "passes_gate": bool(ev_a1 >= POLICY["threshold_mult"] * 0.05),
                   "candidate_reason": None,
                   "version": {"prob_row": "v1-conflict-demo",
                               "estimator": "wald-v1", "planned_days": None,
                               "n": _S1_A1_CELL["n"], "layer": "cell"}})
    return {
        "note": PLACEHOLDER_NOTE,
        "i_baseline_alias": [row_s1, row_s2],
        "ii_different_cost_key_closed": [row_s1_ii, row_s2_ii],
        "iii_missing_quote_different_key_selectable": [dict(row_s1),
                                                       row_s2_iii, row_a1],
    }


def conflict_pair_quotes(bars: pd.DataFrame, model: dict) -> list[dict]:
    """用例 3：同一根上 S1:A1（多）与 S1:A3（空）都过门（两个不同键）。

    反向冲突取 A0 的判定归 T237-2；本夹具提供两行候选（键不同、方向相反、
    双双过门）。"""
    rows = []
    for trig in ({"bar": 2300, "time": bars["time"].iloc[2300],
                  "situation": "S1", "action": "A1", "side": 1, "level": 100.0,
                  "kind": "resistance", "anchor": 2296},
                 {"bar": 2300, "time": bars["time"].iloc[2300],
                  "situation": "S1", "action": "A3", "side": -1, "level": 102.0,
                  "kind": "resistance", "anchor": 2300}):
        row = _quote_row(bars, model, trig, whitelist=("S1:A3", "S1:A1"))
        if row["action"] == "A1":
            from mt5quant.prob.tables import CellEstimate
            ev = ev_lower(CellEstimate(**_S1_A1_CELL), z=POLICY["z"])
            row.update({"quote": dict(_S1_A1_CELL), "layer": "cell",
                        "lower_net": float(ev),
                        "c_j": 0.05,
                        "threshold": POLICY["threshold_mult"] * 0.05,
                        "passes_gate": bool(ev >= POLICY["threshold_mult"] * 0.05),
                        "candidate_reason": None,
                        "version": {"prob_row": "v1-conflict-demo",
                                    "estimator": "wald-v1", "planned_days": None,
                                    "n": _S1_A1_CELL["n"], "layer": "cell"}})
        rows.append(row)
    return rows


def same_direction_choice_pair() -> dict:
    """用例 8：不同入场规则的同向占位动作对（演示同向择优非零）。

    两个占位候选同根、同向（−1），入场规则不同（立即 vs 待入场限价）→
    两个不同 trade_key，均过门 → 同向可择优计数 = 1。与之对照，基准样例
    （立即入场、同卡同括号）的同向择优计数结构性为零（§3.3）。"""
    a = _placeholder_row(label="PB1", side=-1, entry_kind=ENTRY_KIND_IMMEDIATE,
                         entry_rule_hash=ENTRY_RULE_HASH_IMMEDIATE,
                         expiry_rule=EXPIRY_RULE_IMMEDIATE,
                         cancel_rule=CANCEL_RULE_IMMEDIATE,
                         quote={"quote_kind": "lower_net_uncond",
                                "lower_net": 0.20},
                         marginals=None, c_j=0.05)
    b = _placeholder_row(label="PB2", side=-1, entry_kind="pending",
                         entry_rule_hash="pnd-limit-retest-v1",
                         expiry_rule="max-wait-6-bars-then-cancel",
                         cancel_rule="cancel-on-close-beyond-level",
                         quote={"quote_kind": "lower_net_uncond",
                                "lower_net": 0.15},
                         marginals=None, c_j=0.05)
    return {"note": PLACEHOLDER_NOTE, "pair": [a, b],
            "expected_best_of_count": 1,
            "baseline_expected_best_of_count": 0}


# --------------------------------------------------------------------------
# D* 接口夹具（裁决⑦：仅接口尺寸，不授予任何产品资格）
# --------------------------------------------------------------------------

def d_star_interface() -> dict:
    """小/中/大 D* 的 estimator.per_cell 接口尺寸样例（规格 §5.1）。

    **仅接口夹具**：字段形状（版本、目标格、实际回退层、计划日数或旧式
    行数、成本来源与单位、支持契约）按规格 §2.3/§5.1；三档只差
    planned_days/d_star。不构成任何日数区间的开门概率主张；纸面判退与
    开门概率上界的登记归 T236-a/U3（如 D*=200 段的登记上界），此处不复制。
    """
    def cell(d: int) -> dict:
        return {
            "situation": "S1", "action": "A3",
            "feature": {"trend_sma200": "above", "atr_pct_2000": "high"},
            "n": CASE1_CELL_N, "planned_days": d, "d_star": d,
            "selected_layer": "cell", "estimator": "wald-v1",
            "cost_ref": {"pair": "S1|A3", "c": 0.05, "unit": "R",
                         "weighting": "row"},
            "support_contract": None,
        }

    return {
        "disclaimer": ("interface fixtures only; grant no product "
                       "qualification for any D* range (ruling 7)"),
        "cells": {"small": cell(200), "medium": cell(400), "large": cell(800)},
    }


# --------------------------------------------------------------------------
# 基准样例装配（逐字节重放：regenerate_all() 两次相同、与仓库夹具相同）
# --------------------------------------------------------------------------

FIXTURE_DIR_NAME = "fixtures_p2v2"
BASELINE_MODEL_VARIANT = "jia"
FAULT_BAR = 2113                      # 用例 5(ii)：合格时点的特征故障注入
ILLEGAL_VIOLATION_BAR = 2500          # 用例 5(iii)
WARMUP_SAMPLE_ROWS = 2600             # 用例 5(iv)：2,100 + 500


def _canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def assembly_fingerprint(model: dict, bars: pd.DataFrame) -> dict:
    """基准样例的装配指纹（平台无关版）：绑定策略代码闭包、卡、模型、
    数据标记、特征与成本身份。

    闭包文件集复用 `mt5quant.research.cards.strategy_files`（策略模块及其
    项目内 import 闭包的真实解析器）；文件字节按**规范化 UTF-8 文本**哈希
    （`\\r\\n`→`\\n`）——先例 `gate.acceptance_snapshot`：Windows 检出会把
    blob 的 LF 物化成 CRLF，提交进仓库的钉值必须跨材料化稳定。T78 v1 真
    入口的六维实验指纹（`research.gate.experiment_fingerprint`）按现行
    LiveConfig 契约由**调用方在装载机器上现算**（其代码闭包走原始字节），
    本夹具不跨材料化钉它的值。src/ 或本模块语义字节变更即换指纹——设计
    意图，届时重生成夹具。
    """
    from mt5quant.research import cards

    repo_root = Path(__file__).resolve().parents[1]

    def _normalized_sha(path) -> str:
        text = path.read_text(encoding="utf-8")
        normalized = (text.replace("\r\n", "\n").replace("\r", "\n")
                      .encode("utf-8"))
        return hashlib.sha256(normalized).hexdigest()

    marker = synthetic_marker(bars, label="baseline")
    # 闭包键用仓库相对 posix 路径：绝对路径泄漏本机布局（hygiene 禁），且
    # 换工作树/换机器前缀即变——相对化后指纹跨工作树稳定。
    components = {
        "schema": "p2v2-assembly-fingerprint-v1",
        "strategy_ref": STRATEGY_REF,
        "card": CARD_ID,
        "card_sha256": hashlib.sha256(CARD_TOML.encode("utf-8")).hexdigest(),
        "closure": {p.resolve().relative_to(repo_root).as_posix():
                    _normalized_sha(p)
                    for p in sorted(cards.strategy_files(STRATEGY_REF))},
        "model_sha256": hashlib.sha256(_canonical_bytes(model)).hexdigest(),
        "bars": {"rows": int(len(bars)),
                 "payload_sha256": marker["payload_sha256"]},
        "features": list(FEATURE_NAMES),
        "cost_version": "synthetic-only",
        "sessions_sha": "synth-session-v1",
    }
    data = _canonical_json(components)
    sha = hashlib.sha256(data).hexdigest()
    return {"sha256": sha, "run_id": sha[:16], "components": components,
            "strategy_ref": STRATEGY_REF, "card": CARD_ID,
            "note": "闭包按规范化文本哈希（跨材料化稳定）；T78 v1 真入口的"
                    "六维指纹由调用方在装载机器上现算（LiveConfig 契约）。"
                    "src/ 或本模块语义字节变更即变，重生成夹具以同步"}


def regenerate_all() -> dict[str, bytes]:
    """重生成全部夹具工件：{文件名: 字节}。固定输入 → 固定输出；两次调用
    逐字节相同（规格用例 7）。模型文件经 artifact._canonical_bytes（与
    save_model 写出的字节一致）。"""
    bars = synth_bars_p2_baseline()
    out: dict[str, bytes] = {}
    marker = synthetic_marker(bars, label="baseline")

    models = {v: model_case1(v) for v in MODEL_VARIANTS}
    model_shas = {v: hashlib.sha256(_canonical_bytes(m)).hexdigest()
                  for v, m in models.items()}
    for v, m in models.items():
        out[f"model_{model_shas[v]}.json"] = _canonical_bytes(m)

    baseline_model = models[BASELINE_MODEL_VARIANT]
    triggers = collect_triggers(bars)
    trig_rows = []
    for t in triggers.to_dict("records"):
        trig_rows.append({k: (pd.Timestamp(t[k]).isoformat()
                              if k == "time" else
                              (float(t[k]) if k == "level" else
                               (int(t[k]) if k in ("side", "anchor", "bar")
                                else str(t[k]))))
                          for k in TRIGGER_COLUMNS})
    out["baseline_triggers.json"] = _canonical_json({
        "kind": SYNTH_KIND, "purpose": SYNTH_PURPOSE,
        "symbol": SYMBOL, "timeframe": TIMEFRAME,
        "rows": trig_rows})

    table = build_timepoint_table(bars, baseline_model)
    out["baseline_point_table.json"] = _canonical_json(table)

    for v in MODEL_VARIANTS:
        sig = v1_anchor_signals(bars, models[v])
        out[f"baseline_signals_{v}.json"] = _canonical_json({
            "kind": SYNTH_KIND, "purpose": SYNTH_PURPOSE,
            "variant": v, "bars_n": N_BARS, "signals": sig})

    out["case1_expectations.json"] = _canonical_json(case1_expectations())
    out["interface_d_star.json"] = _canonical_json(d_star_interface())
    out["placeholder_quotes.json"] = _canonical_json({
        "case4_pending": pending_entry_variants(),
        "case2_alias": alias_demo_quotes(bars, baseline_model),
        "case3_conflict": conflict_pair_quotes(bars, baseline_model),
        "case8_same_direction_choice": same_direction_choice_pair(),
    })

    readiness = readiness_boundary(bars)
    fault_trig = collect_triggers(bars)
    fault_ok = bool((fault_trig["bar"] == FAULT_BAR).any())
    trigger_bars = sorted({int(b) for b in fault_trig["bar"]})
    warm_trig = [b for b in trigger_bars if b < WARMUP_END_BAR]
    after_trig = [b for b in trigger_bars if b >= WARMUP_END_BAR]
    out["scenarios.json"] = _canonical_json({
        "kind": SYNTH_KIND, "purpose": SYNTH_PURPOSE,
        "case5_1_readiness": readiness,
        "case5_2_feature_fault": {
            "fault_bar": FAULT_BAR, "is_qualifying_timepoint": fault_ok,
            "post_warmup": FAULT_BAR >= WARMUP_END_BAR,
            "expect": "A0_feature_unavailable；入分母（预热排除、预热后计入）",
            "note": "故障注入机制由 T237-4 的特征提供者实现；本夹具只钉时点"},
        "case5_3_illegal_ohlc": {
            "violation_bar": ILLEGAL_VIOLATION_BAR,
            "violation_kind": "high<low",
            "expect": "在输入校验处拒绝，不进入决策链（参照 "
                      "engine_a._validate_bars；V2 入口校验归 T237-4）"},
        "case5_4_warmup": {
            "warmup_end_bar": WARMUP_END_BAR,
            "sample_rows": WARMUP_SAMPLE_ROWS,
            "trigger_bars_in_warmup": warm_trig,
            "trigger_bars_after": after_trig,
            "expect": "A0_warmup 不入分母；预热后时点入分母"},
        "case1": {"trigger_bar": 2113, "c_j": 0.05, "threshold": 0.10,
                  "wald_ev_lower": CASE1_EXPECTED_EV,
                  "expected_first_decisions": {
                      "jia": "enter_A3", "yi": "enter_A3",
                      "bing": "A0_ev_below"}},
        "case8": {"baseline_best_of_count": 0,
                  "alias_bar": 2200, "conflict_bar": 2300},
    })

    counts = reference_counts(table)
    fingerprint = assembly_fingerprint(baseline_model, bars)
    files_sha = {}
    for name, data in out.items():
        files_sha[name] = hashlib.sha256(data).hexdigest()
    out["manifest.json"] = _canonical_json({
        "kind": SYNTH_KIND, "purpose": SYNTH_PURPOSE,
        "symbol": SYMBOL, "timeframe": TIMEFRAME,
        "bars": {"rows": N_BARS,
                 "start_utc": pd.Timestamp(bars["time"].iloc[0]).isoformat(),
                 "end_utc": pd.Timestamp(bars["time"].iloc[-1]).isoformat(),
                 "continuous_hourly": True,
                 "payload_sha256": marker["payload_sha256"],
                 "marker": marker},
        "models": {v: {"sha256": model_shas[v],
                       "file": f"model_{model_shas[v]}.json"}
                   for v in MODEL_VARIANTS},
        "baseline_model_variant": BASELINE_MODEL_VARIANT,
        "assembly_fingerprint": fingerprint,
        "reference_counts": counts,
        "card_toml": CARD_TOML,
        "files": files_sha,
        "note": "全部工件为合成数据；重放命令与用例映射见 "
                "docs/research/t237-1-fixtures-2026-12-01.md",
    })
    return out
