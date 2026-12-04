"""T234 跨批外部锚与 §5.2 资源表工具——验收测试（裁决附加条款 (c)(d)）。

被测对象：``scripts/ops/t234_review_anchor.py``（本分支新建的运行方工具，
三个子命令 write / check / resource-table）。规格来源：
docs/reviews/2026-12-02-t234-audit1-bind12-codex-ruling.md「四条口径的裁决
原文」(c) 跨批外部锚、(d) §5.2 机时替换。

父版红（D118）：本文件在模块顶层按文件路径加载被测模块——父提交（main）
尚无该文件，导入即在收集期失败，红档记为**整文件收集失败**；实现后全部
转绿。

运行目录合成件按写端真实格式手写（格式规格只读自
``scripts/research/t234/run_fixed.py`` 与 ``runner.py``，不导入其模块）：

- ``checkpoint.jsonl``：intent → attest → release 行，prev = 前一行规范
  字节（键排序、紧凑分隔、ensure_ascii=False、UTF-8）的 SHA-256，首行
  prev="genesis"；落盘行按规范字节存（工具按裁决核「尾行 = 规范 JSON」）。
- ``manifest.json``：身份字段 commit / run_id / signature_v2_sha256；驱动
  哈希登记 ``code_hashes["run_fixed.py"]``；conditions 注册表
  （role / n_stage1 / stage2_reps）。
- ``d2-rows.jsonl``：每批一行 {batch, rows, line_sha256}。
- 分片：meta（scenario/stage/rep_lo/rep_hi/failed_reps/resources/
  resources_schema/stop_records）+ records（rep 键 → rep 输出，逐假设行含
  hypothesis_id/role/m_nz）+ 顶层 sha256（去 sha256 字段后的规范 ASCII
  字节 SHA-256——写端 ``_canonical_bytes`` 口径）。

全程只用临时目录（tmp_path 覆盖锚根）：不触真实的 %LOCALAPPDATA% 之下
任何既有内容，也不在锚根与运行目录之外写任何东西（用临时树快照断言）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = REPO_ROOT / "scripts" / "ops" / "t234_review_anchor.py"

# ---- 父版红：整文件收集失败（父提交无被测模块，顶层加载即失败）----
_spec = importlib.util.spec_from_file_location("t234_review_anchor", TOOL_PATH)
if _spec is None or not TOOL_PATH.is_file():
    raise ImportError(
        "scripts/ops/t234_review_anchor.py 不存在（父提交尚未实现）——本测试"
        "文件整体收集失败（父版红，D118）；实现后此处放行")
t234_review_anchor = importlib.util.module_from_spec(_spec)
sys.modules["t234_review_anchor"] = t234_review_anchor
_spec.loader.exec_module(t234_review_anchor)

# ----------------------------------------------------------------- 写端口径


def _canon_line(obj) -> bytes:
    """检查点/锚的规范字节（键排序、紧凑分隔、非 ASCII 原样、UTF-8）——
    写端 run_fixed.py ``_canonical_line`` 同一口径，独立重实现。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _canon_ascii(obj) -> bytes:
    """分片自哈希的规范字节（ASCII 转义、紧凑、禁非有限值）——写端
    runner.py ``_canonical_bytes`` 同一口径，独立重实现。"""
    return json.dumps(obj, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


COMMIT = "cad7" * 10  # 40 位十六进制（合成运行身份）
RUN_ID = "anchor3b"
SIG = "a1" * 32       # 合成签件哈希（只作登记值，不与文件字节比对）
# 合成驱动哈希：manifest 登记 code_hashes["run_fixed.py"]；--repo 核对时
# 用的是它的**原像字节**（SHA-256 无原像可造，先选字节再取哈希）
DRIVER_BYTES = b"t234 synthetic run_fixed driver bytes\n"
DRIVER = _sha(DRIVER_BYTES)


def _registry() -> dict:
    """合成条件注册表（role/n_stage1/stage2_reps 为工具读的键）。"""
    return {
        "N1-x": {"role": "neg", "h": 2, "n_stage1": 4, "n_max": 8,
                 "stage1_reps": [0, 1, 2, 3], "stage2_reps": [4, 5, 6, 7]},
        "N2-y": {"role": "neg", "h": 1, "n_stage1": 4, "n_max": 4,
                 "stage1_reps": [0, 1, 2, 3], "stage2_reps": []},
        "P5-z": {"role": "must", "h": 3, "n_stage1": 2, "n_max": 2,
                 "stage1_reps": [0, 1], "stage2_reps": []},
        "A9-d": {"role": "diagnostic", "h": 1, "n_stage1": 2, "n_max": 2,
                 "stage1_reps": [0, 1], "stage2_reps": []},
    }


def _rep_out(sid: str, role: str, mnz: list[int]) -> dict:
    """rep 输出（records 键的值）：逐假设明细行含 hypothesis_id/role/m_nz。"""
    return {"scenario": sid, "rep": 0,
            "records": [{"hypothesis_id": i + 1, "role": role, "m_nz": m}
                        for i, m in enumerate(mnz)]}


def _shard_name(sid: str, stage: int, lo: int, hi: int) -> str:
    return f"shard-{sid}-stage{stage}-{lo:05d}-{hi:05d}.json"


def _make_shard(sid: str, stage: int, records: dict, resources: dict,
                failed: list[int] | None = None,
                stop: list[dict] | None = None) -> tuple[dict, str]:
    """按写端 ``_build_shard_payload`` 形状造分片（自哈希同口径），返回
    (payload, 片名)。"""
    keys = ([int(k) for k in records] + [int(k) for k in resources]
            + list(failed or []))
    lo = min(keys) if keys else 0
    hi = (max(keys) + 1) if keys else 1
    meta = {"scenario": sid, "stage": stage, "rep_lo": lo, "rep_hi": hi,
            "rep_keys": {}, "rep_fingerprints": {},
            "failed_reps": sorted(failed or []),
            "resources": resources, "resources_schema": 1,
            "failure_convention": "失败的 rep 永不写入分片的 records",
            "sha256_object": "canonical JSON 去自哈希字段后字节的 SHA-256",
            "protocol": {"code_hashes": {}}}
    if stop is not None:
        meta["stop_records"] = stop
    payload: dict = {"meta": meta, "records": records}
    payload["sha256"] = _sha(_canon_ascii(payload))
    return payload, _shard_name(sid, stage, lo, hi)


def _ok_res(wall: float, peak: int, out: int) -> dict:
    return {"wall_seconds": wall, "peak_tracemalloc_bytes": peak,
            "output_bytes": out, "status": "ok"}


def _write_shard(run_dir: Path, payload: dict, name: str) -> str:
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    (run_dir / name).write_text(data, encoding="utf-8")
    return payload["sha256"]


def build_run_dir(base: Path, *, released: tuple[str, ...] = (
        "N1-x", "N2-y", "P5-z", "A9-d"), unreleased_extra: bool = False,
        include_signature: bool = True, include_driver: bool = True,
        manifest_commit: str | None = None,
        manifest_run_id: str | None = None) -> Path:
    """合成最小运行目录（写端真实格式）。返回运行目录路径。"""
    reg = _registry()
    d = base / f"{COMMIT}-{RUN_ID}"
    d.mkdir(parents=True)
    shard_defs = {
        "N1-x": (_make_shard("N1-x", 1, {"0": _rep_out("N1-x", "neg", [6, 5])},
                             {"0": _ok_res(1.25, 11111, 2222)}), [], None),
        "N2-y": (_make_shard("N2-y", 1, {"0": _rep_out("N2-y", "neg", [7])},
                             {"0": _ok_res(2.5, 2222, 555)}), [], None),
        "P5-z": (_make_shard("P5-z", 1, {},
                             {"0": {"wall_seconds": 0.5,
                                    "peak_tracemalloc_bytes": 3333,
                                    "output_bytes": 0, "status": "failed",
                                    "error": "ValueError('x')"}},
                             failed=[0]), [0], None),
        "A9-d": (_make_shard("A9-d", 1, {},
                             {"0": {"wall_seconds": 0.4,
                                    "peak_tracemalloc_bytes": 4444,
                                    "output_bytes": 0,
                                    "status": "sealed_stop",
                                    "reason": "deterministic_error"}},
                             stop=[{"rep": 0,
                                    "reason": "deterministic_error",
                                    "detail": "boom"}]), None,
         [{"rep": 0, "reason": "deterministic_error", "detail": "boom"}]),
    }
    lines: list[dict] = []
    inv: dict = {}

    def add(obj: dict) -> None:
        prev = _sha(_canon_line(lines[-1])) if lines else "genesis"
        lines.append(dict(obj, prev=prev))

    for sid in released:
        (payload, name), failed, _stop = shard_defs[sid]
        sha = _write_shard(d, payload, name)
        inv[name] = {"sha256": sha}
        keys = sorted(int(k) for k in payload["records"])
        att_keys = sorted(set(keys) | set(failed or [])
                          | {int(k) for k in payload["meta"]["resources"]})
        add({"kind": "intent", "scenario": sid, "stage": 1,
             "keys": list(reg[sid]["stage1_reps"])})
        add({"kind": "attest", "scenario": sid, "stage": 1, "shard": name,
             "sha256": sha, "keys": keys,
             "failed_keys": sorted(failed or []), "attempt_keys": att_keys})
        add({"kind": "release", "shard": name, "sha256": sha})
    (d / "checkpoint.jsonl").write_bytes(
        b"".join(_canon_line(ln) + b"\n" for ln in lines))
    d2_rows = {sid: {"complete": True, "verdict": "PASS",
                     "signout": "allowed",
                     "n_keys": len(shard_defs[sid][0][0]["records"]),
                     "source": {}}
               for sid in released if sid in ("N1-x", "N2-y")}
    d2_body = {"batch": 1, "rows": d2_rows}
    d2_line = dict(d2_body, line_sha256=_sha(_canon_line(d2_body)))
    (d / "d2-rows.jsonl").write_bytes(_canon_line(d2_line) + b"\n")
    if unreleased_extra:
        payload, _name = _make_shard(
            "N2-y", 1, {"0": _rep_out("N2-y", "neg", [1])},
            {"0": _ok_res(99.0, 999999, 999999)})
        _write_shard(d, payload, "shard-N2-y-stage1-fill-00000-00001-001.json")
    manifest = {"commit": manifest_commit if manifest_commit is not None
                else COMMIT,
                "run_id": manifest_run_id if manifest_run_id is not None
                else RUN_ID,
                "code_hashes": ({"run_fixed.py": DRIVER} if include_driver
                                else {}),
                "conditions": reg, "shards": inv,
                "generated_utc": "2026-12-02T00:00:00Z"}
    if include_signature:
        manifest["signature_v2_sha256"] = SIG
    (d / "manifest.json").write_bytes(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                   indent=1).encode("utf-8"))
    return d


