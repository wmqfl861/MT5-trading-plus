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
PLAN_REL_PATH = Path("docs/research/t234-synthetic-prestudy-plan-2026-12-01.md")
MODULE_NAMES = ("calendar", "generator", "matcher", "stats", "gates", "runner")


class MergeError(RuntimeError):
    """合并检查发现重复或缺失。"""


class ShardHashError(RuntimeError):
    """分片哈希不符（篡改或损坏）。"""


class ProtocolMismatchError(RuntimeError):
    """协议、版本或代码哈希与既有分片不一致——另立运行身份，不得续算。"""


class SealedStop(RuntimeError):
    """方案 §5.4 的封存类停止——携带触发 rep、机器可读原因与资源，封存后
    终止、不得按"失败 rep"续跑（审核①四轮第 4 项；绑定二轮 B 系统化）。"""

    def __init__(self, reason: str, rep: int | None = None,
                 detail: str = "", resources: dict | None = None):
        self.reason = str(reason)
        self.rep = None if rep is None else int(rep)
        self.detail = str(detail)
        self.resources = dict(resources or {})
        super().__init__(f"SealedStop[{self.reason}] rep={self.rep}: "
                         f"{self.detail}")


class InvalidStop(SealedStop):
    """跨档配对等匹配器缺陷触发的 §5.4 立即停止（SealedStop 子类）。"""

    def __init__(self, rep: int | None = None, detail: str = "",
                 resources: dict | None = None):
        super().__init__("cross_band_invalid", rep=rep, detail=detail,
                         resources=resources)


# ---------------------------------------------------------------- 种子键与协议


def rep_key(scenario_id: str, hypothesis_id: int, rep: int) -> list:
    """rep 的身份键前缀 [种子基, 版本, block, scenario, hypothesis_id, rep]
    （stream/hour 在取流时加；分片号、工作进程、完成顺序不在内）。"""
    spec = gen.SCENARIOS[scenario_id]
    return [gen.SEED_BASE, gen.VERSION, spec.block, spec.scenario,
            int(hypothesis_id), int(rep)]


def _module_hashes() -> dict:
    """六个模块的代码哈希——**Git 原始字节**（blob；评审 F6：与
    hash_semantics 声明一致，检出行尾配置无关，跨检出续算不误拒；git 以
    仓库根执行、fail-closed）。"""
    out = {}
    for name in MODULE_NAMES:
        out[f"{name}.py"] = t234stats.git_blob_sha256(
            f"scripts/research/t234/{name}.py")
    return out


def software_versions() -> dict:
    """解释器与关键库版本（方案 §5.3"解释器与库版本"；续算协议 F2 项）。"""
    return {"python": platform.python_version(), "numpy": np.__version__,
            "pandas": pd.__version__}


def run_identity() -> str:
    """运行身份（审核①四轮第 6 项·固定运行指令 4）：当前 HEAD 的**完整
    提交号**并核工作树干净（`git status --porcelain` 非空即拒绝；git 以
    仓库根执行，不随进程 cwd 漂移）。"""
    import subprocess

    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, check=True,
            cwd=str(t234stats.REPO_ROOT)).stdout.decode().strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"], capture_output=True,
            check=True, cwd=str(t234stats.REPO_ROOT)).stdout.decode()
    except Exception as exc:
        raise RuntimeError(
            f"无法确定运行身份（须在受控检出内运行）：{exc!r}") from exc
    if status.strip():
        raise RuntimeError(
            "工作树不干净——运行身份要求干净检出（git status --porcelain "
            "非空）")
    return head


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


def _audit_fields(res, retained: list, xs: list) -> dict:
    """第8项（审核①二轮·固定运行指令）：独立结果审所需的还原量——
    可复算留存膨胀的交易日序号、**全表**三种跨月归属（含留存对）、
    距离分组的 X 与有效对数（C1/C2 距离分组同式；month_sums + 配对表
    SHA 单独不足以还原）。"""
    attr = res.attribution_sensitivity
    attr_str = {k: {f"{y}-{m:02d}": v for (y, m), v in d.items()}
                for k, d in attr.items()}
    dist = {}
    for d in range(t234match.DIST_LO, t234match.DIST_HI + 1):
        pairs_d = [(pp, x) for pp, x in zip(retained, xs)
                   if int(pp["distance"]) == d]
        dist[str(d)] = {"n_pairs": len(pairs_d),
                        "x_sum": int(sum(x for _, x in pairs_d)),
                        "x_values": [int(x) for _, x in pairs_d]}
    return {"retained_trigger_days": sorted({int(pp["t_idx"]) for pp in retained}),
            "attribution_sensitivity": attr_str,
            "distance_groups": dist}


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
        **_audit_fields(res, retained, [int(x) for x in xs]),
    }


