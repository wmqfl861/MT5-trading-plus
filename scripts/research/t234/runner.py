"""T234 纯合成预研：离线运行器——单 rep 执行、分片、续算、合并、manifest
与 rep 0 计时（方案 v4 §5.1–§5.4；第六份裁决"分片与续算从首段启用"）。

- 分片：条件 × 阶段 × 不重叠 rep 区间，一个 JSON 文件；rep 范围按角色冻结
  （负对照首段 0–499、预定追加 500–999、S-3/S-4 无追加路径；正对照与 A-2
  0–199；固定几何的状态日历用 rep=−1 一次生成）。
- 分片号、工作进程及完成顺序均不入种子键；分片封存自身与已完成 rep 的
  哈希（canonical JSON 的 SHA-256，篡改即 ShardHashError）。
- 续算先核协议（种子基/版本/RNG/代码哈希）与已完成集合，只补原键缺项；
  版本或哈希变化另立运行身份（ProtocolMismatchError）。
- 合并检查无重无漏（MergeError）。
- 输出目录由参数给；缺省在系统临时目录下（绝不写进仓库工作树）。
- 73 条件矩阵须等统计定义与实现控制两道审核签出后才能启动；本模块提供
  run_scenario_rep / time_rep0 供 rep 0 计时与审核材料使用。

只用标准库与 numpy；不读任何真实行情。
"""
from __future__ import annotations

import hashlib
import json
import platform
import tempfile
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import calendar as t234cal
from . import gates as t234gates
from . import generator as gen
from . import matcher as t234match
from . import stats as t234stats

ALPHA = t234gates.ALPHA
FIXED_GEOMETRY_REP = gen.FIXED_GEOMETRY_REP
REPO_ROOT = t234stats.REPO_ROOT
PLAN_REL_PATH = Path("docs/research/t234-synthetic-prestudy-plan-2026-12-01.md")
MODULE_NAMES = ("calendar", "generator", "matcher", "stats", "gates", "runner")


class MergeError(RuntimeError):
    """合并检查发现重复或缺失。"""


class ShardHashError(RuntimeError):
    """分片哈希不符（篡改或损坏）。"""


class ProtocolMismatchError(RuntimeError):
    """协议、版本或代码哈希与既有分片不一致——另立运行身份，不得续算。"""


# ---------------------------------------------------------------- 种子键与协议


def rep_key(scenario_id: str, hypothesis_id: int, rep: int) -> list:
    """rep 的身份键前缀 [种子基, 版本, block, scenario, hypothesis_id, rep]
    （stream/hour 在取流时加；分片号、工作进程、完成顺序不在内）。"""
    spec = gen.SCENARIOS[scenario_id]
    return [gen.SEED_BASE, gen.VERSION, spec.block, spec.scenario,
            int(hypothesis_id), int(rep)]


def _module_hashes() -> dict:
    out = {}
    for name in MODULE_NAMES:
        p = Path(__file__).resolve().parent / f"{name}.py"
        out[f"{name}.py"] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def software_versions() -> dict:
    """解释器与关键库版本（方案 §5.3"解释器与库版本"；续算协议 F2 项）。"""
    return {"python": platform.python_version(), "numpy": np.__version__,
            "pandas": pd.__version__}


def default_protocol() -> dict:
    """续算协议（方案 §5.3、第六份裁决"续算先核协议、代码、软件版本和
    已完成集合"）：种子基、运行版本、RNG、**软件版本**（Python/numpy/
    pandas——任一变化即另立运行身份）、六模块代码哈希。`resume_plan`
    对整个 dict 逐字段核对。"""
    return {"seed_base": gen.SEED_BASE, "version": gen.VERSION,
            "rng": gen.RNG_NAME, "software_versions": software_versions(),
            "code_hashes": _module_hashes()}


# ---------------------------------------------------------------- 单 rep 执行


def _calendar_months_count(cal: t234cal.Calendar) -> int:
    seen = set()
    for i in range(cal.n_days):
        seen.add(cal.month_key(i))
    return len(seen)


