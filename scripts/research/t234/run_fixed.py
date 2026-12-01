"""T234 固定运行编排脚本（codex 审核①绑定四轮 §3 逐行）：**只做编排、
不含任何统计**——逐片 `fill_missing` → 每片 `stage_inventory`/
`shard_inventory` 核账（当场重算逐 rep 指纹）→ `merge_shards` 核无重
无漏无越界 → 门前**逐项**核 `rep_keys` 等于**实际获准的阶段键集**且
`len(rep_keys)==len(reps)` → 受控接口 `gate_inputs_from_records` → 门
函数（`t234gates`，两次负端门均 `must_verify=True`）→ 按整数账生成
`complete` 并保全 `signout/warns` → `d2_claim_ok` 核 D2 十六键 →
`check_delivery`（按内容）核全批实际交付 → `build_manifest`/
`write_manifest` → 读回逐位一致 → `positive_reps_from_run`。

固定运行指令（codex 前两轮 + 第四轮 §3）：
- 三批次 **45 / 27 / 1**：批 1 = 44 个负条件 + P1；批 2 = P2–P28 且
  **P28 先行**；批 3 = A2-1000 单列（A2-1000 不进第一批）。
- 片长 **50**（不可经 CLI 修改）；输出根 **`%LOCALAPPDATA%\\T234\\runs\\`**
  （不可经 CLI 修改；缺 LOCALAPPDATA 即拒绝，不退临时目录）；
  `--run-id` **必填**——三个正式命令共同使用同一 run_id，驱动不得各自
  生成。
- 恢复顺序：任何补片**之前**先读原检查点（原 `manifest.json`），经
  `resume_plan` 核完整运行目录（跨条件、跨阶段）、运行身份（commit、
  run_id、签件）与全部登记片，之后才按原键补片并推进清单；批末才写
  新 manifest（不得先补片再覆盖原检查点）。
- 签件参数须与签件 v2 blob 的**实算 SHA-256** 一致；`commit` 取
  `run_identity()`。

角色分流：负条件走负端首段门 + （仅 extend 获准时）终局门；正端
（must/report_only/power_insufficient）只走 `positive_report`（完整
保全 verdict/signout/warns，含 overdetect WARN）；A-2 单列诊断。

`--rehearsal` 为小规模管道彩排（不是正式矩阵）；`--evidence` 构造
预置分片并**直接经过正式 `run_batch`** 产出三组复送主证据。只写
%LOCALAPPDATA% 之下；一次只跑一个进程；不读真实行情、不联网、不
import MetaTrader5。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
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
from t234 import stats as t234stats  # noqa: E402

SHARD_SIZE = 50  # 固定运行指令：50 rep 分片（不可经 CLI 修改）
SIGNATURE_DOC_POSIX = "docs/research/t234-statistical-definitions-2026-12-01.md"
REHEARSAL_REPS = 3


def fixed_out_root() -> Path:
    """输出根：`%LOCALAPPDATA%\\T234\\runs`（固定运行指令；不可修改；
    缺 LOCALAPPDATA 即拒绝——不退回临时目录）。"""
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise RuntimeError("固定运行指令要求 %LOCALAPPDATA% 存在"
                           "（绑定四轮 §3：不退回临时目录）")
    return Path(base) / "T234" / "runs"


def fixed_batches() -> dict[int, list[str]]:
    """三批次 **45 / 27 / 1**（绑定四轮 §3）：批 1 = 44 个负条件 + P1；
    批 2 = P2–P28 且 P28 先行；批 3 = A2-1000 单列。"""
    neg = sorted(sid for sid, s in gen.SCENARIOS.items() if s.role == "neg")
    b1 = neg + ["P1"]
    rest = [f"P{i}" for i in range(2, 28)]  # P2..P27（P28 先行单列）
    b2 = ["P28"] + rest
    b3 = ["A2-1000"]
    assert (len(b1), len(b2), len(b3)) == (45, 27, 1)
    return {1: b1, 2: b2, 3: b3}


def _log(msg: str) -> None:
    print(f"[run_fixed {datetime.now(timezone.utc).strftime('%H:%M:%S')}] "
          f"{msg}", flush=True)


def _verify_signature(signature_sha256: str) -> str:
    """签件参数须与签件 v2 blob 的**实算**原始字节 SHA-256 一致
    （绑定四轮 §3：只验非空不算核）。"""
    actual = t234stats.git_blob_sha256(SIGNATURE_DOC_POSIX)
    if str(signature_sha256) != actual:
        raise RuntimeError(
            f"--signature-sha256 与签件 v2 blob 实算 SHA-256 不一致：参数 "
            f"{str(signature_sha256)[:16]}… vs 实算 {actual[:16]}…")
    return actual


def _verify_fingerprints(out_dir: Path, sid: str, stage: int) -> None:
    """每片核账当场**重算逐 rep 指纹**（绑定四轮 §3：核账不只查资源
    索引与完成键）。"""
    for path in runner.list_shards(out_dir, sid, stage):
        payload = runner.load_shard(path)
        fps = payload["meta"].get("rep_fingerprints") or {}
        for rep_str, rec in payload["records"].items():
            if rep_str not in fps:
                raise RuntimeError(f"{sid} stage{stage}：rep {rep_str} "
                                   f"指纹缺项：{path}")
            got = hashlib.sha256(
                runner._canonical_bytes(rec)).hexdigest()
            if got != fps[rep_str]:
                raise RuntimeError(f"{sid} stage{stage}：rep {rep_str} "
                                   f"指纹不符：{path}")


def _check_inventories(out_dir: Path, sid: str, stage: int,
                       chunk: list[int]) -> dict:
    """每片核账：分片清单（一致性核）+ 阶段清单（重复键/越界/停止键）
    + 当场重算逐 rep 指纹。"""
    runner.shard_inventory(out_dir)
    _verify_fingerprints(out_dir, sid, stage)
    si = runner.stage_inventory(out_dir, sid, stage)
    got = set(chunk) & set(si["completed_keys"])
    if len(got) != len(chunk):
        raise RuntimeError(f"{sid} stage{stage}：核账缺已完成键 "
                           f"{sorted(set(chunk) - got)[:10]}")
    if si["stopped_keys"]:
        raise RuntimeError(f"{sid} stage{stage}：存在停止键 "
                           f"{si['stopped_keys'][:5]}——须另立运行身份")
    return si


def _complete_stage(out_dir: Path, sid: str, stage: int) -> None:
    """逐片补齐一个阶段（50 rep 固定片长），每片后核账。"""
    while True:
        si = runner.stage_inventory(out_dir, sid, stage)
        missing = si["missing"]
        if not missing:
            return
        chunk = missing[:SHARD_SIZE]
        t0 = time.perf_counter()
        _log(f"{sid} stage{stage}：fill {chunk[0]}–{chunk[-1]}"
             f"（{len(chunk)} rep，缺 {si['n_missing']}）")
        runner.fill_missing(out_dir, sid, stage, missing=chunk)
        _check_inventories(out_dir, sid, stage, chunk)
        _log(f"{sid} stage{stage}：片完成（{time.perf_counter() - t0:.1f}s，"
             f"阶段缺 {runner.stage_inventory(out_dir, sid, stage)['n_missing']}）")


def _gate_from_merged(out_dir: Path, sid: str, spec,
                      approved_keys: list[int]) -> tuple[dict, dict]:
    """合并**实际获准的键集** → 门前逐项核 `rep_keys` 等于预期、
    `len(rep_keys)==len(reps)` → 受控接口 → 负端门（must_verify=True）。"""
    stage2_lo = spec.n_stage1 if (spec.role == "neg" and spec.appendable) \
        else spec.n_stage1
    stages = sorted({1 if k < stage2_lo else 2 for k in approved_keys})
    paths: list[Path] = []
    for st in stages:
        paths += runner.list_shards(out_dir, sid, st)
    merged = runner.merge_shards(paths, expected_reps=list(approved_keys))
    keys = sorted(merged)
    if keys != sorted(approved_keys):
        raise RuntimeError(f"{sid}：实际交付键集 {keys[:10]}… 与获准键集 "
                           f"{sorted(approved_keys)[:10]}… 不一致")
    flat = runner.gate_inputs_from_records(
        [merged[k] for k in keys], keys=keys)
    assert len(flat) == len(keys) == len(approved_keys)
    report = t234gates.false_positive_report(flat, m_min=spec.m_min,
                                             rep_keys=keys,
                                             must_verify=True)
    return merged, report


def _resume_checkpoint(out_dir: Path, sids: list[str], run_id: str,
                       signature: str) -> dict | None:
    """恢复顺序（绑定四轮 §3）：任何补片**之前**先读原检查点（原
    manifest.json），经 resume_plan 核**完整运行目录**（跨条件、跨阶段、
    run_id、签件、全部登记片）——通过才允许补片；无检查点（首次运行）
    返回 None。"""
    mp = out_dir / "manifest.json"
    if not mp.exists():
        return None
    checkpoint = runner.read_manifest(mp)
    for sid in sids:
        runner.resume_plan(out_dir, sid, stage=1,
                           expected_reps=runner.rep_range(sid, 1),
                           manifest=checkpoint, run_id=run_id,
                           signature_sha256=signature)
    _log(f"原检查点对账通过（{len(checkpoint.get('shards') or {})} 片登记）"
         "——开始按原键补片")
    return checkpoint


def _run_neg(out_dir: Path, sid: str, spec) -> dict:
    """负条件：负端首段门（must_verify=True）→ 仅 extend 获准追加 →
    终局门（must_verify=True）。终局键集按**实际获准的阶段**确定
    （pass/fail_point 后只有 0–499，不再无条件要 0–999）。"""
    _complete_stage(out_dir, sid, 1)
    stage1_keys = runner.rep_range(sid, 1)
    merged1, head = _gate_from_merged(out_dir, sid, spec, stage1_keys)
    entry = {"role": spec.role,
             "stage1": {"stage1_decision": head["stage1_decision"],
                        "verdict": head["verdict"],
                        "signout": head["signout"],
                        "warns": head["warns"]}}
    approved = list(stage1_keys)
    if head["stage1_decision"] == "extend" and spec.appendable:
        _complete_stage(out_dir, sid, 2)
        approved = stage1_keys + runner.rep_range(sid, 2)
        entry["stage1"]["extend_approved"] = True
    _, final = _gate_from_merged(out_dir, sid, spec, approved)
    # 整数账 complete：实际交付键 == 获准键（_gate_from_merged 已逐项核等，
    # 此处记入 complete；批末另有 check_delivery 全批核）
    entry["final"] = {"n_keys": len(approved),
                      "approved_keys": ("stage1" if len(approved)
                                        == spec.n_stage1 else
                                        "stage1+stage2"),
                      "verdict": final["verdict"],
                      "signout": final["signout"],
                      "warns": final["warns"],
                      "complete": True}
    return {"entry": entry, "report": final, "approved": approved}


def _run_positive(out_dir: Path, sid: str, spec) -> dict:
    """正端（must/report_only/power_insufficient）：只走
    positive_report——完整保全 verdict/signout/warns（含 overdetect
    WARN），不经过负端门。"""
    _complete_stage(out_dir, sid, 1)
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=runner.rep_range(sid, 1))
    keys = sorted(merged)
    if keys != runner.rep_range(sid, 1):
        raise RuntimeError(f"{sid}：交付键集与 200 键正端不符")
    rows = [runner.positive_reps_from_run(merged[k]) for k in keys]
    flat_rows = [x for row in rows for x in row]
    assert len(flat_rows) == len(keys)
    report = t234gates.positive_report(flat_rows, planned_n=spec.planned_n,
                                       role=spec.role,
                                       expected_reps=spec.n_stage1,
                                       m_min=spec.m_min)
    entry = {"role": spec.role,
             "positive": {"n_keys": len(keys),
                          "verdict": report["verdict"],
                          "signout": report["signout"],
                          "warns": report["warns"],
                          "detect_all": report.get("detect_all"),
                          "complete": len(keys) == spec.n_stage1}}
    return {"entry": entry, "report": report}


def _run_diagnostic(out_dir: Path, sid: str, spec) -> dict:
    """A-2 单列诊断（绑定四轮 §3：不做负端门）。"""
    _complete_stage(out_dir, sid, 1)
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=runner.rep_range(sid, 1))
    keys = sorted(merged)
    rec0 = merged[keys[0]]["records"][0]
    entry = {"role": spec.role,
             "diagnostic": {"n_keys": len(keys),
                            "a2_pairs_n": len(rec0.get("a2_pairs") or []),
                            "a2_day_agg_n": len(rec0.get("a2_day_agg")
                                                  or []),
                            "detail_sealed": bool(rec0.get("a2_pairs")
                                                  and rec0.get("a2_day_agg"))}}
    return {"entry": entry, "report": None}


def run_batch(batch_id: int, run_id: str, signature: str,
              only: list[str] | None = None) -> dict:
    """正式批次编排（绑定四轮 §3）：恢复顺序先读原检查点 → 角色分流 →
    批末 manifest 往返 + 续算接缝 + D2 十六键 + 全批交付核。"""
    commit = runner.run_identity()
    _verify_signature(signature)
    sids = [s for s in fixed_batches()[batch_id]
            if only is None or s in set(only)]
    if not sids:
        raise RuntimeError("--only 过滤后批次为空")
    out_dir = fixed_out_root() / f"{commit}-{run_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    _log(f"批次 {batch_id}（{len(sids)} 条件）→ {out_dir}")
    # 恢复顺序：任何补片之前先核原检查点（完整运行目录 + run_id + 签件）
    checkpoint = _resume_checkpoint(out_dir, sids, run_id, signature)
    results: dict = {}
    d2_rows: dict = {}
    for sid in sids:
        spec = gen.SCENARIOS[sid]
        if spec.role == "neg":
            res = _run_neg(out_dir, sid, spec)
            results[sid] = res["entry"]
            if sid in t234gates.D2_MUST_SET:
                d2_rows[sid] = {"complete": res["entry"]["final"]["complete"],
                                "verdict": res["entry"]["final"]["verdict"],
                                "signout": res["entry"]["final"]["signout"]}
        elif spec.role == "diagnostic":
            res = _run_diagnostic(out_dir, sid, spec)
            results[sid] = res["entry"]
        else:
            res = _run_positive(out_dir, sid, spec)
            results[sid] = res["entry"]
            if sid in t234gates.D2_MUST_SET:
                d2_rows[sid] = {"complete": res["entry"]["positive"]
                                ["complete"],
                                "verdict": res["entry"]["positive"]
                                ["verdict"],
                                "signout": res["entry"]["positive"]
                                ["signout"]}
        _log(f"{sid}: {json.dumps(results[sid], ensure_ascii=False)}")
    # 批末 manifest：build → write → 读回逐位一致 → 新 manifest 下续算接缝
    man = runner.build_manifest(out_dir, commit=commit, run_id=run_id,
                                signature_sha256=signature)
    mp = runner.write_manifest(out_dir, man)
    read_back = runner.read_manifest(mp)
    if read_back != man:
        raise RuntimeError("manifest 往返不一致（读回 != 写出）")
    for sid in sids:
        runner.resume_plan(out_dir, sid, stage=1,
                           expected_reps=runner.rep_range(sid, 1),
                           manifest=read_back, run_id=run_id,
                           signature_sha256=signature)
    # D2 十六键（受控 D2_MUST_SET）：按整数账生成 complete、保全
    # signout/warns，d2_claim_ok 核键集恰为十六键
    claim = t234gates.d2_claim_ok(d2_rows) if d2_rows else False
    # 全批实际交付核（check_delivery 按内容判定）
    delivery = runner.check_delivery(out_dir, expected_conditions=sids)
    _log(f"D2 键 {len(d2_rows)}（claim={claim}）；交付 complete="
         f"{delivery['complete']} 缺 {len(delivery['missing_conditions'])}")
    return {"out_dir": str(out_dir), "commit": commit, "run_id": run_id,
            "batch": batch_id, "results": results, "d2_rows": d2_rows,
            "d2_claim_ok": claim, "delivery": delivery,
            "checkpoint_had_manifest": checkpoint is not None}


# ---------------------------------------------------------------- 彩排


def run_rehearsal(run_id: str | None) -> dict:
    """小规模管道彩排（**不是正式矩阵**）：负 S-3 × 3、正 P1 × 3、
    A-2 A2-1000 × 3——该规模门判 INCOMPLETE 是预期；证明嵌套、键、清单、
    manifest 往返、续算接缝全通。"""
    commit = runner.run_identity()
    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = fixed_out_root() / f"{commit}-{run_id}-rehearsal"
    out_dir.mkdir(parents=True, exist_ok=True)
    _log(f"彩排 → {out_dir}（每条件 {REHEARSAL_REPS} rep）")
    out: dict = {"out_dir": str(out_dir), "commit": commit}

    sid = "S-3"
    runner.fill_missing(out_dir, sid, stage=1,
                        missing=list(range(REHEARSAL_REPS)))
    si = _check_inventories(out_dir, sid, 1, list(range(REHEARSAL_REPS)))
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=list(range(REHEARSAL_REPS)))
    keys = sorted(merged)
    flat = runner.gate_inputs_from_records([merged[k] for k in keys],
                                           keys=keys)
    assert len(flat) == len(keys)
    spec = gen.SCENARIOS[sid]
    report = t234gates.false_positive_report(flat, m_min=spec.m_min,
                                             rep_keys=keys)
    assert report["verdict"] == "INCOMPLETE" and \
        report["completion_reason"] == "rep_keys_not_a_full_stage"
    man = runner.build_manifest(out_dir, commit=commit, run_id=run_id,
                                signature_sha256="0" * 64)  # 彩排非签件
    mp = runner.write_manifest(out_dir, man)
    read_back = runner.read_manifest(mp)
    assert read_back == man, "manifest 往返不一致"
    plan = runner.resume_plan(out_dir, sid, stage=1,
                              expected_reps=runner.rep_range(sid, 1),
                              manifest=read_back)
    assert plan["completed"] == list(range(REHEARSAL_REPS))
    out["neg"] = {"scenario": sid, "reps": REHEARSAL_REPS,
                  "completed": si["completed_keys"],
                  "gate_verdict": report["verdict"],
                  "completion_reason": report["completion_reason"],
                  "manifest": str(mp),
                  "resume_completed": plan["completed"],
                  "resume_missing_n": len(plan["missing"])}

    sid = "P1"
    runner.fill_missing(out_dir, sid, stage=1,
                        missing=list(range(REHEARSAL_REPS)))
    _check_inventories(out_dir, sid, 1, list(range(REHEARSAL_REPS)))
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=list(range(REHEARSAL_REPS)))
    rows = [runner.positive_reps_from_run(merged[k]) for k in sorted(merged)]
    flat_rows = [x for row in rows for x in row]
    pspec = gen.SCENARIOS[sid]
    pos = t234gates.positive_report(flat_rows, planned_n=pspec.planned_n,
                                    role=pspec.role,
                                    expected_reps=pspec.n_stage1,
                                    m_min=pspec.m_min)
    assert pos["verdict"] == "INCOMPLETE"  # 3/200 主分母不足——预期
    out["pos"] = {"scenario": sid, "reps": REHEARSAL_REPS,
                  "verdict": pos["verdict"]}

    sid = "A2-1000"
    runner.fill_missing(out_dir, sid, stage=1,
                        missing=list(range(REHEARSAL_REPS)))
    si = _check_inventories(out_dir, sid, 1, list(range(REHEARSAL_REPS)))
    out["a2"] = {"scenario": sid, "reps": REHEARSAL_REPS,
                 "completed": si["completed_keys"]}
    _log("彩排完成：" + json.dumps(
        {k: v for k, v in out.items() if k != "commit"},
        ensure_ascii=False)[:300] + "…")
    return out


# ---------------------------------------------------------------- 证据


def _forge_neg_env(sid: str, rep: int, *, rejected: bool = False,
                   h: int = 1, h1_rejected: bool = False) -> dict:
    """构造嵌套外层包（证据夹具——门函数仍独立判定，不注入结论）。
    H>1 的族 Holm 可观察且一致（adjusted 覆盖 H、rejected_ids 一致）。"""
    inner = [{"rejected": bool(rejected if i == 0 else False),
              "m_nz": 6, "capacity_insufficient": False,
              "not_testable_struct": False, "hypothesis_id": i + 1,
              "scenario": sid, "rep": int(rep)} for i in range(h)]
    fam = None
    if h > 1:
        adjusted = {f"h{i}": (0.001 if (i == 1 and h1_rejected) else 0.9)
                    for i in range(1, h + 1)}
        rejected_ids = ["h1"] if h1_rejected else []
        fam = {"can_start": bool(rejected_ids), "adjusted": adjusted,
               "rejected_ids": rejected_ids}
    return {"scenario": sid, "rep": int(rep), "records": inner,
            "family": fam, "pair_table_sha": "0" * 64}


def _forge_pos_env(sid: str, rep: int, *, h: int = 1,
                   h1_rejected: bool = True, retained: int = 200) -> dict:
    inner = [{"rejected": bool(h1_rejected if i == 0 else False),
              "m_nz": 6, "capacity_insufficient": False,
              "not_testable_struct": False, "hypothesis_id": i + 1,
              "pairs_retained": int(retained), "scenario": sid,
              "rep": int(rep)} for i in range(h)]
    adjusted = {f"h{i}": (0.001 if (i == 1 and h1_rejected) else 0.9)
                for i in range(1, h + 1)}
    fam = {"adjusted": adjusted,
           "source_sha256": "0" * 64,
           "rejected_ids": ["h1"] if h1_rejected else [],
           "can_start": bool(h1_rejected)}
    return {"scenario": sid, "rep": int(rep), "records": inner,
            "family": fam, "pair_table_sha": "0" * 64}


def _forge_a2_env(sid: str, rep: int) -> dict:
    """A-2 诊断外层包（明细封存字段非空，供 _run_diagnostic 断言）。"""
    return {"scenario": sid, "rep": int(rep),
            "records": [{"rejected": False, "m_nz": 8, "h": 1,
                         "not_testable_struct": False,
                         "hypothesis_id": 1, "scenario": sid,
                         "rep": int(rep),
                         "a2_pairs": [{"t": 1, "c": 3, "hour": 13,
                                       "distance": 2, "x": 0}],
                         "a2_day_agg": [{"day": 1, "d": 0.0,
                                         "n_pairs": 1}]}],
            "family": None, "pair_table_sha": "0" * 64}


def _seed_stage(out_dir: Path, sid: str, stage: int, keys: list[int],
                forge) -> None:
    envs = {k: forge(sid, k) for k in keys}
    lo, hi = min(keys), max(keys) + 1
    runner.write_shard(out_dir, sid, stage=stage, rep_lo=lo, rep_hi=hi,
                       records=envs,
                       resources={str(k): {"status": "ok",
                                           "wall_seconds": 0.1,
                                           "peak_tracemalloc_bytes": 1024,
                                           "output_bytes": 64}
                                  for k in keys})


def run_evidence(run_id: str, signature: str) -> dict:
    """复送主证据（绑定四轮 §5 末段）：三组**直接经过正式 run_batch**、
    用写好的分片（不真跑 1000 个 rep）——① 同一可追加负条件 S-6 的
    0/500、20/500、30/500 分别交付 500、1,000、500 键终局；② 另一条件
    的停止片在重启后首个新 rep 之前阻断；③ 完整 200 键正端、200 键
    A-2 与 D2 十六键各自产出冻结口径的报告。"""
    commit = runner.run_identity()
    _verify_signature(signature)
    out: dict = {"commit": commit, "run_id": run_id}
    root = fixed_out_root()

    # ---- ① S-6 三首段终局（三个独立 run 目录，same 批次/正式路径）----
    e1 = {}
    for label, k_rej, stage2 in (("pass_0_of_500", 0, False),
                                 ("extend_20_of_500", 20, True),
                                 ("fail_point_30_of_500", 30, False)):
        rid = f"{run_id}-E1-{label}"
        d = root / f"{commit}-{rid}"
        d.mkdir(parents=True, exist_ok=True)
        s1 = runner.rep_range("S-6", 1)
        _seed_stage(d, "S-6", 1, s1,
                    lambda s, r, kr=k_rej: _forge_neg_env(s, r,
                                                          rejected=r < kr))
        if stage2:
            s2 = runner.rep_range("S-6", 2)
            _seed_stage(d, "S-6", 2, s2, _forge_neg_env)
        res = run_batch(1, rid, signature, only=["S-6"])
        fin = res["results"]["S-6"]["final"]
        e1[label] = {"n_keys": fin["n_keys"],
                     "approved_keys": fin["approved_keys"],
                     "verdict": fin["verdict"],
                     "signout": fin["signout"],
                     "complete": fin["complete"]}
        expect = {"pass_0_of_500": (500, "PASS"),
                  "extend_20_of_500": (1000, "PASS"),
                  "fail_point_30_of_500": (500, "FAIL_point")}[label]
        assert fin["n_keys"] == expect[0], (label, fin)
        assert fin["verdict"] == expect[1], (label, fin)
    out["e1"] = e1

    # ---- ② 停止片重启阻断（另一条件 P1 的停止片；首个新 rep 之前）----
    rid = f"{run_id}-E2"
    d = root / f"{commit}-{rid}"
    d.mkdir(parents=True, exist_ok=True)
    _seed_stage(d, "S-6", 1, runner.rep_range("S-6", 1)[:50],
                _forge_neg_env)  # 部分 S-6 首段（重启后想补的目标）
    runner.fill_missing(d, "P1", stage=1, missing=list(range(3)))
    _write_stop(d, "P1", 1, 3)  # 另一条件的停止凭据
    # 原检查点（登记全部片，含停止片）——中断前的落盘状态
    man = runner.build_manifest(d, commit=commit, run_id=rid,
                                signature_sha256=signature)
    runner.write_manifest(d, man)
    before = sorted(p.name for p in d.glob("shard-*.json"))
    blocked = None
    try:
        # 重启：正式 run_batch 想补 S-6 首段——必须在首个新 rep 之前阻断
        run_batch(1, rid, signature, only=["S-6"])
    except RuntimeError as exc:
        blocked = str(exc)
    assert blocked is not None, "重启未被停止凭据阻断"
    after = sorted(p.name for p in d.glob("shard-*.json"))
    assert before == after, "阻断前不得写新片"
    out["e2"] = {"blocked": True, "reason_head": blocked[:120],
                 "no_new_shards": before == after}

    # ---- ③ D2 十六键 + 完整 200 键正端 + 200 键 A-2 ----
    d2_neg = sorted(sid for sid in t234gates.D2_MUST_SET
                    if gen.SCENARIOS[sid].role == "neg")
    d2_pos = sorted(sid for sid in t234gates.D2_MUST_SET
                    if gen.SCENARIOS[sid].role != "neg")
    assert len(d2_neg) == 11 and len(d2_pos) == 5
    rid = f"{run_id}-E3"
    d3 = fixed_out_root() / f"{commit}-{rid}"
    d3.mkdir(parents=True, exist_ok=True)
    # 预置伪造分片（夹具构造、门函数独立判定；不真跑 1000 个 rep）
    for sid in d2_neg:
        spec = gen.SCENARIOS[sid]
        _seed_stage(d3, sid, 1, runner.rep_range(sid, 1),
                    lambda s, r, sp=spec: _forge_neg_env(s, r, h=sp.h))
    for sid in d2_pos:
        spec = gen.SCENARIOS[sid]
        _seed_stage(d3, sid, 1, runner.rep_range(sid, 1),
                    lambda s, r, sp=spec: _forge_pos_env(
                        s, r, h=sp.h, h1_rejected=True,
                        retained=sp.planned_n or 200))
    _seed_stage(d3, "A2-1000", 1, runner.rep_range("A2-1000", 1),
                _forge_a2_env)
    r1 = run_batch(1, rid, signature, only=d2_neg)
    r2 = run_batch(2, rid, signature, only=d2_pos + ["P28"])
    merged_d2 = {**r1["d2_rows"], **r2["d2_rows"]}
    assert set(merged_d2) == set(t234gates.D2_MUST_SET)
    claim = t234gates.d2_claim_ok(merged_d2)
    assert claim is True, merged_d2
    r3 = run_batch(3, rid, signature, only=["A2-1000"])
    p4 = r2["results"]["P4"]["positive"]
    assert p4["n_keys"] == 200 and p4["verdict"] == "PASS" \
        and p4["signout"] == "allowed"
    a2 = r3["results"]["A2-1000"]["diagnostic"]
    assert a2["n_keys"] == 200 and a2["detail_sealed"]
    out["e3"] = {"d2_claim_ok": claim, "d2_keys": len(merged_d2),
                 "P4": p4, "A2-1000": a2,
                 "P28": r2["results"]["P28"]["positive"]}
    _log("证据完成：" + json.dumps(out, ensure_ascii=False)[:300] + "…")
    return out


def _write_stop(out_dir: Path, sid: str, stage: int, rep: int) -> Path:
    """写一张停止凭据片（证据夹具；四字段资源齐全；-fill- 序号命名）。"""
    stop = [{"rep": rep, "reason": "deterministic_error", "detail": "证据"}]
    resources = {str(rep): {"status": "sealed_stop",
                            "reason": "deterministic_error",
                            "wall_seconds": 0.1,
                            "peak_tracemalloc_bytes": 1024,
                            "output_bytes": 0}}
    payload = runner._build_shard_payload(sid, stage, rep, rep + 1, {},
                                          resources, [])
    payload["meta"]["stop_records"] = stop
    payload.pop("sha256", None)
    payload["sha256"] = hashlib.sha256(
        runner._canonical_bytes(payload)).hexdigest()
    seq = 1
    while True:
        target = out_dir / (f"shard-{sid}-stage{stage}-fill-"
                            f"{rep:05d}-{rep + 1:05d}-{seq:03d}.json")
        if not target.exists():
            break
        seq += 1
    return runner._write_payload(target, payload)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rehearsal", action="store_true",
                    help="小规模管道彩排（不是正式矩阵）")
    ap.add_argument("--evidence", action="store_true",
                    help="三组复送主证据（预置分片 + 正式 run_batch）")
    ap.add_argument("--batch", type=int, choices=sorted(fixed_batches()),
                    help="正式批次号（1/2/3；45/27/1 划分）")
    ap.add_argument("--run-id", default=None,
                    help="运行 ID（正式运行必填，多命令须共同）")
    ap.add_argument("--signature-sha256", default=None,
                    help="签件 v2 SHA-256（正式运行必填，与 blob 实算比对）")
    ap.add_argument("--only", default=None,
                    help="仅跑这些条件（逗号分隔；批次定义不变，供证据）")
    args = ap.parse_args()
    if args.rehearsal:
        run_rehearsal(args.run_id)
        return 0
    if args.evidence:
        if not args.run_id or not args.signature_sha256:
            ap.error("--evidence 须显式给 --run-id 与 --signature-sha256")
        run_evidence(args.run_id, args.signature_sha256)
        return 0
    if args.batch is None:
        ap.error("正式运行须给 --batch（彩排 --rehearsal / 证据 --evidence）")
    if not args.run_id:
        ap.error("正式运行须显式给 --run-id（多命令共同，驱动不得各自生成）")
    if not args.signature_sha256:
        ap.error("正式运行须显式给 --signature-sha256（签件 v2 哈希，"
                 "与 blob 实算比对）")
    only = [s.strip() for s in args.only.split(",")] if args.only else None
    run_batch(args.batch, args.run_id, args.signature_sha256, only=only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