def _run_a1_scenario(spec, cal, rep) -> dict:
    records = []
    per_hyp_rows = []
    for hyp in range(1, spec.h + 1):
        # 正族真值（审核①裁决第 1 项；v4 §3.4 冻结）：恰 h1 植入 Δp，
        # 其余条目效应为 0——逐假设生成并逐条记录 (Δp, 0, 0, 0)
        hyp_dp = spec.delta_p if hyp == 1 else 0.0
        streams = {
            "situation": gen.rng(spec.scenario, hyp, rep, "situation"),
            # 修8（审核①裁决）：固定几何共用 ATR 流键（不含各自情景），
            # 四个条件共用整份状态日历（触发标记 + ATR 档）
            "atr": gen.fixed_geometry_atr_rng() if spec.fixed_geometry else
                   gen.rng(spec.scenario, hyp, rep, "atr"),
            "truth": gen.rng(spec.scenario, hyp, rep, "truth"),
            "outcome": gen.rng(spec.scenario, hyp, rep, "outcome"),
            "permutation": gen.rng(spec.scenario, hyp, rep, "permutation"),
        }
        state = gen.build_state(spec, cal, rep, streams)
        # 结局先行（审核①裁决一、C1；v4 §2.1）：潜在结局在盲配**之前**按原键
        # 预生成——注入档 = 全日历逐日阈值化（X 只依赖触发日潜变量，逐日
        # 阈值化与逐对阈值化逐位等价）；结局先行档 = 全日历赢标签。匹配器
        # 只见 flags/band，拿不到任何结局。
        if spec.outcome_mode == "injected":
            day_outcome = gen.pair_diffs(state["truth_zeta"],
                                         np.arange(cal.n_days, dtype=np.int64),
                                         spec.pi_d, hyp_dp)
        elif spec.structure == "c1":
            day_outcome = gen.c1_wins(state["hot"], streams["outcome"])
        elif spec.structure == "c2":
            day_outcome = gen.c2_wins(state["band"], streams["outcome"])
        else:
            raise ValueError(f"结局模式不支持：{spec.outcome_mode}")
        res = t234match.match_a1(gen.matcher_view(state), cal)
        # §5.4 停止规则：跨档对数 > 0 即 INVALID、立即停止（评审 S6 接线；
        # enforce_band=True 下结构性为 0，出现即匹配器缺陷）
        if res.cross_band_pairs > 0:
            raise InvalidStop(
                rep=rep,
                detail=f"INVALID：跨档对数 {res.cross_band_pairs} > 0"
                       f"（scenario={spec.scenario}）——匹配器缺陷，"
                       "按 §5.4 立即停止")
        retained = res.retained
        if spec.outcome_mode == "injected":
            xs = [int(day_outcome[p["t_idx"]]) for p in retained]
        else:
            xs = [int(day_outcome[p["t_idx"]]) - int(day_outcome[p["c_idx"]])
                  for p in retained]
        rec = _inject_record(spec, cal, hyp, rep, res, xs,
                             perm_rng=streams["permutation"])
        rec["delta_p"] = hyp_dp  # 逐条记录实际植入效应（审核①裁决第 1 项）
        rec["n_triggers"] = int(np.sum(state["flags"] == 1))
        if spec.structure == "c2":
            # 裁决二：逐条件报认领数／触发数及合法候选数
            rec["c2_claimed"] = int(np.sum(state["c2_claimed"]))
            rec["c2_triggers"] = rec["n_triggers"]
            rec["c2_eligible_candidates"] = int(state["c2_eligible"])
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
        # neg/pos-Holm：保留原 H；真正缺统计量（无留存对）才 1 占位（§3.4）。
        # 植入检出（审核①裁决第 1 项）只以 h1 的调整后拒绝计。
        pv = {f"h{r['hypothesis_id']}": (r["p"] if r["pairs_retained"] else None)
              for r in records}
        filled, sha = t234stats.holm_with_placeholder(pv)
        rejected_ids = [k for k, v in filled.items() if v <= ALPHA]
        out["family"] = {"adjusted": filled, "source_sha256": sha,
                         "rejected_ids": rejected_ids,
                         "can_start": any(v <= ALPHA for v in filled.values()),
                         "planted_detected": ("h1" in rejected_ids
                                              if spec.role != "neg" else None)}
        # 族可检性（审核①裁决第 2 项）：逐 rep 用各条**实际 m_nz** 构成几何
        # 最小 p 向量，走完整 Holm——负族看能否启动、正族看 h1 能否到达；
        # 观察 p 的拒绝另计（"实际拒绝"≠"可检"）
        min_p_vec = [2.0 ** (-int(r["m_nz"])) for r in records]
        rehearsal = t234stats.family_rehearsal(min_p_vec)
        family_testable = (rehearsal["can_start"] if spec.role == "neg"
                           else "h1" in rehearsal["rejected"])
        for r in records:
            # 族级口径覆盖单条 m_nz 判据：族的拒绝能力不能由单个 m_nz 判定
            r["not_testable_struct"] = not family_testable
        out["family"]["rehearsal"] = {
            "min_p_vector": min_p_vec,
            "adjusted": rehearsal["adjusted"],
            "can_start": rehearsal["can_start"],
            "rejected_ids": rehearsal["rejected"],
        }
        out["family"]["family_testable"] = family_testable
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
    col = {h: i for i, h in enumerate(sorted(t234cal.decision_hours("A2")))}
    x_pairs = [int(wins[p["t_idx"], col[p["hour"]]]
                   - wins[p["c_idx"], col[p["hour"]]])
               for p in res.retained]
    rec.update(_audit_fields(res, res.retained, x_pairs))
    # 第5项(b)（审核①四轮·固定运行指令 3）：日期/小时配对明细与按触发日的
    # 日级聚合**显式封存**——独立结果审可逐对与逐日核账
    rec["a2_pairs"] = [{"t": int(p["t_idx"]), "c": int(p["c_idx"]),
                        "hour": int(p["hour"]), "distance": int(p["distance"]),
                        "x": int(x)} for p, x in zip(res.retained, x_pairs)]
    day_counts: dict = {}
    for pp in res.retained:
        day_counts[pp["t_idx"]] = day_counts.get(pp["t_idx"], 0) + 1
    rec["a2_day_agg"] = [{"day": int(t), "d": float(daily[t]),
                          "n_pairs": int(day_counts.get(t, 0))}
                         for t in trig_days]
    return {"scenario": spec.scenario, "rep": rep, "records": [rec],
            "family": None,
            "pair_table_sha": t234match.pair_table_sha(res.pairs)}


