# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：mutations.py
# 原名：probe_mut4.py；来源：评审方定向变异驱动；插件沿用 docs/reviews/probes/2026-11-30-b2-iter1-review-mutprobe.py
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第四轮评审——评审方自己的定向变异（内存里改被评审模块的源码，不改文件；一次一个 pytest 进程，串行）。
用法（在被评审的工作树根目录）：python -B -u probe_mut4.py <评审临时目录> [MUT_ID ...]
插件：docs/reviews/probes/2026-11-30-b2-iter1-review-mutprobe.py（第一轮评审留下的，原样拷成评审临时目录 mymut/mutprobe.py；
每处替换必须恰好命中期望次数，否则 pytest 直接退出——没生效的不算数）。被杀只认测试失败（汇总行含 failed）。
针对本轮新代码：唐奇安有限窗、折内缺口分段、续跑补关卡、G0 必要条件、历史均值的月筛选、两套口径、薄桶输出。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time

REPO = os.getcwd()
tmp = sys.argv[1]
want = [a for a in sys.argv[2:] if not a.startswith("--")]
PY = sys.executable
PLUGIN_SRC = os.path.join(REPO, "docs", "reviews", "probes", "2026-11-30-b2-iter1-review-mutprobe.py")
LB, WF, RN, ST, SA, SI, R1 = ("mt5quant.research.iterate.library", "mt5quant.research.iterate.walkforward",
                             "mt5quant.research.iterate.runner", "mt5quant.research.iterate.strategies",
                             "mt5quant.research.iterate.stats", "mt5quant.research.iterate.spread_input",
                             "mt5quant.research.iterate.round1")
F, W, R, SA_T, S = ("tests/test_iterate_features.py", "tests/test_iterate_walkforward.py", "tests/test_iterate_round1.py",
                    "tests/test_iterate_stats.py", "tests/test_iterate_spread_input.py")
REPLAY_CALL = ('        if stage == "completed":                   # 同身份重放：重算核对，不写行、不占额度\n'
               '            out = proto.evaluate_slot(slot, bars, spec, costs, spread_model, symbol, probes=probes,\n'
               '                                      known_gaps=known_gaps)')