def _inject_record(spec, cal, hyp, rep, res, xs, perm_rng=None) -> dict:
    """一个 (条件, 假设, rep) 的明细记录（§4.7 的行内核算项）。"""
    retained = res.retained
    pairs_months = [(p["month_t"], x) for p, x in zip(retained, xs)]
    sums = t234stats.monthly_sums(pairs_months)
    sums_str = {f"{y}-{m:02d}": v for (y, m), v in sums.items()}
    m_nz = sum(1 for v in sums.values() if v != 0)
    vecs = (t234stats.permutation_vectors(t234stats.PERM_VECTORS, m_nz, perm_rng)
            if m_nz >= 14 else None)
    test = t234stats.sign_flip_test(sums, m_min=spec.m_min, perm_vectors=vecs)
    return {
        "scenario": spec.scenario, "block": spec.block,
        "hypothesis_id": hyp, "rep": rep, "role": spec.role,
        "structure": spec.structure, "outcome_mode": spec.outcome_mode,
        "pi_d": spec.pi_d, "delta_p": spec.delta_p, "h": spec.h,
        "m_min": spec.m_min,
        "n_triggers": None,  # 由调用方补（状态层的触发日数）
        "pairs_initial": len(res.pairs), "pairs_retained": len(retained),
        "months_cal": _calendar_months_count(cal),
        "m_pairs": test["m_pairs"], "m_nz": test["m_nz"],
        "t_obs": test["t_obs"], "k": test["k"], "p": test["p"],
        "branch": test["branch"], "min_p": test["min_p"],
        "rejected": bool(test["p"] <= ALPHA),
        "not_testable_struct": bool(test["not_testable"]),
        "capacity_insufficient": bool(spec.planned_n is not None
                                      and len(retained) < spec.planned_n),
        "cross_month": res.cross_month,
        "month_sums": sums_str,
    }


def _run_a1_scenario(spec, cal, rep) -> dict:
    records = []
    per_hyp_rows = []
    for hyp in range(1, spec.h + 1):
        streams = {
            "situation": gen.rng(spec.scenario, hyp, rep, "situation"),
            "atr": gen.rng(spec.scenario, hyp,
                           FIXED_GEOMETRY_REP if spec.fixed_geometry else rep,
                           "atr"),
            "truth": gen.rng(spec.scenario, hyp, rep, "truth"),
            "outcome": gen.rng(spec.scenario, hyp, rep, "outcome"),
            "permutation": gen.rng(spec.scenario, hyp, rep, "permutation"),
        }
        state = gen.build_state(spec, cal, rep, streams)
        res = t234match.match_a1(gen.matcher_view(state), cal)
        retained = res.retained
        if spec.outcome_mode == "injected":
            trig_idx = np.array([p["t_idx"] for p in retained], dtype=np.int64)
            xs = ([int(v) for v in gen.pair_diffs(state["truth_zeta"], trig_idx,
                                                  spec.pi_d, spec.delta_p)]
                  if len(trig_idx) else [])
        elif spec.structure == "c1":
            wins = gen.c1_wins(state["hot"], streams["outcome"])
            xs = [int(wins[p["t_idx"]]) - int(wins[p["c_idx"]]) for p in retained]
        elif spec.structure == "c2":
            wins = gen.c2_wins(state["band"], streams["outcome"])
            xs = [int(wins[p["t_idx"]]) - int(wins[p["c_idx"]]) for p in retained]
        else:
            raise ValueError(f"结局模式不支持：{spec.outcome_mode}")
        rec = _inject_record(spec, cal, hyp, rep, res, xs,
                             perm_rng=streams["permutation"])
        rec["n_triggers"] = int(np.sum(state["flags"] == 1))
        if spec.planned_n is not None:
            rec["planned_n"] = spec.planned_n
        records.append(rec)
        per_hyp_rows.append(res.pairs)
    out = {"scenario": spec.scenario, "rep": rep, "records": records,
           "family": None,
           "pair_table_sha": t234match.pair_table_sha(
               [dict(p, hyp=hyp + 1) for hyp, rows in enumerate(per_hyp_rows)
                for p in rows])}
    if spec.h > 1:
        # neg/pos-Holm：保留原 H；真正缺统计量（无留存对）才 1 占位（§3.4）
        pv = {f"h{r['hypothesis_id']}": (r["p"] if r["pairs_retained"] else None)
              for r in records}
        filled, sha = t234stats.holm_with_placeholder(pv)
        out["family"] = {"adjusted": filled, "source_sha256": sha,
                         "rejected_ids": [k for k, v in filled.items()
                                          if v <= ALPHA],
                         "can_start": any(v <= ALPHA for v in filled.values())}
    return out


