"""B2 物理开发视图：冻结与运行前核对（T241；评审员点 3——"规范化清单 SHA 与 bar 指纹
一同冻结，运行前核对"）。

freeze.json 装这些指纹（全部可用 verify_freeze 独立重算）：

- 视图内容 sha256（parquet 字节指纹，冻结时重算并与 view meta 互核）；
- 缺口清单 sha256（gaps_list_sha256——与 round1.trial_identity 同一个值）与
  缺口工件的内容 sha256；
- 日历工件 sha256、逐折表工件 sha256；
- 来源身份（view meta 原样，不含 login/server）、两个截止常量；
- 工具模块的 git blob 哈希（git hash-object：不要求已提交）；
- 生成时刻（datetime.now(timezone.utc)）。

verify_freeze(freeze_path) 逐项重算，任何不符抛 FreezeError；runner.run_round1
把它转成 ProtocolError（在读行情、占位之前调用）。
"""
from __future__ import annotations

import json
import os
import subprocess

from mt5quant.research.iterate.data import EXPECTED_CUTOFF
from mt5quant.research.iterate.devview import (
    SCHEMA_VERSION,
    VIEW_END,
    VIEW_START,
    bars_path,
    meta_path,
    read_json,
    sha256_hex,
    sha256_json,
    utc_now_iso,
)
from mt5quant.research.iterate.devview_folds import ENGINE_WARMUP_BARS
from mt5quant.research.iterate.round1 import TEST_MONTHS, TRAIN_MONTHS

ARTIFACTS = {"calendar": "calendar/{symbol}-{tf}.json", "gaps": "gaps/known_gaps.json",
             "folds": "folds/coverage.json"}
ARTIFACT_OPTIONAL = {"reconciliation": "gaps/reconciliation-attachment.json"}


class FreezeError(RuntimeError):
    """冻结核对失败（视图/清单/逐折表的指纹与冻结值不符，或工件缺失）。"""


def module_blob_hashes(repo_root, relpaths) -> dict:
    """工具模块的 git blob 哈希（git hash-object 对工作树文件内容取哈希——
    新文件未提交也能算；提交后与 ls-tree 的 blob 一致）。"""
    out = {}
    for rel in relpaths:
        p = os.path.join(str(repo_root), rel)
        r = subprocess.run(["git", "-C", str(repo_root), "hash-object", "--", p],
                           capture_output=True, text=True, check=False)
        if r.returncode != 0:
            raise FreezeError(f"git hash-object {rel} 失败：{r.stderr.strip()}")
        out[rel] = r.stdout.strip()
    return out


def _artifact_payload(view_dir: str, key: str, symbol: str, timeframe: str,
                      *, optional: bool = False):
    rel = (ARTIFACT_OPTIONAL if key in ARTIFACT_OPTIONAL else ARTIFACTS)[key].format(
        symbol=symbol, tf=timeframe.upper())
    path = os.path.join(view_dir, rel)
    if not os.path.exists(path):
        if optional:
            return rel, None
        raise FreezeError(f"冻结缺工件：{rel} 不存在——先跑对应子命令再 freeze")
    return rel, read_json(path)