def positive_reps_from_run(out: dict) -> list[dict]:
    """第6项（审核①二轮第 6 项）：正端汇总入口的**显式转换**——按假设 ID
    取植入条目（h1 = hypothesis_id == 1，检出状态取族级完整 Holm 的
    `family.rejected_ids`，不用逐条未校正的 `rejected`），并核字段存在；
    直接把原始 runner 记录传 `gates.positive_report` 会静默取默认值。"""
    sid = out.get("scenario")
    spec = gen.SCENARIOS.get(sid)
    if spec is None:
        raise ValueError(f"positive_reps_from_run：未知条件 {sid!r}")
    ids = sorted(int(r["hypothesis_id"]) for r in out["records"])
    if len(ids) != spec.h or sorted(set(ids)) != list(range(1, spec.h + 1)):
        # C（绑定二轮）：原始记录数与唯一 ID 全集按注册表核对
        raise ValueError(f"{sid}：记录数/唯一假设 ID 全集与注册表不符"
                         f"（{ids} vs H={spec.h}）")
    recs = {int(r["hypothesis_id"]): r for r in out["records"]}
    if 1 not in recs:
        raise ValueError("缺假设 1（植入条目）的记录")
    rec = recs[1]
    for field in ("pairs_retained", "m_nz", "not_testable_struct"):
        if field not in rec:
            raise ValueError(f"h1 记录缺字段：{field}")
    if spec.h > 1:
        # C（绑定二轮）：H>1 须有完整族结果——rejected_ids 缺失即拒绝，
        # 不静默计作未拒绝
        fam = out.get("family")
        if fam is None or "rejected_ids" not in fam:
            raise ValueError(f"{sid}：H>1 须有完整族结果（family.rejected_ids"
                             " 缺失）")
        h1_rejected = "h1" in fam["rejected_ids"]
    else:
        # 第5项(a)（审核①四轮·固定运行指令 2）：13 个 H=1 条件（P1、P28
        # 等）没有族——按唯一 h1 的检验结果转换（单假设的 rejected 即最终
        # 检验结论；无 Holm 可言）
        h1_rejected = bool(rec["rejected"])
    return [{"h1_rejected": h1_rejected,
             "h1_retained": int(rec["pairs_retained"]),
             "m_nz": int(rec["m_nz"]),
             "not_testable_struct": bool(rec["not_testable_struct"])}]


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
    # B（绑定二轮）：allow_nan=False——JSON 不得写出非有限值
    return json.dumps(obj, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _shard_name(scenario_id: str, stage: int, rep_lo: int, rep_hi: int) -> str:
    return f"shard-{scenario_id}-stage{stage}-{rep_lo:05d}-{rep_hi:05d}.json"


FAILURE_CONVENTION = ("失败的 rep 永不写入分片的 records；失败集合 = "
                      "expected_reps − completed，由 stage_inventory 的 "
                      "missing/n_missing（及各片 failed_reps_sealed）与 "
                      "merge_shards 的无漏检查验证（审核①三轮；四轮第 3 项"
                      "改用实际字段）")


def _build_shard_payload(scenario_id: str, stage: int, rep_lo: int,
                         rep_hi: int, records: dict,
                         resources: dict | None,
                         failed_reps: list | None) -> dict:
    """写一个分片：meta（rep 键、协议、资源记录、失败索引、约定）+ records，
    封存规范字节的 SHA-256（审核①三轮：失败 rep 永不入 records，失败集合
    = expected_reps − completed，由 shard_inventory 验证）。"""
    spec = gen.SCENARIOS[scenario_id]
    # 第1项（审核①四轮）：入口 int 归一——sorted(records) 依赖调用方给整数
    # 键，此处显式转换并拒绝不可转的键
    norm: dict = {}
    for k, v in records.items():
        try:
            ik = int(k)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"write_shard：rep 键 {k!r} 不可转为整数——"
                             "分片记录键须为整数 rep 编号") from exc
        if ik in norm:
            # A1（绑定二轮）：归一碰撞在赋值前拒绝——[0, "0", …] 不得静默合并
            raise ValueError(f"write_shard：rep 键归一碰撞（{k!r} 与既有整数键 "
                             f"{ik} 重复）")
        norm[ik] = v
    records = norm
    resources = {str(rk): rv for rk, rv in (resources or {}).items()}
    rep_keys = {str(r): [rep_key(scenario_id, hyp, r) for hyp in range(1, spec.h + 1)]
                for r in sorted(records)}
    payload = {"meta": {"scenario": scenario_id, "stage": stage,
                        "rep_lo": rep_lo, "rep_hi": rep_hi,
                        "rep_keys": rep_keys,
                        # 第8项（审核①二轮·固定运行指令）：每 rep 指纹（独立
                        # 结果审可按指纹核账）、失败索引、哈希对象说明
                        "rep_fingerprints": {
                            str(rep): hashlib.sha256(
                                _canonical_bytes(rec)).hexdigest()
                            for rep, rec in sorted(records.items())},
                        # 审核①三轮：真实失败索引（有则封存；失败的 rep 永不
                        # 写入 records）+ 每片资源记录（墙钟/峰值内存/输出
                        # 字节/状态）+ 失败约定；A3（绑定二轮）：资源键统一
                        # 字符串化后再算自哈希 + schema 标记区分新旧分片
                        "failed_reps": sorted(int(r) for r in (failed_reps or [])),
                        "resources": dict(resources),
                        "resources_schema": 1,
                        "failure_convention": FAILURE_CONVENTION,
                        "sha256_object": "canonical JSON（键排序、紧凑分隔、"
                                         "ASCII）去掉自哈希字段 sha256 后字节"
                                         "的 SHA-256",
                        "protocol": default_protocol()},
               "records": {str(k): v for k, v in sorted(records.items())}}
    payload["sha256"] = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
    return payload


