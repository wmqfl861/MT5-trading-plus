"""D57 offline formal-window contract. Every CLI input is synthetic and immutable."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "demo_check.py"
SHA = "a" * 40
MAGICS = [902601, 902602]
SESSIONS_TEXT = '''version = 1
[rollover]
local_time = "17:00"
tz = "America/New_York"
[forbidden]
pre_minutes = 5
post_minutes = 60
exempt_symbols = []
[costs]
spread_gate_multiplier = 3.0
missing_hour_policy = "forbid"
min_days_per_hour = 20
'''


def checker():
    spec = importlib.util.spec_from_file_location("formal_checker", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def iso(t):
    return t.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def put(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def lines(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def get(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def ref(root, path):
    return {"path": path.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def snapshots(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def invoke(root, *flags):
    before = snapshots(root)
    args = [sys.executable, str(SCRIPT), "--data-dir", str(root / "data"),
            "--log-dir", str(root / "logs"), "--reports-dir", str(root / "reports"),
            "--sessions-config", str(root / "sessions.toml"), *flags]
    result = subprocess.run(args, cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1"},
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert snapshots(root) == before, "checker modified its evidence"
    return result


def formal(root):
    return invoke(root, "--accept", "--formal-window", str(root / "formal.json"))


def assert_result(result, code, detail=""):
    out = result.stdout + result.stderr
    assert result.returncode == code, out
    assert "historical_identity_verified=false" in out, out
    assert "a5_status=not_evaluated" in out, out
    assert "验收通过" not in out, out
    assert detail in out, out
    return out


def build_evidence(root, trading_count=12, magics=None):
    """A complete production-shaped retained history, never a real deployment.

    magics 缺省是双策略；给一个 magic 就是单策略（一个运行器、风控、对账）的入口材料
    （T227，U16 联验建议）。登记里每个角色的 log 就是下面实际写出的那个文件——正式
    读取器按已验哈希的登记链绑定角色日志（T227），路径对不上就读不到证据。"""
    magics = MAGICS if magics is None else list(magics)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    day = now.date() - timedelta(days=1)
    trading = []
    while len(trading) < trading_count:
        if day.weekday() < 5:
            trading.append(day)
        day -= timedelta(days=1)
    trading.reverse()
    start = datetime.combine(trading[0], datetime.min.time())
    live, logs, reports = root / "data/live", root / "logs", root / "reports/live"
    for p in (live, logs, reports, root / "retained"):
        p.mkdir(parents=True, exist_ok=True)
    (root / "sessions.toml").write_text(SESSIONS_TEXT, encoding="utf-8")
    deploy, data, logdir = "C:/synthetic/deployment", "C:/synthetic/data", "C:/synthetic/logs"
    entries, processes = [], []
    for i, (kind, magic, script) in enumerate(
            [("runner", m, "live_runner.py") for m in magics]
            + [("risk", None, "risk_process.py"), ("reconcile", None, "live_reconcile.py")]):
        argv = [deploy + "/.venv/Scripts/python.exe", "-u", deploy + "/scripts/" + script,
                "--data-dir", data, "--loop"]
        if kind == "runner":
            argv += ["--config", deploy + f"/configs/{magic}.toml", "--gateway-config",
                     deploy + "/gateway.json", "--risk-config", deploy + "/risk.toml",
                     "--sessions-config", deploy + "/sessions.toml", "--spread-model",
                     data + "/spread.json"]
        else:
            argv += ["--gw-config", deploy + "/gateway.json", "--interval",
                     "10.0" if kind == "risk" else "30.0"]
            if kind == "risk":
                argv += ["--config", deploy + "/risk.toml", "--sessions-config", deploy + "/sessions.toml"]
        name = str(magic) if magic else ("account" if kind == "risk" else "all")
        log = logdir + "/" + (f"runner-{magic}" if kind == "runner" else kind) + ".log"
        entries.append(dict(pid=100 + i, kind=kind, magic=magic, mode="Demo",
                            started_utc=iso(start - timedelta(seconds=5)), log=log, argv=argv,
                            deployment_sha=SHA, deployment_dir=deploy, data_dir=data,
                            gateway_config=deploy + "/gateway.json", account_hint="demo"))
        processes.append(dict(kind=kind, name=name, pid=100 + i, log=log, err_log=log + ".err",
                              started_utc=iso(start - timedelta(seconds=4)), command=" ".join(argv)))
    manifest = dict(schema_version=1, mode="Demo", magics=magics, account_hint="demo",
                    runs=[dict(started_utc=iso(start - timedelta(seconds=3)), log_dir=logdir,
                               kind="start", mode="Demo")])
    launcher = dict(started_utc=iso(start - timedelta(seconds=2)), mode="Demo", repo_root=deploy,
                    config_dir=deploy + "/configs", paper_state_dir=data + "/live/paper",
                    skipped_alive_runners=[], processes=processes)
    put(live / "run-manifest.json", manifest)
    put(live / "instances.json", dict(schema_version=1, instances=entries))
    put(root / "retained/manifest-0.json", manifest)
    put(root / "retained/launcher-0.json", launcher)
    put(root / "retained/instances-0.json", dict(schema_version=1, instances=entries))
    claim_processes = [dict(kind=e["kind"], magic=e["magic"], pid=e["pid"]) for e in entries]
    source = (f"Synthetic deployment {SHA} completed {iso(start)}\r\n" +
              "\r\n".join(f"{e['kind']} magic={e['magic']} pid={e['pid']}" for e in entries) + "\r\n")
    (root / "retained/deployment.txt").write_bytes(source.encode("utf-8"))
    binding = dict(run_index=0, manifest_snapshot=ref(root, root / "retained/manifest-0.json"),
                   launcher_snapshot=ref(root, root / "retained/launcher-0.json"),
                   instances_snapshot=ref(root, root / "retained/instances-0.json"))
    binding["deployment_claim"] = dict(source=ref(root, root / "retained/deployment.txt"),
        source_lines=[1, 1 + len(entries)],   # 标题行 + 每个角色一行
        excerpt_sha256=hashlib.sha256(source.encode()).hexdigest(),
        completed_utc=iso(start), processes=claim_processes)
    dates = [start.date() + timedelta(days=i) for i in range((now.date() - start.date()).days + 1)]
    calendar_source = "".join(f"{d} {'weekday' if d.weekday() < 5 else 'weekend'}\n" for d in dates)
    (root / "retained/calendar.txt").write_text(calendar_source, encoding="utf-8")
    calendar = dict(schema_version=1, timezone="UTC", market="XAUUSD",
                    source=ref(root, root / "retained/calendar.txt"),
                    days=[dict(date=str(d), trading=d.weekday() < 5,
                               reason="weekday" if d.weekday() < 5 else "weekend",
                               source_lines=[i + 1, i + 1]) for i, d in enumerate(dates)])
    put(root / "calendar.json", calendar)
    descriptor = dict(schema_version=1, mode="Demo", deployment_sha=SHA, magics=magics,
                      anchor=binding, run_bindings=[], restart_bindings=[],
                      calendar=ref(root, root / "calendar.json"))
    put(root / "formal.json", descriptor)
    for magic in magics:
        put(live / f"state-{magic}.json", dict(magic=magic, known_positions={},
            pending_external_exits={}, updated_at_utc=iso(start)))
        put(live / f"expected-{magic}.json", dict(magic=magic, symbol="XAUUSD", side="buy",
            volume=0.0, status="confirmed", cause="synthetic", ts=iso(start)))
        put(live / f"pause-{magic}.json", dict(magic=magic, paused=False, reason=None,
            ts=iso(start + timedelta(hours=6)), diffs=[]))
    bar = iso(start + timedelta(hours=10))
    deal = dict(ts=iso(start + timedelta(hours=10, seconds=6)), magic=magics[0], ticket=1,
                event="fill_open", price=4000.4, side="buy", volume=.01, reason=None, decision_bar=bar)
    deals = [deal] + [dict(ts=iso(start + timedelta(hours=11 + i)), magic=magics[0],
        ticket=i + 1, event="external_exit", price=4001., side="sell", volume=.01,
        reason=reason, decision_bar=None) for i, reason in enumerate(["SL", "TP"])]
    lines(live / f"deals-{magics[0]}.jsonl", deals)
    lines(live / f"orders-{magics[0]}.jsonl", [dict(ts=deal["ts"], magic=magics[0], kind="open",
        symbol="XAUUSD", side="buy", lots=.01, decision_id="XAUUSD|M15|" + bar)])
    (live / "alerts.log").write_text("\n".join([
        f"{iso(start + timedelta(hours=1))}\tRISK_HALT\tkill_switch",
        f"{iso(start + timedelta(hours=2))}\tHEARTBEAT_TIMEOUT\theartbeat-{magics[0]}.json",
        f"{iso(start + timedelta(hours=3))}\tRECONCILE_MISMATCH\t已暂停 magic [{magics[0]}]",
        f"{iso(start + timedelta(hours=4))}\tRISK_REJECT\tmagic {magics[0]} forbidden_session",
    ]) + "\n", encoding="utf-8")
    for magic in magics:
        text = f"mt5live 启动：XAUUSD M15 magic={magic} strategy=synthetic [LIVE]\n"
        text += f"[{start + timedelta(hours=2, seconds=30):%Y-%m-%dT%H:%M:%S}] 收到中断，退出\n"
        text += f"[{start + timedelta(hours=2, minutes=1):%Y-%m-%dT%H:%M:%S}] mt5live 启动：XAUUSD M15 magic={magic}\n"
        text += f"[{start + timedelta(hours=5):%Y-%m-%dT%H:%M:%S}] gateway_reconnected\n"
        if magic == magics[0]:
            text += f"[{start + timedelta(hours=10, seconds=5):%Y-%m-%dT%H:%M:%S}] 决策 XAUUSD|M15|{bar}：signal=1 bid=4000.1 ask=4000.3\n"
        text += "".join(f"[{d}T00:00:00] 运行器存活\n" for d in dates)
        (logs / f"runner-{magic}.log").write_text(text, encoding="utf-8")
    risk = []
    for d in dates:
        for h in range(24):
            t = datetime.combine(d, datetime.min.time()) + timedelta(hours=h)
            if t <= now:
                risk.append(f"· {t:%Y-%m-%d %H:%M:%S} UTC [live] 心跳=ok halt=否 flatten=—")
    (logs / "risk.log").write_text("\n".join(risk) + "\n", encoding="utf-8")
    (logs / "reconcile.log").write_text("".join(
        f"· {d} 00:00:00 UTC 对账一致（0 个持仓）\n" for d in dates), encoding="utf-8")
    for d in trading:
        (reports / f"daily-{d}.md").write_text(f"# {d}\n| XAUUSD | 10 | 3 | 0.2 | 0.3 | 正常 |\n", encoding="utf-8")
    for i in range(2):
        t = start + timedelta(hours=14 + i)
        cid = f"synthetic-{i}"
        put(live / f"drill-archive/{cid}/flatten.json", dict(command="flatten_all", id=cid, reason="test", ts=iso(t)))
        for magic in magics:
            put(live / f"drill-archive/{cid}/flatten.ack-{magic}", dict(id=cid, magic=magic, closed=0, ts=iso(t + timedelta(seconds=1))))
    return SimpleNamespace(root=root, live=live, logs=logs, reports=reports, now=now, start=start,
                           trading=trading, descriptor=descriptor, magics=magics)


def save_descriptor(f):
    put(f.root / "formal.json", f.descriptor)


def refresh(f, ref_doc):
    ref_doc.update(ref(f.root, f.root / ref_doc["path"]))


def append_run(f, sha=SHA):
    manifest = get(f.live / "run-manifest.json")
    idx = len(manifest["runs"])
    when = f.start + timedelta(days=idx, hours=1)
    manifest["runs"].append(dict(started_utc=iso(when), mode="Demo", kind="start", log_dir="C:/synthetic/logs"))
    registry = get(f.live / "instances.json")
    launcher = get(f.root / "retained/launcher-0.json")
    launcher["started_utc"] = iso(when + timedelta(seconds=1))
    for e, p in zip(registry["instances"], launcher["processes"]):
        e.update(pid=e["pid"] + 10, started_utc=iso(when - timedelta(seconds=1)), deployment_sha=sha)
        p.update(pid=e["pid"], started_utc=iso(when))
    for key, doc in (("manifest", manifest), ("instances", registry), ("launcher", launcher)):
        put(f.root / f"retained/{key}-{idx}.json", doc)
    put(f.live / "run-manifest.json", manifest)
    put(f.live / "instances.json", registry)
    f.descriptor["run_bindings"].append(dict(run_index=idx, **{
        key + "_snapshot": ref(f.root, f.root / f"retained/{key}-{idx}.json")
        for key in ("manifest", "instances", "launcher")}))
    save_descriptor(f)


def append_restart(f, sha=SHA, component=None, when=None):
    component = str(MAGICS[0]) if component is None else component
    journal = f.live / "ops-restarts.jsonl"
    rows = [json.loads(x) for x in journal.read_text().splitlines()] if journal.exists() else []
    n = len(rows) + 1
    before = get(f.live / "instances.json")
    after = copy.deepcopy(before)
    e = next(e for e in after["instances"] if (str(e["magic"]) if e["kind"] == "runner" else e["kind"]) == component)
    old = e["pid"]
    # T210：重启时刻可指定（默认固定在窗口第 1 天，保持既有测试不变）
    when = f.start + timedelta(hours=7 + n) if when is None else when
    e.update(pid=old + 20, started_utc=iso(when + timedelta(seconds=3)), deployment_sha=sha)
    # supervisor omits launcher-only fields and records observation before launch.
    e.pop("gateway_config", None)
    e.pop("account_hint", None)
    for label, doc in (("before", before), ("after", after)):
        put(f.root / f"retained/restart-{n}-{label}.json", doc)
    rows.append(dict(utc=iso(when), component=component, reason_code="process_missing", old_pid=old,
                     new_pid=e["pid"], deployment_sha=sha))
    lines(journal, rows)
    put(f.live / "instances.json", after)
    f.descriptor["restart_bindings"].append(dict(line_number=n, **{
        label + "_instances": ref(f.root, f.root / f"retained/restart-{n}-{label}.json") for label in ("before", "after")}))
    save_descriptor(f)


def test_formal_complete_is_mechanical_only(tmp_path):
    build_evidence(tmp_path)
    assert_result(formal(tmp_path), 3, "mechanical_checks_passed=true")


def test_bare_accept_rejects_before_default_reads(tmp_path):
    # Running in a synthetic cwd also makes a regression harmless.
    result = subprocess.run([sys.executable, str(SCRIPT), "--accept"], cwd=tmp_path,
                            capture_output=True, text=True, encoding="utf-8")
    assert_result(result, 2, "formal-window")
    assert "会话配置" not in result.stderr
    assert "先启动" not in result.stdout


def test_invalid_descriptor_precedes_any_data_read(tmp_path):
    (tmp_path / "formal.json").write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
    assert_result(formal(tmp_path), 2, "descriptor")


def test_formal_requires_explicit_paths_and_accept(tmp_path):
    build_evidence(tmp_path)
    for flags in (["--accept"], ["--summary"]):
        p = subprocess.run([sys.executable, str(SCRIPT), *flags, "--formal-window", str(tmp_path / "formal.json")],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        assert_result(p, 2)


def test_old_ten_plus_new_nine_and_old_drills_cannot_pass(tmp_path):
    f = build_evidence(tmp_path, 9)
    old = f.start - timedelta(days=20)
    mf = get(f.live / "run-manifest.json")
    mf["runs"].insert(0, dict(started_utc=iso(old), mode="Demo", kind="start", log_dir="C:/old/logs"))
    put(f.live / "run-manifest.json", mf)
    put(f.root / "retained/manifest-0.json", mf)
    f.descriptor["anchor"]["run_index"] = 1
    refresh(f, f.descriptor["anchor"]["manifest_snapshot"])
    save_descriptor(f)
    # Older same-mode activity gives the old reader >10 days, and old SL/TP
    # remains visible to its sample predicate even outside a narrowed run_window.
    for i in range(20):
        d = old.date() + timedelta(days=i)
        (f.reports / f"daily-{d}.md").write_text("| XAUUSD | 10 | 1 | 正常 |\n", encoding="utf-8")
    deals = [json.loads(x) for x in (f.live / f"deals-{MAGICS[0]}.jsonl").read_text().splitlines()]
    for d in deals[1:]:
        d["ts"] = iso(old + timedelta(hours=12))
    lines(f.live / f"deals-{MAGICS[0]}.jsonl", deals)
    out = assert_result(formal(tmp_path), 1)
    assert "9" in out and "SL" in out


@pytest.mark.parametrize("corruption", ["missing", "short_sha", "approximate_time", "pid_substring", "hash", "unknown", "bool"])
def test_identity_evidence_is_required(tmp_path, corruption):
    f = build_evidence(tmp_path)
    a = f.descriptor["anchor"]
    if corruption == "missing":
        (tmp_path / a["instances_snapshot"]["path"]).unlink()
    elif corruption in {"short_sha", "approximate_time", "pid_substring"}:
        p = tmp_path / a["deployment_claim"]["source"]["path"]
        text = p.read_bytes()
        text = text.replace(SHA.encode(), SHA[:8].encode()) if corruption == "short_sha" else (
            text.replace(iso(f.start).encode(), b"13:2x UTC") if corruption == "approximate_time" else text.replace(b"pid=100", b"pid=1009"))
        p.write_bytes(text)
        refresh(f, a["deployment_claim"]["source"])
        a["deployment_claim"]["excerpt_sha256"] = hashlib.sha256(text).hexdigest()
    elif corruption == "hash":
        a["instances_snapshot"]["sha256"] = "0" * 64
    elif corruption == "unknown":
        f.descriptor["approved_by"] = "nobody"
    else:
        a["run_index"] = False
    save_descriptor(f)
    assert_result(formal(tmp_path), 2)


@pytest.mark.parametrize("kind", ["launcher", "supervisor"])
def test_mixed_sha_then_return_is_invalid(tmp_path, kind):
    f = build_evidence(tmp_path)
    add = append_run if kind == "launcher" else append_restart
    add(f, "b" * 40)
    add(f, SHA)
    assert_result(formal(tmp_path), 2)


@pytest.mark.parametrize("kind", ["launcher", "supervisor", "risk"])
def test_same_sha_restart_keeps_original_window(tmp_path, kind):
    f = build_evidence(tmp_path, 10)
    if kind == "launcher":
        append_run(f)
    else:
        append_restart(f, component="risk" if kind == "risk" else None)
    out = assert_result(formal(tmp_path), 3)
    assert str(f.start.date()) in out


def test_moving_anchor_conflicts_with_original_claim(tmp_path):
    f = build_evidence(tmp_path)
    append_run(f)
    old_claim = f.descriptor["anchor"]["deployment_claim"]
    f.descriptor["anchor"] = f.descriptor["run_bindings"].pop()
    f.descriptor["anchor"]["deployment_claim"] = old_claim
    save_descriptor(f)
    assert_result(formal(tmp_path), 2)


@pytest.mark.parametrize("which", ["first", "last"])
def test_missing_required_boundary_day_is_not_hidden_by_ten_middle_days(tmp_path, which):
    f = build_evidence(tmp_path, 12)
    day = f.trading[0 if which == "first" else -1]
    (f.reports / f"daily-{day}.md").unlink()
    for p in f.logs.glob("*.log"):
        p.write_text("\n".join(x for x in p.read_text(encoding="utf-8").splitlines() if str(day) not in x), encoding="utf-8")
    out = assert_result(formal(tmp_path), 1)
    assert str(day) in out


@pytest.mark.parametrize("change", ["gap", "holiday", "duplicate", "timezone"])
def test_calendar_must_be_complete_and_sourced(tmp_path, change):
    f = build_evidence(tmp_path)
    cal = get(tmp_path / "calendar.json")
    if change == "gap":
        cal["days"].pop()
    elif change == "holiday":
        cal["days"][0].update(trading=False, reason="holiday")
    elif change == "duplicate":
        cal["days"].append(cal["days"][0])
    else:
        cal["timezone"] = "Asia/Shanghai"
    put(tmp_path / "calendar.json", cal)
    refresh(f, f.descriptor["calendar"])
    save_descriptor(f)
    assert_result(formal(tmp_path), 2, "calendar")


@pytest.mark.parametrize("change", ["old_sl_tp", "future_recovery", "future_ack", "other_magic", "old_reference", "other_reference"])
def test_event_own_time_and_magic_bound_all_supporting_evidence(tmp_path, change):
    f = build_evidence(tmp_path)
    if change == "old_sl_tp":
        p = f.live / f"deals-{MAGICS[0]}.jsonl"
        ds = [json.loads(x) for x in p.read_text().splitlines()]
        for d in ds[1:]:
            d["ts"] = iso(f.start - timedelta(seconds=1))
        lines(p, ds)
    elif change == "future_recovery":
        p = f.logs / "risk.log"
        p.write_text(p.read_text(encoding="utf-8").replace("halt=否", "halt=是") +
                     f"· {f.now + timedelta(days=1):%Y-%m-%d %H:%M:%S} UTC [live] 心跳=ok halt=否\n", encoding="utf-8")
    elif change == "future_ack":
        for p in (f.live / "drill-archive").rglob("*"):
            if p.is_file():
                doc = get(p)
                doc["ts"] = iso(f.now - timedelta(seconds=5) if "command" in doc else f.now + timedelta(minutes=10))
                put(p, doc)
    elif change == "other_magic":
        put(f.live / f"pause-{MAGICS[0]}.json", dict(magic=MAGICS[0], paused=False, reason=None, ts=iso(f.start), diffs=[]))
    else:
        p = f.logs / f"runner-{MAGICS[0]}.log"
        text = p.read_text(encoding="utf-8")
        quote = next(x for x in text.splitlines() if "决策 " in x)
        p.write_text(text.replace(quote + "\n", ""), encoding="utf-8")
        orders = f.live / f"orders-{MAGICS[0]}.jsonl"
        orders.write_text("", encoding="utf-8")
        dest = p if change == "old_reference" else f.logs / f"runner-{MAGICS[1]}.log"
        if change == "old_reference":
            quote = f"[{f.start - timedelta(seconds=1):%Y-%m-%dT%H:%M:%S}]" + quote.split("]", 1)[1]
        dest.write_text(dest.read_text(encoding="utf-8") + quote + "\n", encoding="utf-8")
    assert_result(formal(tmp_path), 1)


@pytest.mark.parametrize("state", ["pause", "pending", "intent", "killSwitch", "halt.json", "halt-risk-veto.json"])
def test_pre_window_current_protection_blocks_without_latest_activity(tmp_path, state):
    f = build_evidence(tmp_path)
    old = iso(f.start - timedelta(days=20))
    if state == "pause":
        put(f.live / f"pause-{MAGICS[1]}.json", dict(magic=MAGICS[1], paused=True, reason="manual", ts=old))
    elif state == "pending":
        p = f.live / f"state-{MAGICS[1]}.json"
        doc = get(p)
        doc["pending_external_exits"] = {"42": {"ts": old}}
        put(p, doc)
    elif state == "intent":
        p = f.live / f"expected-{MAGICS[1]}.json"
        doc = get(p)
        doc.update(volume=.01, ts=old)
        put(p, doc)
    else:
        (f.live / state).write_text("" if state == "killSwitch" else json.dumps({"ts": old, "reason": "manual"}), encoding="utf-8")
    assert_result(formal(tmp_path), 1, "当前")


@pytest.mark.parametrize("bad", ["journal", "deleted_prefix", "unbound_restart", "missing_ts", "bad_json", "bad_log", "bad_state", "bool_closed"])
def test_malformed_or_unbound_raw_evidence_fails_closed(tmp_path, bad):
    f = build_evidence(tmp_path)
    if bad == "journal":
        (f.live / "ops-restarts.jsonl").write_text("{bad\n", encoding="utf-8")
    elif bad == "deleted_prefix":
        append_run(f)
        doc = get(f.live / "run-manifest.json")
        doc["runs"].pop(0)
        put(f.live / "run-manifest.json", doc)
    elif bad == "unbound_restart":
        append_restart(f)
        f.descriptor["restart_bindings"] = []
        save_descriptor(f)
    elif bad in {"missing_ts", "bad_json"}:
        p = f.live / f"orders-{MAGICS[0]}.jsonl"
        with p.open("a", encoding="utf-8") as out:
            out.write('{"magic":902601,"kind":"open"}\n' if bad == "missing_ts" else '{bad\n')
    elif bad == "bad_log":
        with (f.logs / "risk.log").open("a", encoding="utf-8") as out:
            out.write("Traceback: unassignable error\n")
    elif bad == "bad_state":
        (f.live / f"pause-{MAGICS[0]}.json").write_text("{", encoding="utf-8")
    else:
        p = f.live / f"drill-archive/synthetic-0/flatten.ack-{MAGICS[0]}"
        doc = get(p)
        doc["closed"] = False
        put(p, doc)
    assert_result(formal(tmp_path), 2)


def test_existing_day_and_summary_remain_lenient(tmp_path):
    f = build_evidence(tmp_path)
    for flags in (("--day", str(f.trading[-1])), ("--summary",)):
        p = invoke(tmp_path, *flags)
        assert p.returncode == 0, p.stdout + p.stderr


def test_old_reader_counterexample_has_real_mechanical_difference(tmp_path):
    """RED on the base: old SL/TP and a 10-day middle span are accepted.

    The new interface must first bound both the samples and the calendar span;
    this is deliberately more than an argparse/absent-parameter test.
    """
    f = build_evidence(tmp_path)
    mod = checker()
    raw = mod.build_ctx(SimpleNamespace(data_dir=str(tmp_path / "data"), log_dir=str(f.logs),
        reports_dir=str(tmp_path / "reports"), sessions_config=str(tmp_path / "sessions.toml")))
    raw["run_window"] = (f.start + timedelta(days=1), f.now)
    assert mod.accept_sl_tp_samples(raw).ok is False


def test_fixed_clock_midday_and_midnight_window_boundaries(tmp_path):
    f = build_evidence(tmp_path)
    mod = checker()
    assert hasattr(mod, "resolve_formal_window")
    # Full CLI cases cover current time; this pure boundary helper has no CLI clock override.
    batch = mod.FormalEvidence(tmp_path)
    desc = mod.validate_formal_descriptor(batch.json(tmp_path / "formal.json", "descriptor"))
    window = mod.resolve_formal_window(get(f.live / "run-manifest.json"), desc, batch, now=f.now)
    assert window.start_utc == f.start
    assert len(window.required_trading_days) == 12
    desc["anchor"]["deployment_claim"]["completed_utc"] = iso(f.start + timedelta(hours=1))
    p = tmp_path / "retained/deployment.txt"
    p.write_bytes(p.read_bytes().replace(iso(f.start).encode(), iso(f.start + timedelta(hours=1)).encode()))
    refresh(f, desc["anchor"]["deployment_claim"]["source"])
    desc["anchor"]["deployment_claim"]["excerpt_sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
    window = mod.resolve_formal_window(get(f.live / "run-manifest.json"), desc, mod.FormalEvidence(tmp_path), now=f.now)
    expected = f.start + timedelta(days=3 if f.start.weekday() == 4 else 1)
    assert window.start_utc == expected


def raw_formal(f):
    mod = checker()
    batch = mod.FormalEvidence(f.root)
    args = SimpleNamespace(data_dir=str(f.root / "data"), log_dir=str(f.logs),
        reports_dir=str(f.root / "reports"), sessions_config=str(f.root / "sessions.toml"))
    raw = mod.load_formal_raw(args, f.descriptor, batch, now=f.now)
    return mod, mod.build_accept_ctx(raw, raw["window"])


def test_retained_restart_time_can_support_recovery_without_inventing_log_time(tmp_path):
    f = build_evidence(tmp_path)
    append_restart(f)
    for p in f.logs.glob("runner-*.log"):
        p.write_text("\n".join(ln for ln in p.read_text(encoding="utf-8").splitlines()
                              if not (ln.startswith("[") and "mt5live 启动" in ln)), encoding="utf-8")
    assert_result(formal(tmp_path), 3)


def test_heartbeat_recovery_must_match_timed_out_magic(tmp_path):
    f = build_evidence(tmp_path)
    p = f.logs / f"runner-{MAGICS[0]}.log"
    p.write_text("\n".join(ln for ln in p.read_text(encoding="utf-8").splitlines()
                          if not (ln.startswith("[") and "mt5live 启动" in ln)), encoding="utf-8")
    assert_result(formal(tmp_path), 1, "心跳")


def test_log_date_and_hour_are_derived_from_own_parsed_utc_timestamp(tmp_path):
    f = build_evidence(tmp_path)
    for p in f.logs.glob("runner-*.log"):
        text = p.read_text(encoding="utf-8")
        import re
        p.write_text(re.sub(r"(\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\]", r"\1Z]", text), encoding="utf-8")
    assert_result(formal(tmp_path), 3)


def test_normal_untimed_producer_metadata_is_not_event_evidence(tmp_path):
    f = build_evidence(tmp_path)
    p = f.logs / f"runner-{MAGICS[0]}.log"
    with p.open("a", encoding="utf-8") as out:
        out.write("身份锁已取得：C:/synthetic/locks/identity.lock\n")
        out.write("    执行 hold：net 0.0 → 0.0，0 笔请求\n")
        out.write("      open ticket=1 vol=0.01/0.01 price=4000.4\n")
    assert_result(formal(tmp_path), 3)


@pytest.mark.parametrize("anomaly", ["决策异常", "ACCOUNT_POLL_ERROR", "STATE_CORRUPT", "EXTERNAL_EXIT", "state_corrupt"])
def test_current_or_late_window_anomaly_cannot_hide_after_ten_days(tmp_path, anomaly):
    f = build_evidence(tmp_path)
    t = f.now - timedelta(seconds=2)
    if anomaly == "state_corrupt":
        p = f.live / f"state-{MAGICS[0]}.json"
        doc = get(p)
        doc["state_corrupt"] = True
        put(p, doc)
    elif anomaly == "决策异常":
        with (f.logs / f"runner-{MAGICS[0]}.log").open("a", encoding="utf-8") as out:
            out.write(f"[{t:%Y-%m-%dT%H:%M:%S}] 决策异常：synthetic failure\n")
    else:
        with (f.live / "alerts.log").open("a", encoding="utf-8") as out:
            out.write(f"{iso(t)}\t{anomaly}\tmagic {MAGICS[0]} synthetic failure\n")
    assert_result(formal(tmp_path), 1)


@pytest.mark.parametrize("change", ["wrong_gateway", "future_start", "bool_schema", "missing_binding", "mode_return", "path_return"])
def test_identity_chain_cannot_silently_inherit_or_change_identity(tmp_path, change):
    f = build_evidence(tmp_path)
    if change in {"mode_return", "path_return"}:
        append_run(f)
        append_run(f)
        p = f.root / "retained/instances-1.json"
        doc = get(p)
        for e in doc["instances"]:
            e["mode" if change == "mode_return" else "data_dir"] = "PaperSoak" if change == "mode_return" else "C:/synthetic/other-data"
        put(p, doc)
        refresh(f, f.descriptor["run_bindings"][0]["instances_snapshot"])
    elif change == "missing_binding":
        append_run(f)
        f.descriptor["run_bindings"] = []
    else:
        p = f.root / "retained/instances-0.json"
        doc = get(p)
        if change == "bool_schema":
            doc["schema_version"] = True
        elif change == "wrong_gateway":
            doc["instances"][0]["gateway_config"] = "C:/synthetic/other/gateway.json"
        else:
            doc["instances"][0]["started_utc"] = iso(f.now + timedelta(days=1))
        put(p, doc)
        refresh(f, f.descriptor["anchor"]["instances_snapshot"])
    save_descriptor(f)
    assert_result(formal(tmp_path), 2)


def test_raw_bytes_are_read_once_even_when_paths_alias(tmp_path, monkeypatch):
    f = build_evidence(tmp_path)
    mod = checker()
    calls = {}
    original = Path.read_bytes
    def counted(path):
        key = path.resolve()
        calls[key] = calls.get(key, 0) + 1
        return original(path)
    monkeypatch.setattr(Path, "read_bytes", counted)
    args = SimpleNamespace(data_dir=str(tmp_path / "data"), log_dir=str(f.logs),
        reports_dir=str(tmp_path / "reports"), sessions_config=str(tmp_path / "sessions.toml"))
    batch = mod.FormalEvidence(tmp_path)
    descriptor = mod.validate_formal_descriptor(batch.json(tmp_path / "formal.json", "descriptor"))
    raw = mod.load_formal_raw(args, descriptor, batch, now=f.now)
    ctx = mod.build_accept_ctx(raw, raw["window"])
    assert all(c.ok for c in mod.run_formal_accept(ctx))
    assert calls and max(calls.values()) == 1
    batch.bound(descriptor["calendar"], "calendar")
    changed = dict(descriptor["calendar"], path="./calendar.json", sha256="0" * 64)
    with pytest.raises(mod.FormalInvalid, match="conflicting_hash"):
        batch.bound(changed, "calendar")


@pytest.mark.parametrize("change", ["future_pause", "negative_ack", "bad_halt_time", "bad_quote", "unknown_alert"])
def test_future_or_malformed_support_cannot_create_success(tmp_path, change):
    f = build_evidence(tmp_path)
    code = 2
    if change == "future_pause":
        p = f.live / f"pause-{MAGICS[0]}.json"
        doc = get(p)
        doc["ts"] = iso(f.now + timedelta(days=1))
        put(p, doc)
        code = 1
    elif change == "negative_ack":
        p = f.live / f"drill-archive/synthetic-0/flatten.ack-{MAGICS[0]}"
        doc = get(p)
        doc["closed"] = -1
        put(p, doc)
    elif change == "bad_halt_time":
        put(f.live / "halt.json", dict(reason="synthetic", ts="not a time"))
    elif change == "bad_quote":
        p = f.logs / f"runner-{MAGICS[0]}.log"
        p.write_text(p.read_text(encoding="utf-8").replace("bid=4000.1", "bid=1e999"), encoding="utf-8")
    else:
        with (f.live / "alerts.log").open("a", encoding="utf-8") as out:
            out.write(f"{iso(f.now)}\tUNKNOWN_FAILURE\tunattributable\n")
    assert_result(formal(tmp_path), code)


def test_pending_intent_retains_sixty_second_grace(tmp_path):
    f = build_evidence(tmp_path)
    p = f.live / f"expected-{MAGICS[0]}.json"
    doc = get(p)
    doc.update(status="pending", volume=.01, ts=iso(f.now - timedelta(seconds=10)))
    put(p, doc)
    mod, ctx = raw_formal(f)
    assert mod.formal_current_state(ctx).ok is True
    doc["ts"] = iso(f.now - timedelta(seconds=61))
    put(p, doc)
    mod, ctx = raw_formal(f)
    assert mod.formal_current_state(ctx).ok is False


def test_first_ten_minutes_today_have_no_premature_hour_or_report_requirement(tmp_path):
    f = build_evidence(tmp_path)
    f.now = f.now.replace(hour=0, minute=5, second=0, microsecond=0)
    for p in f.logs.glob("*.log"):
        p.write_text("\n".join(ln for ln in p.read_text(encoding="utf-8").splitlines()
                              if str(f.now.date()) not in ln), encoding="utf-8")
    mod, ctx = raw_formal(f)
    assert mod.formal_process_liveness(ctx).ok is True
    f.now += timedelta(minutes=5)
    mod, ctx = raw_formal(f)
    assert mod.formal_process_liveness(ctx).ok is False


def test_default_reads_are_guarded_before_bad_descriptors(tmp_path, monkeypatch):
    mod = checker()
    def forbidden(*args, **kwargs):
        raise AssertionError("legacy/default data loader was reached")
    monkeypatch.setattr(mod, "build_ctx", forbidden)
    assert mod.main(["--accept"]) == 2
    (tmp_path / "formal.json").write_text("{}", encoding="utf-8")
    assert mod.main(["--accept", "--formal-window", str(tmp_path / "formal.json"),
        "--data-dir", str(tmp_path / "missing"), "--log-dir", str(tmp_path / "missing"),
        "--reports-dir", str(tmp_path / "missing"), "--sessions-config", str(tmp_path / "missing")]) == 2


@pytest.mark.parametrize("name", ["pause.json", "reconcile-block-902601.json"])
def test_current_pause_producer_variants_cannot_be_ignored(tmp_path, name):
    f = build_evidence(tmp_path)
    put(f.live / name, dict(magic=None if name == "pause.json" else MAGICS[0],
        paused=True, reason="manual" if name == "pause.json" else "reconcile_mismatch",
        owner="reconcile", ts=iso(f.start - timedelta(days=2)), diffs=[]))
    assert_result(formal(tmp_path), 1, "当前")


@pytest.mark.parametrize("flags", [["--accept", "--help"], ["--accept", "--now", "2026-11-05"],
                                    ["--accept=true"]])
def test_formal_argument_paths_never_exit_zero_or_echo_raw_inputs(tmp_path, flags):
    p = subprocess.run([sys.executable, str(SCRIPT), *flags], cwd=tmp_path,
                       capture_output=True, text=True, encoding="utf-8")
    assert_result(p, 2)


def test_abbreviated_accept_cannot_enter_default_loader(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), "--acc"], cwd=tmp_path,
                            capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 2
    assert "会话配置" not in result.stderr
    assert "先启动" not in result.stdout


def test_untimed_paper_header_is_invalid_identity_not_positive_metadata(tmp_path):
    f = build_evidence(tmp_path)
    p = f.logs / f"runner-{MAGICS[0]}.log"
    p.write_text(p.read_text(encoding="utf-8").replace("[LIVE]", "[paper]"), encoding="utf-8")
    assert_result(formal(tmp_path), 2, "paper")


# fix1: independent review's five counterexamples and their direct controls.
@pytest.mark.parametrize("prefix", ["pause", "state", "expected", "reconcile-block"])
@pytest.mark.parametrize("spelling", ["fullwidth", "leading_zero"])
def test_fix1_noncanonical_alias_cannot_override_canonical_state(tmp_path, prefix, spelling):
    f = build_evidence(tmp_path)
    magic = MAGICS[1]
    canonical = f.live / f"{prefix}-{magic}.json"
    if prefix == "reconcile-block":
        doc = dict(magic=magic, paused=True, reason="reconcile_mismatch", owner="reconcile",
                   ts=iso(f.start - timedelta(days=1)), diffs=[])
    else:
        doc = get(canonical)
        if prefix == "pause":
            doc.update(paused=True, reason="manual", ts=iso(f.start - timedelta(days=1)))
        elif prefix == "state":
            doc["pending_external_exits"] = {"42": {"ts": iso(f.start - timedelta(days=1))}}
        else:
            doc["volume"] = .01
    put(canonical, doc)
    assert_result(formal(tmp_path), 1)
    original = canonical.read_bytes()
    alias_magic = "９０２６０２" if spelling == "fullwidth" else "0902602"
    alias_doc = copy.deepcopy(doc)
    if prefix == "pause":
        alias_doc.update(paused=False, reason=None, ts=iso(f.start + timedelta(hours=6)))
    elif prefix == "state":
        alias_doc["pending_external_exits"] = {}
    elif prefix == "expected":
        alias_doc["volume"] = 0.0
    put(f.live / f"{prefix}-{alias_magic}.json", alias_doc)
    result = formal(tmp_path)
    assert canonical.read_bytes() == original, "canonical protection was changed"
    assert_result(result, 2)


def test_fix1_canonical_state_without_conflicting_alias_is_accepted(tmp_path):
    build_evidence(tmp_path)
    assert_result(formal(tmp_path), 3, "mechanical_checks_passed=true")


@pytest.mark.parametrize("scope", ["strategy", "global"])
@pytest.mark.parametrize("prior_alert", [False, True])
def test_fix1_future_pause_false_cannot_hide_behind_other_magic_drill(tmp_path, scope, prior_alert):
    f = build_evidence(tmp_path)
    magic = MAGICS[1]
    if prior_alert:
        with (f.live / "alerts.log").open("a", encoding="utf-8") as out:
            out.write(f"{iso(f.start - timedelta(days=1))}\tRECONCILE_MISMATCH\t已暂停 magic [{magic}]\n")
    path = f.live / (f"pause-{magic}.json" if scope == "strategy" else "pause.json")
    doc = dict(magic=magic if scope == "strategy" else None, paused=False, reason=None,
               ts=iso(f.now + timedelta(days=1)), diffs=[])
    put(path, doc)
    # Match existing state/intent future-time classification: known anomaly, exit1.
    out = assert_result(formal(tmp_path), 1, "当前")
    assert "future" in out


@pytest.mark.parametrize("scope", ["strategy", "global"])
@pytest.mark.parametrize("state", ["past_false", "past_true", "missing"])
def test_fix1_current_pause_valid_time_controls(tmp_path, scope, state):
    f = build_evidence(tmp_path)
    magic = MAGICS[1]
    path = f.live / (f"pause-{magic}.json" if scope == "strategy" else "pause.json")
    if state == "missing":
        path.unlink(missing_ok=True)
    else:
        put(path, dict(magic=magic if scope == "strategy" else None,
                       paused=state == "past_true", reason="manual" if state == "past_true" else None,
                       ts=iso(f.start - timedelta(days=1)), diffs=[]))
    assert_result(formal(tmp_path), 1 if state == "past_true" else 3)


@pytest.mark.parametrize("release", ["earlier", "equal", "future", "other_magic", "missing", "later"])
def test_fix1_latest_mismatch_requires_own_valid_later_release(tmp_path, release):
    f = build_evidence(tmp_path)
    magic = MAGICS[1]
    latest = f.now - timedelta(seconds=2)
    with (f.live / "alerts.log").open("a", encoding="utf-8") as out:
        # First B alert can have been resolved; the later one is after ten days.
        out.write(f"{iso(f.start + timedelta(hours=4))}\tRECONCILE_MISMATCH\t已暂停 magic [{magic}]\n")
        out.write(f"{iso(latest)}\tRECONCILE_MISMATCH\t已暂停 magic [{magic}]\n")
    path = f.live / f"pause-{magic}.json"
    if release == "missing":
        path.unlink()
    elif release != "earlier":
        doc = get(path)
        doc["ts"] = iso(latest if release == "equal" else
                        f.now + timedelta(days=1) if release == "future" else
                        latest + timedelta(seconds=1))
        if release == "other_magic":
            path = f.live / f"pause-{MAGICS[0]}.json"
            doc["magic"] = MAGICS[0]
        put(path, doc)
    out = assert_result(formal(tmp_path), 3 if release == "later" else 1)
    if release != "later":
        assert "RECONCILE_MISMATCH" in out and str(magic) in out


def test_fix1_multi_magic_mismatch_needs_release_for_each_magic(tmp_path):
    f = build_evidence(tmp_path)
    latest = f.now - timedelta(seconds=2)
    with (f.live / "alerts.log").open("a", encoding="utf-8") as out:
        out.write(f"{iso(latest)}\tRECONCILE_MISMATCH\t已暂停 magic {MAGICS}\n")
    path = f.live / f"pause-{MAGICS[0]}.json"
    doc = get(path)
    doc["ts"] = iso(latest + timedelta(seconds=1))
    put(path, doc)
    assert_result(formal(tmp_path), 1, str(MAGICS[1]))
    doc["magic"] = MAGICS[1]
    put(f.live / f"pause-{MAGICS[1]}.json", doc)
    assert_result(formal(tmp_path), 3)


@pytest.mark.parametrize("remaining", ["none", "untimed_header", "outside_window", "retained_restart"])
def test_fix1_risk_heartbeats_cannot_replace_all_runner_events(tmp_path, remaining):
    f = build_evidence(tmp_path)
    magic = MAGICS[1]
    path = f.logs / f"runner-{magic}.log"
    if remaining in ("none", "retained_restart"):
        path.unlink()
    else:
        text = f"mt5live 启动：XAUUSD M15 magic={magic} strategy=synthetic [LIVE]\n"
        if remaining == "outside_window":
            text += f"[{f.start - timedelta(seconds=1):%Y-%m-%dT%H:%M:%S}] loop_completed magic={magic}\n"
        path.write_text(text, encoding="utf-8")
    if remaining == "retained_restart":
        append_restart(f, component=str(magic))
    if remaining in ("none", "retained_restart"):
        # T227：登记链里这个角色的日志文件整个不在目录里——证据不全（2，
        # logs.registered_missing）；父版本只扫目录，报的是"没有运行器日志证据"（1）。
        # 风控的心跳=ok 照样补不了它。
        assert_result(formal(tmp_path), 2, "logs.registered_missing")
    else:
        assert_result(formal(tmp_path), 1, str(magic))


def test_fix1_one_own_runner_event_preserves_daily_heartbeat_fallback(tmp_path):
    f = build_evidence(tmp_path)
    magic = MAGICS[1]
    (f.logs / f"runner-{magic}.log").write_text(
        f"mt5live 启动：XAUUSD M15 magic={magic} strategy=synthetic [LIVE]\n"
        f"[{f.start + timedelta(hours=10):%Y-%m-%dT%H:%M:%S}] loop_completed magic={magic}\n", encoding="utf-8")
    assert_result(formal(tmp_path), 3)


@pytest.mark.parametrize("flags", [
    ["--accept", "--he"], ["--accept", "--h"], ["--help", "--accept"],
    ["--h", "--acc"], ["--acc", "--hel"], ["--formal-w", "unused.json", "--he"],
    ["--he", "--formal-w", "unused.json"], ["-h", "--accept"],
])
def test_fix1_all_formal_help_exits_are_fail_closed(tmp_path, flags):
    before = snapshots(tmp_path)
    result = subprocess.run([sys.executable, str(SCRIPT), *flags], cwd=tmp_path,
        env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert snapshots(tmp_path) == before
    out = assert_result(result, 2, "mechanical_checks_passed=false")
    assert "会话配置" not in result.stderr and "先启动" not in result.stdout
    assert "usage:" not in out


@pytest.mark.parametrize("flags", [["--help"], ["--h"], ["--he"], ["--hel"], ["-h"],
                                    ["--day", "2026-11-05", "--he"], ["--summary", "--h"]])
def test_fix1_standalone_and_daily_help_remain_normal(tmp_path, flags):
    result = subprocess.run([sys.executable, str(SCRIPT), *flags], cwd=tmp_path,
        env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "usage:" in result.stdout
    assert "historical_identity_verified" not in result.stdout


# fix2 (T191, 第十八轮 §3.1)：记录类告警、历史范围、窗口内 stderr 与演练 magic。


def add_alerts(f, rows):
    with (f.live / "alerts.log").open("a", encoding="utf-8") as out:
        for t, kind, msg in rows:
            out.write(f"{iso(t)}\t{kind}\t{msg}\n")


def prepend_alerts(f, rows):
    """把行插到 alerts.log 最前（构造早于锚点的历史行）。"""
    p = f.live / "alerts.log"
    old = p.read_text(encoding="utf-8")
    with p.open("w", encoding="utf-8") as out:
        for t, kind, msg in rows:
            out.write(f"{iso(t)}\t{kind}\t{msg}\n")
        out.write(old)


def drill_magic():
    return 902603 if 902603 not in MAGICS else max(MAGICS) + 7


def test_fix2_recovered_recorded_pairs_are_recorded_not_failures(tmp_path):
    # 场景①：窗口内已恢复的 DISCONNECTED 对、ACCOUNT_UNAVAILABLE 对 → 3，
    # 逐日统计照常输出（55 + 40 = 95 秒 < 1800）。
    f = build_evidence(tmp_path)
    t0 = f.start + timedelta(hours=5)
    add_alerts(f, [
        (t0, "DISCONNECTED", "risk 进程与交易服务器断线（NotConnectedError: synthetic）——降级继续"),
        (t0 + timedelta(seconds=55), "DISCONNECTED",
         "risk 进程与交易服务器恢复连接（断线 55 秒）——恢复正常轮询（T141）"),
        (t0 + timedelta(hours=1), "ACCOUNT_UNAVAILABLE",
         "risk 账户取数失败（DataUnavailableError: synthetic）——按时间窗计"),
        (t0 + timedelta(hours=1, seconds=40), "ACCOUNT_UNAVAILABLE",
         "risk 账户取数恢复（此前连续失败 40 秒，未达时间窗上限）——恢复正常轮询（T184）"),
    ])
    out = assert_result(formal(tmp_path), 3)
    assert "记录类 4 次" in out and "降级 95 秒" in out


def test_fix2_disconnect_exit_alert_is_treated_as_anomaly(tmp_path):
    # 场景②："进程连续断线"（T141 rc=78 退出告警）→ 1。
    f = build_evidence(tmp_path)
    add_alerts(f, [(f.start + timedelta(hours=6), "DISCONNECTED",
                    "risk 进程连续断线 15 分钟（≥ 15 分钟上限，最后错误：NotConnectedError）——"
                    "以专用退出码 78 退出交给 supervisor（T141）")])
    out = assert_result(formal(tmp_path), 1)
    assert "DISCONNECTED" in out


def test_fix2_daily_degradation_1860s_fails(tmp_path):
    # 场景③：当日累计降级 1860 秒（>1800）→ 1，失败名"环境降级超限"。
    f = build_evidence(tmp_path)
    t0 = f.start + timedelta(hours=6)
    add_alerts(f, [
        (t0, "DISCONNECTED", "risk 进程与交易服务器断线（NotConnectedError: synthetic）——降级继续"),
        (t0 + timedelta(seconds=1860), "DISCONNECTED",
         "risk 进程与交易服务器恢复连接（断线 1860 秒）——恢复正常轮询（T141）"),
    ])
    out = assert_result(formal(tmp_path), 1)
    assert "环境降级超限" in out and "1860" in out


def test_fix2_degradation_is_union_across_components_per_day(tmp_path):
    # 同日各组件段取并集而非求和：[0,1200] ∪ [600,1801] = 1801 秒（>1800）。
    f = build_evidence(tmp_path)
    t0 = f.start + timedelta(hours=6)
    add_alerts(f, [
        (t0, "DISCONNECTED", "risk 进程与交易服务器断线（NotConnectedError: synthetic）——降级继续"),
        (t0 + timedelta(seconds=1200), "DISCONNECTED",
         "risk 进程与交易服务器恢复连接（断线 1200 秒）——恢复正常轮询（T141）"),
        (t0 + timedelta(seconds=600), "ACCOUNT_UNAVAILABLE",
         "reconcile 账户取数失败（DataUnavailableError: synthetic）——按时间窗计"),
        (t0 + timedelta(seconds=1801), "ACCOUNT_UNAVAILABLE",
         "reconcile 账户取数恢复（此前连续失败 1201 秒，未达时间窗上限）——恢复正常轮询（T184）"),
    ])
    out = assert_result(formal(tmp_path), 1)
    assert "环境降级超限" in out and "1801 秒" in out and "2401" not in out


def test_fix2_unknown_alert_kind_in_window_is_invalid(tmp_path):
    # 场景④：窗口内未知类型 → 2。
    f = build_evidence(tmp_path)
    add_alerts(f, [(f.now - timedelta(seconds=2), "UNCLASSIFIED_KIND", "synthetic failure")])
    assert_result(formal(tmp_path), 2, "alerts.unknown_kind")


def test_fix2_pre_anchor_alerts_are_format_checked_only(tmp_path):
    # 场景⑤：锚点前的未知类型与锚点前演练 magic 的告警 → 只校验行格式 → 3。
    f = build_evidence(tmp_path)
    old = f.start - timedelta(days=1)
    prepend_alerts(f, [
        (old, "LEGACY_KIND", "锚点前的未知类型（只校验行格式）"),
        (old + timedelta(seconds=5), "RISK_REJECT",
         f"magic {drill_magic()} legacy forbidden_session（锚点前演练 magic）"),
    ])
    assert_result(formal(tmp_path), 3)


def test_fix2_pre_anchor_stderr_file_is_not_read(tmp_path):
    # 场景⑥：锚点前修改过的 .log.err 含无时间戳 CRITICAL → 不读 → 3。
    f = build_evidence(tmp_path)
    err = f.logs / "risk-account-20201110-033459.log.err"
    err.write_text("CRITICAL:root:MT5 deadline call=initialize duration=66.422s "
                   "limit=30.000s rc=75\n", encoding="utf-8")
    old = (f.start - timedelta(days=1)).timestamp()
    os.utime(err, (old, old))
    assert_result(formal(tmp_path), 3)


def test_fix2_pre_anchor_log_file_with_untimed_lines_is_not_read(tmp_path):
    f = build_evidence(tmp_path)
    old_log = f.logs / "runner-902601-20260101-000000.log"
    old_log.write_text("mt5live 启动：XAUUSD M15 magic=902601 [LIVE]\n垃圾行（无时间戳）\n",
                       encoding="utf-8")
    old = (f.start - timedelta(days=1)).timestamp()
    os.utime(old_log, (old, old))
    assert_result(formal(tmp_path), 3)


def test_fix2_nonempty_stderr_file_in_window_fails_with_exit_one(tmp_path):
    # 场景⑦：窗口内非空 .log.err → "窗口内异常：stderr 输出 <文件名>"，返回 1。
    f = build_evidence(tmp_path)
    name = "risk-account-20261116-030000.log.err"
    (f.logs / name).write_text(
        "CRITICAL:root:MT5 deadline call=terminal_info duration=31.002s rc=75\n",
        encoding="utf-8")   # mtime=当前时刻，落在窗口内
    out = assert_result(formal(tmp_path), 1)
    assert "窗口内异常" in out and f"stderr 输出 {name}" in out


def test_fix2_supervisor_evidence_in_window_is_invalid(tmp_path):
    # 场景⑧：窗口内 SUPERVISOR_EVIDENCE → 2（evidence.retention_failed）。
    f = build_evidence(tmp_path)
    add_alerts(f, [(f.now - timedelta(seconds=3), "SUPERVISOR_EVIDENCE",
                    "seq=3 component=risk before copy failed: OSError")])
    assert_result(formal(tmp_path), 2, "evidence.retention_failed")


def test_fix2_declared_drill_magic_reject_satisfies_forbidden_session(tmp_path):
    # 场景⑨：声明演练 magic 后其 forbidden_session 拒单 → 3，且"换日禁入"
    # 演练项计满（基线 1 条 + 探针 1 条）。
    f = build_evidence(tmp_path)
    drill = drill_magic()
    f.descriptor["drill_magics"] = [drill]
    save_descriptor(f)
    add_alerts(f, [(f.start + timedelta(hours=4, minutes=30), "RISK_REJECT",
                    f"magic {drill} XAUUSD UTC 21:56 换日窗禁止开仓 forbidden_session（演练探针）")])
    out = assert_result(formal(tmp_path), 3)
    assert "换日禁入拒单×2" in out


@pytest.mark.parametrize("which", ["deals", "orders"])
def test_fix2_drill_magic_trading_evidence_is_invalid(tmp_path, which):
    # 场景⑩：演练 magic 有成交（deals-<d>.jsonl 非空 / orders-<d>.jsonl 有行）→ 2。
    f = build_evidence(tmp_path)
    drill = drill_magic()
    f.descriptor["drill_magics"] = [drill]
    save_descriptor(f)
    if which == "deals":
        lines(f.live / f"deals-{drill}.jsonl",
              [dict(ts=iso(f.start + timedelta(hours=2)), magic=drill, ticket=9,
                    event="fill_open", price=4000.0, side="buy", volume=.01,
                    reason=None, decision_bar=iso(f.start))])
    else:
        lines(f.live / f"orders-{drill}.jsonl",
              [dict(ts=iso(f.start + timedelta(hours=2)), magic=drill, kind="open",
                    symbol="XAUUSD", side="buy", lots=.01, decision_id="XAUUSD|M15|synthetic")])
    assert_result(formal(tmp_path), 2)


def test_fix2_undeclared_drill_magic_in_alert_is_invalid(tmp_path):
    # 场景⑪：未声明的演练 magic 出现在告警里 → 2（alerts.magic）。
    f = build_evidence(tmp_path)
    add_alerts(f, [(f.start + timedelta(hours=4, minutes=30), "RISK_REJECT",
                    f"magic {drill_magic()} XAUUSD forbidden_session（未声明演练 magic）")])
    assert_result(formal(tmp_path), 2, "alerts.magic")


def test_fix2_drill_magic_state_files_do_not_join_current_state(tmp_path):
    # 演练 magic 的 state/pause/expected/heartbeat 与为空的 orders/deals 允许
    # 存在且不参与当前状态判定（演练 pause 置位不得拖垮窗口）。
    f = build_evidence(tmp_path)
    drill = drill_magic()
    f.descriptor["drill_magics"] = [drill]
    save_descriptor(f)
    put(f.live / f"state-{drill}.json", dict(magic=drill, known_positions={},
        pending_external_exits={}, updated_at_utc=iso(f.now)))
    put(f.live / f"pause-{drill}.json", dict(magic=drill, paused=True, reason="drill",
        ts=iso(f.now), diffs=[]))
    put(f.live / f"expected-{drill}.json", dict(magic=drill, symbol="XAUUSD", side="buy",
        volume=0.0, status="confirmed", cause="drill", ts=iso(f.now)))
    put(f.live / f"heartbeat-{drill}.json", dict(magic=drill, ts=iso(f.now)))
    (f.live / f"orders-{drill}.jsonl").write_text("", encoding="utf-8")
    (f.live / f"deals-{drill}.jsonl").write_text("", encoding="utf-8")
    assert_result(formal(tmp_path), 3)


def test_fix2_declared_drill_magic_in_wrong_alert_kind_is_invalid(tmp_path):
    # 演练 magic 只允许出现在 RISK_REJECT/RISK_HALT 告警里。
    f = build_evidence(tmp_path)
    drill = drill_magic()
    f.descriptor["drill_magics"] = [drill]
    save_descriptor(f)
    add_alerts(f, [(f.now - timedelta(seconds=5), "EXTERNAL_EXIT",
                    f"magic {drill} synthetic external exit（非 RISK 类告警）")])
    assert_result(formal(tmp_path), 2, "alerts.magic")


def test_fix2_recoverable_failure_without_exit_is_recorded_only(tmp_path):
    # RECOVERABLE_FAILURE 只有段首、只记录：其后 10 分钟内无同组件 LOOP_EXIT
    # 时降级按 10 分钟封顶（600 秒 < 1800），不判失败。
    f = build_evidence(tmp_path)
    t0 = f.start + timedelta(hours=5)
    add_alerts(f, [(t0, "RECOVERABLE_FAILURE",
                    "risk 主循环已知可恢复异常（PermissionError: synthetic）——记录后继续（T142）")])
    out = assert_result(formal(tmp_path), 3)
    assert "记录类 1 次" in out and "降级 600 秒" in out


def test_fix2_loop_exit_after_recoverable_failure_judges_failure(tmp_path):
    # RECOVERABLE_FAILURE 之后 10 分钟内同组件 LOOP_EXIT：由 LOOP_EXIT 判失败 → 1。
    f = build_evidence(tmp_path)
    t0 = f.start + timedelta(hours=5)
    add_alerts(f, [
        (t0, "RECOVERABLE_FAILURE",
         "risk 主循环已知可恢复异常（PermissionError: synthetic）——记录后继续（T142）"),
        (t0 + timedelta(minutes=2), "LOOP_EXIT",
         "risk 主循环连续 5 轮失败（PermissionError: synthetic）——写退出标记 "
         "loop-exit-risk.json 并以专用退出码 79 退出；已写 halt（fail-closed）（T142）"),
    ])
    out = assert_result(formal(tmp_path), 1)
    assert "LOOP_EXIT" in out


# fix3 (T202, 第十九轮计划 §2.2)：未闭降级段的两种截断（O19-2/D88）。


def test_fix3_unclosed_segment_truncated_by_same_component_restart(tmp_path):
    # ①：未配对 DISCONNECTED 段首 + 3 分钟后同组件 supervisor 重启行
    # （ops-restarts.jsonl）→ 只计 180 秒；新进程不补写恢复，不得计到检查时刻。
    f = build_evidence(tmp_path)
    append_restart(f, component="risk")   # 第 1 条重启行 utc = f.start + 8 小时
    t0 = f.start + timedelta(hours=8) - timedelta(minutes=3)
    add_alerts(f, [(t0, "DISCONNECTED",
                    "risk 进程与交易服务器断线（NotConnectedError: synthetic）——降级继续")])
    out = assert_result(formal(tmp_path), 3)
    assert "降级 180 秒" in out


def test_fix3_unclosed_segment_truncated_by_new_run_start(tmp_path):
    # ②：未配对段首 + 窗口内新运行 → 在新运行 started_utc 截断；截断对所有
    # 组件生效（段属于 reconcile，换运行截的是全部组件）。
    f = build_evidence(tmp_path)
    append_run(f)                          # 新运行起点 = f.start + 1 天 + 1 小时
    t0 = f.start + timedelta(days=1, hours=1) - timedelta(minutes=20)
    add_alerts(f, [(t0, "DISCONNECTED",
                    "reconcile 进程与交易服务器断线（NotConnectedError: synthetic）——降级继续")])
    out = assert_result(formal(tmp_path), 3)
    assert "降级 1200 秒" in out


# fix4 (T210, 第二十二轮计划 §2.2)：正式检查告警分类对齐 T201。
# 计划 §2.2 的 7 条测试里的前 6 条；第 7 条（交易日 1860 秒 → 1）即上面的
# test_fix2_daily_degradation_1860s_fails，保持不变。

EXIT_78_MSG = ("risk 进程连续断线 15 分钟（≥ 15 分钟上限，最后错误：NotConnectedError）——"
               "以专用退出码 78 退出交给 supervisor（T141）")


def trading_day_ts(f, i=1, hours=9):
    """窗口内第 i 个（0 基）已结束交易日的给定小时时刻。"""
    t = datetime.combine(f.trading[i], datetime.min.time()) + timedelta(hours=hours)
    assert t < f.now
    return t


def window_saturday(f, hours=5):
    """窗口内第一个周六（日历 trading=false 的日子）。"""
    sat = f.start + timedelta(days=(5 - f.start.weekday()) % 7 or 7, hours=hours)
    assert sat.weekday() == 5 and sat < f.now
    return sat


def test_fix4_trading_day_connection_broker_unavailable_is_recorded(tmp_path):
    # ①：交易日连接类 BROKER_UNAVAILABLE（executor.py 断线分支同形）→ 3，
    # 逐日计数写进"记录类告警与降级（逐日）"；不开降级段（同一断线时长
    # 已由风控/对账的 DISCONNECTED 段计入）。
    f = build_evidence(tmp_path)
    t = trading_day_ts(f)
    magic = MAGICS[0]
    add_alerts(f, [(t, "BROKER_UNAVAILABLE",
                    f"magic {magic} 断线（NotConnectedError：terminal online, trade server not connected）"
                    "——本轮不开新仓、订单未发出，下一 bar 重新决策；网关按 5/10/30/60 秒退避重连，"
                    "连续 15 分钟连不上由风控/对账进程以专用退出码交给 supervisor（T141）")])
    out = assert_result(formal(tmp_path), 3)
    assert f"{f.trading[1]} 记录类 1 次、降级 0 秒" in out   # 不开降级段
    assert "窗口内异常" not in out


def test_fix4_trading_day_non_connection_broker_unavailable_fails(tmp_path):
    # ②：交易日非连接类 BROKER_UNAVAILABLE（如 TimeoutError）→ 1（照旧异常）。
    f = build_evidence(tmp_path)
    t = trading_day_ts(f)
    add_alerts(f, [(t, "BROKER_UNAVAILABLE",
                    f"magic {MAGICS[0]} 券商持仓查询失败（TimeoutError: MT5 call timeout）"
                    "——fail-closed：本轮不开新仓、不清空未决出场，状态原样保留")])
    out = assert_result(formal(tmp_path), 1)
    assert "窗口内异常" in out and "BROKER_UNAVAILABLE" in out


def test_fix4_saturday_rc78_with_timely_restart_is_recorded(tmp_path):
    # ③：周六 rc=78 退出，2 分钟后同组件有 supervisor 重启行 → 3（记录类）。
    f = build_evidence(tmp_path)
    sat = window_saturday(f)
    append_restart(f, component="risk", when=sat + timedelta(minutes=2))
    add_alerts(f, [(sat, "DISCONNECTED", EXIT_78_MSG)])
    out = assert_result(formal(tmp_path), 3)
    assert f"{sat.date()} 记录类 1 次、降级 0 秒" in out   # 不开降级段
    assert "窗口内异常" not in out


def test_fix4_saturday_rc78_without_restart_fails(tmp_path):
    # ④：周六 rc=78 退出、无重启行 → 1（照旧异常）。
    f = build_evidence(tmp_path)
    sat = window_saturday(f)
    add_alerts(f, [(sat, "DISCONNECTED", EXIT_78_MSG)])
    out = assert_result(formal(tmp_path), 1)
    assert "DISCONNECTED" in out


def test_fix4_trading_day_rc78_with_restart_still_fails(tmp_path):
    # ⑤：交易日 rc=78 退出（即使 10 分钟内有重启行）→ 1（交易日不变）。
    f = build_evidence(tmp_path)
    t = trading_day_ts(f)
    append_restart(f, component="risk", when=t + timedelta(minutes=2))
    add_alerts(f, [(t, "DISCONNECTED", EXIT_78_MSG)])
    out = assert_result(formal(tmp_path), 1)
    assert "DISCONNECTED" in out


def test_fix4_saturday_3077s_recorded_degradation_within_daily_output(tmp_path):
    # ⑥：周六两段共 3077 秒断线 → 3（1800 秒上限只对已结束交易日判定），
    # 逐日输出仍覆盖全部日子（秒数照常写出）。
    f = build_evidence(tmp_path)
    sat = window_saturday(f)
    add_alerts(f, [
        (sat, "DISCONNECTED", "risk 进程与交易服务器断线（NotConnectedError: synthetic）——降级继续"),
        (sat + timedelta(seconds=1554), "DISCONNECTED",
         "risk 进程与交易服务器恢复连接（断线 1554 秒）——恢复正常轮询（T141）"),
        (sat + timedelta(hours=2), "DISCONNECTED",
         "risk 进程与交易服务器断线（NotConnectedError: synthetic）——降级继续"),
        (sat + timedelta(hours=2, seconds=1523), "DISCONNECTED",
         "risk 进程与交易服务器恢复连接（断线 1523 秒）——恢复正常轮询（T141）"),
    ])
    out = assert_result(formal(tmp_path), 3)
    assert f"{sat.date()} 记录类 4 次、降级 3077 秒" in out


# T223（docs/reviews/2026-11-30-t222-t223-design-codex-ruling.md）：启动期异常。
# 起点＝锚点留存 instances.json 里四个角色最早的 started_utc；终点＝锚点已核验的
# 部署完成时刻（本夹具里恰是 S）。落在 [起点, 终点) 的告警单列一项，不并入正式
# 窗口的统计。夹具缺省：四个角色 S-5 秒启动，manifest 锚点 S-3 秒，完成时刻＝S。
# 下面把两个运行器的登记提前到 S-20 秒、风控 S-6 秒（对账不动），四个角色的启动
# 时刻各不相同，"取最早的一个"才测得出来。


T223_HEALTH = "risk_health: missing; independent monitor unavailable"
T223_LEAD = {str(MAGICS[0]): 20, str(MAGICS[1]): 20, "risk": 6}


def t223_reject(magic, bar_close):
    """执行器 alert_reject 的消息形态：magic <n> <decision_id>：<闸门原因>。"""
    return f"magic {magic} XAUUSD|M15|{bar_close:%Y-%m-%dT%H:%M:%S}：{T223_HEALTH}"


def stagger_role_starts(f, lead):
    """角色登记的 started_utc 提前到 S 之前 lead 秒（键：magic 的字符串、risk、
    reconcile）。锚点留存副本与当前登记同步改，描述符里的哈希刷新。"""
    for path in (f.root / "retained/instances-0.json", f.live / "instances.json"):
        doc = get(path)
        for e in doc["instances"]:
            key = str(e["magic"]) if e["kind"] == "runner" else e["kind"]
            if key in lead:
                e["started_utc"] = iso(f.start - timedelta(seconds=lead[key]))
        put(path, doc)
    refresh(f, f.descriptor["anchor"]["instances_snapshot"])
    save_descriptor(f)


def t223_four_alerts(when):
    """2026-11-30 那四条的形态：两条 RISK_HEALTH、两条原因 risk_health 的
    RISK_REJECT（各带一个正式 magic）。"""
    bar_close = datetime.combine(when.date(), datetime.min.time())
    return [(when, "RISK_HEALTH", T223_HEALTH),
            (when, "RISK_REJECT", t223_reject(MAGICS[0], bar_close)),
            (when, "RISK_HEALTH", T223_HEALTH),
            (when, "RISK_REJECT", t223_reject(MAGICS[1], bar_close))]


def startup_line(out):
    return next(ln for ln in out.splitlines() if "启动期异常" in ln)


@pytest.mark.parametrize("seconds_before", [9, 2])
def test_t223_startup_rejections_before_anchor_fail_with_exit_one(tmp_path, seconds_before):
    """父提交红测。S-9 秒的四条在 manifest 锚点（S-3 秒）之前，原读取器第一道筛选
    就丢掉；S-2 秒的四条过了第一道、被正式窗口 [S,T] 的第二道筛掉。两种都必须
    返回 1，启动期一项列出两种告警各两条；演练次数不增加；不并入"窗口内异常"。"""
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    prepend_alerts(f, t223_four_alerts(f.start - timedelta(seconds=seconds_before)))
    out = assert_result(formal(tmp_path), 1)
    line = startup_line(out)
    assert line.startswith("[不满足]"), out
    assert line.count("RISK_HEALTH") == 2, line
    assert line.count("RISK_REJECT") == 2, line
    assert "换日禁入拒单×1" in out, out        # 启动段的 RISK_REJECT 不计演练
    assert "窗口内异常" not in out, out         # 单列一项


def test_t223_history_before_earliest_role_start_is_not_judged(tmp_path):
    # 早于最早角色启动时刻（S-20 秒）的历史行照旧只校验行格式：仍是 3。
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    old = f.start - timedelta(days=1)
    prepend_alerts(f, t223_four_alerts(f.start - timedelta(seconds=21)) + [
        (old, "RISK_HEALTH", T223_HEALTH),
        (old + timedelta(seconds=5), "RISK_REJECT",
         f"magic {drill_magic()} legacy forbidden_session（锚点前演练 magic）"),
    ])
    out = assert_result(formal(tmp_path), 3)
    assert startup_line(out).startswith("[满足]"), out


@pytest.mark.parametrize("offset, code", [(20, 1), (21, 3)])
def test_t223_start_boundary_is_closed_at_earliest_role_start(tmp_path, offset, code):
    # 恰在最早角色启动时刻（S-20 秒）的算启动期；再早一秒的是历史行。
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    prepend_alerts(f, [(f.start - timedelta(seconds=offset), "RISK_HEALTH", T223_HEALTH)])
    out = assert_result(formal(tmp_path), code)
    assert ("[不满足] 启动期异常" in out) is (code == 1), out
    assert out.count("RISK_HEALTH") == (1 if code == 1 else 0), out


def test_t223_alert_at_completion_belongs_to_the_window_only_once(tmp_path):
    # 正好落在终点（＝S）的告警归正式窗口那一段：启动期一项不计，"窗口内异常"里只出现一次。
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    prepend_alerts(f, [(f.start, "RISK_HEALTH", T223_HEALTH)])
    out = assert_result(formal(tmp_path), 1)
    assert startup_line(out).startswith("[满足]"), out
    window = next(ln for ln in out.splitlines() if ln.startswith("[不满足] 窗口内异常"))
    assert window.count("RISK_HEALTH") == 1, window


def test_t223_startup_alerts_stay_out_of_the_formal_window_view(tmp_path):
    # 只读层：正式窗口其它判定看到的告警集合不变（仍是窗口内那 4 条），
    # 多出来的只有启动期一项不满足。
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    prepend_alerts(f, t223_four_alerts(f.start - timedelta(seconds=9)))
    mod, ctx = raw_formal(f)
    assert len(ctx["alerts"]) == 4 and all(a.time >= f.start for a in ctx["alerts"])
    checks = mod.run_formal_accept(ctx)
    startup = [c for c in checks if "启动期异常" in c.name]
    assert len(startup) == 1 and startup[0].ok is False
    assert all(c.ok is True for c in checks if "启动期异常" not in c.name)


def test_t223_startup_start_comes_from_retained_anchor_registry(tmp_path):
    # 当前登记被后来的运行整体改写（四个角色的登记都晚于 S）也不影响：起点只取
    # 验过哈希的锚点留存副本。
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    append_run(f)
    prepend_alerts(f, t223_four_alerts(f.start - timedelta(seconds=9)))
    line = startup_line(assert_result(formal(tmp_path), 1))
    assert line.count("RISK_HEALTH") == 2 and line.count("RISK_REJECT") == 2, line


def test_t223_forbidden_session_reject_at_startup_is_neither_anomaly_nor_drill(tmp_path):
    # D97 的口径照旧：换日禁入拒单不算启动期异常；启动段也不贡献演练次数。
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    when = f.start - timedelta(seconds=9)
    prepend_alerts(f, [(when, "RISK_REJECT",
                        f"magic {MAGICS[0]} XAUUSD|M15|{when:%Y-%m-%dT%H:%M:%S}：forbidden_session 换日窗禁止开仓")])
    out = assert_result(formal(tmp_path), 3)
    assert startup_line(out).startswith("[满足]") and "RISK_REJECT" in startup_line(out), out
    assert "换日禁入拒单×1" in out, out


@pytest.mark.parametrize("kind, message, anomaly", [
    ("LOOP_EXIT", "risk 主循环连续 5 轮失败（synthetic）——写退出标记并以专用退出码 79 退出（T142）", True),
    ("STATE_CORRUPT", f"magic {MAGICS[0]} state_corrupt: 状态文件损坏——暂停开新仓", True),
    ("SUPERVISOR_REFUSED", "risk 部署树不干净：synthetic", True),
    ("HEARTBEAT_TIMEOUT", f"heartbeat-{MAGICS[0]}.json", False),          # 演练类
    ("RECOVERABLE_FAILURE", "risk 主循环已知可恢复异常（synthetic）——记录后继续", False),   # 记录类
])
def test_t223_startup_segment_follows_kind_and_existing_rules(tmp_path, kind, message, anomaly):
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    prepend_alerts(f, [(f.start - timedelta(seconds=9), kind, message)])
    out = assert_result(formal(tmp_path), 1 if anomaly else 3)
    assert startup_line(out).startswith("[不满足]" if anomaly else "[满足]"), out


@pytest.mark.parametrize("damage, code", [
    ("hash", "instances_snapshot.hash"), ("missing_file", "instances_snapshot.unreadable"),
    ("missing_role", "instances.roles"), ("bad_time", "instances.time")])
def test_t223_unverifiable_anchor_registry_is_invalid_evidence(tmp_path, damage, code):
    # 启动期的起点取自锚点留存登记：哈希不对、文件缺失、缺角色或时间格式不对 → 2。
    f = build_evidence(tmp_path)
    prepend_alerts(f, t223_four_alerts(f.start - timedelta(seconds=4)))
    p = tmp_path / "retained/instances-0.json"
    if damage == "hash":
        f.descriptor["anchor"]["instances_snapshot"]["sha256"] = "0" * 64
    elif damage == "missing_file":
        p.unlink()
    else:
        doc = get(p)
        if damage == "missing_role":
            doc["instances"] = [e for e in doc["instances"] if e["kind"] != "risk"]
        else:
            doc["instances"][0]["started_utc"] = "not a time"
        put(p, doc)
        refresh(f, f.descriptor["anchor"]["instances_snapshot"])
    save_descriptor(f)
    assert_result(formal(tmp_path), 2, code)


@pytest.mark.parametrize("kind, message, code", [
    ("UNCLASSIFIED_KIND", "synthetic failure", "alerts.unknown_kind"),
    ("SUPERVISOR_EVIDENCE", "seq=1 component=risk before copy failed: OSError", "evidence.retention_failed"),
    ("RISK_REJECT", "未写 magic 的拒单：risk_health", "alerts.unattributed"),
    ("RISK_REJECT", f"magic {drill_magic()} XAUUSD|H1|synthetic：risk_health: missing", "alerts.magic"),
])
def test_t223_malformed_startup_alert_is_invalid_evidence(tmp_path, kind, message, code):
    # 启动段里的行按窗口内同一套规则校验类型归属与 magic：核验不了 → 2
    # （最后一条是未声明的演练 magic）。
    f = build_evidence(tmp_path)
    prepend_alerts(f, [(f.start - timedelta(seconds=4), kind, message)])
    assert_result(formal(tmp_path), 2, code)


def test_t223_declared_drill_magic_reject_at_startup_is_classified_by_reason(tmp_path):
    # 声明了的演练 magic 出现在 RISK_REJECT 里合法（已有规则）；算不算启动期异常
    # 看原因：risk_health 就是，和正式 magic 一样。
    f = build_evidence(tmp_path)
    drill = drill_magic()
    f.descriptor["drill_magics"] = [drill]
    save_descriptor(f)
    when = f.start - timedelta(seconds=4)
    prepend_alerts(f, [(when, "RISK_REJECT", t223_reject(drill, when))])
    line = startup_line(assert_result(formal(tmp_path), 1))
    assert line.count("RISK_REJECT") == 1, line


def deploy_today(f):
    """把部署完成时刻挪到现在：正式窗口要到下一个交易日才开始（部署当天的形态）。"""
    claim = f.descriptor["anchor"]["deployment_claim"]
    p = f.root / "retained/deployment.txt"
    text = p.read_bytes().replace(iso(f.start).encode(), iso(f.now).encode())
    p.write_bytes(text)
    claim.update(completed_utc=iso(f.now), excerpt_sha256=hashlib.sha256(text).hexdigest())
    refresh(f, claim["source"])
    cal = get(f.root / "calendar.json")
    cal["days"] = [row for row in cal["days"] if row["date"] == str(f.now.date())]
    put(f.root / "calendar.json", cal)
    refresh(f, f.descriptor["calendar"])
    save_descriptor(f)


@pytest.mark.parametrize("clean", [True, False])
def test_t223_startup_item_is_reported_on_deployment_day(tmp_path, clean):
    # 部署当天正式窗口未开始：其余项照旧报 calendar.window_not_started，启动期一项
    # 照常输出；有启动期异常返回 1，没有则仍是 2。
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    deploy_today(f)
    if not clean:
        prepend_alerts(f, t223_four_alerts(f.now - timedelta(seconds=9)))
    out = assert_result(formal(tmp_path), 2 if clean else 1, "calendar.window_not_started")
    line = startup_line(out)
    assert line.startswith("[满足]" if clean else "[不满足]"), out
    if not clean:
        assert line.count("RISK_HEALTH") == 2 and line.count("RISK_REJECT") == 2, line


@pytest.mark.parametrize("victim, code", [
    ("instances_snapshot", "instances_snapshot.hash"), ("alerts_row", "alerts.row")])
def test_t223_unverifiable_evidence_on_deployment_day_is_still_two(tmp_path, victim, code):
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    deploy_today(f)
    prepend_alerts(f, t223_four_alerts(f.now - timedelta(seconds=9)))
    if victim == "instances_snapshot":
        f.descriptor["anchor"]["instances_snapshot"]["sha256"] = "0" * 64
        save_descriptor(f)
    else:
        with (f.live / "alerts.log").open("a", encoding="utf-8") as out:
            out.write("not a row\n")
    assert_result(formal(tmp_path), 2, code)


# ---- T223 独立评审（docs/reviews/2026-11-30-t223-review.md）之后补的用例：R1、S2、S5 ----


@pytest.mark.parametrize("state, code", [("missing", "alerts.unreadable"),
                                        ("empty", "calendar.window_not_started")])
def test_t223_alerts_log_absent_on_deployment_day_is_unreadable_not_satisfied(tmp_path, state, code):
    """评审 R1。alerts.log 只在写第一条告警时创建（monitor.append_alert 以追加方式打开，
    没有别的创建点）。部署当天它还不存在时，严格读取器报 alerts.unreadable、退出 2：
    既没有"窗口未开始"那一行，也看不到启动期这一项。行为保留（fail-closed），这里钉住。
    对照：文件在而内容为空，才按"没有告警"输出这一项。"""
    f = build_evidence(tmp_path)
    deploy_today(f)
    if state == "missing":
        (f.live / "alerts.log").unlink()
    else:
        (f.live / "alerts.log").write_text("", encoding="utf-8")
    out = assert_result(formal(tmp_path), 2, code)
    assert ("启动期异常" in out) is (state == "empty"), out
    assert ("calendar.window_not_started" in out) is (state == "empty"), out


@pytest.mark.parametrize("error, anomaly", [
    ("NotConnectedError", False),     # 连接类：按消息改判为记录类
    ("TimeoutError", True),           # 非连接类：照旧是异常
])
def test_t223_recorded_class_broker_unavailable_at_startup_is_not_anomaly(tmp_path, error, anomaly):
    """评审 S2（变异 M12）。"按消息改判为记录类的不算"在启动段同样成立：连接类
    BROKER_UNAVAILABLE 读到但不计；非连接类的照旧算启动期异常。"""
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    when = f.start - timedelta(seconds=9)
    prepend_alerts(f, [(when, "BROKER_UNAVAILABLE",
                        f"magic {MAGICS[0]} 券商持仓查询失败（{error}: synthetic）"
                        "——fail-closed：本轮不开新仓、不清空未决出场，状态原样保留")])
    out = assert_result(formal(tmp_path), 1 if anomaly else 3)
    assert ("[不满足] 启动期异常" in out) is anomaly, out
    assert f"{when} BROKER_UNAVAILABLE" in startup_line(out), out


@pytest.mark.parametrize("restart, non_trading, anomaly", [
    (None, False, True), ("risk", False, True), (None, True, True),
    ("reconcile", True, True), ("risk", True, False)])
def test_t223_rc78_exit_alert_in_startup_segment_follows_calendar_and_restart(restart, non_trading, anomaly):
    """评审 S2 的后半（变异 M12）。rc=78 退出告警落在启动段：交易日，或非交易日但没有
    同组件 600 秒内的 supervisor 重启行 → 算启动期异常；非交易日且有 → 记录类，不算。
    这形态在真实部署里几乎凑不出来（退出前要先连续断线 15 分钟，启动段只有几十秒），
    夹具里也凑不出"完成时刻在非交易日"，所以不经 CLI，直接给启动期这一项一份带重启行
    和日历的窗口。"""
    from mt5live.monitor import Alert
    mod = checker()
    saturday = datetime(2026, 11, 28, 23, 59, 50)             # 周六，完成时刻前 10 秒
    completed = datetime(2026, 11, 29, 0, 0, 0)
    rows = () if restart is None else (dict(
        utc=iso(completed + timedelta(seconds=5)), component=restart, reason_code="process_missing",
        old_pid=100, new_pid=300, deployment_sha=SHA),)
    window = mod.FormalWindow(
        SHA, {}, completed, completed + timedelta(hours=1), (), (), {}, restart_rows=rows,
        non_trading_days=frozenset({saturday.date()}) if non_trading else frozenset(),
        startup_bounds=(saturday - timedelta(seconds=10), completed))
    ctx = dict(formal_window=window, startup_alerts=[Alert(saturday, "DISCONNECTED", EXIT_78_MSG)])
    check = mod.formal_startup_anomalies(ctx)
    assert check.ok is (not anomaly), check.detail


@pytest.mark.parametrize("reason", [
    "risk_gate_error: KeyError: 'risk_health'",                 # 执行器的 risk_gate_error: <异常类型>: <异常文本>
    "forbidden_session 换日窗禁止开仓（探针备注 risk_health）",
])
def test_t223_reject_counts_only_when_risk_health_is_the_reason_code(tmp_path, reason):
    """评审 S5 的父提交红测。执行器 alert_reject 写的 RISK_REJECT 是
    "magic <n> <decision_id>：<原因>"，原因码是 decision_id 后面那个全角冒号之后的第一个词。
    risk_health 出现在消息别处——别的例外的异常文本、备注里——不算启动期异常；
    上一版是子串匹配，这两种都误判成 1。"""
    f = build_evidence(tmp_path)
    stagger_role_starts(f, T223_LEAD)
    when = f.start - timedelta(seconds=9)
    prepend_alerts(f, [(when, "RISK_REJECT",
                        f"magic {MAGICS[0]} XAUUSD|M15|{when:%Y-%m-%dT%H:%M:%S}：{reason}")])
    out = assert_result(formal(tmp_path), 3)
    assert startup_line(out).startswith("[满足]"), out
    assert "RISK_REJECT" in startup_line(out), out        # 读到但不计


T223_RISK_TEXT = '''version = 1
symbols = ["XAUUSD"]
max_lots_per_order = 0.50
max_positions_per_symbol = 3
max_usd_exposure = 100000.0
max_orders_per_minute = 6
daily_loss_cap_usd = 500.0
'''


def test_t223_real_gate_risk_health_rejection_is_recognized_by_its_reason_code(tmp_path):
    """评审 S5 的格式守卫：驱动真的 RiskGate（独立风控的心跳还没有）拒单，再由真的
    alert_reject 写 RISK_REJECT，检查器读回去必须认得出——原因码锚定不能漏掉生产端的
    真实字形，生产端一变这条就红。闸门在这一步之前不碰账户和行情，两者给 None。"""
    from mt5live.gate import RiskGate, alert_reject
    from mt5live.monitor import Alert, read_alerts
    from mt5live.riskproc import RiskProcess, load_risk_config
    from mt5data.sessions import load_session_policy
    live = tmp_path / "live"
    live.mkdir()
    (tmp_path / "sessions.toml").write_text(SESSIONS_TEXT, encoding="utf-8")
    (tmp_path / "risk.toml").write_text(T223_RISK_TEXT, encoding="utf-8")
    now = datetime(2026, 11, 30, 0, 0, 52)
    policy = load_session_policy(str(tmp_path / "sessions.toml"))
    process = RiskProcess(load_risk_config(str(tmp_path / "risk.toml")),
                          live_dir=str(live), session_policy=policy)
    gate = RiskGate(process, account=None, market=None, specs_path=str(tmp_path / "specs.json"),
                    live_dir=str(live), session_policy=policy, clock=lambda: now)
    verdict = gate.check_open("XAUUSD", "buy", 0.01, MAGICS[0], now=now)
    assert verdict.allowed is False and verdict.reason.startswith("risk_health: ")
    # 运行器的 decision_id 形态是 "{symbol}|{TF}|{bar_close_iso}"（runner.py）
    decision_id = f"XAUUSD|H1|{datetime(2026, 11, 30):%Y-%m-%dT%H:%M:%S}"
    alert_reject(str(live), MAGICS[0], decision_id, verdict.reason, now)
    alerts = read_alerts(str(live))
    assert [a.kind for a in alerts] == ["RISK_HEALTH", "RISK_REJECT"]
    mod = checker()
    assert [mod._startup_anomaly(a) for a in alerts] == [True, True]
    # 同一条消息，原因码换成 risk_gate_error、risk_health 只留在异常文本里 → 不算
    elsewhere = alerts[1].message.replace(verdict.reason, "risk_gate_error: KeyError: 'risk_health'")
    assert mod._startup_anomaly(Alert(now, "RISK_REJECT", elsewhere)) is False


# ================================================================ T227：角色日志与载体输出的归属
#
# docs/reviews/2026-11-30-t224-t228-codex-ruling.md A 节第 (5) 行、B 节；
# docs/reviews/2026-12-01-buyhold-removal-codex-ruling.md B 节末尾（单策略联验建议）。
#
# 正式读取器按已验哈希的登记链（初始登记、后续 launcher、supervisor 重启前后副本）里
# 各代角色的日志路径绑定 stdout 和 .err，不再扫目录、从正文猜角色；日志目录里不认识
# 的 .log（载体输出、未经部署入口起的手工运行器留下的日志）只记录（名字和 sha256）、
# 不当成角色证据、也不因此判无效。运行器的执行回报和订单子行带 [ISO] 时刻；部署树升级
# 前没有时刻的那些行仍是已知的无时刻元数据行。每条用例第一行标明它在父提交（c2254e5）
# 上应当是红还是绿（D118）：【父提交上红】或【改前改后都绿】。

CARRIER_NAME = "demo-carrier-20261130-060000.out.log"
REQUOTE_WARNING = ("市价单 Requote(10004) 网关重试耗尽仍被拒，执行器重试一次"
                   "（确定态未成交，重发安全）：交易被拒 [10004] 重新报价：Requote")
REJECTED_REASON = "order_rejected: retcode=10004: 交易被拒 [10004] 重新报价：Requote"


def carrier_text(magics):
    """demo_run.ps1 经载体任务启动时打印的那一类行：标题、[OK]/[i]、各角色的启动行、
    证据留存一段和 deploy_completed_utc——都没有时间戳，锚点证据的 sha256 只印在这里
    （部署记录要用）。照 scripts/demo_run.ps1 里 Write-Host 的字形写，内容是合成的。"""
    rows = ["== 演练启动前检查（阶段 F，蓝图 §7；模式 = Demo） ==",
            "  [OK] DEMO 保险丝源码语法检查通过",
            "  [OK] DEMO 保险丝/网关连通检查通过（demo，trade_mode=0）",
            "  [i] 不是全新启动（T225：恢复/重启路径）：<生产根>\\data\\live 里已有登记",
            *(f"启动 runner {m} -> runner-{m}-20261130-060000.log" for m in magics),
            "启动 risk account -> risk-account-20261130-060000.log",
            "启动 reconcile all -> reconcile-all-20261130-060000.log",
            *(f"  [OK] role-ready runner-{m}" for m in magics),
            "  [OK] role-ready risk（risk_cycle_ok）",
            "  [OK] role-ready reconcile（reconcile_clean=True）",
            "== 证据留存（T180：formal_descriptor.py 的锚点输入） ==",
            "  run-1/manifest.json    sha256=" + "0" * 64,
            "deploy_completed_utc=2026-11-30T06:00:00.1234567Z"]
    return "\n".join(rows) + "\n"


def runner_stamp(t):
    """运行器自己的时间戳写法（scripts/live_runner.py 的 now_utc().isoformat()，naive）。"""
    return t.replace(tzinfo=None).isoformat()


def timed_execution_lines(stamp, action, net_before, net_after, orders, error=None):
    """被测版本 scripts/live_runner.py 打印的执行回报和订单子行：行首 [ISO] 时刻，其后
    保持原来的缩进、原因、部分成交标注。生产端由 tests/test_t222_startup_readiness.py 里
    驱动真实主循环的用例钉住；这里照同一字形写进检查器的夹具。"""
    rows = [f"[{stamp}]     执行 {action}：net {net_before} → {net_after}，{len(orders)} 笔请求"
            + (f"（{error}）" if error else "")]
    rows += [f"[{stamp}]       {kind} ticket={ticket} vol={filled}/{requested} price={price}"
             + (" [部分成交]" if partial else "")
             for kind, ticket, filled, requested, price, partial in orders]
    return rows


def append_runner_lines(f, magic, rows):
    with (f.logs / f"runner-{magic}.log").open("a", encoding="utf-8") as out:
        out.write("".join(row + "\n" for row in rows))


def test_t227_carrier_output_timed_reports_and_stdout_warning_keep_three(tmp_path):
    """【父提交上红】日志目录里同时有：载体输出（demo_run.ps1 经载体任务启动时打印的、
    没有时间戳的那些行）、被测版本运行器的执行回报和订单子行（带时刻、带原因、带
    部分成交）、问题 B 的那条 WARNING（经运行器入口的 handler 写到 stdout）。完整健康的
    证据仍是 3；载体文件被记成未绑定日志（名字和 sha256）。父提交扫目录读到载体标题，
    判 logs.missing_event_time 退出 2。"""
    f = build_evidence(tmp_path)
    (f.logs / CARRIER_NAME).write_text(carrier_text(MAGICS), encoding="utf-8")
    at = f.start + timedelta(hours=10, seconds=6)
    append_runner_lines(f, MAGICS[0], [
        *timed_execution_lines(runner_stamp(at), "open", 0.0, 0.01,
                               [("open", 5001, 0.01, 0.01, 4000.4, False)]),
        *timed_execution_lines(runner_stamp(at + timedelta(minutes=15)), "open", 0.01, 0.02,
                               [("open", 5002, 0.01, 0.02, 4001.1, True)],
                               error="broker_order_pending: request accepted but fill not confirmed"),
        f"[{runner_stamp(at + timedelta(minutes=30))}] WARNING {REQUOTE_WARNING}"])
    out = assert_result(formal(tmp_path), 3, "mechanical_checks_passed=true")
    digest = hashlib.sha256((f.logs / CARRIER_NAME).read_bytes()).hexdigest()   # 文件的实际字节
    assert f"unbound_logs={CARRIER_NAME} sha256={digest}" in out, out
    assert "logs.missing_event_time" not in out and "窗口内异常" not in out


def test_t227_untimed_rejection_line_with_its_alert_is_one_not_invalid(tmp_path):
    """【父提交上红】部署树升级前的运行器打印的 `    执行 rejected：…（原因）` 没有
    时间戳。它是已知的无时刻元数据行，不是证据无效；真实窗口里的拒单由它的
    ORDER_REJECTED 告警判成窗口内异常（退出 1）。父提交把这行判成 logs.missing_event_time
    退出 2。"""
    f = build_evidence(tmp_path)
    when = f.start + timedelta(hours=10, seconds=8)
    append_runner_lines(f, MAGICS[0], [f"    执行 rejected：net 0.0 → 0.0，0 笔请求（{REJECTED_REASON}）"])
    add_alerts(f, [(when, "ORDER_REJECTED",
                    f"magic {MAGICS[0]} XAUUSD|M15|{iso(f.start + timedelta(hours=9, minutes=45))} "
                    "订单被服务器确定拒绝：retcode=10004 重新报价（Requote）——订单确定未成交，"
                    "本轮作罢不重试，下一 bar 重新决策")])
    out = assert_result(formal(tmp_path), 1, "ORDER_REJECTED")
    assert "logs.missing_event_time" not in out and "invalid_evidence" not in out


def test_t227_timed_rejection_line_with_its_alert_is_one(tmp_path):
    """【父提交上红——红在同一个目录里的载体输出】被测版本的拒单行带时刻：它和它的
    ORDER_REJECTED 告警一起仍是 1，不是 2；原因里的方括号、全角冒号都不影响解析。"""
    f = build_evidence(tmp_path)
    (f.logs / CARRIER_NAME).write_text(carrier_text(MAGICS), encoding="utf-8")
    when = f.start + timedelta(hours=10, seconds=8)
    append_runner_lines(f, MAGICS[0], timed_execution_lines(
        runner_stamp(when), "rejected", 0.0, 0.0, [], error=REJECTED_REASON))
    add_alerts(f, [(when, "ORDER_REJECTED",
                    f"magic {MAGICS[0]} XAUUSD|M15|{iso(f.start + timedelta(hours=9, minutes=45))} "
                    "订单被服务器确定拒绝：retcode=10004 重新报价（Requote）——订单确定未成交，"
                    "本轮作罢不重试，下一 bar 重新决策")])
    out = assert_result(formal(tmp_path), 1, "ORDER_REJECTED")
    assert "invalid_evidence" not in out


@pytest.mark.parametrize("reason", [
    # 现行生产者的字形：后面紧跟"['…']（"，没有 决策 <id>： 的形
    "execution_unknown_pending: execution journal 存在未决决策 ['XAUUSD|M15|{bar}']（发送后崩溃/回报未知，"
    "重启核对尚未裁决）——暂停开新仓（平仓不受影响），直到核对裁决或仲裁",
    # 评审 S1（变异 B1）：原因文本里凑出"决策 <不是 bar 的词>："的形——只认锚定行首才不会
    # 把它当决策行去解析；不锚定的 re.search 取得到它，_bar_close_key 认不出，报 logs.decision
    "journal 未决决策 not-a-bar：尚未裁决",
])
def test_t227_execution_report_naming_a_decision_is_not_a_decision_line(tmp_path, reason):
    """【父提交上红】带时刻的执行回报，原因文本里有"决策 "这几个字。
    父版本的检查器因为行里有"决策 "就把执行回报当成决策行去解析（子串门 +
    re.search），解析不出合法的 decision_id，报 logs.decision 退出 2。检查器只把行首是
    时刻、紧接着"决策 <id>："的行当决策行；回报本身不是异常，这条是 3。"""
    f = build_evidence(tmp_path)
    at = f.start + timedelta(hours=12)
    append_runner_lines(f, MAGICS[0], timed_execution_lines(
        runner_stamp(at), "blocked_execution_unknown", 0.01, 0.01, [],
        error=reason.format(bar=iso(f.start + timedelta(hours=11)))))
    assert_result(formal(tmp_path), 3, "mechanical_checks_passed=true")


def test_t227_deal_attribution_reads_decision_lines_only(tmp_path):
    """【父提交上红】评审 S1：成交归因（check_deal_attribution）只从决策行取
    decision_id——行首是时刻、紧接着"决策 <id>："的行，和正式读取器同一个正则。
    T227 之后带时刻的执行回报进了窗内日志行；它的原因文本里有"决策 <合法 bar>："时，
    不锚定的 re.search 会把这笔没有对应决策的开仓"归因"过去（父提交上 ok=True）。
    这里只留台账之外的这一条路径：orders 里没有开仓请求，日志里只有那条执行回报。"""
    f = build_evidence(tmp_path)
    mod, ctx = raw_formal(f)
    deal = next(d for d in ctx["deals"] if d.get("entry") == "in")
    at = deal["_t"]
    decision_id = f"XAUUSD|M15|{deal['comment']}"        # fill_open 的归因键 = decision_bar
    ctx["orders"] = []
    ctx["logs"] = [mod.LogFile(f"runner-{MAGICS[0]}.log", [
        *timed_execution_lines(runner_stamp(at), "blocked_execution_unknown", 0.0, 0.0, [],
                               error=f"journal 未决决策 {decision_id}：尚未裁决")],
        MAGICS[0], "runner", at, at, ctx["now"])]
    check = mod.check_deal_attribution(ctx, at.date())
    assert check.ok is False and "无对应决策" in check.detail, check.detail
    # 对照：真正的决策行（同一行形，正文以"决策 "开头）照旧能把这笔成交归因
    ctx["logs"][0].lines.insert(0, f"[{runner_stamp(at)}] 决策 {decision_id}：signal=1")
    assert mod.check_deal_attribution(ctx, at.date()).ok is True


def test_t227_registered_role_stderr_with_content_is_one(tmp_path):
    """【改前改后都绿】登记里风控那份日志的 .err 有内容：角色 stderr 输出仍是窗口内
    异常（1），文件名照登记的日志路径加 .err。"""
    f = build_evidence(tmp_path)
    name = "risk.log.err"
    (f.logs / name).write_text("CRITICAL:root:MT5 deadline call=terminal_info duration=31.002s rc=75\n",
                               encoding="utf-8")
    out = assert_result(formal(tmp_path), 1, "窗口内异常")
    assert f"stderr 输出 {name}" in out


def test_t227_missing_registered_role_log_is_invalid_evidence(tmp_path):
    """【父提交上红】登记链里风控的日志文件不在日志目录里：证据不全，退出 2
    （logs.registered_missing）。父提交只扫目录，找不到它只会让存活判据不满足（1）。"""
    f = build_evidence(tmp_path)
    (f.logs / "risk.log").unlink()
    assert_result(formal(tmp_path), 2, "logs.registered_missing")


def test_t227_registered_log_claiming_another_role_is_invalid_evidence(tmp_path):
    """【父提交上红】登记把 runner-902601.log 绑给 902601，文件里的启动行却写
    magic=902602：归属冲突，退出 2（logs.attribution）。父提交按正文猜角色、不比对登记，
    只是把它算到 902602 名下（902601 没有运行器日志证据，退出 1），不报冲突。"""
    f = build_evidence(tmp_path)
    p = f.logs / f"runner-{MAGICS[0]}.log"
    p.write_text(p.read_text(encoding="utf-8").replace(f"magic={MAGICS[0]}", f"magic={MAGICS[1]}"),
                 encoding="utf-8")
    assert_result(formal(tmp_path), 2, "logs.attribution")


def test_t227_two_roles_bound_to_one_log_in_a_restart_copy_is_invalid_evidence(tmp_path):
    """【父提交上红】supervisor 重启后的登记副本把运行器和风控绑到同一份 stdout：归属
    冲突，退出 2。父提交不按登记绑定，看不到这一层（3）。"""
    f = build_evidence(tmp_path)
    append_restart(f, component=str(MAGICS[0]))
    after = get(f.root / "retained/restart-1-after.json")
    runner = next(e for e in after["instances"] if e["kind"] == "runner" and e["magic"] == MAGICS[0])
    risk = next(e for e in after["instances"] if e["kind"] == "risk")
    runner["log"] = risk["log"]
    put(f.root / "retained/restart-1-after.json", after)
    put(f.live / "instances.json", after)          # 当前登记与链末一致
    refresh(f, f.descriptor["restart_bindings"][-1]["after_instances"])
    save_descriptor(f)
    assert_result(formal(tmp_path), 2, "logs.attribution")


def test_t227_unknown_untimed_line_in_a_role_log_is_still_invalid(tmp_path):
    """【改前改后都绿】角色日志里未知的无时间戳行仍退出 2（logs.missing_event_time）：
    允许的无时刻行只有启动头、身份锁和执行回报那几种。"""
    f = build_evidence(tmp_path)
    append_runner_lines(f, MAGICS[0], ["    某个新格式 xyz"])
    assert_result(formal(tmp_path), 2, "logs.missing_event_time")


def test_t227_unregistered_log_cannot_supply_runner_evidence(tmp_path):
    """【父提交上红】目录里一份不在登记链上的 .log，正文和运行器日志一模一样（启动行、
    带时刻的存活行）——比如未经部署入口手工起的运行器留下的；真正的 runner-902602.log
    只剩启动头。父版本按正文把它当成 902602 的运行器日志（3）；按登记绑定之后它补不了
    角色证据，退出 1。"""
    f = build_evidence(tmp_path)
    magic = MAGICS[1]
    (f.logs / f"runner-{magic}.log").write_text(
        f"mt5live 启动：XAUUSD M15 magic={magic} strategy=synthetic [LIVE]\n", encoding="utf-8")
    dates = sorted(f.trading)
    (f.logs / CARRIER_NAME).write_text(
        f"mt5live 启动：XAUUSD M15 magic={magic} strategy=synthetic [LIVE]\n"
        + "".join(f"[{d}T00:00:00] 运行器存活\n" for d in dates), encoding="utf-8")
    out = assert_result(formal(tmp_path), 1, str(magic))
    assert f"unbound_logs={CARRIER_NAME}" in out


# ---- 单策略入口（U16 之后现行部署：一个运行器 902610、风控、对账）。
# 裁决说"当前实现已支持的单策略正例不能充作 D118 的父提交红测"：这四条在父提交上
# 本来就可能已经是这样，如实记录，不算红测。

SINGLE = [902610]


def test_t227_single_strategy_complete_material_returns_three(tmp_path):
    """【改前改后都绿（父提交上如实记录）】单策略三角色的完整材料退出 3。"""
    build_evidence(tmp_path, magics=SINGLE)
    assert_result(formal(tmp_path), 3, "mechanical_checks_passed=true")


def test_t227_single_strategy_with_old_magic_deals_is_invalid(tmp_path):
    """【改前改后都绿（父提交上如实记录）】证据根里混进旧 magic 902501 的成交流水
    deals-902501.jsonl：按文件名里的 magic 就拒绝，退出 2（deals.magic）。"""
    f = build_evidence(tmp_path, magics=SINGLE)
    lines(f.live / "deals-902501.jsonl", [dict(
        ts=iso(f.start + timedelta(hours=10)), magic=902501, ticket=99, event="fill_open",
        price=4000.4, side="buy", volume=.01, reason=None, decision_bar=iso(f.start + timedelta(hours=9, minutes=45)))])
    assert_result(formal(tmp_path), 2, "deals.magic")


def test_t227_single_strategy_missing_one_ack_is_one(tmp_path):
    """【改前改后都绿（父提交上如实记录）】两轮全平里少一轮 902610 的 ack：退出 1
    （完整轮 1，<2）。"""
    f = build_evidence(tmp_path, magics=SINGLE)
    (f.live / "drill-archive/synthetic-1" / f"flatten.ack-{SINGLE[0]}").unlink()
    out = assert_result(formal(tmp_path), 1, "完整轮 1")
    assert f"缺 magic [{SINGLE[0]}]" in out


def test_t227_single_strategy_missing_tp_sample_is_one(tmp_path):
    """【改前改后都绿（父提交上如实记录）】SL 和 TP 两种样本缺 TP：退出 1（TP 样本 0 笔）。"""
    f = build_evidence(tmp_path, magics=SINGLE)
    path = f.live / f"deals-{SINGLE[0]}.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    lines(path, [r for r in rows if r.get("reason") != "TP"])
    assert_result(formal(tmp_path), 1, "TP 样本 0 笔")
