"""B2 迭代线的**影子台账**（JSONL）——只用于合成彩排与测试，不是正式台账。

正式台账是 mt5quant.research.ledger 的 SQLite 哈希链库；真实历史上的运行必须
经 official.py 的适配层走正式台账的 ``reserve_trial``。本模块实现同一套
``TrialGate`` 接口的影子版（裁决三 D 的纪律在影子台账里同样成立）：

- **预算落盘、调用方改不了**：新建时第一行是 header（round_id、max_trials、
  协议版本）；之后每次打开都从 header 读预算，调用方传了不同的 max_trials 或
  round_id 即拒绝——改预算要新台账（评审 R4）。
- **计算前占位**：``reserve(trial_key)`` 在任何计算之前写 trial_reserve 行；
  阶段机与正式台账相同：started → reached_primary → completed | failed；
  voided 仅自 started（未达主检验的取消）。同身份重试幂等、不占新名额；
  预算用尽即拒。本轮已用 = 非 voided 的占位数。
- **留出段整项研究只能领取一次**：``claim_holdout(identity)`` 对同一留出数据
  身份只发一次凭证；第二次领取即拒绝，不论第一次是 revealed 还是 failed
  （失败也计用）。只记领取，不占用 G5 的任何额度（裁决三 D）。
行数说明（D71）：本模块略超 300 行，多出的是模块文档（预算落盘、阶段机、领取一次语义、
无密钥哈希链的边界都要写明）与按记录种类拆开的小方法，没有可以拆出去的独立职责。

- 只追加、哈希链（row_hash = sha256(规范化 JSON(去掉 row_hash 的整行)))、
  ``verify()`` 核对。无密钥哈希链防的是局部损坏与无心改动；尾部截断和整段
  重算要靠链外锚（评审 S2），影子台账只承担前者。
- 记录里不写账号、服务器名、本机绝对路径。

既往探索台账（aee36de 的 docs/research/b2/trials-2026-11-30.jsonl）没有 header：
只能以只读方式打开（verify / rows），任何写入都被拒绝。
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

from mt5quant.research.iterate.data import (
    CLAIM_DONE,
    CLAIM_OPEN,
    HoldoutAlreadyClaimedError,
    HoldoutAccessError,
    HoldoutClaim,
)

PROTOCOL = "b2-shadow-v1"
KINDS = ("header", "observed_in_sample", "holdout_claim", "holdout_result",
         "trial_reserve", "trial_stage", "trial")
STAGES = ("started", "reached_primary", "completed", "failed", "voided")
FORWARD = {"started": ("reached_primary", "voided"),
           "reached_primary": ("completed", "failed"),
           "completed": (), "failed": (), "voided": ()}
_HASH_KEYS = ("prev_hash", "row_hash")


class LedgerBudgetError(RuntimeError):
    """预算或轮次与台账 header 不符，或对无 header 的既往台账写入。"""


class TrialBudgetExceededError(RuntimeError):
    """本轮已用试次达到 header 里的预算：再占位即拒绝。"""


class LedgerTamperedError(RuntimeError):
    """哈希链核对失败：有行被改写、删除或插入。"""


class ReservationError(RuntimeError):
    """占位不存在或阶段推进方向不合法。"""


def canonical_json(payload) -> str:
    """规范化 JSON（sort_keys + 紧致分隔符）——配置哈希与行哈希同一算法。"""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False, default=_json_default)


def _json_default(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"台账记录里有不可 JSON 化的对象：{type(obj).__name__}")


def config_hash(config) -> str:
    """配置哈希：sha256(规范化 JSON(config))，前 16 位十六进制。"""
    return hashlib.sha256(canonical_json(config).encode("utf-8")).hexdigest()[:16]


def full_hash(payload) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ShadowTrialLedger:
    """影子台账（JSONL）：实现 TrialGate 接口。"""

    ledger_kind = "shadow-jsonl"

    def __init__(self, path: str, *, round_id: str | None = None,
                 max_trials: int | None = None, create: bool = True,
                 actor: str = "b2-shadow"):
        self.path = str(path)
        self.actor = str(actor)
        exists = os.path.exists(self.path)
        if not exists and not create:
            raise FileNotFoundError(f"影子台账不存在：{self.path}")
        self._rows: list[dict] = []
        if exists:
            self._rows = self._read()
            self.verify()
        header = self.header
        if header is None:
            if self._rows:                      # 既往探索台账：只读
                self._round_id, self._budget = None, None
            else:                               # 空文件：视同新建
                self._start(round_id, max_trials)
        else:
            self._round_id = header["round_id"]
            self._budget = int(header["max_trials"])
            if (max_trials is not None and int(max_trials) != self._budget) or \
                    (round_id is not None and round_id != self._round_id):
                raise LedgerBudgetError(
                    "预算与轮次写在台账 header 里，调用方改不了：header 为 "
                    f"round_id={self._round_id} max_trials={self._budget}——"
                    "要改预算请新建台账（新的轮次）")

    def _start(self, round_id, max_trials) -> None:
        if isinstance(max_trials, bool) or not isinstance(max_trials, int) \
                or max_trials <= 0:
            raise ValueError("新建影子台账必须给出正整数预算 max_trials")
        if not round_id or not isinstance(round_id, str):
            raise ValueError("新建影子台账必须给出 round_id")
        self._rows = []
        self._append({"kind": "header", "round_id": round_id,
                      "max_trials": int(max_trials), "protocol": PROTOCOL},
                     allow_unheadered=True)
        self._round_id, self._budget = round_id, int(max_trials)

    # ---- 读写与链 ----
    def _read(self) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    @property
    def header(self) -> dict | None:
        first = self._rows[0] if self._rows else None
        return first if first and first.get("kind") == "header" else None

    @property
    def round_id(self) -> str | None:
        return self._round_id

    def rows(self, kind: str | None = None) -> list[dict]:
        sel = self._rows if kind is None else [r for r in self._rows
                                               if r.get("kind") == kind]
        return json.loads(json.dumps(sel))

    def verify(self) -> int:
        rows = self._read()
        prev = ""
        for i, row in enumerate(rows, start=1):
            if row.get("seq") != i:
                raise LedgerTamperedError(
                    f"第 {i} 行 seq={row.get('seq')!r} 不连续（有行被删除或插入）")
            if row.get("prev_hash", "") != prev:
                raise LedgerTamperedError(f"第 {i} 行 prev_hash 与上一行 row_hash 不接")
            body = {k: v for k, v in row.items() if k != "row_hash"}
            if hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest() != \
                    row.get("row_hash"):
                raise LedgerTamperedError(f"第 {i} 行 row_hash 与内容不符（行被改写）")
            prev = row["row_hash"]
        return len(rows)

    def _writable(self) -> None:
        if self.header is None:
            raise LedgerBudgetError(
                "没有 header 的既往探索台账只读——不得往里写（裁决四：既往暴露"
                "只登记披露，不回填试次）")

    def _append(self, record: dict, *, allow_unheadered: bool = False) -> dict:
        if not allow_unheadered:
            self._writable()
        prev = self._rows[-1]["row_hash"] if self._rows else ""
        row = {"seq": len(self._rows) + 1, "prev_hash": prev,
               "written_at_utc": _now(), **record}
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

    # ---- 预算与占位 ----
    def budget(self) -> int | None:
        return self._budget

    def remaining(self) -> int | None:
        return None if self._budget is None else max(0, self._budget - self.used())

    def _reservations(self) -> dict[int, dict]:
        """{reservation_id: 占位（含最新 stage）}，由 trial_reserve / trial_stage 行重建。"""
        out: dict[int, dict] = {}
        for r in self._rows:
            if r["kind"] == "trial_reserve":
                out[int(r["reservation_id"])] = {
                    "reservation_id": int(r["reservation_id"]),
                    "trial_key": r["trial_key"], "stage": "started",
                    "identity_digest": r.get("identity_digest"),
                    "actor": r.get("actor"), "created_utc": r["written_at_utc"]}
            elif r["kind"] == "trial_stage":
                res = out[int(r["reservation_id"])]
                res["stage"] = r["to"]
                res["updated_utc"] = r["written_at_utc"]
        return out

    def used(self) -> int:
        return sum(1 for r in self._reservations().values() if r["stage"] != "voided")

    def reservation(self, trial_key: str) -> dict | None:
        hits = [r for r in self._reservations().values() if r["trial_key"] == trial_key]
        return hits[-1] if hits else None

    def reserve(self, trial_key: str, *, identity_digest: str | None = None) -> dict:
        """计算前占位（与正式台账 reserve_trial 同语义：同身份幂等、预算用尽即拒）。"""
        self._writable()
        if not isinstance(trial_key, str) or not trial_key:
            raise ValueError("trial_key 必须是非空字符串")
        current = self.reservation(trial_key)
        if current is not None and current["stage"] != "voided":
            return current                         # 幂等：不占新额度
        if self.used() >= self._budget:
            raise TrialBudgetExceededError(
                f"本轮试验预算已满（{self.used()}/{self._budget}）——本次占位不写入")
        rec = self._append({"kind": "trial_reserve", "reservation_id": len(self._rows) + 1,
                            "trial_key": trial_key,
                            "identity_digest": identity_digest or trial_key,
                            "actor": self.actor})
        return dict(self._reservations()[int(rec["reservation_id"])])

    def advance(self, reservation_id: int, stage: str) -> dict:
        """阶段推进：started → reached_primary → completed | failed；voided 仅自 started。"""
        self._writable()
        if stage not in STAGES:
            raise ReservationError(f"未知阶段 {stage!r}（合法 {list(STAGES)}）")
        res = self._reservations().get(int(reservation_id))
        if res is None:
            raise ReservationError(f"占位 {reservation_id} 不存在")
        cur = res["stage"]
        if stage == cur:
            return res                                # 幂等
        if stage not in FORWARD[cur]:
            raise ReservationError(
                f"占位 {res['trial_key']} 的阶段推进被拒：{cur} → {stage}"
                "（到达主检验后失败不回收名额；voided 仅自 started）")
        self._append({"kind": "trial_stage", "reservation_id": int(reservation_id),
                      "from": cur, "to": stage})
        return self._reservations()[int(reservation_id)]

    def record_trial(self, reservation_id: int, payload: dict) -> dict:
        """把一个已到达主检验的试次结果写入（payload 不含路径等敏感信息由调用方保证）。"""
        self._writable()
        res = self._reservations().get(int(reservation_id))
        if res is None:
            raise ReservationError(f"占位 {reservation_id} 不存在")
        if res["stage"] not in ("reached_primary", "completed", "failed"):
            raise ReservationError(
                "结果只能在到达主检验之后写（阶段 started 不能写结果）")
        return self._append({"kind": "trial", "reservation_id": int(reservation_id),
                             "trial_key": res["trial_key"], **payload})

    # ---- 留出段领取 ----
    def claims(self, identity: str | None = None) -> list[HoldoutClaim]:
        status: dict[str, str] = {}
        out = []
        for r in self._rows:
            if r["kind"] == "holdout_claim":
                status[r["claim_id"]] = CLAIM_OPEN
                out.append((r, r["claim_id"]))
            elif r["kind"] == "holdout_result":
                status[r["claim_id"]] = r["status"]
        return [HoldoutClaim(claim_id=cid, identity=r["identity"], ledger="shadow-jsonl",
                             status=status[cid], purpose=r["purpose"],
                             actor=r["actor"], claimed_at=r["written_at_utc"])
                for r, cid in out if identity is None or r["identity"] == identity]

    def claim_holdout(self, identity: str, *, purpose: str, actor: str) -> HoldoutClaim:
        """领取凭证：同一留出身份只发一次；领取前记账。"""
        self._writable()
        if not identity or not purpose or not actor:
            raise ValueError("领取留出段须给出 identity、purpose、actor")
        if self.claims(identity):
            raise HoldoutAlreadyClaimedError(
                "这段留出数据已被领取过（整项研究只能用一次；失败也计用）——拒绝")
        rec = self._append({"kind": "holdout_claim", "claim_id": f"h{len(self._rows) + 1}",
                            "identity": identity, "purpose": purpose, "actor": actor})
        return HoldoutClaim(claim_id=rec["claim_id"], identity=identity,
                            ledger="shadow-jsonl", status=CLAIM_OPEN, purpose=purpose,
                            actor=actor, claimed_at=rec["written_at_utc"])

    def claim_status(self, claim_id: str) -> str | None:
        """领取凭证此刻在台账里的状态（claimed / revealed / failed）；不存在 → None。"""
        hits = [c.status for c in self.claims() if c.claim_id == claim_id]
        return hits[-1] if hits else None

    def finish_holdout(self, claim_id: str, status: str) -> None:
        """结算领取凭证：revealed（结果已揭示）或 failed（失败也计用）；不可逆。"""
        self._writable()
        if status not in CLAIM_DONE:
            raise ValueError(f"结算状态须为 {CLAIM_DONE} 之一，收到 {status!r}")
        cur = [c for c in self.claims() if c.claim_id == claim_id]
        if not cur:
            raise HoldoutAccessError(f"领取凭证 {claim_id} 不存在")
        if cur[0].status != CLAIM_OPEN:
            raise HoldoutAccessError(f"领取凭证 {claim_id} 已结算为 {cur[0].status}")
        self._append({"kind": "holdout_result", "claim_id": claim_id, "status": status})

    # ---- 既往暴露留痕 ----
    def append_observed_in_sample(self, *, who: str, code_version: dict, symbol: str,
                                  segment: str, metrics_seen: list, note: str = "") -> dict:
        self._writable()
        if not (who and symbol and segment and metrics_seen):
            raise ValueError("observed_in_sample 记录缺必填项（who/symbol/segment/metrics_seen）")
        return self._append({"kind": "observed_in_sample", "who": who,
                             "code_version": dict(code_version), "symbol": symbol,
                             "segment": segment, "metrics_seen": list(metrics_seen),
                             "note": note})


# 兼容旧名：探索阶段的文档与表格脚本用过 TrialLedger 这个名字
TrialLedger = ShadowTrialLedger