def _write_payload(path: Path, payload: dict) -> Path:
    # A4（绑定二轮）：写片只追加——独占创建（O_CREAT|O_EXCL 语义，"x" 模式），
    # 同名已存在即拒绝；B（绑定二轮）：allow_nan=False 禁止写出非有限值
    text = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    with open(path, "x", encoding="utf-8") as fh:
        fh.write(text)
    return path


def write_shard(out_dir: Path, scenario_id: str, stage: int, rep_lo: int,
                rep_hi: int, records: dict, resources: dict | None = None,
                failed_reps: list | None = None) -> Path:
    """写一个分片（固定名；**仅供首次落盘**——补算走 `fill_missing` 的
    fill 命名，不覆盖原片，审核①四轮第 4 项）。"""
    payload = _build_shard_payload(scenario_id, stage, rep_lo, rep_hi,
                                   records, resources, failed_reps)
    return _write_payload(Path(out_dir) / _shard_name(scenario_id, stage,
                                                      rep_lo, rep_hi), payload)


def load_shard(path: Path) -> dict:
    """读分片并核哈希（篡改/损坏即 ShardHashError）；返回的 payload 保留
    `sha256` 字段（分片清单 shard_inventory 要用它）。"""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    expected = payload.get("sha256")
    body = dict(payload)
    body.pop("sha256", None)
    if hashlib.sha256(_canonical_bytes(body)).hexdigest() != expected:
        raise ShardHashError(f"分片哈希不符：{path}")
    return payload


def list_shards(out_dir: Path, scenario_id: str, stage: int) -> list:
    pat = f"shard-{scenario_id}-stage{stage}-*.json"
    return sorted(Path(out_dir).glob(pat))


def merge_shards(paths: list, expected_reps: list) -> dict:
    """合并分片：检查无重（MergeError）、无漏（MergeError）、**无多余**——
    expected 之外的越界 rep 同样拒绝（评审 S3），返回 rep → 记录。"""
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
    extra = sorted(set(merged) - set(expected_reps))
    if extra:
        raise MergeError(f"多 {len(extra)} 个 expected 之外的 rep：{extra[:10]}…")
    return merged


def resume_plan(out_dir: Path, scenario_id: str, stage: int,
                expected_reps: list, protocol: dict | None = None,
                shard_paths: list | None = None,
                manifest: dict | None = None) -> dict:
    """续算前核对（审核①绑定二轮 B）：与原 manifest 对账（方案/Holm 哈希
    经协议参数核对、软件版本在协议内）、逐 rep 重算已完成 rep 的
    `rep_fingerprints`、识别此前封存的终止原因（**续算不能越过它**——存在
    即 RuntimeError，另立运行身份）；返回已完成与缺失（只补原键缺项）。"""
    protocol = protocol or default_protocol()
    if manifest is not None:
        # B（绑定二轮）：续算前与原 manifest 对账（方案/Holm 哈希）
        for field, current in (
                ("plan_sha256",
                 t234stats.git_blob_sha256(PLAN_REL_PATH.as_posix())),
                ("holm_source_sha256", t234stats.holm_source_sha256())):
            if manifest.get(field) != current:
                raise ProtocolMismatchError(
                    f"manifest 的 {field} 与当前不一致（另立运行身份）")
        if manifest.get("protocol") != protocol:
            raise ProtocolMismatchError("manifest 的续算协议与当前不一致")
    paths = shard_paths if shard_paths is not None else list_shards(out_dir, scenario_id, stage)
    completed: set[int] = set()
    sealed_stops: list = []
    for path in paths:
        payload = load_shard(path)
        got = payload["meta"].get("protocol")
        if got != protocol:
            raise ProtocolMismatchError(
                f"分片协议与当前不一致（另立运行身份）：{path}")
        # B（绑定二轮）：逐 rep 重算已完成 rep 的指纹（有 rep_fingerprints 的分片）
        fps = payload["meta"].get("rep_fingerprints") or {}
        for rep_str, rec in payload["records"].items():
            if rep_str in fps and hashlib.sha256(
                    _canonical_bytes(rec)).hexdigest() != fps[rep_str]:
                raise ShardHashError(f"rep {rep_str} 指纹不符：{path}")
        stops = payload["meta"].get("stop_records") or []
        if stops:
            sealed_stops.extend(stops)
        completed.update(int(r) for r in payload["records"])
    if sealed_stops:
        # B（绑定二轮）：续算不能越过封存的终止原因（另立运行身份）
        raise RuntimeError(
            f"存在封存的终止原因 {sealed_stops[:3]}…（共 {len(sealed_stops)} 条）"
            "——续算不能越过它，须另立运行身份")
    return {"completed": sorted(completed),
            "sealed_stops": [],
            "missing": sorted(set(expected_reps) - completed)}


