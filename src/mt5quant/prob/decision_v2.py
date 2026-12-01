"""决策适配器 v2（T237-2，规格 docs/research/t237-p2-offline-engineering-spec-2026-12-01.md
§3 决策适配器规格 + §12 实现任务书；第四份裁决第三部分第 1–2–3–5 项、第五份裁决
第三部分 ①②③⑤"给实现者"钉住的点；**多原因优先序已按第六份裁决（2026-12-01）
第二部分①修订批准冻结**）。

职责（且只有这些）：
- `trade_key(...)`：按规格 §3.2 的 15 字段构造**可哈希元组**——品种、卡版本、
  信息时点、方向、决策时已知的入场与障碍参数、`entry_policy_hash`、
  `atr_ref_bar_time`、K、取消／跳空／到期／重入语义。未来开盘价与实际成交根
  `e′` 只进标签、不进键（键里没有它们的落点——第四份裁决第 1 项／裁决①）。
- `ActionQuote`：一行候选的冻结数据类（§3.1 候选行的输入侧字段 + 候选级原因）。
- `decide_timepoint(...)`：每个合格时点恰好一项最终决定 + 一个原因码——
  同键别名全部留行（alias_of 指代表，执行与收益各记一次）、逐别名核门
  `lower_net_j − 2c_j ≥ 0`（任一别名缺价或不过 → 关闭整键，其余键继续竞争，
  第四份裁决第 2 项／裁决②）、双向同时过门取 A0、待入场只消费"未成交记零后的
  无条件净 EV 下界"（裁决③——适配器**不算** EV、**不算** `p_fill × lower_cond`）、
  多原因并存按第六份裁决冻结的优先序常量取一个、白名单外候选只旁注、
  持仓期无新开仓与实际空仓分别计（裁决⑤）。
- `aggregate_counts(...)`：对一串时点表做 §3.6 的分类计数（和 = 入分母时点数）
  与 §3.3 的三个诊断计数。

边界（§12"不要做的事"）：
- 不算 EV（v1 路径由调用方用 `decision.ev_lower` 算好 `lower_net` 喂进来；
  v2 路径直接吃 `lower_net`）；不算 `p_fill × lower_cond`；
- 不 import 策略库（依赖方向：策略库 → prob）、不 import `scripts/`、
  不 import MetaTrader5、不读任何行情；
- 不实现 schema v2（T237-3）、不接 T78/live_runner（T237-5）、
  不接真实动作目录与待入场下界提供者（T237-6）；
- 不写策略状态机（那是 `LevelDecisionV2`，T237-4）——`holding`/`warmup`/
  `feature_unavailable` 由调用方传入，适配器只按其取值分流；
  非法 OHLC 在输入层拒绝（第六份裁决①），不属于原因码词表，本适配器不接收行情。
- 不改 `decision.py::choose`/`ev_lower` 的任何现有输出（旧卡逐位不变，
  用例 9 是合入门槛）。

与 T236-d 的关系（裁决②）：T236-d 与 T237-2 只用这一份适配器——择优、过门、
冲突判定的函数只有这一份实现，T236-d 侧只调用、不复制。

路径规矩（D45/D62）：`src/mt5quant/prob/` 运行时对研究角色只读；本模块由
主会话指派写入，提交后归主会话集成；是研究侧代码，不是实盘路径
（`scripts/live_*.py`、`src/mt5live`、`src/mt5gw` 一律不涉及）。

未定价候选的语义（fail-closed）：`ActionQuote` 无 `candidate_reason` 时必须
带全套定价（`lower_net`/`c_j`/`cost_source`/`cost_unit`，单位须为 "R"）；
无定价时必须给候选级原因（`A0_no_model_row`/`A0_no_cost`/`A0_pending_unpriced`/
`A0_feature_unavailable`）——适配器拒绝替调用方猜"为什么没定价"。
待入场候选只有 `lower_net_uncond` 才有过门资格；门上成本 `c_j` 与该下界
同一机会分母（裁决③）——"同源"由调用方保证，构造函数校验配对齐全
（`c_j` + 来源 + 单位与 `lower_net` 同时在场）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import NamedTuple, Sequence

# --------------------------------------------------------------- 常量（词表与序）

#: 时点级弃权原因码（规格 §3.6 的 A0 十码；`A0_catalog_excluded` 只作旁注诊断，
#: 不作为时点级最终原因——裁决⑤）。
A0_REASON_CODES: tuple[str, ...] = (
    "A0_no_trigger",
    "A0_ev_below",
    "A0_opposite_conflict",
    "A0_already_holding",
    "A0_pending_unpriced",
    "A0_feature_unavailable",
    "A0_no_model_row",
    "A0_no_cost",
    "A0_warmup",
    "A0_catalog_excluded",
)

#: 原因码词表共 11 项（§3.6）：入场码模板 + 上面十个 A0 码。入场码用
#: `enter_reason(action)` 生成（`enter_<动作>`）。非法 OHLC 在输入层拒绝
#: （第六份裁决①），不是原因码。
REASON_VOCABULARY: tuple[str, ...] = ("enter_<action>",) + A0_REASON_CODES

#: 多原因并存时最终决定行的优先序——第六份裁决（2026-12-01）第二部分①修订后
#: **批准冻结**（早前"提案，待 codex 定"的顺序已被取代）。合格时点依次判：
#: 已持仓 → 必需特征故障 → 开放键双向冲突 → 有开放键则入场（`enter_<动作>`，
#: 不是弃权，故不在此常量内）→ 有完整定价键但均不过门 → 不可定价 → 无适用
#: 候选；不可定价内部固定 `A0_pending_unpriced > A0_no_model_row > A0_no_cost`
#: （即本常量里三者的相对顺序）。全局必需特征故障是**时点级事实**，须经
#: `decide_timepoint(feature_unavailable=True)` 显式输入（或在共同决策入口
#: 识别），不能先因查表失败记成缺模型——特征故障时不得记 `A0_no_model_row`。
FINAL_REASON_PRIORITY: tuple[str, ...] = (
    "A0_already_holding",
    "A0_feature_unavailable",
    "A0_opposite_conflict",
    "A0_ev_below",
    "A0_pending_unpriced",
    "A0_no_model_row",
    "A0_no_cost",
    "A0_no_trigger",
)

#: 候选级原因（`ActionQuote.candidate_reason` 的合法取值）。`A0_feature_unavailable`
#: 是特征故障候选的行级标记，只允许出现在 `decide_timepoint(feature_unavailable=True)`
#: 的时点（全局必需特征故障是显式输入——第六份裁决①；没有它就只能把查表失败
#: 记成 `A0_no_model_row`，正是裁决禁止的记法——所以保留这个码保住行级事实，
#: 最终决定行由优先序第 2 档统一记 `A0_feature_unavailable`）。
CANDIDATE_REASON_CODES: tuple[str, ...] = (
    "A0_no_model_row",
    "A0_no_cost",
    "A0_pending_unpriced",
    "A0_feature_unavailable",
)

#: D41 门倍数：净 EV 下界 ≥ 2 × 平均来回成本（等价毛 ≥ 3c）。固定 2，
#: 不开放成参数——非 D41 的门不属于本模块。
GATE_MULTIPLIER = 2.0

#: 入场种类（§3.1/§3.2）：市价下一根开盘立即入场，或待触发（挂单）入场。
ENTRY_KINDS: tuple[str, str] = ("market_next_open", "pending")

#: 回退层词表（§5.1：cell/parent/action/none；照录自查询结果，适配器不解释）。
LAYERS: tuple[str, ...] = ("cell", "parent", "action", "none")

_COST_UNIT = "R"          # 门是 2c_j 的 R 口径算术；其他单位 fail-closed 拒绝


def enter_reason(action: str) -> str:
    """入场原因码：`enter_<动作>`（§3.6 词表第一项）。"""
    if not isinstance(action, str) or not action:
        raise ValueError(f"动作非法：{action!r}")
    return f"enter_{action}"


def _is_reason_code(code) -> bool:
    """词表判定：十个 A0 码之一，或具体入场码 `enter_<动作>`。"""
    return code in A0_REASON_CODES \
        or (isinstance(code, str) and code.startswith("enter_"))


# --------------------------------------------------------------- 工具校验


def _require_str(value, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} 须为非空字符串，收到 {value!r}")
    return value


def _require_finite(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise ValueError(f"{name} 须为有限数，收到 {value!r}")
    return float(value)


def _require_int(value, name: str, *, minimum: int | None = None,
                 maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} 须为整数，收到 {value!r}")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} 须 ≥ {minimum}，收到 {value!r}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} 须 ≤ {maximum}，收到 {value!r}")
    return value


def _normalize_timepoint(value, name: str) -> str:
    """时间点规范化（评审 S4）：先**解析**再规范化——tz-aware datetime 或
    RFC 3339 时间串（须带 UTC 偏移，`Z` 或 ±hh:mm）统一折叠为
    'YYYY-MM-DDTHH:MM:SS[.ffffff]Z'（有亚秒才带小数节）。同一时刻的异写法
    （如 '…T13:00:00Z' 与 '…T08:00:00-05:00'）规范化后同键，不会成异键；
    naive datetime、无偏移或解析不了的时间串一律拒绝（fail-closed）。"""
    if isinstance(value, datetime):
        if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
            raise ValueError(f"{name} 须为带时区的时间戳（UTC），收到 {value!r}")
        dt = value
    elif isinstance(value, str):
        s = _require_str(value, name)
        text = s[:-1] + "+00:00" if s.endswith("Z") else s
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            raise ValueError(
                f"{name} 须为 RFC 3339 时间串（须带偏移）或 tz-aware "
                f"datetime，收到 {value!r}") from None
        if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
            raise ValueError(
                f"{name} 须带 UTC 偏移（RFC 3339），收到 {value!r}")
    else:
        raise ValueError(
            f"{name} 须为 RFC 3339 时间串或 tz-aware datetime，收到 {value!r}")
    dt = dt.astimezone(timezone.utc)
    base = dt.strftime("%Y-%m-%dT%H:%M:%S")
    if dt.microsecond:
        base += f".{dt.microsecond:06d}"
    return base + "Z"


def _require_rule_value(value, name: str) -> str | float:
    """障碍规则值：非空字符串或有限数（决策时已知的参数档）。bool 拒绝。"""
    if isinstance(value, str):
        return _require_str(value, name)
    return _require_finite(value, name)


def _require_cost(c_j, cost_source, cost_unit) -> None:
    _require_finite(c_j, "c_j")
    if c_j < 0:
        raise ValueError(f"c_j 须 ≥ 0，收到 {c_j!r}")
    _require_str(cost_source, "cost_source")
    if cost_unit != _COST_UNIT:
        raise ValueError(
            f"cost_unit 必须是 {_COST_UNIT!r}（门是 2c_j 的 R 口径），"
            f"收到 {cost_unit!r}")


# --------------------------------------------------------------- trade_key


class TradeKey(NamedTuple):
    """一笔交易的键（规格 §3.2；可哈希元组）。

    同键的候选是**别名**（同一笔交易）：全部留行、执行与收益各记一次。
    字段集合由裁决①钉死——未来开盘价与实际成交根 `e′` 没有落点，永不进键。
    与 T236-c／T237-3 共用字段表的对应：`decision_utc` ↔ `timepoint_utc`
    （决策时点/信息时点）；`symbol`、`card_version`、`entry_kind`、
    `entry_policy_hash` 同名直对；`horizon_bars`/`expiry_rule`/`cancel_rule`/
    `gap_rule`/`reentry_rule` 即"等待期限、取消规则和 K 由版本化键或规则
    引用给出"的键内落点（映射表见 docs/research/t237-2-adapter-2026-12-01.md）。
    """

    symbol: str                    # 品种
    card_version: str              # 卡版本
    timepoint_utc: str             # 信息时点（UTC，决策时点；共用字段表的
                                   # decision_utc）
    side: int                      # 方向 +1 / −1
    entry_kind: str                # market_next_open ｜ pending
    entry_rule_hash: str           # 决策时已知的入场规则的规范化哈希
                                   # （market_next_open 为常量；pending 为
                                   # 区间、最长等待、取消条件的哈希）
    entry_policy_hash: str         # 有效入场政策哈希（裁决①：绑定会改变该笔
                                   # 交易资格/入场/等待/取消/成交的规则才进键）
    atr_ref_bar_time: str          # ATR 参考根时间（裁决①）
    sl_rule: str | float           # 止损规则（决策时已知：规则串或数值参数）
    tp_rule: str | float           # 止盈规则（同上）
    horizon_bars: int              # K
    expiry_rule: str               # 到期语义
    cancel_rule: str               # 取消语义
    gap_rule: str                  # 跳空语义
    reentry_rule: str              # 重入语义


def trade_key(*, symbol: str, card_version: str, timepoint_utc, side: int,
              entry_kind: str, entry_rule_hash: str, entry_policy_hash: str,
              atr_ref_bar_time, sl_rule, tp_rule, horizon_bars: int,
              expiry_rule: str, cancel_rule: str, gap_rule: str,
              reentry_rule: str) -> TradeKey:
    """按规格 §3.2 的字段序构造并校验一笔交易的键（fail-closed）。"""
    key = TradeKey(
        symbol=_require_str(symbol, "symbol"),
        card_version=_require_str(card_version, "card_version"),
        timepoint_utc=_normalize_timepoint(timepoint_utc, "timepoint_utc"),
        side=_require_int(side, "side", minimum=-1, maximum=1),
        entry_kind=_require_str(entry_kind, "entry_kind"),
        entry_rule_hash=_require_str(entry_rule_hash, "entry_rule_hash"),
        entry_policy_hash=_require_str(entry_policy_hash, "entry_policy_hash"),
        atr_ref_bar_time=_normalize_timepoint(atr_ref_bar_time,
                                              "atr_ref_bar_time"),
        sl_rule=_require_rule_value(sl_rule, "sl_rule"),
        tp_rule=_require_rule_value(tp_rule, "tp_rule"),
        horizon_bars=_require_int(horizon_bars, "horizon_bars", minimum=1),
        expiry_rule=_require_str(expiry_rule, "expiry_rule"),
        cancel_rule=_require_str(cancel_rule, "cancel_rule"),
        gap_rule=_require_str(gap_rule, "gap_rule"),
        reentry_rule=_require_str(reentry_rule, "reentry_rule"),
    )
    if key.side not in (1, -1):
        raise ValueError(f"side 只能是 +1 或 −1，收到 {key.side!r}")
    if key.entry_kind not in ENTRY_KINDS:
        raise ValueError(
            f"entry_kind 须为 {ENTRY_KINDS} 之一，收到 {key.entry_kind!r}")
    return key


# --------------------------------------------------------------- ActionQuote


@dataclass(frozen=True)
class ActionQuote:
    """一行候选（规格 §3.1 候选行的输入侧 + §12 任务书；冻结数据类）。

    定价契约（fail-closed，构造时校验）：
    - **已定价**（`candidate_reason is None`）：`lower_net`（净 EV 下界，R，
      含成本；v1 路径由调用方用 `decision.ev_lower` 算好；v2 路径直接吃
      `lower_net`）、`c_j`（平均来回成本，R）与成本来源/单位须同时在场，
      单位必须 "R"（门是 `2c_j` 的 R 口径算术）。
    - **待入场**：`lower_net` 必须是"未成交记零后的**无条件**净 EV 下界"
      `lower_net_uncond`（裁决③；共用字段表同名）；门上成本 `c_j`（= 共用
      字段表的 `c_opportunity`）与该下界同一机会分母——"同源"由调用方保证
      （`denominator_id`/`weighting` 由调用方持有，适配器以 `cost_source`
      照录），构造函数校验配对齐全。只有两个边际下界（`p_fill` 与条件 EV）
      时**不许**构造已定价候选：记 `candidate_reason="A0_pending_unpriced"`，
      并把 `p_fill_lower` 与条件下界放进 `pending_marginals`（**纯旁注**，
      适配器永不读它做算术——无论条件收益正负都弃权，第六份裁决②同句重申）。
    - **未定价**：必须给候选级原因之一；`lower_net` 必须缺省。
      `A0_pending_unpriced` 只属于待入场候选（立即候选没有成交质量问题）。
    - `catalog_excluded=True`：白名单外候选——只旁注，不产生原因码、不抹掉
      本来合格的时点（裁决⑤；共用字段表的 `exclusion_reason` 是其机会层落点，
      "只有决策时已知的机械失格可记排除"）。

    记录列（`p_*`/`se_*`/`r_*`/`lower`/`guard`/`radius`/`layer`/版本/`n_obs`）
    照录自查询结果，适配器不解释、不用于决策；它们进时点表是为了满足
    裁决④"概率行与下界分别标明版本、日数、回退层"在行上的可追溯（对应共用
    字段表"模型可复算性"层：D40/D61 各自的 version/target_cell/selected_layer、
    日数或行数、成本单位与来源——行级落点为 `prob_version`/`estimator_version`/
    `layer`/`n_obs`/`cost_source`；`target_cell` 由调用方按（局面,动作,特征）
    在查询处对应）。
    """

    situation: str
    action: str
    side: int                       # 须与 trade_key.side 一致
    trade_key: TradeKey
    # —— 定价与门槛 ——
    lower_net: float | None = None  # 净 EV 下界（R，含成本）；待入场 =
                                    # lower_net_uncond（未成交记零后的无条件界）
    c_j: float | None = None        # 平均来回成本（R）；待入场 = c_opportunity
    cost_source: str | None = None  # 成本来源（追溯字段，裁决④；含分母/权重标识）
    cost_unit: str | None = None    # 成本单位；必须 "R"
    # —— 候选级原因与旁注 ——
    candidate_reason: str | None = None
    catalog_excluded: bool = False
    pending_marginals: tuple[float, float] | None = None   # 纯旁注，永不参与决策
    # —— 时点元数据（§3.1"决策时点"列；UTC 时间戳在 trade_key 里）——
    ny_hour: int | None = None      # 纽约本地小时 0–23（调用方换算好）
    weekday: int | None = None      # ISO 星期 0=周一…6=周日
    # —— 记录列：D40 概率行（v1 Wald 口径）——
    p_win: float | None = None
    p_loss: float | None = None
    p_time: float | None = None
    se_win: float | None = None
    se_loss: float | None = None
    r_win: float | None = None
    r_loss: float | None = None
    r_time: float | None = None
    # —— 记录列：V2-A 下界口径（T236；v2 目录接入 T237-6 后使用）——
    lower: float | None = None
    guard: float | None = None
    radius: float | None = None
    # —— 记录列：层与版本（裁决④在行上的落点）——
    layer: str | None = None        # cell / parent / action / none
    prob_version: str | None = None
    estimator_version: str | None = None
    n_obs: int | None = None        # v1 样本行数或 v2 计划/可见日数，照录

    def __post_init__(self):
        _require_str(self.situation, "situation")
        _require_str(self.action, "action")
        if not isinstance(self.trade_key, TradeKey):
            raise TypeError(
                f"trade_key 须为 TradeKey，收到 {type(self.trade_key).__name__}")
        if _require_int(self.side, "side") != self.trade_key.side:
            raise ValueError(
                f"side ({self.side!r}) 与 trade_key.side "
                f"({self.trade_key.side!r}) 不一致")
        if self.trade_key.entry_kind not in ENTRY_KINDS:
            raise ValueError(
                f"键的 entry_kind 非法：{self.trade_key.entry_kind!r}")
        if self.candidate_reason is not None \
                and self.candidate_reason not in CANDIDATE_REASON_CODES:
            raise ValueError(
                f"候选级原因须为 {CANDIDATE_REASON_CODES} 之一，"
                f"收到 {self.candidate_reason!r}")
        # 定价 / 未定价 二选一，fail-closed
        if self.candidate_reason is None:
            if self.lower_net is None or self.c_j is None \
                    or self.cost_source is None or self.cost_unit is None:
                raise ValueError(
                    "已定价候选必须带 lower_net、c_j、cost_source、cost_unit"
                    "（fail-closed：不缺省、不静默跳过）")
            _require_finite(self.lower_net, "lower_net")
            _require_cost(self.c_j, self.cost_source, self.cost_unit)
        else:
            if self.lower_net is not None:
                raise ValueError(
                    "未定价候选不得带 lower_net（要么定价、要么记候选级原因，"
                    "fail-closed）")
            if self.c_j is not None:
                # 未定价候选可照录成本（诊断用）；来源/单位仍须齐全
                _require_cost(self.c_j, self.cost_source, self.cost_unit)
        # 待入场专属校验（裁决③）
        if self.pending_marginals is not None:
            if self.trade_key.entry_kind != "pending":
                raise ValueError(
                    "pending_marginals 只属于待入场候选（entry_kind=pending）")
            if not (isinstance(self.pending_marginals, tuple)
                    and len(self.pending_marginals) == 2):
                raise ValueError(
                    "pending_marginals 须为 (p_fill_lower, lower_cond) 二元组")
            _require_finite(self.pending_marginals[0], "pending_marginals[0]")
            _require_finite(self.pending_marginals[1], "pending_marginals[1]")
            if self.candidate_reason != "A0_pending_unpriced":
                raise ValueError(
                    "给两个边际下界的候选必须记 A0_pending_unpriced"
                    "（裁决③：两个边际一律弃权，正负皆然）")
        if self.trade_key.entry_kind != "pending" \
                and self.candidate_reason == "A0_pending_unpriced":
            raise ValueError(
                "A0_pending_unpriced 只属于待入场候选（立即候选没有未成交质量）")
        # 时点元数据
        if self.ny_hour is not None:
            _require_int(self.ny_hour, "ny_hour", minimum=0, maximum=23)
        if self.weekday is not None:
            _require_int(self.weekday, "weekday", minimum=0, maximum=6)
        # 记录列（只查有限性/词表，不参与决策）
        for f in ("p_win", "p_loss", "p_time", "se_win", "se_loss",
                  "r_win", "r_loss", "r_time", "lower", "guard", "radius"):
            v = getattr(self, f)
            if v is not None:
                _require_finite(v, f)
        if self.layer is not None and self.layer not in LAYERS:
            raise ValueError(f"layer 须为 {LAYERS} 之一，收到 {self.layer!r}")
        if self.prob_version is not None:
            _require_str(self.prob_version, "prob_version")
        if self.estimator_version is not None:
            _require_str(self.estimator_version, "estimator_version")
        if self.n_obs is not None:
            _require_int(self.n_obs, "n_obs", minimum=0)
        if not isinstance(self.catalog_excluded, bool):
            raise ValueError(
                f"catalog_excluded 须为 bool，收到 {self.catalog_excluded!r}")


# --------------------------------------------------------------- 输出结构


@dataclass(frozen=True)
class CandidateRow:
    """时点表的一行候选 = 输入 `ActionQuote` + 适配器的计算列（§3.1）。"""

    situation: str
    action: str
    side: int
    trade_key: TradeKey
    entry_kind: str                  # 从键取（单一事实来源，§3.1 列）
    quote: ActionQuote               # 原始候选（含全部记录列）
    gate_pass: bool                  # 过门 bool（§3.1 列；未评估/键关闭 → False）
    gate_evaluated: bool             # 行的门算术是否真的被计算
    gate_threshold: float | None     # 门槛 2c_j（R；§3.1 列，可复算；无 c_j → None）
    key_open: bool | None            # 折叠后整键是否开放（未评估 → None）
    alias_of: int | None             # 指向代表行的下标；代表/无折叠 → None
    is_alias_representative: bool    # 仅当同键有 ≥2 条已定价别名时，代表行为
                                     # True（评审 S3）；单候选行与未定价行
                                     # 恒为 False——它们没有折叠可言
    candidate_reason: str | None
    catalog_excluded: bool


@dataclass(frozen=True)
class TimepointTable:
    """一个决策时点的表（§3.1）：全部候选行 + **恰一个**最终决定 + 原因码
    + 分母与诊断计数所需的字段（裁决⑤）。"""

    timepoint_utc: str | None
    ny_hour: int | None
    weekday: int | None
    rows: tuple[CandidateRow, ...]
    final_decision: str              # "enter_<动作>" 或 "A0"
    final_reason: str                # 词表 REASON_VOCABULARY 之一
    selected_trade_key: TradeKey | None
    in_denominator: bool             # 预热期 False（§3.6 A0_warmup 不入分母）
    # —— 计数与诊断（§3.3 三数 + §3.6 分计的逐时点原料）——
    n_open_keys: int
    same_side_multi_key_open: bool   # 同向两个不同键都过门（择优机会）
    opposite_conflict: bool          # 双向过门冲突
    priced_distinct_actions: int     # 可定价的不同（非 A0）动作数
    n_unpriced_candidates: int
    n_excluded_candidates: int


# --------------------------------------------------------------- 决策


def decide_timepoint(quotes: Sequence[ActionQuote], *, tie_order,
                     holding: bool = False, warmup: bool = False,
                     feature_unavailable: bool = False,
                     timepoint_utc=None) -> TimepointTable:
    """对一个决策时点做出恰好一项最终决定（规格 §3.1–§3.5；第六份裁决①）。

    参数
    ----
    quotes:
        本时点的全部候选（含不可定价与白名单外——都留行，§3.1）。
    tie_order:
        冻结的目录平手序（如 ("A1","A2","A3","A4")；占位目录用抽象标签同构）。
        全部候选的动作都必须在序内（fail-closed：没有序就没有确定性平手）。
    holding:
        状态机的持仓状态（调用方传入——适配器不写状态机）。
    warmup:
        本时点是否在预热期内（True → `A0_warmup`，不入分母）。
    feature_unavailable:
        本时点的**全局必需特征故障**（第六份裁决①：须作为显式输入或在共同
        决策入口识别，不能先因查表失败记成缺模型——特征故障时不得记
        `A0_no_model_row`）。True 时时点最终记 `A0_feature_unavailable`
        （入分母，优先序第 2 档）；与任何已定价候选矛盾（全局特征故障下
        不可能有已定价候选）→ `ValueError`。
    timepoint_utc:
        可选显式时点（空候选时点用）；给出时须与候选键里的时点一致。

    规则（按实现顺序，= FINAL_REASON_PRIORITY 的裁决序）：
    1. 预热 → `A0_warmup`，不入分母（不做门判定）；
    2. 持仓 → `A0_already_holding`，入分母（候选根本不参与估计）；
    3. 全局必需特征故障 → `A0_feature_unavailable`，入分母（候选行保留各自
       的行级原因；非法 OHLC 在输入层拒绝，不属于原因码——裁决①）；
    4. 已定价候选按 `trade_key` 分组折叠：同键别名全部留行、`alias_of` 指代表
       （同键别名可跨局面与动作——键不含动作字段，它是"同一笔交易"的标识，
       评审 S1）。代表取 `lower_net` 最低、平手按**目录序**（tie_order 中动作
       的位置），再按（局面, 动作, 输入序）兜底——内容+目录序，输入排列不
       影响结果（裁决①）；最终入场码以代表的动作命名（同一笔交易，动作标签
       取目录序最前者）。**完整定价键** = 键内非白名单外成员全部
       已定价；对完整定价键**逐别名**核 `lower_net_j − 2c_j ≥ 0`，任一不过 →
       关闭整键；含缺价成员的键不是完整定价键，一律不开放（裁决②："缺价或
       有一项不过就不开放该键"；混合用例③）；
    5. 开放键同向取代表下界最高（平手按 tie_order，再按键字典序）；
       双向同时过门 → `A0_opposite_conflict`（关闭键不参与，§3.4）；
    6. 有完整定价键但均不过门 → `A0_ev_below`（已定价的判定压过不可定价，
       混合用例②）；
    7. 只有不完整/不可定价候选 → 不可定价，按固定子序汇总
       `A0_pending_unpriced > A0_no_model_row > A0_no_cost`（裁决①，
       混合用例③）；
    8. 无任何适用候选（含只有白名单外候选）→ `A0_no_trigger`（混合用例④）。
    """
    if not isinstance(holding, bool) or not isinstance(warmup, bool) \
            or not isinstance(feature_unavailable, bool):
        raise TypeError(
            "holding、warmup 与 feature_unavailable 须为 bool")
    # tie_order：冻结序，fail-closed 校验
    if isinstance(tie_order, str) or not isinstance(tie_order, Sequence):
        raise TypeError(f"tie_order 须为字符串序列，收到 {tie_order!r}")
    tie_seq = tuple(tie_order)
    if not tie_seq:
        raise ValueError("tie_order 不能为空（没有序就没有确定性平手）")
    for a in tie_seq:
        _require_str(a, "tie_order 项")
    if len(set(tie_seq)) != len(tie_seq):
        raise ValueError(f"tie_order 有重复项：{tie_seq!r}")
    tie_index = {a: i for i, a in enumerate(tie_seq)}
    quotes = tuple(quotes)
    for q in quotes:
        if not isinstance(q, ActionQuote):
            raise TypeError(f"候选须为 ActionQuote，收到 {type(q).__name__}")
        if q.action not in tie_index:
            raise ValueError(
                f"动作 {q.action!r} 不在冻结序 tie_order 内（fail-closed）")
    # 时点一致性
    if timepoint_utc is not None:
        timepoint_utc = _normalize_timepoint(timepoint_utc, "timepoint_utc")
    tp_values = {q.trade_key.timepoint_utc for q in quotes}
    if len(tp_values) > 1:
        raise ValueError(f"一个时点只允许一个信息时点，收到 {sorted(tp_values)!r}")
    if tp_values and timepoint_utc is not None \
            and next(iter(tp_values)) != timepoint_utc:
        raise ValueError(
            f"显式 timepoint_utc ({timepoint_utc!r}) 与候选键里的时点 "
            f"({next(iter(tp_values))!r}) 不一致")
    ny_hours = {q.ny_hour for q in quotes if q.ny_hour is not None}
    if len(ny_hours) > 1:
        raise ValueError(f"候选的 ny_hour 不一致：{sorted(ny_hours)!r}")
    weekdays = {q.weekday for q in quotes if q.weekday is not None}
    if len(weekdays) > 1:
        raise ValueError(f"候选的 weekday 不一致：{sorted(weekdays)!r}")

    # 下标一律以 quotes 为基准；行序 = 输入序，但判定只依赖候选内容
    # （输入排列不影响结果——第六份裁决①）。
    priced_idx = [i for i, q in enumerate(quotes)
                  if q.candidate_reason is None and not q.catalog_excluded]
    unpriced_idx = [i for i, q in enumerate(quotes)
                    if q.candidate_reason is not None and not q.catalog_excluded]
    n_excluded = sum(1 for q in quotes if q.catalog_excluded)
    unpriced_set = set(unpriced_idx)
    priced_set = set(priced_idx)

    # 全局特征故障的一致性（第六份裁决①，fail-closed）：
    if feature_unavailable and priced_idx:
        raise ValueError(
            "feature_unavailable=True 与已定价候选矛盾（全局必需特征故障下"
            "不可能有已定价候选；fail-closed）")
    if not feature_unavailable \
            and any(quotes[i].candidate_reason == "A0_feature_unavailable"
                    for i in unpriced_idx):
        raise ValueError(
            "候选记了 A0_feature_unavailable 但未声明全局特征故障"
            "（feature_unavailable=True）——特征故障须显式输入，"
            "不能先因查表失败记成缺模型（第六份裁决①）")

    # 同键分组（白名单外不参与、只旁注；未定价候选属于同键）。**完整定价键**
    # = 非白名单外成员全部已定价（第六份裁决①混合用例③）。键不含动作字段——
    # 同键别名可跨局面与动作（键是"同一笔交易"的标识；评审 S1），代表只在
    # 已定价别名里取：`lower_net` 最低、平手按**目录序**（tie_order 里动作的
    # 位置），再按（局面, 动作, 输入序）——内容+目录序，输入排列不影响结果；
    # 最终入场码以代表的动作命名（同一笔交易，动作标签取目录序最前者）。
    groups: dict[TradeKey, list[int]] = {}
    for i, q in enumerate(quotes):
        if not q.catalog_excluded:
            groups.setdefault(q.trade_key, []).append(i)
    alias_of: dict[int, int] = {}
    rep_of_key: dict[TradeKey, int | None] = {}
    key_complete: dict[TradeKey, bool] = {}
    for key, idxs in groups.items():
        members_priced = [i for i in idxs if i in priced_set]
        key_complete[key] = len(members_priced) == len(idxs)
        if members_priced:
            order = sorted(members_priced,
                           key=lambda i: (quotes[i].lower_net,
                                          tie_index[quotes[i].action],
                                          quotes[i].situation,
                                          quotes[i].action, i))
            rep_of_key[key] = order[0]
            for i in order[1:]:
                alias_of[i] = order[0]
        else:
            rep_of_key[key] = None

    evaluated = not (warmup or holding or feature_unavailable)
    key_open: dict[TradeKey, bool] = {}
    gate_pass: dict[int, bool] = {}
    if evaluated:
        for key, idxs in groups.items():
            if not key_complete[key]:
                # 含缺价成员的键：不是完整定价键，一律不开放（混合用例③）；
                # 键内已定价成员的行也记不开放（gate_pass=False）
                key_open[key] = False
                for i in idxs:
                    if i in priced_set:
                        gate_pass[i] = False
                continue
            # 逐别名核门（裁决②）：任一别名 lower_net_j − 2c_j < 0 → 关闭整键
            ok = all(quotes[i].lower_net
                     - GATE_MULTIPLIER * quotes[i].c_j >= 0.0
                     for i in idxs)
            key_open[key] = ok
            for i in idxs:               # 开放键每个别名都过了门；关闭键全 False
                gate_pass[i] = ok

    open_keys = [k for k, ok in key_open.items() if ok] if evaluated else []
    n_open = len(open_keys)
    sides_open = {quotes[rep_of_key[k]].side for k in open_keys}
    opposite = len(sides_open) == 2
    same_side_multi = any(
        sum(1 for k in open_keys if quotes[rep_of_key[k]].side == s) >= 2
        for s in sides_open)
    n_complete_keys = sum(1 for v in key_complete.values() if v)

    # —— 最终决定（优先序 = FINAL_REASON_PRIORITY，第六份裁决①）——
    selected = None
    in_denominator = not warmup
    if warmup:
        final_decision, final_reason = "A0", "A0_warmup"
    elif holding:
        final_decision, final_reason = "A0", "A0_already_holding"
    elif feature_unavailable:
        final_decision, final_reason = "A0", "A0_feature_unavailable"
    elif opposite:
        final_decision, final_reason = "A0", "A0_opposite_conflict"
    elif n_open > 0:
        side = sides_open.pop()          # 无冲突 → 恰一个方向
        candidates = [k for k in open_keys if quotes[rep_of_key[k]].side == side]
        best = min(candidates,
                   key=lambda k: (-quotes[rep_of_key[k]].lower_net,
                                  tie_index[quotes[rep_of_key[k]].action],
                                  str(k)))
        final_decision = final_reason = enter_reason(quotes[rep_of_key[best]].action)
        selected = best
    elif evaluated and n_complete_keys > 0:
        # 有完整定价键但均不过门（混合用例②）
        final_decision, final_reason = "A0", "A0_ev_below"
    elif unpriced_idx:
        # 只有不完整/不可定价候选：不可定价，固定子序（混合用例③）
        final_decision = "A0"
        final_reason = next(code for code in FINAL_REASON_PRIORITY
                            if code in {quotes[i].candidate_reason
                                        for i in unpriced_idx})
    else:
        final_decision, final_reason = "A0", "A0_no_trigger"

    rep_set = set(alias_of.values())
    rows = []
    for idx, q in enumerate(quotes):
        threshold = (GATE_MULTIPLIER * q.c_j) if q.c_j is not None else None
        if q.candidate_reason is None and not q.catalog_excluded:
            if evaluated:
                gate_eval, gp, ko = True, gate_pass[idx], key_open[q.trade_key]
            else:
                # 预热/持仓/特征故障时不做门判定（裁决⑤/第六份裁决①）
                gate_eval, gp, ko = False, False, None
        elif q.candidate_reason is not None and not q.catalog_excluded:
            if evaluated:
                # 未定价成员：所在键不是完整定价键（key_open=False）或已关闭，
                # 自身不做门判定（候选级原因保留在行上——裁决①）
                gate_eval, gp, ko = False, False, key_open[q.trade_key]
            else:
                gate_eval, gp, ko = False, False, None
        else:
            # 白名单外只旁注，不产生门判定
            gate_eval, gp, ko = False, False, None
        rows.append(CandidateRow(
            situation=q.situation,
            action=q.action,
            side=q.side,
            trade_key=q.trade_key,
            entry_kind=q.trade_key.entry_kind,
            quote=q,
            gate_pass=gp,
            gate_evaluated=gate_eval,
            gate_threshold=threshold,
            key_open=ko,
            alias_of=alias_of.get(idx),
            is_alias_representative=(idx in rep_set),
            candidate_reason=q.candidate_reason,
            catalog_excluded=q.catalog_excluded,
        ))

    return TimepointTable(
        timepoint_utc=(next(iter(tp_values)) if tp_values else timepoint_utc),
        ny_hour=(next(iter(ny_hours)) if ny_hours else None),
        weekday=(next(iter(weekdays)) if weekdays else None),
        rows=tuple(rows),
        final_decision=final_decision,
        final_reason=final_reason,
        selected_trade_key=selected,
        in_denominator=in_denominator,
        n_open_keys=n_open,
        same_side_multi_key_open=same_side_multi,
        opposite_conflict=opposite,
        priced_distinct_actions=len({quotes[i].action for i in priced_idx}),
        n_unpriced_candidates=len(unpriced_idx),
        n_excluded_candidates=n_excluded,
    )


# --------------------------------------------------------------- 计数汇总


def aggregate_counts(tables: Sequence[TimepointTable]) -> dict:
    """对一串时点表做 §3.6 分类计数与 §3.3 三个诊断计数。

    不变式（§3.6）：`sum(reason_counts.values()) == n_in_denominator`——
    每个入分母的时点恰一个原因码。持仓期无新开仓（`A0_already_holding`）
    与实际空仓（`A0_no_trigger`）天然分码分计（裁决⑤）；预热单独计
    （`warmup_timepoints`，不入分母）。
    """
    tables = tuple(tables)
    for t in tables:
        if not isinstance(t, TimepointTable):
            raise TypeError(f"须为 TimepointTable，收到 {type(t).__name__}")
        if not _is_reason_code(t.final_reason):
            raise ValueError(f"原因码 {t.final_reason!r} 不在词表内")
    reason_counts: dict[str, int] = {}
    n_denom = n_warmup = n_a0 = n_enter = 0
    ct_multi = ct_arb = ct_conflict = 0
    for t in tables:
        if t.in_denominator:
            n_denom += 1
            reason_counts[t.final_reason] = \
                reason_counts.get(t.final_reason, 0) + 1
            if t.final_decision == "A0":
                n_a0 += 1
            else:
                n_enter += 1
        elif t.final_reason == "A0_warmup":
            n_warmup += 1
        if t.priced_distinct_actions >= 2:
            ct_multi += 1
        if t.same_side_multi_key_open:
            ct_arb += 1
        if t.opposite_conflict:
            ct_conflict += 1
    return {
        "n_timepoints": len(tables),
        "n_in_denominator": n_denom,
        "reason_counts": reason_counts,
        "warmup_timepoints": n_warmup,
        "a0_timepoints": n_a0,
        "enter_timepoints": n_enter,
        "ct_priced_multi_action": ct_multi,
        "ct_same_side_arbitrage": ct_arb,
        "ct_opposite_conflict": ct_conflict,
    }