def _run_a2_scenario(spec, cal, rep) -> dict:
    hours = t234cal.decision_hours("A2")
    flags = {h: gen.a2_trigger_flags(cal.n_days,
                                     gen.rng(spec.scenario, 1, rep, "situation",
                                             hour=h)) for h in hours}
    comp = gen.a2_components(cal.n_days, gen.rng(spec.scenario, 1, rep, "outcome"))
    res = t234match.match_a2({"flags": flags}, cal)
    wins = np.column_stack([gen.a2_wins(comp, h, cal.n_days) for h in hours])
    daily = t234match.a2_daily_diff(res.retained, wins, cal.n_days)
    trig_days = sorted({p["t_idx"] for p in res.retained})
    pairs = [(cal.month_key(t), float(daily[t])) for t in trig_days]
    sums = t234stats.monthly_sums(pairs)
    sums_str = {f"{y}-{m:02d}": v for (y, m), v in sums.items()}
    perm_rng = gen.rng(spec.scenario, 1, rep, "permutation")
    m_nz = sum(1 for v in sums.values() if v != 0)
    vecs = (t234stats.permutation_vectors(t234stats.PERM_VECTORS, m_nz, perm_rng)
            if m_nz >= 14 else None)
    test = t234stats.sign_flip_test(sums, m_min=spec.m_min, perm_vectors=vecs)
    n_triggers = int(sum(1 for t in range(cal.n_days)
                         if any(flags[h][t] == 1 for h in hours)))
    rec = {
        "scenario": spec.scenario, "block": spec.block, "hypothesis_id": 1,
        "rep": rep, "role": spec.role, "structure": spec.structure,
        "outcome_mode": spec.outcome_mode, "pi_d": None, "delta_p": None,
        "h": 1, "m_min": spec.m_min, "n_triggers": n_triggers,
        "pairs_initial": len(res.pairs), "pairs_retained": len(res.retained),
        "months_cal": _calendar_months_count(cal),
        "m_pairs": test["m_pairs"], "m_nz": test["m_nz"],
        "t_obs": test["t_obs"], "k": test["k"], "p": test["p"],
        "branch": test["branch"], "min_p": test["min_p"],
        "rejected": bool(test["p"] <= ALPHA),
        "not_testable_struct": bool(test["not_testable"]),
        "capacity_insufficient": False,
        "cross_month": res.cross_month, "month_sums": sums_str,
    }
    return {"scenario": spec.scenario, "rep": rep, "records": [rec],
            "family": None,
            "pair_table_sha": t234match.pair_table_sha(res.pairs)}


def run_scenario_rep(scenario_id: str, rep: int) -> dict:
    """跑一个 (条件, rep)：状态生成（真值隔离）→ R0 盲配 → 结局 → 月级
    符号翻转 → 明细记录。确定性：同键逐位相同、乱序重放不变。"""
    spec = gen.SCENARIOS[scenario_id]
    cal = gen.calendar_for(spec)
    if spec.design == "A2":
        return _run_a2_scenario(spec, cal, rep)
    return _run_a1_scenario(spec, cal, rep)


# ---------------------------------------------------------------- 分片


def _canonical_bytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _shard_name(scenario_id: str, stage: int, rep_lo: int, rep_hi: int) -> str:
    return f"shard-{scenario_id}-stage{stage}-{rep_lo:05d}-{rep_hi:05d}.json"


def write_shard(out_dir: Path, scenario_id: str, stage: int, rep_lo: int,
                rep_hi: int, records: dict) -> Path:
    """写一个分片：meta（rep 键、协议）+ records，封存规范字节的 SHA-256。"""
    spec = gen.SCENARIOS[scenario_id]
    rep_keys = {str(r): [rep_key(scenario_id, hyp, r) for hyp in range(1, spec.h + 1)]
                for r in sorted(records)}
    payload = {"meta": {"scenario": scenario_id, "stage": stage,
                        "rep_lo": rep_lo, "rep_hi": rep_hi,
                        "rep_keys": rep_keys,
                        "protocol": default_protocol()},
               "records": {str(k): v for k, v in sorted(records.items())}}
    payload["sha256"] = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
    path = Path(out_dir) / _shard_name(scenario_id, stage, rep_lo, rep_hi)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def load_shard(path: Path) -> dict:
    """读分片并核哈希（篡改/损坏即 ShardHashError）。"""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    expected = payload.pop("sha256")
    if hashlib.sha256(_canonical_bytes(payload)).hexdigest() != expected:
        raise ShardHashError(f"分片哈希不符：{path}")
    return payload


def list_shards(out_dir: Path, scenario_id: str, stage: int) -> list:
    pat = f"shard-{scenario_id}-stage{stage}-*.json"
    return sorted(Path(out_dir).glob(pat))


def merge_shards(paths: list, expected_reps: list) -> dict:
    """合并分片：检查无重（MergeError）无漏（MergeError），返回 rep → 记录。"""
    merged: dict[int, dict] = {}
    for path in paths:
        payload = load_shard(path)
        for rep_str, rec in payload["records"].items():
            rep = int(rep_str)
            if rep in merged:
                raise MergeError(f"rep {rep} 在多个分片中重复：{path}")
            merged[rep] = rec
    missing = sorted(set(expected_reps) - set(merged))
    if missing:
        raise MergeError(f"缺 {len(missing)} 个 rep：{missing[:10]}…")
    return merged


