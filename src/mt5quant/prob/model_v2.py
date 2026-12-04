"""模型 schema v2：构造、校验、旁置 manifest 与共用字段层（T237-3）。

规格：docs/research/t237-p2-offline-engineering-spec-2026-12-01.md §2.3（模型文
件格式与哈希）、§5.1（模型可复算性）；第四份裁决第三部分第 4 项、第五份裁决
第三部分④（"八处必须钉住的点"之④：schema v2 须**分别**还原 D40 概率行与
D61 毛下界数值或其冻结重算量，含版本、目标格、实际回退层、计划／可见日数或
旧式行数、成本单位与来源、支持契约；整份规范字节绑定卡、策略、数据、训练窗、
purge；`created_utc` 放引用模型 SHA 的旁置 manifest）；第六份裁决第二部分②③
（旁置 manifest 的冻结口径；T236-c／T237-3 共用字段四层表）。

块结构（键名冻结，见 `V2_MODEL_KEYS`；整份 dict 经 `artifact._canonical_bytes`
规范化后 SHA-256，即模型 SHA——卡、策略、数据、训练窗、purge 由此全部进哈希）：
- `catalog`   动作目录版本、平手序（显式输入）、`trade_key` 规则版本、获准集合；
- `features`  特征名、预热根数、不可用行为（必须是 "A0"）；
- `estimator` 估计器名（wald-v1｜v2a）、`lb_z`、计量单位（row｜day）、
  `estimator.support`（与顶层 `support` 块一致）与 `per_cell[]`——每格
  `target_cell` + `d40`（D40 概率行：p/se/r 冻结行 + 版本/层/行数或日数/
  成本单位与来源）+ `d61`（D61 毛下界：所用下界或冻结重算量 + 版本/层/日数/
  成本单位与来源；wald 路径显式全空）；
- `cost`      单位 R、加权口径（row｜day）、逐对 `c_j` 与来源；日权另带分子
  `numerator`（逐日平均成本之和）与日数 `denominator`，商即 `c_j`（D127 三-3）；
- `support`   支持契约：三结局上下界、越幅归属（kept=保留越幅且须落界内）、
  来源哈希——进哈希（wald 路径显式 null）；
- `prob_table`      v1 `ProbTable.to_dict()` 原样；v2 下无 `na` 格；
- `abstention_vocabulary` 弃权词表——逐项等于
  `decision_v2.REASON_VOCABULARY`（引用其版本，不另立副本；词表变即为新模型）。

`created_utc` **不进**被哈希的 dict（冻结键集里没有它），放旁置 manifest：
`<模型根>/<卡>/manifests/<model_sha256>.<manifest_sha256>.json`，字段
`manifest_version=1, model_sha256, created_utc, code_sha256, code_files`；
`code_sha256` = `code_files` 映射规范字节的 SHA-256；manifest 自身 SHA 取文件
规范字节、放进文件名；原子发布；同模型的不同生成记录可以共存。

共用字段层（第六份裁决②四层表；统计对象本身归 T236-c 签，本模块只定字段与
校验）：`Opportunity`（决策时已知的机会；`day_id` 取触发信号根 UTC 开盘日；
`decision_utc` ↔ `TradeKey.timepoint_utc`）、`LabelRecord`（事后标签与可见性；
实际成交根 e′ 只进标签；确认未成交且无费时三项均为零，不得编码成 `time` 或
缺失）、`PricingRecord`（机会计价与成本；整数计数成组并守恒）。

fail-closed：缺必填键、多未知键、哈希不符、非有限数、成本单位不是 R、未知
原因码、`prob_version` 与 schema 版本不匹配、v1 工件（schema_version=1）一律
拒绝——v1 走 T78 的 v1 真入口，本装载器不认 v1、不静默回退；装载期不 `fit`；
**不接 T78、不改 `live_runner.py`**（那是 T237-5，D118）。

复用（不复制）：规范化 JSON、原子写取自 `artifact.py`；时点规范化与标量校验
取自 `decision_v2.py`（`_normalize_timepoint` 的从严：RFC 3339 须带偏移、`Z`
大写——小写 `z` 拒绝；与 T237-2 评审建议的"冻结写法时统一"一致）。研究侧
代码（D45：`src/mt5quant/prob/` 由主会话指派写入）；不读任何行情或真实模型
文件、不联网、不 `import MetaTrader5`。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import struct
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from fractions import Fraction
from pathlib import Path

from mt5quant.prob.artifact import (
    ModelIntegrityError,
    _atomic_write_bytes,
    _canonical_bytes,
)
from mt5quant.prob.decision_v2 import (
    LAYERS,
    REASON_VOCABULARY,
    TradeKey,
    trade_key,
    _normalize_timepoint,
    _require_finite as _finite_raw,
    _require_int as _int_raw,
    _require_str as _str_raw,
)
from mt5quant.prob.opportunity_id import (
    OpportunityIdError,
    bridge_legacy_to_v1,
    classify_opportunity_id,
    legacy_ids_for,
    verify_legacy_opp,
    verify_opportunity_id,
)

# --------------------------------------------------------------- 冻结常量

#: schema v2 的模型层版本与配套 prob_version（不匹配即拒绝，fail-closed）。
SCHEMA_VERSION_V2 = 2
PROB_VERSION_V2 = "2.0.0"

#: 旁置 manifest 的版本（第六份裁决③冻结口径）。
MANIFEST_VERSION = 1

#: schema v2 的冻结键集：v1 实际产物键的 v2 形态 + 六个新块。多一个键、少一个
#: 键都拒绝——`created_utc` 不在其中（裁决④：不进被哈希的 dict，放旁置
#: manifest）；`situations`/`policy`/`allowed_hypotheses`/`cost_r_by_situation_action`
#: 由 `catalog`/`features`/`cost` 承接（见 §2.3 与蓝图"模型格式版本说明"）。
V2_MODEL_KEYS: tuple[str, ...] = (
    "schema_version", "prob_version",
    "card", "strategy_ref", "strategy_sha",
    "symbols", "timeframe", "fit_window", "purge_bars",
    "data_sha256", "cost_model_version", "bracket",
    "catalog", "features", "estimator", "cost", "support",
    "prob_table", "abstention_vocabulary",
)

#: 估计器名与计量单位（§5.1：wald-v1 ↔ row、v2a ↔ day，成对校验）。
ESTIMATOR_NAMES: tuple[str, str] = ("wald-v1", "v2a")
ESTIMATOR_UNITS: tuple[str, str] = ("row", "day")

#: 结局词表（D40/V2-A 现行可见结局只有 win/loss/time——第六份裁决②四层表）。
OUTCOMES_V2: tuple[str, ...] = ("win", "loss", "time")

#: 支持契约的越幅归属：kept = 越幅保留、且可见毛 r 必须落在该结局界内
#: （越界即停；round4 §二第 5 项"保留越幅"）。目前唯一冻结值。
OVERSHOOT_POLICIES: tuple[str, ...] = ("kept",)

#: 成本单位：门是 2c_j 的 R 口径算术（与 decision_v2 同一冻结）；其他单位拒绝。
COST_UNIT_V2 = "R"

#: 标签层词表（第六份裁决②四层表"事后标签与可见性"的冻结取值域）。
FILL_STATUSES: tuple[str, str, str] = ("filled", "confirmed_nofill", "unknown")
#: 缺失原因（D127 D-1 扩入 `end_of_data`：观察段尽头——成交状态未知、或已知成交
#: 但退出被截尾，都写它；计划行保留，结局与收益留空）。
MISSING_REASONS: tuple[str, str, str] = ("purge", "end_of_data",
                                        "followup_incomplete")

#: 机会层 `exclusion_reason` 的冻结取值域：只有**决策时已知**的机械失格可记
#: 排除（裁决②四层表）。目录外候选是唯一这样的码；`A0_ev_below` 等定价判定、
#: `A0_feature_unavailable` 等时点级判定都不是机会层排除。
EXCLUSION_REASONS: tuple[str, ...] = ("A0_catalog_excluded",)

#: 计价层的加权口径（§5.1：row=按行平均、day=T236-a K10 的按日加权）。
WEIGHTINGS: tuple[str, str] = ("row", "day")

#: 日权成本分母标识（D127 三-3）：`d61c-days-v1:` + 去重升序 UTC 机会日清单（UTF-8
#: 紧凑 JSON 数组）的 SHA-256 前 16 位；计价记录声明 `weighting == "day"` 时须给
#: 合格 ID（全串匹配）。
DAYS_ID_PREFIX = "d61c-days-v1:"
DAYS_ID_RE = r"d61c-days-v1:[0-9a-f]{16}"
_DAYS_ID = re.compile(DAYS_ID_RE)
#: cost.per_pair 每个值的键集（按加权口径恰收其一；D127 三-3）。
ROW_COST_KEYS = ("c", "n", "source")
DAY_COST_KEYS = ("c", "n", "source", "numerator", "denominator")

#: D61 核版本白名单（D127）：`v2a-k1` 绑定现核的 ln 900 半径；改核须另立版本、
#: 种子基与独审，其余名称在另签前一律拒绝（只存 `lower_gross` 也须核版本）。
D61_VERSIONS: tuple[str, ...] = ("v2a-k1",)

#: `d61.frozen` 白名单键集（v2a-k1）：四项均以 R 为单位、全必填、无条件键；
#: `created_utc` 只进旁置 manifest。
D61_FROZEN_KEYS: tuple[str, ...] = ("center", "mean_w", "guard", "radius")

_HEX64 = re.compile(r"[0-9a-f]{64}")
_P_SUM_TOL = 1e-9
#: wald D40 行 ↔ prob_table 对应格的八个浮点字段的相对容差（裁决第 5 项，
#: 2026-12-01）：接受条件 abs(x-y) <= 1e-9 * max(1, abs(x), abs(y))，等号放行；
#: n_rows、层、键、版本、哈希继续精确核对。
_D40_REL_TOL = 1e-9


class ModelSchemaError(ValueError):
    """schema v2 校验失败（fail-closed）。哈希不符/文件缺失仍用
    `artifact.ModelIntegrityError`；本异常只管"字节合法但内容不合格"。"""


# --------------------------------------------------------------- 基础校验工具


def _err(msg: str) -> ModelSchemaError:
    return ModelSchemaError(msg)


def _reject_non_finite(obj, where: str) -> None:
    """整棵树拒绝 NaN/Inf（json.loads 默认会放行 NaN 字面量，须显式拒）。"""
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise _err(f"{where} 含非有限数（NaN/Inf），fail-closed 拒绝")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _reject_non_finite(v, f"{where}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _reject_non_finite(v, f"{where}[{i}]")


def _keys(obj: dict, expected, where: str) -> None:
    """严格键集：缺一个、多一个都拒绝（冻结 schema 不做前向兼容）。"""
    expected = set(expected)
    got = set(obj)
    if got != expected:
        missing = sorted(expected - got)
        extra = sorted(got - expected)
        raise _err(f"{where} 键集不符（缺 {missing}，多 {extra}）——schema v2"
                   " 冻结键集，fail-closed")


def _int_at(obj: dict, key: str, where: str, *, minimum=None) -> int:
    return _require_int(obj[key], f"{where}.{key}",
                        minimum=minimum)


def _num_at(obj: dict, key: str, where: str) -> float:
    return _require_finite(obj[key], f"{where}.{key}")


def _opt_num(v, name: str) -> float | None:
    return None if v is None else _require_finite(v, name)


def _opt_int(v, name: str, *, minimum=None) -> int | None:
    return None if v is None else _require_int(v, name, minimum=minimum)


def _require_binary64(value, name: str) -> float:
    """有限 binary64 数（D127 白名单口径）：bool、字符串、null、容器、NaN/Inf 拒；
    整数须能**无损**转为有限 binary64（转换溢出或有损均拒），按该数接收。整数及其子类
    （codex 2026-12-04 第六批 Q2 N-4）都按内建整数本值做同一检查——子类不得借自身的
    转换或比较改道。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _err(f"{name} 须为有限 binary64 数（拒 bool/字符串/null/容器），"
                   f"收到 {value!r}")
    if isinstance(value, int):
        number = int.__int__(value)
        try:
            result = float(number)
        except (OverflowError, ValueError) as e:
            raise _err(f"{name} 的整数无法转为有限 binary64（溢出），"
                       f"收到 {value!r}") from e
        if not math.isfinite(result):
            raise _err(f"{name} 须为有限 binary64 数，收到 {value!r}")
        if Fraction(result) != number:
            raise _err(f"{name} 的整数须能无损转为 binary64，收到 {value!r}")
        return result
    try:
        result = float(value)
    except (OverflowError, ValueError) as e:      # float 子类重写 __float__：照修复前的版本收为 ModelSchemaError
        raise _err(f"{name} 的整数无法转为有限 binary64（溢出），"
                   f"收到 {value!r}") from e
    if not math.isfinite(result):
        raise _err(f"{name} 须为有限 binary64 数，收到 {value!r}")
    return result


def _down64(exact: Fraction) -> float:
    """`down64`：不大于精确值 `exact` 的最大 binary64（只在表达式出口执行一次）。"""
    result = float(exact)
    if Fraction(result) > exact:
        result = math.nextafter(result, -math.inf)
    return result


def _same_binary64(x: float, y: float) -> bool:
    """8 字节位等（`+0.0` 与 `-0.0` 不相同）。"""
    return struct.pack(">d", x) == struct.pack(">d", y)


def _excess_text(diff: Fraction) -> str:
    """上界消息里的超出量：普通差沿用浮点写法（读数与此前逐位相同）；精确差超出 binary64 时
    `float()` 会抛 `OverflowError`，改打印精确有理数文本——拒因仍是 `ModelSchemaError`。"""
    try:
        return repr(float(diff))
    except OverflowError:
        return f"{diff.numerator}/{diff.denominator}（精确值，超出 binary64）"