def _nonempty_lines(data: bytes) -> list[bytes]:
    out = []
    for part in data.split(b"\n"):
        if part.endswith(b"\r"):
            part = part[:-1]
        if part.strip():
            out.append(part)
    return out


def _snapshot_tree(root: Path) -> dict:
    """临时树快照：相对路径 → (字节数, mtime_ns, sha256)。"""
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            data = p.read_bytes()
            st = p.stat()
            out[p.relative_to(root).as_posix()] = (
                len(data), st.st_mtime_ns, _sha(data))
    return out


def _chain_append(lines: list[dict], obj: dict) -> dict:
    prev = _sha(_canon_line(lines[-1])) if lines else "genesis"
    obj = dict(obj, prev=prev)
    lines.append(obj)
    return obj


def _append_new_batch_line(run_dir: Path) -> None:
    """在检查点末尾追加一条合法新意图行（模拟下一批启动）。"""
    path = run_dir / "checkpoint.jsonl"
    lines = [json.loads(x.decode("utf-8")) for x in _nonempty_lines(
        path.read_bytes())]
    add = _chain_append(lines, {"kind": "intent", "scenario": "P5-z",
                                "stage": 1, "keys": [0, 1]})
    path.write_bytes(path.read_bytes() + _canon_line(add) + b"\n")


ANCHOR_ROOT_NAME = "anchors"

UTC_PAT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


# ---------------------------------------------------------------- 验收 1：write


def test_write_produces_anchor_and_snapshots_fields_recomputable(tmp_path):
    """【父版红/实现后绿】write 产出锚与两份逐字节快照；锚各字段可由独立
    标准库计算复算；锚文件本身是规范 JSON 字节。"""
    d = build_run_dir(tmp_path / "run")
    root = tmp_path / ANCHOR_ROOT_NAME
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    adir = root / f"{COMMIT}-{RUN_ID}"
    anchor_path = adir / "anchor-batch1-001.json"
    assert res["anchor"] == str(anchor_path) and res["seq"] == 1
    assert res["snapshot_manifest"] == str(adir / "manifest-batch1-001.json")
    assert res["snapshot_d2_rows"] == str(adir / "d2-rows-batch1-001.jsonl")
    anchor_bytes = anchor_path.read_bytes()
    anchor = json.loads(anchor_bytes.decode("utf-8"))
    # 锚文件字节 = 解析后再规范化的字节（规范 JSON、键排序）
    assert anchor_bytes == _canon_line(anchor)
    # 逐字段独立复算
    assert anchor["batch"] == 1
    assert anchor["run_commit"] == COMMIT and anchor["run_id"] == RUN_ID
    assert anchor["signature_sha256"] == SIG
    assert anchor["driver_sha256"] == DRIVER
    lines = _nonempty_lines((d / "checkpoint.jsonl").read_bytes())
    assert anchor["checkpoint_lines"] == len(lines) == 12
    tail = json.loads(lines[-1].decode("utf-8"))
    assert anchor["checkpoint_tail_sha256"] == _sha(_canon_line(tail))
    mb = (d / "manifest.json").read_bytes()
    assert anchor["manifest_bytes"] == len(mb)
    assert anchor["manifest_sha256"] == _sha(mb)
    db = (d / "d2-rows.jsonl").read_bytes()
    assert anchor["d2_bytes"] == len(db)
    assert anchor["d2_sha256"] == _sha(db)
    assert UTC_PAT.match(anchor["created_utc"])
    # 快照与原件逐字节相同
    assert (adir / "manifest-batch1-001.json").read_bytes() == mb
    assert (adir / "d2-rows-batch1-001.jsonl").read_bytes() == db
    # 资源行：四个情景全部可得（含失败与封存停止，如实列）
    rows = {r["scenario"]: r for r in anchor["resource_rows"]}
    assert set(rows) == {"N1-x", "N2-y", "P5-z", "A9-d"}
    r = rows["N1-x"]
    assert r["original_key"] == 0 and r["role"] == "neg"
    assert r["source_shard"] == "shard-N1-x-stage1-00000-00001.json"
    assert r["source_sha256"] == json.loads(
        (d / r["source_shard"]).read_text(encoding="utf-8"))["sha256"]
    assert r["wall_seconds"] == 1.25
    assert r["peak_tracemalloc_bytes"] == 11111
    assert r["output_bytes"] == 2222
    assert r["m_nz_by_hypothesis"] == {"1": 6, "2": 5}
    assert r["attempt_status"] == "ok"
    assert rows["P5-z"]["attempt_status"] == "failed"
    assert rows["P5-z"]["m_nz_by_hypothesis"] == {}
    assert rows["P5-z"]["wall_seconds"] == 0.5
    assert "ValueError" in rows["P5-z"]["attempt_detail"]
    assert rows["A9-d"]["attempt_status"] == "sealed_stop"
    assert rows["A9-d"]["attempt_detail"] == "deterministic_error"


def test_write_same_batch_again_new_seq_keeps_original_bytes(tmp_path):
    """【父版红/实现后绿】同一批重复留证 → 序号另起，原锚字节不变。"""
    d = build_run_dir(tmp_path / "run")
    root = tmp_path / ANCHOR_ROOT_NAME
    t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    adir = root / f"{COMMIT}-{RUN_ID}"
    first = adir / "anchor-batch1-001.json"
    first_bytes = first.read_bytes()
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    assert res["seq"] == 2
    assert first.read_bytes() == first_bytes  # 原锚保留、字节不变
    assert (adir / "anchor-batch1-002.json").is_file()
    assert (adir / "manifest-batch1-002.json").read_bytes() == \
        (d / "manifest.json").read_bytes()
    assert (adir / "d2-rows-batch1-002.jsonl").read_bytes() == \
        (d / "d2-rows.jsonl").read_bytes()


def test_write_refuses_existing_target_and_overwrites_nothing(tmp_path):
    """【父版红/实现后绿】目标不是独占新建（同名已存在）→ 受控拒绝、绝不
    覆盖、零写入。序号自增（下一序号 = 既有最大 + 1），故先正常留一次锚，
    再预置下一序号的目标名制造冲突。"""
    d = build_run_dir(tmp_path / "run")
    sentinel = {"kept": True}

    def prep(root: Path, pre: str) -> tuple:
        adir = root / f"{COMMIT}-{RUN_ID}"
        adir.mkdir(parents=True)
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
        (adir / pre).write_bytes(_canon_line(sentinel))
        return adir, _snapshot_tree(root)

    # ① 锚文件名已存在
    root = tmp_path / "r1"
    adir, before = prep(root, "anchor-batch1-002.json")
    with pytest.raises(t234_review_anchor.ToolError, match="锚文件已存在"):
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    assert _snapshot_tree(root) == before  # 零写入，哨兵与原锚字节不变
    assert json.loads((adir / "anchor-batch1-002.json").read_text(
        encoding="utf-8")) == sentinel
    # ② 只有 manifest 快照名已存在（锚名空闲）同样拒绝
    root = tmp_path / "r2"
    adir, before = prep(root, "manifest-batch1-002.json")
    with pytest.raises(t234_review_anchor.ToolError,
                       match="manifest 快照已存在"):
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    assert _snapshot_tree(root) == before
    # ③ d2 快照名已存在同样拒绝
    root = tmp_path / "r3"
    adir, before = prep(root, "d2-rows-batch1-002.jsonl")
    with pytest.raises(t234_review_anchor.ToolError,
                       match="d2-rows 快照已存在"):
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    assert _snapshot_tree(root) == before


# --------------------------------------------------------------- 验收 2：check


def _make_anchor(tmp_path, d=None, batch: int = 1):
    d = d or build_run_dir(tmp_path / "run")
    root = tmp_path / ANCHOR_ROOT_NAME
    res = t234_review_anchor.write_anchor(d, batch, COMMIT, anchor_root=root)
    return d, Path(res["anchor"]), root


def test_check_passes_untouched_and_after_checkpoint_append(tmp_path):
    """【父版红/实现后绿】原目录不变 → 通过；检查点末尾追加新行（模拟下一
    批）→ 前缀未变，仍通过。"""
    d, anchor, _ = _make_anchor(tmp_path)
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "pass"
    assert got["checked"] == {"old_chain_prefix": True, "d2_prefix": True}
    _append_new_batch_line(d)
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "pass"
    assert got["checked"]["old_chain_prefix"] is True