def resume_plan(out_dir: Path, scenario_id: str, stage: int,
                expected_reps: list, protocol: dict | None = None,
                shard_paths: list | None = None) -> dict:
    """续算前核对：协议（种子基/版本/RNG/代码哈希）逐分片一致，否则
    ProtocolMismatchError；返回已完成与缺失（只补原键缺项）。"""
    protocol = protocol or default_protocol()
    paths = shard_paths if shard_paths is not None else list_shards(out_dir, scenario_id, stage)
    completed: set[int] = set()
    for path in paths:
        payload = load_shard(path)
        got = payload["meta"].get("protocol")
        if got != protocol:
            raise ProtocolMismatchError(
                f"分片协议与当前不一致（另立运行身份）：{path}")
        completed.update(int(r) for r in payload["records"])
    return {"completed": sorted(completed),
            "missing": sorted(set(expected_reps) - completed)}


def fill_missing(out_dir: Path, scenario_id: str, stage: int,
                 missing: list) -> dict:
    """只补原键缺项：跑缺失的 rep 并写入一个新分片。"""
    records = {rep: run_scenario_rep(scenario_id, rep) for rep in missing}
    if records:
        lo, hi = min(records), max(records) + 1
        write_shard(out_dir, scenario_id, stage, lo, hi, records)
    return records


# ---------------------------------------------------------------- rep 范围与 manifest


def rep_range(scenario_id: str, stage: int) -> list:
    """rep 范围（§2.4）：负对照首段 0–499、预定追加 500–999（S-3/S-4 无追加
    路径）；正对照与 A-2 0–199。"""
    spec = gen.SCENARIOS[scenario_id]
    if spec.role == "neg":
        if stage == 1:
            return list(range(spec.n_stage1))
        if stage == 2:
            return list(range(spec.n_stage1, spec.n_stage1 * 2)) if spec.appendable else []
        raise ValueError(f"未知阶段：{stage}")
    if stage == 1:
        return list(range(spec.n_stage1))
    if stage == 2:
        return []
    raise ValueError(f"未知阶段：{stage}")


def _fixed_geometry_pair_table_sha() -> str:
    cal = t234cal.fixed_geometry_calendar()
    state = gen.fixed_geometry_state(cal, gen.rng("P28", 1, FIXED_GEOMETRY_REP, "atr"))
    res = t234match.match_a1(gen.matcher_view(state), cal)
    if len(res.retained) != 339:
        raise RuntimeError(f"固定几何须 339 对，得到 {len(res.retained)}")
    return t234match.pair_table_sha(res.pairs)


def build_manifest(out_dir: Path | None = None) -> dict:
    """运行 manifest（§5.3）：方案 SHA（v4）、实现哈希、种子基与规范键格式、
    固定几何配对表 SHA（实际匹配器产出）、软件版本、UTC 时刻。"""
    plan_path = REPO_ROOT / PLAN_REL_PATH
    return {
        "seed_base": gen.SEED_BASE,
        "version": gen.VERSION,
        "rng": gen.RNG_NAME,
        "canonical_key": "[种子基,版本,block,scenario,hypothesis_id,rep,stream,hour]"
                         " 的规范 JSON（ASCII、紧凑分隔、无空白）→ SHA-256 前 16 字节大端",
        "fixed_utc_offset": t234cal.FIXED_UTC_OFFSET,
        "software_versions": software_versions(),
        "plan_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest(),
        "code_hashes": _module_hashes(),
        "holm_source_sha256": t234stats.holm_source_sha256(),
        "fixed_geometry_pair_table_sha": _fixed_geometry_pair_table_sha(),
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def write_manifest(out_dir: Path, manifest: dict) -> Path:
    path = Path(out_dir) / "manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                               indent=1), encoding="utf-8")
    return path


def read_manifest(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def default_output_dir() -> Path:
    """缺省输出目录：系统临时目录下（绝不写进仓库工作树）。"""
    return Path(tempfile.gettempdir()) / "t234-prestudy"


# ---------------------------------------------------------------- rep 0 计时


def time_rep0(scenario_id: str) -> dict:
    """单情景 rep 0 计时（§5.2、审核点③）：耗时、m_nz、峰值内存、输出量。
    一次只跑一个进程；不启动 73 条件矩阵。"""
    tracemalloc.start()
    t0 = time.perf_counter()
    out = run_scenario_rep(scenario_id, 0)
    wall = time.perf_counter() - t0
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    blob = json.dumps(out, ensure_ascii=False)
    rec0 = out["records"][0]
    return {"scenario": scenario_id, "role": rec0["role"],
            "wall_seconds": round(wall, 3), "m_nz": rec0["m_nz"],
            "pairs_retained": rec0["pairs_retained"],
            "n_triggers": rec0["n_triggers"],
            "branch": rec0["branch"],
            "peak_tracemalloc_bytes": peak,
            "output_bytes": len(blob.encode("utf-8"))}
