"""T251：supervisor 在"三角色同时死亡"后的完整周期端到端（只加测试，不改 src/scripts）。

12-01 20:01 的事故形状（docs/ops/phase-f-log.md §36）：一个运行的全部角色进程同时被
外部结束；旧候选 ed0f1f3 的 supervisor 在下一个周期判定三角色 process_missing，写
halt.json（risk_lost，owner supervisor），把三角色全部经真实进程拉起，restart_cap 各
记 1 次，alerts.log 新增 RISK_HALT 与 SUPERVISOR unhealthy。codex 12-01 T245 设计
裁决指出：这一"合法 Demo 身份路径 + 三角色同死 + 完整 supervisor 周期"的形状在新
候选代码上只有等价性分析，没有单项端到端实证。这条用例把它钉住。

除了角色本身是假的（不连终端、不交易：每拍写一次心跳和一行日志，停机文件出现或主人
进程消失即自退，心跳原子替换、共享冲突重试），其余全部走真路径：

- 真部署树：临时目录里的单提交 git 仓库，detached 在固定 SHA、整树干净，树内的
  config/risk.toml 就是 HEAD 跟踪的 blob（T224/T226 身份）；配置、数据、日志目录都在树外；
  假角色源码在 tests/fake_roles/_t251_fake_role.py，按字节写进树里的三个入口脚本；
- 真登记：instances.json 是生产形状（pid、创建时刻取自真实进程表、argv、
  deployment_sha、日志在 log_dir 下）；
- 真周期：scripts/live_supervisor.py 的 supervise() 用真 verify_deployment（git
  rev-parse/symbolic-ref/status/ls-tree、风控配置身份、Demo 网关、会话策略）与真时钟；
- 真生命周期：三角色经夹具自己启动并持有的进程树、由与 supervisor 同一套
  terminate_verified_tree（先核身份、按创建时刻绑定句柄、子先父后）结束；supervisor
  经 WindowsProcesses.launch（CREATE_NO_WINDOW，env 带 MT5_DEPLOYMENT_SHA 与
  MT5_LIVE_DIR）真的把三个假角色重新拉起并重写登记。

确定性：结果不靠 sleep 碰时序——"就绪/已死"都是对明确条件的有界等待（心跳 pid 属于
登记进程树、SHA 一致、心跳与日志新鲜；整树缺席且启动器不在进程表），超时即带现场
失败；pytest 进程不在时假角色自退（T239b 之后夹具的写法）；收尾只碰本次启动并登记
过的假角色，仍有残留即失败。

断言面（任务书第 1-5 步）：
1. 身份核验通过：真 verify_deployment 不拒绝。先有一轮健康基线（周期 0）证明同一
   登记在角色活着时被核验通过、无重启、无 halt；三角色全缺的一轮（周期 1）同样不
   拒绝——整树缺席核验不误拒，判定是 process_missing 不是 refusal；
2. halt.json（reason=risk_lost、owner=supervisor、token 归属 supervisor）与
   RISK_HALT + SUPERVISOR 两行告警；三角色各记 1 次重启（上限 10 分钟 3 次，无人被闩）；
3. 经真实进程重建三角色：新 PID、新创建时刻，kind/magic/mode/argv/deployment_sha/
   deployment_dir/data_dir 不变，日志换成 supervisor 命名的新文件（仍在 log_dir 下）；
4. 重建后角色就绪（心跳 pid 在新进程树内、SHA 一致、时间新鲜，日志新鲜）；
   supervisor-state.json（restart_cap 计数、全量 clean 判决、undeterminable=0）、
   ops-restarts.jsonl（3 行 process_missing，old/new pid、SHA、utc 与 restart_cap
   一致）、alerts.log、evidence/instances 留痕（3 行索引，副本字节与摘要相符）齐全；
5. 再跑一个周期：健康（无新重启、无新告警、登记与 journal 与证据索引逐字节不变、
   无人被闩）、restart_cap 仍各 1 次、halt 原样仍在（连续健康未满 5 分钟，按既有
   规则本轮不清除）。
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from tests.test_t110_supervisor import load_supervisor

pytestmark = pytest.mark.skipif(sys.platform != "win32",
                                reason="Windows 进程表（Get-CimInstance）与验证式结束")

ROOT = Path(__file__).resolve().parents[1]
MAGIC = 777
READY_TIMEOUT_S = 30          # 假角色首拍心跳/日志就出现的上界（条件等待，非时序假设）
GONE_TIMEOUT_S = 20

# 假角色源码在 tests/fake_roles/_t251_fake_role.py（与 _t222_fake_role.py 同目录同写法）：
# 角色由入口脚本名决定，行为只依赖环境变量与 --data-dir/--config，不 import 部署树外的
# 任何模块。用例按字节把它写进部署树的三个入口脚本；不作为内联子进程源码字符串放在
# 本文件里——tests/test_t209_terminal_guard.py 把"带 import 且加载入口脚本名"的这类
# 字符串一律按可能触达真实终端探针处理（CI #651 红），除非源码自带 TERMINAL_PROBE，
# 而假角色根本不碰网关，不该为过守卫去写探针字样。
FAKE_ROLE = ROOT / "tests" / "fake_roles" / "_t251_fake_role.py"


def build_deployment(tmp_path):
    """合法 Demo 身份路径的部署：角色脚本就是假角色源码；部署树是单提交、detached、
    干净的 git 仓库；risk 配置发布在树内（config/risk.toml，HEAD 跟踪的那份）。"""
    mod = load_supervisor()
    dep = tmp_path / "deployment"
    scripts = dep / "scripts"
    scripts.mkdir(parents=True)
    for name in ("live_runner.py", "risk_process.py", "live_reconcile.py"):
        (scripts / name).write_text(FAKE_ROLE.read_text(encoding="utf-8"), encoding="utf-8")
    risk = dep / "config" / "risk.toml"
    risk.parent.mkdir()
    shutil.copyfile(ROOT / "config" / "risk-demo.toml", risk)

    def git(*args):
        return subprocess.run(["git", "-C", str(dep), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    git("add", "scripts", "config")
    git("-c", "user.name=T251 fixture", "-c", "user.email=t251@example.invalid",
        "commit", "-qm", "offline fake deployment")
    sha = git("rev-parse", "HEAD")
    git("checkout", "--detach", "-q", sha)

    configs = tmp_path / "configs"
    configs.mkdir()
    (configs / "one.toml").write_text(
        'symbol="XAUUSD"\ntimeframe="M15"\nstrategy="tests.fakes_live:ClosingSignal"\n'
        f"magic={MAGIC}\nlookback_bars=30\nvolume_lots=0.01\n", encoding="utf-8")
    data = tmp_path / "data"
    (data / "live").mkdir(parents=True)
    gateway = tmp_path / "gateway.json"
    gateway.write_text('{"allow_live_trading": false}', encoding="utf-8")
    sessions = tmp_path / "sessions.toml"
    sessions.write_text((ROOT / "config" / "sessions.toml").read_text(encoding="utf-8"),
                        encoding="utf-8")
    spread = tmp_path / "spread.json"
    spread.write_text("{}", encoding="utf-8")
    cfg = mod.Deployment(str(dep), sha, str(data), str(configs), sys.executable,
                         str(gateway), str(risk), str(sessions), str(spread),
                         str(tmp_path / "logs"))
    return mod, cfg, data / "live"


def key_of(entry):
    """登记项的角色键（supervisor 的 components() 口径）。"""
    return str(entry["magic"]) if entry["kind"] == "runner" else entry["kind"]


def launch_roles(mod, cfg, live, backend):
    """生产形状的三个假角色：夹具自己 Popen（持有进程对象），pid 与创建时刻取自真实
    进程表；stdout/stderr 与生产一样重定向到 log_dir 下的日志文件。"""
    procs, drafts = {}, []
    for key, role in mod.components(cfg).items():
        argv = mod.command(cfg, role)
        log = Path(cfg.log_dir) / f"{role['kind']}-{key}-initial.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "ab") as out, open(str(log) + ".err", "ab") as err:
            procs[key] = subprocess.Popen(
                argv, cwd=cfg.directory, stdout=out, stderr=err,
                env={**os.environ, "MT5_DEPLOYMENT_SHA": cfg.sha,
                     "MT5_LIVE_DIR": str(live), "PYTHONUNBUFFERED": "1"},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        drafts.append((key, role, argv, log))
    table = backend.snapshot()
    entries = []
    for key, role, argv, log in drafts:
        row = table[procs[key].pid]
        entries.append(dict(pid=procs[key].pid, started_utc=row["started_utc"],
                            kind=role["kind"], magic=role.get("magic"), mode="Demo",
                            argv=list(argv), log=str(log), deployment_sha=cfg.sha,
                            deployment_dir=cfg.directory, data_dir=cfg.data_dir))
    (live / "instances.json").write_text(
        json.dumps({"schema_version": 1, "instances": entries}), encoding="utf-8")
    return procs, entries


def _tail(path, limit=400):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")[-limit:]
    except OSError:
        return "<无日志>"


def await_ready(mod, backend, cfg, live, entries, what, timeout_s=READY_TIMEOUT_S):
    """有界等待"角色就绪"：心跳里的 pid 在登记进程树内、SHA 一致、runner_alive、
    心跳与日志都新鲜。条件不满足就带着现场失败——不靠 sleep 碰时序。"""
    deadline = time.monotonic() + timeout_s
    while True:
        table = backend.snapshot()
        bad = {}
        for entry in entries:
            key = key_of(entry)
            try:
                beat = json.loads((live / f"heartbeat-{key}.json").read_text(encoding="utf-8"))
                try:
                    tree = mod.verified_tree(entry, table, entry["argv"])
                except Exception as exc:              # 核验异常也按"未就绪"收集，保留诊断
                    bad[key] = f"verified_tree {type(exc).__name__}: {exc}"
                    continue
                tree_pids = {item["pid"] for item in tree}
                beat_age = (datetime.now(timezone.utc)
                            - datetime.fromisoformat(beat["ts"])).total_seconds()
                log_age = time.time() - os.stat(entry["log"]).st_mtime
                if not (beat.get("runner_alive") is True
                        and beat.get("deployment_sha") == cfg.sha
                        and beat.get("pid") in tree_pids and 0 <= beat_age <= 60
                        and -2 <= log_age <= 60):
                    bad[key] = dict(beat=beat, tree=sorted(tree_pids), log_age=round(log_age, 1))
            except (OSError, ValueError, KeyError) as exc:
                bad[key] = f"{type(exc).__name__}: {exc}"
        if not bad:
            return
        if time.monotonic() > deadline:
            logs = {key_of(e): _tail(e["log"]) for e in entries}
            pytest.fail(f"{what}: 角色未就绪 {bad}；日志尾={logs}；登记={entries}")
        time.sleep(0.3)


def end_all_roles(mod, backend, entries, procs):
    """事故形状：三角色同时被结束。只经夹具自己启动并持有进程对象的假角色树、由与
    supervisor 同一套验证式结束（先核身份、按创建时刻绑定句柄、子先父后）完成。"""
    for entry in entries:
        proc = procs[key_of(entry)]
        assert proc.poll() is None, "假角色在结束前就自己退了：测试前提不成立"
        mod.terminate_verified_tree(entry, backend, entry["argv"])
        proc.wait(timeout=15)
        assert proc.poll() is not None, "被结束的假角色启动器没有真正退出"


def await_all_gone(mod, backend, entries, timeout_s=GONE_TIMEOUT_S):
    """有界等待"三角色整树缺席"：启动器不在进程表、verified_tree 为空（残留的控制台
    宿主由 supervisor 自己豁免；若身份核验反而报活树，那是没死干净，带现场失败）。"""
    deadline = time.monotonic() + timeout_s
    while True:
        table = backend.snapshot()
        alive = {}
        for entry in entries:
            try:
                tree = mod.verified_tree(entry, table, entry["argv"])
            except Exception as exc:              # 任何核验异常都说明"没死干净"
                alive[key_of(entry)] = f"{type(exc).__name__}: {exc}"
                continue
            if tree or entry["pid"] in table:
                alive[key_of(entry)] = [item["pid"] for item in tree]
        if not alive:
            return
        if time.monotonic() > deadline:
            pytest.fail(f"三角色没有死干净：{alive}")
        time.sleep(0.3)


def journal_rows(live):
    path = live / "ops-restarts.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def alert_rows(live):
    path = live / "alerts.log"
    if not path.exists():
        return []
    return [line.split("\t", 2) for line in path.read_text(encoding="utf-8").splitlines() if line]


def stop_fake_roles(mod, backend, live, procs, entries):
    """收尾只碰本次启动并登记过的假角色：写停机文件（假角色 0.2 s 拍内自退）→ 等登记
    的启动器离开进程表 → 仍不走的那几棵（有定义的假角色树）经验证式结束。返回残留。"""
    stop = Path(os.environ["T251_FAKE_STOP"])
    stop.write_text("stop", encoding="utf-8")
    known = {entry["pid"]: entry for entry in entries}
    try:
        registry = json.loads((live / "instances.json").read_text(encoding="utf-8"))["instances"]
        known.update({entry["pid"]: entry for entry in registry})
    except (OSError, ValueError):
        pass                                     # 周期没跑成登记就是初始那一份
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        table = backend.snapshot()
        if all(pid not in table for pid in known):
            break
        time.sleep(0.3)
    leftover = []
    for pid, entry in known.items():
        proc = next((p for p in procs.values() if p.pid == pid), None)
        if proc is not None and proc.poll() is None:
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        try:
            mod.terminate_verified_tree(entry, backend, entry["argv"])
        except Exception:                        # 收尾尽力而为；残留如实上报
            pass
        if entry["pid"] in backend.snapshot():
            leftover.append(pid)
    return leftover


def test_supervisor_completes_a_full_cycle_after_all_three_roles_die_at_once(tmp_path, monkeypatch):
    mod, cfg, live = build_deployment(tmp_path)
    assert mod.RESTART_CAP == 3 and mod.RESTART_WINDOW_S == 600      # 上限 10 分钟 3 次
    monkeypatch.setenv("T251_FAKE_STOP", str(tmp_path / "stop-fake-roles"))
    monkeypatch.setenv("T251_FAKE_OWNER_PID", str(os.getpid()))
    monkeypatch.setenv("PYTHONUTF8", "1")
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    backend = mod.WindowsProcesses()
    procs, entries = launch_roles(mod, cfg, live, backend)
    role_keys = list(mod.components(cfg))            # ["777", "risk", "reconcile"]（角色序）
    initial = {key_of(e): e for e in entries}
    leftovers = []
    try:
        await_ready(mod, backend, cfg, live, entries, "初始三角色")

        # ---- 周期 0：健康基线。同一套真身份核验在角色活着时通过；无重启、无 halt。----
        baseline = mod.supervise(cfg, backend)
        assert baseline["refused"] is False, baseline.get("reason")
        assert baseline["restarted"] == [] and baseline["restart_latched"] == []
        assert not (live / "halt.json").exists()
        assert not (live / "ops-restarts.jsonl").exists()
        assert alert_rows(live) == []

        # ---- 事故：三个角色同时被结束（只碰夹具自己启动并持有的假角色）。----
        end_all_roles(mod, backend, entries, procs)
        await_all_gone(mod, backend, entries)

        # ---- 周期 1：三角色全缺后的完整周期（任务书第 1-4 步）。----
        result = mod.supervise(cfg, backend)
        # 1. 身份核验通过、三角色全部识别为缺失：不是 refusal，是三次 process_missing。
        assert result["refused"] is False, result.get("reason")
        assert result["restarted"] == role_keys
        assert result["deferred"] == [] and "undeterminable" not in result
        assert result["evidence_failures"] == [] and result["restart_latched"] == []
        # 2. halt 与告警。
        halt = json.loads((live / "halt.json").read_text(encoding="utf-8"))
        assert halt["reason"] == "risk_lost" and halt["owner"] == "supervisor"
        assert isinstance(halt["token"], str) and len(halt["token"]) == 32
        rows = alert_rows(live)
        assert [kind for _, kind, _ in rows] == ["RISK_HALT", "SUPERVISOR"]
        assert "supervisor halt: risk_lost" in rows[0][2]
        assert "process_missing" in rows[1][2] and "777" in rows[1][2] \
            and "risk" in rows[1][2] and "reconcile" in rows[1][2]
        # 3. 经真实进程重建：登记换新 PID 与新创建时刻，身份与部署绑定逐字段不变。
        relaunched = {key_of(e): e
                      for e in json.loads((live / "instances.json").read_text(encoding="utf-8"))["instances"]}
        assert sorted(relaunched) == sorted(role_keys)
        for key in role_keys:
            old, new = initial[key], relaunched[key]
            assert new["pid"] != old["pid"]
            assert (datetime.fromisoformat(new["started_utc"])
                    > datetime.fromisoformat(old["started_utc"]))
            for field in ("kind", "magic", "mode", "argv", "deployment_sha",
                          "deployment_dir", "data_dir"):
                assert new[field] == old[field], (key, field)
            assert Path(new["log"]).parent == Path(cfg.log_dir)
            assert new["log"] != old["log"]
        # 4. 留痕：journal、restart_cap、状态文件、证据索引。
        journal = journal_rows(live)
        assert [row["component"] for row in journal] == role_keys
        state = json.loads((live / "supervisor-state.json").read_text(encoding="utf-8"))
        cap = state["restart_cap"]
        assert cap["sha"] == cfg.sha
        for row, key in zip(journal, role_keys):
            assert row["reason_code"] == "process_missing"
            assert row["old_pid"] == initial[key]["pid"]
            assert row["new_pid"] == relaunched[key]["pid"]
            assert row["deployment_sha"] == cfg.sha
            assert cap["roles"][key]["restarts"] == [row["utc"]]     # 各记 1 次，与 journal 同时刻
            assert "latched_since" not in cap["roles"][key]           # 无人被闩
            assert "suppressed_since" not in cap["roles"][key]
        assert state["healthy_since"] is None and state["undeterminable"] == 0
        assert set(state["clean"]) == {"fingerprint", "at"}           # 重启轮的全量 clean 判决
        index_path = live / "evidence" / "instances" / "index.jsonl"
        index = [json.loads(line) for line in index_path.read_text(encoding="utf-8").splitlines()
                 if line.strip()]
        assert [row["seq"] for row in index] == [1, 2, 3]
        for row in index:
            for side in ("before_instances", "after_instances"):
                copy = live / row[side]["path"]
                assert copy.is_file()
                assert hashlib.sha256(copy.read_bytes()).hexdigest() == row[side]["sha256"]

        # ---- 重建后角色就绪（心跳 pid 在新树内、SHA 一致、心跳与日志新鲜）。----
        await_ready(mod, backend, cfg, live, list(relaunched.values()), "重建后的三角色")

        # ---- 周期 2：健康复查（任务书第 5 步）。----
        halt_before = (live / "halt.json").read_bytes()
        alerts_before = (live / "alerts.log").read_bytes()
        registry_before = (live / "instances.json").read_bytes()
        index_before = index_path.read_bytes()
        second = mod.supervise(cfg, backend)
        assert second["refused"] is False, second.get("reason")
        assert second["restarted"] == [] and second["restart_latched"] == []
        assert second["restart_cap_released"] == [] and second["cleared"] is False
        assert "clear_blocked" not in second and second["evidence_failures"] == []
        assert (live / "halt.json").read_bytes() == halt_before            # halt 原样仍在
        assert (live / "alerts.log").read_bytes() == alerts_before         # 无新告警
        assert (live / "instances.json").read_bytes() == registry_before   # 无新重启、登记未动
        assert index_path.read_bytes() == index_before                     # 证据索引未动
        assert len(journal_rows(live)) == 3                                # 无新 journal 行
        state2 = json.loads((live / "supervisor-state.json").read_text(encoding="utf-8"))
        assert state2["healthy_since"] is not None and state2["undeterminable"] == 0
        assert state2["halt_token"] == halt["token"]
        assert state2["signature"] == sorted(
            [key, relaunched[key]["pid"], relaunched[key]["started_utc"]] for key in role_keys)
        for key in role_keys:
            assert cap["roles"][key]["restarts"] == [journal[role_keys.index(key)]["utc"]]
    finally:
        leftovers = stop_fake_roles(mod, backend, live, procs, entries)
    assert not leftovers, f"假角色残留：{leftovers}"