def test_check_fails_on_prefix_line_modification(tmp_path):
    """【父版红/实现后绿】改动前缀内任一行（第 2 行）→ 旧链前缀不成立、
    退出判定 fail；D2 前缀不受影响时另一项仍成立。"""
    d, anchor, _ = _make_anchor(tmp_path)
    path = d / "checkpoint.jsonl"
    raw = path.read_bytes()
    lines = raw.split(b"\n")
    # 改前缀内第 3 行（index 2，N1-x 的 release 行）：行字节变 → 其后一行的
    # prev 链接失配 → 旧链前缀不成立
    tampered = lines[2].replace(b'"release"', b'"releAse"', 1)
    assert tampered != lines[2]
    lines[2] = tampered
    path.write_bytes(b"\n".join(lines))
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "fail"
    assert got["checked"]["old_chain_prefix"] is False
    assert any("旧链前缀" in p for p in got["problems"])
    assert got["checked"]["d2_prefix"] is True


def test_check_fails_on_tail_replacement(tmp_path):
    """【父版红/实现后绿】替换尾行内容（prev 链字段原样）→ 第 N 行规范
    SHA 不等锚记值 → 旧链前缀不成立。"""
    d, anchor, _ = _make_anchor(tmp_path)
    path = d / "checkpoint.jsonl"
    lines = [json.loads(x.decode("utf-8")) for x in _nonempty_lines(
        path.read_bytes())]
    lines[-1]["shard"] = "shard-GHOST-stage1-00000-00001.json"
    path.write_bytes(b"".join(_canon_line(o) + b"\n" for o in lines))
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "fail"
    assert got["checked"]["old_chain_prefix"] is False


def test_check_d2_prefix_append_ok_modify_fail(tmp_path):
    """【父版红/实现后绿】d2-rows.jsonl 追加行 → 通过；改动已有行 → D2
    前缀不成立。"""
    d, anchor, _ = _make_anchor(tmp_path)
    (d / "d2-rows.jsonl").write_bytes(
        (d / "d2-rows.jsonl").read_bytes() + b'{"batch":2,"rows":{}}\n')
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "pass"
    (d / "d2-rows.jsonl").write_bytes(
        (d / "d2-rows.jsonl").read_bytes().replace(b'"PASS"', b'"FAIL"', 1))
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "fail"
    assert got["checked"]["d2_prefix"] is False
    assert got["checked"]["old_chain_prefix"] is True
    assert any("D2 前缀" in p for p in got["problems"])


def test_check_fails_when_fewer_checkpoint_lines(tmp_path):
    """【父版红/实现后绿】检查点行数少于锚记 → 旧链前缀不成立（行数不足）。"""
    d, anchor, _ = _make_anchor(tmp_path)
    path = d / "checkpoint.jsonl"
    lines = _nonempty_lines(path.read_bytes())[:5]
    path.write_bytes(b"".join(x + b"\n" for x in lines))
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "fail"
    assert got["checked"]["old_chain_prefix"] is False
    assert any("行数" in p for p in got["problems"])


def test_check_is_zero_write_and_manifest_diff_is_info_only(tmp_path):
    """【父版红/实现后绿】check 零写入（运行目录字节与 mtime 不变）；当前
    manifest 与锚内快照的差异字段只作信息打印，不参与判定。"""
    d, anchor, _ = _make_anchor(tmp_path)
    before = _snapshot_tree(d)
    assert t234_review_anchor.check_anchor(d, anchor)["verdict"] == "pass"
    assert _snapshot_tree(d) == before
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    manifest["generated_utc"] = "2026-12-02T23:59:59Z"
    manifest["new_field"] = "x"
    (d / "manifest.json").write_bytes(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                   indent=1).encode("utf-8"))
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "pass"  # 差异不参与判定
    joined = "\n".join(got["info"])
    assert "generated_utc" in joined and "new_field" in joined
    after = _snapshot_tree(d)
    del after["manifest.json"]      # 被测改动本身，不参与零写入对照
    del before["manifest.json"]
    assert set(after) == set(before)  # 除被测改动外无新增/缺失
    for k in before:
        assert after[k][2] == before[k][2]  # 字节不变
        assert after[k][1] == before[k][1]  # mtime 不变


# --------------------------------------------------------------- 验收 3：拒绝面


def test_reject_missing_signature_or_driver_hash(tmp_path):
    """【父版红/实现后绿】manifest 缺签件或驱动哈希 → 受控拒绝、运行目录
    零写入。"""
    d1 = build_run_dir(tmp_path / "r1", include_signature=False)
    d2 = build_run_dir(tmp_path / "r2", include_driver=False)
    root = tmp_path / ANCHOR_ROOT_NAME
    before1, before2 = _snapshot_tree(d1), _snapshot_tree(d2)
    with pytest.raises(t234_review_anchor.ToolError, match="signature"):
        t234_review_anchor.write_anchor(d1, 1, COMMIT, anchor_root=root)
    with pytest.raises(t234_review_anchor.ToolError, match="driver|run_fixed"):
        t234_review_anchor.write_anchor(d2, 1, COMMIT, anchor_root=root)
    assert _snapshot_tree(d1) == before1
    assert _snapshot_tree(d2) == before2
    assert not root.exists() or not any(root.rglob("*"))


def test_reject_run_id_and_commit_mismatch(tmp_path):
    """【父版红/实现后绿】run_id 与目录名不符、manifest commit 与
    --run-commit 不符、目录名 commit 与 --run-commit 不符 → 受控拒绝。"""
    d = build_run_dir(tmp_path / "r1", manifest_run_id="other")
    root = tmp_path / ANCHOR_ROOT_NAME
    with pytest.raises(t234_review_anchor.ToolError, match="run_id"):
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    d2 = build_run_dir(tmp_path / "r2", manifest_commit="beef" * 10)
    with pytest.raises(t234_review_anchor.ToolError, match="commit"):
        t234_review_anchor.write_anchor(d2, 1, COMMIT, anchor_root=root)
    d3 = build_run_dir(tmp_path / "r3")
    with pytest.raises(t234_review_anchor.ToolError, match="commit|目录"):
        t234_review_anchor.write_anchor(d3, 1, "beef" * 10, anchor_root=root)


def test_reject_non_canonical_checkpoint_tail(tmp_path):
    """【父版红/实现后绿】尾行非规范 JSON（落盘字节 != 规范重序列化）→
    受控拒绝。"""
    d = build_run_dir(tmp_path / "r1")
    path = d / "checkpoint.jsonl"
    lines = [json.loads(x.decode("utf-8")) for x in _nonempty_lines(
        path.read_bytes())]
    text = "".join(
        (json.dumps(o, ensure_ascii=False, sort_keys=True) if i ==
         len(lines) - 1 else _canon_line(o).decode("utf-8")) + "\n"
        for i, o in enumerate(lines))
    path.write_text(text, encoding="utf-8")
    with pytest.raises(t234_review_anchor.ToolError, match="规范"):
        t234_review_anchor.write_anchor(
            d, 1, COMMIT, anchor_root=tmp_path / ANCHOR_ROOT_NAME)


def test_reject_bad_run_commit_format(tmp_path):
    """【父版红/实现后绿】--run-commit 非 40 位十六进制 → 受控拒绝。"""
    d = build_run_dir(tmp_path / "r1")
    root = tmp_path / ANCHOR_ROOT_NAME
    for bad in ("92b8843", "zz" * 20, "CAD7" * 10 + "x", ""):
        with pytest.raises(t234_review_anchor.ToolError,
                           match="40 位十六进制"):
            t234_review_anchor.write_anchor(d, 1, bad, anchor_root=root)


def test_repo_check_driver_bytes(tmp_path):
    """【父版红/实现后绿】--repo 给出时把 manifest 登记的驱动哈希与仓库内
    驱动文件原始字节核对：不符 → 拒；相符 → 通过；repo 文件零写入。"""
    d = build_run_dir(tmp_path / "r1")
    root = tmp_path / ANCHOR_ROOT_NAME
    repo = tmp_path / "repo"
    driver = repo / "scripts" / "research" / "t234"
    driver.mkdir(parents=True)
    (driver / "run_fixed.py").write_bytes(b"driver bytes v1\n")
    with pytest.raises(t234_review_anchor.ToolError, match="驱动"):
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root,
                                        repo=repo)
    repo_before = _snapshot_tree(repo)
    (driver / "run_fixed.py").write_bytes(DRIVER_BYTES)
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root,
                                          repo=repo)
    assert res["seq"] == 1
    # 工具不写 repo：路径集合不变（驱动字节是本测试自己改的）
    assert set(_snapshot_tree(repo)) == set(repo_before)


# ------------------------------------------------------------- 验收 4：资源行


def test_rows_only_from_released_shards(tmp_path):
    """【父版红/实现后绿】rep=0 只从已核发布片取：未认领/未发布片里的
    rep=0 资源（wall=99.0 的诱饵）一律不采；行取检查点链序首张片。"""
    d = build_run_dir(tmp_path / "r1", released=("N1-x", "N2-y"),
                      unreleased_extra=True)
    rows = {r["scenario"]: r for r in t234_review_anchor.collect_resource_rows(
        d, json.loads((d / "manifest.json").read_text(encoding="utf-8")))}
    assert rows["N2-y"]["wall_seconds"] == 2.5  # 不是诱饵的 99.0
    assert rows["N2-y"]["source_shard"] == "shard-N2-y-stage1-00000-00001.json"


