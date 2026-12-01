"""B2 iter1 独立评审——变异测试驱动（内存变异，不改文件；一次一个 pytest 进程，串行）。

用法（在被评审的工作树根目录）：
    python -B mutations.py <评审临时目录> [--baseline-only]

每处变异：对相关的测试文件逐个起一个 pytest 子进程
（<解释器> -B -m pytest <文件> -q -p no:cacheprovider -p mutprobe），
第一个杀掉它的文件之后不再跑其余文件（记为 KILLED）；全部文件都没杀掉记为 SURVIVED。
不带 MUT_ID 时同一组命令是基线（插件惰性）。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time

REPO = os.getcwd()
tmp = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
E = "tests/test_iterate_evaluator.py"
W = "tests/test_iterate_walkforward.py"
R = "tests/test_iterate_runner.py"
S = "tests/test_iterate_stats.py"
F = "tests/test_iterate_features.py"
D = "tests/test_iterate_data.py"
L = "tests/test_iterate_ledger.py"
ALL = [L, D, F, E, W, R, S]

EVAL, WF, RUN, FEAT, DATA, LED = [f"mt5quant.research.iterate.{m}" for m in
                                  ("evaluator", "walkforward", "runner", "features", "data", "ledger")]

MUTATIONS = [
    ("M01", "评估器", EVAL, [("dj = int(desired[j - 1])", "dj = int(desired[j])", 1)],
     "信号 bar 改成成交 bar 自己的信号（同根收盘信号同根开盘成交 = 未来函数）", [E, W, R, S]),
    ("M02", "评估器", EVAL, [("""                elif lj - shj * lj <= sl:
                    close(j, sl, "stop")
                elif hj + shj * hj >= tp:
                    close(j, tp, "take_profit")""",
                              """                elif hj + shj * hj >= tp:
                    close(j, tp, "take_profit")
                elif lj - shj * lj <= sl:
                    close(j, sl, "stop")""", 1)],
     "多头同根止损止盈都及时改成止盈优先", [E, W, R, S]),
    ("M03", "评估器", EVAL, [('close(j, oj, "stop_gap")', 'close(j, sl, "stop_gap")', 2)],
     "跳空穿止损按止损价位成交（不再按更差的开盘价）", [E, W, R, S]),
    ("M04", "评估器", EVAL, [("lj - shj * lj <= sl", "lj <= sl", 1),
                             ("hj + shj * hj >= tp", "hj >= tp", 1),
                             ("hj + shj * hj >= sl", "hj >= sl", 1),
                             ("lj - shj * lj <= tp", "lj <= tp", 1)],
     "盘中止损止盈的触发判定去掉 ± 半点差（不再按 Bid/Ask 触发）", [E, W, R, S]),
    ("M05", "评估器", EVAL, [("unreal = (cj - sign(pos) * shj * cj - entry_px) * pos",
                             "unreal = (cj - entry_px) * pos", 1)],
     "收盘估值不计半个点差（持仓按中间价估值，不是可变现价）", [E, W, R, S]),
    ("M06", "评估器", EVAL, [("scost[j] += abs(pos) * (hs + sp)", "scost[j] += 0.0 * abs(pos) * (hs + sp)", 1)],
     "出场腿不计点差成本", [E, W, R, S]),
    ("M07", "评估器", EVAL, [(".dt.tz_convert(NY_TZ).dt.hour", ".dt.hour", 1)],
     "点差按 UTC 小时取，不按纽约本地小时", [E, W, R, S]),
    ("M08", "评估器", EVAL, [("a_sig = float(atr[j - 1])", "a_sig = float(atr[j])", 1)],
     "止损止盈价位改用成交 bar 的 ATR14（用到成交 bar 的高低收 = 未来函数）", [E, W, R, S]),
    ("M09", "评估器", EVAL, [("dist = float(size_dist[j - 1])", "dist = float(size_dist[j])", 1)],
     "定仓风险距离改用成交 bar 的（用到成交 bar 的收盘 = 未来函数）", [E, W, R, S]),
    ("M10", "评估器", EVAL, [('getattr(spread_model.stat(h, symbol=symbol), stat)',
                             'getattr(spread_model.stat(h, symbol=symbol), "p90")', 1)],
     "spread_table 忽略 stat 参数，median 口径也返回 p90", [E, W, R, S]),
    ("M11", "滚动评估", WF, [("r = sim.ret[t0:t1]", "r = sim.ret[t0 + 500:t1 + 500]", 1)],
     "打分窗口整体后移 500 根：训练窗最后 500 根换成测试窗最前 500 根（泄漏）", [W, R]),
    ("M12", "滚动评估", WF, [("k = int(labels[i])", "k = int(labels[i + 1]) if i + 1 < n else -1", 1)],
     "拼接时用下一根 bar 的状态（未来函数）", [W, R]),
    ("M13", "编排", RUN, [('("median_spread", {"stat": "median"}),', '("median_spread", {"stat": "p90"}),', 1)],
     "'中位点差'敏感性其实跑的是 p90", [R]),
    ("M14", "特征", FEAT, [('"dist_sma200": close / sma200 - 1.0,', '"dist_sma200": close.shift(-1) / sma200 - 1.0,', 1)],
     "距均线位置改用下一根 bar 的收盘（未来函数）", [F, W, R]),
    ("M15", "数据", DATA, [('table = pq.read_table(path, filters=[("time", "<", read_bound.to_pydatetime())])',
                           "table = pq.read_table(path)", 1)],
     "去掉谓词下推，全表读进来（只剩读后断言这一道防线）", [D, R]),
    ("M16", "台账", LED, [("if kind == \"trial\" and self.remaining() <= 0:", "if kind == \"trial\" and self.remaining() < 0:", 1)],
     "预算差一（允许 max_trials + 1 条）", [L, R]),
]


def run_pytest(files, mut=None):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH=HERE,
               PYTHONDONTWRITEBYTECODE="1")
    for k in ("MUT_ID", "MUT_MODULE", "MUT_SPEC"):
        env.pop(k, None)
    if mut:
        mid, _, module, spec, _, _ = mut
        env.update(MUT_ID=mid, MUT_MODULE=module, MUT_SPEC=json.dumps(spec))
    out = []
    log = os.path.join(tmp, "mutprobe.log")
    for f in files:
        if os.path.exists(log):
            os.remove(log)
        env["MUT_LOG"] = log
        t0 = time.time()
        p = subprocess.run([PY, "-B", "-m", "pytest", f, "-q", "-p", "no:cacheprovider", "--tb=no", "-rf",
                            "-p", "mutprobe"], cwd=REPO, env=env, capture_output=True, text=True,
                           encoding="utf-8")
        tail = [l for l in p.stdout.splitlines() if l.strip()]
        summary = next((l for l in reversed(tail) if re.search(r"\d+ (passed|failed|error)", l)), "?")
        failed = [l.split(" ")[1] for l in p.stdout.splitlines() if l.startswith("FAILED ")]
        probe = open(log, encoding="utf-8").read().splitlines() if os.path.exists(log) else []
        out.append((f, p.returncode, summary, failed, probe, round(time.time() - t0, 1)))
        if p.returncode != 0:
            break
    return out


mode = sys.argv[2] if len(sys.argv) > 2 else ""
if mode == "--baseline-only":
    print("B2 iter1 review — baseline（无变异；同一组命令，插件惰性）")
    tot = 0
    for f in ALL:
        res = run_pytest([f])[0]
        tot += int(re.search(r"(\d+) passed", res[2]).group(1)) if re.search(r"(\d+) passed", res[2]) else 0
        print(f"  {f}: rc={res[1]} {res[2]}  ({res[5]}s)")
    print(f"  合计 {tot} 条")
    sys.exit(0)

print("B2 iter1 review — mutations（内存里改被评审模块的源码，不改文件；一次一个 pytest 进程）")
survived = []
for mut in MUTATIONS:
    mid, area, module, spec, what, files = mut
    res = run_pytest(files, mut)
    if res[0][1] == 4 or not res[0][4]:
        print(f"{mid} [{area}] {what}\n   变异没有生效：{res[0][4]} {res[0][2]}")
        continue
    if res[-1][1] == 0:
        survived.append(mid)
        print(f"{mid} [{area}] {what}\n   SURVIVED —— 相关文件全部通过：" +
              "；".join(f"{os.path.basename(f)} {s} ({t}s)" for f, rc, s, _, _, t in res))
    else:
        f, rc, summary, failed, _, t = res[-1]
        names = sorted({x.split("::")[-1].split("[")[0] for x in failed})
        print(f"{mid} [{area}] {what}\n   KILLED by {os.path.basename(f)}: {summary} ({t}s)"
              + (f"；之前通过的文件：{', '.join(os.path.basename(x[0]) for x in res[:-1])}" if len(res) > 1 else ""))
        print("      变红的用例：" + "、".join(names[:8]) + ("…" if len(names) > 8 else ""))
print(f"\n合计 {len(MUTATIONS)} 处：被杀 {len(MUTATIONS) - len(survived)}，存活 {len(survived)}"
      + (f"（{', '.join(survived)}）" if survived else ""))
