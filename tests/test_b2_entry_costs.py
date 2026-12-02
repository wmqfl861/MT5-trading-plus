"""T259-G3/⑧ + T260-②③④：B2 入口共用装配层（iterate.b2_entry）的钉测。

裁决：docs/reviews/2026-12-02-hline-check-codex-ruling.md「一、G3」
「二、⑧/②/③/④」与预筛倍数纠正（25 / 37.5 / 31.25）。
- G3：candidate check --b2-freeze 经 load_spread_model(bound=HOLDOUT_START)
  消费同一份模型 + 独立冻结记录（三摘要+水位+上界）；等界/越界/改水位/
  换快照均拒绝且不写预筛 JSON、不追加 candidate_checks。
- ⑧：全零点差拒装（有效桶口径）；声明小时零来回成本在算倍数前拒签。
- ②：共用有效模型与禁入规则（薄桶高于/低于有效最大都回退；全薄拒装；
  08 时资格门停在第 6 步语义）；③：B2 基准缺省 --spread-fraction 0；
  ④：三零断言 + 多头 Ask 入/空头 Ask 出实际纽约小时 + ×1.5 正式否决。
全部合成输入（pytest tmp_path）；候选用仓库真实 C910.toml 副本（只读）；
不读真实行情/锁箱/留出段/生产台账；不连终端；不联网。
"""
import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from mt5quant.research.iterate import synthetic as syn
from mt5quant.research.iterate.data import HOLDOUT_START
from mt5quant.research.iterate.spread_input import load_spread_model

REPO = Path(__file__).resolve().parents[1]
BOUND_MS = 1698105600000           # 2023-10-24T00:00:00Z（留出段首根）
PRICE = 2000.0

SYM = "XAUUSD"
BUY_HOLD = "mt5quant.strategies.library.buy_hold:BuyHold"