def test_resource_table_missing_rows_explicit(tmp_path):
    """【父版红/实现后绿】resource-table 缺行显式列出（不得填造）。"""
    d = build_run_dir(tmp_path / "r1", released=("N1-x", "N2-y"))
    table = t234_review_anchor.build_resource_table(run_dir=d)
    assert table["n_expected"] == 4
    got = {r["scenario"] for r in table["rows"]}
    assert got == {"N1-x", "N2-y"}
    assert table["missing_scenarios"] == ["A9-d", "P5-z"]
    assert all(s not in {r["scenario"] for r in table["rows"]}
               for s in table["missing_scenarios"])


def test_resource_table_estimates(tmp_path):
    """【父版红/实现后绿】工期估算按裁决 (d)：首段 = 各情景完整 rep 实测秒
    × 各自首段 rep 数之和；最坏再加可追加负条件各 500 次；只有 attempt
    ok 的行进估算；固定开销、核账与落盘另列不填造。"""
    d = build_run_dir(tmp_path / "r1")
    table = t234_review_anchor.build_resource_table(run_dir=d)
    est = table["estimate"]
    assert est["first_segment_seconds"] == pytest.approx(
        1.25 * 4 + 2.5 * 4)  # 只有 N1-x、N2-y 是 ok 行
    assert est["extra_reps_per_appendable_neg"] == 500
    assert est["appendable_neg_scenarios"] == ["N1-x"]
    assert est["worst_case_seconds"] == pytest.approx(
        est["first_segment_seconds"] + 1.25 * 500)
    assert sorted(est["excluded_rows_from_estimate"]) == ["A9-d", "P5-z"]
    assert est["unmeasured_items"]["fixed_overhead"] is None
    assert est["unmeasured_items"]["audit_and_ledger"] is None
    assert est["unmeasured_items"]["disk_write"] is None


def test_resource_table_from_anchors_union(tmp_path):
    """【父版红/实现后绿】--anchors 读多批锚并集：后续锚补记的行按
    （批, 序号）后者为准；缺行显式列出。"""
    d = build_run_dir(tmp_path / "r1", released=("N1-x", "N2-y"))
    root = tmp_path / ANCHOR_ROOT_NAME
    t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    # 模拟下一批：P5-z 原键补算成功并发布，追加检查点行
    payload, name = _make_shard("P5-z", 1,
                                {"0": _rep_out("P5-z", "must", [4, 3, 2])},
                                {"0": _ok_res(0.9, 777, 888)})
    sha = _write_shard(d, payload, name)
    path = d / "checkpoint.jsonl"
    lines = [json.loads(x.decode("utf-8")) for x in _nonempty_lines(
        path.read_bytes())]
    _chain_append(lines, {"kind": "intent", "scenario": "P5-z", "stage": 1,
                          "keys": [0, 1]})
    _chain_append(lines, {"kind": "attest", "scenario": "P5-z", "stage": 1,
                          "shard": name, "sha256": sha, "keys": [0],
                          "failed_keys": [], "attempt_keys": [0]})
    _chain_append(lines, {"kind": "release", "shard": name, "sha256": sha})
    path.write_bytes(b"".join(_canon_line(o) + b"\n" for o in lines))
    t234_review_anchor.write_anchor(d, 2, COMMIT, anchor_root=root)
    table = t234_review_anchor.build_resource_table(anchors_dir=root /
                                                    f"{COMMIT}-{RUN_ID}")
    got = {r["scenario"]: r for r in table["rows"]}
    assert set(got) == {"N1-x", "N2-y", "P5-z"}
    assert table["missing_scenarios"] == ["A9-d"]
    assert got["P5-z"]["wall_seconds"] == 0.9
    assert got["P5-z"]["row_source_anchor"] == "anchor-batch2-001.json"


# ------------------------------------ 验收 4b：首败→原键恢复（裁决十三 (d)）
#
# codex 第十三次绑定裁决 (d)（docs/reviews/2026-12-02-t234-audit1-bind13-
# codex-ruling.md「第 6 点写端后续项的裁决原文」后 (d) 段）：同一追加式检
# 查点上「首败 → 原键成功 → 实际留锚 → 从锚出表」贯通，保留首败与成功两
# 份来源片名、摘要和资源，完整 rep 仅计一次。修前 `collect_resource_rows`
# 「首次记下该情景后跳过其余片」（按情景名去重），恢复前后都只输出
# failed／首败片用量；`resource-table` 把该情景从估算中排除。


def _build_recovery_run_dir(base: Path) -> tuple[Path, dict]:
    """首败→原键恢复的合成运行目录（裁决 (d) 情景最小规模）：N1-x 首片
    rep=0 失败（wall=1.25，两条合法意图中的第一条），P5-z 只有首败片；
    恢复片由 `_release_recovery_shard` 在批 1 锚之后追加（原键重试，第二
    条合法意图）。返回 (运行目录, {首片名: 摘要})。"""
    reg = _registry()
    d = base / f"{COMMIT}-{RUN_ID}"
    d.mkdir(parents=True)
    lines: list[dict] = []
    inv: dict = {}
    names: dict = {}

    def add(obj: dict) -> None:
        prev = _sha(_canon_line(lines[-1])) if lines else "genesis"
        lines.append(dict(obj, prev=prev))

    def release_shard(sid: str, payload: dict, name: str) -> str:
        sha = _write_shard(d, payload, name)
        keys = sorted(int(k) for k in payload["records"])
        failed = sorted(payload["meta"]["failed_reps"])
        att_keys = sorted(set(keys) | set(failed)
                          | {int(k) for k in payload["meta"]["resources"]})
        add({"kind": "intent", "scenario": sid, "stage": 1,
             "keys": [0] if sid == "N1-x" else list(reg[sid]["stage1_reps"][:1])})
        add({"kind": "attest", "scenario": sid, "stage": 1, "shard": name,
             "sha256": sha, "keys": keys, "failed_keys": failed,
             "attempt_keys": att_keys})
        add({"kind": "release", "shard": name, "sha256": sha})
        inv[name] = {"sha256": sha}
        names[name] = sha
        return sha

    fail_res = {"wall_seconds": 1.25, "peak_tracemalloc_bytes": 11111,
                "output_bytes": 0, "status": "failed",
                "error": "RuntimeError('boom-first')"}
    pa, na = _make_shard("N1-x", 1, {}, {"0": fail_res}, failed=[0])
    release_shard("N1-x", pa, na)
    pp, np5 = _make_shard(
        "P5-z", 1, {},
        {"0": {"wall_seconds": 0.5, "peak_tracemalloc_bytes": 3333,
               "output_bytes": 0, "status": "failed",
               "error": "ValueError('x')"}}, failed=[0])
    release_shard("P5-z", pp, np5)
    (d / "checkpoint.jsonl").write_bytes(
        b"".join(_canon_line(ln) + b"\n" for ln in lines))
    d2_body = {"batch": 1, "rows": {}}
    d2_line = dict(d2_body, line_sha256=_sha(_canon_line(d2_body)))
    (d / "d2-rows.jsonl").write_bytes(_canon_line(d2_line) + b"\n")
    manifest = {"commit": COMMIT, "run_id": RUN_ID,
                "code_hashes": {"run_fixed.py": DRIVER},
                "signature_v2_sha256": SIG, "conditions": reg,
                "shards": inv, "generated_utc": "2026-12-03T00:00:00Z"}
    (d / "manifest.json").write_bytes(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                   indent=1).encode("utf-8"))
    return d, names


def _release_recovery_shard(d: Path) -> tuple[str, str]:
    """原键恢复：为 N1-x 追加第二条合法意图（keys=[0]）与恢复成功片
    （rep=0 ok，wall=2.5）的 intent→attest→release 三行，并更新 manifest
    的 shards 登记。返回 (恢复片名, 摘要)。"""
    path = d / "checkpoint.jsonl"
    lines = [json.loads(x.decode("utf-8")) for x in _nonempty_lines(
        path.read_bytes())]
    pb, _plain = _make_shard("N1-x", 1, {"0": _rep_out("N1-x", "neg", [6, 5])},
                             {"0": _ok_res(2.5, 2222, 555)})
    # 恢复片命名对齐写端 fill 惯例（与首片不同名，绝不覆盖既有片）
    nb = "shard-N1-x-stage1-fill-00000-00001-001.json"
    sb = _write_shard(d, pb, nb)
    _chain_append(lines, {"kind": "intent", "scenario": "N1-x", "stage": 1,
                          "keys": [0]})
    _chain_append(lines, {"kind": "attest", "scenario": "N1-x", "stage": 1,
                          "shard": nb, "sha256": sb, "keys": [0],
                          "failed_keys": [], "attempt_keys": [0]})
    _chain_append(lines, {"kind": "release", "shard": nb, "sha256": sb})
    path.write_bytes(b"".join(_canon_line(o) + b"\n" for o in lines))
    mpath = d / "manifest.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    manifest["shards"][nb] = {"sha256": sb}
    mpath.write_bytes(json.dumps(manifest, ensure_ascii=False,
                                 sort_keys=True, indent=1).encode("utf-8"))
    return nb, sb


