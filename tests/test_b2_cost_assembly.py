"""T257：四入口成本装配的 B2 口径钉测（docs/research/b2-cost-assembly-check-2026-12-02.md §五）。

只钉装配层语义，不跑编排器/关卡（端到端见 tests/test_iterate_cards_b2.py 的 T247 用例）：

- 绿（现状即 B2）：开发编排器（iterate.evaluator）的 build_costs 三零分项、薄桶移除、
  Ask 腿完整 p90、薄桶/缺桶平仓回退到最大有效 p90；cost_version 对模型与水位变化敏感；
  ×1.5/×2/0.1 滑点变体常量；ScaledCosts 对零成本是空操作（--costs zero 下 ×1.5 否决
  空转的机理）；领取闸凭证无成本字段、生产缺表 fail-fast。
- 红（xfail(strict=True) 钉住现状不符合 B2，修接线后须删 xfai 改断言）：
  主仓 Costs（bt gate/screen/candidate check auto 的装配）在薄桶小时按自身 p90；
  零成本装配（ZeroCosts）丢失薄桶禁入。

全部合成输入（synthetic.synth_spread_payload 的合成点差缓存 + 最小 meta 哨兵）+
临时目录；不读真实行情/锁箱/留出段/生产台账；不连终端。
"""
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

from mt5quant.research.iterate import synthetic as syn
from mt5quant.research.iterate.data import HOLDOUT_START
from mt5quant.research.iterate.evaluator import (
    COST_BASIS,
    PRESSURE_SCALES,
    SLIPPAGE_SENSITIVITY,
    build_costs,
    cost_version,
    scaled,
)
from mt5quant.research.iterate.ledger import canonical_json
from mt5quant.research.iterate.spread_input import load_spread_model
from mt5quant.research.iterate import round1 as proto
from mt5quant.validation.robustness import ScaledCosts

REPO = Path(__file__).resolve().parents[1]
PRICE = 2000.0
H8_REL = 4.0e-5        # 合成模型普通小时 p90
HWIDE_REL = 6.0e-5     # 换日前/后小时（16/18）p90 = 有效小时最大 p90
THIN_HOUR = 3          # 合成模型的薄桶（5 天覆盖，p90 = H8_REL）
MISSING_HOUR = 17      # 整桶缺失


def _write_spread_cache(root: Path) -> str:
    """只写 {root}/costs/spread_model.json（v2 封装）——load_spread_model 与
    主仓 build_costs(research_store=True) 都只消费这一份文件，无需 bars。"""
    payload, watermarks = syn.synth_spread_payload()
    d = Path(root) / "costs"
    d.mkdir(parents=True, exist_ok=True)
    doc = {"version": 2, "mode": "relative", "watermarks": watermarks,
           "model": payload,
           "model_sha256": hashlib.sha256(
               canonical_json(payload).encode("utf-8")).hexdigest()}
    path = d / "spread_model.json"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(path)


