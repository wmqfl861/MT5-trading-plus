"""B2 iter1 第三轮评审后的变异自检——pytest 插件（内存变异，不改文件）。

研究子代理对第三轮评审（对 fc854eb；TR1–TR3、TS1–TS7）与裁决六的跟进（2026-12-01）。上一轮的
39 处在本轮代码上重做（锚文本按新代码更新），另加本轮必改项的等价变异：TR1（封存 / 改进规格 /
停止推进都把 G0 当必要条件）、TR2（N 起点不含本轮 run、诊断落盘与核对、关卡补齐）、TR3（唐奇安
有限窗：计时窗、退出印、回看界）、折内缺口分段（切开 / 缺口后不开仓）、历史均值（三条月规则、
锚月不进中位数）、两套口径（DSR 吃 G3 序列、G3 日收益复合）、BuyHold（pure_long 须有成交、
试次身份按实际出场）、TS1（对 costs 对象断言）、TS2（彩排指向正式台账须显式开关）。评审上一轮
存活的 5 处测试缺口（DF8 / DF9 / DF10 / DF14 / F1）都在这里被杀。评估器直接走 A 层引擎，
M04 / M05 / M08 / M09 落在 mt5quant.backtest.engine_a 上（只在导入时替换源码，磁盘文件不动）。
由 2026-12-01-b2-iter1-round4-mutations.py 驱动：它把本文件复制成临时目录里的 mutprobe.py
再以 -p mutprobe 载入。
"""
import importlib.abc, importlib.machinery, importlib.util, os, sys