def _hex64(v, name: str) -> str:
    if not isinstance(v, str) or not _HEX64.fullmatch(v):
        raise _err(f"{name} 须为 64 位小写十六进制 SHA-256，收到 {v!r}")
    return v


def _require_str(value, name: str) -> str:
    """decision_v2 的非空字符串校验；错误统一为 ModelSchemaError。"""
    try:
        return _str_raw(value, name)
    except ValueError as e:
        raise _err(str(e)) from e


def _require_finite(value, name: str) -> float:
    """decision_v2 的有限数校验（拒绝 bool/NaN/Inf）；错误统一为
    ModelSchemaError。超出 binary64 范围的整数在 `math.isfinite` 处抛的是
    OverflowError，一并收进来（fail-closed 的错误类型不外溢）。"""
    try:
        return _finite_raw(value, name)
    except OverflowError as e:
        raise _err(f"{name} 的整数超出 binary64 范围（溢出），收到 {value!r}") from e
    except ValueError as e:
        raise _err(str(e)) from e


def _require_int(value, name: str, *, minimum=None, maximum=None) -> int:
    """decision_v2 的整数校验（拒绝 bool）；错误统一为 ModelSchemaError。"""
    try:
        return _int_raw(value, name, minimum=minimum, maximum=maximum)
    except ValueError as e:
        raise _err(str(e)) from e


def _instant(value, name: str) -> str:
    """时刻入参：tz-aware datetime 或带偏移的 RFC 3339 串 → 规范 Z 串。
    复用 decision_v2._normalize_timepoint 的从严（naive/小写 z/解析失败拒绝），
    并把 ValueError 包装成 ModelSchemaError（同一 fail-closed 语义）。"""
    try:
        return _normalize_timepoint(value, name)
    except ValueError as e:
        raise _err(str(e)) from e


def _require_stored_instant(value, name: str) -> str:
    """已存储的时刻串：必须已是规范 Z 形式（写法冻结，磁盘/内存同一口径）。"""
    if not isinstance(value, str):
        raise _err(f"{name} 须为 RFC 3339 的 Z 形式字符串，收到 {value!r}")
    norm = _instant(value, name)
    if value != norm:
        raise _err(
            f"{name} 须为规范 Z 形式（'YYYY-MM-DDTHH:MM:SSZ'，Z 大写），"
            f"收到 {value!r}——同刻异写法请在写入前规范化")
    return value


def _parse_fit_window_bound(raw, name: str) -> datetime:
    if not isinstance(raw, str) or not raw.strip():
        raise _err(f"{name} 须为非空 ISO 时间字符串，收到 {raw!r}")
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        raise _err(f"{name} 不是可解析的 ISO 时间：{raw!r}") from None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)   # naive 按 UTC（与 T78 同口径）
    return dt


# --------------------------------------------------------------- 块级校验


def _validate_catalog(catalog: dict, where: str = "catalog") -> tuple[str, ...]:
    _keys(catalog, ("version", "tie_order", "trade_key_rules", "allowed"),
          where)
    _require_str(catalog["version"], f"{where}.version")
    _require_str(catalog["trade_key_rules"], f"{where}.trade_key_rules")
    tie = catalog["tie_order"]
    if isinstance(tie, str) or not isinstance(tie, (list, tuple)) or not tie:
        raise _err(f"{where}.tie_order 须为非空字符串序列，收到 {tie!r}")
    for a in tie:
        _require_str(a, f"{where}.tie_order 项")
    if len(set(tie)) != len(tie):
        raise _err(f"{where}.tie_order 有重复项：{tie!r}")
    allowed = catalog["allowed"]
    if isinstance(allowed, str) or not isinstance(allowed, (list, tuple)) \
            or not allowed:
        raise _err(f"{where}.allowed 须为非空列表（v2 白名单必须显式），"
                   f"收到 {allowed!r}")
    for entry in allowed:
        _require_str(entry, f"{where}.allowed 项")
        situation, sep, action = entry.partition(":")
        if not sep or not situation or not action:
            raise _err(f"{where}.allowed 项须为 '<局面>:<动作>'，收到 {entry!r}")
        if action not in tie:
            raise _err(f"{where}.allowed 项 {entry!r} 的动作不在 tie_order 内")
    if len(set(allowed)) != len(allowed):
        raise _err(f"{where}.allowed 有重复项：{allowed!r}")
    return tuple(tie)


def _validate_features(features: dict) -> list[str]:
    _keys(features, ("names", "warmup_bars", "unavailable"), "features")
    names = features["names"]
    if isinstance(names, str) or not isinstance(names, (list, tuple)) \
            or not names:
        raise _err(f"features.names 须为非空字符串列表，收到 {names!r}")
    for n in names:
        _require_str(n, "features.names 项")
    if len(set(names)) != len(names):
        raise _err(f"features.names 有重复项：{names!r}")
    _int_at(features, "warmup_bars", "features", minimum=0)
    if features["unavailable"] != "A0":
        raise _err(
            f"features.unavailable 必须是 'A0'（v2 产品行为：必需特征不可得"
            f"→ A0 且入分母——裁决⑤），收到 {features['unavailable']!r}")
    return list(names)


def _validate_support_block(support) -> None:
    if support is None:
        return
    if not isinstance(support, dict):
        raise _err(f"support 块须为 dict 或 null，收到 {type(support).__name__}")
    _keys(support, ("bounds", "overshoot_policy", "source_sha256"), "support")
    bounds = support["bounds"]
    if not isinstance(bounds, dict):
        raise _err("support.bounds 须为 dict")
    _keys(bounds, set(OUTCOMES_V2), "support.bounds")
    for outcome in OUTCOMES_V2:
        pair = bounds[outcome]
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise _err(f"support.bounds[{outcome!r}] 须为 [下界, 上界] 二元组")
        lo = _require_finite(pair[0], f"support.bounds[{outcome!r}][0]")
        hi = _require_finite(pair[1], f"support.bounds[{outcome!r}][1]")
        if lo >= hi:
            raise _err(
                f"support.bounds[{outcome!r}] 须严格递增（下界 < 上界），"
                f"收到 [{lo!r}, {hi!r}]")
    if support["overshoot_policy"] not in OVERSHOOT_POLICIES:
        raise _err(
            f"support.overshoot_policy 须为 {OVERSHOOT_POLICIES} 之一"
            f"（越幅归属：保留越幅且须落界内），收到 "
            f"{support['overshoot_policy']!r}")
    _hex64(support["source_sha256"], "support.source_sha256")


def _validate_estimate_dict(est: dict, where: str, extra_keys=()) -> None:
    _keys(est, ("n", "p_win", "p_loss", "p_time", "r_win", "r_loss", "r_time",
                "se_win", "se_loss", *extra_keys), where)
    _int_at(est, "n", where, minimum=1)
    total = 0.0
    for o in OUTCOMES_V2:
        p = _num_at(est, f"p_{o}", where)
        if not 0.0 <= p <= 1.0:
            raise _err(f"{where}.p_{o} 须在 [0,1]，收到 {p!r}")
        total += p
    if abs(total - 1.0) > _P_SUM_TOL:
        raise _err(f"{where} 三结局概率之和须为 1，收到 {total!r}")
    for o in OUTCOMES_V2:
        _num_at(est, f"r_{o}", where)
    for o in ("win", "loss"):
        se = _num_at(est, f"se_{o}", where)
        if se < 0.0:
            raise _err(f"{where}.se_{o} 须 ≥ 0，收到 {se!r}")


def _validate_prob_table(pt: dict, feature_names: list[str]) -> None:
    if not isinstance(pt, dict):
        raise _err("prob_table 须为 dict（ProbTable.to_dict() 形态）")
    _keys(pt, ("schema_version", "group_by", "prior_strength", "min_cell",
               "base_rates", "parents", "cells"), "prob_table")
    if pt["schema_version"] != 1 or isinstance(pt["schema_version"], bool):
        raise _err(
            f"prob_table.schema_version 须为 1（v2 模型沿用 v1 概率表结构，"
            f"但外层 schema_version=2），收到 {pt['schema_version']!r}")
    group_by = pt["group_by"]
    if not isinstance(group_by, list) or list(group_by) != list(feature_names):
        raise _err(
            f"prob_table.group_by {group_by!r} 必须与 features.names "
            f"{feature_names!r} 一致")
    _int_at(pt, "prior_strength", "prob_table", minimum=1)
    _int_at(pt, "min_cell", "prob_table", minimum=1)
    base = pt["base_rates"]
    if not isinstance(base, dict) or not base:
        raise _err("prob_table.base_rates 须为非空 dict")
    for action, est in base.items():
        _require_str(action, "prob_table.base_rates 键")
        _validate_estimate_dict(est, f"prob_table.base_rates[{action!r}]")

    seen_parents: set[tuple[str, str]] = set()
    if not isinstance(pt["parents"], list):
        raise _err("prob_table.parents 须为 list")
    for p in pt["parents"]:
        if not isinstance(p, dict):
            raise _err("prob_table.parents 项须为 dict")
        _keys(p, ("situation", "action", "n", "p_win", "p_loss", "p_time",
                  "r_win", "r_loss", "r_time", "se_win", "se_loss"),
              "prob_table.parents 项")
        sit = _require_str(p["situation"], "prob_table.parents[].situation")
        act = _require_str(p["action"], "prob_table.parents[].action")
        key = (sit, act)
        if key in seen_parents:
            raise _err(f"prob_table.parents 重复格键 {key} 会静默覆盖，拒绝")
        seen_parents.add(key)
        _validate_estimate_dict(p, f"prob_table.parents[{key!r}]",
                                extra_keys=("situation", "action"))

    if not isinstance(pt["cells"], list):
        raise _err("prob_table.cells 须为 list")
    seen_cells: set[tuple] = set()
    for c in pt["cells"]:
        if not isinstance(c, dict):
            raise _err("prob_table.cells 项须为 dict")
        _keys(c, ("situation", "action", "features", "n", "p_win", "p_loss",
                  "p_time", "r_win", "r_loss", "r_time", "se_win", "se_loss"),
              "prob_table.cells 项")
        sit = _require_str(c["situation"], "prob_table.cells[].situation")
        act = _require_str(c["action"], "prob_table.cells[].action")
        feats = c["features"]
        if not isinstance(feats, dict) or set(feats) != set(feature_names):
            raise _err(
                "prob_table.cells[].features 必须精确匹配 features.names，"
                f"收到 {feats!r}")
        for g, v in feats.items():
            if not isinstance(v, str) or not v:
                raise _err(f"prob_table.cells[].features[{g!r}] 须为非空字符串")
            if v == "na":
                raise _err(
                    "prob_table.cells[].features 含 'na' 格——v2 语义下预热"
                    "不足行不进拟合、无 na 格（§2.3；用例 5(iv)/6(f)），拒绝")
        ckey = (sit, act, tuple(sorted(feats.items())))
        if ckey in seen_cells:
            raise _err(f"prob_table.cells 重复格键 {ckey} 会静默覆盖，拒绝")
        seen_cells.add(ckey)
        _validate_estimate_dict(c, f"prob_table.cells[{ckey!r}]",
                                extra_keys=("situation", "action", "features"))


def _validate_d40(d40: dict, estimator_name: str,
                  where: str = "estimator.per_cell[].d40") -> None:
    _keys(d40, ("version", "selected_layer", "n_rows", "planned_days",
                "visible_days", "p_win", "p_loss", "p_time", "se_win",
                "se_loss", "r_win", "r_loss", "r_time", "cost_unit",
                "cost_source"), where)
    if d40["cost_unit"] != COST_UNIT_V2:
        raise _err(f"{where}.cost_unit 必须是 {COST_UNIT_V2!r}（门是 2c_j 的 "
                   f"R 口径），收到 {d40['cost_unit']!r}")
    _require_str(d40["cost_source"], f"{where}.cost_source")
    if estimator_name == "wald-v1":
        if d40["version"] != "wald-v1":
            raise _err(f"{where}.version 在 wald-v1 估计器下必须是 'wald-v1'，"
                       f"收到 {d40['version']!r}")
        if d40["selected_layer"] not in ("cell", "parent", "action"):
            raise _err(
                f"{where}.selected_layer 须为 cell/parent/action（v1 lookup "
                f"回退链），收到 {d40['selected_layer']!r}——lookup 会回退父格"
                "/动作，实际层必须照录，不能固定写 cell")
        _int_at(d40, "n_rows", where, minimum=1)
        if d40["planned_days"] is not None or d40["visible_days"] is not None:
            raise _err(
                f"{where}：wald-v1 行按旧式行数计（n_rows），不得带计划/可见"
                f"日数（planned_days/visible_days 须为 null）")
        total = 0.0
        for o in OUTCOMES_V2:
            p = _num_at(d40, f"p_{o}", where)
            if not 0.0 <= p <= 1.0:
                raise _err(f"{where}.p_{o} 须在 [0,1]，收到 {p!r}")
            total += p
        if abs(total - 1.0) > _P_SUM_TOL:
            raise _err(f"{where} 三结局概率之和须为 1，收到 {total!r}")
        for o in OUTCOMES_V2:
            _num_at(d40, f"r_{o}", where)
        for o in ("win", "loss"):
            se = _num_at(d40, f"se_{o}", where)
            if se < 0.0:
                raise _err(f"{where}.se_{o} 须 ≥ 0，收到 {se!r}")
        return
    # v2a：D40 概率行来自 V2-A 核（版本值归 T236-c，schema 只要求非空且有据）
    _require_str(d40["version"], f"{where}.version")
    if d40["selected_layer"] not in LAYERS:
        raise _err(f"{where}.selected_layer 须为 {LAYERS} 之一，"
                   f"收到 {d40['selected_layer']!r}")
    if d40["n_rows"] is not None:
        raise _err(f"{where}：v2a 按计划/可见日数计，n_rows 须为 null")
    _int_at(d40, "planned_days", where, minimum=1)
    _int_at(d40, "visible_days", where, minimum=0)
    row_fields = ("p_win", "p_loss", "p_time", "se_win", "se_loss",
                  "r_win", "r_loss", "r_time")
    if d40["selected_layer"] == "none":
        if any(d40[f] is not None for f in row_fields):
            raise _err(
                f"{where}：selected_layer='none'（无可见日）时概率行八项须全"
                f"为 null")
        return
    values = {}
    for f in row_fields:
        if d40[f] is None:
            raise _err(
                f"{where}.{f} 不得为 null（selected_layer="
                f"{d40['selected_layer']!r} 时 D40 行八项必须齐全）")
        values[f] = _require_finite(d40[f], f"{where}.{f}")
    total = 0.0
    for o in OUTCOMES_V2:
        p = values[f"p_{o}"]
        if not 0.0 <= p <= 1.0:
            raise _err(f"{where}.p_{o} 须在 [0,1]，收到 {p!r}")
        total += p
    if abs(total - 1.0) > _P_SUM_TOL:
        raise _err(f"{where} 三结局概率之和须为 1，收到 {total!r}")
    for o in ("win", "loss"):
        if values[f"se_{o}"] < 0.0:
            raise _err(f"{where}.se_{o} 须 ≥ 0，收到 {values[f'se_{o}']!r}")