def _load_run_backtest():
    """scripts/run_backtest.py（主仓 build_costs / entry_policy_for / ZeroCosts 的
    所在模块）——与 tests/test_research_bt_script.py 的 load_bt 同一装载法。"""
    spec = importlib.util.spec_from_file_location(
        "run_backtest_t257", REPO / "scripts" / "run_backtest.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- 入口②：B2 基准

def test_orchestrator_costs_are_spread_only_with_thin_hours_removed(tmp_path):
    """开发编排器装配（裁决四 §1 基准）：隔夜费/佣金/额外滑点全零（装配后
    可断言的 costs 对象本身），薄桶与缺桶小时都不在有效模型里。"""
    path = _write_spread_cache(tmp_path)
    model, info = load_spread_model(path, "XAUUSD", bound=HOLDOUT_START)
    costs = build_costs(model, "XAUUSD")
    assert float(costs.commission_per_lot("XAUUSD")) == 0.0
    rule = costs.swap.rule("XAUUSD")
    assert float(rule.long_per_day) == 0.0 and float(rule.short_per_day) == 0.0
    assert float(costs.slippage_model.spread_fraction) == 0.0
    assert float(costs.slippage_model.fixed_price) == 0.0
    assert not costs.slippage_model.event_hours
    table = costs.spread._per_symbol["XAUUSD"]
    assert THIN_HOUR not in table and MISSING_HOUR not in table   # 薄桶当缺桶
    assert info["thin_hours_ny"] == [THIN_HOUR]
    assert info["missing_hours_ny"] == [THIN_HOUR, MISSING_HOUR]
    assert info["min_days_per_hour"] == 20


def test_orchestrator_ask_leg_full_p90_and_fallback(tmp_path):
    """Ask 腿完整点差 + 薄桶/缺桶平仓回退：普通小时按该小时完整 p90×成交价；
    薄桶不能按自身 p90 平仓——回退到有效小时最大 p90（换日前后小时）。"""
    path = _write_spread_cache(tmp_path)
    model, _info = load_spread_model(path, "XAUUSD", bound=HOLDOUT_START)
    costs = build_costs(model, "XAUUSD")
    assert costs.spread_p90("XAUUSD", 8, price=PRICE) == pytest.approx(H8_REL * PRICE)
    assert costs.spread_p90("XAUUSD", 3, price=PRICE) == pytest.approx(HWIDE_REL * PRICE)
    assert costs.spread_p90("XAUUSD", 3, price=PRICE) != pytest.approx(H8_REL * PRICE)
    assert costs.spread_p90("XAUUSD", MISSING_HOUR, price=PRICE) \
        == pytest.approx(HWIDE_REL * PRICE)


def test_cost_version_tracks_model_and_watermark(tmp_path):
    """身份串敏感性（错快照可识别的机理）：换一份摘要不同的模型、或只改水位
    元组，cost_version 都必须变（spread_input_sha256 覆盖模型+水位）。"""
    path = _write_spread_cache(tmp_path)
    _model, info = load_spread_model(path, "XAUUSD", bound=HOLDOUT_START)
    base = cost_version(info)
    assert base.startswith("spread-only(ask-leg full p90 by fill NY hour)")
    assert "swap=0" in base and "commission=0" in base and "extra_slippage=0" in base
    assert "thin_hour=missing" in base and "slip=0.0" in base
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    doc["watermarks"]["XAUUSD"]["last_msc"] -= 20 * 86_400_000   # 只改水位（仍在界内）
    Path(path).write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    _m2, info2 = load_spread_model(path, "XAUUSD", bound=HOLDOUT_START)
    assert cost_version(info2) != base
    for h, st in doc["model"]["per_symbol"]["XAUUSD"].items():
        if int(h) not in (THIN_HOUR, MISSING_HOUR):
            st["p90"] = round(st["p90"] * 2.0, 9)
    doc["model_sha256"] = hashlib.sha256(
        canonical_json(doc["model"]).encode("utf-8")).hexdigest()
    Path(path).write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    _m3, info3 = load_spread_model(path, "XAUUSD", bound=HOLDOUT_START)
    assert cost_version(info3) not in (base, cost_version(info2))


def test_pressure_and_slippage_variant_constants(tmp_path):
    """压力档与敏感性常量（裁决四 §1）：×1.5 有否决力、×2 只报告、0.1×p90
    单列——编排器把它们作为每折变体；对同一 costs 的 ×1.5 缩放比值恰 1.5。"""
    assert PRESSURE_SCALES == (1.5, 2.0)
    assert SLIPPAGE_SENSITIVITY == 0.1
    assert proto.VARIANTS == ("x1.5", "x2", "slippage", "delay")
    path = _write_spread_cache(tmp_path)
    model, _info = load_spread_model(path, "XAUUSD", bound=HOLDOUT_START)
    costs = build_costs(model, "XAUUSD")
    x15 = scaled(costs, 1.5)
    assert x15.spread_p90("XAUUSD", 8, price=PRICE) \
        == pytest.approx(1.5 * costs.spread_p90("XAUUSD", 8, price=PRICE))


def test_x15_over_zero_costs_is_vacuous(tmp_path):
    """--costs zero 下 ×1.5 否决空转的机理钉住：ScaledCosts 包装零成本仍是零，
    缩放前后无边际——正式 gate 用 --costs zero 时该否决退化为基准期望检验。"""
    rb = _load_run_backtest()
    zero = rb.ZeroCosts()
    assert zero.spread_p90("XAUUSD", 8, price=PRICE) == 0.0
    z15 = ScaledCosts(zero, 1.5)
    assert z15.spread_p90("XAUUSD", 8, price=PRICE) == 0.0


# ----------------------------------------- 入口③/①：现状不符合 B2 的钉子（红）

@pytest.mark.xfail(strict=True, reason="T257 矩阵四.2：主仓 Costs 装配原始点差"
                   "模型、引擎查询不带 min_days_per_hour——薄桶按自身 p90 平仓，"
                   "不符合 B2（薄桶当缺桶、回退最大有效 p90）；修接线后删 xfail")
def test_mainline_costs_thin_hour_exit_should_fall_back_to_max_valid_p90(tmp_path):
    """B2 期望（当前红）：bt gate/screen/candidate check auto 的装配函数
    （scripts/run_backtest.build_costs，research_store 语义）在薄桶小时的
    spread_p90 查询应与编排器同口径（回退有效小时最大 p90）。"""
    rb = _load_run_backtest()
    path = _write_spread_cache(tmp_path)
    assert Path(path).exists()
    specs = Path(tmp_path) / "specs" / "latest.json"
    specs.parent.mkdir(parents=True, exist_ok=True)
    specs.write_text(json.dumps(
        {"XAUUSD": {"name": "XAUUSD", "contract_size": 100.0, "volume_min": 0.01,
                    "volume_step": 0.01, "volume_max": 200.0, "swap_mode": 0,
                    "swap_long": 0.0, "swap_short": 0.0, "swap_rollover3days": 0}}),
        encoding="utf-8")
    costs, _ver = rb.build_costs(str(tmp_path), "XAUUSD", 0.0, 0.0,
                                 research_store=True)
    assert costs.spread_p90("XAUUSD", THIN_HOUR, price=PRICE) \
        == pytest.approx(HWIDE_REL * PRICE)   # 实测 = H8_REL×PRICE（自身 p90）→ 红


@pytest.mark.xfail(strict=True, reason="T257 矩阵四.6：--costs zero 的 ZeroCosts 无"
                   " spread 属性，entry_policy_for 不并缺桶/薄桶小时——薄桶禁入"
                   "丢失；不符合 B2（禁入是可交易性规则，不依赖成本模型）；修接线"
                   "后删 xfail")
def test_mainline_zero_costs_should_keep_thin_hour_entry_ban():
    """B2 期望（当前红）：零成本装配下禁入策略仍应并入点差模型的缺统计/薄桶
    小时（sessions.toml [costs] missing_hour_policy=forbid + min_days=20）。"""
    rb = _load_run_backtest()
    from mt5data.sessions import load_session_policy
    policy = load_session_policy(str(REPO / "config" / "sessions.toml"))
    merged = rb.entry_policy_for(rb.ZeroCosts(), "XAUUSD", policy)
    banned = merged.forbidden_hours_ny.get("XAUUSD", frozenset())
    assert THIN_HOUR in banned and MISSING_HOUR in banned   # 实测恒空 → 红


# ------------------------------------------------- 入口④：领取闸无成本装配

def test_claims_flow_records_no_cost_fields(tmp_path):
    """历史复核领取闸（合成哨兵）：凭证只含固定身份与 meta 内容指纹，无任何
    成本字段；同身份二次领取被拒；生产语义缺表构造即停（T243-a）。"""
    from mt5quant.research.ledger import Ledger
    from mt5quant.research.iterate.official import (
        ClaimsTableMissingError, OfficialTrialLedger)
    from mt5quant.research.iterate.data import HoldoutAlreadyClaimedError

    store = Path(tmp_path) / "store"
    hdir = store / "bars" / "XAUUSD" / "H1"
    hdir.mkdir(parents=True)
    (hdir / "meta.json").write_text(json.dumps(
        {"symbol": "XAUUSD", "timeframe": "H1", "rows": 1,
         "data_sha256": "sentinel:" + "0" * 64}), encoding="utf-8")
    ledger_path = Path(tmp_path) / "official.sqlite"
    with Ledger(str(ledger_path), create=True) as led:
        led.record_round_open(
            round_id="R2577", candidates=["C910"], trial_budget=8,
            lockbox_uses_max=1, dsr_trial_scope="rounds_lineage",
            advance_rule="pre-written", close_rule="budget",
            approved_by="pytest", evaluation={"C910": {}},
            toml_sha256="0" * 64, git_commit="0" * 40)
    with OfficialTrialLedger(str(ledger_path), round_id="R2577",
                             sandbox=True) as ad:
        claim = ad.claim_holdout(str(store), "XAUUSD", "H1",
                                 frozen_ref="t257", custodian="pytest")
        fields = sorted(vars(claim))
        assert not [k for k in fields if "cost" in k.lower() or "spread" in k.lower()]
        assert claim.status == "claimed"
        with pytest.raises(HoldoutAlreadyClaimedError):
            ad.claim_holdout(str(store), "XAUUSD", "H1",
                             frozen_ref="again", custodian="pytest")
        ad.release_holdout(claim.claim_id)
        ad.finish_holdout(claim.claim_id, "revealed")
        assert ad.claim_status(claim.claim_id) == "revealed"
    prod_ledger = Path(tmp_path) / "prod.sqlite"
    with Ledger(str(prod_ledger), create=True) as led:
        led.record_round_open(
            round_id="R2577", candidates=["C910"], trial_budget=8,
            lockbox_uses_max=1, dsr_trial_scope="rounds_lineage",
            advance_rule="pre-written", close_rule="budget",
            approved_by="pytest", evaluation={"C910": {}},
            toml_sha256="0" * 64, git_commit="0" * 40)
    with pytest.raises(ClaimsTableMissingError):
        OfficialTrialLedger(str(prod_ledger), round_id="R2577")   # 生产语义缺表即停
