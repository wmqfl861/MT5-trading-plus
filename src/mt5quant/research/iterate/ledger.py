"""B2 迭代线的**影子台账**（JSONL）——只用于合成彩排与测试，不是正式台账。

正式台账是 mt5quant.research.ledger 的 SQLite 哈希链库；真实历史上的运行必须
经 official.py 的适配层走正式台账的 ``reserve_trial``。本模块实现同一套
``TrialGate`` 接口的影子版（裁决三 D 的纪律在影子台账里同样成立）：

- **预算落盘、调用方改不了**：新建时第一行是 header（round_id、max_trials、协议版本、
  台账标识 ledger_uid）；之后每次打开都从 header 读预算，调用方传了不同的 max_trials 或
  round_id 即拒绝——改预算要新台账（评审 R4）。
- **计算前占位**：``reserve(trial_key)`` 在任何计算之前写 trial_reserve 行；
  阶段机与正式台账相同：started → reached_primary → completed | failed；
  voided 仅自 started（未达主检验的取消）。同身份重试幂等、不占新名额；
  预算用尽即拒。本轮已用 = 非 voided 的占位数。
- **多重检验诊断落盘**（评审 TR2）：每个名额到达主检验后写一行 trial_diag（N 的组成、两个 N
  下的 DSR）；重放 / 续跑时取回逐项核对，不一致即拒绝。
- **留出段整项研究只能领取一次**（裁决五第 7 项）：``claim_holdout`` 对同一**固定身份**
  只发一次凭证，固定身份与内容绑定都由库自己算（评审 TS5）；凭证带本台账的 ledger_uid；``release_holdout`` 在发放
  数据前原子地把 claimed 记为 released（一张凭证只能读一次）；``finish_holdout`` 由 released
  结算为 revealed 或 failed。claimed / released / revealed / failed 四种状态都算"已用"，
  同一身份的第二次领取一律拒绝。
- 只追加、哈希链（row_hash = sha256(规范化 JSON(去掉 row_hash 的整行)))、
  ``verify()`` 核对。无密钥哈希链防的是局部损坏与无心改动；尾部截断和整段
  重算要靠链外锚（评审 S2：彩排报告记影子文件的 sha256、行数与链头），影子台账只承担前者。
- 记录里不写账号、服务器名、本机绝对路径。

既往探索台账（aee36de 的 docs/research/b2/trials-2026-11-30.jsonl）没有 header：
只能以只读方式打开（verify / rows），任何写入都被拒绝。

行数说明（D71）：本模块超过 300 行（约 430）——模块文档（预算落盘、阶段机、领取一次语义、
无密钥哈希链的边界都要写明）、留痕记录与按记录种类拆开的小方法（占位 / 阶段 / 结果 / 领取 /
释放 / 结算各自一个小方法，便于逐个测试），没有可以拆出去的独立职责（预算与领取同在一个
只追加文件里才是"一本台账"）。
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timezone

from mt5quant.research.iterate.data import (
    CLAIM_DONE,
    CLAIM_OPEN,
    CLAIM_RELEASED,
    HoldoutAccessError,
    HoldoutAlreadyClaimedError,
    HoldoutClaim,
    claim_binding,
)

PROTOCOL = "b2-shadow-v2"
LEDGER_KIND = "shadow-jsonl"
KINDS = ("header", "observed_in_sample", "holdout_claim", "holdout_result",
         "trial_reserve", "trial_stage", "trial", "trial_diag")
STAGES = ("started", "reached_primary", "completed", "failed", "voided")
FORWARD = {"started": ("reached_primary", "voided"),
           "reached_primary": ("completed", "failed"),
           "completed": (), "failed": (), "voided": ()}
_HASH_KEYS = ("prev_hash", "row_hash")
CLAIM_FIELDS = ("claim_id", "identity", "content_sha256", "ledger_uid", "purpose",
                "custodian", "frozen_ref")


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

    ledger_kind = LEDGER_KIND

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
                self._round_id, self._budget, self._uid = None, None, None
            else:                               # 空文件：视同新建
                self._start(round_id, max_trials)
        else:
            self._round_id = header["round_id"]
            self._budget = int(header["max_trials"])
            self._uid = header.get("ledger_uid")
            if not self._uid:
                raise LedgerBudgetError("影子台账 header 没有台账标识（旧版）——请新建台账")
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
        self._uid = uuid.uuid4().hex
        self._append({"kind": "header", "round_id": round_id,
                      "max_trials": int(max_trials), "protocol": PROTOCOL,
                      "ledger_uid": self._uid}, allow_unheadered=True)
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

    @property
    def ledger_uid(self) -> str | None:
        return self._uid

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
        self._chain_head = prev
        return len(rows)

    def chain_anchor(self) -> dict:
        """链外锚用的三项（评审 S2 / 裁决五第 11 项）：文件 sha256、行数、末行链头。
        文件字节只在打开核对时读一次（影子台账只在彩排/测试里用）。"""
        with open(self.path, "rb") as f:
            file_sha = hashlib.sha256(f.read()).hexdigest()
        self.verify()
        return {"file_sha256": file_sha, "rows": len(self._rows),
                "chain_head": self._rows[-1]["row_hash"] if self._rows else None,
                "ledger_uid": self._uid}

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
            return dict(current)                  # 幂等：不占新额度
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
        if any(r["kind"] == "trial" and int(r["reservation_id"]) == int(reservation_id)
               for r in self._rows):
            raise ReservationError(f"占位 {reservation_id} 的结果已经写过——不重复写")
        return self._append({"kind": "trial", "reservation_id": int(reservation_id),
                            "trial_key": res["trial_key"], **payload})

    def stored_payload(self, trial_key: str) -> dict | None:
        """已写入的结果（续跑时取回核对）；没写过 → None。
        只去掉行的书目键（kind / seq / 链 / 时间 / 占位号）；trial_key 本身是载荷的一部分
        （_slot_payload 也写了一份同值的），保留，这样取回的与重算的可以逐项比较。"""
        hits = [r for r in self._rows if r["kind"] == "trial" and r.get("trial_key") == trial_key]
        if not hits:
            return None
        row = dict(hits[-1])
        for k in ("kind", "seq", "prev_hash", "row_hash", "written_at_utc", "reservation_id"):
            row.pop(k, None)
        return row

    def record_diag(self, trial_key: str, diag: dict) -> dict:
        """一个名额的多重检验诊断（N 的组成、两个 N 下的 DSR 等）：只在到达主检验后写、
        每个试次只写一次；重放 / 续跑时取回逐项核对（评审 TR2）。"""
        self._writable()
        res = self.reservation(trial_key)
        if res is None or res["stage"] not in ("reached_primary", "completed", "failed"):
            raise ReservationError(f"名额 {trial_key} 的诊断只能在到达主检验之后写")
        if self.stored_diag(trial_key) is not None:
            raise ReservationError(f"名额 {trial_key} 的诊断已经写过——不重复写")
        return self._append({"kind": "trial_diag", "trial_key": trial_key, **diag})

    def stored_diag(self, trial_key: str) -> dict | None:
        """已写入的诊断（续跑 / 重放时取回核对）；没写过 → None。"""
        hits = [r for r in self._rows if r["kind"] == "trial_diag" and r.get("trial_key") == trial_key]
        if not hits:
            return None
        row = dict(hits[-1])
        for k in ("kind", "seq", "prev_hash", "row_hash", "written_at_utc", "trial_key"):
            row.pop(k, None)
        return row

    # ---- 留出段领取 ----
    def claim_record(self, claim_id: str) -> dict | None:
        """凭证此刻在本台账里的记录（含状态）；不存在 → None。"""
        status: str | None = None
        rec: dict | None = None
        for r in self._rows:
            if r["kind"] == "holdout_claim" and r["claim_id"] == claim_id:
                status, rec = CLAIM_OPEN, r
            elif r["kind"] == "holdout_result" and r["claim_id"] == claim_id:
                status = r["status"]
        if rec is None:
            return None
        out = {k: rec[k] for k in CLAIM_FIELDS}
        out["claimed_at"] = rec["written_at_utc"]
        out["ledger"] = LEDGER_KIND
        out["status"] = status
        return out

    def claims(self, identity: str | None = None) -> list[HoldoutClaim]:
        ids = []
        for r in self._rows:
            if r["kind"] == "holdout_claim" and (identity is None or r["identity"] == identity):
                ids.append(r["claim_id"])
        return [self._as_claim(self.claim_record(cid)) for cid in ids]

    def claim_status(self, claim_id: str) -> str | None:
        rec = self.claim_record(claim_id)
        return None if rec is None else rec["status"]

    @staticmethod
    def _as_claim(rec: dict) -> HoldoutClaim:
        return HoldoutClaim(**{k: rec[k] for k in (
            "claim_id", "identity", "content_sha256", "ledger", "ledger_uid", "status",
            "purpose", "custodian", "frozen_ref", "claimed_at")})

    def claim_holdout(self, data_root, symbol: str, timeframe: str, *, frozen_ref: str,
                      custodian: str, purpose: str = "") -> HoldoutClaim:
        """领取凭证：固定身份与内容指纹由库自己算（data.claim_binding，评审 TS5）；同一固定
        身份只发一次（不论此前是何种状态）；领取前记账。"""
        self._writable()
        if not frozen_ref or not custodian:
            raise ValueError("领取留出段须给出 frozen_ref、custodian")
        binding = claim_binding(data_root, symbol, timeframe)
        identity, content_sha256 = binding["identity"], binding["content_sha256"]
        if self.claims(identity):
            raise HoldoutAlreadyClaimedError(
                "这段留出段已被领取过（整项研究只能用一次；失败也计用）——拒绝")
        rec = self._append({"kind": "holdout_claim", "claim_id": f"h{len(self._rows) + 1}",
                            "identity": identity, "content_sha256": content_sha256,
                            "ledger_uid": self._uid, "purpose": purpose,
                            "custodian": custodian, "frozen_ref": frozen_ref})
        return self._as_claim(self.claim_record(rec["claim_id"]))

    def release_holdout(self, claim_id: str) -> None:
        """发放数据之前原子地记为 released（裁决五第 7 项）：只能从 claimed 且只此一次。"""
        self._writable()
        if self.claim_status(claim_id) != CLAIM_OPEN:
            raise HoldoutAccessError(
                f"凭证 {claim_id} 不是 claimed（{self.claim_status(claim_id)!r}）——不能发放")
        self._append({"kind": "holdout_result", "claim_id": claim_id, "status": CLAIM_RELEASED})

    def finish_holdout(self, claim_id: str, status: str) -> None:
        """结算：只能从 released 到 revealed 或 failed；不可逆。"""
        self._writable()
        if status not in CLAIM_DONE:
            raise ValueError(f"结算状态须为 {CLAIM_DONE} 之一，收到 {status!r}")
        cur = self.claim_status(claim_id)
        if cur is None:
            raise HoldoutAccessError(f"领取凭证 {claim_id} 不存在")
        if cur != CLAIM_RELEASED:
            raise HoldoutAccessError(
                f"凭证 {claim_id} 的状态是 {cur}（不是 {CLAIM_RELEASED}）——不能这样结算")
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
