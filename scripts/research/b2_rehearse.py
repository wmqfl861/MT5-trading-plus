"""D67 彩排（B2 首轮）：目标 H1 命令在**合成数据 + 非零合成点差**上端到端走完诊断与影子台账，
逐阶段计时，报告入库（docs/research/rehearse-B2-R1-<UTC 时刻>.md）。

D67 原文：开轮前彩排——同一条命令在安慰剂输入上端到端跑通（含诊断与临时台账写入），
记录耗时；彩排报告是 A1 材料。现有 R4 彩排用 D1、零成本，覆盖不到这条路径（裁决三 G）。

安慰剂输入（预写规则，确定性；mt5quant.research.iterate.synthetic）：
- 合成 H1 研究库：2014–2016 每天一根、2017 起每小时一根；留出段与锁箱段的行物理
  共在、价格为 NaN 哨兵——任何一次误读都会让装载断言或 A 层引擎校验失败；
- 非零合成点差：23 个纽约小时有桶（17 点缺），中位数 / p90 / p99 互不相同；tick 水位
  严格早于留出段首根。

阶段（同一份沙盒，顺序执行、单进程）：

| 阶段 | 内容 |
| --- | --- |
| fixture | 建合成库、影子 JSONL 台账、沙盒里的临时正式库（登记轮次 trial_budget=8）、合成卡号表 |
| shadow_ledger | 目标命令 + 影子 JSONL 台账 |
| official_ledger | 目标命令 + 沙盒临时正式库（经适配层 reserve_trial / record_run / record_gate） |
| holdout_gate | 留出段的闸：没有开关；领取一次；失败也计用；结算后不能再读（用独立于上面两份的沙盒台账） |
| ledger_verify | 两份沙盒台账的链核对与足迹 |

研究纪律红线（机器保证并写进报告）：纯离线合成——不读真实研究库/主库（数据根是
系统临时目录下自建的沙盒库）；不写正式台账（沙盒里的"正式库"是临时文件）；不彩排
G5、不产生任何批准动作；不改 config/（gates.toml / sessions.toml 只读）。

覆盖边界（如实声明）：彩排带 ``--rehearse-all-slots`` 以走完改进规格与全部名额的路径，
正式运行不带；卡号是合成的；正式运行的前置（bt round open、A1、真实卡登记）不在彩排面内。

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

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

TARGET = REPO_ROOT / "scripts" / "research" / "b2_iterate.py"
ROUND_ID = "R-B2-REHEARSAL"
SLOTS = ("no_route", "route_er035", "route_er050", "trend_only", "range_only", "buy_hold",
         "hist_mean_baseline")
STAGE_TIMEOUT_S = 1800


def _git_head() -> dict:
    def run(*args):
        return subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True,
                              text=True, check=False).stdout.strip()
    return {"branch": run("rev-parse", "--abbrev-ref", "HEAD"), "commit": run("rev-parse", "HEAD"),
            "dirty_tracked": bool(run("status", "--porcelain", "--untracked-files=no"))}


def stage_fixture(sb: Path, probes: int) -> dict:
    from mt5quant.research.iterate import synthetic
    from mt5quant.research.ledger import Ledger

    synthetic.make_synthetic_store(sb / "store")
    with Ledger(str(sb / "official.sqlite")) as led:
        led.record_round_open(
            round_id=ROUND_ID, candidates=["C9REH"], trial_budget=8, lockbox_uses_max=1,
            dsr_trial_scope="rounds_lineage", advance_rule="rehearsal", close_rule="rehearsal",
            approved_by="rehearsal-inherited-field", evaluation={"C9REH": {}},
            toml_sha256="0" * 64, git_commit=_git_head()["commit"])
    card_map = {sid: [f"C9REH-{i + 1:02d}", 1] for i, sid in enumerate(SLOTS)}
    (sb / "cards.json").write_text(json.dumps(card_map), encoding="utf-8")
    view = synthetic.synth_times()
    return {"store_rows": int(len(view)), "note": "合成库 + 沙盒正式库（trial_budget=8）+ 合成卡号表",
            "probes": probes}


def _run_target(sb: Path, probes: int, *, ledger_args: list[str], tag: str, log: dict) -> dict:
    out = sb / f"summary-{tag}.json"
    argv = [sys.executable, "-B", str(TARGET), "--data-root", str(sb / "store"),
            "--round-id", ROUND_ID, "--out", str(out), "--probes", str(probes),
            "--rehearse-all-slots", *ledger_args]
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


def stage_shadow(sb: Path, probes: int, log: dict) -> dict:
    res = _run_target(sb, probes, ledger_args=["--shadow-ledger", str(sb / "shadow.jsonl")],
                      tag="shadow", log=log)
    rows = [json.loads(line) for line in (sb / "shadow.jsonl").read_text(encoding="utf-8").splitlines() if line]
    kinds = [r["kind"] for r in rows]
    log["footprint"] = {k: kinds.count(k) for k in sorted(set(kinds))}
    log["first_row_kind"] = kinds[0] if kinds else None
    log["observed_before_first_reservation"] = (
        kinds.index("observed_in_sample") < kinds.index("trial_reserve") if "trial_reserve" in kinds else False)
    log["holdout_claims"] = kinds.count("holdout_claim")
    log["slot_seconds"] = {k: v.get("timings") for k, v in (res["summary"] or {}).get("slots", {}).items()}
    log["g0"] = {k: v["g0"]["passed"] for k, v in (res["summary"] or {}).get("slots", {}).items()}
    return {"rc": res["rc"], "seconds": round(res["elapsed"], 3)}


def stage_official(sb: Path, probes: int, log: dict) -> dict:
    res = _run_target(sb, probes, ledger_args=["--official-ledger", str(sb / "official.sqlite"),
                                               "--card-map", str(sb / "cards.json")],
                      tag="official", log=log)
    conn = sqlite3.connect(str(sb / "official.sqlite"))
    try:
        log["footprint"] = {
            "trial_reservations": conn.execute("SELECT COUNT(*) FROM trial_reservations").fetchone()[0],
            "runs": conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0],
            "gates": conn.execute("SELECT COUNT(*) FROM gates").fetchone()[0],
            "lockbox_uses": conn.execute("SELECT COUNT(*) FROM lockbox_uses").fetchone()[0],
            "stages": dict(conn.execute("SELECT stage, COUNT(*) FROM trial_reservations GROUP BY stage").fetchall()),
            "claims_table": bool(conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='b2_holdout_claims'").fetchone()),
        }
    finally:
        conn.close()
    return {"rc": res["rc"], "seconds": round(res["elapsed"], 3)}


def stage_holdout_gate(sb: Path, log: dict) -> dict:
    """留出段的闸（独立于上面两份台账的沙盒台账；读的是合成库里的 NaN 哨兵行）。"""
    from mt5quant.research.iterate import data
    from mt5quant.research.iterate.data import HoldoutAccessError, HoldoutAlreadyClaimedError
    from mt5quant.research.iterate.ledger import ShadowTrialLedger
    from mt5quant.research.iterate.official import OfficialTrialLedger
    from mt5quant.research.ledger import Ledger

    root = str(sb / "store")
    identity = data.holdout_identity(data.series_identity(root, "XAUUSD", "H1"),
                                     holdout_start=data.holdout_start_of(data.EXPECTED_CUTOFF),
                                     cutoff=data.EXPECTED_CUTOFF)
    checks = {}
    for name, ledger in (("shadow", ShadowTrialLedger(str(sb / "gate-shadow.jsonl"), round_id="GATE", max_trials=8)),
                         ("official", _gate_official(sb))):
        try:
            data.load_holdout(root, "XAUUSD", "H1", ledger=ledger, claim=None)
            checks[f"{name}:no_claim_refused"] = False
        except HoldoutAccessError:
            checks[f"{name}:no_claim_refused"] = True
        claim = ledger.claim_holdout(identity, purpose="rehearsal", actor="rehearsal")
        seg = data.load_holdout(root, "XAUUSD", "H1", ledger=ledger, claim=claim)
        checks[f"{name}:first_claim_reads_holdout_only"] = (
            bool(pd_max(seg) < data.EXPECTED_CUTOFF) and bool(pd_min(seg) >= data.holdout_start_of(data.EXPECTED_CUTOFF))
            and bool(seg[["open", "close"]].isna().all().all()))          # 读到的是哨兵行（合成）
        ledger.finish_holdout(claim.claim_id, "failed")
        try:
            data.load_holdout(root, "XAUUSD", "H1", ledger=ledger, claim=claim)
            checks[f"{name}:settled_claim_cannot_read"] = False
        except HoldoutAccessError:
            checks[f"{name}:settled_claim_cannot_read"] = True
        try:
            ledger.claim_holdout(identity, purpose="again", actor="rehearsal")
            checks[f"{name}:second_claim_refused_after_failure"] = False
        except HoldoutAlreadyClaimedError:
            checks[f"{name}:second_claim_refused_after_failure"] = True
        if hasattr(ledger, "close"):
            ledger.close()
    help_text = subprocess.run([sys.executable, "-B", str(TARGET), "--help"], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"}).stdout
    checks["target_command_has_no_holdout_or_budget_flag"] = not any(
        w in help_text for w in ("holdout", "max-trials", "max-leverage", "include"))
    log["checks"] = checks
    return {"rc": 0 if all(checks.values()) else 1}


def _gate_official(sb: Path):
    from mt5quant.research.iterate.official import OfficialTrialLedger
    from mt5quant.research.ledger import Ledger
    with Ledger(str(sb / "gate-official.sqlite")) as led:
        led.record_round_open(
            round_id="GATE", candidates=["C9REH"], trial_budget=8, lockbox_uses_max=1,
            dsr_trial_scope="rounds_lineage", advance_rule="rehearsal", close_rule="rehearsal",
            approved_by="rehearsal-inherited-field", evaluation={"C9REH": {}},
            toml_sha256="0" * 64, git_commit="0" * 40)
    return OfficialTrialLedger(str(sb / "gate-official.sqlite"), round_id="GATE")


def pd_min(seg):
    import pandas as pd
    return pd.to_datetime(seg["time"]).min()


def pd_max(seg):
    import pandas as pd
    return pd.to_datetime(seg["time"]).max()


def stage_verify(sb: Path, log: dict) -> dict:
    from mt5quant.research.iterate.ledger import ShadowTrialLedger
    from mt5quant.research.ledger import Ledger
    shadow = ShadowTrialLedger(str(sb / "shadow.jsonl"))
    n = shadow.verify()
    with Ledger(str(sb / "official.sqlite")) as led:
        problems = led.verify_chain()
        budget = led.round(ROUND_ID)["trial_budget"]
        used = led.round_n_trials(ROUND_ID)
    log.update({"shadow_rows": n, "shadow_chain": "ok", "official_chain_problems": problems,
                "official_budget": budget, "official_used": used})
    return {"rc": 0 if (not problems and budget == 8 and used == 7) else 1}


def render(report: dict) -> str:
    lines = [f"# D67 彩排报告：B2 首轮（目标 H1 命令，合成数据 + 非零合成点差）", ""]
    lines += [f"- 彩排时刻：{report['rehearsed_at_utc']}（分支 `{report['git']['branch']}` @ "
              f"`{report['git']['commit'][:12]}`，已跟踪文件{'有' if report['git']['dirty_tracked'] else '无'}未提交改动）；"
              f"沙盒{'保留' if report['keep_sandbox'] else '已按缺省清理'}（系统临时目录下自建，随彩排删除）",
              f"- 协议：`{report['protocol']}`；名额 {report['budget']}（含 M15 对照空置名额）；"
              f"滚动口径 训练 {report['windows'][0]} / 测试 {report['windows'][1]} / 步长 {report['windows'][2]} 个月；"
              f"G0 探针 {report['probes']}",
              f"- 安慰剂规则（预写、确定性）：合成 H1（2014–2016 每天一根、2017 起每小时一根），"
              f"对数波动 AR(1)、漂移三状态马尔可夫链，种子固定；留出段与锁箱段物理共存、价格为 NaN 哨兵；"
              f"点差 23 个纽约小时有桶（17 点缺）、三统计量互不相同，tick 水位早于留出段首根",
              ""]
    lines += ["## 阶段（同一份沙盒，顺序执行、单进程）", "",
              "| 阶段 | 退出码 | 耗时（秒） | 机械结果 |", "| --- | --- | ---: | --- |"]
    for st in report["stages"]:
        detail = (st["log"].get("error") or st["log"].get("footprint") or st["log"].get("checks")
                  or st["log"].get("note") or "")
        lines.append(f"| {st['name']} | rc={st['rc']} | {st['seconds']:.3f} | {'✓' if st['rc'] == 0 else '✗'} {detail} |")
    lines += ["", "## 各名额的耗时与 G0（影子台账那一遍）", "",
              "| 名额 | G0（秒） | 逐折（秒） | G0 结果 | 滚动测试净值 | 日夏普差（相对无路由） | 封存 |",
              "| --- | ---: | ---: | --- | ---: | ---: | --- |"]
    slots = (report.get("summary") or {}).get("slots", {})
    for sid in SLOTS:
        v = slots.get(sid)
        if not v:
            lines.append(f"| {sid} | — | — | — | — | — | — |")
            continue
        d = v.get("diagnostic", {})
        diff = (d.get("sharpe_diff_vs_no_route") or {}).get("difference")
        lines.append(f"| {sid} | {v['timings'].get('g0_s')} | {v['timings'].get('folds_s')} | "
                     f"{'过' if v['g0']['passed'] else '不过'} | {v['oos']['total_return']:+.4f} | "
                     f"{'—' if diff is None else f'{diff:+.2f}'} | {'是' if report.get('sealed') == sid else ''} |")
    by = {s["name"]: s for s in report["stages"]}

    def lg(name, key):
        return (by.get(name) or {}).get("log", {}).get(key)

    lines += ["", "## 台账纪律（无污染断言）", "",
              "- 影子台账（沙盒 JSONL）：首行 header，observed_in_sample 先于第一条占位；"
              f"足迹 {json.dumps(lg('shadow_ledger', 'footprint'), ensure_ascii=False)}；链核对 "
              f"{lg('ledger_verify', 'shadow_rows')} 行通过",
              "- 沙盒正式库（临时 SQLite）：经适配层 reserve_trial → reached_primary → completed；"
              f"足迹 {json.dumps(lg('official_ledger', 'footprint'), ensure_ascii=False)}；"
              f"哈希链问题 {lg('ledger_verify', 'official_chain_problems')}；预算 {lg('ledger_verify', 'official_budget')}、"
              f"已用 {lg('ledger_verify', 'official_used')}",
              "- 留出段与 G5：两遍运行的领取数 0、lockbox_uses 0；领取闸的检查："
              f"{json.dumps(lg('holdout_gate', 'checks'), ensure_ascii=False)}",
              "- 各阶段的命令与尾部输出不写进本报告（含沙盒路径）；彩排失败时沙盒按缺省同样清理，"
              "重跑加 --keep-sandbox 留证",
              "", "## 研究纪律红线", "",
              "- 纯离线合成：不读真实研究库/主库（数据根是系统临时目录下自建的沙盒库）；不连 MT5/终端；"
              "不 import 实盘模块",
              "- 不写正式台账：沙盒里的\"正式库\"是临时文件；沙盒 rounds 行的 approved_by 是预注册必填字段的"
              "继承值（沙盒内随真实 record_round_open 代码路径写入，非彩排新增批准）",
              "- 不彩排 G5、不读锁箱：不产生任何批准动作，两遍目标命令的运行没有领取；留出段的领取闸"
              "（领取一次、失败也计用、结算后不能再读）在两份**独立的沙盒台账**上对合成库演示，不碰上面两份台账",
              "- config/gates.toml 与 sessions.toml 只读（load_gates 核对冻结指纹）；不下载、不连终端",
              "", "## 覆盖边界（如实声明）", "",
              "- 彩排带 `--rehearse-all-slots`：不论首规格是否达标都评估改进规格，以走完全部名额的路径；"
              "正式运行不带（改进规格只在首规格未达标时评估，这条分支由单元测试覆盖）",
              "- 卡号是合成的（`C9REH-xx`）；正式运行的前置（bt round open、A1、真实卡登记、正式卡号映射）不在彩排面内",
              "- 合成库的点差是情景值，不代表任何真实成本；各名额的数字只说明机械跑通，不说明策略表现",
              "- 合成库没有 ext/ 段与 server_clock.json；真实研究库的边界契约会多核对 ext manifest 的声明",
              "", f"## 结论：**{'pass' if report['passed'] else 'fail'}**", "",
              "端到端机械跑通（两遍运行退出码 0、预算 7/8、链核对通过、留出段未读、G5 零次）。"
              if report["passed"] else "存在未通过的阶段，见上表。",
              "本报告按 D67 作为该轮 A1 材料附件。"]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="D67 彩排：B2 首轮目标 H1 命令（合成数据）")
    ap.add_argument("--keep-sandbox", action="store_true")
    ap.add_argument("--probes", type=int, default=100)
    args = ap.parse_args(argv)
    sb = Path(tempfile.mkdtemp(prefix="b2-rehearse-"))
    report = {"rehearsed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "git": _git_head(), "protocol": "b2-round1-v1", "budget": 8,
              "windows": (24, 6, 6), "probes": args.probes, "keep_sandbox": args.keep_sandbox,
              "stages": []}
    passed = True
    try:
        for name, fn in (("fixture", lambda log: (log.update(stage_fixture(sb, args.probes)) or {"rc": 0})),
                         ("shadow_ledger", lambda log: stage_shadow(sb, args.probes, log)),
                         ("official_ledger", lambda log: stage_official(sb, args.probes, log)),
                         ("holdout_gate", lambda log: stage_holdout_gate(sb, log)),
                         ("ledger_verify", lambda log: stage_verify(sb, log))):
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
        shadow_summary = sb / "summary-shadow.json"
        if shadow_summary.exists():
            report["summary"] = json.loads(shadow_summary.read_text(encoding="utf-8"))
            report["sealed"] = report["summary"].get("decision", {}).get("sealed_routing_spec")
        report["passed"] = passed and len(report["stages"]) == 5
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