def test_resource_recovery_collect_keeps_both_source_shards(tmp_path):
    """【父版红/实现后绿】同一追加式检查点上首败片与原键恢复成功片都已
    发布时，两份来源都进资源行（首败与成功的片名、摘要、资源都在）；
    修前按情景名去重、恢复片被跳过（只输出首败行）。"""
    d, names = _build_recovery_run_dir(tmp_path / "r1")
    name_b, sha_b = _release_recovery_shard(d)
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    rows = t234_review_anchor.collect_resource_rows(d, manifest)
    sts = [r["attempt_status"] for r in rows]
    assert sts == ["failed", "ok", "failed"], sts  # 修前：N1-x 只剩首败行
    assert [(r["scenario"], r.get("attempt_index")) for r in rows] == \
        [("N1-x", 0), ("N1-x", 1), ("P5-z", None)]
    first, recovered, only_fail = rows
    assert first["source_shard"] in names
    assert first["source_sha256"] == names[first["source_shard"]]
    assert first["wall_seconds"] == 1.25
    assert first["attempt_detail"] == "RuntimeError('boom-first')"
    assert recovered["source_shard"] == name_b
    assert recovered["source_sha256"] == sha_b
    assert recovered["wall_seconds"] == 2.5
    assert recovered["m_nz_by_hypothesis"] == {"1": 6, "2": 5}
    assert recovered["original_key"] == 0
    # 无恢复片（只有首败）的既有情形输出不变：单行、无 attempt_index 字段
    assert only_fail["scenario"] == "P5-z"
    assert only_fail["attempt_status"] == "failed"
    assert "attempt_index" not in only_fail


def test_resource_recovery_estimate_counts_complete_rep_once(tmp_path):
    """【父版红/实现后绿】resource-table 估算里完整 rep 只计一次且不丢成
    功段：N1-x 首败 1.25s 不进估算、恢复成功 2.5s × n_stage1(4) 恰计一次；
    无首败（一次成功）与只有首败两种既有情形的估算输出不变。"""
    d, _names = _build_recovery_run_dir(tmp_path / "r1")
    _release_recovery_shard(d)
    table = t234_review_anchor.build_resource_table(run_dir=d)
    by_sid: dict = {}
    for r in table["rows"]:
        by_sid.setdefault(r["scenario"], []).append(r)
    assert sorted(by_sid) == ["N1-x", "P5-z"]
    assert len(by_sid["N1-x"]) == 2
    assert table["missing_scenarios"] == ["A9-d", "N2-y"]
    est = table["estimate"]
    assert est["first_segment_seconds"] == pytest.approx(2.5 * 4)
    # N1-x 是可追加负条件（n_stage1=4）：最坏 = 首段 + 2.5×500，恰计一次
    assert est["worst_case_seconds"] == pytest.approx(2.5 * 4 + 2.5 * 500)
    assert est["estimate_rows"] == ["N1-x"]
    assert est["excluded_rows_from_estimate"] == ["P5-z"]


def test_resource_recovery_anchor_union_merges_recovery_without_double_count(
        tmp_path):
    """【父版红/实现后绿】实际留锚贯通的对照两则：①恢复前（只有首败）从
    锚出表与修前相同（单行 failed、不进估算、无 attempt_index）；②后批锚
    重读累计目录：首败行不重复计数（不出现第三行）、成功行不丢（并集两行
    溯源到批 2 锚的补记）、估算恰计一次完整 rep。"""
    d, _names = _build_recovery_run_dir(tmp_path / "r1")
    root = tmp_path / ANCHOR_ROOT_NAME
    adir = root / f"{COMMIT}-{RUN_ID}"
    res1 = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    assert res1["resource_rows"] == 2
    pre = t234_review_anchor.build_resource_table(anchors_dir=adir)
    assert len(pre["rows"]) == 2
    pre_n1 = [r for r in pre["rows"] if r["scenario"] == "N1-x"][0]
    assert pre_n1["attempt_status"] == "failed"
    assert pre_n1["wall_seconds"] == 1.25
    assert "attempt_index" not in pre_n1
    assert pre["estimate"]["first_segment_seconds"] == 0.0
    assert pre["estimate"]["excluded_rows_from_estimate"] == ["N1-x", "P5-z"]
    # 原键恢复成功并发布（检查点追加三行）→ 批 2 实际留锚
    _release_recovery_shard(d)
    res2 = t234_review_anchor.write_anchor(d, 2, COMMIT, anchor_root=root)
    assert Path(res2["anchor"]).name == "anchor-batch2-001.json"
    table = t234_review_anchor.build_resource_table(anchors_dir=adir)
    n1 = [r for r in table["rows"] if r["scenario"] == "N1-x"]
    assert len(n1) == 2  # 首败行不重复计数（批 1 旧行被批 2 补记覆盖）
    sts = sorted(r["attempt_status"] for r in n1)
    assert sts == ["failed", "ok"], sts  # 修前：只有 ['failed']
    ok_row = [r for r in n1 if r["attempt_status"] == "ok"][0]
    assert ok_row["wall_seconds"] == 2.5
    assert ok_row["row_source_anchor"] == "anchor-batch2-001.json"
    est = table["estimate"]
    assert est["first_segment_seconds"] == pytest.approx(2.5 * 4)
    assert est["worst_case_seconds"] == pytest.approx(2.5 * 4 + 2.5 * 500)
    assert est["estimate_rows"] == ["N1-x"]


# ---------------------------- 验收 4b-neg：四道 fail-closed 核的负例
#
# 独立评审（2026-12-03）的变异表：实现新增的连续性核、单调性核、多行 ok
# 拒、attempt_index 类型核在入库测试里没有负例——删掉任何一道都全绿
# （存活变异 M3／M4／M5／M8）。下面逐道补负例，另钉并集「同键后锚补记」
# （M7）与估算「取 ok 行、不取末行」（M10）。前两道核与类型核只住在
# anchors 路径（run_dir 路径的 attempt_index 由工具自产恒合法），负例一律
# 伪造锚：先由工具诚实留锚，再就地改写锚内 resource_rows。

_ATT2 = "shard-N1-x-stage1-fill-00000-00001-002.json"
_ATT3 = "shard-N1-x-stage1-fill-00000-00001-003.json"


def _append_attempt(d: Path, sid: str, *, ok: bool, wall: float,
                    name: str, error: str | None = None) -> str:
    """为情景 sid 再追加一条原键意图（keys=[0]）与一张 rep=0 尝试片的
    intent→attest→release 三行（ok=False：失败封存片，failed_reps=[0]；
    ok=True：成功片），并把片登记进 manifest。返回片摘要。"""
    if ok:
        payload, _plain = _make_shard(
            sid, 1, {"0": _rep_out(sid, "neg", [6, 5])},
            {"0": _ok_res(wall, 2222, 555)})
        keys, failed = [0], []
    else:
        payload, _plain = _make_shard(sid, 1, {}, {"0": {
            "wall_seconds": wall, "peak_tracemalloc_bytes": 11111,
            "output_bytes": 0, "status": "failed",
            "error": error or "RuntimeError('boom')"}}, failed=[0])
        keys, failed = [], [0]
    sha = _write_shard(d, payload, name)
    path = d / "checkpoint.jsonl"
    lines = [json.loads(x.decode("utf-8")) for x in _nonempty_lines(
        path.read_bytes())]
    _chain_append(lines, {"kind": "intent", "scenario": sid, "stage": 1,
                          "keys": [0]})
    _chain_append(lines, {"kind": "attest", "scenario": sid, "stage": 1,
                          "shard": name, "sha256": sha, "keys": keys,
                          "failed_keys": failed, "attempt_keys": [0]})
    _chain_append(lines, {"kind": "release", "shard": name, "sha256": sha})
    path.write_bytes(b"".join(_canon_line(o) + b"\n" for o in lines))
    mpath = d / "manifest.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    manifest["shards"][name] = {"sha256": sha}
    mpath.write_bytes(json.dumps(manifest, ensure_ascii=False,
                                 sort_keys=True, indent=1).encode("utf-8"))
    return sha


def _three_attempt_dir(base: Path) -> Path:
    """N1-x 三次尝试（首败 1.25 → 再败 1.75 → 成功 2.5，attempt_index
    0／1／2）的合成运行目录；P5-z 仍只有首败。"""
    d, _names = _build_recovery_run_dir(base)
    _append_attempt(d, "N1-x", ok=False, wall=1.75, name=_ATT2,
                    error="RuntimeError('boom-second')")
    _append_attempt(d, "N1-x", ok=True, wall=2.5, name=_ATT3)
    return d


def _anchor_rows(anchor_path: Path) -> list:
    return json.loads(anchor_path.read_text(encoding="utf-8"))["resource_rows"]


def _forge_anchor_rows(adir: Path, name: str, rows: list) -> None:
    """就地改写一份已留锚的 resource_rows（伪造锚；其余字段不动）。"""
    path = adir / name
    anchor = json.loads(path.read_text(encoding="utf-8"))
    anchor["resource_rows"] = rows
    path.write_bytes(_canon_line(anchor))


def _manifest_of(d: Path) -> dict:
    return json.loads((d / "manifest.json").read_text(encoding="utf-8"))


# 诚实行序号 → 伪造行序号；None＝抽掉该行
_REINDEX = {
    "gap": {0: 0, 1: None, 2: 2},          # 抽掉中间一次尝试
    "not-from-zero": {0: None, 1: 1, 2: None},  # 不自 0 起
    "gap-high": {0: 0, 1: 1, 2: 3},        # 末次跳号
}


