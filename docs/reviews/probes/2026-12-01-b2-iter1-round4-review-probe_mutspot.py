# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：probe_mutspot.py
# 原名：probe_mutspot4.py；来源：探针 M4 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第四轮评审——探针 M4：抽查实现者的变异自检存档（重点 3）。内存变异，不改任何文件。
用法（在被评审的工作树根目录）：python -B -u probe_mutspot4.py <评审临时目录> [MUT_ID ...]
做法：把实现者的插件（docs/reviews/probes/2026-12-01-b2-iter1-round4-mutprobe.py）原样拷到临时目录当 mutprobe.py，
按它自己的驱动里的（测试文件, -k）计划逐处重跑，外加评审方的核对插件 mutcheck（变异没在进程里生效 → 退出码 7，
记 NOT-APPLIED，不算杀也不算存活）。每处记：生效与否、被哪个测试杀（-rf 的失败用例名）、与存档是否一致。
另外对 3 处去掉 -k 跑整个测试文件，看是否照样被杀。一次一个 pytest 进程。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

REPO = os.getcwd()
tmp = sys.argv[1]
want = [a for a in sys.argv[2:] if not a.startswith("--")]
PY = sys.executable
ARCHIVE = os.path.join(REPO, "docs", "reviews", "probes", "2026-12-01-b2-iter1-round4-mutations.txt")
PLUGIN_SRC = os.path.join(REPO, "docs", "reviews", "probes", "2026-12-01-b2-iter1-round4-mutprobe.py")
E, W, S, D, L, R, O, F = ("tests/test_iterate_evaluator.py", "tests/test_iterate_walkforward.py",
                          "tests/test_iterate_spread_input.py", "tests/test_iterate_data.py", "tests/test_iterate_ledger.py",
                          "tests/test_iterate_round1.py", "tests/test_iterate_official.py", "tests/test_iterate_features.py")