def run_rep_with_resources(scenario_id: str, rep: int) -> tuple[dict | None, dict]:
    """单 rep 运行 + 资源记录（审核①三轮；绑定二轮 B 扩展）：墙钟、峰值内存
    （tracemalloc）、输出字节与运行状态。普通失败返回 (None, {status:
    "failed", …})；SealedStop 类停止（INVALID/未知条件/越界/确定性核算
    异常）向上抛（携带 rep/原因/资源），失败的 rep 永不进入分片 records。"""
    tracemalloc.start()
    t0 = time.perf_counter()
    try:
        out = run_scenario_rep(scenario_id, rep)
    except InvalidStop:
        # 第4项(b)（审核①四轮）：§5.4 封存类停止不从通用 except 吞掉——
        # 清理 tracing 后向上抛，由 fill_missing 封存已完成并立即停止
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        raise
    except KeyError as exc:
        # B（绑定二轮）：未知条件的查表失败 → 封存类停止（不落入普通 failed）
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        raise SealedStop("unknown_condition", rep=rep,
                         detail=repr(exc)[:300]) from exc
    except ValueError as exc:
        # B（绑定二轮）：确定性核算异常（Holm 非有限 p、容斥失衡、非有限
        # 月和、阈值越界等）→ 封存类停止，不记成普通 failed 继续
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        raise SealedStop("deterministic_error", rep=rep,
                         detail=repr(exc)[:300]) from exc
    except Exception as exc:  # noqa: BLE001 —— 失败照录（审核①三轮）
        wall = time.perf_counter() - t0
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return None, {"wall_seconds": round(wall, 3),
                      "peak_tracemalloc_bytes": peak, "output_bytes": 0,
                      "status": "failed", "error": repr(exc)[:300]}
    wall = time.perf_counter() - t0
    _cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    blob = json.dumps(out, ensure_ascii=False).encode("utf-8")
    return out, {"wall_seconds": round(wall, 3),
                 "peak_tracemalloc_bytes": peak,
                 "output_bytes": len(blob), "status": "ok"}


