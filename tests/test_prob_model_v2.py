"""T237-3 模型 schema v2 单元测试（规格 docs/research/t237-p2-offline-engineering-spec-2026-12-01.md
§2.3/§5.1 + 第四份裁决第三部分第 4 项、第五份裁决第三部分④"八处必须钉住的点"之④、
第六份裁决第二部分②③"旁置 manifest"与"T236-c／T237-3 共用字段"四层表）。

红测先行：本文件先在父提交（无 model_v2 模块）上确认 ImportError 红，
存档 docs/reviews/probes/2026-12-01-t237-3-parent-red.txt，再实现转绿。
全部输入为手写合成值；不读任何真实行情或真实模型文件、不联网、
不 import MetaTrader5。覆盖：
- 构造—保存—读回逐字节一致；哈希不符拒绝；缺必填/多未知键拒绝；
- 非有限数拒绝（保存与装载两侧）；prob_version 与 schema 版本不匹配拒绝；
- 成本单位不是 R 拒绝；未知弃权原因码拒绝（词表与 decision_v2 逐项一致）；
- 五/六块分别还原 D40 概率行与 D61 毛下界（裁决④：版本、目标格、实际回退层、
  计划／可见日数或旧式行数、成本单位与来源、支持契约、所用下界或冻结重算量）；
- prob_table 回退层交叉核对（lookup 会回退父格/动作，schema 不能固定写 cell）；
- v2 无 na 格（用例 6(f)）；身份交叉核对（用例 6(d)/(g) 研究侧断言）；
- v1 工件用 v2 装载器读取 → 明确拒绝、不静默回退（用例 6(e)）；
- 旁置 manifest：路径布局、五字段、文件名 SHA、原子发布、同模型多记录共存、
  逐字节固定时刻夹具；
- 共用字段三层（机会/标签/计价）：编解码、校验、"确认未成交不得编码成
  time 或 (None,None)"的拒绝、day_id 取信号根 UTC 开盘日、e′ 只进标签、
  decision_utc ↔ timepoint_utc 名字映射、时点写法冻结（带偏移 RFC 3339、Z 大写）。
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from mt5quant.prob.artifact import (
    ModelIntegrityError,
    _canonical_bytes,
    save_model as save_model_v1,
)
from mt5quant.prob.decision_v2 import REASON_VOCABULARY, TradeKey, trade_key
from mt5quant.prob.model_v2 import (
    MANIFEST_VERSION,
    MISSING_REASONS,
    PROB_VERSION_V2,
    FILL_STATUSES,
    SCHEMA_VERSION_V2,
    V2_MODEL_KEYS,
    LabelRecord,
    ModelSchemaError,
    Opportunity,
    PricingRecord,
    build_manifest_v2,
    build_model_v2,
    check_model_identity_v2,
    code_sha256,
    cost_pair,
    d40_row,
    d61_bound,
    decision_utc_to_timepoint_utc,
    label_from_json,
    link_records,
    load_manifest_v2,
    load_model_v2,
    opportunity_from_json,
    per_cell_entry,
    pricing_from_json,
    publish_manifest_v2,
    record_to_json,
    save_model_v2,
    trade_key_from_dict,
    trade_key_to_dict,
    validate_label_record,
    validate_model_v2,
    validate_opportunity,
    validate_pricing_record,
    timepoint_utc_to_decision_utc,
)
from mt5quant.prob.opportunity_id import opportunity_id_v1

FIXED_INSTANT = "2026-12-01T00:00:00Z"
HEX40 = "aa"
HEX_A = HEX40 * 32          # 64 位十六进制合成哈希（非任何真实文件的哈希）
HEX_B = "bb" * 32
HEX_C = "cd" * 32
HEX_D = "ef" * 32

CODE_FILES = {
    "src/mt5quant/prob/model_v2.py": HEX_A,
    "src/mt5quant/prob/decision_v2.py": HEX_B,
}


@pytest.fixture()
def short_tmp():
    """manifest 相关测试的短临时根：manifest 文件名固定为
    `<64 位 hex>.<64 位 hex>.json`，原子写还会临时再加 pid/uuid 后缀——在
    pytest 默认的深层 tmp_path 下会超过 Windows MAX_PATH(260)，与实现无关。
    用 tempfile 顶层短目录 + 测试结束清理（只删本夹具自建的目录）。"""
    import shutil
    import tempfile
    base = Path(tempfile.mkdtemp(prefix="t237-3-"))
    yield base
    shutil.rmtree(base, ignore_errors=True)


# ------------------------------------------------------------- 块夹具


def _catalog(**over) -> dict:
    base = {"version": "actions-v1",
            "tie_order": ["A1", "A2", "A3", "A4"],
            "trade_key_rules": "tk-v1",
            "allowed": ["S1:A3"]}
    base.update(over)
    return base


def _features(**over) -> dict:
    base = {"names": ["trend_sma200", "atr_pct_2000"],
            "warmup_bars": 2000,
            "unavailable": "A0"}
    base.update(over)
    return base


def _support(**over) -> dict:
    base = {"bounds": {"win": [-1.5, 3.0], "loss": [-1.5, 3.0],
                       "time": [-1.5, 0.5]},
            "overshoot_policy": "kept",
            "source_sha256": HEX_C}
    base.update(over)
    return base


def _wald_per_cell(**over) -> dict:
    base = per_cell_entry(
        situation="S1",
        action="A3",
        features={"trend_sma200": "above", "atr_pct_2000": "high"},
        d40=d40_row(version="wald-v1", selected_layer="cell", n_rows=412,
                    p_win=0.41, p_loss=0.52, p_time=0.07,
                    se_win=0.03, se_loss=0.03,
                    r_win=1.95, r_loss=-1.05, r_time=0.10,
                    cost_source="synthetic:flat-0.05R"),
        d61=d61_bound(cost_source="synthetic:flat-0.05R"),
    )
    base.update(over)
    return base


def _v2a_per_cell(**over) -> dict:
    base = per_cell_entry(
        situation="S1",
        action="A3",
        features={"trend_sma200": "above", "atr_pct_2000": "high"},
        d40=d40_row(version="v2a-1", selected_layer="cell",
                    planned_days=200, visible_days=190,
                    p_win=0.41, p_loss=0.52, p_time=0.07,
                    se_win=0.03, se_loss=0.03,
                    r_win=1.95, r_loss=-1.05, r_time=0.10,
                    cost_source="synthetic:flat-0.05R"),
        # D127 白名单：d61 版本须为 v2a-k1；这里用直存写法（四键写法见
        # tests/test_prob_d61_whitelist.py）。
        d61=d61_bound(version="v2a-k1", selected_layer="cell",
                      planned_days=200, visible_days=190,
                      lower_gross=0.51, frozen=None,
                      cost_source="synthetic:flat-0.05R"),
    )
    base.update(over)
    return base


def _estimator_wald(**over) -> dict:
    base = {"name": "wald-v1", "lb_z": 1.0, "unit": "row",
            "support": None, "per_cell": [_wald_per_cell()]}
    base.update(over)
    return base


def _estimator_v2a(**over) -> dict:
    base = {"name": "v2a", "lb_z": 1.0, "unit": "day",
            "support": _support(), "per_cell": [_v2a_per_cell()]}
    base.update(over)
    return base


def _cost(**over) -> dict:
    weighting = over.pop("weighting", "row")
    # D127 三-3：日权 per_pair 恰收 c,n,source,numerator,denominator，c = 分子/分母。
    entry = (cost_pair(c=0.4 / 8, n=412, source="synthetic:flat-0.05R",
                       numerator=0.4, denominator=8) if weighting == "day"
             else cost_pair(c=0.05, n=412, source="synthetic:flat-0.05R"))
    base = {"unit": "R", "weighting": weighting, "per_pair": {"S1|A3": entry}}
    base.update(over)
    return base


def _prob_table() -> dict:
    est = {"p_win": 0.41, "p_loss": 0.52, "p_time": 0.07,
           "r_win": 1.95, "r_loss": -1.05, "r_time": 0.10}
    return {
        "schema_version": 1,
        "group_by": ["trend_sma200", "atr_pct_2000"],
        "prior_strength": 100,
        "min_cell": 10,
        "base_rates": {"A3": {"n": 5120, "p_win": 0.40, "p_loss": 0.54,
                              "p_time": 0.06, "r_win": 1.90, "r_loss": -1.02,
                              "r_time": 0.08, "se_win": 0.0068,
                              "se_loss": 0.0070}},
        "parents": [{"situation": "S1", "action": "A3", "n": 500,
                     "se_win": 0.0220, "se_loss": 0.0223, **est}],
        "cells": [{"situation": "S1", "action": "A3",
                   "features": {"trend_sma200": "above",
                                "atr_pct_2000": "high"},
                   "n": 412, "se_win": 0.03, "se_loss": 0.03, **est}],
    }


def _model_kwargs(estimator=None, support=None, prob_table=None, **over) -> dict:
    est = estimator if estimator is not None else _estimator_wald()
    sup = support if support is not None else est["support"]
    kw = dict(
        card="P2SYNTH-v1",
        strategy_ref=("mt5quant.strategies.library.prob."
                      "level_decision_v2:LevelDecisionV2"),
        strategy_sha=HEX_A,
        symbols=["SYNTH"],
        timeframe="H1",
        fit_window={"start": "2026-01-01T00:00:00Z",
                    "end": "2026-06-01T00:00:00Z"},
        purge_bars=26,
        data_sha256={"SYNTH": HEX_D},
        cost_model_version="synthetic-cost-1",
        bracket={"sl_atr": 1.0, "tp_atr": 2.0, "horizon_bars": 24},
        catalog=_catalog(),
        features=_features(),
        estimator=est,
        cost=_cost(weighting=est["unit"]),
        support=sup,
        prob_table=prob_table if prob_table is not None else _prob_table(),
    )
    kw.update(over)
    return kw


def _model(**over) -> dict:
    kw = _model_kwargs()
    kw.update(over)
    return build_model_v2(**kw)


def _model_v2a() -> dict:
    return build_model_v2(**_model_kwargs(estimator=_estimator_v2a()))


# ------------------------------------------------------------- 三层夹具


def _tk(**over) -> TradeKey:
    base = dict(symbol="SYNTH", card_version="P2SYNTH-v1",
                timepoint_utc="2026-12-01T13:00:00Z", side=1,
                entry_kind="market_next_open",
                entry_rule_hash="const-market-next-open",
                entry_policy_hash="policy-hash-1",
                atr_ref_bar_time="2026-12-01T12:00:00Z",
                sl_rule="entry-1.0xATR14", tp_rule="entry+2.0xATR14",
                horizon_bars=24, expiry_rule="engine-A-K-bars",
                cancel_rule="none", gap_rule="engine-A-gap-semantics",
                reentry_rule="no-reentry-same-bar")
    base.update(over)
    return trade_key(**base)


def _opportunity(**over) -> Opportunity:
    base = dict(
        day_id="2026-12-01",
        signal_bar_open_utc="2026-12-01T12:00:00Z",
        decision_utc="2026-12-01T13:00:00Z",
        symbol="SYNTH",
        card_version="P2SYNTH-v1",
        trade_key=_tk(),
        situation="S1",
        action="A3",
        target_cell={"situation": "S1", "action": "A3",
                     "features": {"trend_sma200": "above",
                                  "atr_pct_2000": "high"}},
        entry_kind="market_next_open",
        entry_policy_hash="policy-hash-1",
        planned=True,
        exclusion_reason=None,
    )
    base.update(over)
    # 新写入口只收 v1 机会 ID（D127 第一批①）：默认 ID 由有效完整键算出。
    base.setdefault("opportunity_id", opportunity_id_v1(base["trade_key"]))
    return Opportunity(**base)


def _label(**over) -> LabelRecord:
    base = dict(
        opportunity_id="opp-0001",
        followup_cutoff_utc="2026-12-02T13:00:00Z",
        fill_status="filled",
        fill_time_utc="2026-12-01T14:00:00Z",
        fill_visible=True,
        payoff_visible=True,
        missing_reason=None,
        outcome_if_filled="win",
        gross_r=1.9,
        cost_r=0.05,
        net_r=1.85,
    )
    base.update(over)
    return LabelRecord(**base)


def _pricing(**over) -> PricingRecord:
    base = dict(
        opportunity_id="opp-0001",
        p_fill=0.6,
        p_nofill=0.4,
        p_fill_lower=None,
        p_win_cond=0.41,
        p_loss_cond=0.52,
        p_time_cond=0.07,
        cond_denominator=190,
        lower_net_uncond=0.12,
        c_opportunity=0.05,
        denominator_id="d61c-days-v1:87d9aaf7c6519a54",   # {2027-01-04, 2027-01-05}
        weighting="day",
        n_planned=200,
        n_visible=190,
        n_missing=10,
        n_filled=120,
        n_confirmed_nofill=70,
    )
    base.update(over)
    return PricingRecord(**base)


# ------------------------------------------------------------- 构造/保存/装载


def test_roundtrip_bytes_identical(tmp_path):
    model = _model()
    p1, sha1 = save_model_v2(model, tmp_path)
    raw = Path(p1).read_bytes()
    assert raw == _canonical_bytes(model)
    assert sha1 == hashlib.sha256(raw).hexdigest()
    assert Path(p1).name == f"{sha1}.json"
    assert Path(p1).parent == tmp_path / "P2SYNTH-v1"
    loaded = load_model_v2(p1, expected_sha256=sha1)
    p2, sha2 = save_model_v2(loaded, tmp_path / "again")
    assert Path(p2).read_bytes() == raw
    assert sha2 == sha1


def test_hash_mismatch_rejected(tmp_path):
    model = _model()
    path, sha = save_model_v2(model, tmp_path)
    tampered = Path(path).read_bytes().replace(b"wald-v1", b"wald-v2")
    assert tampered != Path(path).read_bytes()
    bad = tmp_path / "tampered.json"
    bad.write_bytes(tampered)
    with pytest.raises(ModelIntegrityError):
        load_model_v2(bad, expected_sha256=sha)
    with pytest.raises(ModelIntegrityError):
        load_model_v2(path, expected_sha256="0" * 64)


@pytest.mark.parametrize("key", V2_MODEL_KEYS)
def test_missing_required_key_rejected(tmp_path, key):
    model = _model()
    del model[key]
    with pytest.raises(ModelSchemaError):
        validate_model_v2(model)


def test_unknown_key_rejected():
    model = _model()
    model["created_utc"] = FIXED_INSTANT
    with pytest.raises(ModelSchemaError):
        validate_model_v2(model)


def test_created_utc_not_in_hashed_dict():
    # 裁决④：created_utc 不进被哈希的 dict——冻结键集里没有它（上两测已钉），
    # 本测钉"合法模型不含 created_utc 键"。
    assert "created_utc" not in _model()


def test_schema_version_must_be_int_2():
    for bad in (1, "2", 2.0, True):
        model = _model()
        model["schema_version"] = bad
        with pytest.raises(ModelSchemaError):
            validate_model_v2(model)
    assert SCHEMA_VERSION_V2 == 2


def test_prob_version_mismatch_rejected():
    for bad in ("1.0.0", "2.1.0"):
        model = _model()
        model["prob_version"] = bad
        with pytest.raises(ModelSchemaError):
            validate_model_v2(model)
    assert PROB_VERSION_V2 == "2.0.0"


def test_nonfinite_rejected_on_save(tmp_path):
    model = _model()
    model["cost"]["per_pair"]["S1|A3"]["c"] = float("nan")
    with pytest.raises(ModelSchemaError):
        save_model_v2(model, tmp_path)
    model2 = _model()
    model2["estimator"]["lb_z"] = float("inf")
    with pytest.raises(ModelSchemaError):
        save_model_v2(model2, tmp_path)


def test_nonfinite_rejected_on_load(tmp_path):
    model = _model()
    model["cost"]["per_pair"]["S1|A3"]["c"] = float("nan")
    data = json.dumps(model).encode("utf-8")   # 默认 allow_nan=True → NaN 字面量
    bad = tmp_path / "nan.json"
    bad.write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    with pytest.raises(ModelSchemaError):
        load_model_v2(bad, expected_sha256=sha)


# ------------------------------------------------------------- 五/六块与裁决④


def test_wald_block_restores_d40_row_and_layers():
    model = _model()
    entry = model["estimator"]["per_cell"][0]
    tc = entry["target_cell"]
    assert tc["situation"] == "S1" and tc["action"] == "A3"
    assert tc["features"] == {"trend_sma200": "above", "atr_pct_2000": "high"}
    d40 = entry["d40"]
    # 裁决④逐项：版本、目标格、实际回退层、旧式行数、成本单位与来源
    assert d40["version"] == "wald-v1"
    assert d40["selected_layer"] == "cell"
    assert d40["n_rows"] == 412
    assert d40["planned_days"] is None and d40["visible_days"] is None
    assert d40["cost_unit"] == "R"
    assert d40["cost_source"] == "synthetic:flat-0.05R"
    # D40 数值本身（所用"下界"对概率行就是冻结的 p/se/r 行）
    assert (d40["p_win"], d40["p_loss"], d40["p_time"]) == (0.41, 0.52, 0.07)
    assert (d40["se_win"], d40["se_loss"]) == (0.03, 0.03)
    assert (d40["r_win"], d40["r_loss"], d40["r_time"]) == (1.95, -1.05, 0.10)
    # wald 路径没有单独的 D61 毛下界：d61 块存在且显式全空（不是缺失）
    d61 = entry["d61"]
    assert d61["version"] is None and d61["selected_layer"] is None
    assert d61["lower_gross"] is None and d61["frozen"] is None
    assert d61["planned_days"] is None and d61["visible_days"] is None
    assert model["estimator"]["support"] is None and model["support"] is None


def test_v2a_block_restores_d61_lower_and_frozen():
    model = _model_v2a()
    entry = model["estimator"]["per_cell"][0]
    d40, d61 = entry["d40"], entry["d61"]
    assert d40["version"] == "v2a-1" and d61["version"] == "v2a-k1"
    assert d40["selected_layer"] == "cell"
    assert d61["selected_layer"] == "cell"
    assert d40["planned_days"] == 200 and d40["visible_days"] == 190
    assert d61["planned_days"] == 200 and d61["visible_days"] == 190
    assert d61["lower_gross"] == 0.51 and d61["frozen"] is None   # 直存写法
    assert d40["cost_unit"] == "R" and d61["cost_unit"] == "R"
    assert d40["cost_source"] == d61["cost_source"] == "synthetic:flat-0.05R"
    sup = model["support"]
    assert sup["bounds"] == {"win": [-1.5, 3.0], "loss": [-1.5, 3.0],
                             "time": [-1.5, 0.5]}
    assert sup["overshoot_policy"] == "kept"
    assert sup["source_sha256"] == HEX_C
    assert model["estimator"]["support"] == sup


@pytest.mark.parametrize("mutation", [
    {"version": None},                        # d61 版本缺失
    {"selected_layer": None},                 # 实际回退层缺失
    {"planned_days": None},                   # 计划日数缺失
    {"visible_days": None},                   # 可见日数缺失
    {"lower_gross": None, "frozen": None},    # 下界与冻结重算量双缺
    {"cost_source": ""},                      # 成本来源缺失
    {"cost_unit": "pips"},                    # 成本单位不是 R
])
def test_v2a_d61_required_items_rejected(mutation):
    est = _estimator_v2a()
    est["per_cell"][0]["d61"].update(mutation)
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(estimator=est))


@pytest.mark.parametrize("mutation", [
    {"version": None},
    {"selected_layer": "cell", "n_rows": None},      # 旧式行数缺失
    {"planned_days": 200},                           # wald 不得带计划日数
    {"p_win": None},
    {"se_win": None},
    {"cost_unit": "USD"},
])
def test_wald_d40_required_items_rejected(mutation):
    est = _estimator_wald()
    est["per_cell"][0]["d40"].update(mutation)
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(estimator=est))


def test_support_estimator_block_must_agree():
    est = _estimator_wald()
    est["support"] = _support()
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(estimator=est))
    est2 = _estimator_v2a()
    sup = copy.deepcopy(est2["support"])
    sup["bounds"]["win"] = [-9.9, 9.9]
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(estimator=est2, support=sup))


def test_wald_requires_null_support_and_v2a_requires_support():
    est = _estimator_v2a()
    est["support"] = None
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(estimator=est))
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(support=_support()))


def test_estimator_unit_matches_cost_weighting():
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(cost=_cost(weighting="day")))


def test_duplicate_target_cell_rejected():
    est = _estimator_wald()
    est["per_cell"] = [_wald_per_cell(), _wald_per_cell()]
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(estimator=est))


@pytest.mark.parametrize("catalog", [
    _catalog(version=""),
    _catalog(tie_order=[]),
    _catalog(tie_order=["A1", "A1", "A3", "A4"]),
    _catalog(allowed=["S1A3"]),                   # 无冒号
    _catalog(allowed=["S1:A9"]),                  # 动作不在 tie_order
    _catalog(allowed=["S1:A3", "S1:A3"]),         # 重复
    _catalog(allowed=[]),                         # v2 白名单必须显式非空
])
def test_catalog_validation_rejects(catalog):
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(catalog=catalog))


def test_features_block_validation():
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(features=_features(unavailable="skip")))
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(features=_features(warmup_bars=-1)))
    # prob_table.group_by 必须与 features.names 一致
    pt = _prob_table()
    pt["group_by"] = ["trend_sma200"]
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(prob_table=pt))


def test_data_sha_must_cover_symbols():
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(data_sha256={}))
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(data_sha256={"OTHER": HEX_D}))
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(data_sha256={"SYNTH": "nothex"}))


def test_identity_fields_validation():
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(strategy_ref="no-colon-here"))
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(card=""))
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(timeframe="h1"))
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(bracket={"sl_atr": 1.0, "tp_atr": 2.0,
                                                "horizon_bars": 0}))


def test_fit_window_validation():
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(
            fit_window={"start": "2026-06-01T00:00:00Z",
                        "end": "2026-01-01T00:00:00Z"}))
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(fit_window={"start": "not-a-time",
                                                   "end": "2026-01-01"}))


# ------------------------------------------------------------- prob_table 交叉核对


def _mutated_prob_table(fn):
    pt = _prob_table()
    fn(pt)
    return pt


def test_na_cell_rejected_case6f():
    def put_na(pt):
        pt["cells"][0]["features"]["trend_sma200"] = "na"
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(prob_table=_mutated_prob_table(put_na)))


def test_na_target_cell_rejected():
    est = _estimator_wald()
    est["per_cell"][0]["target_cell"]["features"]["atr_pct_2000"] = "na"
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(estimator=est))


def test_layer_cell_must_exist_with_enough_rows():
    def small_n(pt):
        pt["cells"][0]["n"] = 4
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(prob_table=_mutated_prob_table(small_n)))

    def drop_cell(pt):
        pt["cells"] = []
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(prob_table=_mutated_prob_table(drop_cell)))


def test_layer_parent_and_action_crosschecked():
    # lookup 会回退父格/动作——schema 记录的实际层按 prob_table 核对
    def drop_parent(pt):
        pt["parents"] = []
    est = _estimator_wald()
    est["per_cell"][0]["d40"]["selected_layer"] = "parent"
    est["per_cell"][0]["d40"].update(
        n_rows=500, p_win=0.41, p_loss=0.52, p_time=0.07,
        se_win=0.0220, se_loss=0.0223,
        r_win=1.95, r_loss=-1.05, r_time=0.10)
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(
            estimator=est, prob_table=_mutated_prob_table(drop_parent)))

    def drop_base(pt):
        pt["base_rates"] = {}
    est2 = _estimator_wald()
    est2["per_cell"][0]["d40"]["selected_layer"] = "action"
    est2["per_cell"][0]["d40"].update(
        n_rows=5120, p_win=0.40, p_loss=0.54, p_time=0.06,
        se_win=0.0068, se_loss=0.0070,
        r_win=1.90, r_loss=-1.02, r_time=0.08)
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(
            estimator=est2, prob_table=_mutated_prob_table(drop_base)))


def test_layer_reverse_precondition_rejected():
    # 评审 M1（反向前提）：lookup 是确定性的——cell 可用（存在且 n≥min_cell）
    # 时必返回 cell，声明的回退层必须核"cell 实际不可用"。
    # (i) cell 可用（n=412≥10）却声明 parent（行值与 parents 一致）→ 拒绝
    est = _estimator_wald()
    est["per_cell"][0]["d40"]["selected_layer"] = "parent"
    est["per_cell"][0]["d40"].update(
        n_rows=500, p_win=0.41, p_loss=0.52, p_time=0.07,
        se_win=0.0220, se_loss=0.0223,
        r_win=1.95, r_loss=-1.05, r_time=0.10)
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(estimator=est))

    # (ii) cell 不可用（n=4<10）但 parent 在场却声明 action（行值与 base 一致）
    #      → lookup 返回父格，拒绝
    def small_n(pt):
        pt["cells"][0]["n"] = 4
    est2 = _estimator_wald()
    est2["per_cell"][0]["d40"]["selected_layer"] = "action"
    est2["per_cell"][0]["d40"].update(
        n_rows=5120, p_win=0.40, p_loss=0.54, p_time=0.06,
        se_win=0.0068, se_loss=0.0070,
        r_win=1.90, r_loss=-1.02, r_time=0.08)
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(
            estimator=est2, prob_table=_mutated_prob_table(small_n)))

    # (iii) cell 可用却声明 action → 同样拒绝
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(estimator=est2))


def test_d40_row_must_match_prob_table_entry():
    # 评审 S5：扰动换 se 类（旧扰动 p_win 0.41→0.42 同时破坏"三结局和=1"，
    # 会被 _validate_prob_table 的和门拦下，钉测不唯一定位交叉核对本身）。
    # se 不进任何和门，格值漂移只能由 wald d40↔prob_table 判等拒绝。
    # T237-7（裁决第 5 项）放宽为容差后仍须红：0.05 与 0.03 的差远超
    # 1e-9·max(1,|x|,|y|)——实质差异照拒，n_rows/层/键/版本/哈希不受影响。
    def bump_se(pt):
        pt["cells"][0]["se_win"] = 0.05
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(
            prob_table=_mutated_prob_table(bump_se)))


def test_d40_row_float_near_diff_within_tolerance_accepted():
    # T237-7（裁决第 5 项）：D40 八个浮点字段与 prob_table 对应格的核对改
    # 容差——对已过各自取值域校验的有限数 x,y，接受条件
    # abs(x-y) <= 1e-9 * max(1, abs(x), abs(y))（等号放行）。这里 se_win 差
    # 5e-10，远在容差内但非位等——旧判等误拒，现放行；n_rows 仍精确核对。
    def nudge_se_win(pt):
        pt["cells"][0]["se_win"] = 0.03 + 5e-10

    model = build_model_v2(
        **_model_kwargs(prob_table=_mutated_prob_table(nudge_se_win)))
    assert model["prob_table"]["cells"][0]["se_win"] == 0.03 + 5e-10
    assert model["estimator"]["per_cell"][0]["d40"]["se_win"] == 0.03


def test_d40_row_n_rows_still_exact():
    # T237-7（裁决第 5 项）：容差只适用于八个浮点字段；n_rows（以及层、键、
    # 版本、哈希）继续精确核对。
    def off_by_one(pt):
        pt["cells"][0]["n"] = 413          # d40.n_rows=412，差 1 不放行
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(
            prob_table=_mutated_prob_table(off_by_one)))


def test_cells_must_be_in_catalog_allowed():
    def add_cell(pt):
        pt["cells"].append(dict(pt["cells"][0],
                                situation="S2",
                                features={"trend_sma200": "above",
                                          "atr_pct_2000": "low"}))
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(prob_table=_mutated_prob_table(add_cell)))


# ------------------------------------------------------------- 词表与成本


def test_abstention_vocabulary_matches_decision_v2_import():
    model = _model()
    assert model["abstention_vocabulary"] == list(REASON_VOCABULARY)
    assert len(model["abstention_vocabulary"]) == 11
    assert model["abstention_vocabulary"][0] == "enter_<action>"


@pytest.mark.parametrize("vocab", [
    list(REASON_VOCABULARY) + ["A0_unknown_new"],     # 未知原因码
    list(REASON_VOCABULARY)[:-1],                     # 少一项
    list(reversed(REASON_VOCABULARY)),                # 序变了（字节即身份）
])
def test_unknown_or_drifted_vocabulary_rejected(vocab):
    model = _model()
    model["abstention_vocabulary"] = vocab
    with pytest.raises(ModelSchemaError):
        validate_model_v2(model)


def test_cost_unit_and_pair_validation():
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(cost=_cost(unit="pips")))
    bad = _cost()
    bad["per_pair"]["S1|A3"]["c"] = -0.01
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(cost=bad))
    bad2 = _cost()
    del bad2["per_pair"]["S1|A3"]                    # per_cell 有格、成本缺对
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(cost=bad2))


def test_per_cell_cost_source_must_match_pair():
    est = _estimator_wald()
    est["per_cell"][0]["d40"]["cost_source"] = "synthetic:other"
    with pytest.raises(ModelSchemaError):
        build_model_v2(**_model_kwargs(estimator=est))


# ------------------------------------------------------------- 身份核对（用例 6d/6g）


def test_identity_checks_case6d_6g():
    model = _model()
    check_model_identity_v2(model, card="P2SYNTH-v1",
                            tie_order=["A1", "A2", "A3", "A4"],
                            symbols=["SYNTH"], timeframe="H1")
    with pytest.raises(ModelSchemaError):
        check_model_identity_v2(model, card="OTHER-CARD")            # 用例 6(d)
    with pytest.raises(ModelSchemaError):
        check_model_identity_v2(model, tie_order=["A3", "A1", "A2", "A4"])
    with pytest.raises(ModelSchemaError):
        check_model_identity_v2(model, symbols=["OTHER"])
    with pytest.raises(ModelSchemaError):
        check_model_identity_v2(model, timeframe="H4")
    with pytest.raises(ModelSchemaError):
        check_model_identity_v2(model,
                                strategy_ref="some.module:OtherClass")


# ------------------------------------------------------------- v1 → v2 装载器拒绝（用例 6e）


def test_v1_model_rejected_by_v2_loader(tmp_path):
    v1 = {
        "schema_version": 1, "prob_version": "1.0.0",
        "symbols": ["SYNTH"], "timeframe": "H1",
        "fit_window": {"start": "2026-01-01T00:00:00+00:00",
                       "end": "2026-06-01T00:00:00+00:00"},
        "purge_bars": 26,
        "bracket": {"sl_atr": 1.0, "tp_atr": 2.0, "horizon_bars": 24},
        "situations": ["S1"], "features": ["trend_sma200", "atr_pct_2000"],
        "policy": {"z": 1.0, "threshold_mult": 2.0},
        "allowed_hypotheses": [],
        "cost_r_by_situation_action": {"S1|A3": 0.05},
        "prob_table": _prob_table(),
    }
    path, sha = save_model_v1(v1, tmp_path)
    with pytest.raises(ModelSchemaError):
        load_model_v2(path, expected_sha256=sha)
    with pytest.raises(ModelSchemaError):
        validate_model_v2(v1)


# ------------------------------------------------------------- 旁置 manifest（裁决④/第六份③）


def test_manifest_path_layout_fields_and_filename_sha(short_tmp):
    model = _model()
    _, model_sha = save_model_v2(model, short_tmp / "models")
    path, msha = publish_manifest_v2(
        short_tmp / "models", card="P2SYNTH-v1", model_sha256=model_sha,
        created_utc=FIXED_INSTANT, code_files=CODE_FILES)
    expected_dir = (short_tmp / "models" / "P2SYNTH-v1" / "manifests")
    assert Path(path).parent == expected_dir
    assert Path(path).name == f"{model_sha}.{msha}.json"
    raw = Path(path).read_bytes()
    assert msha == hashlib.sha256(raw).hexdigest()
    assert raw == _canonical_bytes(build_manifest_v2(
        model_sha256=model_sha, created_utc=FIXED_INSTANT,
        code_files=CODE_FILES))
    m = load_manifest_v2(path, expected_model_sha256=model_sha)
    assert set(m) == {"manifest_version", "model_sha256", "created_utc",
                      "code_sha256", "code_files"}
    assert m["manifest_version"] == MANIFEST_VERSION == 1
    assert m["model_sha256"] == model_sha
    assert m["created_utc"] == FIXED_INSTANT
    assert m["code_files"] == CODE_FILES
    assert m["code_sha256"] == code_sha256(CODE_FILES)
    assert code_sha256(CODE_FILES) == hashlib.sha256(
        _canonical_bytes(CODE_FILES)).hexdigest()


def test_manifest_fixed_moment_bytes_identical_across_roots(short_tmp):
    _, model_sha = save_model_v2(_model(), short_tmp / "m1")
    p1, s1 = publish_manifest_v2(short_tmp / "m1", card="P2SYNTH-v1",
                                 model_sha256=model_sha,
                                 created_utc=FIXED_INSTANT,
                                 code_files=CODE_FILES)
    save_model_v2(_model(), short_tmp / "m2")
    p2, s2 = publish_manifest_v2(short_tmp / "m2", card="P2SYNTH-v1",
                                 model_sha256=model_sha,
                                 created_utc=FIXED_INSTANT,
                                 code_files=CODE_FILES)
    assert Path(p1).name == Path(p2).name
    assert Path(p1).read_bytes() == Path(p2).read_bytes()
    assert s1 == s2


def test_manifest_atomic_publish_idempotent(short_tmp):
    _, model_sha = save_model_v2(_model(), short_tmp)
    p1, s1 = publish_manifest_v2(short_tmp, card="P2SYNTH-v1",
                                 model_sha256=model_sha,
                                 created_utc=FIXED_INSTANT,
                                 code_files=CODE_FILES)
    p2, s2 = publish_manifest_v2(short_tmp, card="P2SYNTH-v1",
                                 model_sha256=model_sha,
                                 created_utc=FIXED_INSTANT,
                                 code_files=CODE_FILES)
    assert p1 == p2 and s1 == s2
    assert not list(short_tmp.rglob("*.tmp"))
    leftovers = [p for p in (short_tmp / "P2SYNTH-v1" / "manifests").iterdir()
                 if p.suffix == ".tmp" or p.name.endswith(".tmp")]
    assert not leftovers


def test_manifest_coexistence_same_model(short_tmp):
    _, model_sha = save_model_v2(_model(), short_tmp)
    p1, s1 = publish_manifest_v2(short_tmp, card="P2SYNTH-v1",
                                 model_sha256=model_sha,
                                 created_utc="2026-12-01T00:00:00Z",
                                 code_files=CODE_FILES)
    p2, s2 = publish_manifest_v2(short_tmp, card="P2SYNTH-v1",
                                 model_sha256=model_sha,
                                 created_utc="2026-12-01T01:00:00Z",
                                 code_files=CODE_FILES)
    assert p1 != p2 and s1 != s2
    files = sorted((short_tmp / "P2SYNTH-v1" / "manifests").iterdir())
    assert len(files) == 2
    m1 = load_manifest_v2(p1, expected_model_sha256=model_sha)
    m2 = load_manifest_v2(p2, expected_model_sha256=model_sha)
    assert m1["created_utc"] == "2026-12-01T00:00:00Z"
    assert m2["created_utc"] == "2026-12-01T01:00:00Z"


def test_manifest_tamper_and_mismatch_rejected(short_tmp):
    _, model_sha = save_model_v2(_model(), short_tmp)
    path, _ = publish_manifest_v2(short_tmp, card="P2SYNTH-v1",
                                  model_sha256=model_sha,
                                  created_utc=FIXED_INSTANT,
                                  code_files=CODE_FILES)
    tampered = Path(path).read_bytes().replace(
        FIXED_INSTANT.encode(), b"2026-12-02T00:00:00Z")
    bad = Path(path).parent / f"{model_sha}.{'0' * 64}.json"
    bad.write_bytes(tampered)
    with pytest.raises(ModelIntegrityError):
        load_manifest_v2(bad, expected_model_sha256=model_sha)
    with pytest.raises(ModelSchemaError):
        load_manifest_v2(path, expected_model_sha256="1" * 64)


@pytest.mark.parametrize("bad_instant", [
    "2026-12-01T00:00:00z",          # 小写 z（写法冻结：Z 大写）
    "2026-12-01T00:00:00",           # 无偏移
    "2026-12-01",                    # 非时刻
])
def test_manifest_created_utc_strict(short_tmp, bad_instant):
    _, model_sha = save_model_v2(_model(), short_tmp)
    with pytest.raises(ModelSchemaError):
        publish_manifest_v2(short_tmp, card="P2SYNTH-v1",
                            model_sha256=model_sha,
                            created_utc=bad_instant, code_files=CODE_FILES)


def test_manifest_created_utc_offset_input_normalized_to_z(short_tmp):
    _, model_sha = save_model_v2(_model(), short_tmp)
    path, _ = publish_manifest_v2(
        short_tmp, card="P2SYNTH-v1", model_sha256=model_sha,
        created_utc="2026-11-30T19:00:00-05:00", code_files=CODE_FILES)
    m = load_manifest_v2(path, expected_model_sha256=model_sha)
    assert m["created_utc"] == FIXED_INSTANT   # 同一刻折叠为 Z 形式


def test_manifest_load_requires_z_form_on_disk(short_tmp):
    # 磁盘上的写法冻结为 Z 形式：手工构造 "+00:00" 形式（内容哈希自洽）也拒绝。
    _, model_sha = save_model_v2(_model(), short_tmp)
    m = build_manifest_v2(model_sha256=model_sha, created_utc=FIXED_INSTANT,
                          code_files=CODE_FILES)
    m["created_utc"] = "2026-12-01T00:00:00+00:00"
    data = _canonical_bytes(m)
    msha = hashlib.sha256(data).hexdigest()
    p = short_tmp / "P2SYNTH-v1" / "manifests" / f"{model_sha}.{msha}.json"
    p.parent.mkdir(parents=True)
    p.write_bytes(data)
    with pytest.raises(ModelSchemaError):
        load_manifest_v2(p, expected_model_sha256=model_sha)


def test_manifest_code_files_validation(short_tmp):
    _, model_sha = save_model_v2(_model(), short_tmp)
    with pytest.raises(ModelSchemaError):
        publish_manifest_v2(short_tmp, card="P2SYNTH-v1",
                            model_sha256=model_sha,
                            created_utc=FIXED_INSTANT, code_files={})
    with pytest.raises(ModelSchemaError):
        publish_manifest_v2(short_tmp, card="P2SYNTH-v1",
                            model_sha256=model_sha, created_utc=FIXED_INSTANT,
                            code_files={"C:/abs/path.py": HEX_A})
    with pytest.raises(ModelSchemaError):
        publish_manifest_v2(short_tmp, card="P2SYNTH-v1",
                            model_sha256=model_sha, created_utc=FIXED_INSTANT,
                            code_files={"../escape.py": HEX_A})
    with pytest.raises(ModelSchemaError):
        publish_manifest_v2(short_tmp, card="P2SYNTH-v1",
                            model_sha256=model_sha, created_utc=FIXED_INSTANT,
                            code_files={"src/x.py": "nothex"})


def test_build_manifest_roundtrip(short_tmp):
    m = build_manifest_v2(model_sha256=HEX_A, created_utc=FIXED_INSTANT,
                          code_files=CODE_FILES)
    data = _canonical_bytes(m)
    p = short_tmp / f"{HEX_A}.{hashlib.sha256(data).hexdigest()}.json"
    p.write_bytes(data)
    loaded = load_manifest_v2(p, expected_model_sha256=HEX_A)
    assert loaded == m


# ------------------------------------------------------------- 名字映射与写法冻结


def test_timepoint_decision_utc_mapping_roundtrip():
    z = "2026-12-01T13:00:00Z"
    assert timepoint_utc_to_decision_utc(z) == z
    assert decision_utc_to_timepoint_utc(z) == z
    assert timepoint_utc_to_decision_utc(
        "2026-12-01T08:00:00-05:00") == z
    with pytest.raises(ValueError):
        timepoint_utc_to_decision_utc("2026-12-01T13:00:00z")   # 小写 z
    with pytest.raises(ValueError):
        decision_utc_to_timepoint_utc("2026-12-01T13:00:00")    # 无偏移
    from datetime import datetime as _dt
    with pytest.raises(ValueError):
        timepoint_utc_to_decision_utc(_dt(2026, 12, 1, 13))     # naive


def test_signal_bar_open_utc_lives_in_opportunity_not_trade_key():
    # T237-2 留下的名字分歧②：signal_bar_open_utc 由机会层携带、不进 trade_key。
    assert "signal_bar_open_utc" not in TradeKey._fields
    opp = _opportunity()
    d = opp.to_dict()
    assert d["signal_bar_open_utc"] == "2026-12-01T12:00:00Z"


def test_trade_key_codec_roundtrip():
    # 键的编解码走 decision_v2.trade_key 全量校验与规范化（同刻异写法折叠）。
    tk = _tk()
    d = trade_key_to_dict(tk)
    assert set(d) == set(TradeKey._fields)
    assert trade_key_from_dict(d) == tk
    with pytest.raises(ModelSchemaError):
        del d["side"]
        trade_key_from_dict(d)
    with pytest.raises(TypeError):
        trade_key_to_dict(("not", "a", "tradekey"))
    with pytest.raises(TypeError):
        trade_key_from_dict(["not", "a", "dict"])


# ------------------------------------------------------------- 机会层


def test_opportunity_strict_keys_and_roundtrip():
    opp = _opportunity()
    d = opp.to_dict()
    assert set(d) == {"opportunity_id", "day_id", "signal_bar_open_utc",
                      "decision_utc", "symbol", "card_version", "trade_key",
                      "situation", "action", "target_cell", "entry_kind",
                      "entry_policy_hash", "planned", "exclusion_reason"}
    assert set(d["trade_key"]) == set(TradeKey._fields)
    opp2 = Opportunity.from_dict(d)
    assert opp2 == opp
    assert opportunity_from_json(record_to_json(opp)) == opp
    validate_opportunity(d)


def test_opportunity_day_id_is_signal_root_utc_open_date():
    # 裁决②四层表：day_id 取触发信号根 UTC 开盘日（不是决策时点的日）。
    opp = _opportunity(signal_bar_open_utc="2026-12-02T03:00:00+05:00")
    d = opp.to_dict()
    assert d["signal_bar_open_utc"] == "2026-12-01T22:00:00Z"
    assert d["day_id"] == "2026-12-01"
    with pytest.raises(ModelSchemaError):
        _opportunity(day_id="2026-12-02")            # 与信号根 UTC 开盘日不符
    with pytest.raises(ModelSchemaError):
        _opportunity(day_id="20261201")              # 非 YYYY-MM-DD


def test_opportunity_decision_utc_matches_trade_key_timepoint():
    # 名字分歧①的冻结映射：decision_utc（机会层）↔ timepoint_utc（键）。
    #机会层各冗余字段都必须与 trade_key 一致（fail-closed，构造即校验）。
    with pytest.raises(ModelSchemaError):
        _opportunity(trade_key=_tk(timepoint_utc="2026-12-01T14:00:00Z"))
    with pytest.raises(ModelSchemaError):
        _opportunity(symbol="OTHER")
    with pytest.raises(ModelSchemaError):
        _opportunity(entry_policy_hash="policy-hash-2")
    with pytest.raises(ModelSchemaError):
        _opportunity(card_version="OTHER-v1")
    with pytest.raises(ModelSchemaError):
        _opportunity(entry_kind="pending")


def test_opportunity_exclusion_reason_domain_and_na():
    opp = _opportunity(exclusion_reason="A0_catalog_excluded")
    validate_opportunity(opp.to_dict())
    with pytest.raises(ModelSchemaError):
        _opportunity(exclusion_reason="A0_ev_below")   # 非机械失格码
    with pytest.raises(ModelSchemaError):
        _opportunity(target_cell={"situation": "S1", "action": "A3",
                                  "features": {"trend_sma200": "na",
                                               "atr_pct_2000": "high"}})
    with pytest.raises(ModelSchemaError):
        _opportunity(planned="yes")


def test_e_prime_only_in_label():
    # 裁决①/共用字段表：实际成交根 e′ 只进标签（fill_time_utc），
    # 机会层与计价层的冻结键集里没有它的落点。
    opp_keys = set(_opportunity().to_dict())
    pricing_keys = set(_pricing().to_dict())
    for key in ("fill_time_utc", "fill_status", "e_prime",
                "actual_fill_bar_utc"):
        assert key not in opp_keys
        assert key not in pricing_keys
    lab = _label().to_dict()
    assert lab["fill_time_utc"] == "2026-12-01T14:00:00Z"


# ------------------------------------------------------------- 标签层


def test_label_strict_keys_and_roundtrip():
    lab = _label()
    d = lab.to_dict()
    assert set(d) == {"opportunity_id", "followup_cutoff_utc",
                      "fill_status", "fill_time_utc", "fill_visible",
                      "payoff_visible", "missing_reason",
                      "outcome_if_filled", "gross_r", "cost_r", "net_r"}
    assert LabelRecord.from_dict(d) == lab
    assert label_from_json(record_to_json(lab)) == lab
    validate_label_record(d)


def test_label_confirmed_nofill_zero_fee_must_be_three_zeros():
    lab = _label(fill_status="confirmed_nofill", fill_time_utc=None,
                 fill_visible=True, payoff_visible=True, missing_reason=None,
                 outcome_if_filled=None, gross_r=0.0, cost_r=0.0, net_r=0.0)
    validate_label_record(lab.to_dict())


def test_label_confirmed_nofill_not_encodable_as_time():
    # 裁决（第六份②四层表）：确认未成交编码成 time 会污染到期率。
    with pytest.raises(ModelSchemaError):
        _label(fill_status="confirmed_nofill", fill_time_utc=None,
               outcome_if_filled="time", gross_r=0.0, cost_r=0.0, net_r=0.0)


def test_label_confirmed_nofill_not_encodable_as_missing():
    # 编码成 (None, None, None)（缺失）会污染缺失率——同样拒绝。
    with pytest.raises(ModelSchemaError):
        _label(fill_status="confirmed_nofill", fill_time_utc=None,
               fill_visible=True, payoff_visible=False,
               missing_reason="followup_incomplete", outcome_if_filled=None,
               gross_r=None, cost_r=None, net_r=None)


def test_label_confirmed_nofill_with_actual_fee():
    lab = _label(fill_status="confirmed_nofill", fill_time_utc=None,
                 outcome_if_filled=None, gross_r=0.0, cost_r=0.02,
                 net_r=-0.02)
    validate_label_record(lab.to_dict())
    with pytest.raises(ModelSchemaError):
        _label(fill_status="confirmed_nofill", fill_time_utc=None,
               outcome_if_filled=None, gross_r=0.5, cost_r=0.02, net_r=0.48)


def test_label_filled_with_truncated_payoff_is_visible_fill_missing_payoff():
    # 裁决②四层表：已知成交但退出被截尾 → 成交可见、收益缺失（合法形态）。
    lab = _label(fill_status="filled", fill_time_utc="2026-12-01T14:00:00Z",
                 fill_visible=True, payoff_visible=False,
                 missing_reason="followup_incomplete", outcome_if_filled=None,
                 gross_r=None, cost_r=None, net_r=None)
    validate_label_record(lab.to_dict())
    # 但成交了却说 outcome 可见而收益缺失 → 拒绝
    with pytest.raises(ModelSchemaError):
        _label(fill_status="filled", payoff_visible=False,
               missing_reason="followup_incomplete", outcome_if_filled="win")


def test_label_net_identity_and_missing_reason_rules():
    with pytest.raises(ModelSchemaError):
        _label(gross_r=1.9, cost_r=0.05, net_r=0.5)
    with pytest.raises(ModelSchemaError):
        _label(payoff_visible=True, missing_reason="purge")   # 全可见不需理由
    lab = _label(fill_status="unknown", fill_time_utc=None, fill_visible=False,
                 payoff_visible=False, missing_reason="purge",
                 outcome_if_filled=None, gross_r=None, cost_r=None,
                 net_r=None)
    validate_label_record(lab.to_dict())
    assert set(MISSING_REASONS) == {"purge", "end_of_data", "followup_incomplete"}
    assert set(FILL_STATUSES) == {"filled", "confirmed_nofill", "unknown"}
    with pytest.raises(ModelSchemaError):
        _label(fill_status="unknown", payoff_visible=True,
               missing_reason=None, gross_r=None, cost_r=None, net_r=None)


def test_label_unknown_fill_outcome_must_be_null():
    # 评审 S1：未观察完（unknown）时"若成交的结局"同样不可知——
    # outcome_if_filled 带任何合法结局词（如 'win'）都必须拒绝。
    with pytest.raises(ModelSchemaError):
        _label(fill_status="unknown", fill_time_utc=None, fill_visible=False,
               payoff_visible=False, missing_reason="purge",
               outcome_if_filled="win", gross_r=None, cost_r=None, net_r=None)
    lab = _label(fill_status="unknown", fill_time_utc=None, fill_visible=False,
                 payoff_visible=False, missing_reason="purge",
                 outcome_if_filled=None, gross_r=None, cost_r=None, net_r=None)
    validate_label_record(lab.to_dict())


# ------------------------------------------------------------- 计价层


def test_pricing_strict_keys_and_roundtrip():
    pr = _pricing()
    d = pr.to_dict()
    assert set(d) == {"opportunity_id", "p_fill", "p_nofill", "p_fill_lower",
                      "p_win_cond", "p_loss_cond", "p_time_cond",
                      "cond_denominator", "lower_net_uncond", "c_opportunity",
                      "denominator_id", "weighting", "n_planned", "n_visible",
                      "n_missing", "n_filled", "n_confirmed_nofill"}
    assert PricingRecord.from_dict(d) == pr
    assert pricing_from_json(record_to_json(pr)) == pr
    validate_pricing_record(d)


def test_pricing_nofill_identity_and_cond_probabilities():
    with pytest.raises(ModelSchemaError):
        _pricing(p_nofill=0.5)
    with pytest.raises(ModelSchemaError):
        _pricing(p_win_cond=0.5)
    with pytest.raises(ModelSchemaError):
        _pricing(cond_denominator=None)              # 三结局必须带分母
    with pytest.raises(ModelSchemaError):
        _pricing(p_fill_lower=0.55, p_fill=None, p_nofill=None)


def test_pricing_nofill_literal_pair_with_tolerance():
    # 评审 S2：独立指定的字面量对（0.83/0.17）与 1−p_fill 的最近双允许有
    # 1 ulp 级差异——位等会误拒；改容差后合法，粗错（0.5）仍拒。
    pr = _pricing(p_fill=0.83, p_nofill=0.17)
    validate_pricing_record(pr.to_dict())
    with pytest.raises(ModelSchemaError):
        _pricing(p_fill=0.83, p_nofill=0.5)


def test_pricing_nofill_must_be_bool_free_finite_probability():
    # T237-7（裁决第 5 项）：p_fill/p_nofill 成对出现时两者各自都须为非布尔
    # 有限数且在 [0,1] 内，然后再核互补关系。旧实现只核 p_fill、对 p_nofill
    # 直接做差——NaN 的差比较恒 False、接近零的负数差在 1e-9 内、bool 是
    # int 子类，三者都能绕过互补差一行，须显式拒绝。
    with pytest.raises(ModelSchemaError):
        _pricing(p_fill=1.0, p_nofill=float("nan"))
    with pytest.raises(ModelSchemaError):
        _pricing(p_fill=1.0, p_nofill=-1e-15)
    with pytest.raises(ModelSchemaError):
        _pricing(p_fill=0.0, p_nofill=True)
    with pytest.raises(ModelSchemaError):
        _pricing(p_fill=1.0, p_nofill=1.5)


def test_pricing_marginals_only_record_is_legal_but_unpriced():
    # 只有两个边际下界（p_fill_lower + 条件 EV）时：计价层没有无条件下界落点，
    # 该候选由适配器记 A0_pending_unpriced（裁决③）；计价层本身合法。
    pr = _pricing(p_fill=0.6, p_nofill=0.4, p_fill_lower=0.55,
                  p_win_cond=None, p_loss_cond=None, p_time_cond=None,
                  cond_denominator=None, lower_net_uncond=None,
                  c_opportunity=None, denominator_id=None, weighting=None)
    validate_pricing_record(pr.to_dict())


def test_pricing_bound_requires_cost_denominator_and_weighting():
    with pytest.raises(ModelSchemaError):
        _pricing(c_opportunity=None)
    with pytest.raises(ModelSchemaError):
        _pricing(denominator_id=None)
    with pytest.raises(ModelSchemaError):
        _pricing(weighting="pips")
    pr = _pricing(lower_net_uncond=None)             # 只照录成本也须带分母语境
    validate_pricing_record(pr.to_dict())


def test_pricing_integer_counts_invariants():
    with pytest.raises(ModelSchemaError):
        _pricing(n_planned=100)                      # ≠ visible + missing
    with pytest.raises(ModelSchemaError):
        _pricing(n_filled=120, n_confirmed_nofill=80)  # 200 > visible 190
    with pytest.raises(ModelSchemaError):
        _pricing(n_visible=None)                     # 计数必须成组


# ------------------------------------------------------------- 三层互链


def test_link_records_by_opportunity_id():
    opp = _opportunity()
    lab = _label(opportunity_id=opp.opportunity_id)
    pr = _pricing(opportunity_id=opp.opportunity_id)
    link_records(opp, label=lab, pricing=pr)
    with pytest.raises(ModelSchemaError):
        link_records(opp, label=_label(opportunity_id="opp-9999"))
    with pytest.raises(ModelSchemaError):
        link_records(opp, pricing=_pricing(opportunity_id="opp-9999"))