@pytest.mark.parametrize("shape", sorted(_REINDEX))
def test_anchor_union_rejects_non_contiguous_attempts(tmp_path, shape):
    """【负例·连续性核】伪造锚里情景的 attempt_index 不自 0 连续即受控拒，
    消息点名锚文件与情景：抽掉中间一次 [0, 2]、不自 0 起 [1]、末次跳号
    [0, 1, 3]。移除该核则三形态都静默出表。"""
    remap = _REINDEX[shape]
    d = _three_attempt_dir(tmp_path / "r1")
    root = tmp_path / ANCHOR_ROOT_NAME
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    anchor_path = Path(res["anchor"])
    rows = _anchor_rows(anchor_path)
    n1 = [r for r in rows if r["scenario"] == "N1-x"]
    assert [r["attempt_index"] for r in n1] == [0, 1, 2]  # 诚实锚：连续
    forged = [r for r in rows if r["scenario"] != "N1-x"] + [
        dict(r, attempt_index=remap[r["attempt_index"]]) for r in n1
        if remap[r["attempt_index"]] is not None]
    forged_n1 = sorted(r["attempt_index"] for r in forged
                       if r["scenario"] == "N1-x")
    assert forged_n1 != list(range(len(forged_n1)))  # 伪造确已不连续
    _forge_anchor_rows(anchor_path.parent, anchor_path.name, forged)
    with pytest.raises(t234_review_anchor.ToolError) as ei:
        t234_review_anchor.build_resource_table(
            anchors_dir=anchor_path.parent)
    msg = str(ei.value)
    assert "attempt_index 不连续" in msg and "N1-x" in msg
    assert anchor_path.name in msg


@pytest.mark.parametrize("later", ["batch2-seq1", "batch2-seq2"])
def test_anchor_union_rejects_later_anchor_dropping_recorded_attempts(
        tmp_path, later):
    """【负例·单调性核】后批锚（或同批再留的下一序号锚）的尝试集少于先前
    锚已记录的尝试——成功行被抽掉、只剩首败行——即受控拒，消息点名锚文件、
    情景与两个尝试集；移除该核则并集静默沿用旧行、出表与诚实锚无异。"""
    d, _names = _build_recovery_run_dir(tmp_path / "r1")
    _release_recovery_shard(d)
    root = tmp_path / ANCHOR_ROOT_NAME
    t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    _append_new_batch_line(d)
    res2 = t234_review_anchor.write_anchor(d, 2, COMMIT, anchor_root=root)
    if later == "batch2-seq2":  # 同批重复留证另起序号、保留原锚
        res2 = t234_review_anchor.write_anchor(d, 2, COMMIT, anchor_root=root)
    anchor_path = Path(res2["anchor"])
    assert anchor_path.name == {"batch2-seq1": "anchor-batch2-001.json",
                                "batch2-seq2": "anchor-batch2-002.json"}[later]
    rows = _anchor_rows(anchor_path)
    forged = [r for r in rows if r.get("attempt_index") != 1]  # 抽掉成功行
    assert len(forged) == len(rows) - 1
    _forge_anchor_rows(anchor_path.parent, anchor_path.name, forged)
    with pytest.raises(t234_review_anchor.ToolError) as ei:
        t234_review_anchor.build_resource_table(
            anchors_dir=anchor_path.parent)
    msg = str(ei.value)
    assert "少于先前锚" in msg and "N1-x" in msg
    assert anchor_path.name in msg
    assert "[0]" in msg and "[0, 1]" in msg  # 当前后者、先前前者


@pytest.mark.parametrize("via", ["run_dir", "anchors"])
def test_resource_table_rejects_multiple_ok_attempts(tmp_path, via):
    """【负例·多行 ok 拒】同一情景出现多于一行 attempt_status=ok 即受控拒，
    消息点名情景、行数与各源片名；run_dir 与 anchors 两路径一致。改为静默
    取首行则不拒。anchors 路径的锚取自工具在只有一行 ok 时所留，再把第三
    次尝试（成功）的行并入——不依赖 write 对多行 ok 的取舍（评审 N5 待裁）。"""
    d, _names = _build_recovery_run_dir(tmp_path / "r1")
    name_b, _sha_b = _release_recovery_shard(d)
    root = tmp_path / ANCHOR_ROOT_NAME
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    _append_attempt(d, "N1-x", ok=True, wall=3.0, name=_ATT3)
    rows3 = t234_review_anchor.collect_resource_rows(d, _manifest_of(d))
    assert [(r["scenario"], r["attempt_status"], r["attempt_index"])
            for r in rows3[:3]] == [("N1-x", "failed", 0),
                                    ("N1-x", "ok", 1), ("N1-x", "ok", 2)]
    if via == "run_dir":
        kwargs = {"run_dir": d}
    else:
        anchor_path = Path(res["anchor"])
        _forge_anchor_rows(anchor_path.parent, anchor_path.name, rows3)
        kwargs = {"anchors_dir": anchor_path.parent}
    with pytest.raises(t234_review_anchor.ToolError) as ei:
        t234_review_anchor.build_resource_table(**kwargs)
    msg = str(ei.value)
    assert "N1-x" in msg and "2 行" in msg
    assert name_b in msg and _ATT3 in msg


_BAD_INDEX = [
    ("ok", "1"),    # 字符串
    ("ok", 1.0),    # 浮点（与 1 同值）
    ("ok", -1),     # 负数
    ("ok", True),   # 布尔（与 1 同值）
    ("ok", False),  # 布尔（与 0 同值）
    ("ok", None),   # null
    ("failed", "x"),
]


@pytest.mark.parametrize("which,bad", _BAD_INDEX,
                         ids=["ok-str", "ok-float", "ok-negative", "ok-true",
                              "ok-false", "ok-null", "failed-str"])
def test_anchor_union_rejects_bad_attempt_index_type(tmp_path, which, bad):
    """【负例·类型核】锚内资源行的 attempt_index 不是非负整数（字符串、
    浮点、负数、布尔、null；成功行与失败行各取）即受控拒，消息点名锚文件
    与原值。移除该核则同值形态静默并入、其余以别的拒点或不受控的异常收场
    ——都不是本核的受控拒。"""
    d, _names = _build_recovery_run_dir(tmp_path / "r1")
    _release_recovery_shard(d)
    root = tmp_path / ANCHOR_ROOT_NAME
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    anchor_path = Path(res["anchor"])
    rows = _anchor_rows(anchor_path)
    target = [r for r in rows
              if r["scenario"] == "N1-x" and r["attempt_status"] == which]
    assert len(target) == 1
    target[0]["attempt_index"] = bad
    _forge_anchor_rows(anchor_path.parent, anchor_path.name, rows)
    with pytest.raises(t234_review_anchor.ToolError) as ei:
        t234_review_anchor.build_resource_table(
            anchors_dir=anchor_path.parent)
    msg = str(ei.value)
    assert "attempt_index 非法" in msg and repr(bad) in msg
    assert anchor_path.name in msg


def test_anchor_union_later_anchor_reattributes_unchanged_ok_rows(tmp_path):
    """【负例·并集补记】同键（情景, attempt_index）一律按（批, 序号）后者为
    准：内容未变的 ok 行也由后批锚补记（溯源到后批锚），不只是失败后恢复
    的行；并集各行与 run_dir 实时取行逐字段相同（只多 row_source_anchor）。"""
    d = build_run_dir(tmp_path / "r1")
    root = tmp_path / ANCHOR_ROOT_NAME
    t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    _append_new_batch_line(d)
    res2 = t234_review_anchor.write_anchor(d, 2, COMMIT, anchor_root=root)
    assert Path(res2["anchor"]).name == "anchor-batch2-001.json"
    table = t234_review_anchor.build_resource_table(
        anchors_dir=Path(res2["anchor"]).parent)
    assert {r["row_source_anchor"] for r in table["rows"]} == \
        {"anchor-batch2-001.json"}
    live = {(r["scenario"], r.get("attempt_index", 0)): r
            for r in t234_review_anchor.collect_resource_rows(
                d, _manifest_of(d))}
    assert sorted((k[0], v["attempt_status"], v["wall_seconds"])
                  for k, v in live.items()) == [
        ("A9-d", "sealed_stop", 0.4), ("N1-x", "ok", 1.25),
        ("N2-y", "ok", 2.5), ("P5-z", "failed", 0.5)]
    assert len(table["rows"]) == len(live) == 4
    for r in table["rows"]:
        key = (r["scenario"], r.get("attempt_index", 0))
        assert {k: v for k, v in r.items() if k != "row_source_anchor"} == \
            live[key]


def test_resource_table_estimate_takes_ok_row_not_last_row(tmp_path):
    """【负例·估算取行】估算取该情景的 ok 行，而不是该情景的末行：合成
    「成功片先于失败片发布」的乱序形态（链序 0=ok、1=failed）时首段仍 =
    ok 片实测 × n_stage1。乱序对诚实写端不可达（已完成键不得重跑）、工具
    现行口径是不拒——是否改为受控拒属待裁项（评审 N10），裁为拒时本例
    改为拒断言。"""
    d = build_run_dir(tmp_path / "r1", released=("N1-x",))
    _append_attempt(d, "N1-x", ok=False, wall=99.0,
                    name="shard-N1-x-stage1-fill-00000-00001-001.json")
    rows = t234_review_anchor.collect_resource_rows(d, _manifest_of(d))
    assert [(r["scenario"], r["attempt_status"], r["attempt_index"])
            for r in rows] == [("N1-x", "ok", 0), ("N1-x", "failed", 1)]
    table = t234_review_anchor.build_resource_table(run_dir=d)
    est = table["estimate"]
    assert est["first_segment_seconds"] == pytest.approx(1.25 * 4)  # 非 99.0×4
    assert est["worst_case_seconds"] == pytest.approx(1.25 * 4 + 1.25 * 500)
    assert est["estimate_rows"] == ["N1-x"]
    assert est["excluded_rows_from_estimate"] == []


