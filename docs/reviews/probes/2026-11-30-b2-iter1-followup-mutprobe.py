"""B2 iter1 评审后的变异自检——pytest 插件（内存变异，不改文件）。

研究子代理对评审 R5 的跟进（2026-11-30）：评审记录里存活的 M04、M05、M08、M09、M10、M11、M13
在评审后的代码上重做。评估器已改为直接走 A 层引擎，所以 M04/M05/M08/M09 的变异落在
mt5quant.backtest.engine_a 上（只在导入时替换源码，磁盘文件不动）——测试必须钉住"本线用到的
引擎语义"（收盘估值按引擎、止损止盈价位与定仓距离取信号 bar 的 ATR、空头按 Ask 触发）。
另加 R01/R03/R04/R15（评审必改项的等价变异）。由 2026-11-30-b2-iter1-followup-mutations.py 驱动：
它把本文件复制成临时目录里的 mutprobe.py 再以 -p mutprobe 载入。
"""
import importlib.abc, importlib.machinery, importlib.util, os, sys

MUT = os.environ.get("MUT", "")
SPEC = {
    # 评审 M05：收盘估值不计点差（空头按 Bid 而不是 Ask 估值）
    "M05": ("mt5quant.backtest.engine_a", "mark = closes[j] + _bar_costs(j).spread_p90(symbol, int(ny_hours[j]),",
            "mark = closes[j] + 0.0 * _bar_costs(j).spread_p90(symbol, int(ny_hours[j]),"),
    # 评审 M08：止损止盈价位改用成交 bar 的 ATR
    "M08": ("mt5quant.backtest.engine_a", "sig_bar = j - 1                       # SL/TP 用信号 bar 的 ATR（已收盘）",
            "sig_bar = j                           # SL/TP 用信号 bar 的 ATR（已收盘）"),
    # 评审 M09：定仓风险距离改用成交 bar 的 ATR
    "M09": ("mt5quant.backtest.engine_a", "lots = lots_for_risk(capital, sizing.risk_fraction,\n                                     stop_k * entry_atr, cs,",
            "lots = lots_for_risk(capital, sizing.risk_fraction,\n                                     stop_k * float(atr_arr[j]), cs,"),
    # 评审 M11：打分窗口后移 500 根（把测试窗最前 500 根算进训练分）
    "M11": ("mt5quant.research.iterate.walkforward", 'seg = np.asarray(r, dtype="float64")[t0:t1]',
            'seg = np.asarray(r, dtype="float64")[t0 + 500:t1 + 500]'),
    # 评审 M04：空头止盈触发判定去掉 Ask 侧点差
    "M04": ("mt5quant.backtest.engine_a", "            if lows[j] + spr_low <= tp:\n                _close(j, tp - spr_low, \"take_profit\")",
            "            if lows[j] <= tp:\n                _close(j, tp - spr_low, \"take_profit\")"),
    # 评审 M10：hour_table 忽略统计量
    "M10": ("mt5quant.research.iterate.spread_input", "table = np.array([getattr(valid[h], stat) if h in valid else fallback",
            "table = np.array([valid[h].p90 if h in valid else fallback"),
    # 评审 M13：点差 ×1.5 压力其实是 ×1.0
    "M13": ("mt5quant.research.iterate.round1", '("x1.5", scaled(costs, PRESSURE_SCALES[0])),',
            '("x1.5", scaled(costs, 1.0)),'),
    # 评审 M15：去掉谓词下推（靠读后断言拦）
    "M15": ("mt5quant.research.iterate.data", "    predicate = (t < read_bound.to_pydatetime()) | t.is_null()\n",
            "    predicate = t.is_null() | ~t.is_null()\n"),
    # R3：不核对点差输入的水位
    "R03": ("mt5quant.research.iterate.spread_input", "    if last_ms >= bound_ms:", "    if False:"),
    # R1：留出段不需要台账
    "R01": ("mt5quant.research.iterate.data", "    if ledger is None or not hasattr(ledger, \"claim_status\"):",
            "    if False:"),
    # R4：预算可以改
    "R04": ("mt5quant.research.iterate.ledger", "            if (max_trials is not None and int(max_trials) != self._budget) or \\",
            "            if False and (max_trials is not None and int(max_trials) != self._budget) or \\"),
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
        if "MUT_ANCHOR_OK" not in os.environ:
            pass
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