def _validate_d61(d61: dict, estimator_name: str,
                  where: str = "estimator.per_cell[].d61",
                  *, support: dict | None = None) -> None:
    """D61 毛下界的冻结落点（裁决④ + D127 白名单 `v2a-k1`）。

    wald-v1：七个 D61 专属字段显式全空（wald 无单独毛下界）。v2a：先核
    `version` 精确等于已签准的核版本（只存 `lower_gross` 也须核）；`frozen`
    非 `null` 时键集恰为 `D61_FROZEN_KEYS`、四项都是有限 binary64；把
    `validate_model_v2` 传入的已核过的支持契约里 `a = min(bounds[o][0])`
    （须可精确表示为有限 binary64，不写死常数）与四键按**精确二进制值**转为
    有理数，复得 `L = down64(max(a, center - abs(center - mean_w) - radius))`、
    `G = down64(max(a, mean_w - radius))`；`frozen.guard` 与 `G`、在场时的
    `lower_gross` 与 `L` 做 8 字节位等比较（差一 ulp、零的符号位不同均拒；
    另一路径合格也不忽略随附的坏值）。三种合法写法：直存（只有
    `lower_gross`，接受核实际返回的有限下界，须落在 `[a, max(b_o)]`，不要求
    装载端持有计划行、补四键或再跑估计器）、仅四键、双写（两路全核）；带四键的
    两条路径上复得的 `L` 与 `G` 也须落在 `[a, max(b_o)]`（仅四键路径的上界是
    D127 批② B-1 修复新增的收紧）；两者皆 `null` 即拒。核没有中心时用
    `frozen=null`、`lower_gross=a`。
    """
    _keys(d61, ("version", "selected_layer", "n_rows", "planned_days",
                "visible_days", "lower_gross", "frozen", "cost_unit",
                "cost_source"), where)
    if d61["cost_unit"] != COST_UNIT_V2:
        raise _err(f"{where}.cost_unit 必须是 {COST_UNIT_V2!r}，"
                   f"收到 {d61['cost_unit']!r}")
    _require_str(d61["cost_source"], f"{where}.cost_source")
    if estimator_name == "wald-v1":
        # wald 路径没有单独的 D61 毛下界：块必须显式全空（不是缺失）——
        # "存在且为空"让 schema 形状对两种估计器统一，缺块即拒。
        for f in ("version", "selected_layer", "n_rows", "planned_days",
                  "visible_days", "lower_gross", "frozen"):
            if d61[f] is not None:
                raise _err(
                    f"{where}.{f} 在 wald-v1 估计器下必须为 null（wald 无单独"
                    f"D61 毛下界；净下界由 d40 行与成本复算），"
                    f"收到 {d61[f]!r}")
        return

    # —— v2a：先核版本（只存 lower_gross 也须核），再分派数值路径 ——
    version = _require_str(d61["version"], f"{where}.version")
    if version not in D61_VERSIONS:
        raise _err(
            f"{where}.version 须精确等于已签准的 D61 核版本 {D61_VERSIONS[0]!r}"
            f"（D127：k1 绑定现核的 ln 900 半径；其余名称在另签前拒绝），"
            f"收到 {version!r}")
    if d61["selected_layer"] not in LAYERS:
        raise _err(f"{where}.selected_layer 须为 {LAYERS} 之一，"
                   f"收到 {d61['selected_layer']!r}")
    if d61["n_rows"] is not None:
        raise _err(f"{where}：v2a 按计划/可见日数计，n_rows 须为 null")
    _int_at(d61, "planned_days", where, minimum=1)
    _int_at(d61, "visible_days", where, minimum=0)
    if not isinstance(support, dict) or not isinstance(support.get("bounds"), dict):
        raise _err(f"{where}：v2a 的 D61 校验需要已核过的支持契约"
                   "（validate_model_v2 传入 support.bounds）")
    bounds = support["bounds"]
    # a = min(bounds[o][0])：先按原值取最小（int/float 的精确比较），再要求它可精确
    # 表示为有限 binary64（核的输入要求；有损整数在此拒）；不得在校验器里写死常数。
    a_raw = min(bounds[o][0] for o in OUTCOMES_V2)
    try:
        a_float = _require_binary64(a_raw, "全局支持下端 a（support.bounds 下端的最小值）")
    except ModelSchemaError as e:
        raise _err("全局支持下端 a 须可精确表示为有限 binary64（核的输入要求）："
                   f"{e}") from e
    a = Fraction(a_float)
    b_max = Fraction(_require_finite(max(bounds[o][1] for o in OUTCOMES_V2),
                                     "support.bounds 上端的最大值"))
    lower = (None if d61["lower_gross"] is None
             else _require_binary64(d61["lower_gross"], f"{where}.lower_gross"))
    frozen = d61["frozen"]
    if lower is None and frozen is None:
        raise _err(
            f"{where}：v2a 的 lower_gross 与 frozen 不得同时为 null（三种合法写法："
            "直存 / 仅四键 / 双写；D127）")
    if frozen is None:
        # 直存路径：接受核实际返回的有限下界。
        if not a <= Fraction(lower) <= b_max:
            raise _err(
                f"{where}.lower_gross ({lower!r}) 须落在 [全局支持下端 a, 最大上端] "
                f"[{a_float!r}, {float(b_max)!r}] 内")
        return
    if not isinstance(frozen, dict):
        raise _err(f"{where}.frozen 须为键集恰为 {D61_FROZEN_KEYS} 的 JSON 对象，"
                   f"或 null（直存），收到 {type(frozen).__name__}")
    _keys(frozen, D61_FROZEN_KEYS, f"{where}.frozen")
    nums = {k: _require_binary64(frozen[k], f"{where}.frozen[{k!r}]")
            for k in D61_FROZEN_KEYS}
    if not nums["radius"] > 0.0:
        raise _err(f"{where}.frozen.radius 须 > 0（有目标计划日且支持区间严格递增），"
                   f"收到 {nums['radius']!r}")
    center = Fraction(nums["center"])
    mean_w = Fraction(nums["mean_w"])
    radius = Fraction(nums["radius"])
    # 按精确二进制值转有理数后计算；down64 只在各表达式出口执行一次。
    lower_exact = _down64(max(a, center - abs(center - mean_w) - radius))
    guard_exact = _down64(max(a, mean_w - radius))
    if not _same_binary64(nums["guard"], guard_exact):
        raise _err(
            f"{where}.frozen.guard ({nums['guard']!r}) 与按四键复得的保护下界 "
            f"({guard_exact!r}) 8 字节不同（差一 ulp 或零的符号位不同即拒）")
    if lower is not None and not _same_binary64(lower, lower_exact):
        raise _err(
            f"{where}.lower_gross ({lower!r}) 与按四键复得的毛下界 "
            f"({lower_exact!r}) 8 字节不同（核下界与导出半径的复得值不一致时"
            "应直存、不写四键）")
    # 支持上界（GLM-5.4／max 定点补审 B-1；codex 2026-12-03 合并裁决 Q2）：直存路径
    # 早已核 [a, max(b_o)]，这里补齐带四键的两条路径——复得的 L 与 G 均须不高于
    # max(b_o)。位等只证明四键与 lower_gross 互相自洽，自洽的越界值（核产不出、普通
    # JSON 手造可得）此前能从装载入口进入。仅四键路径的上界是新增收紧：否则删掉同一
    # 记录的 lower_gross 仍可交付越界的毛下界。两者都取 max(a, …)，下端不必再核。超出量只在
    # 精确差放得进 binary64 时用浮点写法，否则打印精确有理数（_excess_text）。
    inside = f"[全局支持下端 a, 最大上端] [{a_float!r}, {float(b_max)!r}]"
    if Fraction(lower_exact) > b_max:
        raise _err(
            f"{where}：{'lower_gross 与' if lower is not None else ''}按四键复得的毛下界 L "
            f"({lower_exact!r}) 高于最大上端 {float(b_max)!r}（超出 "
            f"{_excess_text(Fraction(lower_exact) - b_max)}）；须落在 {inside} 内")
    if Fraction(guard_exact) > b_max:
        raise _err(
            f"{where}：frozen.guard 与按四键复得的保护下界 G ({guard_exact!r}) 高于最大上端 "
            f"{float(b_max)!r}（超出 {_excess_text(Fraction(guard_exact) - b_max)}）；须落在 {inside} 内")



def _validate_cost(cost: dict) -> None:
    _keys(cost, ("unit", "weighting", "per_pair"), "cost")
    if cost["unit"] != COST_UNIT_V2:
        raise _err(f"cost.unit 必须是 {COST_UNIT_V2!r}（净 EV 与门都是 R 口径"
                   f"算术），收到 {cost['unit']!r}")
    if cost["weighting"] not in WEIGHTINGS:
        raise _err(f"cost.weighting 须为 {WEIGHTINGS} 之一，"
                   f"收到 {cost['weighting']!r}")
    per_pair = cost["per_pair"]
    if not isinstance(per_pair, dict) or not per_pair:
        raise _err("cost.per_pair 须为非空 dict（'局面|动作' → 成本）")
    for pair, entry in per_pair.items():
        _require_str(pair, "cost.per_pair 键")
        situation, sep, action = pair.partition("|")
        if not sep or not situation or not action:
            raise _err(f"cost.per_pair 键须为 '<局面>|<动作>'，收到 {pair!r}")
        if not isinstance(entry, dict):
            raise _err(f"cost.per_pair[{pair!r}] 须为 dict")
        day = cost["weighting"] == "day"
        _keys(entry, DAY_COST_KEYS if day else ROW_COST_KEYS, f"cost.per_pair[{pair!r}]")
        c = _num_at(entry, "c", f"cost.per_pair[{pair!r}]")
        if c < 0.0 or _same_binary64(c, -0.0):
            raise _err(f"cost.per_pair[{pair!r}].c 须 ≥ 0 且不得为 -0.0，收到 {c!r}")
        _int_at(entry, "n", f"cost.per_pair[{pair!r}]", minimum=1)
        _require_str(entry["source"], f"cost.per_pair[{pair!r}].source")
        if day:
            _validate_day_cost_entry(entry, f"cost.per_pair[{pair!r}]")


def _validate_day_cost_entry(entry: dict, where: str) -> None:
    """日权 `per_pair` 的分子分母（D127 三-3）：`numerator` 是非负有限 R 数（允许
    小数和零；同一机会集合逐日平均成本之和）；`denominator` 是实际参与的不同 UTC
    日数（正整数，拒 bool；超出 binary64 范围的整数在算商时受控拒）；`c` 须等于
    所存分子除以分母的 binary64 商（8 字节相同）——禁止从 `c*n` 补造。负零按
    8 字节拒：`c` 与 `numerator` 同为 -0.0 时商位等成立（-0.0 / n 就是 -0.0），
    位等拦不住，须由这里拒。"""
    numerator = _require_finite(entry["numerator"], f"{where}.numerator")
    if numerator < 0.0 or _same_binary64(numerator, -0.0):
        raise _err(f"{where}.numerator 须 ≥ 0 且不得为 -0.0，收到 {numerator!r}")
    denominator = _require_int(entry["denominator"], f"{where}.denominator",
                               minimum=1)
    c = _require_finite(entry["c"], f"{where}.c")
    try:
        quotient = numerator / denominator
    except OverflowError as e:
        # 超范围整数转 float 失败（int too large to convert to float）——与
        # `_require_finite` 的溢出同一口径：受控拒、指位、带原值，不外泄。
        raise _err(f"{where}.denominator 的整数超出 binary64 范围（溢出），收到 "
                   f"{denominator!r}") from e
    if not _same_binary64(c, quotient):
        raise _err(
            f"{where}.c={c!r} 须等于所存分子除以分母的 binary64 商"
            f"（{numerator!r} / {denominator} = {quotient!r}）"
            "——禁止从 c*n 补造")


# --------------------------------------------------------------- 构造助手


def cost_pair(*, c: float, n: int, source: str, numerator=None,
              denominator=None) -> dict:
    """cost.per_pair 的一个值：`c_j`（平均来回成本，R）、样本/分母 `n`、来源。

    日权口径（D127 三-3）另给 `numerator`（逐日平均成本之和，R）与 `denominator`
    （参与的 UTC 日数），须成对出现，`c` 须等于分子除以分母的 binary64 商；行权
    不给这两项。"""
    if (numerator is None) != (denominator is None):
        raise _err("cost_pair 的 numerator 与 denominator 须成对出现（日权口径）")
    entry = {"c": c, "n": n, "source": source}
    if numerator is not None:
        entry.update(numerator=numerator, denominator=denominator)
        _validate_day_cost_entry(entry, "cost_pair")
    return entry