MUT = os.environ.get("MUT", "")
EA = "mt5quant.backtest.engine_a"
WF = "mt5quant.research.iterate.walkforward"
SI = "mt5quant.research.iterate.spread_input"
DT = "mt5quant.research.iterate.data"
LG = "mt5quant.research.iterate.ledger"
EV = "mt5quant.research.iterate.evaluator"
R1 = "mt5quant.research.iterate.round1"
RN = "mt5quant.research.iterate.runner"
LB = "mt5quant.research.iterate.library"
ST = "mt5quant.research.iterate.strategies"
OF = "mt5quant.research.iterate.official"
SPEC = {
    # ---- 上一轮的变异（锚文本按本轮代码核对） ----
    "M05": (EA, "mark = closes[j] + _bar_costs(j).spread_p90(symbol, int(ny_hours[j]),",
            "mark = closes[j] + 0.0 * _bar_costs(j).spread_p90(symbol, int(ny_hours[j]),"),
    "M08": (EA, "sig_bar = j - 1                       # SL/TP 用信号 bar 的 ATR（已收盘）",
            "sig_bar = j                           # SL/TP 用信号 bar 的 ATR（已收盘）"),
    "M09": (EA, "lots = lots_for_risk(capital, sizing.risk_fraction,\n                                     stop_k * entry_atr, cs,",
            "lots = lots_for_risk(capital, sizing.risk_fraction,\n                                     stop_k * float(atr_arr[j]), cs,"),
    "M11": (WF, 'seg = np.asarray(r, dtype="float64")[t0:t1]',
            'seg = np.asarray(r, dtype="float64")[t0 + 500:t1 + 500]'),
    "M04": (EA, "            if lows[j] + spr_low <= tp:\n                _close(j, tp - spr_low, \"take_profit\")",
            "            if lows[j] <= tp:\n                _close(j, tp - spr_low, \"take_profit\")"),
    "M10": (SI, "table = np.array([getattr(valid[h], stat) if h in valid else fallback",
            "table = np.array([valid[h].p90 if h in valid else fallback"),
    "M13": (R1, '("x1.5", scaled(costs, PRESSURE_SCALES[0])),', '("x1.5", scaled(costs, 1.0)),'),
    "M15": (DT, "    predicate = (t < read_bound.to_pydatetime()) | t.is_null()\n",
            "    predicate = t.is_null() | ~t.is_null()\n"),
    "R03": (SI, "    if last_ms >= bound_ms:", "    if False:"),
    "R01": (DT, "    if ledger is None or not hasattr(ledger, \"claim_record\") or not hasattr(ledger, \"release_holdout\"):",
            "    if False:"),
    "R04": (LG, "            if (max_trials is not None and int(max_trials) != self._budget) or \\",
            "            if False and (max_trials is not None and int(max_trials) != self._budget) or \\"),
    "H-REL": (DT, "    ledger.release_holdout(claim.claim_id)                  # 原子：claimed → released\n",
             "    pass  # 读之后才记为已用\n"),
    "H-MATCH": (DT, "    return all(record.get(k) == getattr(claim, k) for k in (", "    return True or all(record.get(k) == getattr(claim, k) for k in ("),
    "H-CONTENT": (DT, "    if not content or content != claim.content_sha256:", "    if False:"),
    "H-STATUS": (DT, "    if record[\"status\"] != CLAIM_OPEN:", "    if False:"),
    "H-BIND": (DT, "    content = series_identity(data_root, symbol, timeframe)[\"export_sha256\"]\n    if not content:",
              "    content = \"0\" * 64\n    if not content:"),      # TS5：指纹不由库算
    "T-DROP": (EV, "    effective, _thin = effective_model(spread_model, symbol,\n                                       min_days_per_hour=int(min_days_per_hour))",
              "    effective, _thin = spread_model, []"),
    "T-POP": (SI, "    for h in thin:\n        per[symbol].pop(h, None)\n", "    for h in thin:\n        pass\n"),
    "W-CHECK": (SI, "    consistency = _check_watermark(per[symbol], wm, symbol=symbol)", "    consistency = {}"),
    "W-VER": (EV, "        sha = spread_identity.get(\"spread_input_sha256\") or spread_identity[\"spread_model_sha256\"]",
             "        sha = spread_identity[\"spread_model_sha256\"]"),
    "O-RESERVE": (RN, "        res = ledger.reserve(ident[\"trial_key\"], identity_digest=ident[\"trial_key\"][:16])\n        rid = int(res[\"reservation_id\"])",
                 "        _first = proto.evaluate_slot(slot, bars, spec, costs, spread_model, symbol, probes=probes, known_gaps=known_gaps)\n"
                 "        res = ledger.reserve(ident[\"trial_key\"], identity_digest=ident[\"trial_key\"][:16])\n        rid = int(res[\"reservation_id\"])"),
    "O-DATASHA": (RN, "    data_sha = data_sha256(bars)", "    data_sha = \"constant-data\""),
    "O-NET": (RN, "        net_positive = out[\"oos\"][\"total_return\"] > 0", "        net_positive = out[\"oos\"][\"total_return\"] >= 0"),
    "O-NET2": (RN, "        net_positive = out[\"oos\"][\"total_return\"] > 0", "        net_positive = True"),
    "O-DIFF": (RN, "    passed = bool(g0_ok and net_positive and diff is not None and diff > 0)", "    passed = bool(g0_ok and net_positive and diff is not None and diff >= 0)"),
    "O-SEAL": (RN, "    for sid in (proto.ROUTING_FIRST, proto.ROUTING_IMPROVEMENT):", "    for sid in (proto.ROUTING_IMPROVEMENT, proto.ROUTING_FIRST):"),
    "O-REPLAY": (RN, "        if stage == \"completed\":                   # 同身份重放", "        if False:                   # 同身份重放"),
    "O-FAILED": (RN, "        if stage == \"failed\":                      # 终态", "        if False:                      # 终态"),
    "O-CARDS": (RN, "    missing = [s for s in proto.EVALUABLE_SLOTS if s not in card_map]", "    missing = []"),
    "O-MODE-SHADOW": (RN, "        if kind != OFFICIAL_KIND:", "        if False:"),
    "O-MODE-FORCE": (RN, "        if rehearse_all:\n            raise ProtocolError(\"真实入口拒绝强制全槽", "        if False:\n            raise ProtocolError(\"真实入口拒绝强制全槽"),
    "O-MODE-SYNTH": (RN, "        if synthetic:\n            raise ProtocolError(\"真实入口拒绝带合成标记的库\")", "        if False:\n            raise ProtocolError(\"真实入口拒绝带合成标记的库\")"),
    "O-ZERO": (RN, "    if bad:\n        raise ProtocolError(f\"{slot.slot_id}：成本口径声称 spread-only", "    if False:\n        raise ProtocolError(f\"{slot.slot_id}：成本口径声称 spread-only"),
    "O-ZERO-COSTS": (RN, "    if bad:\n        raise ProtocolError(f\"成本口径声称 spread-only，但装配出的 costs", "    if False:\n        raise ProtocolError(f\"成本口径声称 spread-only，但装配出的 costs"),
    "O-BUDGET": (RN, "    if ledger.budget() != proto.TRIAL_BUDGET:", "    if False:"),
    "O-TS2": (RN, "        if kind == OFFICIAL_KIND and not allow_official_in_rehearsal:", "        if False:"),
    "MR-WIN": (LB, "    long_now = (sup_li >= 0) & (sup_li > t - window) & (sup_li > ex_li)", "    long_now = (sup_li >= 0) & (sup_li > ex_li)"),
    "MR-EXIT": (LB, "    long_now = (sup_li >= 0) & (sup_li > t - window) & (sup_li > ex_li)", "    long_now = (sup_li >= 0) & (sup_li > t - window)"),
    # ---- 本轮：TR3 唐奇安有限窗 ----
    "D-WIN": (LB, "    long_now = (bl >= 0) & (bl > t - window) & (bl > xl)", "    long_now = (bl >= 0) & (bl > xl)"),
    "D-EXIT": (LB, "    long_now = (bl >= 0) & (bl > t - window) & (bl > xl)", "    long_now = (bl >= 0) & (bl > t - window)"),
    "D-LOOKBACK": (ST, "DONCHIAN_LOOKBACK = DONCHIAN_LOOKBACK_BOUND + 24", "DONCHIAN_LOOKBACK = DONCHIAN_LOOKBACK_BOUND - 200"),
    # ---- 本轮：TR1 G0 是推进的必要条件 ----
    "O-G0-STD": (RN, "    passed = bool(g0_ok and net_positive and diff is not None and diff > 0)", "    passed = bool(net_positive and diff is not None and diff > 0)"),
    "O-G0-CTRL": (RN, "        if slot.slot_id == proto.NO_ROUTE and not results[slot.slot_id][\"g0\"][\"passed\"]:", "        if False:"),
    "O-G0-CAND": (RN, "            if not results[slot.slot_id][\"g0\"][\"passed\"]:", "            if False:"),
    # ---- 本轮：TR2 N 的起点、诊断落盘与核对、关卡补齐 ----
    "O-N0": (RN, "    n_outside = (ledger.primary_n_outside_round() if hasattr(ledger, \"primary_n_outside_round\")",
             "    n_outside = (dict(ledger.primary_n_outside_round(), n=ledger.primary_n()) if hasattr(ledger, \"primary_n_outside_round\")"),
    "O-N0-SQL": (OF, "            \"WHERE round_id IS NULL OR round_id<>?\", (self.round_id,)).fetchall()",
                 "            \"WHERE 1=1\", ()).fetchall()"),
    "O-DIAG-SKIP": (RN, "            elif _canonical(stored) != _canonical(diag):", "            elif False:"),
    "O-GATE-BACKFILL": (RN, "        if \"B2.dev_segment\" not in existing:", "        if False:"),
    "O-GATE-BACKFILL1": (RN, "        if \"B2.g0\" not in existing:", "        if False:"),
    # ---- 本轮：折内已知缺口分段复位 ----
    "GAP-CUT": (WF, "            if pre[i] and post[i + 1]:\n                cuts.add(i + 1)", "            if pre[i] and post[i + 1]:\n                pass"),
    "GAP-GATE": (WF, "        if seg[\"post_gap\"]:\n            active = EntryGate(active, ENGINE_WARMUP_BARS)", "        if False:\n            active = EntryGate(active, ENGINE_WARMUP_BARS)"),
    "O-GAPS": (RN, "    known_gaps = load_known_gaps(data_root, symbol, timeframe, times)", "    known_gaps = []"),
    # ---- 本轮：历史均值（裁决六 B4） ----
    "HM-TRAIN": (ST, "        in_sample = bars[(times < cutoff).to_numpy()]", "        in_sample = bars"),
    "HM-MEAN": (ST, "        mean = float(statistics.fmean(complete[\"ret\"].to_numpy(dtype=\"float64\").tolist()))", "        mean = float(statistics.median(complete[\"ret\"].to_numpy(dtype=\"float64\").tolist()))"),
    "HM-MIN": (ST, "HIST_MEAN_MIN_MONTHS = 18 ", "HIST_MEAN_MIN_MONTHS = 0  "),
    "HM-ACTIVE": (ST, "        active = (times >= start).to_numpy()                # 测试窗首根起生效", "        active = np.ones(len(times), dtype=bool)                # 测试窗首根起生效"),
    "HM-DF8": (ST, "            if t[a0] < prev_month_start:\n                reason = \"anchor_not_in_previous_month\"", "            if False:\n                reason = \"anchor_not_in_previous_month\""),
    "HM-DF9": (ST, "        month_closed = end < len(t) or t[-1] + HIST_MEAN_MONTH_END_TOLERANCE.to_timedelta64() >= next_start", "        month_closed = True"),
    "HM-DF10": (ST, "    thin = table[\"bars\"].to_numpy() < np.ceil(thin_share * med)", "    thin = np.zeros(len(table), dtype=bool)"),
    "HM-WINDOW": (ST, "        table = table[(table[\"month\"].to_numpy() >= start) & (table[\"month\"].to_numpy() < stop)]", "        table = table"),
    # ---- 本轮：两套口径 ----
    "O-G3-SERIES": (RN, "    series_g3 = {k: v[\"oos_series_g3\"][\"ret\"].to_numpy() for k, v in results.items()}", "    series_g3 = {k: v[\"oos_series\"][\"ret\"].to_numpy() for k, v in results.items()}"),
    "O-DAILY-G3": (RN, "        daily = daily_returns_compounded\n", "        daily = None\n"),
    "O-G3-PCT": (WF, "    return tail.pct_change().dropna().to_numpy(dtype=\"float64\")", "    return np.diff(tail.to_numpy(dtype=\"float64\")) / tail.to_numpy(dtype=\"float64\")[:-1]"),
    # ---- 本轮：BuyHold 条款（裁决六 A8） ----
    "O-EXITS": (R1, "    return [getattr(rules, \"stop_loss_atr\", None), getattr(rules, \"take_profit_atr\", None)]", "    return [2.0, 3.0]"),
    "O-PURELONG": (R1, "           \"pure_long\": bool(len(trades) > 0 and (trades[\"side\"] == \"long\").all()),", "           \"pure_long\": bool((trades[\"side\"] == \"long\").all()),"),
}


class _Loader(importlib.abc.Loader):
    def __init__(self, inner, name, old, new):
        self._inner, self._name, self._old, self._new = inner, name, old, new

    def create_module(self, spec):
        return self._inner.create_module(spec)

    def exec_module(self, module):
        src = self._inner.get_source(self._name)
        if self._old not in src:
            raise RuntimeError(f"变异 {MUT} 的锚文本在 {self._name} 里找不到")
        src = src.replace(self._old, self._new)
        module.__spec__.loader = self._inner
        exec(compile(src, module.__spec__.origin, "exec"), module.__dict__)
        import builtins
        builtins._MUT_APPLIED = getattr(builtins, "_MUT_APPLIED", []) + [MUT]


class _Finder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if not MUT or fullname != SPEC[MUT][0]:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or not hasattr(spec.loader, "get_source"):
            return None
        name, old, new = SPEC[MUT]
        spec.loader = _Loader(spec.loader, name, old, new)
        return spec


if MUT:
    sys.meta_path.insert(0, _Finder())