PLAN = {   # 与实现者驱动里的 PLAN 逐字相同（只抄要抽查的）
    "M05": [(E, None), (W, "fold_returns_match")], "M08": [(E, None)],
    "R03": [(S, "watermark_at_or_after")], "H-BIND": [(D, "claim_fields_are_bound or store_without_content_fingerprint")],
    "T-DROP": [(E, "thin_hour")],
    "O-NET2": [(R, "dev_standard_requires or conjunction")], "O-DIFF": [(R, "dev_standard_requires or conjunction")],
    "O-G0-STD": [(R, "tr1_candidate_g0_failure or tr1_forced_all or conjunction")],
    "O-G0-CTRL": [(R, "tr1_control_g0_failure")], "O-G0-CAND": [(R, "tr1_candidate_g0_failure")],
    "O-N0": [(R, "tr2_n_and_dsr")], "O-N0-SQL": [(O, "primary_n_code_fingerprint")],
    "O-DIAG-SKIP": [(R, "tr2_replay_refuses_when_the_formal_n_changed or tr2_diag_mismatch")],
    "O-GATE-BACKFILL": [(R, "resume_backfills")], "O-GATE-BACKFILL1": [(R, "resume_backfills")],
    "GAP-CUT": [(W, "fold_segments_split or fold_runs_reset")], "GAP-GATE": [(W, "fold_runs_reset")],
    "O-GAPS": [(R, "in_fold_known_gap")],
    "HM-DF8": [(F, "hist_mean_month_rules")], "HM-DF9": [(F, "hist_mean_month_rules")],
    "HM-DF10": [(F, "hist_mean_month_rules or coverage_median")], "HM-WINDOW": [(F, "coverage_median or reports_missing_months")],
    "D-WIN": [(F, "donchian_window_definition")], "D-EXIT": [(F, "donchian_window_definition")],
    "D-LOOKBACK": [(F, "donchian_finite_window_is_invariant or donchian_lookback_bound")],
    "O-G3-SERIES": [(R, "dsr_diagnostics_use_the_g3_series")], "O-G3-PCT": [(W, "oos_returns_g3_is_bitwise")],
    "O-EXITS": [(R, "slots_table_matches or pure_long_requires")], "O-PURELONG": [(R, "end_to_end_with_shadow")],
    "O-TS2": [(R, "check_mode_accepts or needs_the_explicit_switch or cli_precheck")],
}
FULL_FILE = {"D-WIN": F, "GAP-CUT": W, "O-G3-PCT": W, "HM-DF10": F}        # 去掉 -k 跑整个文件的交叉核对
plugin_dir = tempfile.mkdtemp(prefix="b2-r4-mutprobe-", dir=tmp)
try:
    shutil.copyfile(PLUGIN_SRC, os.path.join(plugin_dir, "mutprobe.py"))
    shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mutcheck.py"), os.path.join(plugin_dir, "mutcheck.py"))
    archived = {}
    for line in open(ARCHIVE, encoding="utf-8"):
        m = re.match(r"^(\S+)\s+(KILLED by \S+|SURVIVED|HARNESS-ERROR)", line)
        if m:
            archived[m.group(1)] = m.group(2)
    print("B2 第四轮评审 — 探针 M4（抽查实现者的变异自检）")
    print(f"   存档 {os.path.basename(ARCHIVE)}：{len(archived)} 处（被杀 {sum(1 for v in archived.values() if v.startswith('KILLED'))}）；"
          f"插件原样拷贝：{os.path.getsize(PLUGIN_SRC)} 字节")
    ids = want or list(PLAN)
    agree, disagree, not_applied = 0, [], []

    def run(mid, f, k):
        args = [PY, "-B", "-m", "pytest", f, "-q", "-x", "-p", "no:cacheprovider", "-p", "mutprobe", "-p", "mutcheck",
                "--tb=no", "-rf"]
        if k:
            args += ["-k", k]
        env = dict(os.environ, PYTHONUTF8="1", MUT=mid, PYTHONPATH=plugin_dir + os.pathsep + os.path.join(REPO, "src"),
                   PYTHONDONTWRITEBYTECODE="1")
        t0 = time.time()
        p = subprocess.run(args, cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = p.stdout + p.stderr
        last = out.strip().splitlines()[-1] if out.strip() else ""
        names = sorted({m.group(1) for m in re.finditer(r"^FAILED tests/[^\s:]+::(\w+)", out, re.M)})
        return p.returncode, last, names, ("锚文本" in out), round(time.time() - t0, 1)

    for mid in ids:
        status, killer, names = None, None, []
        for f, k in PLAN[mid]:
            rc, last, names, anchor_fail, secs = run(mid, f, k)
            if anchor_fail:
                status, killer = "HARNESS", f
                break
            if rc == 7:
                status, killer = "NOT-APPLIED", f
                break
            if rc != 0 and "failed" in last:
                status, killer = "KILLED", f
                break
            if "error" in last and "failed" not in last and rc != 0:
                status, killer = "HARNESS", f
                break
        else:
            status = "SURVIVED"
        arch = archived.get(mid, "?")
        ok = (status == "KILLED" and arch.startswith("KILLED"))
        agree += ok
        if not ok:
            disagree.append(mid)
        if status == "NOT-APPLIED":
            not_applied.append(mid)
        print(f"   {mid:<16} 复跑 {status:<11} by {os.path.basename(killer) if killer else '—':<28} 变红：{'、'.join(names[:3]) or '—'}"
              f"{'…' if len(names) > 3 else ''}（{secs}s）| 存档 {arch}")
    print(f"\n   抽查 {len(ids)} 处：与存档一致（都是被杀、且变异确实生效）{agree} 处；不一致 {disagree or '无'}；没生效 {not_applied or '无'}")
    print("\n=== 去掉 -k 跑整个测试文件（交叉核对） ===")
    for mid, f in FULL_FILE.items():
        rc, last, names, anchor_fail, secs = run(mid, f, None)
        print(f"   {mid:<16} 整个 {os.path.basename(f):<30} rc={rc} {last}；变红 {len(names)} 个：{'、'.join(names[:4])}{'…' if len(names) > 4 else ''}（{secs}s）")
finally:
    shutil.rmtree(plugin_dir, ignore_errors=True)
print("\nSUMMARY: fail=0")
