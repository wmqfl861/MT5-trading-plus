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
import os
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


class ManifestFormatError(RuntimeError):
    """原 manifest 的落盘 JSON 结构非法（重复对象成员——绑定十三次·
    阻断1）：解析层受控拒绝，冲突登记不得靠末值覆盖静默消失。"""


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
    """六个模块**与驱动**的代码哈希——**Git 原始字节**（blob；评审 F6：与
    hash_semantics 声明一致，检出行尾配置无关，跨检出续算不误拒；git 以
    仓库根执行、fail-closed）。**绑定十三次（写端 ii）**：驱动
    `run_fixed.py` 以签件 v2 的 Git blob 原始字节 SHA-256 口径登记进
    `code_hashes["run_fixed.py"]`（与六模块同一口径、同一身份链；驱动
    路径钉 `text eol=lf`——受控检出里工作树原始字节与 blob 相等）。"""
    out = {}
    for name in MODULE_NAMES:
        out[f"{name}.py"] = t234stats.git_blob_sha256(
            f"scripts/research/t234/{name}.py")
    out["run_fixed.py"] = t234stats.git_blob_sha256(
        "scripts/research/t234/run_fixed.py")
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
    pandas——任一变化即另立运行身份）、六模块与驱动的代码哈希（绑定
    十三次·写端 ii：驱动入表，manifest/续算协议/片内协议三处同一
    `_module_hashes`——顶层增键不让诚实续算误拒）。`resume_plan` 对整个
    dict 逐字段核对。"""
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
        # 逐行（绑定三轮）：完整 Holm 结果核——调整值覆盖原 H、各值有限且
        # 在概率范围内、rejected_ids 为合法集合并与调整值一致（仅给
        # rejected_ids 不得计检出；字符串 "h10" 的子串成员测试会把 h1 误判
        # 为检出）
        adjusted = fam.get("adjusted")
        legal_ids = {f"h{i}" for i in range(1, spec.h + 1)}
        if not isinstance(adjusted, dict) or set(adjusted) != legal_ids:
            raise ValueError(
                f"{sid}：族 Holm 调整值须覆盖原 H={spec.h} 的全部假设 ID "
                f"h1…h{spec.h}（得到 {sorted(adjusted) if isinstance(adjusted, dict) else type(adjusted).__name__}）"
                "——仅给 rejected_ids 不得计检出")
        for k, v in adjusted.items():
            if v is None:
                raise ValueError(f"{sid}：族调整值 {k} 缺失（None）")
            fv = float(v)
            if fv != fv or not 0.0 <= fv <= 1.0:
                raise ValueError(
                    f"{sid}：族调整值 {k}={v!r} 须为 [0,1] 内有限数")
        rid = fam["rejected_ids"]
        if isinstance(rid, str) or not isinstance(rid, (list, tuple, set,
                                                        frozenset)):
            raise ValueError(
                f"{sid}：family.rejected_ids 须为合法 ID 集合，得到 "
                f"{type(rid).__name__}（字符串会按子串误判 h1）")
        rid_set = {str(x) for x in rid}
        if not rid_set <= legal_ids:
            raise ValueError(
                f"{sid}：rejected_ids 含合法集合之外的 ID："
                f"{sorted(rid_set - legal_ids)}")
        derived = {k for k, v in adjusted.items() if float(v) <= ALPHA}
        if rid_set != derived:
            raise ValueError(
                f"{sid}：rejected_ids {sorted(rid_set)} 与调整值拒绝集 "
                f"{sorted(derived)} 不一致")
        h1_rejected = "h1" in rid_set
    else:
        # 第5项(a)（审核①四轮·固定运行指令 2）：13 个 H=1 条件（P1、P28
        # 等）没有族——按唯一 h1 的检验结果转换（单假设的 rejected 即最终
        # 检验结论；无 Holm 可言）
        h1_rejected = bool(rec["rejected"])
    return [{"h1_rejected": h1_rejected,
             "h1_retained": int(rec["pairs_retained"]),
             "m_nz": int(rec["m_nz"]),
             "not_testable_struct": bool(rec["not_testable_struct"])}]


def gate_inputs_from_records(envelopes: list,
                             keys: list | None = None) -> list[dict]:
    """受控接口（绑定三轮·链1；**首段判定与终局共用**；绑定四轮收口为
    **完整负族接口**）：把 merge_shards 产出的每 rep **外层包**（嵌套
    结构——单假设结果或完整负族 Holm 结果）转换成误报门的每 rep 一条
    扁平输入 {"rejected","m_nz","capacity_insufficient",
    "not_testable_struct"}。**按注册表核原 H**（`len(records)` 不得识别
    H——H=4 的包剩一条不得按 H=1 放行）、核内层假设 ID 全集恰为
    {1..H}；H=1 取唯一内层记录；H>1 须有**观察到的完整 Holm 结果**：
    `adjusted` 覆盖 h1..hH、各值有限且在 [0,1]、`rejected_ids` 为合法
    集合且与调整值拒绝集一致（单给 {"can_start": true} 不得计族拒绝），
    rejected 取 `can_start`（= 任一调整后 p ≤ α）、not_testable_struct
    取族级字段。扁平 dict 直接传入（绕过接口）一律拒绝。"""
    flat: list[dict] = []
    for pos, env in enumerate(envelopes):
        recs = env.get("records") if isinstance(env, dict) else None
        if not isinstance(recs, list) or not recs:
            raise ValueError(
                f"门输入第 {pos} 项不是含 records 的 rep 外层包——须先经"
                "gate_inputs_from_records 受控转换（禁止把外层包或扁平 "
                "dict 直接送误报门）")
        sid = env.get("scenario")
        spec = gen.SCENARIOS.get(sid)
        if spec is None:
            raise ValueError(f"门输入第 {pos} 项的 scenario {sid!r} 不在"
                             "注册表——无法按注册表核原 H")
        if len(recs) != spec.h:
            raise ValueError(
                f"{sid} 的 rep 包（第 {pos} 项）内层记录数 {len(recs)} 与"
                f"注册表原 H={spec.h} 不符——不得按条数识别 H")
        ids = sorted(int(r.get("hypothesis_id", -1)) for r in recs)
        if ids != list(range(1, spec.h + 1)):
            raise ValueError(
                f"{sid} 的 rep 包（第 {pos} 项）内层假设 ID 全集 {ids} 与"
                f"H={spec.h} 的 {{1..{spec.h}}} 不符")
        for r in recs:
            for f in ("rejected", "m_nz", "not_testable_struct"):
                if f not in r:
                    raise ValueError(
                        f"rep 包第 {pos} 项内层记录缺字段 {f!r}")
        if keys is not None and int(env.get("rep", keys[pos])) != int(keys[pos]):
            raise ValueError(
                f"rep 包内 rep={env.get('rep')!r} 与键 {keys[pos]} 不一致")
        if spec.h == 1:
            r = recs[0]
            flat.append({"rejected": bool(r["rejected"]),
                         "m_nz": int(r["m_nz"]),
                         "capacity_insufficient": bool(
                             r.get("capacity_insufficient", False)),
                         "not_testable_struct": bool(
                             r["not_testable_struct"])})
        else:
            fam = env.get("family")
            if not isinstance(fam, dict):
                raise ValueError(
                    f"{sid} 的 rep 包（第 {pos} 项）缺完整负族 Holm 结果"
                    "（family）——族的误报以族级 Holm 计")
            # 绑定四轮：核观察到的完整 Holm 结果（不得单给 can_start）
            adjusted = fam.get("adjusted")
            legal_ids = {f"h{i}" for i in range(1, spec.h + 1)}
            if not isinstance(adjusted, dict) or set(adjusted) != legal_ids:
                raise ValueError(
                    f"{sid} 的 rep 包（第 {pos} 项）：族 Holm 调整值须覆盖"
                    f"原 H={spec.h} 的全部假设 ID——单给 can_start 不得计"
                    "族拒绝")
            for k, v in adjusted.items():
                if v is None:
                    raise ValueError(
                        f"{sid} 的 rep 包（第 {pos} 项）：族调整值 {k} 缺失")
                fv = float(v)
                if fv != fv or not 0.0 <= fv <= 1.0:
                    raise ValueError(
                        f"{sid} 的 rep 包（第 {pos} 项）：族调整值 {k}="
                        f"{v!r} 须为 [0,1] 内有限数")
            rid = fam.get("rejected_ids")
            if isinstance(rid, str) or not isinstance(rid, (list, tuple,
                                                            set, frozenset)):
                raise ValueError(
                    f"{sid} 的 rep 包（第 {pos} 项）：rejected_ids 须为合法"
                    f" ID 集合，得到 {type(rid).__name__}")
            rid_set = {str(x) for x in (rid or [])}
            if not rid_set <= legal_ids:
                raise ValueError(
                    f"{sid} 的 rep 包（第 {pos} 项）：rejected_ids 含合法"
                    f"集合之外的 ID：{sorted(rid_set - legal_ids)}")
            derived = {k for k, v in adjusted.items() if float(v) <= ALPHA}
            if rid_set != derived:
                raise ValueError(
                    f"{sid} 的 rep 包（第 {pos} 项）：rejected_ids "
                    f"{sorted(rid_set)} 与调整值拒绝集 {sorted(derived)} "
                    "不一致")
            # 绑定五轮（链1 反例）：rejected 由**已核实的拒绝集**生成——
            # 与拒绝集冲突的 can_start 标志一律拒绝（H=4 adjusted.h1=1/64
            # rejected_ids=[h1] can_start=False 曾把观察拒绝记成未拒绝，
            # 30/500 可把 FAIL_point 报成 PASS）
            if "can_start" in fam and \
                    bool(fam["can_start"]) != bool(derived):
                raise ValueError(
                    f"{sid} 的 rep 包（第 {pos} 项）：can_start="
                    f"{fam['can_start']!r} 与已核实的拒绝集 "
                    f"{sorted(derived)} 冲突——以拒绝集为准，冲突标志拒绝")
            flat.append({"rejected": bool(derived),
                         "m_nz": min(int(r["m_nz"]) for r in recs),
                         "capacity_insufficient": any(
                             bool(r.get("capacity_insufficient", False))
                             for r in recs),
                         "not_testable_struct": bool(
                             recs[0]["not_testable_struct"])})
    if keys is not None and len(flat) != len(keys):
        raise ValueError(f"门输入 {len(flat)} 条与 rep_keys {len(keys)} 个"
                         "数目不一致")
    return flat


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


def _sealed_failed_strict(failed_reps: list | None) -> list:
    """写端 failed_reps 的**转换前原值核**（绑定十轮·矩阵 21a）：逐项必须
    是 int 且不是 bool——float -0.75、字符串 "0"、布尔一类不再经 int()
    截断/折算落盘（读端 `_strict_attempt_indices` 同一口径）。"""
    out: list = []
    for r in (failed_reps or []):
        if isinstance(r, bool) or not isinstance(r, int):
            raise ValueError(
                f"write_shard：封存失败索引 {r!r} 不是严格整数——数值数组"
                "转换前核原值，不经 int() 折算（绑定十轮·矩阵 21a）")
        out.append(r)
    return out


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
        # 绑定四轮：数值非整数键拒绝截断（int(-0.5)==0 会把越界键变成
        # 合法 rep）；字符串整数键的归一保持不变；绑定五轮：截断检查不
        # 限于内置 float——Fraction(-1,2)、Decimal("-0.5") 一类非内置
        # 浮点同样拒绝；bool 键拒绝
        if isinstance(k, bool):
            raise ValueError(
                f"write_shard：布尔 rep 键 {k!r} 拒绝（绑定五轮）")
        if not isinstance(k, str) and ik != k:
            raise ValueError(
                f"write_shard：非整数 rep 键 {k!r}——int 归一会截断成别的"
                " rep，拒绝（绑定四/五轮）")
        if ik in norm:
            # A1（绑定二轮）：归一碰撞在赋值前拒绝——[0, "0", …] 不得静默合并
            raise ValueError(f"write_shard：rep 键归一碰撞（{k!r} 与既有整数键 "
                             f"{ik} 重复）")
        norm[ik] = v
    records = norm
    # 逐行（绑定三轮）：资源键在字符串化**前**查归一碰撞——{2, "2"} 两条
    # 资源不得在字典推导中静默覆盖
    seen_rk: dict = {}
    for rk in (resources or {}):
        sk = str(rk)
        if sk in seen_rk:
            raise ValueError(
                f"write_shard：资源键归一碰撞（{rk!r} 与既有键 "
                f"{seen_rk[sk]!r} 同为 {sk!r}）——两条资源不得静默合并")
        seen_rk[sk] = rk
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
                        # 字符串化后再算自哈希 + schema 标记区分新旧分片；
                        # 绑定十轮（矩阵 21a）：写端同样**转换前核原值**——
                        # failed_reps 逐项严格整数，float -0.75 一类不再经
                        # int() 截断成别的 rep 落盘
                        "failed_reps": sorted(_sealed_failed_strict(
                            failed_reps)),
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
                manifest: dict | None = None,
                run_id: str | None = None,
                signature_sha256: str | None = None) -> dict:
    """续算前核对（审核①绑定二轮 B；绑定三轮·链2 收紧；**绑定四轮升为
    运行级续算**）：续算以 **原 manifest 的落盘读回值**为准——同身份可
    续；方案/Holm 哈希、续算协议（原生 build_manifest 产物直接可用；
    **顶层登记恒核、嵌套 `protocol` 并存须一致——绑定十四次·阻断 B3**）、
    运行身份（**commit vs run_identity、run_id、signature_v2_sha256**）
    不符、已登记分片丢失、分片摘要与登记不符、出现未登记分片、完成键
    集合与登记不符、rep 指纹缺项或值不符、登记片不属该角色的合法阶段
    （绑定七轮·矩阵 45）、登记项非 JSON 对象或完成键非**原值整数**列表、
    已声明的条件和阶段与片头矛盾（**绑定十四次·阻断 B1**——完成键按原值
    核、归属核回片头，两个恢复入口共用）——均识别为漂移并拒绝（另立运行身份）。**磁盘枚举与 manifest 登记项不再按 scenario_id+stage
    过滤**——续 S-3/stage1 也看得见同运行目录里 S-6/stage2 的丢片/新片/
    停止片（跨条件、跨阶段），完整运行目录核完才谈得上无漂移；逐 rep
    重算已完成 rep 的 `rep_fingerprints`；跨片重复完成键（同条件同阶段
    内）MergeError；封存的终止原因存在即 RuntimeError——续算不能越过
    它；返回值仍按请求的 (条件, 阶段) 给已完成与缺失（只补原键缺项）。"""
    protocol = protocol or default_protocol()
    if manifest is not None:
        # 链2/绑定四轮：对账以原 manifest 的落盘读回值为准（运行级）
        for field, current in (
                ("plan_sha256",
                 t234stats.git_blob_sha256(PLAN_REL_PATH.as_posix())),
                ("holm_source_sha256", t234stats.holm_source_sha256())):
            if manifest.get(field) != current:
                raise ProtocolMismatchError(
                    f"manifest 的 {field} 与当前不一致（另立运行身份）")
        if manifest.get("commit") != run_identity():
            raise ProtocolMismatchError(
                f"manifest 的 commit {manifest.get('commit')!r} 与当前运行"
                "身份不一致（另立运行身份）")
        if run_id is not None and manifest.get("run_id") != str(run_id):
            raise ProtocolMismatchError(
                f"manifest 的 run_id {manifest.get('run_id')!r} 与当前"
                f"{str(run_id)!r} 不一致（另立运行身份）")
        if signature_sha256 is not None and \
                manifest.get("signature_v2_sha256") != str(signature_sha256):
            raise ProtocolMismatchError(
                "manifest 的签件 v2 SHA-256 与当前不一致（另立运行身份）")
        # **绑定十四次（阻断 B3）**：顶层登记恒核、嵌套 protocol 并存须一致
        # （`check_manifest_protocol`——父版只要有字典型 protocol 就优先用
        # 它、顶层五字段一字不核，正确的嵌套协议遮蔽缺失或错误的顶层驱动
        # 登记）
        check_manifest_protocol(manifest, protocol)
        # 绑定四轮：登记项与磁盘枚举都按**完整运行目录**核（不按
        # 条件+阶段过滤——跨条件、跨阶段的丢片/新片不可见即非无漂移）。
        # **绑定十三次（阻断1）**：shards 容器规则改走两入口共用的
        # `manifest_shards_container`——缺键可缺省；键在则必须为 JSON
        # 对象（显式 null、数组、空假值不再被 `or {}` 吞掉）
        registered = manifest_shards_container(manifest)
        disk_all = sorted(Path(out_dir).glob("shard-*.json")) \
            if Path(out_dir).is_dir() else []
        disk_names = {p.name for p in disk_all}
        lost = sorted(set(registered) - disk_names)
        if lost:
            raise ProtocolMismatchError(
                f"原 manifest 已登记分片丢失：{lost[:5]}…（另立运行身份）")
        extra = sorted(disk_names - set(registered))
        if extra:
            raise ProtocolMismatchError(
                f"磁盘出现原 manifest 未登记的分片：{extra[:5]}…"
                "（另立运行身份）")
        for name, info in registered.items():
            # **绑定十四次（阻断 B1）**：登记项格式与完成键先按**原值**核
            # （受控拒，`manifest_registered_keys`——不经 int() 折算），再读片
            # 对账；两个恢复入口共用本函数，不另写一套
            reg_keys = manifest_registered_keys(info, name)
            payload = load_shard(Path(out_dir) / name)
            meta_reg = payload["meta"]
            # 绑定七轮（矩阵 45）：对**全部登记片**核角色的合法阶段——
            # 固定单段角色（正端/A-2/无追加负端）登记第二段即拒，不得因
            # "摘要、指纹自洽"躲过
            sc_r = meta_reg.get("scenario")
            st_r = meta_reg.get("stage")
            if sc_r not in gen.SCENARIOS or st_r not in \
                    {s for s in (1, 2) if rep_range(sc_r, s)}:
                raise ProtocolMismatchError(
                    f"登记分片 {name}：条件 {sc_r!r} 不允许 stage{st_r!r}"
                    "（固定单段/无追加路径——角色阶段合法性核，绑定七轮）")
            # **绑定十四次（阻断 B1）**：已声明的条件和阶段核回片头
            # （`manifest_registration_owner`）——原清单自述的归属不得与
            # 片头矛盾（父版只取片头核角色阶段合法性，从不核回登记）
            manifest_registration_owner(info, name, sc_r, st_r)
            if payload.get("sha256") != info.get("sha256"):
                raise ProtocolMismatchError(
                    f"分片 {name} 摘要与原 manifest 登记不一致"
                    "（另立运行身份）")
            if reg_keys != sorted(int(k) for k in payload["records"]):
                raise ProtocolMismatchError(
                    f"分片 {name} 完成键集合与原 manifest 登记不一致")
        disk_paths = disk_all
    else:
        disk_paths = shard_paths if shard_paths is not None \
            else list_shards(out_dir, scenario_id, stage)
    completed: set[int] = set()
    seen: dict[tuple[str, int, int], str] = {}
    sealed_stops: list = []
    for path in disk_paths:
        payload = load_shard(path)
        meta = payload["meta"]
        got = meta.get("protocol")
        if got != protocol:
            raise ProtocolMismatchError(
                f"分片协议与当前不一致（另立运行身份）：{path}")
        key_sc = meta.get("scenario")
        key_st = meta.get("stage")
        # B（绑定二轮）：逐 rep 重算指纹；链2：指纹缺项不得跳过
        fps = meta.get("rep_fingerprints") or {}
        for rep_str, rec in payload["records"].items():
            if rep_str not in fps:
                raise ShardHashError(f"rep {rep_str} 指纹缺项：{path}")
            if hashlib.sha256(
                    _canonical_bytes(rec)).hexdigest() != fps[rep_str]:
                raise ShardHashError(f"rep {rep_str} 指纹不符：{path}")
        stops = meta.get("stop_records") or []
        if stops:
            # 绑定七轮：携带条件/阶段上下文（恢复阻断消息必须确指哪张片）
            sealed_stops.extend((key_sc, key_st, s) for s in stops)
        # 绑定四轮：完成键按 (条件, 阶段, rep) 分组查重——跨条件同号合法、
        # 同条件同阶段重复仍 MergeError
        for rep_str in payload["records"]:
            triple = (key_sc, key_st, int(rep_str))
            if triple in seen:
                raise MergeError(
                    f"rep {rep_str} 在多个分片中重复：{seen[triple]} 与 "
                    f"{path}")
            seen[triple] = str(path)
            if key_sc == scenario_id and key_st == stage:
                completed.add(int(rep_str))
    if sealed_stops:
        # B（绑定二轮）：续算不能越过封存的终止原因（另立运行身份）；
        # 绑定七轮：阻断消息确指条件/阶段/rep（证据 E2 断言所需）
        head = "；".join(f"{sc}/stage{st}：{rec}"
                         for sc, st, rec in sealed_stops[:3])
        raise RuntimeError(
            f"存在封存的终止原因 {head}…（共 {len(sealed_stops)} 条）"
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
        # 逐行（绑定三轮）：单 rep 输出序列化用 allow_nan=False——含非有限
        # 值的输出立即在此失败（原实现在片末严格 JSON 才发现，过晚）
        blob = json.dumps(out, ensure_ascii=False,
                          allow_nan=False).encode("utf-8")
    except InvalidStop as exc:
        # 第4项(b)（审核①四轮）：§5.4 封存类停止不从通用 except 吞掉——
        # 清理 tracing 后向上抛，由 fill_missing 封存已完成并立即停止
        wall = time.perf_counter() - t0
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        # 链3（绑定三轮）：停止 rep 的实测资源挂到异常上（墙钟/峰值/输出
        # 字节）——原实现只有 status/reason，实测峰值被丢弃
        exc.resources = {"wall_seconds": round(wall, 3),
                         "peak_tracemalloc_bytes": peak,
                         "output_bytes": 0, "status": "sealed_stop"}
        raise
    except SealedStop as exc:
        # 逐行（绑定三轮）：下层直接抛出的**基类** SealedStop 不得落入通用
        # except 记成普通 failed 继续——原地清理后向上抛
        wall = time.perf_counter() - t0
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        # 绑定四轮：无自带资源的基类路径也挂回实测资源；绑定五轮：已带
        # **非空但不完整**资源（如只有 status）时仍回填缺失三项——不得因
        # 非空而跳过（读端四字段核的上游保障）
        measured = {"wall_seconds": round(wall, 3),
                    "peak_tracemalloc_bytes": peak,
                    "output_bytes": 0, "status": "sealed_stop"}
        for f, v in measured.items():
            exc.resources.setdefault(f, v)
        exc.resources["status"] = "sealed_stop"
        raise
    except t234stats.HolmSourceError as exc:
        # 逐行（绑定三轮）：Holm 路径读受控 Git blob 失败（专用异常）→
        # 封存类停止，不记普通 failed
        wall = time.perf_counter() - t0
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        raise SealedStop("holm_source_unreadable", rep=rep,
                         detail=repr(exc)[:300],
                         resources={"wall_seconds": round(wall, 3),
                                    "peak_tracemalloc_bytes": peak,
                                    "output_bytes": 0,
                                    "status": "sealed_stop"}) from exc
    except KeyError as exc:
        # B（绑定二轮）：未知条件的查表失败 → 封存类停止（不落入普通 failed）
        wall = time.perf_counter() - t0
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        # 绑定四轮：实测资源挂回异常
        raise SealedStop("unknown_condition", rep=rep,
                         detail=repr(exc)[:300],
                         resources={"wall_seconds": round(wall, 3),
                                    "peak_tracemalloc_bytes": peak,
                                    "output_bytes": 0,
                                    "status": "sealed_stop"}) from exc
    except ValueError as exc:
        # B（绑定二轮）：确定性核算异常（Holm 非有限 p、容斥失衡、非有限
        # 月和、阈值越界、输出含非有限值等）→ 封存类停止，不记普通 failed
        wall = time.perf_counter() - t0
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        # 绑定四轮：实测资源挂回异常
        raise SealedStop("deterministic_error", rep=rep,
                         detail=repr(exc)[:300],
                         resources={"wall_seconds": round(wall, 3),
                                    "peak_tracemalloc_bytes": peak,
                                    "output_bytes": 0,
                                    "status": "sealed_stop"}) from exc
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
    return out, {"wall_seconds": round(wall, 3),
                 "peak_tracemalloc_bytes": peak,
                 "output_bytes": len(blob), "status": "ok"}


def _write_stop_credential(out_dir: Path, scenario_id: str, stage: int,
                           stop_records: list,
                           resources: dict | None) -> Path:
    """持久停止凭据片（绑定四轮）：预检类 SealedStop（越界等）在开跑前
    也落盘 stop_records + 四字段资源（无成功键）——不止内存异常；独占
    创建，撞名走 -fill- 序号。"""
    resources = {str(k): dict(v) for k, v in (resources or {}).items()}
    reps = [int(s["rep"]) for s in stop_records if s.get("rep") is not None]
    reps += [int(k) for k in resources]
    lo = min(reps) if reps else 0
    hi = max(reps) + 1 if reps else 1
    payload = _build_shard_payload(scenario_id, stage, lo, hi, {},
                                   resources, [])
    payload["meta"]["stop_records"] = list(stop_records)
    payload.pop("sha256", None)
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


PRECHECK_CREDENTIALS_FILE = "precheck-credentials.jsonl"


def _log_precheck_credential(out_dir: Path, scenario_id: str, stage: int,
                             reason: str, rep, detail: str) -> None:
    """预检类停止的**持久凭据**（绑定五轮）：未知条件/未知阶段/非整数/
    重复键在写分片凭据不可行或语义不符时，以运行级追加日志留痕
    （precheck-credentials.jsonl，一行一条、含 UTC 时刻）——"仍须改"行
    要求的预检留痕；`precheck_credentials` 读取。"""
    line = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "scenario": scenario_id, "stage": stage, "reason": reason,
            "rep": None if rep is None else int(rep), "detail": detail[:300]}
    with open(Path(out_dir) / PRECHECK_CREDENTIALS_FILE, "a",
              encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")


def precheck_credentials(out_dir: Path | None) -> list:
    """读取预检持久凭据（绑定五轮）：按文件序返回全部留痕行。"""
    path = Path(out_dir or "") / PRECHECK_CREDENTIALS_FILE
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def _as_int_exact(value, what: str) -> int:
    """严格整数（绑定六轮·矩阵 29）：外层/内层 rep、假设 ID 直接取
    `int` 会放过有损转换（内层 rep=0.5、hypothesis_id=1.9 曾通过身份
    比较）——非内置 int（含 bool）一律拒绝。"""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(
            f"{what} 须为整数（有损转换拒绝，绑定六轮）：{value!r}")
    return value


def consume_run_level_credentials(out_dir: Path | None) -> None:
    """消费**运行级停止凭据**（绑定六轮·矩阵 40）：恢复入口（首次恢复与
    有 manifest 的恢复 alike）在首个新 rep 前必须读取
    precheck-credentials.jsonl——已有 unknown_condition 等凭据时，同一
    运行身份不得再开始新 rep（须另立运行身份）。"""
    lines = precheck_credentials(out_dir)
    if lines:
        raise RuntimeError(
            f"运行级停止凭据未消费（{len(lines)} 条，最新 "
            f"{lines[-1]['reason']} @ {lines[-1]['scenario']}"
            f"/stage{lines[-1]['stage']}）——同一运行身份不得再开始新 rep，"
            "须另立运行身份")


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
        # 绑定五轮：预检留痕（未知条件无法写分片凭据——注册表无此条件，
        # 以运行级 jsonl 留痕）
        _log_precheck_credential(out_dir, scenario_id, stage,
                                 "unknown_condition", None,
                                 f"未知条件：{scenario_id!r}")
        raise SealedStop("unknown_condition",
                         detail=f"未知条件：{scenario_id!r}")
    if stage not in (1, 2):
        _log_precheck_credential(out_dir, scenario_id, stage,
                                 "unknown_stage", None, f"stage={stage!r}")
        raise SealedStop("unknown_stage", detail=f"stage={stage!r}")
    seen: set = set()
    for r in missing:
        # 绑定六轮（矩阵 40）：先判型、留原因、再抛——None/非数字字符串/
        # 无穷值曾在留痕前于 int(r) 处崩出 TypeError/OverflowError
        try:
            rk = int(r)
        except (TypeError, ValueError, OverflowError) as exc:
            _log_precheck_credential(out_dir, scenario_id, stage,
                                     "non_integer_key", None,
                                     f"不可转整数的 rep 键 {r!r}")
            raise ValueError(
                f"fill_missing：非整数 rep 键 {r!r}——int 归一会截断成别的"
                " rep，拒绝") from exc
        # 逐行（绑定三轮）：非整数输入拒绝——int(-0.5)==0 会把越界键变成
        # 合法 rep（静默改键）
        if isinstance(r, bool) or not isinstance(r, int) or rk != r:
            _log_precheck_credential(out_dir, scenario_id, stage,
                                     "non_integer_key", None,
                                     f"非整数 rep 键 {r!r}")
            raise ValueError(f"fill_missing：非整数 rep 键 {r!r}——int 归一"
                             "会截断成别的 rep，拒绝")
        if rk in seen:
            _log_precheck_credential(out_dir, scenario_id, stage,
                                     "duplicate_key", rk,
                                     f"重复的 rep 键 {rk}")
            raise ValueError(f"fill_missing：重复的 rep 键 {rk}（先判重）")
        seen.add(rk)
    missing = sorted(seen)
    expected_keys = set(rep_range(scenario_id, stage))
    # 绑定四轮：越界预检的 SealedStop 也写**持久停止凭据片**（stop_records
    # + 四字段资源落盘，无成功键）——不止内存异常
    out_of_range = [r for r in missing if r not in expected_keys]
    if out_of_range:
        if expected_keys:
            rng = f"阶段范围 {min(expected_keys)}–{max(expected_keys)}"
        else:
            # F9（评审②八轮）：空阶段范围（如 S-3/S-4 无第二段）不得在
            # min()/max() 上崩成裸 ValueError——写明该条件没有第二段
            rng = "该条件没有第二段（阶段范围为空，appendable=False）"
        exc = SealedStop("rep_out_of_range", rep=out_of_range[0],
                         detail=f"越界键 {out_of_range[:10]}…（{rng}）")
        exc.resources = {"wall_seconds": 0.0,
                         "peak_tracemalloc_bytes": 0,
                         "output_bytes": 0, "status": "sealed_stop",
                         "reason": exc.reason}
        _write_stop_credential(
            out_dir, scenario_id, stage,
            [{"rep": exc.rep, "reason": exc.reason, "detail": exc.detail}],
            {str(exc.rep): dict(exc.resources)})
        raise exc
    # 逐行（绑定三轮）：跨调用查重——该次调用前已在磁盘完成/封存停止的键
    # 不得重跑（重跑完成键会产生重复片、到阶段核账才发现；停止凭据不可越过）
    prior_completed: set = set()
    prior_stops: set = set()
    for path in list_shards(out_dir, scenario_id, stage):
        payload = load_shard(path)
        if payload["meta"].get("protocol") != default_protocol():
            raise ProtocolMismatchError(
                f"分片协议与当前不一致（另立运行身份）：{path}")
        prior_completed.update(int(r) for r in payload["records"])
        for s in payload["meta"].get("stop_records") or []:
            prior_stops.add(int(s["rep"]))
        for k, v in (payload["meta"].get("resources") or {}).items():
            if isinstance(v, dict) and v.get("status") == "sealed_stop":
                prior_stops.add(int(k))
    dup_done = sorted(seen & prior_completed)
    if dup_done:
        raise ValueError(
            f"fill_missing：键 {dup_done[:10]} 已在磁盘完成——只补原键缺项，"
            "不得重跑（跨调用查重，绑定三轮）")
    if prior_stops:
        # 绑定四轮：停止是该条件/阶段的**运行级终态**——磁盘上有任何已封存
        # 停止键（不限于本次请求键的交集）即不得开跑新 rep（键 7 已停止、
        # 另一次仅请求 [8] 同样阻断）
        raise RuntimeError(
            f"该条件/阶段已有封存的停止凭据（键 {sorted(prior_stops)[:5]}…）"
            "——续算不能越过它，须另立运行身份")
    if stage == 2:
        st1 = stage_inventory(out_dir, scenario_id, 1)
        if st1["missing"]:
            raise ValueError(f"阶段一未完成（缺 {st1['n_missing']} 个 rep）——"
                             "不得进入 stage2")
        merged = merge_shards(list_shards(out_dir, scenario_id, 1),
                              expected_reps=list(range(spec.n_stage1)))
        keys = sorted(merged)
        ordered = [merged[k] for k in keys]
        # 链1（绑定三轮）：外层包须经受控接口转换——门函数直接读嵌套包会把
        # 全部 rep 读成结构不可检（n_testable=0、stage1_decision="na"）
        flat = gate_inputs_from_records(ordered, keys=keys)
        report = t234gates.false_positive_report(
            flat, m_min=spec.m_min, rep_keys=keys)
        # 链1：显式核 extend（原 `stage != 2` 判定对 NA verdict 同样放行面窄、
        # 且不表达升级依据）
        if report.get("stage1_decision") != "extend":
            raise ValueError(
                f"阶段一首段判定 stage1_decision="
                f"{report.get('stage1_decision')!r}"
                f"（verdict={report.get('verdict')!r}）——未触发追加，"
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
        sealed["done"] = True  # 链3：内层已封存则外层不再重复 seal
        return _write_payload(target, payload)

    sealed = {"done": False}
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
        # 链3（绑定三轮）：内层已封存（含停止记录与完整资源）即不再重复
        # seal——原控制流会写出第二片（两片都有成功键、第二片无停止记录）
        if not sealed["done"]:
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


def delivered_conditions(out_dir: Path | None) -> dict:
    """实际交付的条件集合（绑定三轮·逐行；**绑定四轮改按内容判定**）：读
    每片的 meta（scenario/stage）与哈希有效性——任一匹配**文件名**即算
    交付的原缺陷消除（改名冒充/损坏片不算交付）；manifest.conditions 的
    计划清单也不能证明交付齐全。"""
    out: dict = {}
    if out_dir is None or not Path(out_dir).is_dir():
        return out
    for path in sorted(Path(out_dir).glob("shard-*.json")):
        try:
            payload = load_shard(path)
        except Exception:
            continue  # 损坏/篡改片不算交付（严格核账由 stage/shard_inventory 拒）
        meta = payload.get("meta") or {}
        sid = meta.get("scenario")
        st = meta.get("stage")
        # 绑定五轮：空片、纯停止片不算条件出现——须有非空 records
        if sid in gen.SCENARIOS and st in (1, 2) and payload.get("records"):
            stages = out.setdefault(sid, [])
            if st not in stages:
                stages.append(st)
    return {k: sorted(v) for k, v in out.items()}


def check_delivery(out_dir: Path | None,
                   expected_conditions: list | None = None) -> dict:
    """全批交付核（绑定三轮·逐行）：实际交付 vs 计划集合——缺条件如实
    列出（"缺"代表未交付，不代表通过）；expected 缺省为全注册表 73 条。"""
    delivered = delivered_conditions(out_dir)
    expected = list(expected_conditions) if expected_conditions is not None \
        else list(gen.SCENARIOS)
    missing = sorted(set(expected) - set(delivered))
    return {"delivered": delivered,
            "missing_conditions": missing,
            "n_expected": len(expected),
            "complete": not missing}


RESOURCE_FIELDS = ("wall_seconds", "peak_tracemalloc_bytes",
                   "output_bytes", "status")


def _schema_check_shard(name: str, meta: dict, resources: dict,
                        keys: list, sealed_failed: list) -> list:
    """resources_schema=1 的读端核（绑定三轮加索引核；**绑定四轮加四项
    字段核并供 stage_inventory 独立复用**）：每条资源四项齐全（墙钟/
    峰值/输出字节/status）、sealed_stop 资源键 == stop_records、资源键
    集合 == 成功 ∪ 失败 ∪ 停止三类尝试。返回该片的停止键列表。"""
    stops_meta = meta.get("stop_records") or []
    stop_keys_meta = sorted({int(s["rep"]) for s in stops_meta})
    if resources:
        # 绑定五轮：成功/失败索引一致性入共享助手——stage_inventory 单独
        # 使用同样拒绝"成功键的资源写成 failed"一类矛盾（此前仅
        # shard_inventory 拒）
        failed_status = sorted(int(k) for k, v in resources.items()
                               if isinstance(v, dict)
                               and v.get("status") == "failed")
        ok_status = sorted(int(k) for k, v in resources.items()
                           if isinstance(v, dict)
                           and v.get("status") == "ok")
        if failed_status != sealed_failed:
            raise ValueError(
                f"分片 {name}：resources 的失败索引 {failed_status} 与封存 "
                f"failed_reps {sealed_failed} 不一致")
        if ok_status != keys:
            raise ValueError(
                f"分片 {name}：resources 的成功索引 {ok_status} 与 "
                f"records 键 {keys} 不一致")
    if meta.get("resources_schema") == 1:
        for rk, rv in resources.items():
            if not isinstance(rv, dict):
                raise ValueError(
                    f"分片 {name}：资源 {rk!r} 不是对象——schema=1 资源"
                    "记录须含四项")
            for f in RESOURCE_FIELDS:
                if f not in rv:
                    raise ValueError(
                        f"分片 {name}：资源 {rk!r} 缺字段 {f!r}"
                        "——schema=1 四项（墙钟/峰值/输出字节/status）"
                        "须齐全（绑定四轮）")
        stop_res = sorted(int(k) for k, v in resources.items()
                          if isinstance(v, dict)
                          and v.get("status") == "sealed_stop")
        if stop_res != stop_keys_meta:
            raise ValueError(
                f"分片 {name}：sealed_stop 资源键 {stop_res} 与 "
                f"stop_records {stop_keys_meta} 不一致——schema=1 三类"
                "尝试须互相核齐")
        attempts = sorted(set(keys) | set(sealed_failed)
                          | set(stop_keys_meta))
        res_keys = sorted(int(k) for k in resources)
        if res_keys != attempts:
            raise ValueError(
                f"分片 {name}：resources_schema=1 的资源记录键 {res_keys}"
                f" 与尝试键（成功 {keys} ∪ 失败 {sealed_failed} ∪ 停止 "
                f"{stop_keys_meta}）不一致——新分片必须逐尝试留资源记录")
    return stop_keys_meta


def _strict_attempt_indices(name: str, payload: dict) -> None:
    """分片 meta 数值尝试索引的**转换前原值核**（绑定十轮·矩阵 21a）：父版
    `failed_reps=[-0.75]`、sealed_stop 资源键 `" 0"` 一类经 `int()` 截断/
    别名归一成 rep 0 后与严格整数账本比对通过，阶段清单报
    `failed_attempts=[0]`/`stopped_keys=[0]`——伪造出从未发生过的尝试。
    修后：records 键与资源键须为**规范整数字符串**（`str(int(s)) == s`，
    空格/加号/前导零别名拒）、`failed_reps` 逐项与 `stop_records` 的 rep
    须为**严格整数**（布尔/浮点/字符串拒）——任何非原值整数在 int() 折算
    **之前**即拒。正式写端（`_build_shard_payload`/fill_missing）只产出
    规范形态，合法分片不受影响。"""
    meta = payload["meta"]
    for k_str in payload["records"]:
        try:
            ik = int(k_str)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"分片 {name}：记录键 {k_str!r} 不是整数 rep——数值键转换"
                "前核原值（绑定十轮·矩阵 21a）") from exc
        if str(ik) != k_str:
            raise ValueError(
                f"分片 {name}：记录键 {k_str!r} 不是规范整数字符串"
                f"（应为 {str(ik)!r}）——别名键经 int() 会折算成别的 rep"
                "（绑定十轮·矩阵 21a）")
    for r in meta.get("failed_reps") or []:
        if isinstance(r, bool) or not isinstance(r, int):
            raise ValueError(
                f"分片 {name}：封存失败索引 {r!r} 不是严格整数——数值数组"
                "转换前核原值，不经 int() 折算（绑定十轮·矩阵 21a）")
    for s in meta.get("stop_records") or []:
        rep = s.get("rep") if isinstance(s, dict) else None
        if rep is not None and (isinstance(rep, bool)
                                or not isinstance(rep, int)):
            raise ValueError(
                f"分片 {name}：停止记录 rep {rep!r} 不是严格整数——数值"
                "数组转换前核原值，不经 int() 折算（绑定十轮·矩阵 21a）")
    for rk in (meta.get("resources") or {}):
        try:
            ik = int(rk)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"分片 {name}：资源键 {rk!r} 不是整数 rep——数值键转换前"
                "核原值（绑定十轮·矩阵 21a）") from exc
        if str(ik) != rk:
            raise ValueError(
                f"分片 {name}：资源键 {rk!r} 不是规范整数字符串"
                f"（应为 {str(ik)!r}）——别名键经 int() 会折算成别的 rep"
                "（绑定十轮·矩阵 21a）")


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
                # 绑定十轮（矩阵 21a）：数值尝试索引转换前核原值
                _strict_attempt_indices(path.name, payload)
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
                # 逐行（绑定三轮）：resources_schema=1 的**读端**核——新分片
                # 必须按 schema 核齐成功/失败/停止三类尝试的资源记录
                # （原实现 schema 只写不读、`if resources:` 使空资源表跳过
                # 索引核对）；绑定四轮：四项字段核抽到共享助手
                stop_keys_meta = _schema_check_shard(
                    path.name, meta, resources, keys, sealed_failed)
                inv[path.name] = {
                    "sha256": payload["sha256"],
                    "hash_object": meta.get("sha256_object", ""),
                    "scenario": scenario_id, "stage": stage,
                    "keys": keys,
                    "failed_reps_sealed": sealed_failed,
                    "stopped_keys": stop_keys_meta,
                    "resources": resources,
                    "failure_convention": meta.get(
                        "failure_convention", FAILURE_CONVENTION),
                }
    return inv


def stage_inventory(out_dir: Path | None, scenario_id: str, stage: int,
                    paths: list | None = None) -> dict:
    """阶段聚合（审核①四轮第 3 项）：回答"**阶段还缺哪些键**"——
    missing = 阶段预期键 − 所有有效分片完成键的并集；`failed_attempts` =
    各片封存失败索引的并集（"哪次尝试失败"）。完整阶段的 missing 为空。
    **绑定七轮（矩阵 44）**：① `paths` 显式给定时逐片核这批路径（改写
    扫描按片头分组后的已枚举路径不得丢弃、不得按文件名前缀重新枚举——
    错名片逃不过身份/资源/停止记录核验）；② 逐 rep **重算指纹**
    （整片自哈希正确而 rep_fingerprints 缺项或值错即拒）。"""
    if out_dir is None or not Path(out_dir).is_dir():
        return {"expected_n": len(rep_range(scenario_id, stage)),
                "completed_keys": [], "missing": rep_range(scenario_id, stage),
                "n_missing": len(rep_range(scenario_id, stage)),
                "failed_attempts": [], "stopped_keys": [], "shards": {}}
    expected = rep_range(scenario_id, stage)
    expected_set = set(expected)
    spec = gen.SCENARIOS[scenario_id]
    current_protocol = default_protocol()
    completed_union: set = set()
    failed_attempts: set = set()
    stopped_union: set = set()
    shards = {}
    schema_inputs: list = []
    shard_paths = paths if paths is not None \
        else list_shards(out_dir, scenario_id, stage)
    for path in shard_paths:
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
        # 绑定十轮（矩阵 21a）：数值尝试索引转换前核原值——failed_reps/
        # stop_records rep 严格整数、records 键与资源键规范整数字符串
        _strict_attempt_indices(path.name, payload)
        # 绑定七轮（矩阵 44）：逐 rep **重算指纹**——`_verify_fingerprints`
        # 的那套核验在改写扫描里不得缺席
        fps = meta.get("rep_fingerprints") or {}
        for rep_str, rec in payload["records"].items():
            if rep_str not in fps:
                raise ShardHashError(f"rep {rep_str} 指纹缺项：{path}")
            if hashlib.sha256(
                    _canonical_bytes(rec)).hexdigest() != fps[rep_str]:
                raise ShardHashError(f"rep {rep_str} 指纹不符：{path}")
        keys = sorted(int(r) for r in payload["records"])
        dup = completed_union & set(keys)
        if dup:
            raise MergeError(f"跨分片重复完成键：{sorted(dup)[:10]}…")
        # 逐行（绑定三轮）：记录身份核——键、记录内 rep、片头声明区间
        # 三方一致才可入并集（原缺陷：内部 rep=0 的记录可写在任何键下、
        # 键可越出片头区间而不被发现）
        rep_lo = int(meta.get("rep_lo", 0))
        rep_hi = int(meta.get("rep_hi", 0))
        for k_str, rec in payload["records"].items():
            k = int(k_str)
            if not isinstance(rec, dict) or \
                    "scenario" not in rec or "rep" not in rec:
                raise ValueError(
                    f"分片 {path.name}：记录 {k} 缺 scenario/rep 身份字段"
                    "——无法核记录身份（绑定三轮）")
            if rec["scenario"] != scenario_id or                     _as_int_exact(rec["rep"],
                                  f"键 {k} 的记录 rep") != k:
                raise ValueError(
                    f"分片 {path.name}：记录身份不符——键 {k} 的记录声明 "
                    f"scenario={rec['scenario']!r} rep={rec['rep']!r}")
            if not rep_lo <= k < rep_hi:
                raise ValueError(
                    f"分片 {path.name}：键 {k} 越出片头声明区间 "
                    f"[{rep_lo},{rep_hi})")
            # 绑定四轮：**内层假设记录身份**——内层每条的 scenario/rep 须
            # 与外层键一致（rep 0 内层记录复制到多个外层键即拒）；绑定五轮
            # 严格化：内层 scenario/rep **缺失**不得跳过比较、内层
            # records=[] 或无假设 ID 不得跳过全集检查、重复 ID 不得被
            # set 抹掉（长度与集合双重核）
            inner = rec.get("records") if isinstance(rec, dict) else None
            if not isinstance(inner, list) or not inner:
                raise ValueError(
                    f"分片 {path.name}：键 {k} 的内层假设记录为空——"
                    "内层 records 须恰含注册表 H 条（绑定五轮）")
            hids: list = []
            for ir in inner:
                if not isinstance(ir, dict):
                    raise ValueError(
                        f"分片 {path.name}：键 {k} 的内层假设记录不是对象")
                if "scenario" not in ir or "rep" not in ir:
                    raise ValueError(
                        f"分片 {path.name}：键 {k} 的内层假设记录缺 "
                        "scenario/rep 身份字段——缺失不得跳过比较（绑定五轮）")
                if ir["scenario"] != scenario_id:
                    raise ValueError(
                        f"分片 {path.name}：键 {k} 的内层假设记录声明 "
                        f"scenario={ir['scenario']!r} 与片内条件不符")
                if _as_int_exact(ir["rep"],
                                 f"键 {k} 的内层假设记录 rep") != k:
                    raise ValueError(
                        f"分片 {path.name}：键 {k} 的内层假设记录 rep="
                        f"{ir['rep']!r} 与外层键不符（复制/错位即拒）")
                if ir.get("hypothesis_id") is None:
                    raise ValueError(
                        f"分片 {path.name}：键 {k} 的内层假设记录缺 "
                        "hypothesis_id——无假设 ID 不得跳过全集检查（绑定五轮）")
                hids.append(_as_int_exact(ir["hypothesis_id"],
                                          f"键 {k} 的内层假设 ID"))
            if len(hids) != spec.h or \
                    sorted(hids) != list(range(1, spec.h + 1)):
                raise ValueError(
                    f"分片 {path.name}：键 {k} 的内层假设 ID 全集 "
                    f"{sorted(hids)} 与注册表 H={spec.h} 不符（重复 ID 不被"
                    " set 抹掉，绑定五轮）")
        # 逐行（绑定三轮）：停止键（stop_records 与资源里的 sealed_stop）
        # 也属尝试键——计入越界核并单列 stopped_keys（原缺陷：首段完成
        # 0–499、另有停止键 500 时仍报 missing=[] 假装完整）
        stops = meta.get("stop_records") or []
        stop_keys = {int(s["rep"]) for s in stops}
        stop_res_keys = {int(k) for k, v in
                         (meta.get("resources") or {}).items()
                         if isinstance(v, dict)
                         and v.get("status") == "sealed_stop"}
        all_stops = stop_keys | stop_res_keys
        stopped_union.update(all_stops)
        sealed_failed = set(int(r) for r in meta.get("failed_reps", []))
        # 绑定四轮：失败键、停止键也核**片头声明区间**（片头 [0,5) 写停止
        # 键 9 即拒——此前只核阶段范围）
        out_of_header = sorted((sealed_failed | all_stops)
                               - set(range(rep_lo, rep_hi)))
        if out_of_header:
            raise ValueError(
                f"分片 {path.name}：失败/停止键 {out_of_header[:10]} 越界"
                f"——越出片头声明区间 [{rep_lo},{rep_hi})")
        # 全部尝试键（完成键 + 封存失败索引 + 停止键）核阶段范围
        attempt = set(keys) | sealed_failed | all_stops
        out_of_range = sorted(attempt - expected_set)
        if out_of_range:
            raise ValueError(f"分片 {path.name}：尝试键越界 "
                             f"{out_of_range[:10]}…")
        completed_union.update(keys)
        failed_attempts.update(sealed_failed)
        shards[path.name] = {"keys": keys,
                             "failed_reps_sealed": sorted(sealed_failed),
                             "stopped_keys": sorted(all_stops)}
        schema_inputs.append((path.name, meta,
                              meta.get("resources", {}), keys,
                              sorted(sealed_failed)))
    # 绑定四轮：stage_inventory 独立使用也执行 schema 核（四项字段/三类
    # 尝试核齐）——放在循环后，跨片重复键核仍先于 schema 核
    for name, meta, resources, keys, sealed_failed in schema_inputs:
        _schema_check_shard(name, meta, resources, keys, sealed_failed)
    missing = sorted(set(expected) - completed_union)
    extra = sorted(completed_union - set(expected))
    if extra:
        raise MergeError(f"阶段 {scenario_id} stage{stage} 出现预期之外的键："
                         f"{extra[:10]}…")
    return {"expected_n": len(expected),
            "completed_keys": sorted(completed_union),
            "missing": missing, "n_missing": len(missing),
            "failed_attempts": sorted(failed_attempts),
            "stopped_keys": sorted(stopped_union),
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
        "hash_semantics": "git_blob_raw_bytes：方案/Holm/实现哈希（含驱动 "
                          "run_fixed.py，绑定十三次·写端 ii）均为 "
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
    # 绑定五轮：原子写（临时文件 + 替换）——写入中断不得覆写/损失原检查点
    path = Path(out_dir) / "manifest.json"
    tmp = Path(out_dir) / f"manifest.json.tmp-{os.getpid()}"
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                              indent=1), encoding="utf-8")
    os.replace(tmp, path)
    return path


def _no_duplicate_object_members(pairs):
    """object_pairs_hook：原 manifest 的 JSON 对象在任何层级出现重复成员即
    受控拒绝（绑定十三次·阻断1）——普通 `json.loads` 让同一片名的首项在
    容器检查前消失，两个恢复入口都通过时，一份含冲突登记的原清单仍能拿
    到发布凭据；本钩子不保留末值。"""
    seen: dict = {}
    for k, v in pairs:
        if k in seen:
            raise ManifestFormatError(
                f"manifest JSON 对象出现重复成员 {k!r}——解析层拒绝，不保留"
                "末值（绑定十三次·阻断1：同一名目的冲突登记不得静默消失；"
                "任何层级都拒）")
        seen[k] = v
    return seen


def read_manifest(path: Path) -> dict:
    """读原 manifest（绑定十三次·阻断1）：解析时**拒绝任何层级的重复对象
    成员**（`_no_duplicate_object_members`）；两个恢复入口（`resume_plan`
    与驱动的正式恢复）共用本读取，非法清单在读层即拒。"""
    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=_no_duplicate_object_members)


_SHARDS_ABSENT = object()


def manifest_shards_container(manifest: dict) -> dict:
    """原清单 `shards` 容器的**共用规则**（绑定十三次·阻断1；两个恢复入口
    —— `resume_plan` 与驱动的正式恢复 —— 不得各写一套）：**缺键**按既有
    约定视同空对象（`build_manifest` 恒写该键；缺键另有未登记外来片时
    依旧被对账拒绝）；**键在**则值必须是 JSON 对象——显式 `null`、数组、
    布尔、数字、字符串一律受控拒绝（父版正式入口的 `is None` 把缺键与
    显式 `null` 合并、`resume_plan` 的 `or {}` 吞掉空数组等假值，同一原
    清单两个 API 一过一拒）。以哨兵区分「真缺键」与「显式 null」，不转
    换、不保留末值。"""
    raw = manifest.get("shards", _SHARDS_ABSENT)
    if raw is _SHARDS_ABSENT:
        return {}
    if not isinstance(raw, dict):
        raise ProtocolMismatchError(
            f"manifest 的 shards 容器非法：{type(raw).__name__}"
            "（manifest 格式要求 JSON 对象；缺键可缺省、键在则必须为对象"
            "——显式 null 与缺键不得合并、数组与空假值一律拒绝，绑定十三"
            "次·阻断1）。拒绝恢复：不复制登记、不做任何追加、不留下发布"
            "凭据")
    return raw


def manifest_registered_keys(entry, name: str) -> list:
    """原清单**单个分片登记项**的完成键**原值核**（绑定十四次·阻断 B1；两个
    恢复入口共用——正式入口的候选清单 `ext` 同样交 `resume_plan` 对账，不另
    写一套）：登记项须为 JSON 对象；`keys` **缺键视同空列表**（原生写端
    `shard_inventory` 恒写该键——只有零成功键的片与之相等，有成功键的片缺键
    即集合不符，既有口径不变）；键在则值必须是**原值整数**列表——每个元素
    `int` 且不是 `bool`：`0.75`、`0.0`、`false`/`true`、字符串、对象/数组、
    `null`，以及整个值不是列表（对象被当作键序列、字符串 `"0"` 被逐字符
    迭代、`null`/数字不可迭代）一律受控拒绝（ProtocolMismatchError），
    **不经 `int()` 折算**。父版对原值逐项 `int(k)`：把 `0.75` 与 `false`
    都认成整数 `0`、把对象当作键序列——三者与字符串形态均取得 release；
    对列表/对象元素抛裸 `TypeError`、对非对象登记项抛裸 `AttributeError`。
    返回排序后的整数键列表。"""
    if not isinstance(entry, dict):
        raise ProtocolMismatchError(
            f"原 manifest 的分片登记项 {name} 须为 JSON 对象，得到 "
            f"{type(entry).__name__}（绑定十四次·阻断 B1：登记信息不得丢失"
            "或矛盾）。拒绝恢复：不复制登记、不做任何追加、不留下发布凭据")
    raw = entry.get("keys", [])
    if not isinstance(raw, list):
        raise ProtocolMismatchError(
            f"分片 {name} 的登记完成键须为整数键列表，得到 "
            f"{type(raw).__name__}（绑定十四次·阻断 B1：完成键按原值核，"
            "对象/字符串不得当作键序列）。拒绝恢复：不复制登记、不做任何"
            "追加、不留下发布凭据")
    for k in raw:
        if isinstance(k, bool) or not isinstance(k, int):
            raise ProtocolMismatchError(
                f"分片 {name} 的登记完成键含非整数键 {k!r}（绑定十四次·阻断 "
                "B1：完成键按原值核——0.75、布尔、字符串、对象/数组、null "
                "一律不经 int() 折算，受控拒绝）。拒绝恢复：不复制登记、"
                "不做任何追加、不留下发布凭据")
    return sorted(raw)


def manifest_registration_owner(entry: dict, name: str, scenario,
                                stage) -> None:
    """原清单登记项**已声明的条件和阶段核回片头**（绑定十四次·阻断 B1；
    两个恢复入口共用）：`scenario`/`stage` 两键**缺键即未声明**——不作比对
    （原生写端 `shard_inventory` 恒写两键；只写 `sha256`/`keys` 的登记对象
    仍是合法对象，不因未声明而误拒）；声明了则类型须与片头同构（条件
    `str`、阶段 `int` 且非 `bool`）且与片头相等——`1.0`/`true`/`"1"` 与 `1`
    的 Python 相等不算一致。父版只取片头条件和阶段核角色阶段合法性，从不
    核回原登记已写明的归属：把该片在原清单中的归属改成 `S-6 / stage 2`
    （片头仍 `S-3 / stage 1`），两个恢复入口照常接受并补发布——清单的自述
    与片头矛盾却取得发布凭据。"""
    declared_sc = entry.get("scenario")
    declared_st = entry.get("stage")
    if "scenario" not in entry and "stage" not in entry:
        return
    ok = ("scenario" not in entry
          or (isinstance(declared_sc, str) and declared_sc == scenario))
    if ok and "stage" in entry:
        ok = (not isinstance(declared_st, bool)
              and isinstance(declared_st, int) and declared_st == stage)
    if not ok:
        shown_sc = "未声明" if "scenario" not in entry else repr(declared_sc)
        shown_st = "未声明" if "stage" not in entry else f"stage{declared_st!r}"
        raise ProtocolMismatchError(
            f"分片 {name} 的登记归属（{shown_sc}/{shown_st}）与片头"
            f"（{scenario!r}/stage{stage!r}）不一致——原清单已声明的条件"
            "和阶段须核回片头（绑定十四次·阻断 B1：矛盾归属不得取得发布"
            "凭据）。拒绝恢复：不复制登记、不做任何追加、不留下发布凭据")


_PROTOCOL_FIELDS = ("seed_base", "version", "rng", "software_versions",
                    "code_hashes")
_NESTED_PROTOCOL_ABSENT = object()


def check_manifest_protocol(manifest: dict, protocol: dict) -> None:
    """原清单续算协议的两处表示核（绑定十四次·阻断 B3；两个恢复入口共用
    ——正式入口的候选清单 `ext` 同交 `resume_plan`）：
    ① **顶层登记恒核**——`seed_base`/`version`/`rng`/`software_versions`/
    `code_hashes` 五个顶层字段须与当前协议逐字段相等。原生 `build_manifest`
    只写这一种表示；锚工具 `extract_identity_hashes` 只读顶层
    `code_hashes['run_fixed.py']`——正式运行身份必须具有可供留锚核验的
    **顶层登记**（登记值须是 blob 口径的驱动哈希，CRLF 实体哈希即错）。
    ② 键 `protocol` 存在时（另一种表示）须为 JSON 对象且与当前协议相等
    ——两种协议表示并存时须一致；非对象不作「未声明」。
    父版只要有字典型 `protocol` 就优先用它、顶层五字段一字不核：顶层缺
    `run_fixed.py` 键、缺整张 `code_hashes` 表、顶层填 CRLF 实体哈希，各加
    一份正确的七键 `protocol` 即被两个恢复入口接受并补发布（锚工具对同一
    份清单实际拒绝）；顶层诚实而嵌套为 `null`/数组时被静默忽略。旧六键
    材料（清单或分片的 `code_hashes` 无驱动键）数据可读性不受影响
    （`read_manifest`/`load_shard`/`merge_shards` 不经本函数），续算依既有
    规则受控拒。"""
    top = {k: manifest.get(k) for k in _PROTOCOL_FIELDS}
    if top != protocol:
        raise ProtocolMismatchError(
            "manifest 的续算协议与当前不一致（顶层登记须与当前协议逐字段"
            "一致——含 code_hashes['run_fixed.py'] 驱动登记；另立运行身份）")
    nested = manifest.get("protocol", _NESTED_PROTOCOL_ABSENT)
    if nested is not _NESTED_PROTOCOL_ABSENT and (
            not isinstance(nested, dict) or nested != protocol):
        raise ProtocolMismatchError(
            "manifest 的嵌套 protocol 与顶层登记的续算协议不一致（两种协议"
            "表示并存时须一致、非对象不作未声明；另立运行身份）")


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
