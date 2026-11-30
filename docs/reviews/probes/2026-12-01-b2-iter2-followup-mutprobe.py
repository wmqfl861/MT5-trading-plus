"""B2 iter1 第二轮评审后的变异自检——pytest 插件（内存变异，不改文件）。

研究子代理对第二轮评审（复审对 97633ae；裁决五）的跟进（2026-12-01）：上一轮的 M04/M05/M08/M09/
M10/M11/M13/M15 与 R01/R03/R04 在本轮代码上重做（锚文本按新代码更新），另加本轮必改项的等价
变异：RR1（公开装载函数的边界参数）、RR2（续跑/重放/失败终态/卡号映射覆盖/真实入口三项拒绝）、
RS4（零分项断言）、RS5（薄桶）、RS6（水位核对与指纹）、RS7（先占位后计算、数据指纹进身份、
净收益 > 0、两个都达标时封存 0.35）、裁决五第 4 项（历史均值基准：只用训练窗、算术均值、
最少观测）、第 9 项（均值回归有限窗：最长持有、退出印）、第 7 项（发放前记为已用、凭证逐字段
核对、内容绑定）。评估器直接走 A 层引擎，所以 M04/M05/M08/M09 落在 mt5quant.backtest.engine_a
上（只在导入时替换源码，磁盘文件不动）。由 2026-12-01-b2-iter2-followup-mutations.py 驱动：
它把本文件复制成临时目录里的 mutprobe.py 再以 -p mutprobe 载入。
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
    # ---- 本轮：留出段领取（裁决五第 7 项、评审 RS1） ----
    "H-REL": (DT, "    ledger.release_holdout(claim.claim_id)                  # 原子：claimed → released\n",
             "    pass  # 读之后才记为已用\n"),
    "H-MATCH": (DT, "    return all(record.get(k) == getattr(claim, k) for k in (", "    return True or all(record.get(k) == getattr(claim, k) for k in ("),
    "H-CONTENT": (DT, "    if not content or content != claim.content_sha256:", "    if False:"),
    "H-STATUS": (DT, "    if record[\"status\"] != CLAIM_OPEN:", "    if False:"),
    # ---- 本轮：薄桶（RS5 / 裁决五） ----
    "T-DROP": (EV, "    effective, _thin = effective_model(spread_model, symbol,\n                                       min_days_per_hour=int(min_days_per_hour))",
              "    effective, _thin = spread_model, []"),
    "T-POP": (SI, "    for h in thin:\n        per[symbol].pop(h, None)\n", "    for h in thin:\n        pass\n"),
    # ---- 本轮：水位（RS6） ----
    "W-CHECK": (SI, "    consistency = _check_watermark(per[symbol], wm, symbol=symbol)", "    consistency = {}"),
    "W-VER": (EV, "        sha = spread_identity.get(\"spread_input_sha256\") or spread_identity[\"spread_model_sha256\"]",
             "        sha = spread_identity[\"spread_model_sha256\"]"),
    # ---- 本轮：编排（RR2、RS7） ----
    "O-RESERVE": (RN, "        res = ledger.reserve(ident[\"trial_key\"], identity_digest=ident[\"trial_key\"][:16])\n        rid = int(res[\"reservation_id\"])",
                 "        _first = proto.evaluate_slot(slot, bars, spec, costs, spread_model, symbol, probes=probes)\n"
                 "        res = ledger.reserve(ident[\"trial_key\"], identity_digest=ident[\"trial_key\"][:16])\n        rid = int(res[\"reservation_id\"])"),
    "O-DATASHA": (RN, "    data_sha = data_sha256(bars)", "    data_sha = \"constant-data\""),
    "O-NET": (RN, "        net_positive = out[\"oos\"][\"total_return\"] > 0", "        net_positive = out[\"oos\"][\"total_return\"] >= 0"),
    "O-NET2": (RN, "        net_positive = out[\"oos\"][\"total_return\"] > 0", "        net_positive = True"),
    "O-DIFF": (RN, "    passed = bool(net_positive and diff is not None and diff > 0)", "    passed = bool(net_positive and diff is not None and diff >= 0)"),
    "O-SEAL": (RN, "    for sid in (proto.ROUTING_FIRST, proto.ROUTING_IMPROVEMENT):", "    for sid in (proto.ROUTING_IMPROVEMENT, proto.ROUTING_FIRST):"),
    "O-REPLAY": (RN, "        if stage == \"completed\":                   # 同身份重放", "        if False:                   # 同身份重放"),
    "O-FAILED": (RN, "        if stage == \"failed\":                      # 终态", "        if False:                      # 终态"),
    "O-CARDS": (RN, "    missing = [s for s in proto.EVALUABLE_SLOTS if s not in card_map]", "    missing = []"),
    "O-MODE-SHADOW": (RN, "        if kind != OFFICIAL_KIND:", "        if False:"),
    "O-MODE-FORCE": (RN, "        if rehearse_all:\n            raise ProtocolError(\"真实入口拒绝强制全槽", "        if False:\n            raise ProtocolError(\"真实入口拒绝强制全槽"),
    "O-MODE-SYNTH": (RN, "        if synthetic:\n            raise ProtocolError(\"真实入口拒绝带合成标记的库\")", "        if False:\n            raise ProtocolError(\"真实入口拒绝带合成标记的库\")"),
    "O-ZERO": (RN, "    if bad:\n        raise ProtocolError(f\"{slot.slot_id}：成本口径声称 spread-only", "    if False:\n        raise ProtocolError(f\"{slot.slot_id}：成本口径声称 spread-only"),
    "O-BUDGET": (RN, "    if ledger.budget() != proto.TRIAL_BUDGET:", "    if False:"),
    # ---- 本轮：均值回归有限窗（裁决五第 9 项） ----
    "MR-WIN": (LB, "    long_now = (sup_li >= 0) & (sup_li > t - window) & (sup_li > ex_li)", "    long_now = (sup_li >= 0) & (sup_li > ex_li)"),
    "MR-EXIT": (LB, "    long_now = (sup_li >= 0) & (sup_li > t - window) & (sup_li > ex_li)", "    long_now = (sup_li >= 0) & (sup_li > t - window)"),
    # ---- 本轮：历史均值基准（裁决五第 4 项） ----
    "HM-TRAIN": (ST, "        in_sample = bars[(times < cutoff).to_numpy()]", "        in_sample = bars"),
    "HM-MEAN": (ST, "        mean = float(statistics.fmean(complete[\"ret\"].to_numpy(dtype=\"float64\").tolist()))", "        mean = float(statistics.median(complete[\"ret\"].to_numpy(dtype=\"float64\").tolist()))"),
    "HM-MIN": (ST, "HIST_MEAN_MIN_MONTHS = 18 ", "HIST_MEAN_MIN_MONTHS = 0  "),
    "HM-ACTIVE": (ST, "        active = (times >= start).to_numpy()                # 测试窗首根起生效", "        active = np.ones(len(times), dtype=bool)                # 测试窗首根起生效"),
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