def fill_missing(out_dir: Path, scenario_id: str, stage: int,
                 missing: list) -> dict:
    """只补原键缺项：跑缺失的 rep 并**追加**为新的补片（审核①四轮第 4 项
    ——若目标名与既有分片撞名则改用 `…-fill-<起>-<止>-<序>.json`，原片与
    它的指纹永不覆盖；写片一律独占创建）。失败的 rep 照录进 `failed_reps`
    与失败资源（永不写入 records）；遇 `SealedStop`（§5.4 封存类停止：
    INVALID、未知条件、越界、确定性核算异常等）封存触发 rep 的索引、原因
    与资源后**立即上抛**——下一个 rep 不执行、不记成普通 failed；返回成功
    records。

    开跑前自检（审核①绑定二轮 B）：未知条件、stage 合法性、输入判重、
    越界键、stage2 的注册表允许追加 + 首段完整 + stage1_decision == "extend"。"""
    spec = gen.SCENARIOS.get(scenario_id)
    if spec is None:
        raise SealedStop("unknown_condition",
                         detail=f"未知条件：{scenario_id!r}")
    if stage not in (1, 2):
        raise SealedStop("unknown_stage", detail=f"stage={stage!r}")
    seen: set = set()
    for r in missing:
        rk = int(r)
        if rk in seen:
            raise ValueError(f"fill_missing：重复的 rep 键 {rk}（先判重）")
        seen.add(rk)
    missing = sorted(seen)
    expected_keys = set(rep_range(scenario_id, stage))
    out_of_range = [r for r in missing if r not in expected_keys]
    if out_of_range:
        raise SealedStop("rep_out_of_range", rep=out_of_range[0],
                         detail=f"越界键 {out_of_range[:10]}…（阶段范围 "
                                f"{min(expected_keys)}–{max(expected_keys)}）")
    if stage == 2:
        if not spec.appendable:
            raise ValueError(f"{scenario_id} 无追加路径（注册表 appendable="
                             f"False，S-3/S-4 无第二段）")
        st1 = stage_inventory(out_dir, scenario_id, 1)
        if st1["missing"]:
            raise ValueError(f"阶段一未完成（缺 {st1['n_missing']} 个 rep）——"
                             "不得进入 stage2")
        merged = merge_shards(list_shards(out_dir, scenario_id, 1),
                              expected_reps=list(range(spec.n_stage1)))
        ordered = [merged[k] for k in sorted(merged)]
        report = t234gates.false_positive_report(
            ordered, m_min=spec.m_min, rep_keys=sorted(merged))
        if report.get("stage") != 2:
            raise ValueError(f"阶段一首段判定为 {report.get('verdict')}"
                             f"（stage={report.get('stage')}）——未触发追加，"
                             "无 stage2 可补")
    records: dict = {}
    failed: list = []
    resources: dict = {}
    stop_records: list = []

    def seal(stop_records: list | None = None) -> Path | None:
        keys_all = [*records, *failed, *[int(k) for k in resources]]
        if not keys_all and not stop_records:
            return None
        lo, hi = min(keys_all), max(keys_all) + 1
        payload = _build_shard_payload(scenario_id, stage, lo, hi, records,
                                       resources, failed)
        payload["meta"]["stop_records"] = list(stop_records or [])
        payload.pop("sha256", None)  # 先弹旧自哈希，重算不含 sha256 的规范字节
        payload["sha256"] = hashlib.sha256(
            _canonical_bytes(payload)).hexdigest()
        target = Path(out_dir) / _shard_name(scenario_id, stage, lo, hi)
        if target.exists():
            seq = 1
            while True:
                target = Path(out_dir) / (
                    f"shard-{scenario_id}-stage{stage}-fill-"
                    f"{lo:05d}-{hi:05d}-{seq:03d}.json")
                if not target.exists():
                    break
                seq += 1
        return _write_payload(target, payload)

    try:
        for rep in missing:
            try:
                out, res = run_rep_with_resources(scenario_id, rep)
            except SealedStop as exc:
                # B（绑定二轮）：§5.4 封存类停止——封存触发 rep 的索引、
                # 原因与资源后**终止**（下一个 rep 不执行、不记成普通 failed）
                rep_key = str(exc.rep) if exc.rep is not None else str(rep)
                exc.resources.setdefault("status", "sealed_stop")
                exc.resources.setdefault("reason", exc.reason)
                resources[rep_key] = exc.resources
                stop_records.append({"rep": exc.rep if exc.rep is not None
                                     else rep, "reason": exc.reason,
                                     "detail": exc.detail})
                seal(stop_records=stop_records)
                raise
            resources[str(rep)] = res
            if out is None:
                failed.append(rep)
            else:
                records[rep] = out
    except InvalidStop:
        seal()  # 封存已完成的 rep 与资源
        raise
    seal()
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
    state = gen.fixed_geometry_state(cal, gen.fixed_geometry_atr_rng())
    res = t234match.match_a1(gen.matcher_view(state), cal)
    if len(res.retained) != 339:
        raise RuntimeError(f"固定几何须 339 对，得到 {len(res.retained)}")
    return t234match.pair_table_sha(res.pairs)


def condition_registry() -> dict:
    """每条件的重复数与阶段（§5.3）：73 个条件逐个列角色、假设数、首段/
    最坏 rep 数、各阶段 rep 范围、规划 n 与日历（§4.7 行身份的可机读版）。"""
    out = {}
    for sid, spec in gen.SCENARIOS.items():
        out[sid] = {
            "role": spec.role, "h": spec.h,
            "n_stage1": spec.n_stage1, "n_max": spec.n_max,
            "stage1_reps": rep_range(sid, 1), "stage2_reps": rep_range(sid, 2),
            "planned_n": spec.planned_n, "m_min": spec.m_min,
            "design": spec.design, "structure": spec.structure,
            "delta_p": spec.delta_p, "pi_d": spec.pi_d,
            "fixed_geometry": spec.fixed_geometry,
            "sparse_months": spec.sparse_months,
            "t_target": spec.t_target, "r": spec.r,
        }
    return out