def validate_day_id(value) -> str:
    """严格往返一致的 `YYYY-MM-DD`（D127 三-3）：`date.fromisoformat` 后
    `isoformat()` 须得原串——基本格式 `20270104`、带时间的串、空白、非字符串一律拒。"""
    if not isinstance(value, str) or len(value) != 10:
        raise _err(f"机会日须为 'YYYY-MM-DD' 字符串，收到 {value!r}")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as e:
        raise _err(f"机会日不是合法日期：{value!r}（{e}）") from e
    if parsed.isoformat() != value:
        raise _err(f"机会日须严格往返一致（'YYYY-MM-DD'），收到 {value!r}")
    return value


def denominator_id_for_days(day_ids) -> str:
    """计价层 `denominator_id`（D127 三-3）：输入为实际参与日权成本的非空 UTC 机会日
    集合；去重、升序，按 UTF-8 紧凑 JSON 数组编码，取 SHA-256 `hexdigest()` 前 16
    个字符。集合同序不敏感、增删一日即变；短哈希不能证明日内信号相同——对账另由
    :func:`reconcile_day_pricing` 按机会批次核。"""
    if isinstance(day_ids, (str, bytes)) or not isinstance(day_ids, Iterable):
        raise _err("机会日集合须为可迭代的 'YYYY-MM-DD' 序列，收到 "
                   f"{type(day_ids).__name__}")
    try:
        days = sorted({validate_day_id(d) for d in day_ids})
    except TypeError as e:
        raise _err(f"机会日集合不可迭代：{e}") from e
    if not days:
        raise _err("机会日集合为空——日权成本须有参与日")
    payload = json.dumps(days, ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
    return DAYS_ID_PREFIX + hashlib.sha256(payload).hexdigest()[:16]


@dataclass(frozen=True)
class DayEqualCost:
    """日等权成本（T236-a K10；D127 三-3）：`numerator` = 同一机会集合内逐日平均
    成本之和（R）；`denominator` = 参与日等权平均的 UTC 日数（正整数）；
    `c = numerator / denominator` 可复算；`day_ids` 升序，`per_day_means` 与之对齐。"""

    numerator: float
    denominator: int
    c: float
    day_ids: tuple[str, ...]
    per_day_means: tuple[float, ...]


def _fsum_exact(values, where: str) -> float:
    """`math.fsum`；有限输入的精确和也可能超出 binary64 范围，溢出转 ModelSchemaError。"""
    try:
        return math.fsum(values)
    except OverflowError as e:
        raise _err(f"{where} 的精确和溢出 binary64 范围（{e}）") from e


def day_equal_weight_cost(costs_by_day) -> DayEqualCost:
    """按机会日等权聚合成本：**每个 UTC 日只贡献一份权重**（该日各信号成本的
    平均值），不按信号数放大分母——同日多信号共享同一份分母。求和用 `math.fsum`
    （结果与输入顺序无关）。空映射、空日、负成本、非有限数、bool、非严格日期键全拒。"""
    if not isinstance(costs_by_day, Mapping) or not costs_by_day:
        raise _err("costs_by_day 须为非空映射（机会日 → 该日各信号成本）")
    per_day: list[tuple[str, float]] = []
    for day_id, costs in costs_by_day.items():
        validate_day_id(day_id)
        if isinstance(costs, (str, bytes)) or not isinstance(costs, Sequence) \
                or not costs:
            raise _err(f"机会日 {day_id!r} 的成本须为非空数值序列")
        values = [_require_finite(x, f"cost[{day_id!r}]") for x in costs]
        for x in values:
            if x < 0.0:
                raise _err(f"机会日 {day_id!r} 的成本须 ≥ 0，收到 {x!r}")
        per_day.append((day_id, _fsum_exact(values, f"cost[{day_id!r}]") / len(values)))
    per_day.sort(key=lambda item: item[0])
    day_ids = tuple(d for d, _ in per_day)
    means = tuple(m for _, m in per_day)
    numerator = _fsum_exact(means, "逐日平均成本之和")
    return DayEqualCost(numerator=numerator, denominator=len(day_ids),
                        c=numerator / len(day_ids), day_ids=day_ids,
                        per_day_means=means)


def day_cost_pair(costs_by_day, *, n: int, source: str) -> dict:
    """由机会日成本映射直接产出日权 `per_pair` 值（分子、分母、商出自同一映射）。"""
    dec = day_equal_weight_cost(costs_by_day)
    return cost_pair(c=dec.c, n=n, source=source, numerator=dec.numerator,
                     denominator=dec.denominator)


def d40_row(*, version: str, selected_layer: str, n_rows=None,
            planned_days=None, visible_days=None, p_win=None, p_loss=None,
            p_time=None, se_win=None, se_loss=None, r_win=None, r_loss=None,
            r_time=None, cost_unit: str = COST_UNIT_V2, cost_source: str) -> dict:
    """estimator.per_cell[].d40：D40 概率行的冻结落点（裁决④）——
    版本、实际回退层、旧式行数（wald）或计划/可见日数（v2a）、概率行八项
    （p3+se2+r3）、成本单位与来源。"""
    return {"version": version, "selected_layer": selected_layer,
            "n_rows": n_rows, "planned_days": planned_days,
            "visible_days": visible_days,
            "p_win": p_win, "p_loss": p_loss, "p_time": p_time,
            "se_win": se_win, "se_loss": se_loss,
            "r_win": r_win, "r_loss": r_loss, "r_time": r_time,
            "cost_unit": cost_unit, "cost_source": cost_source}


def d61_bound(*, version=None, selected_layer=None, n_rows=None,
              planned_days=None, visible_days=None, lower_gross=None,
              frozen=None, cost_unit: str = COST_UNIT_V2,
              cost_source: str) -> dict:
    """estimator.per_cell[].d61：D61 毛下界的冻结落点（裁决④）——
    所用下界（lower_gross）或可复算它的冻结量（frozen），加版本/层/日数/
    成本单位与来源；wald 路径全空（显式 null）。"""
    return {"version": version, "selected_layer": selected_layer,
            "n_rows": n_rows, "planned_days": planned_days,
            "visible_days": visible_days, "lower_gross": lower_gross,
            "frozen": frozen, "cost_unit": cost_unit, "cost_source": cost_source}


def per_cell_entry(*, situation: str, action: str, features: dict,
                   d40: dict, d61: dict) -> dict:
    """estimator.per_cell 的一个条目：目标格 + D40 行 + D61 下界（分别还原）。"""
    return {"target_cell": {"situation": situation, "action": action,
                            "features": dict(features)},
            "d40": d40, "d61": d61}


# --------------------------------------------------------------- 模型级校验


def validate_model_v2(model) -> None:
    """对 schema v2 模型 dict 做全量严格校验；不合格即 `ModelSchemaError`。

    校验清单（§2.3/§5.1 + 裁决④⑤）：
    - 冻结键集（缺/多即拒；`created_utc` 不在其中）；
    - 非有限数整树拒绝；`schema_version` 恰为整数 2（v1 工件明确拒绝——v1 走
      T78 的 v1 真入口，本装载器不回退）；`prob_version` 恰为 "2.0.0"；
    - 卡/策略/数据/训练窗/purge 齐全合法（它们在规范字节里 → 绑定成立）；
    - 六块逐块校验 + 交叉核对：per_cell ⊆ cost.per_pair 且成本来源一致、
      cost.weighting == estimator.unit、support 块与 estimator.support 一致、
      wald 的 D40 行与 prob_table 对应格逐值一致、回退层照 lookup 语义核对、
      v2a 的 D61 块按白名单 `v2a-k1` 核版本、四键/直存与 8 字节位等（D127）、
      全部 (局面, 动作) ⊆ catalog.allowed、v2 无 na 格。
    """
    if not isinstance(model, dict):
        raise _err(f"模型须为 dict，收到 {type(model).__name__}")
    _reject_non_finite(model, "model")
    _keys(model, V2_MODEL_KEYS, "model")
    sv = model["schema_version"]
    if isinstance(sv, bool) or not isinstance(sv, int) \
            or sv != SCHEMA_VERSION_V2:
        if sv == 1 and not isinstance(sv, bool):
            raise _err(
                "model.schema_version=1 是 v1 工件——v1 走 T78 的 v1 真入口"
                "（LevelDecisionV1），v2 装载器不认 v1、不静默回退（用例 6(e)）")
        raise _err(f"model.schema_version 必须是整数 "
                   f"{SCHEMA_VERSION_V2}，收到 {sv!r}")
    if model["prob_version"] != PROB_VERSION_V2:
        raise _err(f"model.prob_version 与 schema 版本不匹配：v2 要求 "
                   f"{PROB_VERSION_V2!r}，收到 {model['prob_version']!r}")

    # —— 身份字段（进规范字节 → 绑定卡/策略/数据/训练窗/purge）——
    _require_str(model["card"], "model.card")
    ref = _require_str(model["strategy_ref"], "model.strategy_ref")
    if ":" not in ref:
        raise _err(f"model.strategy_ref 须为 '<模块>:<类>'，收到 {ref!r}")
    _require_str(model["strategy_sha"], "model.strategy_sha")
    symbols = model["symbols"]
    if isinstance(symbols, str) or not isinstance(symbols, (list, tuple)) \
            or not symbols:
        raise _err(f"model.symbols 须为非空列表，收到 {symbols!r}")
    for s in symbols:
        _require_str(s, "model.symbols 项")
    if len(set(symbols)) != len(symbols):
        raise _err(f"model.symbols 有重复项：{symbols!r}")
    timeframe = _require_str(model["timeframe"], "model.timeframe")
    if timeframe != timeframe.upper():
        raise _err(f"model.timeframe 须为大写（收到 {timeframe!r}）")
    window = model["fit_window"]
    if not isinstance(window, dict):
        raise _err("model.fit_window 须为 dict")
    _keys(window, ("start", "end"), "model.fit_window")
    start = _parse_fit_window_bound(window["start"], "model.fit_window.start")
    end = _parse_fit_window_bound(window["end"], "model.fit_window.end")
    if start > end:
        raise _err(f"model.fit_window 起点须 ≤ 终点，收到 {window!r}")
    _int_at(model, "purge_bars", "model", minimum=0)
    data_sha = model["data_sha256"]
    if not isinstance(data_sha, dict):
        raise _err("model.data_sha256 须为 dict（品种 → 数据哈希）")
    if set(data_sha) != set(symbols):
        raise _err(
            f"model.data_sha256 的键 {sorted(data_sha)} 必须恰好覆盖 "
            f"model.symbols {sorted(symbols)}——数据身份逐品种进哈希")
    for s, h in data_sha.items():
        _hex64(h, f"model.data_sha256[{s!r}]")
    _require_str(model["cost_model_version"], "model.cost_model_version")
    bracket = model["bracket"]
    if not isinstance(bracket, dict):
        raise _err("model.bracket 须为 dict")
    _keys(bracket, ("sl_atr", "tp_atr", "horizon_bars"), "model.bracket")
    for k in ("sl_atr", "tp_atr"):
        if _num_at(bracket, k, "model.bracket") <= 0.0:
            raise _err(f"model.bracket.{k} 须 > 0")
    _int_at(bracket, "horizon_bars", "model.bracket", minimum=1)

    # —— 六块 ——
    tie_order = _validate_catalog(model["catalog"])
    feature_names = _validate_features(model["features"])
    _validate_cost(model["cost"])
    support_block = model["support"]
    _validate_support_block(support_block)
    _validate_prob_table(model["prob_table"], feature_names)

    estimator = model["estimator"]
    if not isinstance(estimator, dict):
        raise _err("estimator 块须为 dict")
    _keys(estimator, ("name", "lb_z", "unit", "support", "per_cell"),
          "estimator")
    name = estimator["name"]
    if name not in ESTIMATOR_NAMES:
        raise _err(f"estimator.name 须为 {ESTIMATOR_NAMES} 之一，收到 {name!r}")
    unit = estimator["unit"]
    if unit not in ESTIMATOR_UNITS:
        raise _err(f"estimator.unit 须为 {ESTIMATOR_UNITS} 之一，收到 {unit!r}")
    if ESTIMATOR_UNITS.index(unit) != ESTIMATOR_NAMES.index(name):
        raise _err(f"estimator.name/unit 不成对（wald-v1↔row、v2a↔day），"
                   f"收到 {name!r}/{unit!r}")
    lb_z = _num_at(estimator, "lb_z", "estimator")
    if lb_z < 0.0:
        raise _err(f"estimator.lb_z 须 ≥ 0，收到 {lb_z!r}")
    if model["cost"]["weighting"] != unit:
        raise _err(
            f"cost.weighting ({model['cost']['weighting']!r}) 必须与 "
            f"estimator.unit ({unit!r}) 一致（§5.1：row 按行平均、day 按日加权）")
    est_support = estimator["support"]
    if name == "wald-v1":
        if est_support is not None or support_block is not None:
            raise _err(
                "wald-v1 没有支持契约：estimator.support 与顶层 support 块都"
                "必须为 null（显式，不是缺失）")
    else:
        if support_block is None or est_support is None:
            raise _err("v2a 必须带支持契约：estimator.support 与顶层 support"
                       " 块都不得为 null（裁决④：支持契约进哈希）")
        if est_support != support_block:
            raise _err(
                "estimator.support 与顶层 support 块不一致（两处须为同一份"
                "契约，fail-closed）")

    per_cell = estimator["per_cell"]
    if not isinstance(per_cell, (list, tuple)) or not per_cell:
        raise _err("estimator.per_cell 须为非空列表")
    seen_targets: set[tuple] = set()
    allowed = set(model["catalog"]["allowed"])
    for idx, entry in enumerate(per_cell):
        where = f"estimator.per_cell[{idx}]"
        if not isinstance(entry, dict):
            raise _err(f"{where} 须为 dict")
        _keys(entry, ("target_cell", "d40", "d61"), where)
        tc = entry["target_cell"]
        if not isinstance(tc, dict):
            raise _err(f"{where}.target_cell 须为 dict")
        _keys(tc, ("situation", "action", "features"), f"{where}.target_cell")
        sit = _require_str(tc["situation"], f"{where}.target_cell.situation")
        act = _require_str(tc["action"], f"{where}.target_cell.action")
        feats = tc["features"]
        if not isinstance(feats, dict) or set(feats) != set(feature_names):
            raise _err(
                f"{where}.target_cell.features 必须精确匹配 features.names，"
                f"收到 {feats!r}")
        for g, v in feats.items():
            if not isinstance(v, str) or not v:
                raise _err(f"{where}.target_cell.features[{g!r}] 须为非空字符串")
            if v == "na":
                raise _err(f"{where}.target_cell.features 含 'na'——v2 无 na 格")
        tkey = (sit, act, tuple(sorted(feats.items())))
        if tkey in seen_targets:
            raise _err(f"{where} 重复目标格 {tkey} 会静默覆盖，拒绝")
        seen_targets.add(tkey)
        pair = f"{sit}|{act}"
        if f"{sit}:{act}" not in allowed:
            raise _err(f"{where} 的 {sit}:{act} 不在 catalog.allowed 内")
        pair_entry = model["cost"]["per_pair"].get(pair)
        if pair_entry is None:
            raise _err(f"{where} 的成本对 {pair!r} 不在 cost.per_pair 内")
        _validate_d40(entry["d40"], name, f"{where}.d40")
        _validate_d61(entry["d61"], name, f"{where}.d61", support=support_block)
        for sub in ("d40", "d61"):
            if entry[sub]["cost_source"] != pair_entry["source"]:
                raise _err(
                    f"{where}.{sub}.cost_source "
                    f"({entry[sub]['cost_source']!r}) 与 cost.per_pair[{pair!r}]"
                    f".source ({pair_entry['source']!r}) 不一致")
        if name == "wald-v1":
            _crosscheck_wald_d40(entry, model["prob_table"])

    # prob_table 的 (局面, 动作) 也必须落在 catalog.allowed 内
    for p in model["prob_table"]["parents"]:
        if f"{p['situation']}:{p['action']}" not in allowed:
            raise _err(
                f"prob_table.parents 含白名单外的 {p['situation']}:"
                f"{p['action']}——fit 与获准集合须一致")
    for c in model["prob_table"]["cells"]:
        if f"{c['situation']}:{c['action']}" not in allowed:
            raise _err(
                f"prob_table.cells 含白名单外的 {c['situation']}:{c['action']}"
                "——fit 与获准集合须一致")
    for action in model["prob_table"]["base_rates"]:
        if action not in tie_order:
            raise _err(f"prob_table.base_rates 含目录外动作 {action!r}")

    vocab = model["abstention_vocabulary"]
    if not isinstance(vocab, list) or list(vocab) != list(REASON_VOCABULARY):
        raise _err(
            "abstention_vocabulary 必须逐项等于 decision_v2.REASON_VOCABULARY"
            f"（{list(REASON_VOCABULARY)!r}）；未知/缺失/乱序原因码一律拒绝，"
            f"收到 {vocab!r}")


def _cell_entry_for(pt: dict, tc: dict):
    """在 prob_table.cells 里找目标格（键唯一性已由 _validate_prob_table 保证）。"""
    for c in pt["cells"]:
        if (c["situation"], c["action"]) == (tc["situation"], tc["action"]) \
                and c["features"] == tc["features"]:
            return c
    return None


def _require_cell_unavailable(pt: dict, tc: dict, layer: str, where: str) -> None:
    """M1（评审 2026-12-01）反向前提：`ProbTable.lookup` 是确定性的——
    features 与 group_by 精确匹配时（校验已保证），cell 存在且 n ≥ min_cell
    则必返回 cell。声明回退层（parent/action）还必须核"cell 层实际不可用"，
    否则该记录自称的 lookup 实际层与重放的真实行为矛盾。"""
    cell = _cell_entry_for(pt, tc)
    if cell is not None and cell["n"] >= pt["min_cell"]:
        raise _err(
            f"{where}: selected_layer='{layer}' 但目标格存在且 n={cell['n']} ≥ "
            f"min_cell={pt['min_cell']}——lookup 必返回 cell 层，实际层谎报为"
            f"'{layer}'（裁决④：照录 lookup 实际层，两个方向都不许谎报）")


def _crosscheck_wald_d40(entry: dict, pt: dict) -> None:
    """wald 路径：d40 行必须与 prob_table 里它声明的那一层一致——八个浮点
    字段（p_win/p_loss/p_time、se_win/se_loss、r_win/r_loss/r_time）按相对
    容差判等（`_D40_REL_TOL`；两侧都须已过各自取值域校验），n_rows 与声明
    的层必须是 lookup 的真实行为——cell→parent→action 回退链双向核对（层
    谎报 'cell' 与谎报回退层都拒绝；评审 M1；裁决第 5 项）。"""
    d40 = entry["d40"]
    tc = entry["target_cell"]
    sit, act = tc["situation"], tc["action"]
    feats = tc["features"]
    where = "estimator.per_cell[].d40"
    row = {f: d40[f] for f in ("p_win", "p_loss", "p_time", "r_win", "r_loss",
                               "r_time", "se_win", "se_loss")}
    layer = d40["selected_layer"]
    if layer == "cell":
        found = _cell_entry_for(pt, tc)
        if found is None:
            raise _err(f"{where}: selected_layer='cell' 但 prob_table.cells "
                       f"没有格 ({sit}, {act}, {feats})——lookup 不会给出 cell 层")
        if found["n"] < pt["min_cell"]:
            raise _err(f"{where}: 格 n={found['n']} < min_cell="
                       f"{pt['min_cell']}——lookup 会回退父格，实际层不能记 cell")
    elif layer == "parent":
        found = next((p for p in pt["parents"]
                      if (p["situation"], p["action"]) == (sit, act)), None)
        if found is None:
            raise _err(f"{where}: selected_layer='parent' 但 prob_table.parents"
                       f" 没有 ({sit}, {act})")
        _require_cell_unavailable(pt, tc, layer, where)
    else:   # action
        found = pt["base_rates"].get(act)
        if found is None:
            raise _err(f"{where}: selected_layer='action' 但 prob_table."
                       f"base_rates 没有动作 {act!r}")
        _require_cell_unavailable(pt, tc, layer, where)
        parent = next((p for p in pt["parents"]
                       if (p["situation"], p["action"]) == (sit, act)), None)
        if parent is not None:
            raise _err(
                f"{where}: selected_layer='action' 但 prob_table.parents 有 "
                f"({sit}, {act})——cell 不可用时 lookup 返回父格，实际层谎报为"
                "'action'（评审 M1 反向前提）")
    if found["n"] != d40["n_rows"]:
        raise _err(f"{where}: n_rows={d40['n_rows']} 与 prob_table 该层 n="
                   f"{found['n']} 不一致")
    for f, v in row.items():
        x = found[f]
        if abs(x - v) > _D40_REL_TOL * max(1.0, abs(x), abs(v)):
            raise _err(f"{where}: {f}={v!r} 与 prob_table 该层的 {x!r} "
                       "不一致——D40 行两处还原须在相对容差 "
                       f"{_D40_REL_TOL}·max(1,|x|,|y|) 内一致（等号放行；"
                       "裁决第 5 项；n_rows/层/键/版本/哈希仍精确核对）")


# --------------------------------------------------------------- 构造/保存/装载


def build_model_v2(*, card: str, strategy_ref: str, strategy_sha: str,
                   symbols, timeframe: str, fit_window, purge_bars: int,
                   data_sha256, cost_model_version: str, bracket,
                   catalog: dict, features: dict, estimator: dict, cost: dict,
                   support, prob_table: dict) -> dict:
    """从 fit 产出与策略常量构造 schema v2 模型 dict（构造即校验，fail-closed）。

    `abstention_vocabulary` 取自 `decision_v2.REASON_VOCABULARY`（引用其版本，
    不另立副本）；`schema_version`/`prob_version` 由本模块钉死；调用方不传、
    也传不进 `created_utc`（冻结键集没有它——裁决④，见 publish_manifest_v2）。
    """
    model = {
        "schema_version": SCHEMA_VERSION_V2,
        "prob_version": PROB_VERSION_V2,
        "card": card,
        "strategy_ref": strategy_ref,
        "strategy_sha": strategy_sha,
        "symbols": list(symbols),
        "timeframe": timeframe,
        "fit_window": dict(fit_window),
        "purge_bars": purge_bars,
        "data_sha256": dict(data_sha256),
        "cost_model_version": cost_model_version,
        "bracket": dict(bracket),
        "catalog": catalog,
        "features": features,
        "estimator": estimator,
        "cost": cost,
        "support": support,
        "prob_table": prob_table,
        "abstention_vocabulary": list(REASON_VOCABULARY),
    }
    validate_model_v2(model)
    return model


def check_model_identity_v2(model, *, card=None, tie_order=None, symbols=None,
                            timeframe=None, strategy_ref=None,
                            prob_version=None) -> None:
    """研究侧身份交叉核对（用例 6(d)/(g) 的装载侧断言）：把调用方已知的卡 id、
    平手序、品种、时间框、策略引用、prob_version 与模型逐项比对，任一不符即
    拒绝。卡解析与策略类核对归 T237-4 的 `with_model`；本函数供装载器/重放
    在装配前先核身份。"""
    validate_model_v2(model)
    if card is not None and card != model["card"]:
        raise _err(f"模型 card={model['card']!r} 与预期 {card!r} 不一致"
                   "——错卡拒载（fail-closed，用例 6(d)）")
    if tie_order is not None \
            and list(tie_order) != list(model["catalog"]["tie_order"]):
        raise _err(
            f"模型 catalog.tie_order={model['catalog']['tie_order']!r} 与卡的"
            f"平手序 {list(tie_order)!r} 不一致——错序拒载（用例 6(g)）")
    if symbols is not None and list(symbols) != list(model["symbols"]):
        raise _err(f"模型 symbols={model['symbols']!r} 与预期 "
                   f"{list(symbols)!r} 不一致——错身份拒载")
    if timeframe is not None and timeframe != model["timeframe"]:
        raise _err(f"模型 timeframe={model['timeframe']!r} 与预期 "
                   f"{timeframe!r} 不一致——错身份拒载")
    if strategy_ref is not None and strategy_ref != model["strategy_ref"]:
        raise _err(f"模型 strategy_ref={model['strategy_ref']!r} 与预期 "
                   f"{strategy_ref!r} 不一致——错策略拒载")
    if prob_version is not None and prob_version != model["prob_version"]:
        raise _err(f"模型 prob_version={model['prob_version']!r} 与预期 "
                   f"{prob_version!r} 不一致")


def save_model_v2(model: dict, root) -> tuple[str, str]:
    """校验后按规范字节原子写出 `<root>/<卡>/<sha256>.json`（蓝图附录 B 布局），
    返回 (路径, sha256)。同一模型两次生成的字节与哈希相同（幂等覆盖）。"""
    validate_model_v2(model)
    data = _canonical_bytes(model)
    digest = hashlib.sha256(data).hexdigest()
    card = _require_str(model["card"], "model.card")
    root = Path(root)
    path = root / card / f"{digest}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_bytes(path, data)
    return str(path), digest


def load_model_v2(path, *, expected_sha256: str) -> dict:
    """读取并校验 schema v2 模型文件（fail-closed）：
    文件不可读/哈希不符/非法 JSON → `artifact.ModelIntegrityError`（与 v1 同
    语义）；非有限数/schema 不合格/v1 工件 → `ModelSchemaError`。装载期不做
    任何 `fit`。"""
    p = Path(path)
    try:
        data = p.read_bytes()
    except OSError as e:
        raise ModelIntegrityError(f"模型文件不可读：{p.name}（{e}）") from e
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ModelIntegrityError(
            f"模型文件 {p.name} 哈希与预期不符（fail-closed）")
    try:
        model = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise ModelIntegrityError(f"模型文件 {p.name} 不是合法 JSON：{e}") from e
    validate_model_v2(model)
    return model


# --------------------------------------------------------------- 旁置 manifest


def _validate_code_files(code_files) -> dict:
    if not isinstance(code_files, dict) or not code_files:
        raise _err("code_files 须为非空 dict（相对路径 → 源文件 SHA-256）")
    for rel, h in code_files.items():
        _require_str(rel, "code_files 路径")
        if "\\" in rel or rel.startswith("/") or rel.startswith("\\") \
                or re.fullmatch(r"[A-Za-z]:", rel[:2]):
            raise _err(f"code_files 路径须为正斜杠相对路径，收到 {rel!r}")
        parts = rel.split("/")
        if any(p in ("", ".", "..") for p in parts):
            raise _err(f"code_files 路径不得含空段/./..，收到 {rel!r}")
        _hex64(h, f"code_files[{rel!r}]")
    return dict(code_files)


def code_sha256(code_files: dict) -> str:
    """`code_sha256` = code_files 映射**规范字节**（UTF-8、键排序、紧凑分隔）的
    SHA-256（第六份裁决③）。"""
    files = _validate_code_files(code_files)
    return hashlib.sha256(_canonical_bytes(files)).hexdigest()


def build_manifest_v2(*, model_sha256: str, created_utc, code_files: dict) -> dict:
    """构造旁置 manifest dict：`manifest_version=1`、`model_sha256`、
    `created_utc`（规范 Z 形式）、`code_sha256`、`code_files`。`created_utc`
    不进模型——它属于生成时刻，只出现在这里（裁决④）。"""
    _hex64(model_sha256, "model_sha256")
    files = _validate_code_files(code_files)
    return {
        "manifest_version": MANIFEST_VERSION,
        "model_sha256": model_sha256,
        "created_utc": _instant(created_utc, "created_utc"),
        "code_sha256": code_sha256(files),
        "code_files": files,
    }


def publish_manifest_v2(model_root, *, card: str, model_sha256: str,
                        created_utc, code_files: dict) -> tuple[str, str]:
    """原子发布旁置 manifest 到 `<模型根>/<卡>/manifests/
    <model_sha256>.<manifest_sha256>.json`，返回 (路径, manifest_sha256)。
    manifest 自身 SHA 取文件规范字节、放进文件名（第六份裁决③）；同模型不同
    生成记录（不同 created_utc/code_files）文件名不同、可以共存；同内容重复
    发布为幂等覆盖（原子写）。"""
    _require_str(card, "card")
    manifest = build_manifest_v2(model_sha256=model_sha256,
                                 created_utc=created_utc,
                                 code_files=code_files)
    data = _canonical_bytes(manifest)
    digest = hashlib.sha256(data).hexdigest()
    root = Path(model_root)
    path = root / card / "manifests" / f"{model_sha256}.{digest}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_bytes(path, data)
    return str(path), digest


def load_manifest_v2(path, *, expected_model_sha256=None) -> dict:
    """读取并校验旁置 manifest：文件名须为 `<model_sha256>.<manifest_sha256>.json`
    布局，内容哈希必须等于文件名里的 manifest_sha256（不符 → IntegrityError）；
    字段五键、版本、Z 形式时刻、code_files 映射与 code_sha256 一致性全部核过
    （不符 → ModelSchemaError）。"""
    p = Path(path)
    try:
        data = p.read_bytes()
    except OSError as e:
        raise ModelIntegrityError(f"manifest 文件不可读：{p.name}（{e}）") from e
    stem = p.stem
    parts = stem.split(".")
    if len(parts) != 2:
        raise ModelIntegrityError(
            f"manifest 文件名 {p.name!r} 不符合 "
            "<model_sha256>.<manifest_sha256>.json 布局（fail-closed）")
    fname_model_sha, fname_manifest_sha = (_hex64(x, "manifest 文件名段")
                                           for x in parts)
    if hashlib.sha256(data).hexdigest() != fname_manifest_sha:
        raise ModelIntegrityError(
            f"manifest 文件 {p.name} 内容哈希与文件名中的 SHA 不符"
            "（fail-closed）")
    try:
        manifest = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise ModelIntegrityError(f"manifest 文件 {p.name} 不是合法 JSON：{e}") from e
    if not isinstance(manifest, dict):
        raise _err("manifest 须为 JSON 对象")
    _reject_non_finite(manifest, "manifest")
    _keys(manifest, ("manifest_version", "model_sha256", "created_utc",
                     "code_sha256", "code_files"), "manifest")
    mv = manifest["manifest_version"]
    if isinstance(mv, bool) or mv != MANIFEST_VERSION:
        raise _err(f"manifest.manifest_version 必须是 {MANIFEST_VERSION}，"
                   f"收到 {mv!r}")
    model_sha = _hex64(manifest["model_sha256"], "manifest.model_sha256")
    if model_sha != fname_model_sha:
        raise _err("manifest.model_sha256 与文件名中的模型 SHA 不一致"
                   "（fail-closed）")
    _require_stored_instant(manifest["created_utc"], "manifest.created_utc")
    files = _validate_code_files(manifest["code_files"])
    if manifest["code_sha256"] != code_sha256(files):
        raise _err("manifest.code_sha256 与 code_files 规范字节的 SHA 不一致"
                   "（fail-closed）")
    if expected_model_sha256 is not None \
            and model_sha != _hex64(expected_model_sha256,
                                    "expected_model_sha256"):
        raise _err(f"manifest 引用的模型 {model_sha!r} 与预期 "
                   f"{expected_model_sha256!r} 不符——错模型拒载（fail-closed）")
    return manifest


# --------------------------------------------------------------- 名字映射


def timepoint_utc_to_decision_utc(value) -> str:
    """`TradeKey.timepoint_utc`（决策适配器的键字段）→ 共用字段表的
    `decision_utc`（机会层字段）：同一时刻的两个名字，规范化为同一 Z 串。
    写法冻结：必须带偏移的 RFC 3339、`Z` 大写（小写 z / naive 拒绝）。"""
    return _normalize_timepoint(value, "timepoint_utc→decision_utc")


def decision_utc_to_timepoint_utc(value) -> str:
    """`decision_utc`（机会层）→ `TradeKey.timepoint_utc`：同一映射的逆用。"""
    return _normalize_timepoint(value, "decision_utc→timepoint_utc")


# --------------------------------------------------------------- trade_key 编解码


def trade_key_to_dict(tk: TradeKey) -> dict:
    """`TradeKey`（可哈希元组）→ 规范 JSON 可放的字段 dict（15 键，字段名照录）。"""
    if not isinstance(tk, TradeKey):
        raise TypeError(f"须为 TradeKey，收到 {type(tk).__name__}")
    return dict(tk._asdict())


def trade_key_from_dict(d: dict) -> TradeKey:
    """字段 dict → `TradeKey`（走 `decision_v2.trade_key` 全量校验与规范化）。"""
    if not isinstance(d, dict):
        raise TypeError(f"须为 dict，收到 {type(d).__name__}")
    _keys(d, set(TradeKey._fields), "trade_key")
    return trade_key(**d)


# --------------------------------------------------------------- 机会层


def _validate_opportunity_fields(opp) -> None:
    """机会层 14 字段的结构校验（`Opportunity` 与 `LegacyOpportunity` 共用；
    `opportunity_id` 的格式核验不在此——两类各自做）。"""
    if not isinstance(opp.trade_key, TradeKey):
        raise TypeError(
            f"trade_key 须为 TradeKey，收到 {type(opp.trade_key).__name__}")
    signal = _instant(opp.signal_bar_open_utc, "signal_bar_open_utc")
    object.__setattr__(opp, "signal_bar_open_utc", signal)
    decision = _instant(opp.decision_utc, "decision_utc")
    object.__setattr__(opp, "decision_utc", decision)
    day = _require_str(opp.day_id, "day_id")
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        raise _err(f"day_id 须为 'YYYY-MM-DD'，收到 {day!r}") from None
    if day != signal[:10]:
        raise _err(
            f"day_id ({day!r}) 必须取触发信号根的 UTC 开盘日 "
            f"（signal_bar_open_utc={signal!r} 的日期部分）——不是决策时点"
            "的日（裁决②四层表）")
    if decision != opp.trade_key.timepoint_utc:
        raise _err(
            f"decision_utc ({decision!r}) 必须等于 trade_key.timepoint_utc "
            f"({opp.trade_key.timepoint_utc!r})——同一时刻的两个名字"
            "（名字映射已冻结）")
    if _require_str(opp.symbol, "symbol") != opp.trade_key.symbol:
        raise _err("symbol 与 trade_key.symbol 不一致")
    if _require_str(opp.card_version, "card_version") \
            != opp.trade_key.card_version:
        raise _err("card_version 与 trade_key.card_version 不一致")
    if _require_str(opp.entry_kind, "entry_kind") \
            != opp.trade_key.entry_kind:
        raise _err("entry_kind 与 trade_key.entry_kind 不一致")
    if _require_str(opp.entry_policy_hash, "entry_policy_hash") \
            != opp.trade_key.entry_policy_hash:
        raise _err("entry_policy_hash 与 trade_key.entry_policy_hash 不一致")
    _require_str(opp.situation, "situation")
    _require_str(opp.action, "action")
    if not isinstance(opp.target_cell, dict):
        raise _err("target_cell 须为 dict")
    _keys(opp.target_cell, ("situation", "action", "features"),
          "target_cell")
    if _require_str(opp.target_cell["situation"],
                    "target_cell.situation") != opp.situation \
            or _require_str(opp.target_cell["action"],
                            "target_cell.action") != opp.action:
        raise _err("target_cell 的局面/动作必须与本层 situation/action 一致")
    feats = opp.target_cell["features"]
    if not isinstance(feats, dict):
        raise _err("target_cell.features 须为 dict")
    for g, v in feats.items():
        if not isinstance(v, str) or not v:
            raise _err(f"target_cell.features[{g!r}] 须为非空字符串")
        if v == "na":
            raise _err("target_cell.features 含 'na'——特征不可得是时点级"
                       "事实（A0_feature_unavailable），不落格")
    if not isinstance(opp.planned, bool):
        raise _err(f"planned 须为 bool，收到 {opp.planned!r}")
    if opp.exclusion_reason is not None \
            and opp.exclusion_reason not in EXCLUSION_REASONS:
        raise _err(
            f"exclusion_reason 只允许决策时已知的机械失格 "
            f"{EXCLUSION_REASONS} 或 null，收到 {opp.exclusion_reason!r}"
            "——定价判定/时点级判定不是机会层排除")


def _opportunity_payload(opp) -> dict:
    """机会层 14 键的 dict（`Opportunity` 与 `LegacyOpportunity` 共用）。"""
    return {"opportunity_id": opp.opportunity_id,
            "day_id": opp.day_id,
            "signal_bar_open_utc": opp.signal_bar_open_utc,
            "decision_utc": opp.decision_utc,
            "symbol": opp.symbol,
            "card_version": opp.card_version,
            "trade_key": trade_key_to_dict(opp.trade_key),
            "situation": opp.situation,
            "action": opp.action,
            "target_cell": {"situation": opp.target_cell["situation"],
                            "action": opp.target_cell["action"],
                            "features": dict(opp.target_cell["features"])},
            "entry_kind": opp.entry_kind,
            "entry_policy_hash": opp.entry_policy_hash,
            "planned": opp.planned,
            "exclusion_reason": opp.exclusion_reason}


def _opportunity_from_dict(cls, d: dict):
    """机会层 dict → `cls`（14 键冻结；`trade_key` 走全量校验）。"""
    if not isinstance(d, dict):
        raise TypeError(f"须为 dict，收到 {type(d).__name__}")
    _keys(d, ("opportunity_id", "day_id", "signal_bar_open_utc",
              "decision_utc", "symbol", "card_version", "trade_key",
              "situation", "action", "target_cell", "entry_kind",
              "entry_policy_hash", "planned", "exclusion_reason"),
          "opportunity")
    payload = dict(d)
    payload["trade_key"] = trade_key_from_dict(d["trade_key"])
    return cls(**payload)


@dataclass(frozen=True)
class Opportunity:
    """决策时已知的机会（第六份裁决②四层表第一层；冻结字段 14 项）。

    - `day_id` 取**触发信号根** UTC 开盘日（不是决策时点的日），跨局面/动作
      共用；机会在看结局前建立。
    - `decision_utc`（本层字段）与 `trade_key.timepoint_utc`（适配器键字段）
      是同一时刻的两个名字——构造时强制相等；显式转换函数见
      `timepoint_utc_to_decision_utc` / `decision_utc_to_timepoint_utc`。
    - `signal_bar_open_utc` 由本层携带，`TradeKey` 结构上没有它的落点
      （T237-2 留下的名字分歧②就此冻结）。
    - 等待期限、取消规则和 K 由版本化键（`trade_key` 的键内字段）给出。
    - `exclusion_reason` 只允许决策时已知的机械失格（`EXCLUSION_REASONS`）。
    - `opportunity_id` 只收 v1 机会 ID（`opp:tk-v1:<64 位小写十六进制>`：完整 15
      字段键规范化后的规范 JSON 做 SHA-256；构造时与 `trade_key` 复算核对，D127
      第一批①）。旧可读串只在 `LegacyOpportunity`（历史读入口）出现。
    - 实际成交根 `e′` 在本层**没有落点**（只进 `LabelRecord`）。
    统计对象（机会分母、日内聚合）归 T236-c 签；本层只定字段与校验。
    """

    opportunity_id: str
    day_id: str
    signal_bar_open_utc: str
    decision_utc: str
    symbol: str
    card_version: str
    trade_key: TradeKey
    situation: str
    action: str
    target_cell: dict
    entry_kind: str
    entry_policy_hash: str
    planned: bool
    exclusion_reason: str | None

    def __post_init__(self):
        _require_str(self.opportunity_id, "opportunity_id")
        _validate_opportunity_fields(self)
        try:
            verify_opportunity_id(self.opportunity_id,
                                  trade_key_to_dict(self.trade_key))
        except OpportunityIdError as e:
            raise _err(str(e)) from e

    def to_dict(self) -> dict:
        return _opportunity_payload(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Opportunity":
        return _opportunity_from_dict(cls, d)


# ------------------------------------------------- 旧报告读入口与跨版联结


@dataclass(frozen=True)
class LegacyOpportunity:
    """切换前的机会记录（旧可读机会串）在历史读入口的展示视图（D127 第一批⑤）。

    字段与 `Opportunity` 相同（14 项、同一套字段校验），但 `opportunity_id` 是
    主线旧写端的已知旧记录格式 `opp:{卡版本}:{时点}:{动作}`（或更早的非 `opp:`
    旧串），原串保留、不规范化。已知旧记录格式还须与完整键原样重建核对
    （卡版本与时点取 `trade_key`，动作取本记录 `action`）。本类只用于读旧报告
    ——新写入口只收 `Opportunity`（v1 机会 ID）。
    """

    opportunity_id: str
    day_id: str
    signal_bar_open_utc: str
    decision_utc: str
    symbol: str
    card_version: str
    trade_key: TradeKey
    situation: str
    action: str
    target_cell: dict
    entry_kind: str
    entry_policy_hash: str
    planned: bool
    exclusion_reason: str | None

    def __post_init__(self):
        _require_str(self.opportunity_id, "opportunity_id")
        try:
            kind, _ = classify_opportunity_id(self.opportunity_id)
            if kind != "legacy":
                raise OpportunityIdError(
                    "LegacyOpportunity 只收旧可读串，收到 v1 机会 ID "
                    f"{self.opportunity_id!r}")
            _validate_opportunity_fields(self)
            if self.opportunity_id[:4] == "opp:":
                verify_legacy_opp(self.opportunity_id,
                                  trade_key_to_dict(self.trade_key),
                                  action=self.action)
        except OpportunityIdError as e:
            raise _err(str(e)) from e

    def to_dict(self) -> dict:
        return _opportunity_payload(self)

    @classmethod
    def from_dict(cls, d: dict) -> "LegacyOpportunity":
        return _opportunity_from_dict(cls, d)


def opportunity_from_report(d: dict) -> "Opportunity | LegacyOpportunity | dict":
    """历史报告读入口（单条机会记录；D127 第一批⑤）。

    - v1 机会 ID → 严格 `Opportunity`（新写入口的同一套校验）；
    - 旧可读串且记录带完整 15 字段键 → `LegacyOpportunity`（已知旧记录格式另做
      原样重建核对）——可建桥、可跨版联结；
    - 旧可读串但记录缺完整键 → 记录的展示副本（普通 dict，原字段照录、不做
      结构校验）——仍可展示，但不能联结；
    - 以 `opp:` 开头却不合任一已知格式的串 → 拒绝（不降级为旧串）。
    """
    if not isinstance(d, dict):
        raise TypeError(f"须为 dict，收到 {type(d).__name__}")
    try:
        kind, _ = classify_opportunity_id(d.get("opportunity_id"))
    except (OpportunityIdError, TypeError) as e:
        raise _err(str(e)) from e
    if kind == "v1":
        return Opportunity.from_dict(d)
    try:
        trade_key_from_dict(d.get("trade_key"))
    except (ValueError, TypeError):
        return dict(d)
    return LegacyOpportunity.from_dict(d)


def opportunities_from_run_report(report) -> list:
    """整份运行报告的读入口：`run_to_jsonable` 的 dict，或其规范 JSON 的
    字节/文本；返回逐条 `opportunity_from_report` 的结果列表。"""
    if isinstance(report, (bytes, bytearray)):
        obj = json.loads(_decode_utf8(bytes(report)))
    elif isinstance(report, str):
        obj = json.loads(_decode_utf8(report.encode("utf-8")))
    elif isinstance(report, dict):
        obj = report
    else:
        raise TypeError(f"须为 dict / JSON 字节或文本，收到 {type(report).__name__}")
    if "opportunities" not in obj or not isinstance(obj["opportunities"], list):
        raise _err("运行报告缺 opportunities 列表")
    return [opportunity_from_report(item) for item in obj["opportunities"]]


def bridge_legacy_opportunities(records) -> dict:
    """从读入口得到的旧机会记录建桥：旧串 → v1 机会 ID（D127 第一批⑤）。

    只有带完整 15 字段键的 `LegacyOpportunity` 能建桥；缺完整键的旧记录只能
    展示。同一旧串绑定两个不同完整键即拒绝歧义。
    """
    pairs = []
    for rec in records:
        if not isinstance(rec, LegacyOpportunity):
            raise _err("建桥只收带完整键的 LegacyOpportunity"
                       "（缺完整键的旧记录只能展示，不能联结）")
        pairs.append((rec.opportunity_id, trade_key_to_dict(rec.trade_key)))
    try:
        return bridge_legacy_to_v1(pairs)
    except OpportunityIdError as e:
        raise _err(str(e)) from e


def legacy_ids_for_opportunity(bridge, opportunity: Opportunity) -> tuple:
    """新写入口的 `Opportunity` 经完整键在桥上找到的旧串（按桥的序）；不在
    桥上即拒。"""
    if not isinstance(opportunity, Opportunity):
        raise TypeError(f"须为 Opportunity，收到 {type(opportunity).__name__}")
    try:
        return legacy_ids_for(bridge, trade_key_to_dict(opportunity.trade_key))
    except OpportunityIdError as e:
        raise _err(str(e)) from e


# --------------------------------------------------------------- 标签层


@dataclass(frozen=True)
class LabelRecord:
    """事后标签与可见性（第六份裁决②四层表第二层；冻结字段 11 项）。

    - `fill_status`：filled / confirmed_nofill / unknown（词表 `FILL_STATUSES`）。
    - 确认未成交且无费 → `gross_r = cost_r = net_r = 0`；有实际费用则据实计费
      （gross 仍为 0，net = −cost）。确认未成交**不得**编码成 `time`
      （污染到期率）也**不得**编码成缺失（污染缺失率）——两处显式拒绝。
    - purge、观察段尽头（`end_of_data`）或未观察完 → 三项收益留缺失（None），
      `missing_reason` 必填（词表 `MISSING_REASONS`；D127 D-1）。
    - 已知成交但退出被截尾 → 合法形态"成交可见、收益缺失"。
    - 实际成交根 `e′` 的落点是本层 `fill_time_utc`——机会层与计价层都没有它。
    """

    opportunity_id: str
    followup_cutoff_utc: str
    fill_status: str
    fill_time_utc: str | None
    fill_visible: bool
    payoff_visible: bool
    missing_reason: str | None
    outcome_if_filled: str | None
    gross_r: float | None
    cost_r: float | None
    net_r: float | None

    def __post_init__(self):
        _require_str(self.opportunity_id, "opportunity_id")
        object.__setattr__(
            self, "followup_cutoff_utc",
            _instant(self.followup_cutoff_utc, "followup_cutoff_utc"))
        if not isinstance(self.fill_visible, bool) \
                or not isinstance(self.payoff_visible, bool):
            raise _err("fill_visible/payoff_visible 须为 bool")
        if self.fill_status not in FILL_STATUSES:
            raise _err(f"fill_status 须为 {FILL_STATUSES} 之一，"
                       f"收到 {self.fill_status!r}")
        fill_time = (_instant(self.fill_time_utc, "fill_time_utc")
                     if self.fill_time_utc is not None else None)
        object.__setattr__(self, "fill_time_utc", fill_time)
        if self.fill_visible != (self.fill_status != "unknown"):
            raise _err(
                f"fill_visible 必须等于（fill_status != 'unknown'）："
                f"status={self.fill_status!r} 而 fill_visible="
                f"{self.fill_visible!r}")
        if self.fill_status == "filled":
            if fill_time is None:
                raise _err("fill_status='filled' 必须带 fill_time_utc（e′ 落点）")
        elif fill_time is not None:
            raise _err(f"fill_status={self.fill_status!r} 不得带 fill_time_utc")
        if self.fill_status == "unknown" and self.payoff_visible:
            raise _err("fill_status='unknown'（未观察完）时 payoff_visible "
                       "必须为 False")
        if self.missing_reason is not None \
                and self.missing_reason not in MISSING_REASONS:
            raise _err(f"missing_reason 须为 {MISSING_REASONS} 之一或 null，"
                       f"收到 {self.missing_reason!r}")
        fully_visible = self.fill_visible and self.payoff_visible
        if fully_visible and self.missing_reason is not None:
            raise _err("成交与收益都可见时不得带 missing_reason")
        if not fully_visible and self.missing_reason is None:
            raise _err("未观察完（成交或收益缺失）必须写 missing_reason"
                       "（purge、观察段尽头 end_of_data 或随访未完留缺失"
                       "——裁决③、D127 D-1）")
        if self.outcome_if_filled is not None \
                and self.outcome_if_filled not in OUTCOMES_V2:
            raise _err(f"outcome_if_filled 须为 {OUTCOMES_V2} 之一或 null，"
                       f"收到 {self.outcome_if_filled!r}")
        if self.fill_status == "unknown" and self.outcome_if_filled is not None:
            raise _err(
                "fill_status='unknown'（未观察完）时 outcome_if_filled 必须为"
                " null——成交与否都不可知，'若成交的结局'同样不可知，留着会"
                "污染 outcome 口径（评审 S1）")
        if self.payoff_visible:
            if self.gross_r is None or self.cost_r is None \
                    or self.net_r is None:
                raise _err("payoff_visible=True 时 gross_r/cost_r/net_r 必须"
                           "齐全（缺失走 payoff_visible=False，不混记）")
            gross = _require_finite(self.gross_r, "gross_r")
            cost = _require_finite(self.cost_r, "cost_r")
            net = _require_finite(self.net_r, "net_r")
            if cost < 0.0:
                raise _err(f"cost_r 须 ≥ 0，收到 {cost!r}")
            if abs(net - (gross - cost)) > _P_SUM_TOL * max(
                    1.0, abs(gross), abs(cost)):
                raise _err(f"net_r ({net!r}) 必须 = gross_r − cost_r "
                           f"({gross!r} − {cost!r})——费用只扣一次")
            if self.fill_status == "confirmed_nofill":
                if self.outcome_if_filled is not None:
                    raise _err(
                        "确认未成交不得编码成任何结局——尤其不得编码成 'time'"
                        "（会污染到期率；第六份裁决②四层表）")
                if gross != 0.0:
                    raise _err(
                        "确认未成交没有毛收益：gross_r 必须为 0"
                        "（无费时三项均为零；有实际费用则 cost_r 据实、"
                        "net_r = −cost_r）")
        else:
            if self.gross_r is not None or self.cost_r is not None \
                    or self.net_r is not None:
                raise _err("payoff_visible=False 时三项收益必须全为 null"
                           "（留缺失，不写占位数）")
            if self.fill_status == "confirmed_nofill":
                raise _err(
                    "确认未成交不得编码成缺失 (None, None, None)——会污染缺失"
                    "率；它是可见结局（三项为零或据实计费）")
        if self.fill_status == "filled":
            if self.payoff_visible and self.outcome_if_filled is None:
                raise _err("已成交且收益可见时 outcome_if_filled 必填"
                           f"（{OUTCOMES_V2} 之一）")
            if not self.payoff_visible and self.outcome_if_filled is not None:
                raise _err("收益缺失（退出被截尾）时 outcome_if_filled 须为"
                           " null——结局未知")

    def to_dict(self) -> dict:
        return {"opportunity_id": self.opportunity_id,
                "followup_cutoff_utc": self.followup_cutoff_utc,
                "fill_status": self.fill_status,
                "fill_time_utc": self.fill_time_utc,
                "fill_visible": self.fill_visible,
                "payoff_visible": self.payoff_visible,
                "missing_reason": self.missing_reason,
                "outcome_if_filled": self.outcome_if_filled,
                "gross_r": self.gross_r,
                "cost_r": self.cost_r,
                "net_r": self.net_r}

    @classmethod
    def from_dict(cls, d: dict) -> "LabelRecord":
        if not isinstance(d, dict):
            raise TypeError(f"须为 dict，收到 {type(d).__name__}")
        _keys(d, ("opportunity_id", "followup_cutoff_utc", "fill_status",
                  "fill_time_utc", "fill_visible", "payoff_visible",
                  "missing_reason", "outcome_if_filled", "gross_r", "cost_r",
                  "net_r"), "label")
        return cls(**d)


# --------------------------------------------------------------- 计价层


@dataclass(frozen=True)
class PricingRecord:
    """机会计价与成本（第六份裁决②四层表第三层；冻结字段 17 项）。

    - `p_fill`/`p_nofill` 成对且各自须为非布尔有限数且在 [0,1]（裁决第 5 项）、
      `p_nofill = 1 − p_fill`（1e-9 容差）；`p_fill_lower` 如有。
    - 成交条件下的三结局概率成组出现、和为 1、必须带整数分母
      `cond_denominator`（可与 `p_fill` 对账）。
    - `lower_net_uncond` 是"未成交记零后的无条件净 EV 下界"（R）——适配器唯一
      消费的下界（裁决③）；在场时 `c_opportunity`、`denominator_id`、
      `weighting` 必须同在场（门上成本与下界同一机会分母）。**只有两个边际**
      （p_fill_lower 与条件 EV）时本层没有 `lower_net_uncond` 落点——该候选由
      适配器记 `A0_pending_unpriced`（条件收益正负都弃权）；条件 EV 本身不在
      本层（它只是适配器侧旁注 `pending_marginals`）。
    - 整数计数成组且守恒：`n_planned == n_visible + n_missing`、
      `n_filled + n_confirmed_nofill <= n_visible`（计划／可见／缺失、成交／
      确认未成交）。
    """

    opportunity_id: str
    p_fill: float | None
    p_nofill: float | None
    p_fill_lower: float | None
    p_win_cond: float | None
    p_loss_cond: float | None
    p_time_cond: float | None
    cond_denominator: int | None
    lower_net_uncond: float | None
    c_opportunity: float | None
    denominator_id: str | None
    weighting: str | None
    n_planned: int | None
    n_visible: int | None
    n_missing: int | None
    n_filled: int | None
    n_confirmed_nofill: int | None

    def __post_init__(self):
        _require_str(self.opportunity_id, "opportunity_id")
        if (self.p_fill is None) != (self.p_nofill is None):
            raise _err("p_fill 与 p_nofill 必须成对出现（或都缺）")
        if self.p_fill is not None:
            p = _require_finite(self.p_fill, "p_fill")
            if not 0.0 <= p <= 1.0:
                raise _err(f"p_fill 须在 [0,1]，收到 {p!r}")
            # p_nofill 自身的域检查（裁决第 5 项）：非布尔有限数且在 [0,1]。
            # 旧实现只核 p_fill、对 p_nofill 直接做差——NaN 的差比较恒 False、
            # 接近零的负数差在容差内、bool 是 int 子类，都能绕过互补差一行。
            pn = _require_finite(self.p_nofill, "p_nofill")
            if not 0.0 <= pn <= 1.0:
                raise _err(f"p_nofill 须在 [0,1]，收到 {pn!r}")
            # 容差判等（评审 S2）：独立指定的字面量对（如 0.83/0.17）与
            # 1−p_fill 的最近双允许有 1 ulp 级差异，位等会误拒合法记录；
            # 粗错（如 0.5 vs 0.4）仍拒。
            if abs(pn - (1.0 - p)) > _P_SUM_TOL:
                raise _err(f"p_nofill ({self.p_nofill!r}) 必须 = 1 − p_fill "
                           f"({p!r})——未成交质量单列、可与成交对账")
        if self.p_fill_lower is not None:
            pl = _require_finite(self.p_fill_lower, "p_fill_lower")
            if not 0.0 <= pl <= 1.0:
                raise _err(f"p_fill_lower 须在 [0,1]，收到 {pl!r}")
            if self.p_fill is None:
                raise _err("p_fill_lower 如有时必须配 p_fill 点估计")
        cond = (self.p_win_cond, self.p_loss_cond, self.p_time_cond)
        if any(c is None for c in cond) and not all(c is None for c in cond):
            raise _err("成交条件三结局概率必须成组出现（或都缺）")
        if all(c is None for c in cond):
            if self.cond_denominator is not None:
                raise _err("cond_denominator 只随条件三结局概率出现")
        else:
            total = 0.0
            for name, c in zip(("win", "loss", "time"), cond):
                v = _require_finite(c, f"p_{name}_cond")
                if not 0.0 <= v <= 1.0:
                    raise _err(f"p_{name}_cond 须在 [0,1]，收到 {v!r}")
                total += v
            if abs(total - 1.0) > _P_SUM_TOL:
                raise _err(f"成交条件三结局概率之和须为 1，收到 {total!r}")
            _int_at({"cond_denominator": self.cond_denominator},
                    "cond_denominator", "pricing", minimum=1)
        if self.lower_net_uncond is not None:
            _require_finite(self.lower_net_uncond, "lower_net_uncond")
        if self.c_opportunity is not None:
            if _require_finite(self.c_opportunity, "c_opportunity") < 0.0:
                raise _err(f"c_opportunity 须 ≥ 0，收到 {self.c_opportunity!r}")
        if self.lower_net_uncond is not None or self.c_opportunity is not None:
            if self.lower_net_uncond is not None and self.c_opportunity is None:
                raise _err(
                    "lower_net_uncond 在场时 c_opportunity 必须同在场"
                    "（门上成本与下界同一机会分母——裁决③）")
            if self.weighting not in WEIGHTINGS:
                raise _err(f"weighting 须为 {WEIGHTINGS} 之一（下界和门上成本"
                           f"同一机会分母及权重），收到 {self.weighting!r}")
            if self.weighting == "day":
                # D127 三-3：日权的分母标识须是机会日集合的复算 ID（全串匹配）
                if not isinstance(self.denominator_id, str) \
                        or not _DAYS_ID.fullmatch(self.denominator_id):
                    raise _err(
                        "日权计价记录的 denominator_id 须形如 "
                        f"{DAYS_ID_PREFIX}<16 位小写十六进制>（D127 三-3），收到 "
                        f"{self.denominator_id!r}")
            else:
                _require_str(self.denominator_id, "denominator_id")
        counts = (self.n_planned, self.n_visible, self.n_missing,
                  self.n_filled, self.n_confirmed_nofill)
        if any(c is None for c in counts) \
                and not all(c is None for c in counts):
            raise _err("五个整数计数必须成组出现（或都缺）")
        if all(c is not None for c in counts):
            planned, visible, missing, filled, nofill = counts
            planned = _require_int(planned, "n_planned", minimum=0)
            visible = _require_int(visible, "n_visible", minimum=0)
            missing = _require_int(missing, "n_missing", minimum=0)
            filled = _require_int(filled, "n_filled", minimum=0)
            nofill = _require_int(nofill, "n_confirmed_nofill", minimum=0)
            if planned != visible + missing:
                raise _err(
                    f"n_planned ({planned}) 必须 = n_visible + n_missing "
                    f"({visible} + {missing})——purge/观察段尽头/未观察完留缺失，"
                    "不删计划")
            if filled + nofill > visible:
                raise _err(
                    f"n_filled + n_confirmed_nofill ({filled} + {nofill}) "
                    f"不得超过 n_visible ({visible})——确认未成交是可见结局")

    def to_dict(self) -> dict:
        return {"opportunity_id": self.opportunity_id,
                "p_fill": self.p_fill, "p_nofill": self.p_nofill,
                "p_fill_lower": self.p_fill_lower,
                "p_win_cond": self.p_win_cond,
                "p_loss_cond": self.p_loss_cond,
                "p_time_cond": self.p_time_cond,
                "cond_denominator": self.cond_denominator,
                "lower_net_uncond": self.lower_net_uncond,
                "c_opportunity": self.c_opportunity,
                "denominator_id": self.denominator_id,
                "weighting": self.weighting,
                "n_planned": self.n_planned, "n_visible": self.n_visible,
                "n_missing": self.n_missing, "n_filled": self.n_filled,
                "n_confirmed_nofill": self.n_confirmed_nofill}

    @classmethod
    def from_dict(cls, d: dict) -> "PricingRecord":
        if not isinstance(d, dict):
            raise TypeError(f"须为 dict，收到 {type(d).__name__}")
        _keys(d, ("opportunity_id", "p_fill", "p_nofill", "p_fill_lower",
                  "p_win_cond", "p_loss_cond", "p_time_cond",
                  "cond_denominator", "lower_net_uncond", "c_opportunity",
                  "denominator_id", "weighting", "n_planned", "n_visible",
                  "n_missing", "n_filled", "n_confirmed_nofill"), "pricing")
        return cls(**d)


# --------------------------------------------------------------- 编解码与互链


def validate_opportunity(d: dict) -> None:
    """机会层 dict 的全量校验（构造同一套规则；不合格即 ModelSchemaError）。"""
    Opportunity.from_dict(d)


def validate_label_record(d: dict) -> None:
    """标签层 dict 的全量校验。"""
    LabelRecord.from_dict(d)


def validate_pricing_record(d: dict) -> None:
    """计价层 dict 的全量校验。"""
    PricingRecord.from_dict(d)


def record_to_json(record) -> bytes:
    """三层记录的规范 JSON 字节（UTF-8、键排序、紧凑分隔、拒绝非有限数——
    复用 `artifact._canonical_bytes`，不另立一份规范化）。"""
    if not isinstance(record, (Opportunity, LabelRecord, PricingRecord)):
        raise TypeError(
            f"须为 Opportunity/LabelRecord/PricingRecord，收到 "
            f"{type(record).__name__}")
    return _canonical_bytes(record.to_dict())


def opportunity_from_json(data: bytes) -> Opportunity:
    obj = json.loads(_decode_utf8(data))
    return Opportunity.from_dict(obj)


def label_from_json(data: bytes) -> LabelRecord:
    obj = json.loads(_decode_utf8(data))
    return LabelRecord.from_dict(obj)


def pricing_from_json(data: bytes) -> PricingRecord:
    obj = json.loads(_decode_utf8(data))
    return PricingRecord.from_dict(obj)


def _decode_utf8(data: bytes) -> str:
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError(f"须为 bytes，收到 {type(data).__name__}")
    _reject_non_finite_json_text(bytes(data))
    return bytes(data).decode("utf-8")


def _reject_non_finite_json_text(data: bytes) -> None:
    try:
        obj = json.loads(data.decode("utf-8"))
    except ValueError as e:
        raise _err(f"记录不是合法 JSON：{e}") from e
    _reject_non_finite(obj, "record")


def reconcile_day_pricing(pricing: PricingRecord, opportunities, cost_of, *,
                          source: str | None = None,
                          model: dict | None = None) -> DayEqualCost:
    """计价侧分母对账（D127 三-3）——能取得源机会集合的生产或对账入口在这里核：

    1. `pricing` 是日权（`weighting == "day"`）的已计价记录；
    2. `opportunities` 是同一批机会：非空列表、逐个 `Opportunity`、ID 不重复、同属
       一个 局面|动作，且 `pricing.opportunity_id` 在其中；
    3. 逐日聚合由这批机会自己驱动：每个机会经 `cost_of(opportunity)` 出一份成本
       （非负有限 R 数），按 `day_id` 归日——短哈希不能证明日内信号相同，所以日数
       与日内信号数都取自这批机会，不由调用方另给；
    4. `pricing.denominator_id` 须等于这批机会日集合的复算 ID，
       `pricing.c_opportunity` 须与复算的 `numerator / denominator` 8 字节相同；
    5. 给了 `source` 时须为非空字符串；给了 `model` 时模型须是日权口径且含该对
       条目，条目的 `source`（在给了 `source` 时）、`numerator`、`denominator`、`c`
       都须与复算相符。

    返回复算的 `DayEqualCost`；任一不符即 `ModelSchemaError`。逐桶分子分母（点差、
    滑点、佣金各自）由调用方按 `day_equal_weight_cost` 分桶复算，`source` 追到桶。
    """
    if not isinstance(pricing, PricingRecord):
        raise TypeError(f"pricing 须为 PricingRecord，收到 {type(pricing).__name__}")
    if not callable(cost_of):
        raise TypeError("cost_of 须为 Opportunity → 成本（R）的可调用对象")
    if pricing.weighting != "day":
        raise _err("计价侧分母对账只核日权（weighting == 'day'）的记录，收到 "
                   f"weighting={pricing.weighting!r}")
    if not isinstance(opportunities, (list, tuple)) or not opportunities:
        raise _err("机会批次须为非空列表（同一批机会）")
    ids: set[str] = set()
    pairs: set[str] = set()
    for opp in opportunities:
        if not isinstance(opp, Opportunity):
            raise TypeError(f"机会批次须逐个为 Opportunity，收到 "
                            f"{type(opp).__name__}")
        if opp.opportunity_id in ids:
            raise _err(f"机会批次内 opportunity_id 重复：{opp.opportunity_id!r}")
        ids.add(opp.opportunity_id)
        pairs.add(f"{opp.situation}|{opp.action}")
    if len(pairs) != 1:
        raise _err(f"同一批机会须属同一个 局面|动作，收到 {sorted(pairs)!r}")
    if pricing.opportunity_id not in ids:
        raise _err(f"计价记录的 opportunity_id={pricing.opportunity_id!r} 不在这批"
                   "机会里——对账须用同一批机会")
    costs_by_day: dict[str, list[float]] = {}
    for opp in opportunities:
        cost = _require_finite(cost_of(opp), f"cost_of({opp.opportunity_id!r})")
        if cost < 0.0:
            raise _err(f"机会 {opp.opportunity_id!r} 的成本须 ≥ 0，收到 {cost!r}")
        costs_by_day.setdefault(opp.day_id, []).append(cost)
    dec = day_equal_weight_cost(costs_by_day)
    expected_id = denominator_id_for_days(dec.day_ids)
    if pricing.denominator_id != expected_id:
        raise _err(f"计价记录的 denominator_id={pricing.denominator_id!r} 与这批"
                   f"机会日的复算 ID {expected_id!r} 不符——错误日集合")
    if not _same_binary64(_require_finite(pricing.c_opportunity, "c_opportunity"),
                          dec.c):
        raise _err(f"计价记录的 c_opportunity={pricing.c_opportunity!r} 与这批机会"
                   f"逐日聚合的商 {dec.c!r} 不符")
    if source is not None:
        _require_str(source, "source")
    if model is not None:
        cost = model.get("cost") if isinstance(model, dict) else None
        if not isinstance(cost, dict) or cost.get("weighting") != "day":
            raise _err("模型 cost.weighting 须为 'day'——日权对账须对日权模型")
        # 成本块先全量校验（键集、单位、逐对条目的键集与分子分母商）：残缺、行权形、
        # 带额外键的条目一律 ModelSchemaError——不向下取键而泄漏 KeyError／AttributeError
        _validate_cost(cost)
        entry = cost["per_pair"].get(next(iter(pairs)))
        if not isinstance(entry, dict):
            raise _err(f"模型 cost.per_pair 须含 {next(iter(pairs))!r} 的日权条目")
        if source is not None and source != entry.get("source"):
            raise _err(f"source={source!r} 与模型 cost.per_pair 的 source="
                       f"{entry.get('source')!r} 不是同一个成本桶")
        if not (_same_binary64(_require_finite(entry["c"], "c"), dec.c)
                and _same_binary64(_require_finite(entry["numerator"], "numerator"),
                                   dec.numerator)
                and type(entry["denominator"]) is int
                and entry["denominator"] == dec.denominator):
            raise _err(
                f"模型 cost.per_pair 的 numerator={entry.get('numerator')!r}、"
                f"denominator={entry.get('denominator')!r}、c={entry.get('c')!r} 与"
                f"这批机会的复算（{dec.numerator!r}、{dec.denominator}、{dec.c!r}）"
                "不符")
    return dec


def link_records(opportunity: Opportunity, *, label: LabelRecord | None = None,
                 pricing: PricingRecord | None = None) -> None:
    """互链核对（裁决②：机会与标签通过 `opportunity_id` 连接）：三层记录的
    `opportunity_id` 必须一致，否则拒绝。"""
    if not isinstance(opportunity, Opportunity):
        raise TypeError(f"须为 Opportunity，收到 {type(opportunity).__name__}")
    if label is not None:
        if not isinstance(label, LabelRecord):
            raise TypeError(f"须为 LabelRecord，收到 {type(label).__name__}")
        if label.opportunity_id != opportunity.opportunity_id:
            raise _err(f"标签的 opportunity_id ({label.opportunity_id!r}) 与"
                       f"机会 ({opportunity.opportunity_id!r}) 不一致")
    if pricing is not None:
        if not isinstance(pricing, PricingRecord):
            raise TypeError(f"须为 PricingRecord，收到 "
                            f"{type(pricing).__name__}")
        if pricing.opportunity_id != opportunity.opportunity_id:
            raise _err(f"计价的 opportunity_id ({pricing.opportunity_id!r}) 与"
                       f"机会 ({opportunity.opportunity_id!r}) 不一致")
