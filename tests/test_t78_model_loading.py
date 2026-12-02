"""T78: frozen synthetic models reach the real CLI, signal code and paper broker."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from mt5data.store import save_bars
from mt5live.config import LiveConfig, load
from mt5live.monitor import write_role_heartbeat
from mt5quant.prob.artifact import save_model
from mt5quant.research.gate import experiment_fingerprint
from mt5quant.strategies.library.prob.level_decision import LevelDecisionS1Demo


ROOT = Path(__file__).resolve().parents[1]
STRATEGY = "mt5quant.strategies.library.prob.level_decision:LevelDecisionS1Demo"
H_STRATEGY = "mt5quant.strategies.library.buy_hold:BuyHold"
MAGIC = 780001
EXPERIMENT = {"bars_meta": {"source": "handwritten synthetic fixture"},
              "cost_version": "synthetic-only", "sessions_sha": "synth-session-v1"}
NOW = datetime(2024, 4, 2, 10, 0, 7)
CARD = f'''id = "P978-v1"
version = 1
strategy = "{STRATEGY}"
symbols = ["XAUUSD"]
timeframe = "H1"
segment = "validation"
primary_statistic = "dsr_v0"
session = "synthetic only"
phenomenon = "synthetic fixture"
mechanism = "synthetic fixture"
should_fail_when = "synthetic fixture"
falsified_if = "synthetic fixture"
graveyard_checked = []
[rules]
entry = "synthetic"
exit = "synthetic"
stop = "synthetic"
[expected]
delta_p = "synthetic"
triggers_per_year = "synthetic"
[prob]
situations = ["S1"]
hypotheses = ["S1:A1:break>base", "S1:A2:retest>base", "S1:A3:fade>base", "S1:A4:reclaim>base"]
bracket = {{ sl_atr = 1.0, tp_atr = 2.0, horizon_bars = 8 }}
level_grid = {{ XAUUSD = 2.0 }}
approach = {{ lookback_bars = 12, min_distance_atr = 1.0, touch_atr = 0.25 }}
breakout_atr = 0.25
retest_window_bars = 4
expected_delta_p = 0.04
features = ["trend_sma200", "atr_pct_2000"]
prior_strength = 100
min_cell = 100
lb_z = 1.0
entry_threshold_cost_mult = 2.0
'''


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def frozen_model(*, strong=True):
    # Handwritten probabilities, no fit/label/backtest called even by the fixture.
    estimate = dict(n=1000, p_win=0.9 if strong else 0.1,
                    p_loss=0.1 if strong else 0.9, p_time=0.0,
                    r_win=1.9, r_loss=-1.05, r_time=0.0,
                    se_win=0.01, se_loss=0.01)
    return {
        "schema_version": 1, "prob_version": "1.0.0",
        "symbols": ["XAUUSD"], "timeframe": "H1",
        "fit_window": {"start": "2020-01-01", "end": "2020-02-01"},
        "purge_bars": 10,
        "bracket": {"sl_atr": 1.0, "tp_atr": 2.0, "horizon_bars": 8},
        "situations": ["S1"], "features": ["trend_sma200", "atr_pct_2000"],
        "policy": {"z": 1.0, "threshold_mult": 2.0},
        "allowed_hypotheses": ["*:A1", "*:A2", "*:A3", "*:A4"],
        "cost_r_by_situation_action": {"S1|A3": 0.001},
        "prob_table": {
            "schema_version": 1, "group_by": ["trend_sma200", "atr_pct_2000"],
            "prior_strength": 100, "min_cell": 100,
            "base_rates": {"A3": estimate},
            "parents": [{"situation": "S1", "action": "A3", **estimate}],
            "cells": [],
        },
    }


def fingerprint(model, card_bytes, cfg):
    return experiment_fingerprint(
        strategy_ref=cfg["strategy"], card="P978-v1", model_dict=model,
        params={"strategy_params": cfg.get("params", {}),
                "card_sha256": hashlib.sha256(card_bytes).hexdigest()},
        features=["trend_sma200", "atr_pct_2000"],
        **cfg["experiment"])["sha256"]


def make_config(tmp_path, *, strong=True):
    card = write(tmp_path / "config" / "P978-v1.toml", CARD)
    model = frozen_model(strong=strong)
    model_path, sha = save_model(model, card.parent / "models")
    cfg = dict(symbol="XAUUSD", timeframe="H1", strategy=STRATEGY,
               magic=MAGIC, lookback_bars=2100, volume_lots=0.01,
               data_root=str(tmp_path / "data"),
               model_path="models/" + Path(model_path).name,
               model_sha256=sha, card_path=card.name,
               experiment=EXPERIMENT)
    cfg["experiment_sha256"] = fingerprint(model, card.read_bytes(), cfg)
    path = tmp_path / "config" / "live.toml"
    write_config(path, cfg)
    return path, cfg, model


def toml_value(value):
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {toml_value(v)}" for k, v in value.items()) + " }"
    if isinstance(value, float) and math.isnan(value):
        return "nan"
    return json.dumps(value)


def write_config(path, cfg):
    write(path, "\n".join(f"{k} = {toml_value(v)}" for k, v in cfg.items()) + "\n")


def update_model(path, cfg, model, *, rebind=False):
    model_path, sha = save_model(model, path.parent / "models")
    cfg.update(model_path="models/" + Path(model_path).name, model_sha256=sha)
    if rebind:
        cfg["experiment_sha256"] = fingerprint(model, (path.parent / cfg["card_path"]).read_bytes(), cfg)
    write_config(path, cfg)


@pytest.fixture
def runner(monkeypatch):
    spec = importlib.util.spec_from_file_location("t78_live_runner", ROOT / "scripts/live_runner.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "now_utc", lambda: NOW)

    def forbidden(*a, **kw):
        pytest.fail("T78 offline test must never call fit or connect a gateway")

    monkeypatch.setattr(LevelDecisionS1Demo, "fit", forbidden)
    monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file", forbidden)
    return mod


def paper_inputs(tmp_path, data_root):
    rows = [(98.5, 99.0, 98.0, 98.5)] * 2100 + [(99.5, 99.9, 99.0, 99.0)]
    bars = pd.DataFrame(rows, columns=["open", "high", "low", "close"])
    bars.insert(0, "time", pd.date_range(end="2024-04-02 09:00", periods=len(rows), freq="h"))
    bars["tick_volume"], bars["spread"], bars["real_volume"] = 10, 5, 0
    save_bars(str(data_root), "XAUUSD", "H1", bars)
    write(data_root / "specs/latest.json", json.dumps({"XAUUSD": {
        "contract_size": 100.0, "volume_min": 0.01, "volume_step": 0.01, "volume_max": 100.0}}))
    risk = write(tmp_path / "risk.toml", '''version = 1
symbols = ["XAUUSD"]
max_lots_per_order = 0.01
max_positions_per_symbol = 1
max_usd_exposure = 100000.0
max_orders_per_minute = 6
daily_loss_cap_usd = 500.0
''')
    sessions = write(tmp_path / "sessions.toml", '''version = 1
[rollover]
local_time = "17:00"
tz = "America/New_York"
[forbidden]
pre_minutes = 0
post_minutes = 0
exempt_symbols = []
[costs]
spread_gate_multiplier = 3.0
missing_hour_policy = "forbid"
''')
    write_role_heartbeat(str(data_root / "live"), "risk", interval=10.0, now=NOW)
    return ["--risk-config", str(risk), "--sessions-config", str(sessions), "--no-spread-gate"]


def offline_args(path):
    return ["--config", str(path), "--once", "--dry-run", "--offline", "--paper"]


@pytest.mark.parametrize("tier", ["parents", "base_rates", "cells"])
def test_main_consumes_two_frozen_models_in_real_paper_runner(tmp_path, monkeypatch, runner, tier):
    # Ignoring with_model's NEW instance, replacing it in _run, or ignoring the
    # artifact all break the signal and real persisted execution assertions.
    attached = []
    original = LevelDecisionS1Demo.with_model

    def observe(self, model):
        result = original(self, model)
        assert result is not self
        assert self._table is None
        attached.append(result)
        return result

    monkeypatch.setattr(LevelDecisionS1Demo, "with_model", observe)
    original_runner = runner.SignalRunner

    def consume(cfg, strategy, **kw):
        assert strategy is attached[-1]
        return original_runner(cfg, strategy, **kw)

    monkeypatch.setattr(runner, "SignalRunner", consume)
    signals, positions = [], []
    unrelated = tmp_path / "unrelated-cwd"
    unrelated.mkdir()
    monkeypatch.chdir(unrelated)
    for strong in (True, False):
        root = tmp_path / str(strong)
        path, cfg, model = make_config(root, strong=strong)
        if tier == "base_rates":
            model["prob_table"]["parents"] = []
            update_model(path, cfg, model, rebind=True)
        elif tier == "cells":
            estimate = model["prob_table"]["base_rates"]["A3"]
            model["prob_table"]["cells"] = [{
                "situation": "S1", "action": "A3", **estimate,
                "features": {"trend_sma200": "above", "atr_pct_2000": "high"}}]
            # Make the fallback estimate imply the opposite decision so a
            # mistakenly skipped valid cell cannot pass by using its parent.
            fallback = frozen_model(strong=not strong)["prob_table"]
            model["prob_table"]["base_rates"] = fallback["base_rates"]
            model["prob_table"]["parents"] = fallback["parents"]
            update_model(path, cfg, model, rebind=True)
        data = root / "override-data"
        args = paper_inputs(root, data)
        assert runner.main(offline_args(path) + ["--data-dir", str(data)] + args) == 0
        hb = read_json(data / "live" / f"heartbeat-{MAGIC}.json")
        assert hb["last_error"] is None
        signals.append(hb["last_decision"]["signal"])
        book = read_json(data / "live/paper" / f"state-{MAGIC}.json")
        positions.append(book["positions"])
        assert not Path(cfg["data_root"]).exists()
        if strong:
            intent = read_json(data / "live" / f"expected-{MAGIC}.json")
            assert intent["status"] == "confirmed"
            assert intent["volume"] == 0.01
    assert signals == [-1, 0]
    assert len(positions[0]) == 1 and positions[1] == []
    assert positions[0][0]["side"] == "sell"
    assert positions[0][0]["volume"] == 0.01
    assert positions[0][0]["sl"] > positions[0][0]["tp"]
    assert len(attached) == 2


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() if p.is_file() else None
            for p in root.rglob("*")}


def assert_rejected_without_effects(runner, path, cfg, monkeypatch, *, mode=None):
    data = Path(cfg["data_root"])
    for name in (f"heartbeat-{MAGIC}.json", f"expected-{MAGIC}.json",
                 f"paper/state-{MAGIC}.json", f"runner-{MAGIC}.lock", "HALT"):
        write(data / "live" / name, "existing bytes must survive\n")
    before = snapshot(path.parent.parent)
    reached = []

    def forbidden(*args, **kwargs):
        reached.append(True)
        raise AssertionError("preflight reached a side-effect boundary")

    for attr in ("guarded_main", "MagicInstanceLock", "HeartbeatWriter", "PaperBroker", "load_bars"):
        monkeypatch.setattr(runner, attr, forbidden)
    argv = offline_args(path) if mode is None else ["--config", str(path), "--once", *mode]
    assert runner.main(argv) == 2
    assert reached == []
    assert snapshot(path.parent.parent) == before


@pytest.mark.parametrize("case", [
    "no_model", "missing_file", "wrong_hash", "bad_json", "wrong_type",
    "experiment_hash", "symbols", "timeframe", "bracket",
    "allowed_hypotheses", "situations", "features", "policy", "schema_version", "prob_version",
    "missing_symbols", "missing_timeframe", "missing_bracket", "missing_allowed_hypotheses",
    "missing_fit_window", "missing_purge_bars", "missing_features", "missing_policy",
    "missing_situations", "missing_prob_version", "missing_schema_version",
    "fit_start", "fit_end", "fit_order", "fit_future", "purge_short", "purge_type",
    "table_type", "table_features", "table_prior", "table_min_cell",
    "config_symbol", "config_timeframe", "config_params", "lookback",
])
def test_main_model_preflight_rejects_before_all_side_effects(tmp_path, monkeypatch, runner, case):
    path, cfg, model = make_config(tmp_path)
    if case == "no_model":
        for key in ("model_path", "model_sha256", "card_path", "experiment_sha256", "experiment"):
            cfg.pop(key)
    elif case == "missing_file":
        cfg["model_path"] = "missing.json"
    elif case == "wrong_hash":
        cfg["model_sha256"] = "0" * 64
    elif case in {"bad_json", "wrong_type"}:
        payload = b"{ broken" if case == "bad_json" else b"[]"
        (path.parent / cfg["model_path"]).write_bytes(payload)
        cfg["model_sha256"] = hashlib.sha256(payload).hexdigest()
    elif case.startswith("missing_"):
        key = case.removeprefix("missing_")
        model.pop(key)
        update_model(path, cfg, model, rebind=True)
    else:
        mutations = {
            "experiment_hash": (cfg, "experiment_sha256", "a" * 64),
            "symbols": (model, "symbols", ["EURUSD"]),
            "timeframe": (model, "timeframe", "M15"),
            "bracket": (model, "bracket", {"sl_atr": 1.0, "tp_atr": 2.0}),
            "allowed_hypotheses": (model, "allowed_hypotheses", []),
            "situations": (model, "situations", ["S2"]),
            "features": (model, "features", []), "policy": (model, "policy", {}),
            "schema_version": (model, "schema_version", 2),
            "prob_version": (model, "prob_version", "unknown"),
            "fit_start": (model["fit_window"], "start", None),
            "fit_end": (model["fit_window"], "end", "not a date"),
            "fit_order": (model["fit_window"], "end", "2019-01-01"),
            "fit_future": (model["fit_window"], "end", "2099-01-01"),
            "purge_short": (model, "purge_bars", 9), "purge_type": (model, "purge_bars", True),
            "table_type": (model, "prob_table", []),
            "table_features": (model["prob_table"], "group_by", []),
            "table_prior": (model["prob_table"], "prior_strength", 1),
            "table_min_cell": (model["prob_table"], "min_cell", 1),
            "config_symbol": (cfg, "symbol", "EURUSD"),
            "config_timeframe": (cfg, "timeframe", "M15"),
            "config_params": (cfg, "params", {"unused": 1}),
            "lookback": (cfg, "lookback_bars", 40),
        }
        target, key, value = mutations[case]
        target[key] = value
        update_model(path, cfg, model, rebind=case != "experiment_hash")
    write_config(path, cfg)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)


@pytest.mark.parametrize("old,new", [
    ('timeframe = "H1"', 'timeframe = "M15"'),
    ('symbols = ["XAUUSD"]', 'symbols = ["EURUSD"]'),
    (f'strategy = "{STRATEGY}"', f'strategy = "{H_STRATEGY}"'),
    ('sl_atr = 1.0', 'sl_atr = 1.5'),
    ('horizon_bars = 8', 'horizon_bars = 9'),
    ('XAUUSD = 2.0', 'XAUUSD = 3.0'),
    ('lookback_bars = 12', 'lookback_bars = 13'),
    ('breakout_atr = 0.25', 'breakout_atr = 0.5'),
    ('retest_window_bars = 4', 'retest_window_bars = 5'),
    ('prior_strength = 100', 'prior_strength = 101'),
    ('min_cell = 100', 'min_cell = 101'),
    ('lb_z = 1.0', 'lb_z = 2.0'),
    ('entry_threshold_cost_mult = 2.0', 'entry_threshold_cost_mult = 3.0'),
    ('"S1:A4:reclaim>base"', '"S2:A4:reclaim>base"'),
    ('features = ["trend_sma200", "atr_pct_2000"]', 'features = ["trend_sma200"]'),
    ('segment = "validation"', 'segment = "discovery"'),
])
def test_rehashed_card_must_match_strategy_scope(tmp_path, monkeypatch, runner, old, new):
    path, cfg, model = make_config(tmp_path)
    card = path.parent / cfg["card_path"]
    write(card, CARD.replace(old, new))
    update_model(path, cfg, model, rebind=True)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)


@pytest.mark.parametrize("mode", [[], ["--dry-run"], ["--paper"], ["--paper", "--dry-run"]])
def test_unreleased_fittable_online_rejected_even_with_self_claimed_approval(tmp_path, monkeypatch, runner, mode):
    path, cfg, model = make_config(tmp_path)
    model.update(approved=True, approved_by="self-claim", synthetic=True, release_id="self-claim")
    update_model(path, cfg, model, rebind=True)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch, mode=mode)


def test_nonfittable_cannot_silently_ignore_model(tmp_path, monkeypatch, runner):
    path, cfg, _ = make_config(tmp_path)
    cfg["strategy"] = H_STRATEGY
    write_config(path, cfg)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)


@pytest.mark.parametrize("field,value", [
    ("model_path", None), ("model_sha256", None), ("card_path", None),
    ("experiment_sha256", None), ("model_path", ""), ("card_path", 7),
    ("model_sha256", "g" * 64), ("model_sha256", "a" * 63),
    ("experiment_sha256", True), ("experiment_sha256", "a" * 65),
])
def test_model_config_fields_fail_fast_for_direct_and_toml(tmp_path, field, value):
    path, cfg, _ = make_config(tmp_path)
    cfg[field] = value
    with pytest.raises(ValueError):
        LiveConfig(**cfg)
    if value is None:
        cfg.pop(field)
    write_config(path, cfg)
    with pytest.raises(ValueError):
        load(str(path))


def test_config_paths_follow_config_directory_and_old_defaults_unchanged(tmp_path, monkeypatch):
    path, cfg, _ = make_config(tmp_path)
    monkeypatch.chdir(tmp_path)
    actual = load(str(path))
    assert Path(actual.model_path) == path.parent / cfg["model_path"]
    assert Path(actual.card_path) == path.parent / cfg["card_path"]
    old = {k: v for k, v in cfg.items()
           if k not in {"model_path", "model_sha256", "card_path", "experiment_sha256", "experiment"}}
    old["strategy"] = H_STRATEGY
    write_config(path, old)
    loaded = load(str(path))
    assert asdict(replace(loaded, created_utc=None)) == asdict(LiveConfig(**old))
    assert loaded.model_path is loaded.model_sha256 is loaded.card_path is loaded.experiment_sha256 is None


def test_legacy_nonfittable_main_still_produces_signal_and_paper_fill(tmp_path, runner):
    path, cfg, _ = make_config(tmp_path)
    for key in ("model_path", "model_sha256", "card_path", "experiment_sha256", "experiment"):
        cfg.pop(key)
    cfg["strategy"] = H_STRATEGY
    write_config(path, cfg)
    args = paper_inputs(tmp_path, Path(cfg["data_root"]))
    assert runner.main(offline_args(path) + args) == 0
    live = Path(cfg["data_root"]) / "live"
    assert read_json(live / f"heartbeat-{MAGIC}.json")["last_decision"]["signal"] == 1
    assert read_json(live / "paper" / f"state-{MAGIC}.json")["positions"][0]["side"] == "buy"


@pytest.mark.parametrize("case", ["unknown_key", "missing_required", "bad_toml", "bad_context"])
def test_main_malformed_model_config_never_enters_guard(tmp_path, monkeypatch, runner, case):
    path, cfg, _ = make_config(tmp_path)
    if case == "unknown_key":
        cfg["lookbak_bars"] = 20
    elif case == "missing_required":
        cfg.pop("symbol")
    elif case == "bad_context":
        cfg["experiment"] = {**EXPERIMENT, "bars_meta": {"source": float("nan")}}
    write_config(path, cfg)
    if case == "bad_toml":
        with path.open("a", encoding="utf-8") as stream:
            stream.write("[broken\n")
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)


@pytest.mark.parametrize("context", [
    None, {}, [], {**EXPERIMENT, "sessions_sha": False},
    {**EXPERIMENT, "cost_version": ""}, {**EXPERIMENT, "evaluator_sha": 42},
    {**EXPERIMENT, "unknown": "value"}, {**EXPERIMENT, "bars_meta": {}},
    {**EXPERIMENT, "bars_meta": []},
    {**EXPERIMENT, "bars_meta": {"rows": float("nan")}},
])
def test_experiment_context_types_are_strict(tmp_path, context):
    _, cfg, _ = make_config(tmp_path)
    cfg["experiment"] = context
    with pytest.raises(ValueError):
        LiveConfig(**cfg)


@pytest.mark.parametrize("change", ["card", "model", "context"])
def test_changed_assembly_identity_is_observably_rejected(tmp_path, monkeypatch, runner, capsys, change):
    path, cfg, model = make_config(tmp_path)
    if change == "card":
        card = path.parent / cfg["card_path"]
        write(card, CARD.replace("synthetic fixture", "other synthetic fixture"))
    elif change == "model":
        update_model(path, cfg, frozen_model(strong=False))
    else:
        cfg["experiment"] = {**EXPERIMENT, "cost_version": "other-synthetic-cost"}
        write_config(path, cfg)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "experiment_sha256" in capsys.readouterr().out


def test_missing_code_closure_rejected_even_if_rehashed(tmp_path, monkeypatch, runner, capsys):
    path, cfg, model = make_config(tmp_path)
    monkeypatch.setattr("mt5quant.research.cards.strategy_files", lambda ref: [])
    update_model(path, cfg, model, rebind=True)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "闭包" in capsys.readouterr().out


def test_online_refusal_precedes_model_and_card_reads(tmp_path, monkeypatch, runner, capsys):
    path, cfg, _ = make_config(tmp_path)
    original = Path.read_bytes

    def no_artifact_read(self):
        if self.suffix in {".json", ".toml"} and "config" in self.parts:
            pytest.fail("online fittable startup must refuse before artifact reads")
        return original(self)

    monkeypatch.setattr("mt5quant.prob.artifact.load_model", lambda *a, **kw: pytest.fail("model read"))
    # No state files needed: any entry to the legacy guard is a failure here.
    monkeypatch.setattr(runner, "guarded_main", lambda *a, **kw: pytest.fail("guard reached"))
    monkeypatch.setattr(Path, "read_bytes", no_artifact_read)
    assert runner.main(["--config", str(path), "--once", "--paper"]) == 2
    assert "release" in capsys.readouterr().out
    assert not Path(cfg["data_root"]).exists()


@pytest.mark.parametrize("kind", ["time_stop_bars", "week_close_exit"])
def test_legacy_exit_rule_refusal_keeps_monitor_evidence(tmp_path, monkeypatch, runner, kind):
    from mt5quant.strategies import ExitRules
    from mt5quant.strategies.library.buy_hold import BuyHold

    class Unsupported(BuyHold):
        exit_rules = ExitRules(**{kind: 10 if kind == "time_stop_bars" else True})

    path, cfg, _ = make_config(tmp_path)
    for key in ("model_path", "model_sha256", "card_path", "experiment_sha256", "experiment"):
        cfg.pop(key)
    cfg["strategy"] = H_STRATEGY
    write_config(path, cfg)
    monkeypatch.setattr(runner, "load_strategy", lambda ref: Unsupported)
    assert runner.main(offline_args(path)) == 2
    live = Path(cfg["data_root"]) / "live"
    marker = read_json(live / f"exit-runner-{MAGIC}.json")
    assert kind.removesuffix("_bars") in marker["reason"]
    assert not (live / f"runner-{MAGIC}.lock").exists()
    assert not (live / "paper").exists()


def test_legacy_bad_toml_keeps_guarded_startup_evidence(tmp_path, runner):
    path = write(tmp_path / "legacy.toml", 'strategy = "' + H_STRATEGY + '"\n[broken\n')
    data = tmp_path / "legacy-data"
    assert runner.main(["--config", str(path), "--once", "--dry-run", "--offline",
                        "--data-dir", str(data)]) == 2
    marker = read_json(data / "live/exit-runner.json")
    assert "TOML" in marker["reason"]
    assert marker["rc"] == 2


def table_estimate(model, tier):
    table = model["prob_table"]
    if tier == "base_rates":
        return table["base_rates"]["A3"]
    if tier == "cells":
        table["cells"] = [{**table["parents"][0],
                           "features": {"trend_sma200": "above", "atr_pct_2000": "high"}}]
    return table[tier][0]


def write_rehashed_table_model(path, cfg, model):
    # Nonfinite JSON numbers are deliberately malformed input: the frozen
    # loader accepts json.loads' constants, although save_model disallows them.
    # Recompute BOTH identities so no stale hash can mask semantic rejection.
    payload = json.dumps(model, sort_keys=True, separators=(",", ":"), allow_nan=True).encode()
    model_path = path.parent / "models" / "fix1-malformed.json"
    model_path.write_bytes(payload)
    cfg["model_path"] = "models/" + model_path.name
    cfg["model_sha256"] = hashlib.sha256(payload).hexdigest()
    cfg["experiment_sha256"] = fingerprint(model, (path.parent / cfg["card_path"]).read_bytes(), cfg)
    write_config(path, cfg)


@pytest.mark.parametrize("tier", ["base_rates", "parents", "cells"])
@pytest.mark.parametrize("field,value", [
    ("n", 0), ("n", True), ("n", 1.5), ("n", "1000"),
    ("p_win", 2), ("p_loss", -0.1), ("p_time", 0.2),
    ("p_win", False), ("r_win", "1.9"), ("r_loss", float("nan")),
    ("r_time", float("inf")), ("se_win", -10), ("se_loss", -1),
    ("se_win", float("inf")),
])
def test_fix1_rehashed_probability_estimates_reject_before_runtime(
        tmp_path, monkeypatch, runner, capsys, tier, field, value):
    path, cfg, model = make_config(tmp_path, strong=False)
    table_estimate(model, tier)[field] = value
    write_rehashed_table_model(path, cfg, model)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    out = capsys.readouterr().out
    assert f"prob_table.{tier}" in out
    assert "experiment_sha256" not in out and "哈希与预期不符" not in out


@pytest.mark.parametrize("case", [
    "base_type", "parents_type", "cells_type", "base_row_type", "parent_row_type", "cell_row_type",
    "base_missing_estimate", "parent_missing_estimate", "cell_missing_estimate",
    "parent_missing_key", "cell_missing_key", "parent_extra_key", "cell_extra_key",
    "base_action", "parent_action", "cell_action", "parent_situation", "cell_situation",
    "missing_base", "missing_parent", "duplicate_parent", "duplicate_cell",
    "cell_features_type", "cell_feature_missing", "cell_feature_extra", "cell_feature_value",
    "schema_bool", "prior_float", "min_cell_float",
])
def test_fix1_rehashed_table_structure_and_scope_reject_before_runtime(
        tmp_path, monkeypatch, runner, capsys, case):
    path, cfg, model = make_config(tmp_path, strong=False)
    table = model["prob_table"]
    cell = table_estimate(model, "cells")
    base, parent = table["base_rates"]["A3"], table["parents"][0]
    if case == "base_type":
        table["base_rates"] = []
    elif case == "parents_type":
        table["parents"] = {}
    elif case == "cells_type":
        table["cells"] = {}
    elif case == "base_row_type":
        table["base_rates"]["A3"] = []
    elif case == "parent_row_type":
        table["parents"] = [[]]
    elif case == "cell_row_type":
        table["cells"] = [[]]
    elif case.endswith("missing_estimate"):
        {"base": base, "parent": parent, "cell": cell}[case.split("_")[0]].pop("se_loss")
    elif case.endswith("missing_key"):
        (parent if case.startswith("parent") else cell).pop("action")
    elif case.endswith("extra_key"):
        (parent if case.startswith("parent") else cell)["extra"] = 1
    elif case == "base_action":
        table["base_rates"]["A9"] = table["base_rates"].pop("A3")
    elif case.endswith("action"):
        (parent if case.startswith("parent") else cell)["action"] = "A9"
    elif case.endswith("situation"):
        (parent if case.startswith("parent") else cell)["situation"] = "S2"
    elif case == "missing_base":
        table["base_rates"] = {}
    elif case == "missing_parent":
        table["parents"] = []
    elif case == "duplicate_parent":
        table["parents"].append(dict(parent))
    elif case == "duplicate_cell":
        table["cells"].append(dict(cell))
    elif case == "cell_features_type":
        cell["features"] = []
    elif case == "cell_feature_missing":
        cell["features"].pop("trend_sma200")
    elif case == "cell_feature_extra":
        cell["features"]["unexpected"] = "above"
    elif case == "cell_feature_value":
        cell["features"]["trend_sma200"] = "unknown"
    elif case == "schema_bool":
        table["schema_version"] = True
    elif case == "prior_float":
        table["prior_strength"] = 100.0
    elif case == "min_cell_float":
        table["min_cell"] = 100.0
    write_rehashed_table_model(path, cfg, model)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "prob_table" in capsys.readouterr().out


@pytest.mark.parametrize("case", ["lookback_type", "unknown_key", "missing_required"])
def test_fix1_missing_model_with_invalid_legacy_field_never_enters_guard(
        tmp_path, monkeypatch, runner, capsys, case):
    path, cfg, _ = make_config(tmp_path)
    for key in ("model_path", "model_sha256", "card_path", "experiment_sha256", "experiment"):
        cfg.pop(key)
    if case == "lookback_type":
        cfg["lookback_bars"] = "2100"
    elif case == "unknown_key":
        cfg["lookbak_bars"] = 2100
    else:
        cfg.pop("symbol")
    write_config(path, cfg)
    # Deliberately omit --data-dir: an erroneous guard would target cwd/data/live.
    monkeypatch.chdir(tmp_path)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "配置预检失败" in capsys.readouterr().out


def test_fix1_legacy_field_error_keeps_guarded_evidence(tmp_path, monkeypatch, runner):
    path = write(tmp_path / "legacy.toml", f'''symbol = "XAUUSD"
timeframe = "H1"
strategy = "{H_STRATEGY}"
magic = 780001
lookback_bars = "2100"
volume_lots = 0.01
''')
    monkeypatch.chdir(tmp_path)
    assert runner.main(offline_args(path)) == 2
    marker = read_json(tmp_path / "data/live/exit-runner.json")
    assert marker["rc"] == 2 and "lookback_bars" in marker["reason"]


def test_fix2_fittable_volume_overflow_without_model_rejects_before_guard(
        tmp_path, monkeypatch, runner, capsys):
    path = tmp_path / "config" / "live.toml"
    cfg = dict(symbol="XAUUSD", timeframe="H1", strategy=STRATEGY,
               magic=MAGIC, lookback_bars=2100, volume_lots=10 ** 400)
    write_config(path, cfg)
    # Both data_root and --data-dir are absent; a mistaken guard would write
    # cwd/data/live. All sentinel state and filesystem comparisons stay in tmp.
    monkeypatch.chdir(tmp_path)
    assert_rejected_without_effects(
        runner, path, {**cfg, "data_root": str(tmp_path / "data")}, monkeypatch)
    assert "配置预检失败" in capsys.readouterr().out


def test_fix2_nonfittable_volume_overflow_keeps_guarded_evidence(
        tmp_path, monkeypatch, runner, caplog):
    path = tmp_path / "legacy.toml"
    write_config(path, dict(symbol="XAUUSD", timeframe="H1", strategy=H_STRATEGY,
                           magic=MAGIC, lookback_bars=2100, volume_lots=10 ** 400))
    monkeypatch.chdir(tmp_path)
    assert runner.main(offline_args(path)) == 2
    marker = read_json(tmp_path / "data/live/exit-runner.json")
    assert marker["rc"] == 2
    assert "int too large to convert to float" in marker["reason"]
    assert "OverflowError" in caplog.text


# ===================================================================
# T237-5 第一段（分支 t237-5-v2-fingerprint）：P 线专用 v2 指纹（现在就能绿）
# + 依赖 scripts/live_runner.py::load_live_strategy 的 v2 接线的合成红测
# （strict xfail 钉住；第二段由主会话待机会 ID 统一后接线并转绿）。
# 依据：docs/reviews/2026-12-02-pline-parallel-codex-ruling.md（三项验收）、
# docs/reviews/2026-12-01-t237-open-questions-codex-ruling.md 第 10 项、
# docs/research/t237-p2-offline-engineering-spec-2026-12-01.md §7 T237-5 行。
# 本段不改 scripts/live_runner.py 与任何既有文件的既有行；行情/模型/卡全部
# 为隔离合成夹具；装载期禁止 fit。
# ===================================================================

from mt5quant.prob.artifact import _canonical_bytes
from mt5quant.prob.model_v2 import (
    build_model_v2,
    cost_pair,
    d40_row,
    d61_bound,
    per_cell_entry,
    save_model_v2,
)
from mt5quant.strategies import RequiredData
from mt5quant.strategies.library.prob.level_decision_v2 import (
    LevelDecisionV2,
    run_to_jsonable,
)
from mt5quant.strategies.library.prob.situations import Approach
from tests.p2v2_synthetic import (
    model_case1,
    synth_bars_p2_baseline,
    synthetic_marker,
)

#: 第二段（主会话接线）完成前钉住现状的统一 reason。
XFAIL_REASON = "T237-5 第二段：live_runner 接线待机会 ID 统一后由主会话完成"
#: v2 指纹用例绑定的真实入口模块（策略类定义模块 = level_decision_v2.py）。
V2_ENTRY_REF = ("mt5quant.strategies.library.prob.level_decision_v2:"
                "LevelDecisionV2")
V2_ENTRY_KEY = "src/mt5quant/strategies/library/prob/level_decision_v2.py"
#: 红测用的 V2 策略引用（类定义在本测试文件里，进程内可装载）。
V2_T78_REF = "tests.test_t78_model_loading:LevelDecisionV2T78"
V2_CARD_ID = "P978-v2"
V2_MAGIC = 780405
V2_NOW = datetime(2025, 1, 31, 2, 0, 7)   # 晚于夹具 fit_window.end（合成窗）
V2_COST_SOURCE = "synthetic-cost-v1 handwritten (T237-5 seg1 fixtures)"

V2_CARD = f'''id = "{V2_CARD_ID}"
version = 1
strategy = "{V2_T78_REF}"
symbols = ["XAUUSD"]
timeframe = "H1"
segment = "validation"
primary_statistic = "dsr_v0"
session = "synthetic only"
phenomenon = "synthetic fixture"
mechanism = "synthetic fixture"
should_fail_when = "synthetic fixture"
falsified_if = "synthetic fixture"
graveyard_checked = []
[rules]
entry = "synthetic"
exit = "synthetic"
stop = "synthetic"
[expected]
delta_p = "synthetic"
triggers_per_year = "synthetic"
[prob]
situations = ["S1"]
hypotheses = ["S1:A3:fade>base"]
expected_delta_p = 0.04
bracket = {{ sl_atr = 1.0, tp_atr = 2.0, horizon_bars = 24 }}
level_grid = {{ XAUUSD = 2.0 }}
approach = {{ lookback_bars = 12, min_distance_atr = 1.0, touch_atr = 0.25 }}
breakout_atr = 0.25
retest_window_bars = 4
features = ["trend_sma200", "atr_pct_2000"]
prior_strength = 100
min_cell = 100
lb_z = 1.0
entry_threshold_cost_mult = 2.0
'''


class LevelDecisionV2T78(LevelDecisionV2):
    """T78 v2 装载红测的 V2 决策侧子类——常量与 tests.p2v2_synthetic 的合成
    卡常量逐一对应（与 T237-4 验收夹具 LevelDecisionV2P2V2 同形，strategy_ref
    指向本测试文件）。不是新产品卡，不授予任何研究或产品资格。"""

    SL_ATR = 1.0
    TP_ATR = 2.0
    HORIZON_BARS = 24
    SITUATIONS = ("S1",)
    LEVEL_GRID = {"XAUUSD": 2.0}
    APPROACH = Approach(lookback_bars=12, min_distance_atr=1.0, touch_atr=0.25)
    BREAKOUT_ATR = 0.25
    RETEST_WINDOW_BARS = 4
    FEATURES = ("trend_sma200", "atr_pct_2000")
    PRIOR_STRENGTH = 100
    MIN_CELL = 100
    LB_Z = 1.0
    FEATURE_WARMUP_BARS = 2100
    SYMBOLS = ("XAUUSD",)
    TIMEFRAME = "H1"
    CARD_VERSION = V2_CARD_ID
    COST_MODEL_VERSION = "synthetic-cost-v1"
    CATALOG_VERSION = "actions-v1"
    TRADE_KEY_RULES = "tk-v1"
    ENTRY_KIND = "market_next_open"
    ENTRY_RULE_HASH_BY_ACTION = {
        "A1": "mkt-next-open-A1-v1", "A2": "mkt-next-open-A2-v1",
        "A3": "mkt-next-open-A3-v1", "A4": "mkt-next-open-A4-v1",
    }
    ENTRY_POLICY_HASH = "synthetic-policy-v1"
    SL_RULE = "sl=1.0*ATR(signal-bar)"
    TP_RULE = "tp=2.0*ATR(signal-bar)"
    EXPIRY_RULE = "flat-after-24-bars"
    CANCEL_RULE = "none-immediate"
    GAP_RULE = "next-open-fill"
    REENTRY_RULE = "after_signal_change"
    ALLOWED_HYPOTHESES = ("S1:A3",)
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1",
                                 lookback_bars=2100)


def v2_entry_text_sha():
    """入口模块 v2 文本哈希（stdlib 复算）。夹具自备，不 import 指纹模块——
    红档阶段 fingerprint_v2 尚不存在，xfail 用例不得因夹具导入失败而错位。"""
    spec = importlib.util.find_spec("tests.test_t78_model_loading")
    text = Path(spec.origin).read_text(encoding="utf-8")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def frozen_model_v2(*, strategy_ref=V2_T78_REF, warmup_bars=2100,
                    strategy_sha=None):
    """手写冻结 schema v2 模型（wald-v1 外层；构造即全量校验，全程无 fit）。
    prob_table 原样携带 T237-1 夹具（甲：S1:A3 格过门）。"""
    v1 = model_case1("jia")
    cell = v1["prob_table"]["cells"][0]
    est = {k: float(cell[k]) for k in ("p_win", "p_loss", "p_time", "se_win",
                                       "se_loss", "r_win", "r_loss", "r_time")}
    payload = synthetic_marker(synth_bars_p2_baseline(),
                               label="baseline")["payload_sha256"]
    return build_model_v2(
        card=V2_CARD_ID, strategy_ref=strategy_ref,
        strategy_sha=strategy_sha or v2_entry_text_sha(),
        symbols=list(v1["symbols"]), timeframe=v1["timeframe"],
        fit_window=dict(v1["fit_window"]), purge_bars=int(v1["purge_bars"]),
        data_sha256={v1["symbols"][0]: payload},
        cost_model_version="synthetic-cost-v1",
        bracket=dict(v1["bracket"]),
        catalog={"version": "actions-v1",
                 "tie_order": ["A1", "A2", "A3", "A4"],
                 "trade_key_rules": "tk-v1", "allowed": ["S1:A3"]},
        features={"names": ["trend_sma200", "atr_pct_2000"],
                  "warmup_bars": warmup_bars, "unavailable": "A0"},
        estimator={"name": "wald-v1", "lb_z": 1.0, "unit": "row",
                   "support": None,
                   "per_cell": [per_cell_entry(
                       situation="S1", action="A3",
                       features=dict(cell["features"]),
                       d40=d40_row(version="wald-v1", selected_layer="cell",
                                   n_rows=int(cell["n"]), cost_unit="R",
                                   cost_source=V2_COST_SOURCE, **est),
                       d61=d61_bound(cost_unit="R",
                                     cost_source=V2_COST_SOURCE))]},
        cost={"unit": "R", "weighting": "row",
              "per_pair": {"S1|A3": cost_pair(c=0.05, n=int(cell["n"]),
                                              source=V2_COST_SOURCE)}},
        support=None, prob_table=v1["prob_table"])


def v2_experiment_sha(model, card_bytes, cfg):
    """装配指纹占位值（暂用 v1 六维算法复算）。第二段接线时改为 v2 指纹绑定
    （见 docs/research/t237-5-seg1-fingerprint-2026-12-02.md 交接清单）。"""
    return experiment_fingerprint(
        strategy_ref=cfg["strategy"], card=V2_CARD_ID, model_dict=model,
        params={"strategy_params": cfg.get("params", {}),
                "card_sha256": hashlib.sha256(card_bytes).hexdigest()},
        features=["trend_sma200", "atr_pct_2000"],
        **cfg["experiment"])["sha256"]


def make_v2_config(tmp_path, *, model=None):
    """v2 冻结模型 + 卡 + 模型组配置（布局同 make_config；模型文件经
    save_model_v2 落在 models/<卡>/<sha>.json）。"""
    model = frozen_model_v2() if model is None else model
    card = write(tmp_path / "config" / f"{V2_CARD_ID}.toml", V2_CARD)
    model_path, sha = save_model_v2(model, card.parent / "models")
    cfg = dict(symbol="XAUUSD", timeframe="H1", strategy=V2_T78_REF,
               magic=V2_MAGIC, lookback_bars=2100, volume_lots=0.01,
               data_root=str(tmp_path / "data"),
               model_path="models/" + f"{V2_CARD_ID}/" + Path(model_path).name,
               model_sha256=sha, card_path=card.name,
               experiment=EXPERIMENT)
    cfg["experiment_sha256"] = v2_experiment_sha(model, card.read_bytes(), cfg)
    path = write_config_to(tmp_path, "live-v2.toml", cfg)
    return path, cfg, model


def write_config_to(tmp_path, name, cfg):
    path = tmp_path / "config" / name
    write_config(path, cfg)
    return path


def v2_paper_inputs(tmp_path, data_root, now=V2_NOW):
    """T237-4 用例 6(a) 同款合成输入：基准样例截至触发根 2114（bar 2113 收盘
    触发 S1:A3，甲格过门 → 入场卖单）；风控心跳与运行时钟同一时刻。"""
    bars = synth_bars_p2_baseline().iloc[:2114].reset_index(drop=True)
    save_bars(str(data_root), "XAUUSD", "H1", bars)
    write(data_root / "specs/latest.json", json.dumps({"XAUUSD": {
        "contract_size": 100.0, "volume_min": 0.01, "volume_step": 0.01,
        "volume_max": 100.0}}))
    risk = write(tmp_path / "risk-v2.toml", '''version = 1
symbols = ["XAUUSD"]
max_lots_per_order = 0.01
max_positions_per_symbol = 1
max_usd_exposure = 100000.0
max_orders_per_minute = 6
daily_loss_cap_usd = 500.0
''')
    sessions = write(tmp_path / "sessions-v2.toml", '''version = 1
[rollover]
local_time = "17:00"
tz = "America/New_York"
[forbidden]
pre_minutes = 0
post_minutes = 0
exempt_symbols = []
[costs]
spread_gate_multiplier = 3.0
missing_hour_policy = "forbid"
''')
    write_role_heartbeat(str(data_root / "live"), "risk", interval=10.0, now=now)
    return ["--risk-config", str(risk), "--sessions-config", str(sessions),
            "--no-spread-gate"]


# ---------------------------------------------------------------
# T237-5 第一段·绿测（针对 v2 指纹实现；fingerprint_v2 落点
# src/mt5quant/strategies/library/prob/，T237-4 同包、D45 研究角色可写）
# ---------------------------------------------------------------


def test_t237_5_seg1_v2_text_normalization_crlf_cr_to_lf(tmp_path):
    """裁决第 10 项：逐文件按 UTF-8 解码，CRLF 与单独 CR 统一为 LF，再取
    SHA-256——同一文本任意行尾同一哈希；非 UTF-8 文件拒绝。"""
    from mt5quant.strategies.library.prob.fingerprint_v2 import (
        normalized_text_sha256,
    )
    p = tmp_path / "module.py"
    p.write_bytes(b"a = 1\r\nb = 2\rc = 3\n")
    crlf = normalized_text_sha256(p)
    p.write_bytes(b"a = 1\nb = 2\nc = 3\n")
    assert normalized_text_sha256(p) == crlf
    p.write_bytes(b"a = 1\rb = 2\rc = 3\r")
    assert normalized_text_sha256(p) == crlf
    assert crlf == hashlib.sha256(b"a = 1\nb = 2\nc = 3\n").hexdigest()
    p.write_bytes(b"a = 1\nb = 2\nc = 3")          # 末行无换行 → 不同文本
    assert normalized_text_sha256(p) != crlf
    p.write_bytes(b"\xff\xfe=a")                    # 非 UTF-8 → 拒绝
    with pytest.raises(ValueError):
        normalized_text_sha256(p)


def test_t237_5_seg1_v2_fingerprint_two_roots_and_line_endings(tmp_path):
    """不同检出根和行尾（LF / CRLF / 混合）必须得到同一 v2 指纹；文件键为
    仓库相对 POSIX 路径（不含盘符/反斜杠/绝对路径）。"""
    from mt5quant.strategies.library.prob.fingerprint_v2 import (
        FILES_VERSION_V2,
        code_files_v2,
        experiment_fingerprint_v2,
        normalized_text_sha256,
    )
    files = code_files_v2(V2_ENTRY_REF)
    assert files and all(not Path(k).is_absolute() and "\\" not in k
                         for k in files)
    repo = Path(__file__).resolve().parents[1]
    root_a = tmp_path / "checkout-a"               # 原样字节（检出现在态）
    root_b = tmp_path / "checkout-b"               # 全文 CRLF 化的同一文本
    for rel in files:
        raw = (repo / rel).read_bytes()
        dst = root_a / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)
        lf = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        dst = root_b / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(lf.replace("\n", "\r\n").encode("utf-8"))
    map_a = {rel: normalized_text_sha256(root_a / rel) for rel in files}
    map_b = {rel: normalized_text_sha256(root_b / rel) for rel in files}
    assert map_a == map_b
    kw = dict(strategy_ref=V2_ENTRY_REF, card=V2_CARD_ID,
              model_dict={"schema_version": 2, "probe": True},
              bars_meta={"source": "handwritten synthetic fixture"},
              cost_version="synthetic-only", sessions_sha="synth-session-v1",
              params={"probe": 1},
              features=["trend_sma200", "atr_pct_2000"])
    fp_a = experiment_fingerprint_v2(**kw, code_files=map_a)
    fp_b = experiment_fingerprint_v2(**kw, code_files=map_b)
    assert fp_a == fp_b
    code = fp_a["components"]["code"]
    assert code["files_version"] == FILES_VERSION_V2
    assert code["entry_file"] == V2_ENTRY_KEY
    assert code["files"] == map_a


def test_t237_5_seg1_v2_fingerprint_dependency_drift(tmp_path):
    """指纹继续收齐传递依赖：仅依赖文件漂移 → 整体指纹变、入口 strategy_sha
    不变；入口漂移 → 整体与入口项都变。闭包映射对真实检出逐文件可复算。"""
    from mt5quant.strategies.library.prob.fingerprint_v2 import (
        code_files_v2,
        experiment_fingerprint_v2,
        normalized_text_sha256,
        strategy_entry_key,
    )
    files = code_files_v2(V2_ENTRY_REF)
    entry = strategy_entry_key(V2_ENTRY_REF)
    assert entry == V2_ENTRY_KEY
    assert len(files) > 1
    dep = "src/mt5quant/prob/model_v2.py"          # 传递依赖（T237-3 schema）
    assert dep in files
    repo = Path(__file__).resolve().parents[1]
    assert files[entry] == normalized_text_sha256(repo / entry)
    assert files[dep] == normalized_text_sha256(repo / dep)
    kw = dict(strategy_ref=V2_ENTRY_REF, card=V2_CARD_ID,
              model_dict={"schema_version": 2, "probe": True},
              bars_meta={"source": "synthetic"},
              cost_version="synthetic-only", sessions_sha="synth-session-v1",
              params={"probe": 1},
              features=["trend_sma200", "atr_pct_2000"])
    fp0 = experiment_fingerprint_v2(**kw, code_files=files)
    drifted = dict(files)
    drifted[dep] = hashlib.sha256(b"drifted dependency").hexdigest()
    fp1 = experiment_fingerprint_v2(**kw, code_files=drifted)
    assert fp1["sha256"] != fp0["sha256"]
    assert fp1["components"]["code"]["files"][entry] == files[entry]
    drifted_entry = dict(files)
    drifted_entry[entry] = hashlib.sha256(b"drifted entry").hexdigest()
    fp2 = experiment_fingerprint_v2(**kw, code_files=drifted_entry)
    assert fp2["sha256"] != fp0["sha256"]
    assert fp2["components"]["code"]["files"][entry] != files[entry]


def test_t237_5_seg1_v2_strategy_sha_three_way_cross_check():
    """三处核对：闭包中策略类定义模块那一项 == model.strategy_sha ==
    显式 __fit__.strategy_sha（复算）；任一不符或闭包缺失即拒绝。fit 的
    类缺省（_default_strategy_sha）与同一算法同源。"""
    from mt5quant.strategies.library.prob.fingerprint_v2 import (
        code_files_v2,
        strategy_entry_key,
        strategy_sha_v2,
        verify_strategy_sha_v2,
    )
    files = code_files_v2(V2_ENTRY_REF)
    entry = strategy_entry_key(V2_ENTRY_REF)
    entry_sha = files[entry]
    assert entry_sha == strategy_sha_v2(V2_ENTRY_REF)
    assert entry_sha == LevelDecisionV2()._default_strategy_sha()
    ok = {"schema_version": 2, "strategy_ref": V2_ENTRY_REF,
          "strategy_sha": entry_sha}
    res = verify_strategy_sha_v2(model=ok, strategy_ref=V2_ENTRY_REF)
    assert res["entry_file"] == entry and res["strategy_sha"] == entry_sha
    verify_strategy_sha_v2(model=ok, strategy_ref=V2_ENTRY_REF,
                           fit_params={"__fit__": {"strategy_sha": entry_sha}})
    with pytest.raises(ValueError, match="__fit__"):
        verify_strategy_sha_v2(model=ok, strategy_ref=V2_ENTRY_REF,
                               fit_params={"__fit__": {"strategy_sha": "0" * 64}})
    bad_sha = dict(ok, strategy_sha="a" * 64)
    with pytest.raises(ValueError, match="strategy_sha"):
        verify_strategy_sha_v2(model=bad_sha, strategy_ref=V2_ENTRY_REF)
    bad_ref = dict(ok, strategy_ref="other.module:Other")
    with pytest.raises(ValueError, match="strategy_ref"):
        verify_strategy_sha_v2(model=bad_ref, strategy_ref=V2_ENTRY_REF)
    with pytest.raises(ValueError, match="闭包"):
        verify_strategy_sha_v2(model=ok, strategy_ref=V2_ENTRY_REF,
                               code_files={})
    without_entry = {k: v for k, v in files.items() if k != entry}
    with pytest.raises(ValueError, match="闭包"):
        verify_strategy_sha_v2(model=ok, strategy_ref=V2_ENTRY_REF,
                               code_files=without_entry)


def test_t237_5_seg1_v1_six_dim_fingerprint_original_algorithm(tmp_path,
                                                               monkeypatch):
    """v1 六维指纹按原算法回归（不改 v1 算法）：闭包文件按原始字节 sha256、
    键为绝对 POSIX 路径、六维 components、sha256 = 规范化 JSON 的哈希、
    run_id = 前 16 位；行尾字节变化必须改变 v1 指纹；两个检出根（相同字节）
    的 v1 指纹不同——根无关性是 v2 推导才引入的修复。"""
    import mt5quant.research.cards as cards_mod
    root = tmp_path / "repo-a"
    root_b = tmp_path / "repo-b"
    texts = {"src/entry.py": "import dep\nVALUE = 1\n",
             "src/dep.py": "THING = 2\n"}
    for base in (root, root_b):
        for rel, text in texts.items():
            # newline=""：按字面字节落盘（Windows 默认会把 \n 翻译成 \r\n，
            # 会吞掉下面"仅行尾变化"这一步的差异）。
            dst = base / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(text, encoding="utf-8", newline="")
    paths = [root / "src/dep.py", root / "src/entry.py"]
    paths_b = [root_b / "src/dep.py", root_b / "src/entry.py"]
    monkeypatch.setattr(cards_mod, "strategy_files", lambda ref: list(paths))
    kw = dict(strategy_ref="synthetic.pkg:Cls", card="P978-v1",
              model_dict={"schema_version": 1, "probe": True},
              bars_meta={"source": "synthetic"}, cost_version="synthetic-only",
              sessions_sha="synth-session-v1", params={"probe": 1},
              features=["f2", "f1"])
    fp1 = experiment_fingerprint(**kw)
    canon = json.dumps(fp1["components"], sort_keys=True, ensure_ascii=False,
                       separators=(",", ":"), default=str)
    assert fp1["sha256"] == hashlib.sha256(canon.encode("utf-8")).hexdigest()
    assert fp1["run_id"] == fp1["sha256"][:16]
    comps = fp1["components"]
    assert set(comps) == {"code", "data", "params", "features", "cost",
                          "evaluator"}
    assert comps["features"] == ["f1", "f2"]        # 排序后（顺序无关）
    files_map = comps["code"]["files"]
    assert files_map == {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in paths}            # 绝对路径键 + 原始字节
    (root / "src/dep.py").write_bytes(b"THING = 2\r\n")   # 仅行尾字节变化
    fp2 = experiment_fingerprint(**kw)
    assert fp2["sha256"] != fp1["sha256"]           # v1 不做行尾规范化
    monkeypatch.setattr(cards_mod, "strategy_files",
                        lambda ref: list(paths_b))  # 相同字节的另一检出根
    fp_b = experiment_fingerprint(**kw)
    assert fp_b["sha256"] != fp1["sha256"]          # v1 键为绝对路径 → 根敏感


def test_t237_5_seg1_v2_online_fittable_refusal_precedes_artifact_reads(
        tmp_path, monkeypatch, runner, capsys):
    """在线 fittable 请求在读卡与模型前返回 2，拒绝路径不产生锁、心跳、意图
    或 paper 状态。该项今天已绿：main() 的 fittable 在线拒绝（D118 首版合入）
    与策略族无关、发生在任何工件读取之前，v2 配置同样被拒——作为 v2 装载
    的前置行为钉住，第二段接线不得回退它。"""
    path, cfg, _ = make_v2_config(tmp_path)
    original = Path.read_bytes

    def no_artifact_read(self):
        if self.suffix in {".json", ".toml"} and "config" in self.parts:
            pytest.fail("online fittable startup must refuse before artifact reads")
        return original(self)

    monkeypatch.setattr("mt5quant.prob.artifact.load_model",
                        lambda *a, **kw: pytest.fail("model read"))
    monkeypatch.setattr("mt5quant.prob.model_v2.load_model_v2",
                        lambda *a, **kw: pytest.fail("v2 model read"))
    monkeypatch.setattr(runner, "guarded_main",
                        lambda *a, **kw: pytest.fail("guard reached"))
    monkeypatch.setattr(Path, "read_bytes", no_artifact_read)
    assert runner.main(["--config", str(path), "--once", "--paper"]) == 2
    assert "release" in capsys.readouterr().out
    assert not Path(cfg["data_root"]).exists()


# ---------------------------------------------------------------
# T237-5 第二段·红测（strict xfail 钉住现状）：依赖
# scripts/live_runner.py::load_live_strategy 的 v2 分支——今天对所有 v2
# 配置一律"仅支持 LevelDecisionV1 策略族"拒绝，以下用例断言的都是 v2
# 分支落地后的行为，故逐一失败在接线未存在的点上（父档红测）。
# ---------------------------------------------------------------


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t237_5_seg2_v2_model_paper_offline_end_to_end(tmp_path, monkeypatch,
                                                       runner):
    """临时根 + 合成 bars + 冻结 wald-v1 外层 v2 模型走 --paper --dry-run
    --offline：装载成功、装载期禁 fit、触发根入场并落 paper 状态。"""
    monkeypatch.setattr(runner, "now_utc", lambda: V2_NOW)

    def forbidden(*a, **kw):
        pytest.fail("T78 离线测试不得 fit、不得连网关")

    monkeypatch.setattr(LevelDecisionV2T78, "fit", forbidden)
    monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file", forbidden)
    path, cfg, _ = make_v2_config(tmp_path)
    data = tmp_path / "paper-data"
    args = v2_paper_inputs(tmp_path, data)
    assert runner.main(offline_args(path) + ["--data-dir", str(data)] + args) == 0
    hb = read_json(data / "live" / f"heartbeat-{V2_MAGIC}.json")
    assert hb["last_error"] is None
    assert hb["last_decision"]["signal"] == -1      # 甲格在触发根 2113 入场
    book = read_json(data / "live/paper" / f"state-{V2_MAGIC}.json")
    assert book["positions"] and book["positions"][0]["side"] == "sell"
    assert not Path(cfg["data_root"]).exists()


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t237_5_seg2_with_model_v2_new_instance_and_fit_free(tmp_path,
                                                             monkeypatch,
                                                             runner):
    """装载经 with_model_v2 返回同类型新实例（不可变协议），SignalRunner 消费
    的正是该新实例；装载路径全程不触 fit。"""
    monkeypatch.setattr(runner, "now_utc", lambda: V2_NOW)

    def forbidden(*a, **kw):
        pytest.fail("T78 离线测试不得 fit、不得连网关")

    monkeypatch.setattr(LevelDecisionV2T78, "fit", forbidden)
    monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file", forbidden)
    path, cfg, _ = make_v2_config(tmp_path)
    attached = []
    original = LevelDecisionV2T78.with_model_v2

    def observe(self, model):
        result = original(self, model)
        assert result is not self and type(result) is type(self)
        attached.append(result)
        return result

    monkeypatch.setattr(LevelDecisionV2T78, "with_model_v2", observe)
    original_runner = runner.SignalRunner

    def consume(cfg, strategy, **kw):
        assert strategy is attached[-1]
        return original_runner(cfg, strategy, **kw)

    monkeypatch.setattr(runner, "SignalRunner", consume)
    data = tmp_path / "paper-data"
    args = v2_paper_inputs(tmp_path, data)
    assert runner.main(offline_args(path) + ["--data-dir", str(data)] + args) == 0
    assert len(attached) == 1


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t237_5_seg2_paper_records_byte_identical_with_research_replay(
        tmp_path, monkeypatch, runner):
    """同一输入下，paper 路径记录的信号与决策须与研究侧重放逐字节一致：
    last_decision.signal == 重放触发根信号；记录的 v2_run_sha256 == 重放
    运行记录（run_to_jsonable 规范 JSON）的 SHA-256。"""
    monkeypatch.setattr(runner, "now_utc", lambda: V2_NOW)
    path, cfg, model = make_v2_config(tmp_path)
    data = tmp_path / "paper-data"
    args = v2_paper_inputs(tmp_path, data)
    assert runner.main(offline_args(path) + ["--data-dir", str(data)] + args) == 0
    bars = synth_bars_p2_baseline().iloc[:2114].reset_index(drop=True)
    research = LevelDecisionV2T78().with_model_v2(model)
    run = research.generate_signals_v2(bars, {})
    payload = json.dumps(run_to_jsonable(run), sort_keys=True,
                         ensure_ascii=False, separators=(",", ":"))
    hb = read_json(data / "live" / f"heartbeat-{V2_MAGIC}.json")
    assert hb["last_decision"]["signal"] == int(run.signals.iloc[2113])
    assert hb["last_decision"]["v2_run_sha256"] == hashlib.sha256(
        payload.encode("utf-8")).hexdigest()


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t237_5_seg2_wrong_card_rejected(tmp_path, monkeypatch, runner, capsys):
    """错卡（卡与模型/策略绑定不符）拒载且无副作用。"""
    path, cfg, _ = make_v2_config(tmp_path)
    card = path.parent / cfg["card_path"]
    write(card, V2_CARD.replace('symbols = ["XAUUSD"]', 'symbols = ["EURUSD"]'))
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "card" in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t237_5_seg2_wrong_model_bytes_rejected(tmp_path, monkeypatch, runner,
                                                capsys):
    """错模型字节（声明 SHA-256 与文件不符）拒载且无副作用。"""
    path, cfg, _ = make_v2_config(tmp_path)
    cfg["model_sha256"] = "0" * 64
    write_config(path, cfg)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "哈希" in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t237_5_seg2_wrong_experiment_fingerprint_rejected(tmp_path,
                                                           monkeypatch,
                                                           runner, capsys):
    """错实验指纹（装配身份不符）拒载且无副作用。"""
    path, cfg, _ = make_v2_config(tmp_path)
    cfg["experiment_sha256"] = "a" * 64
    write_config(path, cfg)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "experiment_sha256" in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t237_5_seg2_missing_closure_rejected(tmp_path, monkeypatch, runner,
                                              capsys):
    """闭包缺失（策略代码闭包不可复算）拒载且无副作用——rehash 也不行。"""
    path, cfg, _ = make_v2_config(tmp_path)
    monkeypatch.setattr("mt5quant.research.cards.strategy_files",
                        lambda ref: [])
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "闭包" in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t237_5_seg2_cross_schema_rejected(tmp_path, monkeypatch, runner,
                                           capsys):
    """交叉 schema（v1 工件装到 V2 策略）拒载且不静默回退。"""
    path, cfg, _ = make_v2_config(tmp_path)
    legacy = frozen_model()                          # schema_version = 1
    model_path, sha = save_model(legacy, path.parent / "models")
    cfg["model_path"] = "models/" + Path(model_path).name
    cfg["model_sha256"] = sha
    cfg["experiment_sha256"] = v2_experiment_sha(legacy, V2_CARD.encode("utf-8"),
                                                 cfg)
    write_config(path, cfg)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "schema" in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t237_5_seg2_warmup_declaration_mismatch_rejected(tmp_path,
                                                          monkeypatch, runner,
                                                          capsys):
    """预热声明不符（模型 features.warmup_bars ≠ 卡/策略常量）拒载。"""
    model = frozen_model_v2(warmup_bars=1000)
    path, cfg, _ = make_v2_config(tmp_path, model=model)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "预热" in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t237_5_seg2_unsupported_v2a_estimator_rejected(tmp_path, monkeypatch,
                                                        runner, capsys):
    """未支持的 v2a 估计器（只实现 Wald 的策略入口显式拒绝把 v2a 装成可决策
    策略——12-01 裁决第 3 项）拒载。模型按 wald 构造后仅改 estimator.name，
    绕过 save_model_v2 的通用校验直接落规范字节。"""
    model = frozen_model_v2()
    model["estimator"]["name"] = "v2a"
    path, cfg, _ = make_v2_config(tmp_path)
    payload = _canonical_bytes(model)
    sha = hashlib.sha256(payload).hexdigest()
    model_file = path.parent / "models" / V2_CARD_ID / f"{sha}.json"
    model_file.parent.mkdir(parents=True, exist_ok=True)
    model_file.write_bytes(payload)
    cfg["model_path"] = "models/" + f"{V2_CARD_ID}/" + f"{sha}.json"
    cfg["model_sha256"] = sha
    cfg["experiment_sha256"] = v2_experiment_sha(model, V2_CARD.encode("utf-8"),
                                                 cfg)
    write_config(path, cfg)
    assert_rejected_without_effects(runner, path, cfg, monkeypatch)
    assert "v2a" in capsys.readouterr().out