def make_freeze(view_dir, symbol: str = "XAUUSD", timeframe: str = "H1", *,
                repo_root, tool_relpaths, generated_at: str | None = None,
                allow_unsigned_draft: bool = False) -> dict:
    """装 freeze.json 的载荷（写文件由 CLI 做）。正式冻结（未给 allow_unsigned_draft）
    要求日历 provenance.manual_confirmed 非空（A-7：签认件经 grid 注入；防止重新 grid
    生成空签认表后直接正式冻结）。"""
    view_dir = str(view_dir)
    meta = read_json(meta_path(view_dir, symbol, timeframe))
    parquet_sha = sha256_hex(open(bars_path(view_dir, symbol, timeframe), "rb").read())
    if parquet_sha != meta.get("content_sha256"):
        raise FreezeError("视图 parquet 字节指纹与 view meta.content_sha256 不符——先重新 build")
    cal_rel, cal = _artifact_payload(view_dir, "calendar", symbol, timeframe)
    gaps_rel, gaps_art = _artifact_payload(view_dir, "gaps", symbol, timeframe)
    folds_rel, folds_art = _artifact_payload(view_dir, "folds", symbol, timeframe)
    rec_rel, rec_art = _artifact_payload(view_dir, "reconciliation", symbol, timeframe,
                                         optional=True)   # A-4：独立复核对账附件（存在即冻结）
    manual = cal.get("provenance", {}).get("manual_confirmed", [])
    if not allow_unsigned_draft and not manual:
        raise FreezeError("日历 provenance.manual_confirmed 为空——正式冻结必须先以 "
                          "--calendar-signing 重跑 grid 并注入签认件；未签认的草稿冻结请显式 "
                          "给 --allow-unsigned-draft")
    from mt5quant.research.iterate.devview import gaps_list_sha256
    pairs = [(g["start"], g["end"]) for g in gaps_art.get("gaps", [])]
    return {"schema": SCHEMA_VERSION, "symbol": symbol, "timeframe": timeframe.upper(),
            "view": {"content_sha256": parquet_sha, "rows": int(meta["rows"]),
                     "first_time": meta["first_time"], "last_time": meta["last_closed_time"],
                     # A-0 显式声明（effective_h1_start/transition_start 由 grid 回填，缺失为 null）
                     "physical_window": meta.get("physical_window"),
                     "physical_first_bar": meta.get("physical_first_bar"),
                     "effective_h1_start": meta.get("effective_h1_start"),
                     "transition_start": meta.get("transition_start")},
            "artifacts": {"calendar": cal_rel, "gaps": gaps_rel, "folds": folds_rel,
                          **({"reconciliation": rec_rel} if rec_art is not None else {})},
            "gaps": {"sha256": gaps_list_sha256(pairs), "count": len(pairs),
                     "artifact_sha256": sha256_json(gaps_art)},
            "calendar": {"sha256": sha256_json(cal),
                         "manual_confirmed_count": len(manual),
                         "signing_payload_sha256": cal.get("provenance", {}).get(
                             "calendar_signing", {}).get("payload_sha256"),
                         "unsigned_draft": bool(allow_unsigned_draft)},
            "folds": {"sha256": sha256_json(folds_art),
                      "n_folds": int(folds_art.get("summary", {}).get("n_folds_effective", 0)),
                      "oos_years_calendar": folds_art.get("summary", {}).get("oos_years_calendar")},
            **({"reconciliation": {"sha256": sha256_json(rec_art)}}
               if rec_art is not None else {}),
            "source_identity": {**meta.get("source_identity", {}),
                                # 源 meta.json 的字节指纹（钉住 updated_at/exported_at 等元数据整体）
                                "meta_sha256": meta.get("source_meta_sha256")},
            "constants": {"view_start": VIEW_START.isoformat(), "view_end": VIEW_END.isoformat(),
                          "expected_cutoff": EXPECTED_CUTOFF.isoformat(),
                          "train_months": TRAIN_MONTHS, "test_months": TEST_MONTHS,
                          "engine_warmup_bars": ENGINE_WARMUP_BARS},
            "tool": {"modules": module_blob_hashes(repo_root, tool_relpaths)},
            "freeze_utc": generated_at or utc_now_iso()}


