"""B2 迭代线的试次台账（JSONL，**不是正式台账**）。

正式台账是 mt5quant.research.ledger 的 SQLite 哈希链库，研究线之外的迭代
探索不往里写；本模块把"每一个被评估的配置"记成工作树里的一份 JSONL
（docs/research/b2/trials-<日期>.jsonl），供裁决方审阅，数字可由脚本复现。

记录种类（kind）：
- ``observed_in_sample``：**"看过就算看过"**（codex 研究线裁决）——在开发段上
  算过真实绩效数字之前先写一条：谁、代码版本（分支 + 提交 + 是否脏树）、
  品种、日期段、将要看到的指标。每一轮开头追加一条，不动旧行；
- ``holdout_access``：留出段被显式读取时的留痕（先写记录、后返回数据）；
- ``trial``：一次被评估的配置（策略族 × 参数 × 状态模型 × 选择规则 × 成本
  口径）——配置哈希、评估窗口、样本外净值/夏普/最大回撤/换手/点差成本/
  逐年收益、敏感性；``trial`` 行数受 ``max_trials`` 硬约束，超出即拒绝。

纪律：
- 只追加，不改写旧行；每行带 ``seq`` / ``prev_hash`` / ``row_hash`` 哈希链
  （row_hash = sha256(规范化 JSON(去掉 row_hash 的整行))），``verify()`` 核对；
- 文件里不写账号、服务器名、本机绝对路径：``data_root`` 只记研究库的内容
  指纹（开发段 data_sha256、行数、首尾时刻），不记路径；
- 规范化 JSON：sort_keys + 紧致分隔符 + ensure_ascii=False，配置哈希
  ``config_hash`` 同一算法，任何等价 dict 同哈希。
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

DEFAULT_MAX_TRIALS = 200
KINDS = ("observed_in_sample", "holdout_access", "trial")
_HASH_KEYS = ("prev_hash", "row_hash")


class TrialBudgetExceededError(RuntimeError):
    """trial 行数将达到 max_trials：预算用尽，再评估即拒绝（不许静默超额）。"""


class LedgerTamperedError(RuntimeError):
    """哈希链核对失败：有行被改写、删除或插入。"""


def canonical_json(payload) -> str:
    """规范化 JSON（sort_keys + 紧致分隔符）——配置哈希与行哈希同一算法。"""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"),
                      allow_nan=False, default=_json_default)


def _json_default(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"台账记录里有不可 JSON 化的对象：{type(obj).__name__}")


def config_hash(config: dict) -> str:
    """配置哈希：sha256(规范化 JSON(config))，前 16 位十六进制。"""
    return hashlib.sha256(canonical_json(config).encode("utf-8")).hexdigest()[:16]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TrialLedger:
    """JSONL 试次台账：只追加、哈希链、trial 预算硬上限。"""

    def __init__(self, path: str, *, max_trials: int = DEFAULT_MAX_TRIALS,
                 create: bool = True):
        if int(max_trials) < 0:
            raise ValueError(f"max_trials 须为非负整数，收到 {max_trials!r}")
        self.path = str(path)
        self.max_trials = int(max_trials)
        exists = os.path.exists(self.path)
        if not exists and not create:
            raise FileNotFoundError(f"试次台账不存在：{self.path}")
        if exists:
            self.verify()          # 打开即核对：已损坏的台账不得续写
        self._rows = self._read()

    # ---- 读 ----
    def _read(self) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        rows = []
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def rows(self, kind: str | None = None) -> list[dict]:
        """全部行（或某一 kind 的行）的深拷贝——调用方改动不影响台账。"""
        sel = self._rows if kind is None else [r for r in self._rows
                                               if r.get("kind") == kind]
        return json.loads(json.dumps(sel))

    def count(self, kind: str = "trial") -> int:
        return sum(1 for r in self._rows if r.get("kind") == kind)

    def remaining(self) -> int:
        return max(0, self.max_trials - self.count("trial"))

    def verify(self) -> int:
        """核对哈希链与 seq 连续性，返回行数；任何一处不符即 LedgerTamperedError。"""
        rows = self._read()
        prev = ""
        for i, row in enumerate(rows, start=1):
            if row.get("seq") != i:
                raise LedgerTamperedError(
                    f"第 {i} 行 seq={row.get('seq')!r} 不连续（有行被删除或插入）")
            if row.get("prev_hash", "") != prev:
                raise LedgerTamperedError(f"第 {i} 行 prev_hash 与上一行 row_hash 不接")
            body = {k: v for k, v in row.items() if k != "row_hash"}
            digest = hashlib.sha256(
                canonical_json(body).encode("utf-8")).hexdigest()
            if digest != row.get("row_hash"):
                raise LedgerTamperedError(f"第 {i} 行 row_hash 与内容不符（行被改写）")
            prev = digest
        return len(rows)

    # ---- 写 ----
    def append(self, record: dict) -> dict:
        """追加一行并返回写入的行（含 seq/prev_hash/row_hash/written_at_utc）。

        kind 必须是 KINDS 之一；kind="trial" 在预算用尽时拒绝
        （TrialBudgetExceededError）。原子性：单行 write + flush + fsync。
        """
        kind = record.get("kind")
        if kind not in KINDS:
            raise ValueError(f"记录 kind 必须是 {KINDS} 之一，收到 {kind!r}")
        if kind == "trial" and self.remaining() <= 0:
            raise TrialBudgetExceededError(
                f"试次预算用尽：trial 行数已达上限 {self.max_trials}，拒绝再评估")
        for k in _HASH_KEYS + ("seq", "written_at_utc"):
            if k in record:
                raise ValueError(f"记录不得自带 {k}（由台账赋值）")
        prev = self._rows[-1]["row_hash"] if self._rows else ""
        row = {"seq": len(self._rows) + 1, "prev_hash": prev,
               "written_at_utc": _now_iso(), **record}
        row["row_hash"] = hashlib.sha256(
            canonical_json(row).encode("utf-8")).hexdigest()
        d = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(d, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(canonical_json(row) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._rows.append(row)
        return dict(row)

    def append_observed_in_sample(self, *, who: str, version: dict, symbol: str,
                                  segment: str, metrics: list[str],
                                  note: str = "") -> dict:
        """按"看过就算看过"规则登记一次开发段观察（在算任何数字之前调用）。"""
        if not (who and symbol and segment and metrics):
            raise ValueError("observed_in_sample 记录缺必填项（who/symbol/"
                             "segment/metrics）")
        return self.append({"kind": "observed_in_sample", "who": who,
                            "code_version": dict(version), "symbol": symbol,
                            "segment": segment, "metrics_seen": list(metrics),
                            "note": note})