def shard_inventory(out_dir: Path | None) -> dict:
    """各分片清单（§5.3；审核①四轮第 3 项修正）：每片回答"**哪次尝试**的
    键、封存失败与资源"——含一致性核对（status="failed" 的索引 == 封存的
    `failed_reps`；status="ok" 的索引 == 该片 `records` 的键，不一致即抛）。
    **阶段还缺哪些键**由 `stage_inventory` 统一计算（阶段预期键 − 所有有效
    分片完成键的并集）——单片的清单不再报阶段级 failed/n_failed（旧式会把
    其他分片的成功 rep 计为该片失败）。`sha256` 的哈希对象见
    `meta.sha256_object`。"""
    if out_dir is None or not Path(out_dir).is_dir():
        return {}
    inv = {}
    current_protocol = default_protocol()
    for scenario_id in gen.SCENARIOS:
        for stage in (1, 2):
            for path in list_shards(out_dir, scenario_id, stage):
                payload = load_shard(path)
                meta = payload["meta"]
                # A2（绑定二轮）：参与并集的分片先核片内条件、阶段、协议
                if meta.get("scenario") != scenario_id or                         meta.get("stage") != stage:
                    raise ValueError(
                        f"分片 {path.name}：内容为 {meta.get('scenario')!r} "
                        f"stage{meta.get('stage')!r}，与清单请求不一致")
                if meta.get("protocol") != current_protocol:
                    raise ProtocolMismatchError(
                        f"分片 {path.name}：协议与当前运行身份不一致"
                        "（另立运行身份）")
                resources = meta.get("resources", {})
                keys = sorted(int(r) for r in payload["records"])
                sealed_failed = sorted(int(r) for r in meta.get("failed_reps", []))
                failed_status = sorted(int(k) for k, v in resources.items()
                                       if v.get("status") == "failed")
                ok_status = sorted(int(k) for k, v in resources.items()
                                   if v.get("status") == "ok")
                if resources:
                    # 一致性核对只在有资源记录的分片上执行（未记录资源的老
                    # 分片无主张可核）
                    if failed_status != sealed_failed:
                        raise ValueError(
                            f"分片 {path.name}：resources 的失败索引 "
                            f"{failed_status} 与封存 failed_reps "
                            f"{sealed_failed} 不一致")
                    if ok_status != keys:
                        raise ValueError(
                            f"分片 {path.name}：resources 的成功索引 "
                            f"{ok_status} 与 records 键 {keys} 不一致")
                inv[path.name] = {
                    "sha256": payload["sha256"],
                    "hash_object": meta.get("sha256_object", ""),
                    "scenario": scenario_id, "stage": stage,
                    "keys": keys,
                    "failed_reps_sealed": sealed_failed,
                    "resources": resources,
                    "failure_convention": meta.get(
                        "failure_convention", FAILURE_CONVENTION),
                }
    return inv


def stage_inventory(out_dir: Path | None, scenario_id: str, stage: int) -> dict:
    """阶段聚合（审核①四轮第 3 项）：回答"**阶段还缺哪些键**"——
    missing = 阶段预期键 − 所有有效分片完成键的并集；`failed_attempts` =
    各片封存失败索引的并集（"哪次尝试失败"）。完整阶段的 missing 为空。"""
    if out_dir is None or not Path(out_dir).is_dir():
        return {"expected_n": len(rep_range(scenario_id, stage)),
                "completed_keys": [], "missing": rep_range(scenario_id, stage),
                "n_missing": len(rep_range(scenario_id, stage)),
                "failed_attempts": [], "shards": {}}
    expected = rep_range(scenario_id, stage)
    expected_set = set(expected)
    current_protocol = default_protocol()
    completed_union: set = set()
    failed_attempts: set = set()
    shards = {}
    for path in list_shards(out_dir, scenario_id, stage):
        payload = load_shard(path)
        meta = payload["meta"]
        # A2（绑定二轮）：参与并集的分片核片内条件、阶段、协议
        if meta.get("scenario") != scenario_id or                 meta.get("stage") != stage:
            raise ValueError(
                f"分片 {path.name}：内容为 {meta.get('scenario')!r} "
                f"stage{meta.get('stage')!r}，与清单请求不一致")
        if meta.get("protocol") != current_protocol:
            raise ProtocolMismatchError(
                f"分片 {path.name}：协议与当前运行身份不一致")
        keys = sorted(int(r) for r in payload["records"])
        dup = completed_union & set(keys)
        if dup:
            raise MergeError(f"跨分片重复完成键：{sorted(dup)[:10]}…")
        # 全部尝试键（完成键 + 封存失败索引）核越界
        attempt = set(keys) | set(int(r) for r in meta.get("failed_reps", []))
        out_of_range = sorted(attempt - expected_set)
        if out_of_range:
            raise ValueError(f"分片 {path.name}：尝试键越界 "
                             f"{out_of_range[:10]}…")
        completed_union.update(keys)
        failed_attempts.update(int(r) for r in meta.get("failed_reps", []))
        shards[path.name] = {"keys": keys,
                             "failed_reps_sealed": sorted(
                                 int(r) for r in
                                 meta.get("failed_reps", []))}
    missing = sorted(set(expected) - completed_union)
    extra = sorted(completed_union - set(expected))
    if extra:
        raise MergeError(f"阶段 {scenario_id} stage{stage} 出现预期之外的键："
                         f"{extra[:10]}…")
    return {"expected_n": len(expected),
            "completed_keys": sorted(completed_union),
            "missing": missing, "n_missing": len(missing),
            "failed_attempts": sorted(failed_attempts),
            "shards": shards}