MUTS = {
    "X1": ("唐奇安 trend_target：计时窗口多含一根（720 → 721）", LB,
           [("    long_now = (bl >= 0) & (bl > t - window) & (bl > xl)", "    long_now = (bl >= 0) & (bl > t - window - 1) & (bl > xl)", 1)],
           [(F, "donchian_window_definition or donchian_finite_window_is_invariant")]),
    "X2": ("唐奇安 donchian_window：不把对侧突破并进出场印（预期等价：BS ⟹ XL）", LB,
           [("    return trend_target(bl, xl | bs, bs, xs | bl, int(window))", "    return trend_target(bl, xl, bs, xs, int(window))", 1)],
           [(F, "donchian_window_definition or donchian_finite_window_is_invariant")]),
    "X3": ("fold_runs：窗内仍持仓的成交不含恰在测试窗首根出场的那笔", WF,
           [("            open_in_test = (exit_t >= test_start_time).to_numpy()", "            open_in_test = (exit_t > test_start_time).to_numpy()", 1)],
           [(R, "pure_long_requires or in_fold_known_gap or nonzero_cost")]),
    "X4": ("EntryGate 不拦（缺口后立即可以开仓）", WF,
           [("            sig.iloc[:self._allow_from] = 0", "            sig.iloc[:0] = 0", 1)],
           [(W, "fold_runs_reset")]),
    "X5": ("fold_segments：切口提前一根（缺口前最后一根被划到缺口后那段）", WF,
           [("                cuts.add(i + 1)", "                cuts.add(i)", 1)],
           [(W, "fold_segments_split or fold_runs_reset")]),
    "X6": ("oos_returns（G3 口径）：少带测试窗首根之前的那一根（序列整体错后一根）", WF,
           [("        tail = equity.iloc[t1_offset - 1:t1_offset + n_test]", "        tail = equity.iloc[t1_offset:t1_offset + n_test + 1]", 1)],
           [(W, "oos_returns_g3_is_bitwise or fold_returns_match")]),
    "X7": ("续跑时已有 run 也重写一条", RN,
           [("            if not ledger.has_run(card_id):", "            if True:", 1)],
           [(R, "resume_backfills")]),
    "X8": ("首规格经济标准不过也不评估改进规格", RN,
           [('            elif not standard(proto.ROUTING_FIRST)["passed"]:', "            elif False:", 1)],
           [(R, "improvement_spec_only or order_and_sealing")]),
    "X9": ("开发段标准：不再要求对照的 G0 通过", RN,
           [('    g0_ok = bool(out["g0"]["passed"]) and (control is None or bool(control["g0"]["passed"]))',
             '    g0_ok = bool(out["g0"]["passed"])', 1)],
           [(R, "conjunction or tr1_control")]),
    "X10": ("历史均值：中位数把没有 bar 的月（0 根）也算进去", ST,
            [('    with_bars = table[table["bars"] > 0]["bars"]', '    with_bars = table["bars"]', 1)],
            [(F, "hist_mean_month_rules or coverage_median")]),
    "X11": ("G3 口径的日收益按日求和而不是复合", SA,
            [("    return r.groupby(level=0).prod() - 1.0", "    return r.groupby(level=0).sum() - 1.0", 1)],
            [(SA_T, "daily_returns_compounded")]),
    "X12": ("薄桶摘要：薄桶小时也标成可开", SI,
            [('"thin": h in thin, "tradable": h not in missing}', '"thin": h in thin, "tradable": True}', 1)],
            [(S, "spread_summary_reports")]),
    "X13": ("延迟一根变体其实没延迟", R1,
            [("    d = stitch(runs(costs, values=values_full, shift=1))", "    d = stitch(runs(costs, values=values_full, shift=0))", 1)],
            [(R, "fold_variants")]),
    "X14": ("spread-only 断言不看滑点事件小时", RN,
            [("    if slip.event_hours:", "    if False:", 1)],
            [(R, "spread_only_assertion")]),
    "X15": ("关卡补齐的条件写反（缺的不补、有的重写）", RN,
            [('        if "B2.g0" not in existing:', '        if "B2.g0" in existing:', 1)],
            [(R, "resume_backfills or diag_gate_is_backfilled")]),
    "X16": ("重放分支不带已知缺口重算（有折内缺口时重放必然对不上）", RN,
            [(REPLAY_CALL, REPLAY_CALL.replace("known_gaps=known_gaps)", "known_gaps=())"), 1)],
            [(R, "in_fold_known_gap or same_command_twice")]),
    "X17": ("诊断关卡从不落盘", RN,
            [("            if stored is None:\n                if is_official:", "            if False:\n                if is_official:", 1)],
            [(R, "tr2_n_and_dsr or diag_gate_is_backfilled")]),
    "X18": ("post_gap 标记恒为假（缺口后的段不设防）", WF,
            [('    return [{"start": a, "stop": b, "post_gap": a != slice_start}', '    return [{"start": a, "stop": b, "post_gap": False}', 1)],
            [(W, "fold_runs_reset or fold_segments_split")]),
}
plugin_dir = os.path.join(tmp, "mymut")
os.makedirs(plugin_dir, exist_ok=True)
shutil.copyfile(PLUGIN_SRC, os.path.join(plugin_dir, "mutprobe.py"))
log = os.path.join(tmp, "mymut.log")
ids = want or list(MUTS)
survived, not_applied = [], []
print("B2 第四轮评审 — 评审方的定向变异（内存变异；一次一个 pytest 进程）")
for mid in ids:
    what, module, spec, plan = MUTS[mid]
    res = []
    for f, k in plan:
        if os.path.exists(log):
            os.remove(log)
        env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH=plugin_dir + os.pathsep + os.path.join(REPO, "src"),
                   PYTHONDONTWRITEBYTECODE="1", MUT_ID=mid, MUT_MODULE=module, MUT_SPEC=json.dumps(spec), MUT_LOG=log)
        args = [PY, "-B", "-m", "pytest", f, "-q", "-x", "-p", "no:cacheprovider", "--tb=no", "-rf", "-p", "mutprobe"]
        if k:
            args += ["-k", k]
        t0 = time.time()
        p = subprocess.run(args, cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = p.stdout + p.stderr
        lines = [l for l in p.stdout.splitlines() if l.strip()]
        summ = next((l for l in reversed(lines) if re.search(r"\d+ (passed|failed|error)", l)), out.strip().splitlines()[-1] if out.strip() else "?")
        names = sorted({m.group(1) for m in re.finditer(r"^FAILED tests/[^\s:]+::(\w+)", out, re.M)})
        applied = os.path.exists(log) and "已在内存里变异" in open(log, encoding="utf-8").read()
        res.append((f, k, p.returncode, summ, names, round(time.time() - t0, 1), applied))
        if p.returncode != 0:
            break
    if not res[0][6]:
        not_applied.append(mid)
        print(f"{mid} {what}\n   没有生效（锚文本或驱动问题）：{res[0][3][:120]}")
        continue
    if res[-1][2] == 0:
        survived.append(mid)
        print(f"{mid} {what}\n   SURVIVED —— {os.path.basename(res[-1][0])}[{res[-1][1]}] {res[-1][3]} ({res[-1][5]}s)")
    else:
        f, k, rc, summ, names, t, _ = res[-1]
        print(f"{mid} {what}\n   KILLED by {os.path.basename(f)}[{k}]: {summ} ({t}s)；变红：{'、'.join(names[:4])}{'…' if len(names) > 4 else ''}")
print(f"\n合计 {len(ids)} 处：生效 {len(ids) - len(not_applied)}，被杀 {len(ids) - len(not_applied) - len(survived)}，存活 {len(survived)}"
      + (f"（{', '.join(survived)}）" if survived else "") + f"，没有生效 {len(not_applied)}" + (f"（{', '.join(not_applied)}）" if not_applied else ""))