# ------------------------------------------------- 验收 4c：真实写端贯通
#
# 裁决 (d) 验收链的端到端：两片均由 T234 真实写端产出（runner 的真实 rep
# 计算与封存、run_fixed 的真实 intent/attest/release 追加），锚工具 write
# 落到隔离的 LOCALAPPDATA 缺省锚根，resource-table 从锚出表。
#
# 写端两项硬前置（裁决十三 (i) 规范行字节、(ii) manifest 登记驱动哈希）
# 未落地期间的测试侧桥接（不改写端代码，(i)(ii) 落地后均为幂等空操作）：
# ① 检查点行规范化落盘——prev 链本就按规范字节计算，重序列化不改任何行
#   内容；② manifest 补登记 code_hashes["run_fixed.py"]（提取文件原字节
#   SHA-256，与 git blob 内容字节同值）；③ D2 行经写端 `_append_d2_rows`
#   以批 3 产出（批 3 无新增 D2 条件，rows={} 是写端契约内的合法空行）。

def _t234_module_names() -> list:
    """``sys.modules`` 里 ``t234`` 包及其子模块的条目名（``t234``、``t234.*``）。"""
    return sorted(n for n in sys.modules
                  if n == "t234" or n.startswith("t234."))


@pytest.fixture
def isolated_t234_modules():
    """隔离 ``t234`` 包的导入（独立评审阻断 B1 的闭合）。

    端到端用例把从钉住提交提取到临时目录的 ``t234.*`` 导入 ``sys.modules``；
    ``monkeypatch.delitem`` 的撤销只复原被删的旧条目，新导入的不复原。写端
    线合入后的同会话里，排在其后的 ``tests/test_t234_runner.py`` 进程内
    ``from t234 import run_fixed`` 会拿到钉住的旧驱动（假红）。

    进入时快照 ``sys.modules`` 里 ``t234`` 与 ``t234.*`` 条目及 ``sys.path``；
    退出时删除新增条目、复原被删／被换的条目、``sys.path`` 原样复原。随后
    核对：仍有残留（新增条目未清、原有条目未复原、``sys.path`` 不等）即
    报错——pytest 记 teardown error。清理与核对分开写：清理被移除时由核对
    报错。"""
    modules_before = {n: sys.modules[n] for n in _t234_module_names()}
    path_before = list(sys.path)
    yield
    for name in _t234_module_names():
        if name not in modules_before:
            del sys.modules[name]
    sys.modules.update(modules_before)
    sys.path[:] = path_before
    left = [n for n in _t234_module_names()
            if sys.modules[n] is not modules_before.get(n)]
    lost = [n for n in modules_before if n not in sys.modules]
    if left or lost or sys.path != path_before:
        raise AssertionError(
            f"t234 模块隔离未复原：残留 {left}、丢失 {lost}、"
            f"sys.path {'有' if sys.path != path_before else '无'}改动")


E2E_WRITER_PIN = "9ef6f1aa5c453774c6e2b6348bff9372d0e63912"
E2E_COMMIT = "e2e0" * 10
E2E_RUN_ID = "anchor-d-e2e"
E2E_SIG = "a1" * 32
E2E_WRITER_FILES = (
    "scripts/research/t234/__init__.py",
    "scripts/research/t234/calendar.py",
    "scripts/research/t234/gates.py",
    "scripts/research/t234/generator.py",
    "scripts/research/t234/matcher.py",
    "scripts/research/t234/runner.py",
    "scripts/research/t234/run_fixed.py",
    "scripts/research/t234/stats.py",
    "docs/research/t234-synthetic-prestudy-plan-2026-12-01.md",
    "src/mt5quant/validation/prob_mode.py",
)


def _extract_pinned_writer(base: Path) -> Path:
    """从钉住的写端提交按 `git show <pin>:<路径>` 原始字节提取源码树到隔
    离目录（本仓库工作树在写端合入前无 scripts/research/t234/）。"""
    for rel in E2E_WRITER_FILES:
        out = subprocess.run(["git", "show", f"{E2E_WRITER_PIN}:{rel}"],
                             capture_output=True, cwd=str(REPO_ROOT))
        if out.returncode != 0:
            raise RuntimeError(
                f"无法从钉住的写端提交提取 {rel}（真实写端贯通测试的依赖；"
                f"git show {E2E_WRITER_PIN[:12]} 不可达）："
                f"{out.stderr.decode('utf-8', 'replace')[:200]}")
        dst = base / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(out.stdout)
    return base


def _e2e_run_one_round(fixed_mod, runner_mod, run_dir: Path, keys: list,
                       failing: bool) -> None:
    """一轮真实写端「意图→补算→认领→发布」（run_fixed.run_batch 逐块同序）；
    failing=True 时只向 rep 注入失败，封存/资源/检查点行仍是写端真实代码。"""
    real = runner_mod.run_scenario_rep
    if failing:
        def flaky(sid, rep):
            if rep == 0:
                raise RuntimeError("boom-first")
            return real(sid, rep)
        runner_mod.run_scenario_rep = flaky
    try:
        fixed_mod._append_intent(run_dir, "S-3", 1, keys)
        runner_mod.fill_missing(run_dir, "S-3", 1, missing=keys)
        fixed_mod._append_attest(
            run_dir, fixed_mod._attest_entries(run_dir, "S-3", 1, keys))
        fixed_mod._append_checkpoint(
            run_dir,
            fixed_mod._release_entries_for_intent(run_dir, "S-3", 1, keys))
    finally:
        runner_mod.run_scenario_rep = real


def test_resource_recovery_e2e_first_fail_then_original_key_success(
        tmp_path, monkeypatch, isolated_t234_modules):
    """【父版红/实现后绿】裁决 (d) 贯通验收：同一追加式检查点上「首败 →
    原键成功 → 实际留锚 → 从锚出表」。真实写端产出两片（首片 rep=0 失败、
    原键恢复成功，六行检查点）；write 落到隔离 LOCALAPPDATA 的缺省锚根；
    从锚出表核对：首败与成功两份来源片名、摘要、资源都在，完整 rep 恰计
    一次（首段 = 恢复片 rep=0 实测 × n_stage1，首败不进估算），估算含首段
    与最坏两段；恢复前出表与修前相同；批 1 锚在检查点增长后仍 check 通过。

    模块隔离（评审 B1）：``t234*`` 条目与 ``sys.path`` 的复原由
    ``isolated_t234_modules`` 夹具负责——本例新导入的条目不得残留到同会话
    的后续用例（写端线合入后 ``tests/test_t234_runner.py`` 进程内
    ``from t234 import run_fixed`` 须拿到仓库现行驱动）。"""
    lad = tmp_path / "lad"  # 隔离 LOCALAPPDATA（绝不触真实 %LOCALAPPDATA%）
    monkeypatch.setenv("LOCALAPPDATA", str(lad))
    wrepo = _extract_pinned_writer(tmp_path / "writer_repo")
    # 提取树置于搜索路径首；既有 t234* 条目先删，保证下面导入的是提取树
    # （被删条目由夹具在退出时复原）
    sys.path.insert(0, str(wrepo / "scripts" / "research"))
    for stale in _t234_module_names():
        del sys.modules[stale]
    from t234 import runner as t234runner  # noqa: E402
    from t234 import run_fixed as t234fixed  # noqa: E402
    from t234 import stats as t234stats  # noqa: E402

    # 哈希来源桥接：隔离目录无 git 对象，写端 git_blob_sha256 以提取文件
    # 原字节 SHA-256 替代（git cat-file blob 对 LF 内容同值语义）
    monkeypatch.setattr(
        t234stats, "git_blob_sha256",
        lambda rel: hashlib.sha256((wrepo / rel).read_bytes()).hexdigest())

    run_dir = tmp_path / "runs" / f"{E2E_COMMIT}-{E2E_RUN_ID}"
    run_dir.mkdir(parents=True)

    def bridge() -> None:
        """批末 manifest（真实 build_manifest）+ 驱动哈希登记 + 检查点行
        规范化落盘；D2 行经写端函数以批 3 产出（幂等）。"""
        man = t234runner.build_manifest(run_dir, commit=E2E_COMMIT,
                                        run_id=E2E_RUN_ID,
                                        signature_sha256=E2E_SIG)
        man.setdefault("code_hashes", {})["run_fixed.py"] = _sha(
            (wrepo / "scripts/research/t234/run_fixed.py").read_bytes())
        t234runner.write_manifest(run_dir, man)
        cp = run_dir / "checkpoint.jsonl"
        cp.write_bytes(b"".join(
            _canon_line(json.loads(x.decode("utf-8"))) + b"\n"
            for x in _nonempty_lines(cp.read_bytes())))
        t234fixed._append_d2_rows(run_dir, 3, {})

    # —— 首败：真实写端产出首片（rep=0 失败被封存，rep=1 成功）——
    _e2e_run_one_round(t234fixed, t234runner, run_dir, [0, 1], failing=True)
    with pytest.raises(RuntimeError, match="核账缺已完成键"):
        t234fixed._check_inventories(run_dir, "S-3", 1, [0, 1])  # 驱动中止点
    shards1 = t234runner.list_shards(run_dir, "S-3", 1)
    assert len(shards1) == 1
    sh_a = t234runner.load_shard(shards1[0])
    assert sh_a["meta"]["failed_reps"] == [0]
    assert sh_a["meta"]["resources"]["0"]["status"] == "failed"
    wall_fail = sh_a["meta"]["resources"]["0"]["wall_seconds"]
    bridge()
    # —— 恢复前对照（只有首败）：从锚出表与修前相同 ——
    res1 = t234_review_anchor.write_anchor(run_dir, 1, E2E_COMMIT)
    adir = lad / "T234" / "review-anchors" / f"{E2E_COMMIT}-{E2E_RUN_ID}"
    assert Path(res1["anchor"]) == adir / "anchor-batch1-001.json"
    pre = t234_review_anchor.build_resource_table(anchors_dir=adir)
    assert len(pre["rows"]) == 1
    row_a = pre["rows"][0]
    assert row_a["scenario"] == "S-3"
    assert row_a["attempt_status"] == "failed"
    assert row_a["source_shard"] == shards1[0].name
    assert row_a["source_sha256"] == sh_a["sha256"]
    assert row_a["wall_seconds"] == wall_fail
    assert "attempt_index" not in row_a
    assert pre["estimate"]["first_segment_seconds"] == 0.0
    assert pre["estimate"]["excluded_rows_from_estimate"] == ["S-3"]
    # —— 原键成功：真实写端原键补算（第二条合法意图，keys=[0]）——
    _e2e_run_one_round(t234fixed, t234runner, run_dir, [0], failing=False)
    cp_lines = _nonempty_lines((run_dir / "checkpoint.jsonl").read_bytes())
    assert len(cp_lines) == 6  # 六行检查点：两条合法意图 × intent/attest/release
    kinds = [json.loads(x.decode("utf-8"))["kind"] for x in cp_lines]
    assert kinds == ["intent", "attest", "release"] * 2
    shards2 = t234runner.list_shards(run_dir, "S-3", 1)
    assert len(shards2) == 2
    sh_b_path = [p for p in shards2 if p.name != shards1[0].name]
    assert len(sh_b_path) == 1
    sh_b = t234runner.load_shard(sh_b_path[0])
    assert sorted(int(k) for k in sh_b["records"]) == [0]
    wall_ok = sh_b["meta"]["resources"]["0"]["wall_seconds"]
    assert wall_ok > 0
    bridge()
    # —— 实际留锚（批 2）→ 从锚出表 ——
    res2 = t234_review_anchor.write_anchor(run_dir, 2, E2E_COMMIT)
    anchor2 = json.loads(Path(res2["anchor"]).read_text(encoding="utf-8"))
    rows = anchor2["resource_rows"]
    sts = [r["attempt_status"] for r in rows]
    assert sts == ["failed", "ok"], sts  # 修前：['failed']
    assert [r.get("attempt_index") for r in rows] == [0, 1]
    assert rows[0]["source_shard"] == shards1[0].name
    assert rows[0]["wall_seconds"] == wall_fail
    assert rows[1]["source_shard"] == sh_b_path[0].name
    assert rows[1]["source_sha256"] == sh_b["sha256"]
    assert rows[1]["wall_seconds"] == wall_ok
    table = t234_review_anchor.build_resource_table(anchors_dir=adir)
    assert table["n_expected"] == 73  # 真实注册表全集
    assert len(table["missing_scenarios"]) == 72
    s3 = [r for r in table["rows"] if r["scenario"] == "S-3"]
    assert [r["attempt_status"] for r in s3] == ["failed", "ok"]
    assert all(r["row_source_anchor"] == "anchor-batch2-001.json" for r in s3)
    est = table["estimate"]
    n_stage1 = json.loads(
        (run_dir / "manifest.json").read_text(encoding="utf-8")
    )["conditions"]["S-3"]["n_stage1"]
    assert n_stage1 == 500  # 真实注册表：负对照首段 500（codex 的放大基数）
    assert est["first_segment_seconds"] == pytest.approx(wall_ok * n_stage1)
    assert est["estimate_rows"] == ["S-3"]
    assert "S-3" not in est["excluded_rows_from_estimate"]
    assert est["worst_case_seconds"] == pytest.approx(
        est["first_segment_seconds"])  # S-3 无追加路径（stage2_reps 空）
    # 两份锚对增长后的运行目录均 check 通过（前缀未变）
    assert t234_review_anchor.check_anchor(
        run_dir, Path(res1["anchor"]))["verdict"] == "pass"
    assert t234_review_anchor.check_anchor(
        run_dir, Path(res2["anchor"]))["verdict"] == "pass"


