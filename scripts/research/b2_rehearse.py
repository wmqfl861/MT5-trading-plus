"""D67 彩排（B2 首轮）：目标 H1 命令在**合成数据 + 非零合成点差**上端到端走完诊断、
影子台账与沙盒正式库，逐阶段计时，报告入库（docs/research/rehearse-B2-R1-<UTC 时刻>.md）。

D67 原文：开轮前彩排——同一条命令在安慰剂输入上端到端跑通（含诊断与临时台账写入），
记录耗时；彩排报告是 A1 材料。现有 R4 彩排用 D1、零成本，覆盖不到这条路径（裁决三 G）。

安慰剂输入（预写规则，确定性；mt5quant.research.iterate.synthetic）：
- 合成 H1 研究库 A（缺省生成器）：2014–2016 每天一根、2017 起每小时一根；波动聚集 +
  三状态漂移。首规格在这个库上不达标——协议走"继续"路径（评估改进规格，总用量 7/8）。
- 合成 H1 研究库 B（封存路径安慰剂）：强趋势段与快速回归段交替，ER24 在趋势段高、
  在回归段低。首规格在这个库上达标——协议走"封存"路径（0.50 无占位，总用量 6/8）。
  它是为让首规格通过而构造的，只演示机械路径，不是任何证据；同时是 TR3 的反例库：
  旧的状态机版唐奇安在这里窗口不变性不过，有限窗版在全部抽样位置与固定种子下都过。
- 两库的留出段与锁箱段的行物理共在、价格为 NaN 哨兵；根下有 synthetic.json 标记。
- 非零合成点差：23 个纽约小时有桶（17 点缺），其中 3 点是薄桶（5 天）；中位数 / p90 /
  p99 互不相同；tick 水位严格早于留出段首根。

阶段（同一份沙盒，顺序执行、单进程）：

| 阶段 | 内容 |
| --- | --- |
| fixture | 两个合成库、影子 JSONL 台账、三本沙盒正式库（各登记轮次 trial_budget=8）、合成卡号表 |
| continue_shadow | 目标命令 + 影子台账 + 库 A + `--rehearse-all-slots`（机械彩排开关）：7/8 |
| continue_official | 目标命令 + 沙盒正式库 + 库 A + `--rehearse-all-slots`（经适配层 reserve_trial / record_run / record_gate）：7/8 |
| natural_continue | 目标命令 + 影子台账 + 库 A，**不带**开关：首规格自然不达标 → 评估 0.50 → 7/8（裁决六 B7） |
| sealed_official | 目标命令 + 沙盒正式库 + 库 B，**不带**开关：首规格通过即封存、0.50 无占位、6/8 |
| resume_replay | 封存路径同一条命令再跑一遍：6 个名额重算核对一致、不占额度、无新占位/新运行；N（主 / 保守）与 DSR 逐项相同（评审 TR2） |
| resume_gates | 沙盒正式库：成功 run 落盘后、第二条诊断关卡写入前中断 → 目标命令续跑补齐关卡、不新增试次（裁决六 A 节） |
| g0_store_b | 库 B 上 4 个名额 × 固定 7 个种子（名额号种子 + 6 个固定整数）的 G0：截断 + 窗口不变性 100 探针 + 连续 500 根 + 静态扫描，全部通过；报实际覆盖（裁决六 B1） |
| real_entry_refusals | 真实入口的三项拒绝（影子台账、强制全槽、带合成标记的库）、彩排入口对无标记库的拒绝、彩排指向正式台账没有显式开关的拒绝：都在任何占位之前退出非零 |
| holdout_gate | 留出段的闸：没有开关；固定身份 + 内容指纹由库自算；另一本台账的同号凭证被拒；发放前即记为已用；领取一次；失败也计用 |
| ledger_verify | 两份影子台账链核对 + 链外锚（文件 sha256 / 行数 / 末行链头，评审 S2）；三本沙盒正式库的链核对与足迹 |

研究纪律红线（机器保证并写进报告）：纯离线合成——不读真实研究库/主库（数据根是
系统临时目录下自建的沙盒库）；不写正式台账（沙盒里的"正式库"是临时文件）；不彩排
G5、不产生任何批准动作；不改 config/（gates.toml / sessions.toml 只读）。

覆盖边界（如实声明）：卡号是合成的；正式运行的前置（bt round open、A1、真实卡登记）不在
彩排面内；封存路径安慰剂的通过是构造出来的；彩排证明的是控制流、账务足迹、拒绝顺序、
资源耗时与 G0 反例，不证明策略有效、阈值合理、真实功效或真实成本（裁决六 B7）。

行数说明（D71）：本脚本超过 300 行——十个阶段各一个函数（都要把机械检查写进报告）、报告渲染
与主流程；它是彩排的单一入口，拆开会让"彩排做了哪几步"散在多处。

用法（仓库根目录）：python -B scripts/research/b2_rehearse.py [--keep-sandbox] [--probes 100]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from mt5quant.research.iterate.strategies import DonchianTrend  # noqa: E402 —— 对照用旧状态机版的基类

TARGET = REPO_ROOT / "scripts" / "research" / "b2_iterate.py"
ROUND_CONTINUE = "R-B2-REHEARSAL"
ROUND_NATURAL = "R-B2-REHEARSAL-NATURAL"
ROUND_SEALED = "R-B2-REHEARSAL-SEALED"
ROUND_GATES = "R-B2-REHEARSAL-GATES"
SLOTS = ("no_route", "route_er035", "route_er050", "trend_only", "range_only", "buy_hold",
         "hist_mean_baseline")
SEALED_PATH_SLOTS = ("no_route", "route_er035", "trend_only", "range_only", "buy_hold",
                     "hist_mean_baseline")
G0_USERS = ("trend_only", "no_route", "route_er035", "route_er050")
G0_EXTRA_SEEDS = (1, 2, 3, 4, 5, 6)          # 固定规则：名额号种子（crc32）之外再加这 6 个 → 共 7 个
STAGE_TIMEOUT_S = 1800


def _git_head() -> dict:
    def run(*args):
        return subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True,
                              text=True, check=False).stdout.strip()
    return {"branch": run("rev-parse", "--abbrev-ref", "HEAD"), "commit": run("rev-parse", "HEAD"),
            "dirty_tracked": bool(run("status", "--porcelain", "--untracked-files=no"))}


def _open_round(path: Path, round_id: str) -> None:
    from mt5quant.research.ledger import Ledger
    with Ledger(str(path)) as led:
        led.record_round_open(
            round_id=round_id, candidates=["C9REH"], trial_budget=8, lockbox_uses_max=1,
            dsr_trial_scope="rounds_lineage", advance_rule="rehearsal", close_rule="rehearsal",
            approved_by="rehearsal-inherited-field", evaluation={"C9REH": {}},
            toml_sha256="0" * 64, git_commit=_git_head()["commit"])


def _cards(sb: Path) -> dict:
    return {sid: [f"C9REH-{i + 1:02d}", 1] for i, sid in enumerate(SLOTS)}


def stage_fixture(sb: Path, probes: int) -> dict:
    from mt5quant.research.iterate import synthetic
    synthetic.make_synthetic_store(sb / "store")                       # 库 A：继续路径
    synthetic.make_synthetic_store(sb / "store-sealed", regimed=True)  # 库 B：封存路径安慰剂 / TR3 反例库
    for name, rid in (("official.sqlite", ROUND_CONTINUE), ("official-sealed.sqlite", ROUND_SEALED),
                      ("official-gates.sqlite", ROUND_GATES)):
        _open_round(sb / name, rid)
    (sb / "cards.json").write_text(json.dumps(_cards(sb)), encoding="utf-8")
    # 无标记的库（彩排入口须拒绝）：库 A 去掉 synthetic.json 的副本
    shutil.copytree(sb / "store", sb / "store-unmarked")
    (sb / "store-unmarked" / "synthetic.json").unlink()
    return {"note": "合成库 A（继续路径）+ 库 B（封存路径安慰剂 / TR3 反例库）+ 无标记副本 + 两份影子台账 + "
                    "三本沙盒正式库（trial_budget=8）+ 合成卡号表",
            "probes": probes, "store_rows": int(len(synthetic.synth_times()))}


def _run_target(sb: Path, *, store: str, probes: int, ledger_args: list[str], mode: str,
                round_id: str, tag: str, log: dict, rehearse_all: bool,
                allow_official: bool = False) -> dict:
    out = sb / f"summary-{tag}.json"
    argv = [sys.executable, "-B", str(TARGET), "--mode", mode, "--data-root", str(sb / store),
            "--round-id", round_id, "--out", str(out), "--probes", str(probes),
            *(["--rehearse-all-slots"] if rehearse_all else []),
            *(["--allow-official-in-rehearsal"] if allow_official else []), *ledger_args]
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(argv, cwd=str(REPO_ROOT), env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=STAGE_TIMEOUT_S)
        rc, tail = proc.returncode, (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-14:]
    except subprocess.TimeoutExpired:
        rc, tail = -1, [f"超时（>{STAGE_TIMEOUT_S}s）"]
    elapsed = time.perf_counter() - t0
    log["argv"] = " ".join(a.replace(str(sb), "<沙盒>") for a in argv)
    log["rc"], log["seconds"], log["tail"] = rc, round(elapsed, 3), tail
    summary = None
    if out.exists():
        summary = json.loads(out.read_text(encoding="utf-8"))
    return {"summary": summary, "elapsed": elapsed, "rc": rc}


def _summarize_slots(res: dict, log: dict) -> None:
    slots = (res["summary"] or {}).get("slots", {})
    log["slot_seconds"] = {k: v.get("timings") for k, v in slots.items()}
    log["g0"] = {k: v["g0"]["passed"] for k, v in slots.items()}


def _expect(log: dict, **checks) -> bool:
    log["checks"] = dict(checks)
    return all(checks.values())


def _diag_fingerprint(summary: dict) -> dict:
    # T242/codex B-3：两列 N 改名（判定列 N_j=296 增量、披露列 N_d=74 增量）
    return {k: (v["diagnostic"]["dsr_v0_judgment"], v["diagnostic"]["dsr_v0_disclosure"],
                v["diagnostic"]["n_trials_judgment"], v["diagnostic"]["n_trials_disclosure"])
            for k, v in summary["slots"].items()}


def stage_continue_shadow(sb: Path, probes: int, log: dict) -> dict:
    res = _run_target(sb, store="store", probes=probes, mode="rehearsal",
                      ledger_args=["--shadow-ledger", str(sb / "shadow.jsonl")],
                      round_id=ROUND_CONTINUE, tag="shadow", log=log, rehearse_all=True)
    rows = [json.loads(line) for line in (sb / "shadow.jsonl").read_text(encoding="utf-8").splitlines() if line]
    kinds = [r["kind"] for r in rows]
    log["footprint"] = {k: kinds.count(k) for k in sorted(set(kinds))}
    log["first_row_kind"] = kinds[0] if kinds else None
    log["holdout_claims"] = kinds.count("holdout_claim")
    _summarize_slots(res, log)
    s = res["summary"] or {}
    d = s.get("decision", {})
    ok = _expect(log, rc0=res["rc"] == 0, used_7=s.get("ledger", {}).get("used") == 7,
                 improvement_evaluated=d.get("improvement_evaluated") is True,
                 nothing_sealed=not d.get("sealed_routing_spec"), nothing_stopped=d.get("stopped") is None,
                 observed_before_first_reservation=(
                     kinds.index("observed_in_sample") < kinds.index("trial_reserve")
                     if "trial_reserve" in kinds else False),
                 no_holdout_claim=log["holdout_claims"] == 0,
                 folds_9=all(v.get("n_folds") == 9 for v in s.get("slots", {}).values()),
                 diag_rows=kinds.count("trial_diag") == 7,
                 n_disclosure_81=s.get("prior_exposure", {}).get("n_trials_disclosure") == 81)
    return {"rc": 0 if ok else 1, "seconds": round(res["elapsed"], 3)}


def _official_footprint(path: Path, round_id: str) -> dict:
    conn = sqlite3.connect(str(path))
    try:
        return {"trial_reservations": conn.execute(
                    "SELECT COUNT(*) FROM trial_reservations WHERE round_id=?", (round_id,)).fetchone()[0],
                "runs": conn.execute("SELECT COUNT(*) FROM runs WHERE round_id=?", (round_id,)).fetchone()[0],
                "gates": conn.execute(
                    "SELECT COUNT(*) FROM gates WHERE run_id IN (SELECT run_id FROM runs WHERE round_id=?)",
                    (round_id,)).fetchone()[0],
                "lockbox_uses": conn.execute("SELECT COUNT(*) FROM lockbox_uses").fetchone()[0],
                "stages": dict(conn.execute(
                    "SELECT stage, COUNT(*) FROM trial_reservations WHERE round_id=? GROUP BY stage",
                    (round_id,)).fetchall())}
    finally:
        conn.close()


def stage_continue_official(sb: Path, probes: int, log: dict) -> dict:
    res = _run_target(sb, store="store", probes=probes, mode="rehearsal",
                      ledger_args=["--official-ledger", str(sb / "official.sqlite"),
                                   "--card-map", str(sb / "cards.json")],
                      round_id=ROUND_CONTINUE, tag="official", log=log, rehearse_all=True,
                      allow_official=True)
    fp = _official_footprint(sb / "official.sqlite", ROUND_CONTINUE)
    log["footprint"] = fp
    _summarize_slots(res, log)
    s = res["summary"] or {}
    ok = _expect(log, rc0=res["rc"] == 0, used_7=s.get("ledger", {}).get("used") == 7,
                 seven_reservations=fp["trial_reservations"] == 7, seven_runs=fp["runs"] == 7,
                 twentyone_gates=fp["gates"] == 21, all_completed=fp["stages"] == {"completed": 7},
                 no_lockbox_use=fp["lockbox_uses"] == 0,
                 no_claims=s.get("ledger", {}).get("holdout_claims") == 0)
    return {"rc": 0 if ok else 1, "seconds": round(res["elapsed"], 3)}


def stage_natural_continue(sb: Path, probes: int, log: dict) -> dict:
    """裁决六 B7：库 A 上不带强制开关的自然继续路径——首规格自然不达标 → 评估 0.50 → 7/8。"""
    res = _run_target(sb, store="store", probes=probes, mode="rehearsal",
                      ledger_args=["--shadow-ledger", str(sb / "shadow-natural.jsonl")],
                      round_id=ROUND_NATURAL, tag="natural", log=log, rehearse_all=False)
    rows = [json.loads(line) for line in (sb / "shadow-natural.jsonl").read_text(encoding="utf-8").splitlines() if line]
    kinds = [r["kind"] for r in rows]
    log["footprint"] = {k: kinds.count(k) for k in sorted(set(kinds))}
    s = res["summary"] or {}
    d = s.get("decision", {})
    first = (s.get("slots", {}).get("route_er035") or {}).get("diagnostic", {}).get("dev_standard", {})
    log["first_spec_dev_standard"] = first
    ok = _expect(log, rc0=res["rc"] == 0, used_7=s.get("ledger", {}).get("used") == 7,
                 force_all_off="--rehearse-all-slots" not in log["argv"],
                 improvement_evaluated=d.get("improvement_evaluated") is True,
                 nothing_sealed=not d.get("sealed_routing_spec"), nothing_stopped=d.get("stopped") is None,
                 first_spec_failed_economically=(first.get("g0_passed") is True and first.get("passed") is False),
                 seven_reservations=kinds.count("trial_reserve") == 7)
    return {"rc": 0 if ok else 1, "seconds": round(res["elapsed"], 3)}


def stage_sealed_official(sb: Path, probes: int, log: dict) -> dict:
    """裁决五第 10 项 / 六 B1：不带 --rehearse-all-slots，首规格通过即封存。"""
    res = _run_target(sb, store="store-sealed", probes=probes, mode="rehearsal",
                      ledger_args=["--official-ledger", str(sb / "official-sealed.sqlite"),
                                   "--card-map", str(sb / "cards.json")],
                      round_id=ROUND_SEALED, tag="sealed", log=log, rehearse_all=False,
                      allow_official=True)
    fp = _official_footprint(sb / "official-sealed.sqlite", ROUND_SEALED)
    s = res["summary"] or {}
    slots = s.get("slots", {})
    log["footprint"] = fp
    _summarize_slots(res, log)
    first = (slots.get("route_er035") or {}).get("diagnostic", {}).get("dev_standard", {})
    log["first_spec_dev_standard"] = first
    ok = _expect(log, rc0=res["rc"] == 0, used_6=s.get("ledger", {}).get("used") == 6,
                 sealed_035=s.get("decision", {}).get("sealed_routing_spec") == "route_er035",
                 improvement_not_evaluated=s.get("decision", {}).get("improvement_evaluated") is False,
                 improvement_absent="route_er050" not in slots,
                 six_reservations=fp["trial_reservations"] == 6, six_runs=fp["runs"] == 6,
                 eighteen_gates=fp["gates"] == 18,
                 all_completed=fp["stages"] == {"completed": 6},
                 first_spec_passed=first.get("passed") is True and first.get("g0_passed") is True,
                 all_g0_passed=all(v["g0"]["passed"] for v in slots.values()),
                 no_lockbox_use=fp["lockbox_uses"] == 0)
    return {"rc": 0 if ok else 1, "seconds": round(res["elapsed"], 3)}


def stage_resume_replay(sb: Path, probes: int, log: dict) -> dict:
    """评审 RR2 / TR2：同一条命令再跑一遍——已完成的名额重算核对一致、不占额度；N 与 DSR 逐项相同。"""
    before = _official_footprint(sb / "official-sealed.sqlite", ROUND_SEALED)
    first = json.loads((sb / "summary-sealed.json").read_text(encoding="utf-8"))
    res = _run_target(sb, store="store-sealed", probes=probes, mode="rehearsal",
                      ledger_args=["--official-ledger", str(sb / "official-sealed.sqlite"),
                                   "--card-map", str(sb / "cards.json")],
                      round_id=ROUND_SEALED, tag="replay", log=log, rehearse_all=False,
                      allow_official=True)
    after = _official_footprint(sb / "official-sealed.sqlite", ROUND_SEALED)
    s = res["summary"] or {}
    led = s.get("ledger", {})
    strip = lambda d: {k: v for k, v in d.items() if k != "this_round_dedup_runs_at_start"}  # noqa: E731
    log["replayed_slots"] = led.get("replayed_slots")
    log["resumed_slots"] = led.get("resumed_slots")
    log["n_first"] = first.get("prior_exposure", {}).get("n_trials_disclosure")
    log["n_replay"] = s.get("prior_exposure", {}).get("n_trials_disclosure")
    ok = _expect(log, rc0=res["rc"] == 0, used_still_6=led.get("used") == 6,
                 six_replayed=len(led.get("replayed_slots") or []) == 6,
                 nothing_resumed=not led.get("resumed_slots"),
                 no_new_reservation=after["trial_reservations"] == before["trial_reservations"] == 6,
                 no_new_run=after["runs"] == before["runs"] == 6,
                 gates_still_18=after["gates"] == before["gates"] == 18,
                 sealed_again=s.get("decision", {}).get("sealed_routing_spec") == "route_er035",
                 prior_exposure_identical=strip(s.get("prior_exposure", {})) == strip(first.get("prior_exposure", {})),
                 n_identical=led.get("used") == 6 and s.get("prior_exposure", {}).get("n_trials_disclosure")
                 == first.get("prior_exposure", {}).get("n_trials_disclosure") == 80,
                 dsr_identical=_diag_fingerprint(s) == _diag_fingerprint(first))
    return {"rc": 0 if ok else 1, "seconds": round(res["elapsed"], 3)}


def stage_resume_gates(sb: Path, probes: int, log: dict) -> dict:
    """裁决六 A 节"续跑补关卡"：沙盒正式库上，名额 2 的成功 run 落盘后、第二条诊断关卡写入前
    中断（进程内注入 RuntimeError）→ 占位停在 reached_primary、关卡只有一条；目标命令续跑后
    每个 run 三条关卡齐全、没有新占位、没有新 run。"""
    from mt5quant.research.iterate import runner as R
    from mt5quant.research.iterate.official import OfficialTrialLedger
    real_gate = OfficialTrialLedger.record_gate
    state = {"n": 0}

    def crash_second_gate(self, run_id, gate, passed, details):
        state["n"] += 1
        if state["n"] == 2:
            raise RuntimeError("rehearsal: crash before the second diagnostic gate")
        return real_gate(self, run_id, gate, passed, details)
    OfficialTrialLedger.record_gate = crash_second_gate
    try:
        with OfficialTrialLedger(str(sb / "official-gates.sqlite"), round_id=ROUND_GATES, sandbox=True) as ad:
            try:
                R.run_round1(data_root=str(sb / "store"), ledger=ad, sessions_path=str(R.SESSIONS_PATH),
                             log=lambda *_: None, git=_git_hash(), card_map={k: tuple(v) for k, v in _cards(sb).items()},
                             mode="rehearsal", rehearse_all=True, allow_official_in_rehearsal=True)
                interrupted = False
            except RuntimeError as e:
                interrupted = "crash before the second" in str(e)
    finally:
        OfficialTrialLedger.record_gate = real_gate
    mid = _official_footprint(sb / "official-gates.sqlite", ROUND_GATES)
    log["interrupted"] = interrupted
    log["footprint_after_interrupt"] = mid
    res = _run_target(sb, store="store", probes=probes, mode="rehearsal",
                      ledger_args=["--official-ledger", str(sb / "official-gates.sqlite"),
                                   "--card-map", str(sb / "cards.json")],
                      round_id=ROUND_GATES, tag="gates", log=log, rehearse_all=True, allow_official=True)
    after = _official_footprint(sb / "official-gates.sqlite", ROUND_GATES)
    s = res["summary"] or {}
    led = s.get("ledger", {})
    log["footprint_after_resume"] = after
    log["resumed_slots"] = led.get("resumed_slots")
    ok = _expect(log, interrupted_as_planned=interrupted,
                 run_written_before_interrupt=mid["runs"] == 1 and mid["stages"] == {"reached_primary": 1},
                 gates_incomplete_before_interrupt=mid["gates"] == 1,
                 rc0=res["rc"] == 0, used_7=led.get("used") == 7,
                 one_resumed=led.get("resumed_slots") == ["no_route"],
                 nothing_replayed=not led.get("replayed_slots"),        # 其余 6 个名额是首次评估
                 six_first_time=len(led.get("resumed_slots") or []) == 1 and led.get("used") == 7,
                 no_new_reservation=after["trial_reservations"] == 7,
                 no_extra_run=after["runs"] == 7, gates_complete=after["gates"] == 21,
                 all_completed=after["stages"] == {"completed": 7})
    return {"rc": 0 if ok else 1, "seconds": round(res["elapsed"], 3)}


def _git_hash() -> dict:
    return {"branch": "rehearsal", "commit": "0" * 40, "dirty": False}


class OldDonchianStateMachine(DonchianTrend):
    """对照用：B1 同式的状态机版唐奇安（探索期形态；只在彩排里证明反例库仍暴露它）。模块级定义，
    run_g0 的静态扫描要能 inspect 到源码。"""

    def generate_signals(self, b, params):
        import mt5quant.research.iterate.library as lib
        return pd.Series(lib.donchian_signal(b, 480, 96), index=b.index, dtype="int64")


def stage_g0_store_b(sb: Path, probes: int, log: dict) -> dict:
    """裁决六 B1：反例库 B 上，4 个用到唐奇安的名额 × 固定 7 个种子（名额号的 crc32 + 6 个固定整数）
    的正式 run_g0（截断 + 窗口不变性 probes 个 + 连续 500 根 + 静态扫描）——有限窗版必须全部通过；
    抽样规则固定、报实际覆盖、不换种子求过。对照：旧状态机版（B1 同式）在**名额号种子**下不过——
    彩排对旧版只跑这 1 个种子（第四轮评审 S2：换种子有时能过，12 个种子里 trend_only 3/12、
    no_route 6/12、两个路由 12/12——所以它的通过不能说明窗口不变性成立）。"""
    from mt5quant.research.iterate import synthetic
    from mt5quant.research.iterate.strategies import Er24Router, NoRouteMerge
    from mt5quant.validation.lookahead import run_g0
    bars = synthetic.synth_bars_regimed(synthetic.synth_times(), seed=synthetic.REHEARSAL_SEED)
    bars = bars[(pd_to(bars) >= pd.Timestamp("2017-01-01")) & (pd_to(bars) < pd.Timestamp("2023-10-24"))]
    bars = bars.reset_index(drop=True)
    users = {"trend_only": (DonchianTrend(), {}), "no_route": (NoRouteMerge(), {}),
             "route_er035": (Er24Router(), {"er_threshold": 0.35}), "route_er050": (Er24Router(), {"er_threshold": 0.50})}
    per_user = {}
    t0 = time.perf_counter()
    for name, (strat, p) in users.items():
        passes, viol, seeds_run = 0, [], 0
        for seed_tag in (name,) + tuple(f"b2-g0-{k}" for k in G0_EXTRA_SEEDS):
            g0 = run_g0(strat, bars, p, probes=probes, card_id=seed_tag)
            seeds_run += 1
            if g0["passed"]:
                passes += 1
            else:
                viol.append({"seed": seed_tag, "window": len(g0["window_violations"]),
                             "sweep": len(g0["window_sweep_violations"]), "trunc": len(g0["truncation_violations"]),
                             "static": len(g0["static_findings"])})
        per_user[name] = {"passed": passes, "seeds": seeds_run, "violations": viol}
    log["g0_store_b"] = per_user
    log["g0_store_b_seconds"] = round(time.perf_counter() - t0, 1)
    # 对照：旧状态机版（B1 同式）在名额号种子下不过——反例库仍然暴露它
    g0_old = run_g0(OldDonchianStateMachine(), bars, {}, probes=probes, card_id="trend_only")
    log["g0_store_b_old_state_machine"] = {"passed": g0_old["passed"],
                                           "window_violations": len(g0_old["window_violations"])}
    ok = _expect(log, all_pass=all(v["passed"] == v["seeds"] for v in per_user.values()),
                 seeds_run=sum(v["seeds"] for v in per_user.values()),
                 old_state_machine_fails=not g0_old["passed"])
    return {"rc": 0 if ok else 1, "seconds": round(time.perf_counter() - t0, 3)}


def pd_to(bars):
    return pd.to_datetime(bars["time"])


def stage_real_entry_refusals(sb: Path, probes: int, log: dict) -> dict:
    """真实入口的三项拒绝 + 彩排入口对无标记库的拒绝 + 彩排指向正式台账没有显式开关的拒绝（TS2）；
    都在任何占位之前。"""
    before = _official_footprint(sb / "official-sealed.sqlite", ROUND_SEALED)
    cases = {
        "real_refuses_shadow_ledger": dict(store="store-sealed", mode="real", rehearse_all=False,
                                           ledger_args=["--shadow-ledger", str(sb / "must-not-exist.jsonl")]),
        "real_refuses_force_all": dict(store="store-sealed", mode="real", rehearse_all=True,
                                       ledger_args=["--official-ledger", str(sb / "official-sealed.sqlite"),
                                                    "--card-map", str(sb / "cards.json")]),
        "real_refuses_synthetic_store": dict(store="store-sealed", mode="real", rehearse_all=False,
                                             ledger_args=["--official-ledger", str(sb / "official-sealed.sqlite"),
                                                          "--card-map", str(sb / "cards.json")]),
        "rehearsal_refuses_unmarked_store": dict(store="store-unmarked", mode="rehearsal", rehearse_all=False,
                                                 ledger_args=["--shadow-ledger", str(sb / "unmarked.jsonl")]),
        "real_refuses_missing_card_map": dict(store="store-sealed", mode="real", rehearse_all=False,
                                              ledger_args=["--official-ledger", str(sb / "official-sealed.sqlite")]),
        "rehearsal_refuses_official_without_switch": dict(          # 评审 TS2
            store="store-sealed", mode="rehearsal", rehearse_all=False,
            ledger_args=["--official-ledger", str(sb / "official-sealed.sqlite"),
                         "--card-map", str(sb / "cards.json")]),
    }
    checks = {}
    for name, kw in cases.items():
        res = _run_target(sb, probes=probes, round_id=ROUND_SEALED, tag=f"refusal-{name}",
                          log={}, allow_official=False, **kw)
        checks[name] = res["rc"] != 0
    after = _official_footprint(sb / "official-sealed.sqlite", ROUND_SEALED)
    checks["no_reservation_added"] = after["trial_reservations"] == before["trial_reservations"]
    checks["shadow_ledger_file_not_created"] = not (sb / "must-not-exist.jsonl").exists()
    checks["unmarked_ledger_not_created"] = not (sb / "unmarked.jsonl").exists()
    log["checks"] = checks
    log["refusal_cases"] = 6                                  # 拒绝用例数（其余 3 项是无副作用断言）
    return {"rc": 0 if all(checks.values()) else 1}


def stage_holdout_gate(sb: Path, log: dict) -> dict:
    """留出段的闸（独立沙盒台账；读的是合成库里的 NaN 哨兵行）。裁决五第 7 项、评审 RS1 / TS5。"""
    from mt5quant.research.iterate import data, synthetic
    from mt5quant.research.iterate.data import HoldoutAccessError, HoldoutAlreadyClaimedError
    from mt5quant.research.iterate.ledger import ShadowTrialLedger

    root = str(sb / "store")
    other_root = str(sb / "store-sealed")
    identity = data.holdout_identity("XAUUSD", "H1")
    content = data.series_identity(root, "XAUUSD", "H1")["export_sha256"]
    checks = {"identity_is_fixed_64_hex": len(identity) == 64,
              "content_binding_differs_across_stores": content != data.series_identity(
                  other_root, "XAUUSD", "H1")["export_sha256"]}
    # 同一批行重新落盘（RS1 H-6）：固定身份与内容绑定都不含文件字节——重写一遍仍相同
    relanded = sb / "store-relanded"
    synthetic.write_store(relanded, synthetic.synth_bars(synthetic.synth_times()),
                          payload=synthetic.synth_spread_payload()[0],
                          watermarks=synthetic.synth_spread_payload()[1])
    checks["relanded_same_identity_and_content"] = (
        identity == data.holdout_identity("XAUUSD", "H1")
        and content == data.series_identity(str(relanded), "XAUUSD", "H1")["export_sha256"])
    other = ShadowTrialLedger(str(sb / "gate-other.jsonl"), round_id="OTHER", max_trials=8)
    custodian = {"frozen_ref": "C9REH-frozen", "custodian": "custodian-rehearsal"}
    # 另一本台账发的凭证（H-7 跨台账重放）：只领一次，两种台账都拿它来试；身份与指纹由库算（TS5）
    foreign = other.claim_holdout(root, "XAUUSD", "H1", purpose="rehearsal", **custodian)
    checks["claim_binding_computed_by_store"] = (
        foreign.identity == identity and foreign.content_sha256 == content)
    for name, ledger in (("shadow", ShadowTrialLedger(str(sb / "gate-shadow.jsonl"), round_id="GATE", max_trials=8)),
                         ("official", _gate_official(sb))):
        try:
            data.load_holdout(root, "XAUUSD", "H1", ledger=ledger, claim=None)
            checks[f"{name}:no_claim_refused"] = False
        except HoldoutAccessError:
            checks[f"{name}:no_claim_refused"] = True
        try:
            data.load_holdout(root, "XAUUSD", "H1", ledger=ledger, claim=foreign)
            checks[f"{name}:foreign_ledger_claim_refused"] = False
        except HoldoutAccessError:
            checks[f"{name}:foreign_ledger_claim_refused"] = True
        checks[f"{name}:foreign_claim_untouched"] = other.claim_status(foreign.claim_id) == "claimed"
        # 库没有内容指纹 → 领取就被拒、不留凭证（TS5：不会把这段留出段白白烧掉）
        bare = sb / f"gate-bare-{name}"
        shutil.copytree(sb / "store", bare)
        meta_p = bare / "bars" / "XAUUSD" / "H1" / "meta.json"
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        meta["data_sha256"] = ""
        meta_p.write_text(json.dumps(meta), encoding="utf-8")
        try:
            ledger.claim_holdout(str(bare), "XAUUSD", "H1", purpose="bare", **custodian)
            checks[f"{name}:store_without_fingerprint_cannot_be_claimed"] = False
        except HoldoutAccessError:
            checks[f"{name}:store_without_fingerprint_cannot_be_claimed"] = True
        wrong = ledger.claim_holdout(other_root, "XAUUSD", "H1", purpose="rehearsal", **custodian)
        try:   # 凭证绑的是库 B 的内容，拿到库 A 去读 → 拒
            data.load_holdout(root, "XAUUSD", "H1", ledger=ledger, claim=wrong)
            checks[f"{name}:content_mismatch_refused"] = False
        except HoldoutAccessError:
            checks[f"{name}:content_mismatch_refused"] = True
        checks[f"{name}:refusal_leaves_claim_open"] = ledger.claim_status(wrong.claim_id) == "claimed"
        try:   # 同一固定身份再领被拒（失败也计用）
            ledger.claim_holdout(root, "XAUUSD", "H1", purpose="again", **custodian)
            checks[f"{name}:second_claim_refused"] = False
        except HoldoutAlreadyClaimedError:
            checks[f"{name}:second_claim_refused"] = True
        # "读一次"的演示：新的沙盒台账与绑定正确的凭证
        ledger2 = (ShadowTrialLedger(str(sb / f"gate-{name}-2.jsonl"), round_id="GATE2", max_trials=8)
                   if name == "shadow" else _gate_official(sb, suffix="2"))
        claim2 = ledger2.claim_holdout(root, "XAUUSD", "H1", purpose="rehearsal", **custodian)
        seg = data.load_holdout(root, "XAUUSD", "H1", ledger=ledger2, claim=claim2)
        checks[f"{name}:reads_holdout_only"] = (
            bool(pd_max(seg) < data.EXPECTED_CUTOFF) and bool(pd_min(seg) >= data.HOLDOUT_START)
            and bool(seg[["open", "close"]].isna().all().all()))          # 读到的是哨兵行（合成）
        checks[f"{name}:released_before_read"] = ledger2.claim_status(claim2.claim_id) == "released"
        try:   # 发放过一次即计用：崩溃（未结算）也不能再读
            data.load_holdout(root, "XAUUSD", "H1", ledger=ledger2, claim=claim2)
            checks[f"{name}:released_claim_cannot_read_again"] = False
        except HoldoutAccessError:
            checks[f"{name}:released_claim_cannot_read_again"] = True
        ledger2.finish_holdout(claim2.claim_id, "failed")
        checks[f"{name}:failed_counted"] = ledger2.claim_status(claim2.claim_id) == "failed"
        try:
            ledger2.claim_holdout(root, "XAUUSD", "H1", purpose="again", **custodian)
            checks[f"{name}:second_claim_refused_after_failure"] = False
        except HoldoutAlreadyClaimedError:
            checks[f"{name}:second_claim_refused_after_failure"] = True
        for lg in (ledger, ledger2):
            if hasattr(lg, "close"):
                lg.close()
    if hasattr(other, "close"):
        other.close()
    help_text = subprocess.run([sys.executable, "-B", str(TARGET), "--help"], capture_output=True,
                               text=True, encoding="utf-8", errors="replace",
                               env={**os.environ, "PYTHONUTF8": "1"}).stdout
    checks["target_command_has_no_holdout_or_budget_flag"] = not any(
        w in help_text for w in ("holdout", "max-trials", "max-leverage", "include"))
    log["checks"] = checks
    return {"rc": 0 if all(checks.values()) else 1}


def _gate_official(sb: Path, suffix: str = ""):
    from mt5quant.research.iterate.official import OfficialTrialLedger
    _open_round(sb / f"gate-official{suffix}.sqlite", "GATE")
    return OfficialTrialLedger(str(sb / f"gate-official{suffix}.sqlite"), round_id="GATE", sandbox=True)


def pd_min(seg):
    return pd.to_datetime(seg["time"]).min()


def pd_max(seg):
    return pd.to_datetime(seg["time"]).max()


def stage_verify(sb: Path, log: dict) -> dict:
    from mt5quant.research.iterate.ledger import ShadowTrialLedger
    from mt5quant.research.ledger import Ledger
    log["shadow_anchor"] = {}
    log["shadow_rows"] = {}
    ok = True
    for name, path in (("continue", "shadow.jsonl"), ("natural", "shadow-natural.jsonl")):
        shadow = ShadowTrialLedger(str(sb / path))
        log["shadow_rows"][name] = shadow.verify()
        log["shadow_anchor"][name] = shadow.chain_anchor()          # 评审 S2：链外锚
    log["official"] = {}
    for name, path, rid, used_expect in (("continue", "official.sqlite", ROUND_CONTINUE, 7),
                                         ("sealed", "official-sealed.sqlite", ROUND_SEALED, 6),
                                         ("gates", "official-gates.sqlite", ROUND_GATES, 7)):
        with Ledger(str(sb / path)) as led:
            problems = led.verify_chain()
            budget = led.round(rid)["trial_budget"]
            used = led.round_n_trials(rid)
            log["official"][name] = {"chain_problems": problems, "budget": budget, "used": used}
            ok = ok and not problems and budget == 8 and used == used_expect
    log.update({"shadow_chain": "ok"})
    return {"rc": 0 if ok else 1}


def _g0_notes(report: dict) -> list[str]:
    """G0 没过的名额如实写进报告（哪个库、哪个名额、探针数）。空 = 全部通过，不写。"""
    notes = []
    for tag, label in (("summary_shadow", "库 A（继续路径）"), ("summary_sealed", "库 B（封存路径）")):
        slots = (report.get(tag) or {}).get("slots", {})
        failed = {k: v["g0"] for k, v in slots.items() if not v.get("g0", {}).get("passed", True)}
        for k, g in failed.items():
            notes.append(
                f"- **G0 没过**：{label} 上的 `{k}`——窗口不变性随机探针 {len(g.get('window_violations', []))}/"
                f"{g.get('probes')} 处不一致、连续 {g.get('sweep_span')} 根比对 {len(g.get('window_sweep_violations', []))} 处、"
                f"截断 {len(g.get('truncation_violations', []))} 处、静态扫描 {len(g.get('static_findings', []))} 处")
    return notes


def _spread_table_lines(table: dict) -> list[str]:
    rows = table.get("hours_ny") or {}
    lines = ["", "## 点差模型摘要（裁决六 B6；A1 审整份模型）", "",
             f"- 阈值 min_days_per_hour = {table.get('min_days_per_hour')}；原缺桶（没有任何统计）纽约小时 "
             f"{table.get('raw_missing_hours')}；被剔除的薄桶 {table.get('thin_hours_removed')}；"
             f"最终可开小时 {table.get('tradable_hours')}（{table.get('n_tradable_hours')} 个）；回退 p90 = "
             f"{table.get('fallback_p90')}",
             f"- 指纹：模型负载 `{str(table.get('spread_model_sha256'))[:16]}…`；模型 + 水位输入 "
             f"`{str(table.get('spread_input_sha256'))[:16]}…`；整份文件 `{str(table.get('spread_file_sha256'))[:16]}…`；"
             f"tick {str(table.get('tick_first_utc'))[:19]} → {str(table.get('tick_last_utc'))[:19]}（{table.get('tick_rows')} 行）",
             "", "| 纽约小时 | 原始覆盖天数 | 原始 p90 | 薄桶 | 可开 |", "| --- | ---: | ---: | --- | --- |"]
    for h in range(24):
        r = rows.get(str(h)) or {}
        lines.append(f"| {h} | {'—' if r.get('n_days') is None else r['n_days']} | "
                     f"{'—' if r.get('p90') is None else f'{r['p90']:.2e}'} | {'是' if r.get('thin') else ''} | "
                     f"{'是' if r.get('tradable') else ''} |")
    return lines


def render(report: dict) -> str:
    lines = [f"# D67 彩排报告：B2 首轮（目标 H1 命令，合成数据 + 非零合成点差）", ""]
    g = report["git"]
    lines += [f"- 彩排时刻：{report['rehearsed_at_utc']}（分支 `{g['branch']}` @ `{g['commit'][:12]}`，"
              f"已跟踪文件{'有' if g['dirty_tracked'] else '无'}未提交改动）；"
              f"沙盒{'保留' if report['keep_sandbox'] else '已按缺省清理'}（系统临时目录下自建，随彩排删除）",
              f"- 协议：`{report['protocol']}`；名额 {report['budget']}（含 M15 对照空置名额）；"
              f"滚动口径 训练 {report['windows'][0]} / 测试 {report['windows'][1]} / 步长 {report['windows'][2]} 个月；"
              f"开发段折数 {report.get('n_folds', '—')}（最后一个测试窗 {report.get('last_window', '—')}）；"
              f"G0 探针 {report['probes']}",
              "- 安慰剂规则（预写、确定性）：库 A = 合成 H1（2014–2016 每天一根、2017 起每小时一根），"
              "对数波动 AR(1)、漂移三状态马尔可夫链，首规格不达标（继续路径）；库 B = 强趋势段与快速回归段"
              "交替（封存路径安慰剂 / TR3 反例库，首规格达标是构造出来的）；两库的留出段与锁箱段物理共存、"
              "价格为 NaN 哨兵；点差 23 个纽约小时有桶（17 点缺、3 点薄桶 5 天）、三统计量互不相同，"
              "tick 水位早于留出段首根",
              ""]
    lines += ["## 阶段（同一份沙盒，顺序执行、单进程）", "",
              "| 阶段 | 退出码 | 耗时（秒） | 机械结果 |", "| --- | --- | ---: | --- |"]
    for st in report["stages"]:
        detail = (st["log"].get("error") or st["log"].get("checks") or st["log"].get("footprint")
                  or st["log"].get("note") or "")
        lines.append(f"| {st['name']} | rc={st['rc']} | {st['seconds']:.3f} | {'✓' if st['rc'] == 0 else '✗'} {detail} |")
    for tag, title, sealed_key in (("shadow", "库 A 继续路径（影子台账，带 --rehearse-all-slots）", "sealed_continue"),
                                   ("natural", "库 A 自然继续路径（影子台账，不带开关；裁决六 B7）", "sealed_natural"),
                                   ("sealed", "库 B 封存路径（沙盒正式库，不带开关）", "sealed_spec")):
        lines += ["", f"## 各名额的耗时与 G0：{title}", "",
                  "| 名额 | G0（秒） | 逐折（秒） | G0 结果 | 滚动测试净值（B2 口径） | 累计净值（G3 口径） | 日夏普差（相对无路由） | 封存 |",
                  "| --- | ---: | ---: | --- | ---: | ---: | ---: | --- |"]
        slots = (report.get("summary_" + tag) or {}).get("slots", {})
        sealed = report.get(sealed_key)
        for sid in (SLOTS if tag != "sealed" else SEALED_PATH_SLOTS):
            v = slots.get(sid)
            if not v:
                lines.append(f"| {sid} | — | — | — | — | — | — | — |")
                continue
            d = v.get("diagnostic", {})
            diff = (d.get("sharpe_diff_vs_no_route") or {}).get("difference")
            lines.append(f"| {sid} | {v['timings'].get('g0_s')} | {v['timings'].get('folds_s')} | "
                         f"{'过' if v['g0']['passed'] else '不过'} | {v['oos']['total_return']:+.4f} | "
                         f"{v['oos_g3']['total_return_g3']:+.4f} | "
                         f"{'—' if diff is None else f'{diff:+.2f}'} | {'是' if sealed == sid else ''} |")
    by = {s["name"]: s for s in report["stages"]}

    def lg(name, key):
        return (by.get(name) or {}).get("log", {}).get(key)

    lines += _spread_table_lines((report.get("summary_shadow") or {}).get("spread_table") or {})
    anchors = lg("ledger_verify", "shadow_anchor") or {}
    lines += ["", "## 台账纪律（无污染断言）", "",
              "- 影子台账（沙盒 JSONL，库 A 继续路径）：首行 header，observed_in_sample 先于第一条占位；"
              f"足迹 {json.dumps(lg('continue_shadow', 'footprint'), ensure_ascii=False)}；链核对 "
              f"{json.dumps(lg('ledger_verify', 'shadow_rows'), ensure_ascii=False)} 行通过",
              "- 影子台账的链外锚（评审 S2；文件 sha256 / 行数 / 末行链头 / 台账标识）："
              + "；".join(f"{k} `{v.get('file_sha256')}` / {v.get('rows')} / `{v.get('chain_head')}` / `{v.get('ledger_uid')}`"
                         for k, v in anchors.items()),
              "- 沙盒正式库（临时 SQLite）：经适配层 reserve_trial → reached_primary → completed；"
              f"足迹 {json.dumps(lg('continue_official', 'footprint'), ensure_ascii=False)}（库 A，带开关）、"
              f"{json.dumps(lg('sealed_official', 'footprint'), ensure_ascii=False)}（库 B）；"
              f"链核对 {json.dumps(lg('ledger_verify', 'official'), ensure_ascii=False)}",
              f"- 续跑与重放（评审 RR2 / TR2）：封存路径重跑一遍，重放 {lg('resume_replay', 'replayed_slots')}、"
              f"续跑 {lg('resume_replay', 'resumed_slots')}，检查 {json.dumps(lg('resume_replay', 'checks'), ensure_ascii=False)}",
              f"- 续跑补关卡（裁决六 A 节）：中断后足迹 {json.dumps(lg('resume_gates', 'footprint_after_interrupt'), ensure_ascii=False)}；"
              f"续跑后 {json.dumps(lg('resume_gates', 'footprint_after_resume'), ensure_ascii=False)}；"
              f"检查 {json.dumps(lg('resume_gates', 'checks'), ensure_ascii=False)}",
              f"- 库 B 上的 G0（裁决六 B1；固定抽样：名额号种子 + 6 个固定整数，共 7 个种子；不换种子求过）："
              f"{json.dumps(lg('g0_store_b', 'g0_store_b'), ensure_ascii=False)}；"
              f"对照旧状态机版 {json.dumps(lg('g0_store_b', 'g0_store_b_old_state_machine'), ensure_ascii=False)}",
              f"- 留出段与 G5：各遍运行的领取数 0、lockbox_uses 0；真实入口拒绝（{lg('real_entry_refusals', 'refusal_cases')} 个拒绝用例 + "
              f"3 个无副作用断言）：{json.dumps(lg('real_entry_refusals', 'checks'), ensure_ascii=False)}；领取闸的检查："
              f"{json.dumps(lg('holdout_gate', 'checks'), ensure_ascii=False)}",
              "- 各阶段的命令与尾部输出不写进本报告（含沙盒路径）；彩排失败时沙盒按缺省同样清理，"
              "重跑加 --keep-sandbox 留证",
              "", "## 研究纪律红线", "",
              "- 纯离线合成：不读真实研究库/主库（数据根是系统临时目录下自建的沙盒库）；不连 MT5/终端；"
              "不 import 实盘模块",
              "- 不写正式台账：沙盒里的\"正式库\"是临时文件；沙盒 rounds 行的 approved_by 是预注册必填字段的"
              "继承值（沙盒内随真实 record_round_open 代码路径写入，非彩排新增批准）",
              "- 不彩排 G5、不读锁箱：不产生任何批准动作，各遍目标命令的运行没有领取；留出段的领取闸"
              "（固定身份 + 内容指纹由库自算、发放前即记为已用、领取一次、失败也计用、跨台账凭证被拒）在独立的"
              "沙盒台账上对合成库演示，不碰上面的台账",
              "- config/gates.toml 与 sessions.toml 只读（load_gates 核对冻结指纹）；不下载、不连终端",
              "", "## 覆盖边界（如实声明）", "",
              "- 库 A 的两遍（影子、沙盒正式库）带 `--rehearse-all-slots` 是为了走完改进规格与全部名额的机械路径；"
              "库 A 的自然继续路径（影子台账）与库 B 的封存路径**不带**该开关，用的是正式参数；正式运行不带",
              "- 封存路径安慰剂（库 B）是**为了让首规格通过**而构造的合成数据：它只演示机械路径，"
              "不是任何证据；其收益、夏普、DSR、通过率不能证明策略有效、阈值合理、真实功效或真实成本，"
              "也不能给正式 V3、生产保管或 A1 背书（裁决六 B7）",
              "- 编排器自己的 G0（种子 = 名额号的 crc32、100 个随机探针 + 500 根连续比对）不是正式 bt gate 的预演"
              "（评审 TS3）：正式 G0 用正式卡号的种子、有否决力；这里库 B 上的多种子 G0 只是回归保护",
              *_g0_notes(report),
              "- 卡号是合成的（`C9REH-xx`）；正式运行的前置（bt round open、A1、真实卡登记、正式卡号映射）不在彩排面内",
              "- 合成库的点差是情景值，不代表任何真实成本；各名额的数字只说明机械跑通，不说明策略表现",
              "- 合成库没有 ext/ 段与 server_clock.json，也没有登记任何已知数据缺口（折内缺口分段复位由单元测试用"
              "有缺口的合成输入验收）；真实研究库的边界契约会多核对 ext manifest 的声明与 known_gaps",
              "- 领取表不在沙盒正式库的哈希链与锚里（评审 RS2）——由主会话在建表与锚定时处理，列在预注册草案",
              "", f"## 结论：**{'pass' if report['passed'] else 'fail'}**", "",
              ("端到端机械跑通：库 A 继续路径 7/8（影子 + 沙盒正式库，带开关）与自然继续路径 7/8（不带开关）、"
               "封存路径 6/8（首规格通过即封存、0.50 无占位）、重放 N / DSR 一致且不占额度、续跑补齐关卡、"
               "库 B 上 4 个名额 × 7 个固定种子的 G0 全过（旧状态机版不过）、真实入口拒绝、链核对通过、"
               "留出段未读、G5 零次。")
              if report["passed"] else "存在未通过的阶段，见上表。",
              "本报告按 D67 作为该轮 A1 材料附件。"]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="D67 彩排：B2 首轮目标 H1 命令（合成数据）")
    ap.add_argument("--keep-sandbox", action="store_true")
    ap.add_argument("--probes", type=int, default=100)
    args = ap.parse_args(argv)
    from mt5quant.research.iterate import round1 as proto
    sb = Path(tempfile.mkdtemp(prefix="b2-rehearse-"))
    report = {"rehearsed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "git": _git_head(), "protocol": proto.PROTOCOL_VERSION, "budget": proto.TRIAL_BUDGET,
              "windows": (proto.TRAIN_MONTHS, proto.TEST_MONTHS, proto.TEST_MONTHS),
              "probes": args.probes, "keep_sandbox": args.keep_sandbox, "stages": []}
    passed = True
    stages = (("fixture", lambda log: (log.update(stage_fixture(sb, args.probes)) or {"rc": 0})),
              ("continue_shadow", lambda log: stage_continue_shadow(sb, args.probes, log)),
              ("continue_official", lambda log: stage_continue_official(sb, args.probes, log)),
              ("natural_continue", lambda log: stage_natural_continue(sb, args.probes, log)),
              ("sealed_official", lambda log: stage_sealed_official(sb, args.probes, log)),
              ("resume_replay", lambda log: stage_resume_replay(sb, args.probes, log)),
              ("resume_gates", lambda log: stage_resume_gates(sb, args.probes, log)),
              ("g0_store_b", lambda log: stage_g0_store_b(sb, args.probes, log)),
              ("real_entry_refusals", lambda log: stage_real_entry_refusals(sb, args.probes, log)),
              ("holdout_gate", lambda log: stage_holdout_gate(sb, log)),
              ("ledger_verify", lambda log: stage_verify(sb, log)))
    try:
        for name, fn in stages:
            log: dict = {}
            t0 = time.perf_counter()
            try:
                res = fn(log)
            except Exception as e:    # noqa: BLE001 —— 彩排要把故障如实写进报告
                res = {"rc": 1, "seconds": round(time.perf_counter() - t0, 3)}
                log["error"] = f"{type(e).__name__}: {e}"
            res.setdefault("seconds", round(time.perf_counter() - t0, 3))
            res["name"], res["log"] = name, log
            report["stages"].append(res)
            passed = passed and res["rc"] == 0
            print(f"[{name}] rc={res['rc']} {res['seconds']:.1f}s", flush=True)
            if res["rc"] != 0:
                break
        for tag, key in (("shadow", "summary_shadow"), ("natural", "summary_natural"), ("sealed", "summary_sealed")):
            p = sb / f"summary-{tag}.json"
            if p.exists():
                report[key] = json.loads(p.read_text(encoding="utf-8"))
        cont = report.get("summary_shadow") or {}
        nat = report.get("summary_natural") or {}
        seal = report.get("summary_sealed") or {}
        report["sealed_continue"] = cont.get("decision", {}).get("sealed_routing_spec")
        report["sealed_natural"] = nat.get("decision", {}).get("sealed_routing_spec")
        report["sealed_spec"] = seal.get("decision", {}).get("sealed_routing_spec")
        wins = (cont.get("windows") or {}).get("list") or []
        report["n_folds"] = len(wins)
        if wins:
            report["last_window"] = f"[{wins[-1]['test_start'][:10]}, {wins[-1]['test_end'][:10]})"
        report["passed"] = passed and len(report["stages"]) == len(stages)
    finally:
        if not args.keep_sandbox:
            shutil.rmtree(sb, ignore_errors=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = REPO_ROOT / "docs" / "research" / f"rehearse-B2-R1-{stamp}.md"
    out.write_text(render(report), encoding="utf-8")
    print(f"报告 → docs/research/{out.name}；结论 {'pass' if report.get('passed') else 'fail'}")
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    sys.exit(main())
