"""B2 iter1 第三轮评审后的变异自检——驱动（一次一个 pytest 进程，串行；内存变异，不改文件）。

用法（在工作树根目录）：
    python -B docs/reviews/probes/2026-12-01-b2-iter1-round4-mutations.py [MUT_ID ...] [--write]

每处变异：对相关测试文件（必要时加 -k 只跑对应的用例）逐个起一个 pytest 子进程
（<解释器> -B -m pytest <文件> -q -x -p no:cacheprovider -p mutprobe --tb=no），第一个杀掉它的
文件之后不再跑其余文件（KILLED）；相关文件全部通过记 SURVIVED；插件自身出错（锚文本找不到等）
记 HARNESS-ERROR，不算杀。"被杀"只认测试失败（汇总行含 failed），不认收集/导入错误。
变异清单见同目录 2026-12-01-b2-iter1-round4-mutprobe.py 的 SPEC；输出存档
2026-12-01-b2-iter1-round4-mutations.txt。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PLUGIN = HERE / "2026-12-01-b2-iter1-round4-mutprobe.py"
py = sys.executable
E = "tests/test_iterate_evaluator.py"
W = "tests/test_iterate_walkforward.py"
S = "tests/test_iterate_spread_input.py"
D = "tests/test_iterate_data.py"
L = "tests/test_iterate_ledger.py"
R = "tests/test_iterate_round1.py"
O = "tests/test_iterate_official.py"
F = "tests/test_iterate_features.py"
# 变异 → [(测试文件, -k 过滤或 None)]
PLAN = {
    "M05": [(E, None), (W, "fold_returns_match")], "M08": [(E, None)], "M09": [(E, None)],
    "M11": [(W, "selection_for_every_window")], "M04": [(E, None)],
    "M10": [(S, "hour_table_validates")], "M13": [(R, "fold_variants")], "M15": [(D, None)],
    "R03": [(S, "watermark_at_or_after")], "R01": [(D, "requires_a_ledger")], "R04": [(L, None)],
    "H-REL": [(D, "release_before_read or read_failure")], "H-MATCH": [(D, "claim_fields_are_bound")],
    "H-CONTENT": [(D, "content_binding_must or identity_is_fixed")],
    "H-STATUS": [(D, "claim_once_release_before_read or claim_release_requires")],
    "H-BIND": [(D, "claim_fields_are_bound or store_without_content_fingerprint")],
    "T-DROP": [(E, "thin_hour")], "T-POP": [(S, "thin_bucket")],
    "W-CHECK": [(S, "watermark_must_be_consistent")], "W-VER": [(S, "watermark_is_bound")],
    "O-RESERVE": [(R, "reserve_happens_before")], "O-DATASHA": [(R, "data_fingerprint")],
    "O-NET": [(R, "dev_standard_requires or conjunction")], "O-NET2": [(R, "dev_standard_requires or conjunction")],
    "O-DIFF": [(R, "dev_standard_requires or conjunction")],
    "O-SEAL": [(R, "order_and_sealing or both_routing or improvement_spec_only")],
    "O-REPLAY": [(R, "replays_without_using_budget")], "O-FAILED": [(R, "failed_slot_is_terminal")],
    "O-CARDS": [(R, "card_map_must_cover")],
    "O-MODE-SHADOW": [(R, "check_mode or real_mode_refusals")],
    "O-MODE-FORCE": [(R, "check_mode or real_mode_refusals")],
    "O-MODE-SYNTH": [(R, "check_mode or real_mode_refusals")],
    "O-ZERO": [(R, "nonzero_cost_component")], "O-ZERO-COSTS": [(R, "spread_only_assertion")],
    "O-BUDGET": [(O, "budget_is_not_the_preregistered")],
    "O-TS2": [(R, "check_mode_accepts or needs_the_explicit_switch or cli_precheck")],
    "MR-WIN": [(F, "mr_finite_window_survives")], "MR-EXIT": [(F, "mr_finite_window_equals")],
    "D-WIN": [(F, "donchian_window_definition")], "D-EXIT": [(F, "donchian_window_definition")],
    "D-LOOKBACK": [(F, "donchian_finite_window_is_invariant or donchian_lookback_bound")],
    "O-G0-STD": [(R, "tr1_candidate_g0_failure or tr1_forced_all or conjunction")],
    "O-G0-CTRL": [(R, "tr1_control_g0_failure")],
    "O-G0-CAND": [(R, "tr1_candidate_g0_failure")],
    "O-N0": [(R, "tr2_n_and_dsr")], "O-N0-SQL": [(O, "primary_n_code_fingerprint")],
    "O-DIAG-SKIP": [(R, "tr2_replay_refuses_when_the_formal_n_changed or tr2_diag_mismatch")],
    "O-GATE-BACKFILL": [(R, "resume_backfills")], "O-GATE-BACKFILL1": [(R, "resume_backfills")],
    "GAP-CUT": [(W, "fold_segments_split or fold_runs_reset")],
    "GAP-GATE": [(W, "fold_runs_reset")],
    "O-GAPS": [(R, "in_fold_known_gap")],
    "HM-TRAIN": [(F, "hist_mean_baseline_definition")], "HM-MEAN": [(F, "hist_mean_baseline_definition")],
    "HM-MIN": [(F, "goes_flat_when_months")], "HM-ACTIVE": [(F, "hist_mean_baseline_definition")],
    "HM-DF8": [(F, "hist_mean_month_rules")], "HM-DF9": [(F, "hist_mean_month_rules")],
    "HM-DF10": [(F, "hist_mean_month_rules or coverage_median")], "HM-WINDOW": [(F, "coverage_median or reports_missing_months")],
    "O-G3-SERIES": [(R, "dsr_diagnostics_use_the_g3_series")], "O-DAILY-G3": [(R, "dsr_diagnostics_use_the_g3_series")],
    "O-G3-PCT": [(W, "oos_returns_g3_is_bitwise")],
    "O-EXITS": [(R, "slots_table_matches or pure_long_requires")], "O-PURELONG": [(R, "end_to_end_with_shadow")],
}
argv = [a for a in sys.argv[1:] if not a.startswith("--")]
ids = argv or list(PLAN)
plugin_dir = Path(tempfile.mkdtemp(prefix="b2-mutprobe-"))
try:
    shutil.copyfile(PLUGIN, plugin_dir / "mutprobe.py")
    rows = []
    for mid in ids:
        killed_by, ran, last = None, 0, ""
        for f, k in PLAN[mid]:
            ran += 1
            args = [py, "-B", "-m", "pytest", f, "-q", "-x", "-p", "no:cacheprovider", "-p", "mutprobe", "--tb=no"]
            if k:
                args += ["-k", k]
            env = {**os.environ, "PYTHONUTF8": "1", "MUT": mid,
                   "PYTHONPATH": str(plugin_dir) + os.pathsep + str(REPO / "src")}
            p = subprocess.run(args, cwd=str(REPO), env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            out = p.stdout + p.stderr
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if "锚文本" in out or ("error" in last and "failed" not in last):
                killed_by = "HARNESS-ERROR"
                break
            if p.returncode != 0 and "failed" in last:
                killed_by = f
                break
        status = ("SURVIVED" if not killed_by
                  else killed_by if killed_by.startswith("HARNESS") else "KILLED by " + killed_by)
        rows.append((mid, status, ran, last))
        print(f"{mid:<16} {status:<48} procs={ran}  | {last}", flush=True)
    surv = [r for r in rows if r[1] == "SURVIVED"]
    harness = [r for r in rows if r[1].startswith("HARNESS")]
    print(f"\n合计 {len(rows)} 处：被杀 {sum(1 for r in rows if r[1].startswith('KILLED'))}，"
          f"存活 {len(surv)}，驱动错误 {len(harness)}")
    if "--write" in sys.argv or os.environ.get("B2_MUT_WRITE"):
        out = HERE / "2026-12-01-b2-iter1-round4-mutations.txt"
        out.write_text(
            "B2 iter1 第三轮评审后的变异自检（研究子代理，2026-12-01；内存变异，不改文件；一次一个 pytest 进程）\n"
            "命令：python -B docs/reviews/probes/2026-12-01-b2-iter1-round4-mutations.py --write\n"
            "被杀只认测试失败（汇总行含 failed）；每处变异只跑对应的用例（-k）；端到端与正式 G3 对账用例不在变异面内"
            "（O-PURELONG 除外，它只有端到端能抓）。\n\n"
            + "\n".join(f"{m:<16} {s:<48} procs={n}  | {last}" for m, s, n, last in rows)
            + f"\n\n合计 {len(rows)} 处：被杀 {sum(1 for r in rows if r[1].startswith('KILLED'))}，"
              f"存活 {len(surv)}，驱动错误 {len(harness)}\n", encoding="utf-8")
        print(f"存档 → {out.name}")
finally:
    shutil.rmtree(plugin_dir, ignore_errors=True)
