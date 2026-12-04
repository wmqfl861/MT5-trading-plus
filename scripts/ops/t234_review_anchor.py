"""T234 跨批外部锚与 §5.2 资源表工具（codex 第十二次绑定裁决附加条款
(c)(d) 的运行方工具）。

规格来源：docs/reviews/2026-12-02-t234-audit1-bind12-codex-ruling.md
「四条口径的裁决原文」(c) 跨批外部锚、(d) §5.2 机时替换。三个子命令：

- ``write``——每批成功交付后、下一批启动前，由运行方对运行目录留一份
  外部锚（UTF-8、规范 JSON、键排序）与当批 ``manifest.json`` /
  ``d2-rows.jsonl`` 的逐字节快照；同一批重复留证另起序号、保留原锚；
  一律独占新建（已存在即拒，绝不覆盖）。
- ``check``——下一批启动前，对上一锚核旧链前缀（检查点行数不减少、前缀
  逐行 prev 链接完好、第 N 行规范 JSON SHA-256 等于锚记尾行哈希）与 D2
  前缀（``d2-rows.jsonl`` 前 ``d2_bytes`` 字节 SHA-256 不变）；两项都成立
  退出码 0，否则 2 并点名不成立项；当前 manifest 与锚内快照的差异字段只
  作信息打印、不参与判定；只读、零写入。
- ``resource-table``——从运行目录或三批锚的并集出资源表：每情景
  ``rep=0`` 所在**每张**含该尝试的已核发布片的行（情景、角色、原键、
  来源片名及摘要、wall_seconds、实际 m_nz（族按假设列出）、
  peak_tracemalloc_bytes、output_bytes、尝试状态；裁决十三 (d) 补修：
  首败片与原键恢复成功片两份来源都进资源行，多次尝试的行另标
  ``attempt_index``），缺行显式列出（不得填造）；按裁决 (d) 给工期估算
  （首段 = 各情景完整 rep 实测秒 × 各自首段 rep 数之和，每个情景的完整
  rep 恰计一次——只取其唯一 attempt_status=ok 的行，首败片不进估算；
  最坏再加可追加负条件各 500 次；固定开销、核账与落盘另列、不填造）；
  输出规范 JSON 字节并打印其 SHA-256。

硬性边界：只读运行目录；只在锚根目录（缺省
``%LOCALAPPDATA%\\T234\\review-anchors``，缺 LOCALAPPDATA 即拒绝、不退
临时目录）之下独占新建文件；不 import ``scripts/research/t234/`` 的任何
模块——只按写端格式读 JSON（写端格式从 ``run_fixed.py`` 与 ``runner.py``
只读了解）；不联网、不连终端、不 import MetaTrader5；运行目录一个字节
不写。

与写端格式对齐的两个规范字节口径（只读规格，独立实现）：

- 检查点/锚「规范 JSON」＝键排序、紧凑分隔、ensure_ascii=False、UTF-8
  （写端 ``_canonical_line`` 口径）；检查点行 prev = 前一行规范字节的
  SHA-256，首行 prev="genesis"。
- 分片自哈希＝去顶层 ``sha256`` 字段后的规范字节（键排序、紧凑分隔、
  ensure_ascii=True、禁非有限值——写端 ``_canonical_bytes`` 口径）的
  SHA-256。

已核发布片库存按检查点的认领/发布关系取（不信文件名）：每条 release 行
须有前驱同名、同摘要且字段合法的 attest 行（孤立 release 拒），条件/阶段
归属取自该 attest 行；取资源行前逐张发布片核自哈希、登记摘要与片头
一致——核不上即拒。

已知写端口径缺口（如实报告、不自行放宽）：裁决要求锚记「完整尾行规范
JSON 的 SHA-256」并核「与落盘尾行字节一致」，本工具照此实现；而现行写端
追加检查点行用的是 ``json.dumps(..., sort_keys=True)`` 缺省分隔符（非紧
凑），落盘字节不是规范 JSON——正式运行启用前写端须改为规范字节落盘，
否则 ``write`` 会在「尾行不是规范 JSON」处受控拒绝。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

TOOL_NAME = "t234_review_anchor"
ANCHOR_SCHEMA = 1
DRIVER_REGISTRATION_KEY = "run_fixed.py"
DRIVER_REL_POSIX = "scripts/research/t234/run_fixed.py"
RUN_COMMIT_PAT = re.compile(r"[0-9a-f]{40}")
RUN_COMMIT_INPUT_PAT = re.compile(r"[0-9a-fA-F]{40}")
RUN_ID_PAT = re.compile(r"[A-Za-z0-9._\-]+")
ANCHOR_NAME_PAT = re.compile(r"^anchor-batch(\d+)-(\d+)\.json$")
EXTRA_REPS_PER_APPENDABLE_NEG = 500  # 裁决 (d)：最坏工期再加各 500 次


class ToolError(RuntimeError):
    """受控拒绝（CLI 打印 REJECT 并以退出码 2 结束）。"""


# ------------------------------------------------------------- 基础与口径


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_line_bytes(obj) -> bytes:
    """检查点/锚的规范 JSON 字节（键排序、紧凑分隔、非 ASCII 原样）。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def canonical_ascii_bytes(obj) -> bytes:
    """分片自哈希的规范字节（ASCII 转义、紧凑、禁非有限值）。"""
    return json.dumps(obj, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _no_duplicate_keys(pairs):
    seen: dict = {}
    for k, v in pairs:
        if k in seen:
            raise ToolError(f"JSON 对象出现重复键 {k!r}——解析层拒绝")
        seen[k] = v
    return seen


def load_json_bytes(data: bytes, what: str):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ToolError(f"{what} 不是合法 UTF-8：{exc}") from exc
    try:
        return json.loads(text, object_pairs_hook=_no_duplicate_keys)
    except ToolError:
        raise
    except json.JSONDecodeError as exc:
        raise ToolError(f"{what} 不是合法 JSON：{exc}") from exc


def nonempty_lines(data: bytes) -> list:
    """非空行（有效行）的原始字节；去行尾 \\r，行内空白原样保留。"""
    out: list = []
    for part in data.split(b"\n"):
        if part.endswith(b"\r"):
            part = part[:-1]
        if part.strip():
            out.append(part)
    return out


def read_file_bytes(path: Path, what: str) -> bytes:
    if not path.is_file():
        raise ToolError(f"{what}缺失：{path}")
    return path.read_bytes()


def default_anchor_root() -> Path:
    """缺省锚根：``%LOCALAPPDATA%\\T234\\review-anchors``（固定运行指令
    口径：缺 LOCALAPPDATA 即拒绝，不退临时目录）。"""
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise ToolError("缺 %LOCALAPPDATA%——锚根目录无法定位"
                        "（固定运行指令口径：不退临时目录）")
    return Path(base) / "T234" / "review-anchors"


def parse_run_dir_name(name: str) -> tuple:
    """运行目录名 ``<完整提交 40 位十六进制>-<run_id>`` → (commit, run_id)。"""
    if len(name) < 42 or name[40] != "-":
        raise ToolError(
            f"运行目录名不符合 <commit>-<run_id>（commit 须 40 位十六进制）："
            f"{name!r}")
    commit, run_id = name[:40], name[41:]
    if not RUN_COMMIT_PAT.fullmatch(commit):
        raise ToolError(f"运行目录名的提交段不是 40 位十六进制：{name!r}")
    validate_run_id(run_id)
    return commit, run_id


def validate_run_id(run_id: str) -> str:
    """与写端 ``validate_run_id`` 同一口径（只读规格）：非空、≤64、不得为
    . / .. 或含路径分隔符、只允许 A-Za-z0-9._-。"""
    if not isinstance(run_id, str) or not run_id:
        raise ToolError("run_id 不得为空")
    if len(run_id) > 64:
        raise ToolError(f"run_id 过长（{len(run_id)} > 64）")
    if run_id in (".", "..") or "/" in run_id or "\\" in run_id:
        raise ToolError(f"run_id 不得为 . / .. 或含路径分隔符：{run_id!r}")
    if not RUN_ID_PAT.fullmatch(run_id):
        raise ToolError(f"run_id 含非法字符（只允许 A-Za-z0-9._-）：{run_id!r}")
    return run_id


def validate_run_commit(run_commit: str) -> str:
    if not isinstance(run_commit, str) or \
            not RUN_COMMIT_INPUT_PAT.fullmatch(run_commit):
        raise ToolError(
            f"--run-commit 不是 40 位十六进制：{str(run_commit)[:64]!r}")
    return run_commit


# ------------------------------------------------------- 检查点链与已核库存


def parse_checkpoint_lines(lines: list) -> list:
    out = []
    for i, raw in enumerate(lines, start=1):
        out.append(load_json_bytes(raw, f"检查点第 {i} 行"))
    return out


def verify_chain_prefix(lines: list, n: int) -> list:
    """核检查点前缀（前 n 个有效行）：逐行 JSON、prev 链接（首行
    "genesis"，其后 = 前一行规范字节 SHA-256）。返回已解析的前 n 行。"""
    parsed = []
    prev_expected = "genesis"
    for i in range(n):
        obj = load_json_bytes(lines[i], f"检查点第 {i + 1} 行")
        got = obj.get("prev")
        if got != prev_expected:
            raise ToolError(
                f"检查点第 {i + 1} 行 prev 链接断裂：期望 {prev_expected[:16]}…，"
                f"得到 {str(got)[:16]}…")
        parsed.append(obj)
        prev_expected = sha256_hex(canonical_line_bytes(obj))
    return parsed


def registered_release_inventory(parsed_lines: list) -> list:
    """已核发布片库存（按检查点链序）：每条 release 行须有前驱同名、同
    摘要且字段合法的 attest 行（孤立 release 拒；绑定十轮·矩阵 57-1/G4c
    同一口径，只读规格）。返回 [{shard, sha256, scenario, stage}, …]。"""
    attested: dict = {}
    inventory: list = []
    seen: set = set()
    for idx, ln in enumerate(parsed_lines, start=1):
        kind = ln.get("kind")
        if kind == "attest":
            name = ln.get("shard")
            sha = ln.get("sha256")
            sc, st = ln.get("scenario"), ln.get("stage")
            if not isinstance(name, str) or not name or \
                    not isinstance(sha, str) or not sha:
                raise ToolError(f"检查点第 {idx} 行认领字段非法：shard={name!r}")
            if not isinstance(sc, str) or not sc or \
                    isinstance(st, bool) or not isinstance(st, int):
                raise ToolError(
                    f"检查点第 {idx} 行认领字段非法：scenario={sc!r} "
                    f"stage={st!r}（认领行须登记条件与阶段，错登记不给归属）")
            attested[name] = (sha, sc, st)
            continue
        if kind == "release":
            name = ln.get("shard")
            sha = ln.get("sha256")
            if not isinstance(name, str) or not name or \
                    not isinstance(sha, str) or not sha:
                raise ToolError(f"检查点第 {idx} 行发布字段非法：shard={name!r}")
            claim = attested.get(name)
            if claim is None or claim[0] != sha:
                raise ToolError(
                    f"孤立 release：{name} 无前驱同名、同摘要的 attest 认领行"
                    "——已核库存只认有认领依据的发布行")
            if name in seen:
                # 重复发布行：同摘要幂等；摘要不符即拒（写端同一口径——
                # 检查点发布行重复且摘要不符不得静默取首值）
                first = next(e for e in inventory if e["shard"] == name)
                if first["sha256"] != sha:
                    raise ToolError(
                        f"检查点发布行重复且摘要不符：{name}（首记 "
                        f"{first['sha256'][:16]}…，本行 {sha[:16]}…）")
                continue
            seen.add(name)
            inventory.append({"shard": name, "sha256": sha,
                              "scenario": claim[1], "stage": claim[2]})
            continue
        if kind != "intent":
            raise ToolError(f"检查点第 {idx} 行 kind 非法：{kind!r}")
    return inventory


def _shard_attempt_keys(payload: dict) -> set:
    """一张分片的完整尝试键（成功 ∪ 封存失败 ∪ 停止；写端同口径，只读
    规格）：records 键与资源键须为规范整数字符串，failed_reps 逐项与
    stop_records 的 rep 须为严格整数。"""
    meta = payload.get("meta") or {}
    attempts: set = set()
    for k in payload.get("records") or {}:
        try:
            ik = int(k)
        except (TypeError, ValueError) as exc:
            raise ToolError(f"分片记录键 {k!r} 不是整数 rep") from exc
        if str(ik) != k:
            raise ToolError(f"分片记录键 {k!r} 不是规范整数字符串")
        attempts.add(ik)
    for r in meta.get("failed_reps") or []:
        if isinstance(r, bool) or not isinstance(r, int):
            raise ToolError(f"分片封存失败索引 {r!r} 不是严格整数")
        attempts.add(r)
    for s in meta.get("stop_records") or []:
        rep = s.get("rep") if isinstance(s, dict) else None
        if rep is None:
            continue
        if isinstance(rep, bool) or not isinstance(rep, int):
            raise ToolError(f"分片停止记录 rep {rep!r} 不是严格整数")
        attempts.add(rep)
    for rk in (meta.get("resources") or {}):
        try:
            ik = int(rk)
        except (TypeError, ValueError) as exc:
            raise ToolError(f"分片资源键 {rk!r} 不是整数 rep") from exc
        if str(ik) != rk:
            raise ToolError(f"分片资源键 {rk!r} 不是规范整数字符串")
        attempts.add(ik)
    return attempts


def load_verified_shard(run_dir: Path, name: str, registered_sha: str,
                        scenario, stage) -> dict:
    """读一张已核发布片并核：在盘、JSON、自哈希一致、与登记摘要一致、
    片头条件/阶段与登记一致。返回片 payload。"""
    if "/" in name or "\\" in name or name in (".", ".."):
        raise ToolError(f"登记片名含路径分隔符：{name!r}")
    path = run_dir / name
    payload = load_json_bytes(read_file_bytes(path, f"已核发布片 {name}"),
                              f"已核发布片 {name}")
    claimed = payload.get("sha256")
    body = dict(payload)
    body.pop("sha256", None)
    actual = sha256_hex(canonical_ascii_bytes(body))
    if claimed != actual:
        raise ToolError(f"已核发布片 {name} 自哈希不符：片内 "
                        f"{str(claimed)[:16]}… vs 实算 {actual[:16]}…")
    if claimed != registered_sha:
        raise ToolError(f"已核发布片 {name} 与登记摘要不符：登记 "
                        f"{registered_sha[:16]}… vs 片内 {claimed[:16]}…")
    meta = payload.get("meta") or {}
    if meta.get("scenario") != scenario or \
            isinstance(meta.get("stage"), bool) or \
            meta.get("stage") != stage:
        raise ToolError(
            f"已核发布片 {name} 片头条件/阶段（{meta.get('scenario')!r}/"
            f"stage{meta.get('stage')!r}）与登记（{scenario!r}/"
            f"stage{stage!r}）不一致")
    _shard_attempt_keys(payload)  # 数值索引转换前核原值（严格整数）
    return payload


# ----------------------------------------------------------------- 资源行


ROW_FIELDS_DOC = ("每行：scenario/role/original_key/source_shard/"
                  "source_sha256/wall_seconds/peak_tracemalloc_bytes/"
                  "output_bytes/m_nz_by_hypothesis/attempt_status/"
                  "attempt_detail（同一情景 rep=0 有多次已发布尝试时每行"
                  "另加 attempt_index：0 起的链序尝试序）")


def _rep0_attempt(payload: dict) -> tuple:
    """片内 rep=0 的尝试信息：(尝试状态, 资源记录或 None)。按成功记录、
    资源记录、failed_reps、stop_records 判（不信片名与区间）。"""
    meta = payload.get("meta") or {}
    resources = meta.get("resources") or {}
    res0 = resources.get("0")
    if "0" in (payload.get("records") or {}):
        status = res0.get("status") if isinstance(res0, dict) else None
        return (status if isinstance(status, str) else "ok"), res0
    if isinstance(res0, dict):
        status = res0.get("status")
        if isinstance(status, str):
            return status, res0
    failed = meta.get("failed_reps") or []
    if any((r if isinstance(r, int) and not isinstance(r, bool)
            else None) == 0 for r in failed):
        return "failed", None
    for s in meta.get("stop_records") or []:
        if isinstance(s, dict) and s.get("rep") == 0:
            return "sealed_stop", None
    return None, None


def _row_from_shard(sid: str, entry: dict, payload: dict,
                    manifest: dict) -> dict:
    """从一张已核发布片取该情景 ``rep=0`` 的资源行（裁决 (d)）；该片不含
    ``rep=0`` 尝试时返回 None。同一情景多次尝试时每张片各取一行，尝试序
    由调用方按检查点链序编号（``attempt_index``）。"""
    conditions = manifest.get("conditions") or {}
    cond = conditions.get(sid)
    if not isinstance(cond, dict):
        raise ToolError(
            f"情景 {sid} 不在 manifest 的 conditions 注册表——已核发布片"
            "指向未注册条件，拒")
    role = cond.get("role")
    records = payload.get("records") or {}
    res0_status, res0 = _rep0_attempt(payload)
    if res0_status is None:
        return None  # 该片不含 rep=0 尝试
    mnz: dict = {}
    rep_out = (records.get("0") or {}) if "0" in records else {}
    for rec in rep_out.get("records") or []:
        if isinstance(rec, dict) and "m_nz" in rec:
            # 键一律用片内 hypothesis_id 原值（字符串化），族按假设列出
            mnz[str(rec.get("hypothesis_id"))] = rec.get("m_nz")
    if not role:
        for rec in rep_out.get("records") or []:
            if isinstance(rec, dict) and rec.get("role"):
                role = rec.get("role")
                break
    detail = None
    if isinstance(res0, dict):
        detail = res0.get("error") if res0.get("error") is not None \
            else res0.get("reason")
    return {
        "scenario": sid,
        "role": role,
        "original_key": 0,
        "source_shard": entry["shard"],
        "source_sha256": entry["sha256"],
        "wall_seconds": (res0 or {}).get("wall_seconds"),
        "peak_tracemalloc_bytes": (res0 or {}).get("peak_tracemalloc_bytes"),
        "output_bytes": (res0 or {}).get("output_bytes"),
        "m_nz_by_hypothesis": mnz,
        "attempt_status": res0_status,
        "attempt_detail": detail,
    }


def collect_resource_rows(run_dir: Path, manifest: dict) -> list:
    """本运行目录内可得的资源行：按检查点认领/发布关系取已核发布片库存
    （不信文件名），每个情景的**每张**含 ``rep=0`` 尝试的已核发布片各出
    一行（裁决十三 (d) 补修：首败片与原键恢复成功片两份来源都进资源行；
    修前去重键是情景名——「首次记下该情景后跳过其余片」把恢复成功片整行
    丢掉；修后按（情景, 已发布片含 rep=0 尝试）逐张取行，检查点链序即尝
    试序）。同一情景只有一次尝试时输出不变（不加字段）；多次尝试时每行
    另加 ``attempt_index``（0 起，链序第几次尝试）。中断或失败保留原尝试
    （attempt_status 如实列）。"""
    run_dir = Path(run_dir)
    cp_bytes = read_file_bytes(run_dir / "checkpoint.jsonl", "checkpoint.jsonl")
    lines = nonempty_lines(cp_bytes)
    if not lines:
        raise ToolError("checkpoint.jsonl 无有效行——没有可锚定的检查点")
    parsed = parse_checkpoint_lines(lines)
    verify_chain_prefix(lines, len(parsed))
    inventory = registered_release_inventory(parsed)
    attempts: dict = {}
    for entry in inventory:
        sid = entry["scenario"]
        payload = load_verified_shard(run_dir, entry["shard"], entry["sha256"],
                                      sid, entry["stage"])
        row = _row_from_shard(sid, entry, payload, manifest)
        if row is not None:
            attempts.setdefault(sid, []).append(row)
    rows: list = []
    for sid in sorted(attempts):
        group = attempts[sid]
        if len(group) == 1:
            rows.append(group[0])
        else:
            for i, row in enumerate(group):
                rows.append(dict(row, attempt_index=i))
    return rows


def registry_summary(manifest: dict) -> dict:
    """manifest conditions 注册表 → 工具用的摘要 {sid: {role, n_stage1,
    appendable}}（appendable = stage2_reps 非空）。"""
    conditions = manifest.get("conditions")
    if not isinstance(conditions, dict) or not conditions:
        raise ToolError("manifest 缺 conditions 注册表（73 条件的计划清单）")
    out: dict = {}
    for sid, entry in conditions.items():
        if not isinstance(entry, dict):
            raise ToolError(f"conditions 注册表条目非法：{sid!r}")
        stage2 = entry.get("stage2_reps") or []
        out[sid] = {"role": entry.get("role"),
                    "n_stage1": entry.get("n_stage1"),
                    "appendable": bool(stage2)}
    return out


# ------------------------------------------------------------------- write


def _counted_anchor_seq(path: Path, batch: int, run_commit: str,
                        run_id: str) -> int | None:
    """一个目录项是否算「同批已留过的锚」：名字匹配且内容是本运行、本批的
    有效锚（可解析、tool/schema 相符、身份一致）。只数有效锚——被无关文件
    （或损坏/异运行的同名文件）占用的序号不前进，交由独占预检拒绝，绝不
    覆盖。"""
    m = ANCHOR_NAME_PAT.match(path.name)
    if m is None or int(m.group(1)) != batch:
        return None
    try:
        anchor = load_json_bytes(path.read_bytes(), "既有锚文件")
    except ToolError:
        return None
    if not isinstance(anchor, dict):
        return None
    if anchor.get("tool") != TOOL_NAME or \
            anchor.get("anchor_schema") != ANCHOR_SCHEMA or \
            anchor.get("run_commit") != run_commit or \
            anchor.get("run_id") != run_id or \
            anchor.get("batch") != batch:
        return None
    return int(m.group(2))


def _next_seq(anchor_dir: Path, batch: int, run_commit: str,
              run_id: str) -> int:
    seq = 0
    if anchor_dir.is_dir():
        for p in anchor_dir.iterdir():
            got = _counted_anchor_seq(p, batch, run_commit, run_id)
            if got is not None:
                seq = max(seq, got)
    return seq + 1


def extract_identity_hashes(manifest: dict) -> tuple:
    """manifest 登记的签件与驱动哈希（缺任一即拒）。"""
    sig = manifest.get("signature_v2_sha256")
    if not isinstance(sig, str) or not sig:
        raise ToolError("manifest 缺 signature_v2_sha256 登记（签件哈希）——拒")
    code_hashes = manifest.get("code_hashes")
    driver = code_hashes.get(DRIVER_REGISTRATION_KEY) \
        if isinstance(code_hashes, dict) else None
    if not isinstance(driver, str) or not driver:
        raise ToolError(
            "manifest 缺驱动哈希登记（code_hashes['run_fixed.py']）——拒")
    return sig, driver


def write_anchor(run_dir, batch, run_commit, anchor_root=None,
                 repo=None) -> dict:
    """留锚：核身份 → 核检查点（前缀链 + 尾行规范 JSON）→ 核 D2 → 取资源
    行 → 独占新建锚与两份逐字节快照。运行目录一个字节不写。"""
    run_commit = validate_run_commit(run_commit)
    if isinstance(batch, bool) or not isinstance(batch, int) or batch < 1:
        raise ToolError(f"--batch 须为正整数：{batch!r}")
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        raise ToolError(f"运行目录不存在：{run_dir}")
    dir_commit, run_id = parse_run_dir_name(run_dir.name)
    if dir_commit != run_commit:
        raise ToolError(
            f"--run-commit 与运行目录名的提交段不符：{run_commit} vs "
            f"{dir_commit}")
    manifest_bytes = read_file_bytes(run_dir / "manifest.json",
                                     "manifest.json")
    manifest = load_json_bytes(manifest_bytes, "manifest.json")
    if manifest.get("commit") != run_commit:
        raise ToolError(f"manifest 身份 commit 与 --run-commit 不符："
                        f"{manifest.get('commit')!r} vs {run_commit}")
    if manifest.get("run_id") != run_id:
        raise ToolError(f"manifest 身份 run_id 与目录名不符："
                        f"{manifest.get('run_id')!r} vs {run_id!r}")
    signature_sha256, driver_sha256 = extract_identity_hashes(manifest)
    if repo is not None:
        driver_path = Path(repo) / DRIVER_REL_POSIX
        actual = sha256_hex(read_file_bytes(
            driver_path, f"仓库内驱动文件 {DRIVER_REL_POSIX}"))
        if actual != driver_sha256:
            raise ToolError(
                f"驱动哈希核对不上：manifest 登记 {driver_sha256[:16]}…，"
                f"仓库内 {DRIVER_REL_POSIX} 原始字节实算 {actual[:16]}…——拒")
    cp_bytes = read_file_bytes(run_dir / "checkpoint.jsonl",
                               "checkpoint.jsonl")
    lines = nonempty_lines(cp_bytes)
    if not lines:
        raise ToolError("checkpoint.jsonl 无有效行——没有可锚定的检查点")
    checkpoint_lines = len(lines)
    tail_raw = lines[-1]
    tail_obj = load_json_bytes(tail_raw, "检查点尾行")
    tail_sha = sha256_hex(canonical_line_bytes(tail_obj))
    if sha256_hex(tail_raw) != tail_sha:
        raise ToolError(
            "检查点尾行不是规范 JSON（重序列化 SHA-256 与落盘尾行字节不一致"
            "）——拒")
    verify_chain_prefix(lines, checkpoint_lines)  # 逐行解析 + prev 链接核
    d2_bytes = read_file_bytes(run_dir / "d2-rows.jsonl", "d2-rows.jsonl")
    rows = collect_resource_rows(run_dir, manifest)
    root = Path(anchor_root) if anchor_root is not None \
        else default_anchor_root()
    adir = root / f"{run_commit}-{run_id}"
    seq = _next_seq(adir, batch, run_commit, run_id)
    anchor_name = f"anchor-batch{batch}-{seq:03d}.json"
    anchor = {
        "anchor_schema": ANCHOR_SCHEMA,
        "batch": batch,
        "checkpoint_lines": checkpoint_lines,
        "checkpoint_tail_sha256": tail_sha,
        "created_utc": datetime.now(timezone.utc)
        .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "d2_bytes": len(d2_bytes),
        "d2_sha256": sha256_hex(d2_bytes),
        "signature_sha256": signature_sha256,
        "driver_sha256": driver_sha256,
        "manifest_bytes": len(manifest_bytes),
        "manifest_sha256": sha256_hex(manifest_bytes),
        "resource_rows": rows,
        "run_commit": run_commit,
        "run_id": run_id,
        "scenarios_registry": registry_summary(manifest),
        "tool": TOOL_NAME,
    }
    anchor_bytes = canonical_line_bytes(anchor)
    adir.mkdir(parents=True, exist_ok=True)
    targets = [(adir / anchor_name, anchor_bytes, "锚文件"),
               (adir / f"manifest-batch{batch}-{seq:03d}.json",
                manifest_bytes, "manifest 快照"),
               (adir / f"d2-rows-batch{batch}-{seq:03d}.jsonl",
                d2_bytes, "d2-rows 快照")]
    for path, _data, what in targets:
        if path.exists():
            raise ToolError(f"{what}已存在，独占新建拒绝（绝不覆盖）：{path}")
    written: list = []
    try:
        for path, data, _what in targets:
            with open(path, "xb") as fh:
                fh.write(data)
            written.append(path)
    except FileExistsError as exc:
        for path in written:
            path.unlink()  # 清理自己刚建的文件，不留半套证据
        raise ToolError(f"独占新建冲突（已存在即拒，绝不覆盖）：{exc}") \
            from exc
    return {"anchor": str(targets[0][0]),
            "anchor_sha256": sha256_hex(anchor_bytes),
            "seq": seq, "batch": batch,
            "snapshot_manifest": str(targets[1][0]),
            "snapshot_d2_rows": str(targets[2][0]),
            "checkpoint_lines": checkpoint_lines,
            "resource_rows": len(rows),
            "created_utc": anchor["created_utc"]}


# ------------------------------------------------------------------- check


def _manifest_diff_info(run_dir: Path, anchor: dict, anchor_path: Path) -> list:
    """当前 manifest 与锚内快照的差异字段（信息，不参与判定）。"""
    m = ANCHOR_NAME_PAT.match(anchor_path.name)
    info: list = []
    if m is None:
        return ["锚文件名不符合 anchor-batch<N>-<seq>.json——快照对照略过"]
    snap = anchor_path.parent / \
        f"manifest-batch{m.group(1)}-{int(m.group(2)):03d}.json"
    if not snap.is_file():
        return ["锚内 manifest 快照缺失，差异对照略过"]
    cur_path = Path(run_dir) / "manifest.json"
    if not cur_path.is_file():
        return ["当前运行目录缺 manifest.json，差异对照略过"]
    try:
        cur = load_json_bytes(cur_path.read_bytes(), "当前 manifest.json")
        old = load_json_bytes(snap.read_bytes(), "锚内 manifest 快照")
    except ToolError as exc:
        return [f"manifest 差异对照失败（不影响判定）：{exc}"]
    diffs = []
    for key in sorted(set(cur) | set(old)):
        if key not in cur:
            diffs.append(f"{key}（当前缺失）")
        elif key not in old:
            diffs.append(f"{key}（锚内缺失）")
        elif cur[key] != old[key]:
            extra = ""
            if key == "shards" and isinstance(cur.get(key), dict) and \
                    isinstance(old.get(key), dict):
                extra = f"（登记 {len(old[key])} → {len(cur[key])} 片）"
            diffs.append(key + extra)
    if diffs:
        info.append("manifest 差异字段（信息，不参与判定）：" + "、".join(diffs))
    else:
        info.append("manifest 与锚内快照无差异")
    return info


def check_anchor(run_dir, anchor_path) -> dict:
    """对上一锚核旧链前缀与 D2 前缀。只读、零写入。两项都成立 →
    verdict=pass；否则 fail 并点名不成立项。"""
    anchor_path = Path(anchor_path)
    anchor = load_json_bytes(read_file_bytes(anchor_path, "锚文件"),
                             "锚文件")
    for field in ("checkpoint_lines", "checkpoint_tail_sha256",
                  "d2_bytes", "d2_sha256"):
        if field not in anchor:
            raise ToolError(f"锚文件缺字段 {field}：{anchor_path}")
    n = anchor["checkpoint_lines"]
    tail_sha = anchor["checkpoint_tail_sha256"]
    d2_len = anchor["d2_bytes"]
    d2_sha = anchor["d2_sha256"]
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ToolError(f"锚字段 checkpoint_lines 非法：{n!r}")
    run_dir = Path(run_dir)
    problems: list = []
    checked = {"old_chain_prefix": True, "d2_prefix": True}
    # ① 旧链前缀：行数不减少 + 前缀逐行链接完好 + 第 n 行规范 SHA 等于锚记
    cp_lines = nonempty_lines(read_file_bytes(
        run_dir / "checkpoint.jsonl", "checkpoint.jsonl"))
    if len(cp_lines) < n:
        checked["old_chain_prefix"] = False
        problems.append(
            f"旧链前缀不成立：当前检查点有效行数 {len(cp_lines)} < 锚记 "
            f"{n}（检查点不得回退）")
    else:
        try:
            parsed = verify_chain_prefix(cp_lines, n)
            cur_tail_sha = sha256_hex(canonical_line_bytes(parsed[-1]))
            if cur_tail_sha != tail_sha:
                checked["old_chain_prefix"] = False
                problems.append(
                    f"旧链前缀不成立：第 {n} 行规范 JSON SHA-256 "
                    f"{cur_tail_sha[:16]}… ≠ 锚记尾行 {tail_sha[:16]}…")
        except ToolError as exc:
            checked["old_chain_prefix"] = False
            problems.append(f"旧链前缀不成立：{exc}")
    # ② D2 前缀：前 d2_bytes 字节 SHA-256 不变
    d2_cur = read_file_bytes(run_dir / "d2-rows.jsonl", "d2-rows.jsonl")
    if len(d2_cur) < d2_len:
        checked["d2_prefix"] = False
        problems.append(
            f"D2 前缀不成立：当前 d2-rows.jsonl 共 {len(d2_cur)} 字节 < 锚记 "
            f"前缀 {d2_len} 字节")
    else:
        cur_sha = sha256_hex(d2_cur[:d2_len])
        if cur_sha != d2_sha:
            checked["d2_prefix"] = False
            problems.append(
                f"D2 前缀不成立：前 {d2_len} 字节 SHA-256 {cur_sha[:16]}… ≠ "
                f"锚记 {d2_sha[:16]}…")
    info = _manifest_diff_info(run_dir, anchor, anchor_path)
    verdict = "pass" if not problems else "fail"
    return {"verdict": verdict, "checked": checked, "problems": problems,
            "info": info, "anchor": str(anchor_path), "run_dir": str(run_dir)}


# --------------------------------------------------------- resource-table


def _row_attempt_index(row: dict, anchor_name: str) -> int:
    """行的尝试序键（缺省 0——单次尝试的旧行无 attempt_index 字段）。"""
    idx = row.get("attempt_index", 0)
    if isinstance(idx, bool) or not isinstance(idx, int) or idx < 0:
        raise ToolError(
            f"锚文件 {anchor_name} 资源行 attempt_index 非法：{idx!r}")
    return idx


def _rows_from_anchors(anchors_dir: Path) -> tuple:
    """读一个锚目录内全部锚文件的并集：行按 **(情景, attempt_index)** 键
    合并、同键按 (批, 序号) 后者为准（原键恢复后由后续批的锚补记）；每个
    情景的 attempt_index 须自 0 连续（每情景列出全部已发布尝试），且后批
    锚的尝试集不得少于先前锚的并集（检查点只追加，尝试只增不减——缺失即
    拒，fail-closed，防首败行被后批锚静默丢掉）。返回
    (rows_by_(sid, idx), registry, sources)。"""
    files = []
    for p in anchors_dir.iterdir():
        m = ANCHOR_NAME_PAT.match(p.name)
        if m:
            files.append((int(m.group(1)), int(m.group(2)), p))
    files.sort()
    if not files:
        raise ToolError(f"锚目录内没有锚文件（anchor-batch<N>-<seq>.json）："
                        f"{anchors_dir}")
    rows: dict = {}
    seen_idx: dict = {}
    registry: dict | None = None
    run_commit = run_id = None
    for batch, seq, p in files:
        anchor = load_json_bytes(p.read_bytes(), f"锚文件 {p.name}")
        if not isinstance(anchor.get("resource_rows"), list):
            raise ToolError(f"锚文件 {p.name} 缺 resource_rows")
        cur_idx: dict = {}
        for row in anchor["resource_rows"]:
            sid = row.get("scenario") if isinstance(row, dict) else None
            if not isinstance(sid, str) or not sid:
                raise ToolError(f"锚文件 {p.name} 资源行缺 scenario")
            idx = _row_attempt_index(row, p.name)
            row = dict(row, row_source_anchor=p.name)
            rows[(sid, idx)] = row  # 后（批, 序号）覆盖先者（补记）
            cur_idx.setdefault(sid, set()).add(idx)
        for sid, idxs in cur_idx.items():
            if idxs != set(range(max(idxs) + 1)):
                raise ToolError(
                    f"锚文件 {p.name} 情景 {sid} 的 attempt_index 不连续"
                    f"（{sorted(idxs)}）——每情景须自 0 连续列出全部已发布"
                    "尝试")
            prior = seen_idx.get(sid)
            if prior is not None and not idxs >= prior:
                raise ToolError(
                    f"锚文件 {p.name} 情景 {sid} 的尝试集 {sorted(idxs)} 少于"
                    f"先前锚的 {sorted(prior)}——检查点只追加、尝试只增不"
                    "减，后批锚不得缺先前已记录的尝试（fail-closed）")
            seen_idx[sid] = idxs if prior is None else (prior | idxs)
        reg = anchor.get("scenarios_registry")
        if not isinstance(reg, dict) or not reg:
            raise ToolError(f"锚文件 {p.name} 缺 scenarios_registry")
        if registry is None:
            registry = reg
            run_commit, run_id = anchor.get("run_commit"), anchor.get("run_id")
        elif registry != reg:
            raise ToolError(
                f"锚文件 {p.name} 的 scenarios_registry 与其余锚不一致——"
                "同一运行的各锚须出自同一 manifest 注册表")
        elif (anchor.get("run_commit"), anchor.get("run_id")) != \
                (run_commit, run_id):
            raise ToolError(f"锚目录混入了不同运行的锚：{p.name}")
    return rows, registry, {"anchors": [f.name for _, _, f in files],
                            "run_commit": run_commit, "run_id": run_id}


def build_resource_table(run_dir=None, anchors_dir=None) -> dict:
    """出资源表：``n_expected`` 取注册表的情景数（合成夹具 4、真实注册表
    73），行数可多于情景数——同一情景每次已发布尝试一行，行键 =
    (情景, attempt_index)，首败与原键恢复成功两份来源都在表里；缺行显式
    列出；按裁决 (d) 给工期估算——估算按情景恰计一次完整 rep（唯一
    attempt_status=ok 的行）。不写任何文件——输出由调用方（CLI）打印规范
    字节与 SHA-256。"""
    rows: dict = {}
    registry: dict | None = None
    source: dict = {}
    if anchors_dir is not None:
        arows, areg, ainfo = _rows_from_anchors(Path(anchors_dir))
        rows.update(arows)
        registry = areg
        source.update(ainfo)
        source["rows_from"] = "anchors"
    if run_dir is not None:
        run_dir = Path(run_dir)
        if not run_dir.is_dir():
            raise ToolError(f"运行目录不存在：{run_dir}")
        manifest = load_json_bytes(
            read_file_bytes(run_dir / "manifest.json", "manifest.json"),
            "manifest.json")
        mreg = registry_summary(manifest)
        if registry is not None and registry != mreg:
            raise ToolError(
                "锚内 scenarios_registry 与运行目录 manifest 注册表不一致——"
                "拒绝混用不同运行的输入")
        registry = mreg
        if anchors_dir is None:
            rows = {(r["scenario"], r.get("attempt_index", 0)): r
                    for r in collect_resource_rows(run_dir, manifest)}
            source["rows_from"] = "run_dir"
        else:
            source["rows_from"] = "anchors"
        source["run_dir"] = str(run_dir)
    if registry is None:
        raise ToolError("resource-table 须给 --run-dir 或 --anchors 之一")
    expected = sorted(registry)
    got_sids = {sid for sid, _idx in rows}
    missing = [sid for sid in expected if sid not in got_sids]
    out_rows = [dict(rows[key]) for key in sorted(rows)]
    est_rows, excluded = [], []
    by_sid: dict = {}
    for r in rows.values():
        by_sid.setdefault(r["scenario"], []).append(r)
    for sid in sorted(by_sid):
        group = by_sid[sid]
        ok_rows = [r for r in group if r.get("attempt_status") == "ok"]
        if len(ok_rows) > 1:
            raise ToolError(
                f"情景 {sid} 有 {len(ok_rows)} 行 attempt_status=ok 的完整 "
                "rep（源片 "
                f"{[r.get('source_shard') for r in ok_rows]}）——完整 rep "
                "只计一次，同一原键多行成功无法从检查点判定真实成功，拒"
                "（fail-closed）")
        reg = registry.get(sid) or {}
        wall = ok_rows[0].get("wall_seconds") if ok_rows else None
        if ok_rows and isinstance(wall, (int, float)) and \
                isinstance(reg.get("n_stage1"), int):
            est_rows.append((sid, wall, reg["n_stage1"]))
        else:
            excluded.append({"scenario": sid,
                             "reason": "attempt_status 非 ok 或缺实测 "
                                       "wall_seconds/n_stage1——不进估算"
                                       "（不得填造）"})
    first_seg = sum(wall * n1 for _sid, wall, n1 in est_rows)
    app_neg = [sid for sid, _w, _n in est_rows
               if registry[sid].get("role") == "neg"
               and registry[sid].get("appendable")]
    extra = sum(w * EXTRA_REPS_PER_APPENDABLE_NEG
                for sid, w, _n in est_rows if sid in app_neg)
    estimate = {
        "first_segment_seconds": first_seg,
        "worst_case_seconds": first_seg + extra,
        "appendable_neg_scenarios": sorted(app_neg),
        "extra_reps_per_appendable_neg": EXTRA_REPS_PER_APPENDABLE_NEG,
        "estimate_rows": [sid for sid, _w, _n in est_rows],
        "excluded_rows_from_estimate": sorted(
            e["scenario"] for e in excluded),
        "excluded_reasons": excluded,
        "unmeasured_items": {"fixed_overhead": None,
                             "audit_and_ledger": None,
                             "disk_write": None},
        "note": "首段工期 = 各情景完整 rep 的实测秒数 × 各自首段 rep 数之和"
                "；每个情景的完整 rep 恰计一次——只取其唯一 attempt_status"
                "=ok 的行（首败片与原键恢复后的成功片都在资源行里，但只有"
                "完整 rep 进估算，首败的部分实测不进）；最坏工期再加可追加"
                "负条件各 " + str(EXTRA_REPS_PER_APPENDABLE_NEG) + " 次（裁"
                "决 (d)）。固定开销、核账与落盘无法从运行目录产物计量，另"
                "列、不填造。",
    }
    table = {
        "expected_conditions": expected,
        "n_expected": len(expected),
        "rows": out_rows,
        "missing_scenarios": missing,
        "estimate": estimate,
        "inputs": source,
        "tool": TOOL_NAME,
        "created_utc": datetime.now(timezone.utc)
        .strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return table


# -------------------------------------------------------------------- CLI


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="T234 跨批外部锚与 §5.2 资源表工具（裁决附加条款 (c)(d)）")
    sub = ap.add_subparsers(dest="command", required=True)
    w = sub.add_parser("write", help="留锚 + 两份逐字节快照（独占新建）")
    w.add_argument("--run-dir", required=True,
                   help="运行目录（<…>/runs/<完整提交>-<run_id>）")
    w.add_argument("--batch", required=True, type=int, help="批号（1 起）")
    w.add_argument("--run-commit", required=True,
                   help="合入态完整提交（40 位十六进制）")
    w.add_argument("--anchor-root", default=None,
                   help="锚根目录（缺省 %%LOCALAPPDATA%%\\T234\\review-anchors）")
    w.add_argument("--repo", default=None,
                   help="可选：把 manifest 登记的驱动哈希与仓库内驱动文件"
                        "原始字节核对（核不上即拒）")
    c = sub.add_parser("check", help="对上一锚核旧链前缀与 D2 前缀（只读）")
    c.add_argument("--run-dir", required=True, help="运行目录")
    c.add_argument("--anchor", required=True, help="上一批的锚文件")
    r = sub.add_parser("resource-table", help="出资源表与工期估算（只读）")
    r.add_argument("--run-dir", default=None,
                   help="运行目录（行实时取，注册表取其 manifest）")
    r.add_argument("--anchors", default=None,
                   help="锚目录（读多批锚的并集；后续锚补记为准）")
    return ap


def main(argv=None) -> int:
    ap = build_arg_parser()
    args = ap.parse_args(argv)
    try:
        if args.command == "write":
            result = write_anchor(args.run_dir, args.batch, args.run_commit,
                                  anchor_root=args.anchor_root,
                                  repo=args.repo)
            print(canonical_line_bytes(result).decode("utf-8"))
            return 0
        if args.command == "check":
            result = check_anchor(args.run_dir, args.anchor)
            print(canonical_line_bytes(result).decode("utf-8"))
            return 0 if result["verdict"] == "pass" else 2
        if args.command == "resource-table":
            if bool(args.run_dir) == bool(args.anchors):
                ap.error("resource-table 须恰给 --run-dir 或 --anchors 之一"
                         "（两者同给仅 --anchors 为主时可显式区分，当前"
                         "实现要求二选一）")
            table = build_resource_table(run_dir=args.run_dir,
                                         anchors_dir=args.anchors)
            data = canonical_line_bytes(table)
            print(data.decode("utf-8"))
            print(f"sha256: {sha256_hex(data)}")
            return 0
        ap.error(f"未知子命令：{args.command}")
    except ToolError as exc:
        print(f"REJECT: {exc}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
