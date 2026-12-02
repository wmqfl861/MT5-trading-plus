"""机会 ID：`opp:tk-v1:<64 位小写 SHA-256>` 的生产、核验、分类与跨版联结。

依据：12-01 T237 待定问题裁决第 9 项（格式冻结：哈希输入是经 `trade_key()`
校验、规范化后的 15 个具名字段；同键换代表仍得同 ID；品种、入场政策或等待
规则变化则得不同 ID）；codex 2026-12-02 裁决 D127 生产端第一批（D45，主会话
独占落实）。参考实现与两条可独立复算的手算向量：
`scripts/research/t236/sparse.py`、`docs/research/t236-c-interfaces.md` §3。

- **同一函数既产又核**：生产端（策略写机会记录）与读端（`Opportunity` 构造、
  `verify_opportunity_id`）都走 `opportunity_id_v1`，规范化规则只有一份。
- **规范化**：恰 15 个具名字段（缺一、多一、None 一律拒）；复用 `trade_key()`
  的全量校验（两个时间字段折到 UTC `Z` 串、`side` ±1、`entry_kind` 词表、
  `horizon_bars ≥ 1`），其间**显式**把数值型 `sl_rule`/`tp_rule` 归一为 float
  并把正负零统一写成 `0.0`（`trade_key()` 的有限数校验原样保留 `-0.0`，与
  `artifact._canonical_bytes` 之间必须补这一步），再做规范 JSON 与 SHA-256。
- **旧串处置**：切换前主线策略写的是可读串
  `opp:{card_version}:{timepoint_utc}:{action}`（已知旧记录格式）。历史报告读
  入口按该格式识别并保留原串；非 `opp:` 开头的旧串同样原样保留；`opp:` 开头
  却不合任一已知格式的串（坏哈希、尾随换行、大小写变体、未知 `tk` 版本）一律
  拒绝，不得解析失败就降级为旧串。
- **跨版联结凭完整键**：旧串本身无法可靠转换，桥只能从携带完整 15 字段的旧
  记录建；联结只认完整键，字段子集/超集一律拒。
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping

from mt5quant.prob.artifact import _canonical_bytes
from mt5quant.prob.decision_v2 import TradeKey, trade_key


class OpportunityIdError(ValueError):
    """机会 ID 的规范化、核验、分类或联结失败（fail-closed）。"""


#: 经规范化的 15 个 `trade_key` 具名字段（字段序 = `decision_v2.TradeKey`）。
TRADE_KEY_FIELDS: tuple[str, ...] = TradeKey._fields

#: v1 键空间的唯一前缀（12-01 裁决第 9 项）。
OPPORTUNITY_ID_PREFIX = "opp:tk-v1:"

#: 主线旧写端（`LevelDecisionV2._build_opportunity` 切换前）的已知旧记录格式。
LEGACY_OPP_TEMPLATE = "opp:{card_version}:{timepoint_utc}:{action}"

_HEX64_RE = re.compile(r"[0-9a-f]{64}")
_Z_TIME = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z"
# 旧模板的三个分量都不含冒号与空白（`trade_key()` 规范化后的卡版本与 Z 串时间
# 本就如此；动作名是目录词表里的短名）。多一个或少一个分量都不是已知格式。
_LEGACY_OPP_RE = re.compile(
    r"opp:(?P<card_version>[^:\s]+):(?P<timepoint_utc>" + _Z_TIME
    + r"):(?P<action>[^:\s]+)")


def _fail(msg: str) -> None:
    raise OpportunityIdError(msg)


def canonical_trade_key(fields) -> TradeKey:
    """恰 15 个具名字段 → 规范化后的 `TradeKey`。

    先走 `trade_key()` 的全量校验（时间折 UTC `Z`、词表、整数域），再显式把
    数值型 `sl_rule`/`tp_rule` 的 `-0.0` 折成 `0.0`（int 已由 `trade_key()` 归一
    为 float）。`trade_key()` 的其它字段原样返回。缺字段、多字段或 `None` 值
    一律拒绝——没有缺失值编码。
    """
    if isinstance(fields, TradeKey):
        tk = fields
    elif isinstance(fields, Mapping):
        missing = [name for name in TRADE_KEY_FIELDS if name not in fields]
        extra = [name for name in fields if name not in TRADE_KEY_FIELDS]
        if missing or extra:
            _fail(f"trade_key 字段必须恰为 15 个具名字段：缺 {missing}，多 {extra}"
                  "（无缺失值编码：15 字段必填）")
        try:
            tk = trade_key(**{name: fields[name] for name in TRADE_KEY_FIELDS})
        except (TypeError, ValueError) as e:
            raise OpportunityIdError(str(e)) from e
    else:
        raise TypeError(f"须为 TradeKey 或字段映射，收到 {type(fields).__name__}")
    canon = {name: getattr(tk, name) for name in TRADE_KEY_FIELDS}
    for name in ("sl_rule", "tp_rule"):
        if isinstance(canon[name], float):
            canon[name] = canon[name] + 0.0
    return TradeKey(**canon)


def opportunity_id_v1(fields) -> str:
    """生产与核验共用的唯一函数：规范化 15 字段 → 规范 JSON 字节 → SHA-256。"""
    canon = canonical_trade_key(fields)
    payload = _canonical_bytes(dict(canon._asdict()))
    return OPPORTUNITY_ID_PREFIX + hashlib.sha256(payload).hexdigest()


def verify_opportunity_id(opp_id, fields) -> None:
    """读端核验：与生产端同一函数重算后逐字符比对；格式或与完整键不符即拒。"""
    expected = opportunity_id_v1(fields)
    classify_opportunity_id(opp_id)
    if opp_id != expected:
        _fail(f"机会 ID {opp_id!r} 与完整 trade_key 复算值 {expected!r} 不符"
              "（读端核验失败，fail-closed）")


def classify_opportunity_id(value) -> tuple[str, str]:
    """识别机会串：`("v1", 64 位哈希)`、`("legacy", 原串)`，其余拒绝。

    - `opp:tk-v1:<64 位小写 hex>` → v1；
    - 已知旧记录格式 `opp:{卡版本}:{时点}:{动作}`、或任何不以 `opp:` 开头的
      非空白串 → legacy（原串保留，不混入 v1 键空间）；
    - 空串/纯空白、`opp:` 开头但不合任一已知格式 → 拒绝（防伪造前缀变体）。
    """
    if not isinstance(value, str):
        raise TypeError(f"机会串须为字符串，收到 {type(value).__name__}")
    # v1 命名空间优先且排他：以 `opp:tk-v1:` 开头的串只可能是严格 v1，
    # 哈希段不合规即拒——不得落到下面的旧模板分支。
    if value.startswith(OPPORTUNITY_ID_PREFIX):
        hexpart = value[len(OPPORTUNITY_ID_PREFIX):]
        if not _HEX64_RE.fullmatch(hexpart):
            _fail(f"机会 ID 的哈希段须为 64 位小写十六进制，收到 {value!r}")
        return ("v1", hexpart)
    if value[:4].lower() == "opp:":
        if _LEGACY_OPP_RE.fullmatch(value):
            return ("legacy", value)
        _fail(f"以 opp: 开头但既不是 {OPPORTUNITY_ID_PREFIX!r}<64 位小写十六进制>、"
              f"也不是已知旧记录格式 {LEGACY_OPP_TEMPLATE!r}：{value!r}")
    if not value.strip():
        _fail(f"机会串不能为空串或纯空白，收到 {value!r}")
    return ("legacy", value)


def parse_legacy_opp(value) -> dict:
    """已知旧记录格式的旧串 → `{card_version, timepoint_utc, action}`；其它串拒。"""
    kind, text = classify_opportunity_id(value)
    if kind != "legacy":
        _fail(f"须为旧可读串，收到 v1 机会 ID {value!r}")
    match = _LEGACY_OPP_RE.fullmatch(text)
    if match is None:
        _fail(f"不是已知旧记录格式 {LEGACY_OPP_TEMPLATE!r}：{value!r}")
    return match.groupdict()


def legacy_opp_template(*, card_version, timepoint_utc, action) -> str:
    """按主线旧写端的模板原样重建旧串。

    卡版本与动作名须为不含冒号与空白的非空串（含冒号或空白的分量无法与模板
    分隔符区分，读端只能拒绝——真实卡版本与目录动作名都不含这两类字符）；
    时点须为 `trade_key()` 规范化后的 Z 串。
    """
    for name, part in (("card_version", card_version), ("action", action)):
        if not isinstance(part, str) or not part or ":" in part or part.split() != [part]:
            _fail(f"旧模板分量 {name} 须为不含冒号与空白的非空串，收到 {part!r}")
    if not isinstance(timepoint_utc, str) or not re.fullmatch(_Z_TIME, timepoint_utc):
        _fail(f"旧模板分量 timepoint_utc 须为规范 Z 串，收到 {timepoint_utc!r}")
    return LEGACY_OPP_TEMPLATE.format(card_version=card_version,
                                       timepoint_utc=timepoint_utc, action=action)


def verify_legacy_opp(legacy_id, fields, *, action) -> dict:
    """旧串必须是已知旧记录格式，且与完整键的原样重建一致。

    旧串的动作名不在 15 字段键内，由调用方给出（旧机会记录自带 `action`）；
    卡版本与时点取规范化后的键字段核对。返回解析出的三元组。
    """
    parsed = parse_legacy_opp(legacy_id)
    tk = canonical_trade_key(fields)
    if parsed["card_version"] != tk.card_version \
            or parsed["timepoint_utc"] != tk.timepoint_utc:
        _fail(f"旧机会串 {legacy_id!r} 的卡版本/时点与完整 trade_key "
              f"（{tk.card_version!r} @ {tk.timepoint_utc!r}）不符")
    rebuilt = legacy_opp_template(card_version=tk.card_version,
                                  timepoint_utc=tk.timepoint_utc, action=action)
    if rebuilt != legacy_id:
        _fail(f"旧机会串 {legacy_id!r} 与按完整键原样重建的 {rebuilt!r} 不符")
    return parsed


def full_key_tuple(fields) -> tuple:
    """完整键元组：规范化后的 15 个值按字段序——跨版联结只认它。"""
    return canonical_trade_key(fields)


def bridge_legacy_to_v1(records: Iterable[tuple]) -> dict:
    """从携带完整 `trade_key` 字段的旧记录建桥：旧可读串 → v1 机会 ID。

    旧串须为非空白旧串（已知旧记录格式或非 `opp:` 串），原样保留、不规范化；
    同一旧串绑定两个不同完整键即拒绝歧义。
    """
    bridge: dict[str, str] = {}
    for legacy_id, fields in records:
        kind, _ = classify_opportunity_id(legacy_id)
        if kind != "legacy":
            _fail(f"桥的键须为旧可读串，收到 v1 机会 ID {legacy_id!r}")
        oid = opportunity_id_v1(fields)
        if legacy_id in bridge and bridge[legacy_id] != oid:
            _fail(f"旧 ID {legacy_id!r} 绑定了两个不同的完整键"
                  f"（{bridge[legacy_id]!r} 与 {oid!r}）——桥拒绝歧义")
        bridge[legacy_id] = oid
    return bridge


def join_by_full_key(bridge: Mapping, key_fields) -> str:
    """跨版联结：只接受完整 15 字段键，规范化重算 v1 ID 后查桥；不在桥上即拒。"""
    oid = opportunity_id_v1(key_fields)
    if not isinstance(bridge, Mapping) or oid not in bridge.values():
        _fail(f"完整键的 v1 ID {oid!r} 不在桥上——拒绝联结")
    return oid


def legacy_ids_for(bridge: Mapping, key_fields) -> tuple[str, ...]:
    """反向查找：桥上映射到该完整键的全部旧串（按出现序）；不在桥上即拒。"""
    oid = join_by_full_key(bridge, key_fields)
    return tuple(legacy for legacy, target in bridge.items() if target == oid)


__all__ = [
    "LEGACY_OPP_TEMPLATE", "OPPORTUNITY_ID_PREFIX",
    "OpportunityIdError", "TRADE_KEY_FIELDS", "bridge_legacy_to_v1",
    "canonical_trade_key", "classify_opportunity_id", "full_key_tuple",
    "join_by_full_key", "legacy_ids_for", "legacy_opp_template",
    "opportunity_id_v1", "parse_legacy_opp", "verify_legacy_opp",
    "verify_opportunity_id",
]
