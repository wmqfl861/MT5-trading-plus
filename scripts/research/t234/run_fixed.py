"""T234 固定运行编排脚本（codex 审核①绑定三轮）：**只做编排、不含任何
统计**——逐片 `fill_missing` → 每片 `stage_inventory`/`shard_inventory`
核账 → `merge_shards` 核无重无漏无越界 → 受控接口
`gate_inputs_from_records` 生成门输入并断言 rep_keys → 门函数
（t234gates）→ `build_manifest`/`write_manifest` → 读回 →
`positive_reps_from_run`。

固定运行指令（codex 前两轮）：三批次 / 50 rep 分片 / 输出目录
`%LOCALAPPDATA%\\T234\\runs\\<commit>-<run-id>`。上一轮五点固定运行指令
须待重新绑定后启用；本脚本不手拼 protocol、不省略原 manifest、不另写
统计门（裁决：三者都不能消除阻断）。

`--rehearsal` 为**小规模管道彩排**（不是正式矩阵）：一个负条件 × 3 rep
走完全程（该规模上门判为 INCOMPLETE——分母不足，但证明嵌套结构、键、
清单、manifest 往返、续算接缝全通）、一个正条件、一个 A-2。彩排只写
%LOCALAPPDATA% 之下；正式运行等签出后由主会话执行。

用法：
  python -B scripts/research/t234/run_fixed.py --rehearsal
  python -B scripts/research/t234/run_fixed.py --batch 1 \\
      --signature-sha256 <签件v2哈希> [--run-id <id>] [--shard-size 50]

一次只跑一个进程；不读真实行情、不联网、不 import MetaTrader5。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# 脚本目录（t234 包内）会被自动放到 sys.path[0]，其下的 calendar.py 会
# 遮蔽 stdlib calendar（_strptime 崩溃）——顶掉它，换成包父目录
_T234_PARENT = Path(__file__).resolve().parents[1]  # scripts/research
sys.path[0] = str(_T234_PARENT)

from t234 import gates as t234gates  # noqa: E402
from t234 import generator as gen  # noqa: E402
from t234 import runner  # noqa: E402

SHARD_SIZE = 50          # 固定运行指令：50 rep 分片
N_BATCHES = 3            # 固定运行指令：三批次
REHEARSAL_REPS = 3       # 彩排规模：每条件 3 rep


def default_out_root() -> Path:
    """输出根：`%LOCALAPPDATA%\\T234\\runs`（固定运行指令；绝不写进仓库
    工作树）。无 LOCALAPPDATA 的环境退回系统临时目录。"""
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    return Path(base) / "T234" / "runs"


def batches() -> dict[int, list[str]]:
    """三批次的确定性划分（固定运行指令）：73 个条件按注册表序均分三段。"""
    sids = sorted(gen.SCENARIOS)
    n = len(sids)
    per = -(-n // N_BATCHES)
    return {i + 1: sids[i * per:(i + 1) * per]
            for i in range(N_BATCHES) if sids[i * per:(i + 1) * per]}


def _log(msg: str) -> None:
    print(f"[run_fixed {datetime.now(timezone.utc).strftime('%H:%M:%S')}] "
          f"{msg}", flush=True)


def _check_inventories(out_dir: Path, sid: str, stage: int,
                       chunk: list[int]) -> dict:
    """每片核账：分片清单（一致性核）+ 阶段清单（重复键/越界/停止键）。"""
    runner.shard_inventory(out_dir)  # 任何不一致即抛（身份/协议/三类尝试核齐）
    si = runner.stage_inventory(out_dir, sid, stage)
    got = set(chunk) & set(si["completed_keys"])
    if len(got) != len(chunk):
        raise RuntimeError(f"{sid} stage{stage}：核账缺已完成键 "
                           f"{sorted(set(chunk) - got)[:10]}")
    if si["stopped_keys"]:
        raise RuntimeError(f"{sid} stage{stage}：存在停止键 "
                           f"{si['stopped_keys'][:5]}——须另立运行身份")
    return si


def _complete_stage(out_dir: Path, sid: str, stage: int,
                    shard_size: int) -> None:
    """逐片补齐一个阶段（50 rep 分片），每片后核账。"""
    spec = gen.SCENARIOS[sid]
    while True:
        si = runner.stage_inventory(out_dir, sid, stage)
        missing = si["missing"]
        if not missing:
            return
        chunk = missing[:shard_size]
        t0 = time.perf_counter()
        _log(f"{sid} stage{stage}：fill {chunk[0]}–{chunk[-1]}"
             f"（{len(chunk)} rep，缺 {si['n_missing']}）")
        runner.fill_missing(out_dir, sid, stage, missing=chunk)
        _check_inventories(out_dir, sid, stage, chunk)
        _log(f"{sid} stage{stage}：片完成（{time.perf_counter() - t0:.1f}s，"
             f"阶段缺 {runner.stage_inventory(out_dir, sid, stage)['n_missing']}）")
        assert spec.scenario == sid  # 防御：注册表键一致


def _stage_decision(out_dir: Path, sid: str, spec) -> dict:
    """首段判定（与终局共用同一受控接口与门函数）。"""
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=runner.rep_range(sid, 1))
    keys = sorted(merged)
    flat = runner.gate_inputs_from_records(
        [merged[k] for k in keys], keys=keys)
    assert len(flat) == len(keys)  # 受控接口断言 rep_keys
    report = t234gates.false_positive_report(flat, m_min=spec.m_min,
                                             rep_keys=keys)
    return {"stage1_decision": report["stage1_decision"],
            "verdict": report["verdict"], "report": report}


def _final_report(out_dir: Path, sid: str, spec) -> dict:
    """终局记账：两段合并 → 同一受控接口 → 终局门。"""
    expected = runner.rep_range(sid, 1) + runner.rep_range(sid, 2)
    paths = (runner.list_shards(out_dir, sid, 1)
             + runner.list_shards(out_dir, sid, 2))
    merged = runner.merge_shards(paths, expected_reps=expected)
    keys = sorted(merged)
    flat = runner.gate_inputs_from_records(
        [merged[k] for k in keys], keys=keys)
    assert len(flat) == len(keys)
    report = t234gates.false_positive_report(flat, m_min=spec.m_min,
                                             rep_keys=keys)
    return {"report": report, "n_delivered": len(keys),
            "envs": merged}


def _manifest_seam(out_dir: Path, commit: str, run_id: str,
                   signature: str, sids: list[str]) -> dict:
    """build_manifest → write_manifest → 读回 →（断言逐位一致）→
    resume_plan 用读回值对账（同身份可续——续算接缝）。"""
    man = runner.build_manifest(out_dir, commit=commit, run_id=run_id,
                                signature_sha256=signature)
    path = runner.write_manifest(out_dir, man)
    read_back = runner.read_manifest(path)
    if read_back != man:
        raise RuntimeError("manifest 往返不一致（读回 != 写出）")
    resumes = {}
    for sid in sids:
        resumes[sid] = runner.resume_plan(
            out_dir, sid, stage=1,
            expected_reps=runner.rep_range(sid, 1),
            manifest=read_back)  # 同身份 → 放行
    return {"manifest_path": str(path), "n_shards": len(man["shards"]),
            "resumes": resumes}


def run_batch(batch_id: int, out_root: Path, signature: str,
              run_id: str | None, shard_size: int) -> dict:
    """正式批次编排（固定运行指令）：三批次之一，50 rep 分片。"""
    commit = runner.run_identity()
    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(out_root) / f"{commit}-{run_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    sids = batches()[batch_id]
    _log(f"批次 {batch_id}（{len(sids)} 条件）→ {out_dir}")
    results = {}
    for sid in sids:
        spec = gen.SCENARIOS[sid]
        _complete_stage(out_dir, sid, 1, shard_size)
        head = _stage_decision(out_dir, sid, spec)
        entry = {"stage1": {k: head[k] for k in
                            ("stage1_decision", "verdict")}}
        if head["stage1_decision"] == "extend" and spec.appendable:
            _complete_stage(out_dir, sid, 2, shard_size)
        final = _final_report(out_dir, sid, spec)
        entry["final"] = {"verdict": final["report"]["verdict"],
                          "stage": final["report"]["stage"],
                          "n_delivered": final["n_delivered"]}
        if spec.role in ("must", "report_only", "power_insufficient"):
            rows = [runner.positive_reps_from_run(final["envs"][k])
                    for k in sorted(final["envs"])]
            flat_rows = [x for row in rows for x in row]
            pos = t234gates.positive_report(
                flat_rows, planned_n=spec.planned_n, role=spec.role,
                expected_reps=spec.n_stage1, m_min=spec.m_min)
            entry["positive"] = {"verdict": pos["verdict"]}
        results[sid] = entry
        _log(f"{sid}: {json.dumps(entry, ensure_ascii=False)}")
    seam = _manifest_seam(out_dir, commit, run_id, signature, sids)
    _log(f"manifest：{seam['manifest_path']}（{seam['n_shards']} 片登记，"
         "读回一致，续算对账放行）")
    return {"out_dir": str(out_dir), "commit": commit, "run_id": run_id,
            "results": results, "seam": {"manifest_path":
                                         seam["manifest_path"]}}


def run_rehearsal(out_root: Path) -> dict:
    """小规模管道彩排（**不是正式矩阵**）：负 S-3 × 3、正 P1 × 3、
    A-2 A2-1000 × 3——该规模门判为 INCOMPLETE/容量不足是预期；证明
    嵌套结构、键、清单、manifest 往返、续算接缝全通。"""
    commit = runner.run_identity()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(out_root) / f"{commit}-{run_id}-rehearsal"
    out_dir.mkdir(parents=True, exist_ok=True)
    _log(f"彩排 → {out_dir}（每条件 {REHEARSAL_REPS} rep）")
    out: dict = {"out_dir": str(out_dir), "commit": commit}

    # ① 负条件 S-3：走完全程（含 manifest 往返与续算接缝）
    sid = "S-3"
    runner.fill_missing(out_dir, sid, stage=1,
                        missing=list(range(REHEARSAL_REPS)))
    si = _check_inventories(out_dir, sid, 1, list(range(REHEARSAL_REPS)))
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=list(range(REHEARSAL_REPS)))
    keys = sorted(merged)
    flat = runner.gate_inputs_from_records(
        [merged[k] for k in keys], keys=keys)
    assert len(flat) == len(keys)
    spec = gen.SCENARIOS[sid]
    report = t234gates.false_positive_report(flat, m_min=spec.m_min,
                                             rep_keys=keys)
    assert report["verdict"] == "INCOMPLETE" and \
        report["completion_reason"] == "rep_keys_not_a_full_stage"
    # 3/500 不是完整首段——彩排规模下不完整表示是**预期**门判
    man = runner.build_manifest(out_dir, commit=commit, run_id=run_id,
                                signature_sha256="0" * 64)  # 彩排非签件
    mp = runner.write_manifest(out_dir, man)
    read_back = runner.read_manifest(mp)
    assert read_back == man, "manifest 往返不一致"
    plan = runner.resume_plan(out_dir, sid, stage=1,
                              expected_reps=runner.rep_range(sid, 1),
                              manifest=read_back)  # 同身份 → 放行
    assert plan["completed"] == list(range(REHEARSAL_REPS))
    assert plan["missing"] == list(range(REHEARSAL_REPS, spec.n_stage1))
    out["neg"] = {"scenario": sid, "reps": REHEARSAL_REPS,
                  "completed": si["completed_keys"],
                  "gate_verdict": report["verdict"],
                  "completion_reason": report["completion_reason"],
                  "manifest": str(mp),
                  "resume_completed": plan["completed"],
                  "resume_missing_n": len(plan["missing"])}

    # ② 正条件 P1：受控接口 → positive_reps_from_run → positive_report
    sid = "P1"
    runner.fill_missing(out_dir, sid, stage=1,
                        missing=list(range(REHEARSAL_REPS)))
    _check_inventories(out_dir, sid, 1, list(range(REHEARSAL_REPS)))
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=list(range(REHEARSAL_REPS)))
    rows = [runner.positive_reps_from_run(merged[k])
            for k in sorted(merged)]
    flat_rows = [x for row in rows for x in row]
    pspec = gen.SCENARIOS[sid]
    pos = t234gates.positive_report(flat_rows, planned_n=pspec.planned_n,
                                    role=pspec.role,
                                    expected_reps=pspec.n_stage1,
                                    m_min=pspec.m_min)
    assert pos["verdict"] == "INCOMPLETE"  # 3/200 主分母不足——预期
    out["pos"] = {"scenario": sid, "reps": REHEARSAL_REPS,
                  "rows": rows, "verdict": pos["verdict"]}

    # ③ A-2 诊断条件 A2-1000：明细封存路径
    sid = "A2-1000"
    runner.fill_missing(out_dir, sid, stage=1,
                        missing=list(range(REHEARSAL_REPS)))
    si = _check_inventories(out_dir, sid, 1, list(range(REHEARSAL_REPS)))
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=list(range(REHEARSAL_REPS)))
    rec0 = merged[0]["records"][0]
    assert rec0.get("a2_pairs") is not None and \
        rec0.get("a2_day_agg") is not None  # 明细显式封存
    out["a2"] = {"scenario": sid, "reps": REHEARSAL_REPS,
                 "completed": si["completed_keys"],
                 "a2_pairs_n": len(rec0["a2_pairs"])}
    _log("彩排完成：" + json.dumps(
        {k: v for k, v in out.items() if k != "commit"},
        ensure_ascii=False)[:400] + "…")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rehearsal", action="store_true",
                    help="小规模管道彩排（不是正式矩阵）")
    ap.add_argument("--batch", type=int, choices=sorted(batches()),
                    help="正式批次号（1/2/3）")
    ap.add_argument("--out-root", type=Path, default=default_out_root(),
                    help="输出根（缺省 %%LOCALAPPDATA%%/T234/runs）")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--signature-sha256", default=None,
                    help="签件 v2 SHA-256（正式批次必填）")
    ap.add_argument("--shard-size", type=int, default=SHARD_SIZE)
    args = ap.parse_args()
    if args.rehearsal:
        run_rehearsal(args.out_root)
        return 0
    if args.batch is None:
        ap.error("正式运行须给 --batch（彩排请加 --rehearsal）")
    if not args.signature_sha256:
        ap.error("正式运行须显式给 --signature-sha256（签件 v2 哈希；"
                 "固定运行指令 4）")
    run_batch(args.batch, args.out_root, args.signature_sha256,
              args.run_id, args.shard_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