@pytest.fixture
def _preloaded_t234_entry():
    """夹具自测的外层种子：按参数序先于 ``isolated_t234_modules`` 进入、晚于
    它退出——退出段核对复原结果，随后自清（种子不得越出本例存活）。"""
    sentinel = types.ModuleType("t234._b1_sentinel")
    sys.modules[sentinel.__name__] = sentinel
    path_before = list(sys.path)
    yield sentinel
    try:
        assert sys.modules.get("t234._b1_sentinel") is sentinel  # 被删的复原
        assert "t234._b1_added" not in sys.modules  # 新增的删除
        assert sys.path == path_before  # sys.path 复原
    finally:
        sys.modules.pop("t234._b1_sentinel", None)


def test_isolated_t234_modules_fixture_restores_state(
        _preloaded_t234_entry, isolated_t234_modules):
    """【B1】夹具自测：用例内删掉既有 ``t234.*`` 条目、新增条目、改
    ``sys.path``，退出后三者复原（核对在外层种子夹具的退出段——它晚于被测
    夹具退出）。"""
    assert sys.modules["t234._b1_sentinel"] is _preloaded_t234_entry
    del sys.modules["t234._b1_sentinel"]
    sys.modules["t234._b1_added"] = types.ModuleType("t234._b1_added")
    sys.path.insert(0, "b1-fixture-selftest-no-such-dir")
    assert "t234._b1_sentinel" not in sys.modules  # 确已删掉，待夹具复原


# ------------------------------------------------------------- 验收 5：边界


def test_all_writes_confined_to_anchor_root(tmp_path):
    """【父版红/实现后绿】三个子命令的全部写入只落在锚根之下；运行目录与
    临时树其它位置一个字节不写（含 mtime）。"""
    base = tmp_path / "base"
    d = build_run_dir(base / "run")
    root = base / ANCHOR_ROOT_NAME
    before = _snapshot_tree(base)
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    mid = _snapshot_tree(base)
    added = set(mid) - set(before)
    assert added and all(x.startswith(ANCHOR_ROOT_NAME + "/") for x in added)
    anchor = Path(res["anchor"])
    t234_review_anchor.check_anchor(d, anchor)
    t234_review_anchor.build_resource_table(run_dir=d)
    t234_review_anchor.build_resource_table(anchors_dir=anchor.parent)
    after = _snapshot_tree(base)
    added2 = set(after) - set(mid)
    assert not added2  # check / resource-table 零写入
    run_prefix = f"run/{COMMIT}-{RUN_ID}/"
    for key, val in before.items():
        if key.startswith(run_prefix):
            assert after[key] == val  # 运行目录字节与 mtime 不变


def test_default_anchor_root_from_localappdata(tmp_path, monkeypatch):
    """【父版红/实现后绿】缺省锚根 = %LOCALAPPDATA%\\T234\\review-anchors；
    缺 LOCALAPPDATA 受控拒绝（不退临时目录）。测试以临时目录覆盖环境。"""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lad"))
    assert t234_review_anchor.default_anchor_root() == \
        tmp_path / "lad" / "T234" / "review-anchors"
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    with pytest.raises(t234_review_anchor.ToolError, match="LOCALAPPDATA"):
        t234_review_anchor.default_anchor_root()


# ------------------------------------------------------------------- CLI


def test_cli_exit_codes_and_outputs(tmp_path):
    """【父版红/实现后绿】CLI：write 退出码 0 并打印摘要；check 判定失败
    退出码 2 且点名不成立项；拒绝面退出码 2、stderr 带 REJECT；resource-table
    打印规范 JSON 与其 SHA-256（哈希可独立复算）。"""
    d = build_run_dir(tmp_path / "run")
    root = tmp_path / ANCHOR_ROOT_NAME
    py = sys.executable
    tool = str(TOOL_PATH)

    def run(*args):
        return subprocess.run([py, tool, *args], capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              cwd=str(tmp_path), timeout=120)

    p = run("write", "--run-dir", str(d), "--batch", "1",
            "--run-commit", COMMIT, "--anchor-root", str(root))
    assert p.returncode == 0, p.stderr
    summary = json.loads(p.stdout.strip().splitlines()[-1])
    anchor = summary["anchor"]
    p = run("check", "--run-dir", str(d), "--anchor", anchor)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout.strip())["verdict"] == "pass"
    _append_new_batch_line(d)
    p = run("check", "--run-dir", str(d), "--anchor", anchor)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout.strip())["verdict"] == "pass"
    # 篡改检查点前缀 → 退出码 2、点名旧链前缀
    path = d / "checkpoint.jsonl"
    raw = path.read_bytes()
    path.write_bytes(raw.replace(b'"intent"', b'"intENt"', 1))
    p = run("check", "--run-dir", str(d), "--anchor", anchor)
    assert p.returncode == 2
    assert "旧链前缀" in p.stdout
    path.write_bytes(raw)
    # 拒绝面：坏的 run-commit → 退出码 2、REJECT 前缀
    p = run("write", "--run-dir", str(d), "--batch", "1",
            "--run-commit", "nothex", "--anchor-root", str(root))
    assert p.returncode == 2 and "REJECT" in p.stderr
    # resource-table：规范 JSON + SHA-256 可复算
    p = run("resource-table", "--run-dir", str(d))
    assert p.returncode == 0
    out = p.stdout.strip().splitlines()
    table_bytes = out[0].encode("utf-8")
    table = json.loads(out[0])
    assert table_bytes == _canon_line(table)
    assert out[-1].startswith("sha256: ")
    assert out[-1].split("sha256: ", 1)[1] == _sha(table_bytes)
    assert table["n_expected"] == 4