def verify_freeze(freeze_path, view_dir=None) -> dict:
    """运行前核对（runner 在读行情、占位之前调用）。view_dir = **实际要读的视图目录**
    （--data-root）：冻结件必须位于该目录内（防"验 A 目录、运行 B 目录"），且逐项
    重算该目录的 parquet 字节 SHA、meta 的 known_gaps 端点 SHA 与各工件哈希并比对，
    任何不符 → FreezeError（runner 转成 ProtocolError）。返回冻结载荷。"""
    freeze_path = str(freeze_path)
    if not os.path.exists(freeze_path):
        raise FreezeError(f"freeze.json 不存在：{freeze_path}")
    freeze_dir = os.path.dirname(os.path.abspath(freeze_path))
    if view_dir is not None and os.path.abspath(str(view_dir)) != freeze_dir:
        raise FreezeError(f"冻结件不在实际要读的视图目录内（冻结 {freeze_dir} ≠ data-root "
                          f"{os.path.abspath(str(view_dir))}）——拒绝（冻结与运行必须同一视图目录）")
    with open(freeze_path, encoding="utf-8") as f:
        fz = json.load(f)
    view_dir = freeze_dir
    symbol, tf = fz["symbol"], fz["timeframe"]
    parquet_sha = sha256_hex(open(bars_path(view_dir, symbol, tf), "rb").read())
    if parquet_sha != fz["view"]["content_sha256"]:
        raise FreezeError(f"视图内容 sha256 不符（冻结 {fz['view']['content_sha256'][:16]}… ≠ 现算 "
                          f"{parquet_sha[:16]}…）——视图在冻结后被改动，拒绝")
    meta = read_json(meta_path(view_dir, symbol, tf))
    if fz.get("source_identity", {}).get("meta_sha256") != meta.get("source_meta_sha256"):
        raise FreezeError(f"源 meta 字节 sha256 不符（冻结 "
                          f"{str(fz.get('source_identity', {}).get('meta_sha256'))[:16]}… ≠ view meta "
                          f"{str(meta.get('source_meta_sha256'))[:16]}…）——视图元数据在冻结后被改动，拒绝")
    for key in ("physical_window", "physical_first_bar", "effective_h1_start", "transition_start"):
        if fz.get("view", {}).get(key) != meta.get(key):        # A-0 声明回核
            raise FreezeError(f"A-0 声明 {key} 与视图 meta 不符（冻结 "
                              f"{str(fz.get('view', {}).get(key))[:40]} ≠ meta "
                              f"{str(meta.get(key))[:40]}）——视图元数据在冻结后被改动，拒绝")
    from mt5data.quality import read_known_gaps
    try:
        meta_gap_pairs = read_known_gaps(view_dir, symbol, tf)
    except ValueError as e:
        raise FreezeError(f"视图 meta 的 known_gaps 条目非法（{e}）——拒绝") from e
    from mt5quant.research.iterate.devview import gaps_list_sha256
    if gaps_list_sha256(meta_gap_pairs) != fz["gaps"]["sha256"]:
        raise FreezeError("视图 meta 的缺口端点与冻结清单不符（known_gaps 端点 SHA ≠ 冻结值）"
                          "——meta 缺口清单在冻结后被改动，拒绝")
    for key, spec in (("gaps", fz.get("gaps", {}).get("artifact_sha256")),
                      ("calendar", fz.get("calendar", {}).get("sha256")),
                      ("folds", fz.get("folds", {}).get("sha256"))):
        rel, payload = _artifact_payload(view_dir, key, symbol, tf)
        actual = sha256_json(payload)
        if actual != spec:
            raise FreezeError(f"{key} 工件 sha256 不符（{rel}）：冻结 {str(spec)[:16]}… ≠ 现算 "
                              f"{actual[:16]}…——冻结后被改动，拒绝")
    rec_rel, rec_art = _artifact_payload(view_dir, "reconciliation", symbol, tf, optional=True)
    rec_spec = fz.get("reconciliation", {}).get("sha256")
    if rec_art is not None and rec_spec != sha256_json(rec_art):
        raise FreezeError(f"reconciliation 附件 sha256 不符（{rec_rel}）——冻结后被改动或缺失，拒绝")
    if rec_art is None and fz.get("reconciliation") is not None:
        raise FreezeError("reconciliation 附件在冻结后缺失——拒绝")
    gaps_rel, gaps_art = _artifact_payload(view_dir, "gaps", symbol, tf)
    pairs = [(g["start"], g["end"]) for g in gaps_art.get("gaps", [])]
    if gaps_list_sha256(pairs) != fz["gaps"]["sha256"]:
        raise FreezeError(f"规范化缺口清单 sha256 不符（{gaps_rel}）——清单与冻结值不一致，拒绝")
    cal = _artifact_payload(view_dir, "calendar", symbol, tf)[1]
    cal_spec = fz.get("calendar", {})
    if (len(cal.get("provenance", {}).get("manual_confirmed", []))
            != cal_spec.get("manual_confirmed_count")
            or cal.get("provenance", {}).get("calendar_signing", {}).get("payload_sha256")
            != cal_spec.get("signing_payload_sha256")):
        raise FreezeError("日历签认状态与冻结值不符（manual_confirmed/calendar_signing）——拒绝")
    return fz