def _load_script(name: str, tag: str):
    spec = importlib.util.spec_from_file_location(f"{name[:-3]}_{tag}",
                                                  REPO / "scripts" / name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# ══════════════════════════════════════════════ 预筛夹具（G3/⑧/②/③④ 共用）

def _spread_cache_doc(payload: dict, watermarks: dict) -> dict:
    import hashlib
    from mt5quant.research.iterate.ledger import canonical_json
    return {"version": 2, "mode": "relative", "watermarks": watermarks,
            "model": payload,
            "model_sha256": hashlib.sha256(
                canonical_json(payload).encode("utf-8")).hexdigest()}


def _write_cache(root: Path, payload: dict, watermarks: dict) -> Path:
    p = root / "costs" / "spread_model.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(_spread_cache_doc(payload, watermarks),
                            ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def _prescreen_root(tmp_path, *, payload=None, watermarks=None,
                    last_msc: int | None = None) -> Path:
    """研究库样式数据根：XAUUSD H1 bars（2017→2023-10-23 恒价）+ specs（含
    swap 字段，通用路径需要）+ costs/spread_model.json（synth 载荷）。"""
    root = tmp_path / "store"
    times = pd.date_range("2017-01-02", "2023-10-23 23:00", freq="h")
    times = times[times.dayofweek < 5]
    df = pd.DataFrame({"time": times, "open": PRICE, "high": PRICE + 0.5,
                       "low": PRICE - 0.5, "close": PRICE, "tick_volume": 1,
                       "spread": 0, "real_volume": 0})
    d = root / "bars" / SYM / "H1"
    d.mkdir(parents=True)
    df.to_parquet(d / "data.parquet")
    (d / "meta.json").write_text(json.dumps(
        {"symbol": SYM, "timeframe": "H1", "rows": int(len(df)),
         "first_time": times[0].isoformat(),
         "last_closed_time": times[-1].isoformat()}), encoding="utf-8")
    (root / "specs").mkdir(parents=True, exist_ok=True)
    (root / "specs" / "latest.json").write_text(json.dumps(
        {SYM: {"contract_size": 100.0, "volume_min": 0.01, "volume_step": 0.01,
               "volume_max": 200.0, "swap_mode": 4, "swap_long": -5.0,
               "swap_short": -1.0, "swap_rollover3days": 3, "point": 0.01}}),
        encoding="utf-8")
    if payload is None:
        payload, watermarks = syn.synth_spread_payload()
    if last_msc is not None:
        watermarks = dict(watermarks)
        watermarks[SYM] = dict(watermarks[SYM], last_msc=last_msc)
    _write_cache(root, payload, watermarks)
    return root


def _c910_dir(tmp_path) -> Path:
    d = tmp_path / "candidates"
    d.mkdir(parents=True, exist_ok=True)
    (d / "C910.toml").write_bytes(
        (REPO / "research" / "candidates" / "C910.toml").read_bytes())
    return d


def _freeze_record_for(store: Path) -> dict:
    from mt5quant.research.iterate.spread_input import freeze_record
    _m, info = load_spread_model(str(store / "costs" / "spread_model.json"),
                                 SYM, bound=HOLDOUT_START)
    return freeze_record({SYM: info})


def _write_freeze_file(tmp_path, store: Path) -> Path:
    p = tmp_path / "freeze.json"
    p.write_text(json.dumps(_freeze_record_for(store), ensure_ascii=False,
                            indent=1), encoding="utf-8")
    return p


def _freeze_doc_digests(store: Path) -> dict:
    """直接从缓存文档复算三摘要（装载被拒时无法经 load_spread_model 取）。"""
    import hashlib
    from mt5quant.research.iterate.ledger import canonical_json
    raw = (store / "costs" / "spread_model.json").read_bytes()
    doc = json.loads(raw.decode("utf-8"))
    return {
        "spread_model_sha256": doc["model_sha256"],
        "spread_input_sha256": hashlib.sha256(canonical_json(
            {"model": doc["model"], "mode": doc["mode"],
             "watermarks": doc["watermarks"]}).encode("utf-8")).hexdigest(),
        "spread_file_sha256": hashlib.sha256(raw).hexdigest(),
        "watermark": dict(doc["watermarks"][SYM]),
    }


def _manual_freeze_record(store: Path) -> dict:
    d = _freeze_doc_digests(store)
    # bound 形态与 load_spread_model 的 info["bound"] 一致（naive ISO）：
    return {"kind": "b2-spread-freeze", "version": 1,
            "bound": pd.Timestamp(HOLDOUT_START).isoformat(),
            "symbols": {SYM: d}}


def _candidate_run_args(tmp_path, store: Path, *, extra=()) -> list:
    return ["candidate", "check", "C910",
            "--candidates-dir", str(tmp_path / "candidates"),
            "--data-root", str(store), "--ledger", str(tmp_path / "led.sqlite"),
            *extra]


def _ledger_rows(ledger: Path) -> int:
    from mt5quant.research.ledger import Ledger
    with Ledger(str(ledger)) as led:
        return len(led.candidate_checks("C910"))


def _per_symbol_costs(tmp_path, store: Path) -> dict:
    payload = json.loads(
        (tmp_path / "candidates" / "C910.precheck.json").read_text(
            encoding="utf-8"))
    return payload["checks"]["ex_ante_cost"]["per_symbol"][SYM]


# ══════════════════════════════════════════════ T259-G3：预筛上界门

class TestG3PrescreenBound:
    """candidate check --b2-freeze：同一份模型 + 独立冻结记录；拒绝零写入。"""

    def test_prescreen_b2_consumes_orchestrator_model_and_continues(
            self, tmp_path):
        """正例：合格快照 + 冻结记录 → 入口继续（waiting_data 照常签出）；
        版本串含冻结记录的模型+水位摘要、slip=0.0；分项只含完整点差。"""
        mod = _load_script("bt.py", "g3")
        store = _prescreen_root(tmp_path)
        _c910_dir(tmp_path)
        freeze = _write_freeze_file(tmp_path, store)
        rc = mod.main(_candidate_run_args(tmp_path, store,
                                          extra=["--b2-freeze", str(freeze)]))
        assert rc == 2, "C910 预筛应按声明与功效如实签出 waiting_data"
        payload = json.loads((tmp_path / "candidates" / "C910.precheck.json")
                             .read_text(encoding="utf-8"))
        assert payload["decision"] == "waiting_data"
        ver = payload["cost_model_version"]
        assert ver.startswith("spread-only(ask-leg full p90 by fill NY hour)")
        assert "slip=0.0" in ver and "swap=0" in ver and "commission=0" in ver
        rec = json.loads(freeze.read_text(encoding="utf-8"))
        assert rec["symbols"][SYM]["spread_input_sha256"][:16] in ver
        c = _per_symbol_costs(tmp_path, store)
        assert c["spread_entry_frac"] == pytest.approx(4.0e-5, abs=1e-9)
        assert c["spread_exit_frac"] == pytest.approx(4.0e-5, abs=1e-9)
        assert c["slippage_entry"] == 0.0 and c["slippage_exit"] == 0.0
        assert c["commission"] == 0.0 and c["overnight"] == 0.0
        assert c["round_trip_cost"] == pytest.approx(4.0e-5, abs=1e-9)
        assert c["multiple"] == pytest.approx(37.5)   # 0.0015 / 4e-5，三零基准
        assert _ledger_rows(tmp_path / "led.sqlite") == 1

    def test_prescreen_b2_multiple_25_on_max_valid_p90_hour(self, tmp_path):
        """裁决的倍数纠正：声明小时 = 有效最大 p90 小时（16，6e-5）→ 倍数
        25（不是日志 §70 的 12.5）；进/出点差与分项可直接复算。"""
        mod = _load_script("bt.py", "g3")
        store = _prescreen_root(tmp_path)
        d = tmp_path / "candidates"
        d.mkdir(parents=True)
        body = (REPO / "research" / "candidates" / "C910.toml").read_text(
            encoding="utf-8").replace("entry_hour_ny = 8",
                                      "entry_hour_ny = 16").replace(
            "exit_hour_ny = 8", "exit_hour_ny = 16")
        (d / "C910.toml").write_text(body, encoding="utf-8")
        freeze = _write_freeze_file(tmp_path, store)
        rc = mod.main(_candidate_run_args(tmp_path, store,
                                          extra=["--b2-freeze", str(freeze)]))
        assert rc == 2
        c = _per_symbol_costs(tmp_path, store)
        assert c["spread_entry_frac"] == pytest.approx(6.0e-5, abs=1e-9)
        assert c["round_trip_cost"] == pytest.approx(6.0e-5, abs=1e-9)
        assert c["multiple"] == pytest.approx(25.0)

    def _reject_case(self, tmp_path, store, freeze_path, match, capsys):
        """拒绝形态共用断言：退出码 1、不覆盖预筛 JSON、不追加台账行。"""
        mod = _load_script("bt.py", "g3")
        _c910_dir(tmp_path)
        pre = tmp_path / "candidates" / "C910.precheck.json"
        pre.write_text('{"sentinel": true}', encoding="utf-8")
        before = pre.read_bytes()
        rc = mod.main(_candidate_run_args(tmp_path, store,
                                          extra=["--b2-freeze", str(freeze_path)]))
        out = capsys.readouterr().out
        assert rc == 1
        assert match in out
        assert pre.read_bytes() == before            # 不覆盖预筛 JSON
        ledger = tmp_path / "led.sqlite"
        assert not ledger.exists() or _ledger_rows(ledger) == 0

    def test_prescreen_b2_rejects_equal_bound_watermark(self, tmp_path, capsys):
        """恰等上界（last_msc == 1698105600000）→ 拒绝，零写入。"""
        store = _prescreen_root(tmp_path, last_msc=BOUND_MS)
        (tmp_path / "freeze.json").write_text(json.dumps(
            _manual_freeze_record(store)), encoding="utf-8")
        self._reject_case(tmp_path, store, tmp_path / "freeze.json",
                          "不早于", capsys)

    def test_prescreen_b2_rejects_over_bound_watermark(self, tmp_path, capsys):
        """越界片水位（last_msc > 上界）→ 拒绝，零写入。"""
        store = _prescreen_root(tmp_path, last_msc=BOUND_MS + 86_400_000)
        (tmp_path / "freeze.json").write_text(json.dumps(
            _manual_freeze_record(store)), encoding="utf-8")
        self._reject_case(tmp_path, store, tmp_path / "freeze.json",
                          "不早于", capsys)

    def test_prescreen_b2_rejects_changed_watermark(self, tmp_path, capsys):
        """改水位（仍在界内、RS6 仍自洽）→ 与冻结记录不符 → 拒绝，零写入。"""
        store = _prescreen_root(tmp_path)
        freeze = _write_freeze_file(tmp_path, store)
        doc = json.loads((store / "costs" / "spread_model.json").read_text(
            encoding="utf-8"))
        doc["watermarks"][SYM]["last_msc"] -= 30 * 86_400_000
        (store / "costs" / "spread_model.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        self._reject_case(tmp_path, store, freeze, "不一致", capsys)

    def test_prescreen_b2_rejects_other_self_consistent_snapshot(
            self, tmp_path, capsys):
        """换成另一份自洽快照（封装合法、界内，但摘要不同）→ 拒绝。"""
        store = _prescreen_root(tmp_path)
        other = _prescreen_root(tmp_path / "other")
        doc = json.loads((other / "costs" / "spread_model.json").read_text(
            encoding="utf-8"))
        for h, st in doc["model"]["per_symbol"][SYM].items():
            if int(h) not in (3, 17):
                st["p90"] = round(st["p90"] * 1.5, 9)
        import hashlib
        from mt5quant.research.iterate.ledger import canonical_json
        doc["model_sha256"] = hashlib.sha256(
            canonical_json(doc["model"]).encode("utf-8")).hexdigest()
        (other / "costs" / "spread_model.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        freeze = _write_freeze_file(tmp_path, store)
        self._reject_case(tmp_path, other, freeze, "不一致", capsys)

    def test_prescreen_b2_rejects_watermark_model_mismatch(self, tmp_path):
        """水位-覆盖不自洽（RS6：rows 容不下样本和）→ 装载层拒绝。"""
        store = _prescreen_root(tmp_path)
        doc = json.loads((store / "costs" / "spread_model.json").read_text(
            encoding="utf-8"))
        doc["watermarks"][SYM]["rows"] = 100
        (store / "costs" / "spread_model.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        (tmp_path / "freeze.json").write_text(json.dumps(
            _manual_freeze_record(store)), encoding="utf-8")
        mod = _load_script("bt.py", "g3")
        _c910_dir(tmp_path)
        rc = mod.main(_candidate_run_args(
            tmp_path, store, extra=["--b2-freeze", str(tmp_path / "freeze.json")]))
        assert rc == 1


# ══════════════════════════════════════════════ T259-⑧：全零点差拒装

def _uniform_payload(*, valid_p90: float, thin_p90: float | None = None,
                     thin_days: int = 5, zero_hour: int | None = None,
                     thin_hour: int = 3, all_thin: bool = False) -> tuple[dict, dict]:
    """自定义合成载荷：valid_p90 为全部有效小时的 p90；thin_hour 给薄桶
    （thin_p90/覆盖 thin_days）；zero_hour 单独置零（零来回成本用例）。"""
    hours = {}
    _wm = syn.synth_spread_payload()[1]
    for h in range(24):
        if h == 17:
            continue                      # 与 synth 同款：17 缺桶
        p90 = valid_p90
        days = 210
        if all_thin:
            days = thin_days
        elif h == thin_hour and thin_p90 is not None:
            p90, days = thin_p90, thin_days
        if h == zero_hour:
            p90 = 0.0
        hours[str(h)] = {"median": round(p90 * 0.9, 12), "p90": round(p90, 12),
                         "p99": round(p90 * 1.35, 12), "n": days * 55,
                         "n_days": days}
    payload = {"mode": "relative", "sampling": "bar_open_m1",
               "bucket_tz": "America/New_York", "per_symbol": {SYM: hours},
               "overall_median": {SYM: round(valid_p90, 12)}}
    return payload, _wm


class TestT259AllZeroSpread:
    """⑧：按 XAUUSD 有效桶判断——无有效桶 / 有效桶 p90 全零 / 只有被剔除
    薄桶非零均拒装；声明小时零来回成本在算倍数前拒签；正例不设 bp 底价。"""

    def test_all_zero_valid_buckets_refused(self, tmp_path):
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        from mt5quant.research.iterate.spread_input import SpreadInputError
        store = _prescreen_root(tmp_path,
                                payload=_uniform_payload(valid_p90=0.0)[0],
                                watermarks=_uniform_payload(valid_p90=0.0)[1])
        with pytest.raises(SpreadInputError, match="零"):
            assemble_b2_costs(str(store), [SYM])

    def test_only_thin_buckets_nonzero_refused(self, tmp_path):
        """有效桶全零、只有被剔除薄桶非零 → 同判据拒装。"""
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        from mt5quant.research.iterate.spread_input import SpreadInputError
        payload, wm = _uniform_payload(valid_p90=0.0, thin_p90=6.0e-5)
        store = _prescreen_root(tmp_path, payload=payload, watermarks=wm)
        with pytest.raises(SpreadInputError, match="零"):
            assemble_b2_costs(str(store), [SYM])

    def test_any_positive_p90_passes_no_bp_floor(self, tmp_path):
        """正例：任何正 p90 都放行（不另设任意 bp 底价）。"""
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        payload, wm = _uniform_payload(valid_p90=1.0e-9)
        store = _prescreen_root(tmp_path, payload=payload, watermarks=wm)
        per = assemble_b2_costs(str(store), [SYM])
        assert per[SYM]["costs"].spread_p90(SYM, 8, price=1.0) \
            == pytest.approx(1.0e-9)

    def test_all_thin_refused(self, tmp_path):
        """全薄（每桶覆盖都 < 20 天）→ 拒装（effective_model）。"""
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        from mt5quant.research.iterate.spread_input import SpreadInputError
        payload, wm = _uniform_payload(valid_p90=4.0e-5, all_thin=True)
        store = _prescreen_root(tmp_path, payload=payload, watermarks=wm)
        with pytest.raises(SpreadInputError, match="有效小时"):
            assemble_b2_costs(str(store), [SYM])

    def test_prescreen_declared_zero_round_trip_refuses_before_multiple(
            self, tmp_path, capsys):
        """C910 08/08 基准声明小时的有效 p90 为零（其余小时非零）→ 零来回
        成本在算倍数之前报输入异常；零写入。"""
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs as _
        payload, wm = _uniform_payload(valid_p90=4.0e-5, zero_hour=8)
        store = _prescreen_root(tmp_path, payload=payload, watermarks=wm)
        freeze = _write_freeze_file(tmp_path, store)
        mod = _load_script("bt.py", "zero")
        _c910_dir(tmp_path)
        rc = mod.main(_candidate_run_args(tmp_path, store,
                                          extra=["--b2-freeze", str(freeze)]))
        assert rc == 1
        assert "来回成本为零" in capsys.readouterr().out
        assert not (tmp_path / "candidates" / "C910.precheck.json").exists()
        ledger = tmp_path / "led.sqlite"
        assert not ledger.exists() or _ledger_rows(ledger) == 0


# ══════════════════════════════════════════ T260-②：共用有效模型与禁入规则

class TestT260SharedEffectiveModel:
    """预筛 / B2 screen·gate 共用编排器有效模型与禁入规则；08 时资格门。"""

    def test_b2_costs_fall_back_when_thin_below_max(self, tmp_path):
        """薄桶自身 p90 低于有效最大值 → 平仓查询回退有效最大 p90。"""
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        store = _prescreen_root(tmp_path)
        per = assemble_b2_costs(str(store), [SYM])
        costs = per[SYM]["costs"]
        assert per[SYM]["info"]["thin_hours_ny"] == [3]
        assert costs.spread_p90(SYM, 3, price=PRICE) \
            == pytest.approx(6.0e-5 * PRICE)      # 回退，不是自身 4e-5
        assert costs.spread_p90(SYM, 17, price=PRICE) \
            == pytest.approx(6.0e-5 * PRICE)      # 缺桶同回退

    def test_b2_costs_fall_back_when_thin_above_max(self, tmp_path):
        """薄桶自身 p90 高于有效最大值 → 仍回退（不能按自身 p90 平仓）。
        _uniform_payload 的有效小时全为 4e-5（有效最大 = 4e-5）：薄桶 3 的
        查询必须回退 4e-5，不能按自身 8e-5。"""
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        payload, wm = _uniform_payload(valid_p90=4.0e-5, thin_p90=8.0e-5)
        store = _prescreen_root(tmp_path, payload=payload, watermarks=wm)
        per = assemble_b2_costs(str(store), [SYM])
        assert per[SYM]["costs"].spread_p90(SYM, 3, price=PRICE) \
            == pytest.approx(4.0e-5 * PRICE)      # 回退=有效最大 4e-5
        assert per[SYM]["costs"].spread_p90(SYM, 3, price=PRICE) \
            != pytest.approx(8.0e-5 * PRICE)      # 不是薄桶自身 p90

    def test_entry_policy_bans_missing_and_thin(self, tmp_path):
        """禁入规则共用：n_days < 20 与缺桶都在禁入集（装配级 + 策略级）。"""
        from mt5data.sessions import load_session_policy
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        rb = _load_script("run_backtest.py", "t260")
        store = _prescreen_root(tmp_path)
        per = assemble_b2_costs(str(store), [SYM])
        policy = load_session_policy(str(REPO / "config" / "sessions.toml"))
        merged = rb.entry_policy_for(per[SYM]["costs"], SYM, policy)
        banned = merged.forbidden_hours_ny.get(SYM, frozenset())
        assert 3 in banned and 17 in banned

    def test_prescreen_declared_thin_hour_stops_at_step6(self, tmp_path, capsys):
        """声明小时 3（薄桶）→ 资格门拒绝（停在第 6 步语义），不得用回退
        价格替它签出代表性；零写入。"""
        store = _prescreen_root(tmp_path)
        freeze = _write_freeze_file(tmp_path, store)
        d = tmp_path / "candidates"
        d.mkdir(parents=True)
        body = (REPO / "research" / "candidates" / "C910.toml").read_text(
            encoding="utf-8").replace("entry_hour_ny = 8",
                                      "entry_hour_ny = 3").replace(
            "exit_hour_ny = 8", "exit_hour_ny = 3")
        (d / "C910.toml").write_text(body, encoding="utf-8")
        mod = _load_script("bt.py", "thin")
        rc = mod.main(_candidate_run_args(tmp_path, store,
                                          extra=["--b2-freeze", str(freeze)]))
        assert rc == 1
        assert "第 6 步" in capsys.readouterr().out
        assert not (tmp_path / "candidates" / "C910.precheck.json").exists()
        ledger = tmp_path / "led.sqlite"
        assert not ledger.exists() or _ledger_rows(ledger) == 0

    def test_prescreen_declared_missing_hour_stops_at_step6(self, tmp_path,
                                                            capsys):
        """声明小时 17（缺桶）→ 同拒。"""
        store = _prescreen_root(tmp_path)
        freeze = _write_freeze_file(tmp_path, store)
        d = tmp_path / "candidates"
        d.mkdir(parents=True)
        body = (REPO / "research" / "candidates" / "C910.toml").read_text(
            encoding="utf-8").replace("entry_hour_ny = 8",
                                      "entry_hour_ny = 17").replace(
            "exit_hour_ny = 8", "exit_hour_ny = 17")
        (d / "C910.toml").write_text(body, encoding="utf-8")
        mod = _load_script("bt.py", "miss")
        rc = mod.main(_candidate_run_args(tmp_path, store,
                                          extra=["--b2-freeze", str(freeze)]))
        assert rc == 1
        assert "第 6 步" in capsys.readouterr().out
        assert not (tmp_path / "candidates" / "C910.precheck.json").exists()

    def test_engine_short_exit_at_thin_hour_uses_fallback(self, tmp_path):
        """引擎端到端：空头 Ask 出场落在薄桶小时 → 记完整回退 p90，不是
        薄桶自身 p90（多头 Ask 入在普通小时记该小时完整 p90）。"""
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        from mt5quant.research.iterate.evaluator import fixed_signals, make_spec, run
        from mt5quant.strategies.base import ExitRules
        payload, wm = _uniform_payload(valid_p90=4.0e-5, thin_p90=8.0e-5)
        store = _prescreen_root(tmp_path, payload=payload, watermarks=wm)
        per = assemble_b2_costs(str(store), [SYM])
        costs = per[SYM]["costs"]
        from mt5data.sessions import load_session_policy
        policy = load_session_policy(str(REPO / "config" / "sessions.toml"))
        rb = _load_script("run_backtest.py", "t260b")
        policy = rb.entry_policy_for(costs, SYM, policy)
        times = pd.date_range("2023-06-01 11:00", periods=21, freq="h")
        bars = pd.DataFrame({"time": times, "open": PRICE, "high": PRICE + 0.5,
                             "low": PRICE - 0.5, "close": PRICE,
                             "tick_volume": 1, "spread": 0, "real_volume": 0})
        sig = [1] * 3 + [-1] * 16 + [0] * 2
        spec = make_spec(None, symbol=SYM, timeframe="H1", contract_size=100.0,
                         volume_lots=0.01, initial_capital=10_000.0,
                         session_policy=policy)
        res = run(spec, bars, costs, strategy=fixed_signals(sig, ExitRules()))
        assert len(res.trades) == 2
        t0, t1 = res.trades.iloc[0], res.trades.iloc[1]

        def _ny(ts):
            return pd.Timestamp(ts).tz_localize("UTC") \
                .tz_convert("America/New_York").hour

        assert t0["side"] == "long" and _ny(t0["entry_time"]) == 8
        assert t0["spread_cost"] == pytest.approx(4.0e-5 * PRICE * 0.01 * 100.0)
        assert t1["side"] == "short" and _ny(t1["exit_time"]) == 3
        # 薄桶（自身 p90 8e-5）出场 → 回退有效最大 4e-5，不是 8e-5：
        assert t1["spread_cost"] == pytest.approx(4.0e-5 * PRICE * 0.01 * 100.0)
        assert t1["spread_cost"] != pytest.approx(8.0e-5 * PRICE * 0.01 * 100.0)


# ══════════════════════════════════════════ T260-③：B2 基准缺省 slip 0

class TestT260BaselineFraction:
    """B2 基准缺省 --spread-fraction 0；显式 0.1/0.2 不能签作基准；通用
    CLI 缺省 0.1 不变、不核上界。"""

    def test_fraction_resolution_helpers(self):
        from types import SimpleNamespace
        mod = _load_script("bt.py", "frac")
        assert mod._generic_spread_fraction(
            SimpleNamespace(spread_fraction=None)) == 0.1
        assert mod._generic_spread_fraction(
            SimpleNamespace(spread_fraction=0.2)) == 0.2
        assert mod._b2_baseline_fraction_or_reject(
            SimpleNamespace(spread_fraction=None), "gate") == 0.0
        assert mod._b2_baseline_fraction_or_reject(
            SimpleNamespace(spread_fraction=0.0), "gate") == 0.0
        assert mod._b2_baseline_fraction_or_reject(
            SimpleNamespace(spread_fraction=0.1), "gate") is None
        assert mod._b2_baseline_fraction_or_reject(
            SimpleNamespace(spread_fraction=0.2), "screen") is None

    def test_parser_defaults_and_flags(self):
        mod = _load_script("bt.py", "frac2")
        ap = mod.build_parser()
        a = ap.parse_args(["gate", "--card", "H008-v1", "--strategy",
                           BUY_HOLD, "--b2"])
        assert a.b2 is True and a.spread_fraction is None
        b = ap.parse_args(["screen", "--card", "H008-v1", "--strategy",
                           BUY_HOLD, "--spread-fraction", "0.1"])
        assert b.spread_fraction == 0.1 and b.b2 is False
        c = ap.parse_args(["candidate", "check", "C910",
                           "--b2-freeze", "freeze.json"])
        assert c.b2_freeze == "freeze.json" and c.spread_fraction is None
        d = ap.parse_args(["candidate", "check", "C910"])
        assert d.b2_freeze is None and d.spread_fraction is None

    def test_prescreen_b2_rejects_explicit_nonzero_fraction(
            self, tmp_path, capsys):
        """B2 预筛显式混入 0.1 / 0.2 → 拒绝签出，零写入。"""
        store = _prescreen_root(tmp_path)
        freeze = _write_freeze_file(tmp_path, store)
        mod = _load_script("bt.py", "frac3")
        _c910_dir(tmp_path)
        for bad in ("0.1", "0.2"):
            rc = mod.main(_candidate_run_args(
                tmp_path, store, extra=["--b2-freeze", str(freeze),
                                        "--spread-fraction", bad]))
            assert rc == 1
            assert "基准" in capsys.readouterr().out
            assert not (tmp_path / "candidates" / "C910.precheck.json").exists()
            ledger = tmp_path / "led.sqlite"
            assert not ledger.exists() or _ledger_rows(ledger) == 0

    def test_prescreen_b2_accepts_explicit_zero_fraction(self, tmp_path):
        """显式 0 与缺省同口径（都签出、slip=0.0）。"""
        store = _prescreen_root(tmp_path)
        freeze = _write_freeze_file(tmp_path, store)
        mod = _load_script("bt.py", "frac4")
        _c910_dir(tmp_path)
        rc = mod.main(_candidate_run_args(
            tmp_path, store, extra=["--b2-freeze", str(freeze),
                                    "--spread-fraction", "0"]))
        assert rc == 2
        payload = json.loads((tmp_path / "candidates" / "C910.precheck.json")
                             .read_text(encoding="utf-8"))
        assert "slip=0.0" in payload["cost_model_version"]

    def test_generic_prescreen_default_31_25_and_ignores_bound(
            self, tmp_path, capsys):
        """通用（无 --b2-freeze）：缺省 slip 0.1 → 31.25（每侧 0.1×p90），
        且不核 2023-10-24 上界（恰等上界的库照常签出——上界只限 B2）。"""
        store = _prescreen_root(tmp_path, last_msc=BOUND_MS)
        mod = _load_script("bt.py", "frac5")
        _c910_dir(tmp_path)
        rc = mod.main(_candidate_run_args(tmp_path, store))
        assert rc == 2
        assert "不早于" not in capsys.readouterr().out
        assert (tmp_path / "candidates" / "C910.precheck.json").exists()
        c = _per_symbol_costs(tmp_path, store)
        assert c["slippage_entry"] == pytest.approx(4.0e-6, abs=1e-12)
        assert c["slippage_exit"] == pytest.approx(4.0e-6, abs=1e-12)
        assert c["round_trip_cost"] == pytest.approx(4.8e-5, abs=1e-12)
        assert c["multiple"] == pytest.approx(31.25)   # 0.0015 / 4.8e-5


# ══════════════════════════════════════════ T260-④：三零断言与 ×1.5 否决

def _bars_from_opens(times, opens, *, wick=0.1) -> "pd.DataFrame":
    return pd.DataFrame({"time": times, "open": opens,
                         "high": [o + wick for o in opens],
                         "low": [o - wick for o in opens],
                         "close": opens, "tick_volume": 1, "spread": 0,
                         "real_volume": 0})


class TestT260ThreeZeroAndVeto:
    """三零断言（装配级 + gate 成交记录级）；多头 Ask 入 / 空头 Ask 出的
    实际纽约小时完整 p90；同卡同帧非零点差 ×1.5 改变成本并触发正式否决。"""

    def test_b2_assembly_three_zero(self, tmp_path):
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        store = _prescreen_root(tmp_path)
        per = assemble_b2_costs(str(store), [SYM])
        costs = per[SYM]["costs"]
        assert costs.commission_per_lot(SYM) == 0.0
        rule = costs.swap.rule(SYM)
        assert float(rule.long_per_day) == 0.0 and float(rule.short_per_day) == 0.0
        assert float(costs.slippage_model.spread_fraction) == 0.0
        assert float(costs.slippage_model.fixed_price) == 0.0
        assert not costs.slippage_model.event_hours
        ver = per[SYM]["version"]
        assert ver.startswith("spread-only(") and "slip=0.0" in ver

    def test_fill_records_helper_rejects_nonzero(self):
        from mt5quant.research.iterate.b2_entry import (
            assert_fill_records_three_zero)
        assert_fill_records_three_zero({"total_commission": 0.0,
                                        "total_slippage": 0.0,
                                        "total_swap": 0.0, "trade_count": 3})
        with pytest.raises(ValueError, match="三零"):
            assert_fill_records_three_zero({"total_commission": 1.5,
                                            "total_slippage": 0.0,
                                            "total_swap": 0.0})
        with pytest.raises(ValueError, match="三零"):
            assert_fill_records_three_zero({"total_commission": 0.0,
                                            "total_slippage": -0.5,
                                            "total_swap": 0.0})

    def test_engine_fills_actual_ny_hours_full_p90(self, tmp_path):
        """多头 Ask 入（纽约 8 时，4e-5）、空头 Ask 出（纽约 16 时，6e-5）：
        成交记录按**实际成交 bar 的纽约小时**记完整 p90；三零分项为零。"""
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        from mt5quant.research.iterate.evaluator import (
            fixed_signals, make_spec, run)
        from mt5quant.strategies.base import ExitRules
        store = _prescreen_root(tmp_path)
        per = assemble_b2_costs(str(store), [SYM])
        costs = per[SYM]["costs"]
        times = pd.date_range("2023-06-01 11:00", periods=12, freq="h")
        bars = _bars_from_opens(times, [PRICE] * 12, wick=0.5)
        sig = [1, 1, 1, -1, -1, -1, -1, -1, 0, 0, 0, 0]
        spec = make_spec(None, symbol=SYM, timeframe="H1",
                         contract_size=100.0, volume_lots=0.01,
                         initial_capital=10_000.0, session_policy=None)
        res = run(spec, bars, costs, strategy=fixed_signals(sig, ExitRules()))
        assert len(res.trades) == 2
        t0, t1 = res.trades.iloc[0], res.trades.iloc[1]

        def _ny(ts):
            return pd.Timestamp(ts).tz_localize("UTC") \
                .tz_convert("America/New_York").hour

        assert t0["side"] == "long" and _ny(t0["entry_time"]) == 8
        assert t0["spread_cost"] == pytest.approx(4.0e-5 * PRICE * 0.01 * 100.0)
        assert t1["side"] == "short" and _ny(t1["exit_time"]) == 16
        assert t1["spread_cost"] == pytest.approx(6.0e-5 * PRICE * 0.01 * 100.0)
        for t in (t0, t1):
            assert float(t["commission"]) == 0.0
            assert float(t["slippage_cost"]) == 0.0
            assert float(t["swap"]) == 0.0

    def test_x15_changes_cost_and_triggers_formal_veto(self, tmp_path):
        """同卡、同帧、非零点差：×1.5 精确放大成本；基准期望 > 0 而 ×1.5
        期望 < 0 时正式 V3 否决层 cost_scale_x15 判否（evaluate_v3 全链）。"""
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        from mt5quant.research.iterate.evaluator import fixed_signals
        from mt5quant.strategies.base import ExitRules
        from mt5quant.validation import gates as vg
        from mt5quant.validation.gates import evaluate_v3, v3_veto_cost_scale
        from mt5quant.validation.robustness import (
            BacktestSpec, ScaledCosts, run_engine)
        payload, wm = _uniform_payload(valid_p90=2.0e-4)
        store = _prescreen_root(tmp_path, payload=payload, watermarks=wm)
        per = assemble_b2_costs(str(store), [SYM])
        costs = per[SYM]["costs"]                 # 非零点差（2e-4）
        times = pd.date_range("2023-06-01 11:00", periods=12, freq="h")
        opens = [1000.0] * 4 + [1000.25] * 5 + [1000.0] * 3
        bars = _bars_from_opens(times, opens)
        sig = [1, 1, 1, -1, -1, -1, -1, -1, 0, 0, 0, 0]
        spec = BacktestSpec(
            strategy=fixed_signals(sig, ExitRules()), symbol=SYM,
            timeframe="H1", contract_size=100.0, volume_lots=0.01,
            initial_capital=10_000.0, session_policy=None)
        base = run_engine(spec, bars, costs, {})
        scaled_run = run_engine(spec, bars, ScaledCosts(costs, 1.5), {})
        base_exp = float(base.trades["net"].mean())
        scaled_exp = float(scaled_run.trades["net"].mean())
        assert base_exp > 0.0                     # 手算：每来回毛 0.25、点差 0.2
        assert scaled_exp < 0.0                   # ×1.5 后 0.25 − 0.3 < 0
        assert float(scaled_run.trades["spread_cost"].sum()) \
            == pytest.approx(1.5 * float(base.trades["spread_cost"].sum()))
        cfg = vg.load_gates(suite="v3")[0]      # 冻结的 config/gates.toml
        assert float(cfg.cost_scale_veto) == 1.5
        veto = v3_veto_cost_scale(spec, bars, costs, {}, cfg)
        assert veto["passed"] is False
        assert veto["expectancy_scaled"] == pytest.approx(scaled_exp)
        verdict = evaluate_v3(g0={"passed": True}, primary={"passed": True},
                              cost_scale=veto, delay={"passed": True},
                              buyhold={"passed": True})
        assert verdict["passed"] is False
        assert verdict["failed_vetoes"] == ["cost_scale_x15"]

    def test_b2_screen_end_to_end_spread_only(self, tmp_path, monkeypatch):
        """B2 screen 端到端：成本 = spread-only（slip=0.0）；显式 0.2 拒绝、
        零 runs。"""
        from tests.test_research_bt_script import patch_card_git, write_card
        mod = _load_script("bt.py", "e2e")
        store = _prescreen_root(tmp_path)
        cards_dir = write_card(tmp_path)
        patch_card_git(monkeypatch, mod)
        common = ["--card", "H099", "--cards-dir", str(cards_dir),
                  "--data-root", str(store),
                  "--ledger", str(tmp_path / "led.sqlite"),
                  "--strategy", BUY_HOLD, "--costs", "auto", "--b2",
                  "--volume-lots", "0.01", "--allow-unbounded-data",
                  "--allow-no-round"]
        rc = mod.main(["screen", *common])
        assert rc == 0
        from mt5quant.research.ledger import Ledger
        with Ledger(str(tmp_path / "led.sqlite")) as led:
            rows = led.conn.execute(
                "SELECT cost_model_version FROM runs").fetchall()
        assert rows and all(r["cost_model_version"].startswith("spread-only(")
                            and "slip=0.0" in r["cost_model_version"]
                            for r in rows)
        # 反例：--b2 显式 0.2 → 拒绝，零 runs
        mod2 = _load_script("bt.py", "e2e2")
        patch_card_git(monkeypatch, mod2)
        rc2 = mod2.main(["screen", *common, "--spread-fraction", "0.2"])
        assert rc2 == 1
        with Ledger(str(tmp_path / "led.sqlite")) as led:
            assert len(led.conn.execute(
                "SELECT run_id FROM runs").fetchall()) == len(rows)

    def test_b2_gate_end_to_end_three_zero(self, tmp_path, monkeypatch):
        """B2 gate 端到端：runs 列 = spread-only 成本串；有成交记录的
        metrics 三零（total_commission/slippage/swap == 0）。"""
        from tests.test_research_bt_script import patch_card_git, write_card
        mod = _load_script("bt.py", "e2e3")
        store = _prescreen_root(tmp_path)
        cards_dir = write_card(tmp_path)
        patch_card_git(monkeypatch, mod)
        rc = mod.main(["gate", "--card", "H099", "--cards-dir", str(cards_dir),
                       "--data-root", str(store),
                       "--ledger", str(tmp_path / "led.sqlite"),
                       "--strategy", BUY_HOLD, "--gates", "G0",
                       "--costs", "auto", "--b2", "--volume-lots", "0.01",
                       "--params", "{}", "--allow-unbounded-data",
                       "--allow-no-round"])
        assert rc in (0, 1)
        from mt5quant.research.ledger import Ledger
        with Ledger(str(tmp_path / "led.sqlite")) as led:
            row = led.conn.execute(
                "SELECT cost_model_version, metrics_json FROM runs"
                " WHERE json_extract(metrics_json,'$.ok')=1"
                " ORDER BY run_id DESC LIMIT 1").fetchone()
        assert row is not None
        assert row["cost_model_version"].startswith("spread-only(")
        assert "slip=0.0" in row["cost_model_version"]
        metrics = (json.loads(row["metrics_json"]) or {}).get("metrics") or {}
        assert int(metrics["trade_count"]) > 0
        assert float(metrics["total_commission"]) == 0.0
        assert float(metrics["total_slippage"]) == 0.0
        assert float(metrics["total_swap"]) == 0.0
        assert float(metrics["total_spread"]) > 0.0
  