def frozen_constants() -> dict:
    """§2.4（与 §3、§4 冻结数值）的全部冻结常量——manifest 逐项记账。"""
    p01_25, p10_25 = gen.chain_transitions(0.25, 5)
    return {
        # 日历与时槽（§2.4）
        "calendar_start": t234cal.CAL_START.isoformat(),
        "slots_per_day": t234cal.SLOTS_PER_DAY,
        "k_hold": t234cal.K_HOLD,
        "decision_hours_a1": list(t234cal.DECISION_HOUR_A1),
        "decision_hours_a2": list(t234cal.DECISION_HOUR_A2),
        "signal_close_minutes": list(t234cal.SIGNAL_CLOSE_MINUTES),
        "fixed_utc_offset": t234cal.FIXED_UTC_OFFSET,
        "n_days_formula": "ceil(T_target/r)+10",
        "a2_n_days": t234cal.A2_N_DAYS,
        "fixed_geometry_months": t234cal.FIXED_GEOMETRY_MONTHS,
        "fixed_geometry_mark_days": list(t234cal.FIXED_GEOMETRY_MARK_DAYS),
        "fixed_geometry_last_month_marks": list(t234cal.FIXED_GEOMETRY_LAST_MONTH_MARKS),
        # 链（§2.4）
        "chain_iid": {"p_01": "r", "p_10": "1-r"},
        "chain_persistent_l_s5": {"p_10": 0.2, "p_01_formula": "r/[5(1-r)]",
                                  "r0.25": {"p_01": p01_25, "p_10": p10_25}},
        "atr_switch_prob": 0.05,
        "stationary_start": True,
        # 匹配（§2.3）
        "control_distance_lo": t234match.DIST_LO,
        "control_distance_hi": t234match.DIST_HI,
        "attribution_scope": "全表（§2.3 预登记；评审 F4）",
        # 阈值化与结局（§2.1、§2.2、§3.3）
        "block_kappa": gen.BLOCK_KAPPA,
        "c1_win_base": gen.C1_WIN_BASE, "c1_win_hot": gen.C1_WIN_HOT,
        "c2_win_low": gen.C2_WIN_LOW, "c2_win_high": gen.C2_WIN_HIGH,
        "a2_hour_rate": gen.A2_HOUR_RATE,
        "a2_day_rate": gen.A2_DAY_RATE,
        "sparse_r": gen.SPARSE_R,
        # 种子与翻号（§2.4、§3.2）
        "seed_base": gen.SEED_BASE, "version": gen.VERSION,
        "rng": gen.RNG_NAME,
        "perm_vectors": t234stats.PERM_VECTORS,
        "exhaustive_max_m_nz": 13,
        "m_min": {"h1": 5, "h4": 7, "h12": 8},
        # DE（§2.2）
        "de_max_lag": t234stats.MAX_LAG,
        "de_total_tol": t234stats.DE_TOTAL_TOL,
        "de_tail_bound_b10": 20 * 0.9 ** (t234stats.MAX_LAG + 1),
        # 门（§4.1、§4.2、§4.7）
        "alpha": t234gates.ALPHA,
        "stage1_n": t234gates.STAGE1_N, "final_n": t234gates.FINAL_N,
        "pos_n": t234gates.POS_N,
        "detect_must_cp": t234gates.DETECT_MUST_CP,
        "detect_report_cp": t234gates.DETECT_REPORT_CP,
        "overdetect_p0": t234gates.OVERDETECT_P0,
        "overdetect_warn_k": t234gates.OVERDETECT_WARN_K,
        "availability_limit": t234gates.AVAILABILITY_LIMIT,
        "fixed_geometry_rep": gen.FIXED_GEOMETRY_REP,
    }


def build_manifest(out_dir: Path | None = None, commit: str | None = None,
                   run_id: str | None = None,
                   signature_sha256: str | None = None) -> dict:
    """运行 manifest（§5.3，评审 F5 补齐；审核①四轮第 6 项）：方案 SHA
    （Git blob）、实现哈希、种子基与规范键格式、固定几何配对表 SHA（实际
    匹配器产出）、软件版本、每条件的重复数与阶段、各分片与已完成 rep 的
    哈希、§2.4 全部冻结常量、UTC 时刻；**完整提交、run ID 与签件 v2
    SHA-256 三项须由调用方显式提供（缺失即拒绝）**——不由本函数自动生成。"""
    if not commit or not run_id or not signature_sha256:
        raise ValueError(
            "build_manifest 须显式提供 commit、run_id、signature_sha256 "
            "三项（固定运行指令 4：不由当前函数自动生成）")
    return {
        "seed_base": gen.SEED_BASE,
        "version": gen.VERSION,
        "rng": gen.RNG_NAME,
        "canonical_key": "[种子基,版本,block,scenario,hypothesis_id,rep,stream,hour]"
                         " 的规范 JSON（ASCII、紧凑分隔、无空白）→ SHA-256 前 16 字节大端",
        "fixed_utc_offset": t234cal.FIXED_UTC_OFFSET,
        "software_versions": software_versions(),
        "hash_semantics": "git_blob_raw_bytes：方案/Holm/实现哈希均为 "
                          "git cat-file blob HEAD:<路径> 的原始字节 SHA-256"
                          "（审核①裁决第 7 项）",
        "failure_convention": FAILURE_CONVENTION,
        "commit": str(commit), "run_id": str(run_id),
        "signature_v2_sha256": str(signature_sha256),
        "plan_sha256": t234stats.git_blob_sha256(PLAN_REL_PATH.as_posix()),
        "code_hashes": _module_hashes(),
        "holm_source_sha256": t234stats.holm_source_sha256(),
        "fixed_geometry_pair_table_sha": _fixed_geometry_pair_table_sha(),
        "conditions": condition_registry(),
        "shards": shard_inventory(out_dir),
        "frozen_constants": frozen_constants(),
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
