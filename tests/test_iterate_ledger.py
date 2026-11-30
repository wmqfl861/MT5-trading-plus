"""B2 迭代线：试次台账（JSONL，非正式台账）——写入、哈希链、预算、留出访问留痕。"""
import json

import pytest

from mt5quant.research.iterate.ledger import (
    LedgerTamperedError,
    TrialBudgetExceededError,
    TrialLedger,
    config_hash,
)


def _trial(i: int) -> dict:
    return {"kind": "trial", "trial_id": f"t{i}", "config": {"a": i},
            "metrics": {"sharpe": 0.1 * i, "yearly": {"2017": 0.01}}}


def test_append_builds_hash_chain_and_verify_passes(tmp_path):
    path = tmp_path / "trials.jsonl"
    led = TrialLedger(str(path), max_trials=10)
    led.append_observed_in_sample(who="tester", version={"commit": "abc"},
                                  symbol="XAUUSD", segment="dev", metrics=["sharpe"])
    led.append(_trial(1))
    led.append(_trial(2))
    rows = led.rows()
    assert [r["seq"] for r in rows] == [1, 2, 3]
    assert rows[0]["prev_hash"] == ""
    assert rows[1]["prev_hash"] == rows[0]["row_hash"]
    assert rows[2]["prev_hash"] == rows[1]["row_hash"]
    assert all(len(r["row_hash"]) == 64 for r in rows)
    assert led.verify() == 3
    assert path.read_text(encoding="utf-8").count("\n") == 3
    # 重新打开：读回同一份，再核对一遍
    again = TrialLedger(str(path), max_trials=10)
    assert again.count("trial") == 2 and again.count("observed_in_sample") == 1


def test_tampering_is_detected(tmp_path):
    path = tmp_path / "trials.jsonl"
    led = TrialLedger(str(path))
    led.append(_trial(1))
    led.append(_trial(2))
    lines = path.read_text(encoding="utf-8").splitlines()
    # 改写一行的内容
    bad = json.loads(lines[1])
    bad["metrics"]["sharpe"] = 99.0
    path.write_text(lines[0] + "\n" + json.dumps(bad) + "\n", encoding="utf-8")
    with pytest.raises(LedgerTamperedError):
        TrialLedger(str(path))
    # 删掉一行
    path.write_text(lines[1] + "\n", encoding="utf-8")
    with pytest.raises(LedgerTamperedError):
        TrialLedger(str(path)).verify()


def test_trial_budget_is_enforced_but_other_kinds_still_append(tmp_path):
    led = TrialLedger(str(tmp_path / "t.jsonl"), max_trials=2)
    led.append(_trial(1))
    assert led.remaining() == 1
    led.append(_trial(2))
    assert led.remaining() == 0
    with pytest.raises(TrialBudgetExceededError):
        led.append(_trial(3))
    # 预算用尽后：非 trial 的留痕仍可写（看过就算看过）
    led.append_observed_in_sample(who="t", version={}, symbol="XAUUSD",
                                  segment="dev", metrics=["x"])
    assert led.count("trial") == 2 and len(led.rows()) == 3


def test_record_validation(tmp_path):
    led = TrialLedger(str(tmp_path / "t.jsonl"))
    with pytest.raises(ValueError):
        led.append({"kind": "bogus"})
    with pytest.raises(ValueError):
        led.append({"kind": "trial", "seq": 5})          # seq 由台账赋值
    with pytest.raises(ValueError):
        led.append({"kind": "trial", "row_hash": "x"})
    with pytest.raises(ValueError):
        led.append_observed_in_sample(who="", version={}, symbol="XAUUSD",
                                      segment="dev", metrics=["x"])
    with pytest.raises(ValueError):
        TrialLedger(str(tmp_path / "u.jsonl"), max_trials=-1)
    with pytest.raises(FileNotFoundError):
        TrialLedger(str(tmp_path / "missing.jsonl"), create=False)


def test_config_hash_is_canonical():
    assert config_hash({"a": 1, "b": [1, 2]}) == config_hash({"b": [1, 2], "a": 1})
    assert config_hash({"a": 1}) != config_hash({"a": 2})
    assert len(config_hash({})) == 16


def test_ledger_never_stores_caller_paths(tmp_path):
    led = TrialLedger(str(tmp_path / "t.jsonl"))
    led.append(_trial(1))
    text = (tmp_path / "t.jsonl").read_text(encoding="utf-8")
    assert str(tmp_path) not in text and "C:" not in text
