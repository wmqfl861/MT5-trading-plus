"""scripts/demo_run.ps1 模式边界/生命周期/临界区/运行窗测试。

覆盖（T49/R8-I4/R8-I6 原有 + R10 的 T51/T52/T55/C-1，修 R9-I1/I2/I5）：

- 模式边界（R8-I4）：裸跑/未知 -Mode 拒绝；Demo 配置手数校验
  （risk_fraction / 非 0.01 手 / 两来源皆缺 → 拒绝）；
- T51（R9-I1）：①复刻探针——here-string 经 PS5.1 -File 作为**原生参数**
  传给 ast.parse 会 SyntaxError（证明 -c 老路径反例，防"简化"回退）；
  ②新路径（写临时 .py 文件）源码逐字符等原文；③-SkipGatewayCheck
  不带 -PrecheckOnly 单独使用必须拒绝（防绕过 DEMO 保险丝后门）；
  ④不连终端的 Demo 预检成功路径（-PrecheckOnly + -SkipGatewayCheck，
  到达"等待网关"边界且保险丝源码语法/字节检查通过）；
- T52（R9-I2）：走**真实 ps1→python 链路**（scripts/config_check.py 调
  LiveConfig 真解析器）——顶层 0.02+多行字符串诱饵行拒绝、表作用域
  volume_lots 不影响顶层、TOML 语法错拒绝、合法 0.01 通过；另直测
  config_check.py 单行 JSON ASCII 输出与 error_code；
- T55（R9-I5）：实例登记 <DataDir>/live/instances.json 跨 LogDir 检测；
  同 magic 不同 Mode → mode conflict 拒绝；伪造 PID/命令行特征不匹配
  不视为存活；instances.lock 被独占时第二个调用立即失败；-Stop 只停
  登记表当前核验存活的项；
- C-1 run-manifest：<DataDir>/live/run-manifest.json 读失败/JSON 损坏
  fail-closed 拒绝；启动/恢复重启在锁内追加 runs（kind=start|restart）。
- T224（统一配置身份）：启动器不再用正则读 TOML——magic、symbol 只取
  scripts/config_check.py 的真实解析结果，查重、查价、角色参数、登记、
  就绪核对共用；启动前核对风控配置的身份（-RiskConfig 就是部署树的
  config/risk.toml，内容和 HEAD 跟踪的那一份一致），不对就零角色退出。

不在测试里跑的路径（会连接终端或启动真实进程）：Demo 模式不带
-SkipGatewayCheck 的网关预检（真终端只读 dry 检查）、任何真实运行器/
风控/对账的启动。走完整启动分支的只有假角色（T222）：tests/fake_roles 经
PYTHONPATH 放进 demo_run.ps1 起的每个 python，三个入口脚本一被执行就换成
"每秒写自己角色的心跳、别的不做"的替身——真解释器、真 argv、真的
Start-Process/登记/manifest 追加，不连任何终端、不产生任何交易路径副作用。
T224 加了假网关（同一个目录的 _t224_fake_gateway.py）：Demo 模式的 DEMO 保险丝/
网关预检拿到的 mt5gw 是替身，于是 Demo 的完整启动分支也能离线走——报价查了哪个
品种记在文件里。
T225 给假网关加了账户台账（fake_roles 的 account 参数）：持仓明细、活动挂单明细、
查不了的查询都可以由测试给出，启动脚本的全新启动验空（账户零持仓零挂单、新 live
目录里没有残留控制文件）于是也能离线验证。
T226（宣布部署完成之前的核对）：假角色照样写真实角色第一轮留下的东西——运行器的目标意图
expected-<magic>.json、对账成功轮的 reconcile_clean；四个反例开关（一起来就退出、对账一直
不 clean、不写意图、心跳的 deployment_sha 是假的）见 fake_roles 的参数。run_ps1 的 prelude
在调脚本之前点源一个 .ps1，用 global 函数盖住 Get-Date（可控时钟）或 Add-Content（故障注入）。

T245 8.1（测试进程表封闭）：T245-b 的缺席核验读整机进程表，宿主上另有角色进程时六项用例确定性
红。现在本文件每个用例都经同一个 prelude 接管被测脚本对 Win32_Process 的查询——被测脚本只看得到
本用例可证明归属的进程和显式写明的合成行，结果与宿主上跑着什么无关。输入表（喂给被测脚本的）与
真实清理名单（夹具收尾会结束的进程）是两本账，见下面「T245 8.1」一节的 process_table。
"""
from __future__ import annotations

import ast
import contextlib
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.conftest import powershell_report

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "demo_run.ps1"
CONFIG_CHECK = REPO_ROOT / "scripts" / "config_check.py"
FAKE_ROLES = REPO_ROOT / "tests" / "fake_roles"

MAGIC = 902601
MAGIC_B = 902602

# 完整可装载的 LiveConfig 基底（T52 起判定走真解析器，反例必须能被
# LiveConfig 成功装载、只输在手数口径上——否则拒绝原因不对号）。
_STRATEGY = "mt5quant.backtest.reference:MaCrossATR"

# 装载不了的配置（缺 strategy 和 lookback_bars——LiveConfig 报 invalid_config）。
# T224 起两种模式都在启动前经真解析器解析每个配置，它在哪儿都过不了。
CONFIG_NOT_LOADABLE = f'''# Demo 模式测试配置
symbol = "XAUUSD"
timeframe = "M15"
magic = {MAGIC}
volume_lots = 0.01
'''

CONFIG_VOLUME_001_FULL = f'''# Demo 模式测试配置（完整可装载）
symbol = "XAUUSD"
timeframe = "M15"
strategy = "{_STRATEGY}"
params = {{ fast = 5, slow = 15 }}
lookback_bars = 30
magic = {MAGIC}
volume_lots = 0.01
'''

CONFIG_RISK_FRACTION = f'''# Demo 模式测试配置（按风险定手数——必须拒绝）
symbol = "XAUUSD"
timeframe = "M15"
strategy = "{_STRATEGY}"
lookback_bars = 30
magic = {MAGIC}
risk_fraction = 0.005
'''

CONFIG_WRONG_LOTS = f'''# Demo 模式测试配置（非 0.01 手——必须拒绝）
symbol = "XAUUSD"
timeframe = "M15"
strategy = "{_STRATEGY}"
lookback_bars = 30
magic = {MAGIC}
volume_lots = 0.02
'''

# R9-I2 审核反例：顶层 0.02 + 合法多行字符串里藏一行 volume_lots = 0.01
# ——旧 Select-String 文本匹配曾放行；LiveConfig 真实装载值是 0.02。
CONFIG_DECOY_MULTILINE = f'''symbol = "XAUUSD"
timeframe = "M15"
strategy = "{_STRATEGY}"
lookback_bars = 30
magic = {MAGIC}
volume_lots = 0.02
created_utc = """
volume_lots = 0.01
"""
'''

# 表作用域反例：[params] 表里的 volume_lots = 0.01 不是顶层值——
# 顶层实际装载 0.02，必须拒绝。
CONFIG_TABLE_SCOPED = f'''symbol = "XAUUSD"
timeframe = "M15"
strategy = "{_STRATEGY}"
lookback_bars = 30
magic = {MAGIC}
volume_lots = 0.02

[params]
volume_lots = 0.01
'''

# TOML 语法错（未闭合数组）：行级文本匹配看不出来，真解析器必须拒绝。
CONFIG_BROKEN_TOML = f'''symbol = "XAUUSD"
timeframe = "M15"
strategy = "{_STRATEGY}"
lookback_bars = 30
magic = {MAGIC}
volume_lots = 0.01
broken = [1, 2
'''

# T224：合法 TOML，LiveConfig 装载得出 902501 和 XAUUSD；启动器过去的正则把 magic 读成 902
# （下划线分隔符处截断），symbol 是单引号字面量，要求双引号的正则读不到品种。
T224_MAGIC = 902501

CONFIG_UNDERSCORED_MAGIC = f'''symbol = 'XAUUSD'
timeframe = "M15"
strategy = "{_STRATEGY}"
lookback_bars = 30
magic = 902_501
volume_lots = 0.01
'''


def run_ps1(*args: str, timeout: float = 120.0, env: dict | None = None,
            script: Path | None = None, prelude: Path | None = None) -> subprocess.CompletedProcess:
    """powershell 跑脚本（拒绝路径/PrecheckOnly，均无副作用）。

    经 -Command 包一层设置 [Console]::OutputEncoding=UTF-8：PS 5.1 管道
    输出缺省取系统 OEM 代码页，会把中文输出转码。**try/catch 包裹**——
    CI 运行器是无控制台会话，[Console] 句柄无效时赋值会抛异常导致整个
    -Command 失败（stdout 全空）；此时回退默认编码，断言用的都是 ASCII
    标记（PaperSoak/Demo/-Mode/runner/<magic>/risk_fraction/mode conflict/
    instances.lock/run-manifest 等），任何代码页下都可读。参数名（-Xxx
    形式）不加引号（-Command 上下文里带引号的 '-Mode' 会被当作位置实参）。
    env 给了就整个替换子进程的环境（假角色夹具靠它传 PYTHONPATH）。env 里带
    T222_FAKE_ROLES 时（demo_run.ps1 会起常驻的假角色），PowerShell 的 stdout/stderr
    落临时文件再读回来：假角色会继承 PowerShell 的标准句柄，用管道收集要等它们都退出。
    script 缺省是仓库里的 demo_run.ps1；T224 的内容核对要对着另一棵树的 HEAD 做，
    那几条测试给一个拷贝出去的部署树里的那一份。
    prelude（T226）：一个 .ps1 文件，在调脚本之前先点源进同一个会话——里面定义的
    global 函数会盖住同名 cmdlet（Get-Date、Add-Content），脚本在子作用域里看到的
    就是它们。只用来给"实际生产路径"注入可控时钟或故障，被测的脚本本身一字不改。
    T245 8.1：process_table 夹具装上之后（本文件的用例都是），每次调用先点源接管的
    prelude，再点源这里给的 prelude——被测脚本对 Win32_Process 的查询只看得到本用例
    可证明归属的进程和显式的合成行。别的文件不经夹具直接调用时不接管，行为照旧。
    """
    def _q(s: str) -> str:
        if s.startswith("-") and all(c.isalnum() or c == "-" for c in s):
            return s
        return "'" + s.replace("'", "''") + "'"
    table = _PROCESS_TABLE
    sources = [str(table.prelude)] if table is not None else []
    sources += [str(prelude)] if prelude is not None else []
    before = "".join(". " + _q(source) + "; " for source in sources)
    inner = ("try { [Console]::OutputEncoding=[Text.Encoding]::UTF8 } "
             "catch { }; " + before + "& " + _q(str(script or SCRIPT)) + " "
             + " ".join(_q(a) for a in args)
             + " 6>&1 2>&1")
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
           "-Command", inner]

    def _run() -> subprocess.CompletedProcess:
        if env is not None and env.get("T222_FAKE_ROLES") == "1":
            import tempfile
            with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
                proc = subprocess.run(cmd, stdout=out, stderr=err, timeout=timeout, env=env)
                out.seek(0)
                err.seek(0)
                return subprocess.CompletedProcess(proc.args, proc.returncode,
                                                   stdout=out.read(), stderr=err.read())
        return subprocess.run(cmd, capture_output=True, timeout=timeout, env=env)

    if table is None:
        return _run()
    table.before_launch()
    try:
        return _run()
    finally:
        # 超时、失败也一样要走到：脚本这次登记的启动器要收进真实清理名单，夹具收尾才结束得了它们
        table.after_launch()


# T245 8.1：process_table 夹具装上的进程表封闭；None = 不接管（别的文件不经夹具直接调 run_ps1 时）。
_PROCESS_TABLE = None


def out_text(proc: subprocess.CompletedProcess) -> str:
    return (proc.stdout or b"").decode("utf-8", errors="replace")


def _diag(proc: subprocess.CompletedProcess) -> str:
    """断言失败时的诊断文本。GitHub 注解只显示首行——首行带上 rc 与
    预检 [X] 失败项（哪个工件/检查没过），正文附完整 stdout，尾部附
    stderr（CI 无控制台会话的报错只在 stderr）。"""
    out = out_text(proc)
    failed_items = [ln.strip() for ln in out.splitlines()
                    if ln.strip().startswith("[X]")]
    first = f"rc={proc.returncode}"
    if failed_items:
        first += " 预检未过：" + "；".join(failed_items)[:200]
    err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
    tail = ("\n[stderr] " + err[-600:]) if err else ""
    return first + "\n" + out + tail


@pytest.fixture(autouse=True)
def _require_powershell():
    if shutil.which("powershell") is None:
        pytest.skip("本机无 powershell（仅 Windows）")


def _dead_pid() -> int:
    """取一个确认已退出的 PID：起一个短命进程等它退出。"""
    p = subprocess.Popen(
        ["powershell", "-NoProfile", "-Command",
         "Start-Sleep -Milliseconds 100; exit 0"])
    pid = p.pid
    deadline = time.time() + 30
    while p.poll() is None and time.time() < deadline:
        time.sleep(0.1)
    p.wait()
    return pid


def _data_dir(tmp_path: Path) -> Path:
    """precheck_artifact_args 使用的 DataDir（live/ 登记在其下）。"""
    return tmp_path / "precheck-data"


def precheck_artifact_args(tmp: Path) -> list[str]:
    """-PrecheckOnly 断言 rc==0 的测试须自备三个数据工件（点差缓存/研究库
    缓存/合约快照）并经参数显式指向——它们只存在于实机 data/（gitignore），
    此前借开发机本地文件通过、干净克隆/CI 上预检 3 项未通过假红。"""
    data = _data_dir(tmp)
    (data / "specs").mkdir(parents=True, exist_ok=True)
    (data / "specs" / "latest.json").write_text("{}", encoding="utf-8")
    spread = tmp / "precheck-spread.json"
    spread.write_text("{}", encoding="utf-8")
    research = tmp / "precheck-research.json"
    research.write_text("{}", encoding="utf-8")
    return ["-DataDir", str(data), "-SpreadModel", str(spread),
            "-ResearchCache", str(research)]


# ------------------------------------------------ 保险丝源码（T51/R9-I1）

def fuse_source() -> str:
    """从 ps1 提取 $demoFusePy here-string 原文（含首尾换行，与探针同法）。"""
    src = SCRIPT.read_text(encoding="utf-8-sig")
    return src.split("$demoFusePy = @'", 1)[1].split("'@", 1)[0]


def _fuse_value_bytes() -> bytes:
    """here-string 的**值**（去掉 @' 后与 '@ 前各一个换行）的 UTF-8 字节
    ——写临时 .py 文件时落盘的正是这些字节。T60：CRLF→LF 归一（幂等保险，
    与 demo_run.ps1 赋值后归一互为镜像——read_text 通用换行本已不含 \r，
    此处钉死口径，防后续改为按字节读取时回退）。"""
    return fuse_source()[1:-1].replace("\r\n", "\n").encode("utf-8")


@contextlib.contextmanager
def fake_live_instance(kind: str):
    """起一个"命令行特征匹配但与演练无关"的活进程，满足 T55 三要素
    存活判定（PID 存活 + 创建时间≈started_utc + 命令行含特征脚本名）：
    `python -c "import time; time.sleep(600)" live_runner.py` 的命令行
    含 live_runner.py，但只是睡觉——不连终端、不写任何状态。"""
    feature = {"runner": "live_runner.py", "risk": "risk_process.py",
               "reconcile": "live_reconcile.py"}[kind]
    p = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(600)", feature],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        yield p.pid, started
    finally:
        with contextlib.suppress(OSError):
            p.kill()
        with contextlib.suppress(Exception):
            p.wait(timeout=15)


def registry_entry(pid: int, kind: str, mode: str, magic=None,
                   started: str | None = None,
                   log: str = "C:\\synthetic.log") -> dict:
    return {"pid": pid, "kind": kind, "magic": magic, "mode": mode,
            "started_utc": started or datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"),
            "log": log,
            "account_hint": "demo" if mode == "Demo" else "paper"}


def write_instances(data_dir: Path, entries: list[dict]) -> None:
    live = data_dir / "live"
    live.mkdir(parents=True, exist_ok=True)
    (live / "instances.json").write_text(
        json.dumps({"schema_version": 1, "instances": entries},
                   ensure_ascii=True),
        encoding="utf-8")


def read_instances(data_dir: Path) -> dict:
    return json.loads(
        (data_dir / "live" / "instances.json").read_text(encoding="utf-8"))


def read_run_manifest(data_dir: Path) -> dict:
    return json.loads(
        (data_dir / "live" / "run-manifest.json").read_text(
            encoding="utf-8-sig"))


# ---------------------------------------------------------------- 模式边界

def test_bare_invocation_refused_with_mode_listing():
    """裸跑（无 -Mode）拒绝：退出码 1 + 两种模式说明（R8-I4）。"""
    proc = run_ps1()
    assert proc.returncode == 1
    out = out_text(proc)
    assert "PaperSoak" in out and "Demo" in out
    assert "-Mode" in out


def test_invalid_mode_refused():
    proc = run_ps1("-Mode", "Bogus")
    assert proc.returncode == 1
    out = out_text(proc)
    assert "PaperSoak" in out and "Demo" in out


def test_demo_mode_rejects_risk_fraction_config(tmp_path):
    """Demo 模式：risk_fraction（按风险定手数）→ 拒绝；且失败发生在网关
    预检之前（输出无 trade_mode 账户核对——绝不连接终端）。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_RISK_FRACTION, encoding="utf-8")
    proc = run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir),
                   "-PythonExe", sys.executable, "-PrecheckOnly")
    assert proc.returncode == 1
    out = out_text(proc)
    assert "risk_fraction" in out
    assert "trade_mode" not in out          # 网关预检未运行（配置校验先行）


def test_demo_mode_rejects_non_001_volume(tmp_path):
    """Demo 模式：volume_lots ≠ 0.01 → 拒绝（阶段 F 手数上限）。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_WRONG_LOTS, encoding="utf-8")
    proc = run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir),
                   "-PythonExe", sys.executable, "-PrecheckOnly")
    assert proc.returncode == 1
    out = out_text(proc)
    assert "volume_lots" in out


def test_demo_mode_rejects_missing_volume(tmp_path):
    """Demo 模式：两个手数来源都没写 → 拒绝（固定 0.01 缺失）。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(
        f'symbol = "XAUUSD"\ntimeframe = "M15"\nstrategy = "{_STRATEGY}"\n'
        f"lookback_bars = 30\nmagic = {MAGIC}\n",
        encoding="utf-8")
    proc = run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir),
                   "-PythonExe", sys.executable, "-PrecheckOnly")
    assert proc.returncode == 1


# ------------------------------------------------ T51（R9-I1）：保险丝源码

def test_t51_native_argument_path_corrupts_fuse_source(tmp_path):
    """①老路径反例（复刻 R9 审核探针）：here-string 经 PS5.1 -File 作为
    原生参数传给 ast.parse → SyntaxError。原文本身合法（ast.parse 通过）
    ——损坏发生在 PS5.1 原生传参剥引号。这是"必须走临时文件"的根据，
    防止后人把调用方式"简化"回内联参数。"""
    body = fuse_source()
    ast.parse(body)                          # 原文可解析（损坏另有来源）
    parse_only = tmp_path / "parse_only.py"
    parse_only.write_text(
        "import ast,sys,json\ns=sys.argv[1]\ntry:\n"
        " ast.parse(s); print(json.dumps({'parsed':True}))\n"
        "except SyntaxError as e:\n"
        " print(json.dumps({'parsed':False,'line':e.lineno,"
        "'text':str(e.text),'msg':e.msg}));sys.exit(1)\n",
        encoding="utf-8")
    probe = tmp_path / "probe_argv.ps1"
    probe.write_text(
        "$demoFusePy = @'" + body + "'@\n"
        "& '" + sys.executable + "' '" + str(parse_only) + "' $demoFusePy\n"
        "exit $LASTEXITCODE\n",
        encoding="utf-8-sig")
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(probe)],
        capture_output=True, timeout=120)
    assert proc.returncode != 0, out_text(proc)   # 收到的文本不可解析
    detail = json.loads(out_text(proc).strip().splitlines()[-1])
    assert detail["parsed"] is False


def test_t51_temp_file_path_char_identical(tmp_path):
    """②新路径：here-string 值写临时 .py（UTF-8 无 BOM，与 ps1 同机制）
    → Python 读回逐字符（逐字节）等原文且可解析；并断言 ps1 源码里
    不再有内联源码参数调用（-c 后接 $ 变量）。"""
    body = fuse_source()
    ast.parse(body)
    expected = hashlib.sha256(_fuse_value_bytes()).hexdigest()
    check = tmp_path / "check_file.py"
    check.write_text(
        "import ast,hashlib,json,sys\nd=open(sys.argv[1],'rb').read()\n"
        "r={'parsed':True,'sha256':hashlib.sha256(d).hexdigest()}\n"
        "try:\n ast.parse(d.decode('utf-8'))\n"
        "except SyntaxError as e:\n r['parsed']=False; r['line']=e.lineno\n"
        "print(json.dumps(r))\n",
        encoding="utf-8")
    probe = tmp_path / "probe_file.ps1"
    probe.write_text(
        "$demoFusePy = @'" + body + "'@\n"
        "$f=Join-Path $env:TEMP ('fuse-'+[guid]::NewGuid().ToString('N')+'.py')\n"
        "[IO.File]::WriteAllText($f,$demoFusePy,"
        "(New-Object System.Text.UTF8Encoding($false)))\n"
        "& '" + sys.executable + "' '" + str(check) + "' $f\n"
        "$rc=$LASTEXITCODE\n"
        "Remove-Item $f -ErrorAction SilentlyContinue\n"
        "exit $rc\n",
        encoding="utf-8-sig", newline="\n")   # LF：与 demo_run.ps1 一致
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(probe)],
        capture_output=True, timeout=120)
    assert proc.returncode == 0, out_text(proc)
    result = json.loads(out_text(proc).strip().splitlines()[-1])
    assert result["parsed"] is True
    assert result["sha256"] == expected       # 逐字符（逐字节）等原文
    src = SCRIPT.read_text(encoding="utf-8-sig")
    assert re.search(r"-c\s+\$", src) is None  # ps1 不再内联传源码


def test_t51_skip_gateway_check_alone_refused(tmp_path):
    """③-SkipGatewayCheck 不带 -PrecheckOnly 单独使用必须拒绝启动
    （防绕过 DEMO 保险丝的后门——跳过网关预检的实际启动不允许）。"""
    proc = run_ps1("-Mode", "Demo", "-SkipGatewayCheck")
    assert proc.returncode == 1
    assert "-SkipGatewayCheck requires -PrecheckOnly" in out_text(proc)


def test_t51_demo_precheck_success_without_terminal(tmp_path):
    """④不连终端的 Demo 预检成功路径：-PrecheckOnly + -SkipGatewayCheck
    → 到达"等待网关"边界（gateway skipped）且保险丝源码经真 ps1→python
    链路做语法/字节完整性检查（sha256 与原文一致）。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL,
                                           encoding="utf-8")
    log_dir = tmp_path / "demo"
    log_dir.mkdir()
    proc = run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir),
                   "-LogDir", str(log_dir), "-PythonExe", sys.executable,
                   *precheck_artifact_args(tmp_path),
                   "-SkipGatewayCheck", "-PrecheckOnly")
    assert proc.returncode == 0, _diag(proc)
    out = out_text(proc)
    assert "gateway skipped" in out            # 等待网关边界（未跨越）
    # 输出里有两个 sha256=（T224 起先有风控配置身份那一行）：认保险丝源码那一行的
    m = re.search(r"保险丝源码语法检查通过（sha256=([0-9a-f]{64})", out)
    assert m, _diag(proc)
    assert m.group(1) == hashlib.sha256(_fuse_value_bytes()).hexdigest()
    assert "trade_mode" not in out             # 未执行真网关检查


# ------------------------------------------------ T52（R9-I2）：真解析器

def _run_config_check(cfg: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CONFIG_CHECK), str(cfg)],
        capture_output=True, timeout=60)


def test_t52_config_check_valid_config_ascii_json(tmp_path):
    """config_check.py 直测：合法配置 → 单行 JSON、ASCII-only（Windows
    管道代码页下无 mojibake）、字段齐全（T224 起带真实解析的 magic、symbol、
    timeframe）。"""
    cfg = tmp_path / "ok.toml"
    cfg.write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    proc = _run_config_check(cfg)
    assert proc.returncode == 0, proc.stderr
    out = (proc.stdout or b"").decode("utf-8")
    out.encode("ascii")                        # ASCII-only 契约
    data = json.loads(out.strip().splitlines()[-1])
    assert data == {"ok": True, "volume_lots": 0.01,
                    "has_risk_fraction": False, "error_code": None,
                    "magic": MAGIC, "symbol": "XAUUSD", "timeframe": "M15"}


def test_t52_config_check_error_codes(tmp_path):
    """config_check.py 直测：缺文件 not_found / TOML 语法错 toml_syntax /
    缺必填项 invalid_config——退出码 2 且输出 ASCII error_code（magic、symbol、
    timeframe 一并给 null，键总是一样的）。"""
    def _last(proc) -> dict:
        return json.loads(proc.stdout.decode("utf-8").strip().splitlines()[-1])

    gone = tmp_path / "gone.toml"
    proc = _run_config_check(gone)
    assert proc.returncode == 2
    data = _last(proc)
    assert data["error_code"] == "not_found"
    assert data["ok"] is False and data["magic"] is None and data["symbol"] is None
    assert data["timeframe"] is None and data["volume_lots"] is None

    broken = tmp_path / "broken.toml"
    broken.write_text(CONFIG_BROKEN_TOML, encoding="utf-8")
    proc = _run_config_check(broken)
    assert proc.returncode == 2
    assert _last(proc)["error_code"] == "toml_syntax"

    incomplete = tmp_path / "incomplete.toml"
    incomplete.write_text(f'symbol = "XAUUSD"\ntimeframe = "M15"\n'
                          f"magic = {MAGIC}\n", encoding="utf-8")
    proc = _run_config_check(incomplete)
    assert proc.returncode == 2
    data = _last(proc)
    assert data["error_code"] == "invalid_config"
    assert data["magic"] is None and data["symbol"] is None and data["timeframe"] is None


def test_t52_decoy_multiline_rejected(tmp_path):
    """①审核反例：顶层 0.02 + created_utc 多行字符串里一行
    volume_lots = 0.01（LiveConfig 装载成功、值为 0.02）→ ps1 必须拒绝。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_DECOY_MULTILINE,
                                           encoding="utf-8")
    proc = run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir),
                   "-PythonExe", sys.executable, "-PrecheckOnly")
    assert proc.returncode == 1
    out = out_text(proc)
    assert "volume_lots" in out
    assert "0.02" in out                  # 实际加载值必须出现在拒绝信息里
    assert "trade_mode" not in out        # 拒绝发生在网关预检之前（不连终端）


def test_t52_valid_001_passes_real_parser(tmp_path):
    """②合法 0.01 配置经真实 ps1→python 链路通过（-SkipGatewayCheck
    预检成功、退出码 0）。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL,
                                           encoding="utf-8")
    log_dir = tmp_path / "demo"
    log_dir.mkdir()
    proc = run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir),
                   "-LogDir", str(log_dir), "-PythonExe", sys.executable,
                   *precheck_artifact_args(tmp_path),
                   "-SkipGatewayCheck", "-PrecheckOnly")
    assert proc.returncode == 0, _diag(proc)
    out = out_text(proc)
    assert "volume_lots" in out and "[OK]" in out


def test_t52_toml_syntax_error_rejected(tmp_path):
    """③TOML 语法错（行级文本看不出）→ 真解析器拒绝启动。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_BROKEN_TOML,
                                           encoding="utf-8")
    proc = run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir),
                   "-PythonExe", sys.executable, "-PrecheckOnly")
    assert proc.returncode == 1
    assert "error_code=toml_syntax" in out_text(proc)


def test_t52_table_scoped_volume_not_toplevel(tmp_path):
    """④表作用域反例：[params] 表里的 volume_lots = 0.01 不是顶层值
    （顶层实际装载 0.02）→ 拒绝。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_TABLE_SCOPED,
                                           encoding="utf-8")
    proc = run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir),
                   "-PythonExe", sys.executable, "-PrecheckOnly")
    assert proc.returncode == 1
    out = out_text(proc)
    assert "volume_lots" in out and "0.02" in out


# ------------------------------------------------ T55（R9-I5）：登记/锁

def test_t55_cross_logdir_mode_conflict_refused(tmp_path):
    """换 LogDir 也不能漏检：instances.json 登记存活运行器（magic 相同、
    Mode=Demo），以 PaperSoak 从另一 LogDir 启动 → mode conflict 拒绝。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    args = precheck_artifact_args(tmp_path)
    with fake_live_instance("runner") as (pid, started):
        write_instances(_data_dir(tmp_path),
                        [registry_entry(pid, "runner", "Demo", MAGIC, started)])
        proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                       "-LogDir", str(tmp_path / "logs-b"), *args,
                       "-PythonExe", sys.executable, "-PrecheckOnly")
        assert proc.returncode == 1
        out = out_text(proc)
        assert "mode conflict" in out and str(MAGIC) in out


def test_t55_cross_logdir_legacy_identity_refused(tmp_path):
    """换 LogDir 不允许以旧 PID/basename 登记绕过严格树核验。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    args = precheck_artifact_args(tmp_path)
    with fake_live_instance("runner") as (pid, started):
        write_instances(_data_dir(tmp_path),
                        [registry_entry(pid, "runner", "PaperSoak", MAGIC,
                                        started)])
        proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                       "-LogDir", str(tmp_path / "logs-b"), *args,
                       "-PythonExe", sys.executable, "-PrecheckOnly")
        assert proc.returncode == 1, _diag(proc)
        assert "verified-tree-required" in out_text(proc)
        assert _pid_exists(pid)


def test_t55_fake_pid_and_feature_mismatch_refused(tmp_path):
    """PID 缺失或命令行不符都不能作为补起依据，保留登记拒绝。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    args = precheck_artifact_args(tmp_path)
    # 特征不匹配的活进程：同样睡 600 秒，但命令行带的是别的脚本名
    with fake_live_instance("runner") as (live_pid, started):
        wrong = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(600)",
             "not_a_demo_script.py"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            entries = [
                registry_entry(_dead_pid(), "runner", "PaperSoak", MAGIC),
                registry_entry(wrong.pid, "runner", "PaperSoak", MAGIC,
                               started),
                registry_entry(live_pid, "risk", "PaperSoak", None, started),
            ]
            # risk 特征也不匹配：live_pid 的命令行是 live_runner.py 而非
            # risk_process.py → 同样不视为存活
            write_instances(_data_dir(tmp_path), entries)
            before = (_data_dir(tmp_path) / "live" / "instances.json").read_bytes()
            proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                           *args, "-PythonExe", sys.executable, "-PrecheckOnly")
            assert proc.returncode == 1, _diag(proc)
            assert "verified-tree-required" in out_text(proc)
            assert (_data_dir(tmp_path) / "live" / "instances.json").read_bytes() == before
            assert _pid_exists(wrong.pid) and _pid_exists(live_pid)
        finally:
            with contextlib.suppress(OSError):
                wrong.kill()
            with contextlib.suppress(Exception):
                wrong.wait(timeout=15)


def test_t55_instances_lock_held_fails_immediately(tmp_path):
    """instances.lock 被独占时第二个调用立即失败（绝不并行第二份）。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    args = precheck_artifact_args(tmp_path)
    live = _data_dir(tmp_path) / "live"
    live.mkdir(parents=True, exist_ok=True)
    lock = live / "instances.lock"
    with lock.open("a"):                      # 占住锁（共享读写句柄）
        proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                       *args, "-PythonExe", sys.executable, "-PrecheckOnly")
        assert proc.returncode == 1
        assert "instances.lock" in out_text(proc)


def test_t55_corrupt_instances_registry_fail_closed(tmp_path):
    """instances.json JSON 损坏 → fail-closed 拒绝启动（无法安全检测）。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    args = precheck_artifact_args(tmp_path)
    live = _data_dir(tmp_path) / "live"
    live.mkdir(parents=True, exist_ok=True)
    (live / "instances.json").write_text("{ not json !!", encoding="utf-8")
    proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                   *args, "-PythonExe", sys.executable, "-PrecheckOnly")
    assert proc.returncode == 1
    assert "instances.json" in out_text(proc)


def _pid_exists(pid: int) -> bool:
    """轮询 PID 是否仍存在（不引第三方依赖；ASCII 输出任何代码页可读）。"""
    try:
        p = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"if (Get-Process -Id {pid} -ErrorAction SilentlyContinue) "
             "{{ 'alive-yes' }} else {{ 'alive-no' }}"],
            capture_output=True, timeout=30)
        return b"alive-yes" in (p.stdout or b"")
    except Exception:
        return False


def test_t55_stop_refuses_legacy_identity_and_preserves_registry(tmp_path):
    """Legacy entries cannot prove a whole tree: do not kill or erase them."""
    precheck_artifact_args(tmp_path)
    data = _data_dir(tmp_path)
    with fake_live_instance("runner") as (pid, started):
        write_instances(data, [registry_entry(pid, "runner", "PaperSoak", MAGIC, started)])
        before = (data / "live" / "instances.json").read_bytes()
        proc = run_ps1("-Stop", "-DataDir", str(data), "-PythonExe", sys.executable)
        assert proc.returncode == 1, _diag(proc)
        assert "verified-tree-required" in out_text(proc)
        assert _pid_exists(pid)
        assert (data / "live" / "instances.json").read_bytes() == before


# ------------------------------------------------ C-1 run-manifest

def test_c1_corrupt_run_manifest_refuses(tmp_path):
    """run-manifest.json 读失败/JSON 损坏 → fail-closed 拒绝启动。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    args = precheck_artifact_args(tmp_path)
    live = _data_dir(tmp_path) / "live"
    live.mkdir(parents=True, exist_ok=True)
    (live / "run-manifest.json").write_text("{{{ broken", encoding="utf-8")
    proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                   *args, "-PythonExe", sys.executable, "-PrecheckOnly")
    assert proc.returncode == 1
    assert "run-manifest.json" in out_text(proc)


def test_c1_initial_manifest_retained_when_legacy_restart_refused(tmp_path):
    """首次启动追加运行窗与完整参数；未核验的旧身份重启保留全部历史。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    data = _data_dir(tmp_path)
    args = precheck_artifact_args(tmp_path)
    log1 = tmp_path / "logs-1"
    with fake_roles(tmp_path, data) as roles:      # T222 起完整启动分支要等角色完成一轮
        proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                       "-LogDir", str(log1), "-PythonExe", sys.executable, *args,
                       timeout=180, env=roles.env)
    assert proc.returncode == 0, _diag(proc)

    mf = read_run_manifest(data)
    assert mf["schema_version"] == 1
    assert mf["mode"] == "PaperSoak"
    assert mf["magics"] == [MAGIC]
    assert mf["account_hint"] == "paper"
    assert len(mf["runs"]) == 1
    assert mf["runs"][0]["kind"] == "start"
    assert mf["runs"][0]["mode"] == "PaperSoak"
    assert mf["runs"][0]["log_dir"] == str(log1)
    assert mf["runs"][0]["started_utc"].endswith("Z")

    kinds = {e["kind"] for e in read_instances(data)["instances"]}
    assert {"runner", "risk", "reconcile"} <= kinds
    for entry in read_instances(data)["instances"]:
        argv = entry["argv"]
        assert argv[1] == "-u"
        assert argv[argv.index("--data-dir") + 1] == str(data)
        gateway_flag = "--gateway-config" if entry["kind"] == "runner" else "--gw-config"
        assert argv[argv.index(gateway_flag) + 1] == entry["gateway_config"]
        assert entry["data_dir"] == str(data)
        assert entry["deployment_dir"] == str(REPO_ROOT)

    # 恢复重启：登记一个存活的同模式运行器 → 跳过该运行器、追加 restart
    with fake_live_instance("runner") as (pid, started):
        write_instances(data, [registry_entry(pid, "runner", "PaperSoak",
                                              MAGIC, started)])
        log2 = tmp_path / "logs-2"
        proc2 = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                        "-LogDir", str(log2), "-PythonExe", sys.executable, *args,
                        timeout=180)
        assert proc2.returncode == 1, _diag(proc2)
        assert "verified-tree-required" in out_text(proc2)
        assert read_run_manifest(data) == mf
        assert _pid_exists(pid)


# ------------------------------------------------ T222：逐个核对角色完成一轮
# 以往起完运行器固定等 8 秒、起完风控固定等 2 秒。全新部署时运行器第一轮就决策，风控的心跳
# 还不存在，第一个网格点的开仓被风控闸门拒掉（运维日志 11-30 条 §4）。现在顺序不变
# （运行器 → 风控 → 对账），固定等待换成逐个核对；任一角色到上限还没完成一轮就报启动失败。

def _process_alive(pid: int) -> bool:
    """这个 pid 上还有没有进程（只打开、只问，不结束）。"""
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x00100000, False, pid)        # SYNCHRONIZE
    if not handle:
        return False
    try:
        return kernel.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT：还在
    finally:
        kernel.CloseHandle(handle)


def _launchers(data: Path) -> list[int]:
    if not (data / "live" / "instances.json").exists():
        return []
    return sorted({int(entry["pid"]) for entry in read_instances(data)["instances"]})


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


@contextlib.contextmanager
def fake_roles(tmp_path, data, *, stall="", degraded="", foreign_pid="", waiting_terminal="",
               gateway="", account="", exit_now="", reconcile_dirty=False, no_intent="",
               wrong_sha=False, go_bad="", go_bad_file="", reconcile_wait_bad=""):
    """demo_run.ps1 启动的角色换成假角色（tests/fake_roles）：真解释器、真 argv、真的
    Start-Process 和登记，脚本不跑——每个进程每秒往 <DataDir>/live 写自己角色的心跳。

    stall / degraded / foreign_pid / waiting_terminal：不起来的、心跳不带本轮字段的风控、
    心跳里的 pid 不在启动器进程树里的、心跳像"还在等交易终端"的运行器（last_error 是
    waiting_for_terminal）的角色键（``runner:<magic>`` 或 ``risk``），逗号分隔。
    gateway（T224）：给了就把 Demo 模式的 DEMO 保险丝/网关预检里的网关也换成假的——参数是
    假网关配置的路径（内容是 {} 的 JSON 文件，由这里建，启动时经 -GatewayConfig 传进去）。
    假网关给一个模拟盘账户和报价，不连任何终端；它被问过什么记在 roles.queries() 里
    （[{event: "state"} | {event: "quote", symbol: …} | {event: "positions", symbol: null, n: …} |
    {event: "pending_orders", …} | {event: "trade", call: …}]），记录文件是 roles.record。
    account（T225）：假网关的账户台账（account_book 写的 JSON 文件）的路径——持仓明细、活动挂单
    明细、查不了的查询都在里面；文件还不存在的时候账户是空的。假网关每次被问都重读它，所以两次
    启动之间可以改账户。
    T226 的四项（最终核对的反例）：exit_now 是一起来就退出的角色键；reconcile_dirty 让对账的
    心跳一直不带 reconcile_clean；no_intent 是不写 expected-<magic>.json 的运行器键；wrong_sha
    让所有心跳里的 deployment_sha 是一个假的 SHA（和本次部署的不一致）。
    T226 评审之后的三项（角色起先是好的、后来变坏——最终核对里"再核一遍心跳"的反例）：
    go_bad 是 ``<角色键>:<方式>:<延迟秒>``（方式 degraded / stale，见 _t222_fake_role.py），什么时候
    开始算由 go_bad_file 定：给了就是这个文件出现的时候（两次启动之间由用例写进去，或由
    trigger_after_deploy_ready_prelude 在启动器打印某一行之后写进去），没给就是对账的心跳出现的
    时候（那时风控已经过了 T222 的核对）；reconcile_wait_bad 是对账要等到哪个角色的心跳坏了才
    clean——最终核对要等对账 clean 才能结束，所以这个次序不靠机器快慢。
    退出时写停机文件，等真实清理名单里的启动器都走了；等不走的（用例自己失败时）按 PID
    结束整棵树——名单（_owned_trees_to_end）里只有被测脚本在本次启动里登记、夹具经句柄核过
    创建时刻的启动器（T245 8.1）；测试自己手写进登记的 PID 不在名单里，由持有它的用例自己
    结束。pytest 进程本身死掉（不管怎么死的）时，假角色
    看到主人不在（T222_FAKE_OWNER_PID）自己就退，不用等收尾——按秒的寿命上限没有了（T239）：
    慢跑机上第一次启动的假角色会在第二次启动的核对之前到寿命自退，启动被实现正确地判成失败
    （CI #524 的时序假象）。
    """
    stop = tmp_path / "stop-roles"
    env = dict(os.environ)
    env.update(PYTHONPATH=str(FAKE_ROLES), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               T222_FAKE_ROLES="1", T222_FAKE_STOP=str(stop),
               T222_FAKE_OWNER_PID=str(os.getpid()),
               T222_FAKE_STALL=stall, T222_FAKE_DEGRADED=degraded,
               T222_FAKE_FOREIGN_PID=foreign_pid, T222_FAKE_WAITING_TERMINAL=waiting_terminal,
               T222_FAKE_EXIT=exit_now, T222_FAKE_NO_INTENT=no_intent,
               T222_FAKE_GO_BAD=go_bad, T222_FAKE_GO_BAD_FILE=str(go_bad_file),
               T222_FAKE_RECONCILE_WAIT_BAD=reconcile_wait_bad)
    if reconcile_dirty:
        env["T222_FAKE_RECONCILE_DIRTY"] = "1"
    if wrong_sha:
        env["T222_FAKE_WRONG_SHA"] = "1"
    queries_file = tmp_path / "gateway-queries.jsonl"
    if gateway:
        Path(gateway).write_text("{}", encoding="utf-8")
        env["T224_FAKE_GATEWAY"] = str(queries_file)
    if account:
        env["T224_FAKE_ACCOUNT"] = str(account)
    if _PROCESS_TABLE is not None:
        _PROCESS_TABLE.watch(data)        # T245 8.1：这个数据目录的登记归进程表夹具盯着
    try:
        yield SimpleNamespace(env=env, stop=stop, record=queries_file,
                              queries=lambda: _read_jsonl(queries_file))
    finally:
        stop.write_text("stop", encoding="utf-8")
        launchers = _owned_trees_to_end(data)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and any(_process_alive(p) for p in launchers):
            time.sleep(0.2)
        _force_end_trees(data)


def two_magics(tmp_path) -> Path:
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "a.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    (cfg_dir / "b.toml").write_text(
        CONFIG_VOLUME_001_FULL.replace(f"magic = {MAGIC}", f"magic = {MAGIC_B}"),
        encoding="utf-8")
    return cfg_dir


def launch(tmp_path, roles, *extra, cfg_dir=None, prelude=None) -> subprocess.CompletedProcess:
    """PaperSoak 模式走完整启动分支（假角色），数据目录是 precheck_artifact_args 的那一个。"""
    return run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir or two_magics(tmp_path)),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   *precheck_artifact_args(tmp_path), *extra,
                   timeout=180, env=roles.env, prelude=prelude)


def demo_launch(tmp_path, roles, cfg_dir=None, *extra, prelude=None) -> subprocess.CompletedProcess:
    """Demo 模式走完整启动分支（T224；假网关 + 假角色，不连终端）：真的 DEMO 保险丝和网关预检
    流程、真的 Start-Process/登记/就绪核对/证据留存。网关配置是假网关夹具建的那个 {} 文件。
    prelude（T226 评审后）：调脚本之前先点源的 .ps1（run_ps1）。"""
    return run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir or two_magics(tmp_path)),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   "-GatewayConfig", str(tmp_path / "gateway.json"),
                   *precheck_artifact_args(tmp_path), *extra,
                   timeout=180, env=roles.env, prelude=prelude)


def ready_labels(out: str) -> list[str]:
    return [ln.split("role-ready ", 1)[1].strip()
            for ln in out.splitlines() if "[OK] role-ready " in ln]


def flat(text: str) -> str:
    """去掉换行：PowerShell 的输出按控制台宽度折行，一句话可能断在两行上。"""
    return re.sub(r"[\r\n]+", "", text)


def test_t222_fixed_sleeps_are_gone_and_the_order_is_unchanged():
    """静态钉：固定的 8 秒 / 2 秒没有了，换成逐个核对；顺序仍是运行器 → 风控 → 对账。"""
    src = SCRIPT.read_text(encoding="utf-8-sig")
    assert "Start-Sleep -Seconds 8" not in src and "Start-Sleep -Seconds 2" not in src
    assert 'Wait-RolesReady "运行器"' in src and 'Wait-RolesReady "风控"' in src
    assert "risk_cycle_ok" in src and "role-not-ready" in src
    assert (src.index('Wait-RolesReady "运行器"') < src.index('Wait-RolesReady "风控"')
            < src.index('Start-DemoProcess "reconcile"'))
    assert "exit 1" in src.split('Wait-RolesReady "风控"', 1)[1].split('Start-DemoProcess "reconcile"', 1)[0]


def test_t222_launcher_waits_for_each_magic_and_then_for_risk(tmp_path):
    """两个 magic 各自完成一轮才起风控，风控的心跳带上本轮字段才起对账；全部就绪才算启动
    成功（运行窗追加一条 start，登记里四个角色齐全）。"""
    data = _data_dir(tmp_path)
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles)
        out = out_text(proc)
        assert proc.returncode == 0, _diag(proc)
        assert ready_labels(out) == [f"runner {MAGIC}", f"runner {MAGIC_B}", "risk"], out
        assert "role-not-ready" not in out
        assert out.index("[OK] role-ready risk") < out.index("reconcile all ->")
    assert read_run_manifest(data)["runs"][-1]["kind"] == "start"
    assert sorted(e["kind"] for e in read_instances(data)["instances"]) == [
        "reconcile", "risk", "runner", "runner"]
    assert sorted(e["magic"] for e in read_instances(data)["instances"] if e["kind"] == "runner") == [MAGIC, MAGIC_B]


def test_t222_launcher_fails_when_only_one_of_two_magics_completes_a_round(tmp_path):
    """两个 magic 只有一个就绪：到上限报启动失败、点名那个 magic、非零退出；不起风控和
    对账；运行窗和本次清单都没有写（这次启动不算成功）；两个假运行器都还在（保留现场）。"""
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    with fake_roles(tmp_path, data, stall=f"runner:{MAGIC_B}") as roles:
        proc = launch(tmp_path, roles, "-ReadinessTimeoutSec", "6")
        out = out_text(proc)
        assert proc.returncode != 0, _diag(proc)
        assert f"role-not-ready runner {MAGIC_B}" in flat(out), out
        assert "heartbeat missing" in flat(out)
        assert ready_labels(out) == [f"runner {MAGIC}"], out
        assert sorted(e["kind"] for e in read_instances(data)["instances"]) == ["runner", "runner"]
        assert not (data / "live" / "run-manifest.json").exists()
        assert not list(log_dir.glob("demo-run-*.json"))
        launchers = _launchers(data)
        assert len(launchers) == 2 and all(_process_alive(p) for p in launchers)


def test_t222_launcher_fails_when_risk_never_completes_a_cycle(tmp_path):
    """风控的心跳一直很新但都是降级轮（不带 risk_cycle_ok）：到上限报启动失败、点名风控；
    对账没起；运行窗没写。"""
    data = _data_dir(tmp_path)
    with fake_roles(tmp_path, data, degraded="risk") as roles:
        proc = launch(tmp_path, roles, "-ReadinessTimeoutSec", "6")
        out = out_text(proc)
        assert proc.returncode != 0, _diag(proc)
        assert "role-not-ready risk" in flat(out) and "risk cycle not completed" in flat(out), out
        assert ready_labels(out) == [f"runner {MAGIC}", f"runner {MAGIC_B}"], out
        assert sorted(e["kind"] for e in read_instances(data)["instances"]) == ["risk", "runner", "runner"]
        assert not (data / "live" / "run-manifest.json").exists()


def test_t222_launcher_fails_when_the_heartbeat_writer_is_not_in_the_launcher_tree(tmp_path):
    """心跳新鲜、runner_alive 为真，但写它的 pid 不属于登记的启动器的进程树（上一个实例那种）：
    不算完成一轮，到上限报启动失败并说出原因。"""
    data = _data_dir(tmp_path)
    with fake_roles(tmp_path, data, foreign_pid=f"runner:{MAGIC}") as roles:
        proc = launch(tmp_path, roles, "-ReadinessTimeoutSec", "6")
        out = out_text(proc)
        assert proc.returncode != 0, _diag(proc)
        assert f"role-not-ready runner {MAGIC}" in flat(out), out
        assert "not in the launcher process tree" in flat(out)
        assert ready_labels(out) == [f"runner {MAGIC_B}"], out
        assert sorted(e["kind"] for e in read_instances(data)["instances"]) == ["runner", "runner"]


def test_t222_launcher_refuses_a_readiness_timeout_below_one_second(tmp_path):
    """等待上限只能是不小于 1 的整数：它只能让启动更早报失败，不能用来跳过核对。"""
    proc = run_ps1("-Mode", "PaperSoak", "-ReadinessTimeoutSec", "0")
    assert proc.returncode == 1, _diag(proc)
    assert "-ReadinessTimeoutSec" in out_text(proc)


def test_t222_launcher_does_not_count_a_runner_still_waiting_for_the_terminal(tmp_path):
    """【3303b29 上红】（评审 S2）运行器还在等交易终端时写的心跳也是 runner_alive 为真、很新，
    但它的 last_error 是 waiting_for_terminal——没有完成一轮，不算就绪：到上限报启动失败并
    点名；另一个 magic 照常算就绪；风控没起。"""
    data = _data_dir(tmp_path)
    with fake_roles(tmp_path, data, waiting_terminal=f"runner:{MAGIC_B}") as roles:
        proc = launch(tmp_path, roles, "-ReadinessTimeoutSec", "6")
        out = out_text(proc)
        assert proc.returncode != 0, _diag(proc)
        assert f"role-not-ready runner {MAGIC_B}" in flat(out), out
        assert "still waiting for the terminal" in flat(out), out
        assert ready_labels(out) == [f"runner {MAGIC}"], out
        assert sorted(e["kind"] for e in read_instances(data)["instances"]) == ["runner", "runner"]
        assert not (data / "live" / "run-manifest.json").exists()


def test_t222_runner_stage_limit_defaults_below_the_runner_s_own_limit():
    """【3303b29 上红】（评审 S3）等待上限的缺省是 45 秒，比运行器自己的 60 秒短：运行器那一
    段要是拖到接近 60 秒才齐，风控再起来，第一个运行器自己的 60 秒已经到了。调大它的这个
    后果要写在脚本的参数说明里。"""
    src = SCRIPT.read_text(encoding="utf-8-sig")
    assert re.search(r"^\s*\[int\]\$ReadinessTimeoutSec = 45\s*$", src, re.M), \
        "-ReadinessTimeoutSec 的缺省不是 45"
    assert "运行器自己的 60 秒" in src                       # 为什么短：写在参数说明里
    assert re.search(r"调到\s+50 秒以上", src)               # 调大的后果也写在参数说明里


# ------------------------------------------------ T224：统一配置身份
# 部署脚本过去用正则从策略 TOML 文本里取 magic 和 symbol（三处），角色进程用的却是真正的 TOML
# 解析器（mt5live.config.load）。合法 TOML `magic = 902_501`、`symbol = 'XAUUSD'`：解析器读到
# 902501 和 XAUUSD，正则读成 902、读不到品种——查重、查价、角色参数、登记、就绪核对各说各话。
# 现在启动器自己也经 scripts/config_check.py（同一个解析器）取值。启动前另外核对风控配置的
# 身份（两种模式都是，-PrecheckOnly 照常跑到这一步）：-RiskConfig 必须就是部署树的
# config/risk.toml，内容和 HEAD 跟踪的那一份一致——config/risk-demo.toml 合法，但日亏限额是
# 0.5 美元（risk.toml 是 500 美元），误用会在首轮触发 halt 和全平（O21-7）。

def strategy_dir(tmp_path, text=CONFIG_VOLUME_001_FULL) -> Path:
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir(exist_ok=True)
    (cfg_dir / "strategy.toml").write_text(text, encoding="utf-8")
    return cfg_dir


def started_roles(data: Path, log_dir: Path) -> list[str]:
    """启动过角色的种种痕迹：登记、运行窗、PID 历史、日志、本次清单、还活着的启动器。"""
    live = data / "live"
    traces = [name for name in ("instances.json", "run-manifest.json") if (live / name).exists()]
    if (log_dir / "pids.txt").exists():
        traces.append("pids.txt")
    traces += sorted(p.name for p in log_dir.glob("*.log*"))
    traces += sorted(p.name for p in log_dir.glob("demo-run-*.json"))
    traces += [f"launcher {pid} 还活着" for pid in _launchers(data) if _process_alive(pid)]
    return traces


def test_t224_config_check_reports_the_loaded_magic_symbol_and_timeframe(tmp_path):
    """【0fe4730 上红】config_check.py 的输出带上真实解析得到的 magic、symbol、timeframe：带下划线
    分隔符的 magic 是 902501，单引号的 symbol 是 XAUUSD；品种里有中文，输出也还是 ASCII（转义）。
    仍然是单行 JSON、原有的键照旧。"""
    def _last(cfg: Path) -> tuple[str, dict]:
        proc = _run_config_check(cfg)
        assert proc.returncode == 0, proc.stderr
        out = (proc.stdout or b"").decode("utf-8")
        assert len(out.strip().splitlines()) == 1
        out.encode("ascii")                    # ASCII-only 契约
        return out, json.loads(out)

    (tmp_path / "underscored.toml").write_text(CONFIG_UNDERSCORED_MAGIC, encoding="utf-8")
    out, data = _last(tmp_path / "underscored.toml")
    assert data == {"ok": True, "volume_lots": 0.01, "has_risk_fraction": False, "error_code": None,
                    "magic": T224_MAGIC, "symbol": "XAUUSD", "timeframe": "M15"}
    assert '"magic": 902501' in out and '"symbol": "XAUUSD"' in out

    (tmp_path / "cjk.toml").write_text(CONFIG_UNDERSCORED_MAGIC.replace("'XAUUSD'", '"黄金"'),
                                       encoding="utf-8")
    out, data = _last(tmp_path / "cjk.toml")
    assert data["symbol"] == "黄金" and "黄金" not in out     # 值对，输出里是 \\u 转义


def test_t224_demo_start_queries_the_parsed_symbol_and_registers_the_parsed_magic(tmp_path):
    """【0fe4730 上红】合法 TOML `magic = 902_501`、`symbol = 'XAUUSD'` 经正常启动入口（-Mode Demo，
    假网关 + 假角色）：报价检查查询的是 XAUUSD；运行器的参数、登记、就绪核对、运行窗用的都是
    902501。父提交上正则把 magic 读成 902、读不到单引号的品种——报价检查一个品种都没有查。"""
    cfg_dir = strategy_dir(tmp_path, CONFIG_UNDERSCORED_MAGIC)
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json") as roles:
        proc = demo_launch(tmp_path, roles, cfg_dir)
        out = out_text(proc)
        quotes = [row["symbol"] for row in roles.queries() if row["event"] == "quote"]
        assert quotes == ["XAUUSD"], f"报价检查查询的品种是 {quotes}，应当是 ['XAUUSD']\n" + out
        assert proc.returncode == 0, _diag(proc)
        assert ready_labels(out) == [f"runner {T224_MAGIC}", "risk"], out
        assert "role-not-ready" not in out

    runner = [e for e in read_instances(data)["instances"] if e["kind"] == "runner"]
    assert [e["magic"] for e in runner] == [T224_MAGIC]
    argv = runner[0]["argv"]
    assert argv[argv.index("--config") + 1] == str(cfg_dir / "strategy.toml")
    assert argv[argv.index("--risk-config") + 1] == str(REPO_ROOT / "config" / "risk.toml")
    assert sorted(e["kind"] for e in read_instances(data)["instances"]) == [
        "reconcile", "risk", "runner"]
    runner_logs = sorted(p.name for p in log_dir.glob("runner-*.log*"))
    assert runner_logs and all(name.startswith(f"runner-{T224_MAGIC}-") for name in runner_logs)
    assert read_run_manifest(data)["magics"] == [T224_MAGIC]


def test_t224_paper_soak_takes_magic_and_symbol_from_the_parser_too(tmp_path):
    """【0fe4730 上红】PaperSoak（假角色）同一个配置：启动前检查打印的是解析结果（magic=902501
    symbol=XAUUSD），登记、运行窗、就绪核对用的都是 902501。父提交上正则读成 902：登记里是 902，
    运行器写的是 902501 的心跳，就绪核对等的是 902 的——到上限报启动失败。"""
    cfg_dir = strategy_dir(tmp_path, CONFIG_UNDERSCORED_MAGIC)
    data = _data_dir(tmp_path)
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, cfg_dir=cfg_dir)
    out = out_text(proc)
    assert [e["magic"] for e in read_instances(data)["instances"] if e["kind"] == "runner"] == [T224_MAGIC], \
        "登记里的 magic 不是解析出来的那一个\n" + out
    assert f"magic={T224_MAGIC} symbol=XAUUSD" in flat(out), out
    assert proc.returncode == 0, _diag(proc)
    assert ready_labels(out) == [f"runner {T224_MAGIC}", "risk"], out
    assert read_run_manifest(data)["magics"] == [T224_MAGIC]


@pytest.mark.parametrize("mode", ["Demo", "PaperSoak"])
def test_t224_formal_start_refuses_a_risk_config_that_is_not_the_published_one(tmp_path, mode):
    """【0fe4730 上红】传合法的 config/risk-demo.toml（日亏上限 0.5 美元，O21-7 的全平演练配置）当
    -RiskConfig 跑正式启动：失败、错误点名风控配置的身份、零角色启动、没有连过网关。两种模式都
    这样（PaperSoak 的整交易日也要用对的那一份）。父提交上假角色照常起来了（Demo 那一支还先
    连了网关、查了报价）。"""
    cfg_dir = strategy_dir(tmp_path)
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json") as roles:
        if mode == "Demo":
            proc = demo_launch(tmp_path, roles, cfg_dir, "-RiskConfig", "config/risk-demo.toml")
        else:
            proc = launch(tmp_path, roles, "-RiskConfig", "config/risk-demo.toml", cfg_dir=cfg_dir)
        queries = roles.queries()
        out = out_text(proc)
        traces = started_roles(data, log_dir)
    assert proc.returncode != 0, f"-Mode {mode} 把 risk-demo.toml 当风控配置启动成功了\n" + out
    assert "risk-config-identity path" in flat(out) and "risk-demo.toml" in flat(out), out
    assert "未启动任何进程" in flat(out), out
    assert queries == [], "拒绝之前连了网关"
    assert traces == [], f"启动过角色：{traces}"


@pytest.mark.parametrize("mode", ["PaperSoak", "Demo"])
@pytest.mark.parametrize("wrong", ["risk-demo.toml", "outside-copy", "outside-demo"])
def test_t224_precheck_refuses_a_risk_config_that_is_not_the_published_one(tmp_path, mode, wrong):
    """【0fe4730 上红】-PrecheckOnly 照常跑到风控配置身份这一步：risk-demo.toml、树外一份内容相同的
    副本、树外的 risk-demo 副本，都拒绝——路径不是 <部署树>\\config\\risk.toml 就是不对。Demo 用
    -SkipGatewayCheck（不连终端）。"""
    cfg_dir = strategy_dir(tmp_path)
    if wrong == "risk-demo.toml":
        risk = "config/risk-demo.toml"
    else:
        source = REPO_ROOT / "config" / ("risk-demo.toml" if wrong == "outside-demo" else "risk.toml")
        risk = tmp_path / "outside" / source.name
        risk.parent.mkdir()
        risk.write_bytes(source.read_bytes())
    proc = run_ps1("-Mode", mode, "-ConfigDir", str(cfg_dir), "-LogDir", str(tmp_path / "demo"),
                   "-PythonExe", sys.executable, "-RiskConfig", str(risk),
                   *precheck_artifact_args(tmp_path), "-PrecheckOnly",
                   *(["-SkipGatewayCheck"] if mode == "Demo" else []))
    out = out_text(proc)
    assert proc.returncode != 0, f"{mode} / {wrong}：预检通过了\n" + _diag(proc)
    assert "risk-config-identity path" in flat(out), out
    assert "trade_mode" not in out             # Demo 的那一支连保险丝都没执行到


def test_t224_published_risk_config_passes_and_its_sha256_is_printed(tmp_path):
    """【0fe4730 上红】缺省的 -RiskConfig（部署树的 config/risk.toml）通过身份核对；输出里有这份文件
    实际字节的 sha256 和 HEAD 里那个 blob 的编号，部署记录照录的就是它。工作区是 CRLF、blob 是 LF
    （autocrlf=true 的检出）照样通过：只把行尾的差别当作同一份。"""
    proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(strategy_dir(tmp_path)),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   *precheck_artifact_args(tmp_path), "-PrecheckOnly")
    assert proc.returncode == 0, _diag(proc)
    out = flat(out_text(proc))
    assert "[X]" not in out, out
    working = (REPO_ROOT / "config" / "risk.toml").read_bytes()
    tree = subprocess.run(["git", "-C", str(REPO_ROOT), "ls-tree", "HEAD", "--", "config/risk.toml"],
                          capture_output=True, text=True, timeout=60, check=True).stdout.split()
    assert tree[0] == "100644" and tree[1] == "blob"
    assert "risk-config-identity" in out and f"HEAD blob {tree[2]}" in out, out
    assert f"sha256={hashlib.sha256(working).hexdigest()}" in out, out


def published_risk_blob() -> bytes:
    """部署树 HEAD 跟踪的 config/risk.toml 的字节（blob；LF）。"""
    proc = subprocess.run(["git", "-C", str(REPO_ROOT), "cat-file", "blob", "HEAD:config/risk.toml"],
                          capture_output=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def mini_deployment(base: Path, *, track_risk=True) -> Path:
    """最小的部署树（拷贝，不是工作区本身）：scripts/demo_run.ps1、scripts/config_check.py、src/、
    config/risk.toml（HEAD 跟踪的那份字节），git init 后提交（track_risk=False 时不提交 config/，
    工作副本留着——HEAD 里没有跟踪它）。被测的是拷进去的那一份 demo_run.ps1：它以自己所在的
    仓库为部署树，风控配置的身份就是对着这棵树的 HEAD 核对的。"""
    dep = base / "deploy"
    (dep / "scripts").mkdir(parents=True)
    shutil.copytree(REPO_ROOT / "src", dep / "src",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("demo_run.ps1", "config_check.py"):
        shutil.copy2(REPO_ROOT / "scripts" / name, dep / "scripts" / name)
    (dep / "config").mkdir()
    (dep / "config" / "risk.toml").write_bytes(published_risk_blob())
    git = ["git", "-C", str(dep), "-c", "user.name=t224 fixture", "-c", "user.email=t224@example.invalid"]
    subprocess.run(git + ["init", "-q"], check=True, capture_output=True, timeout=60)
    subprocess.run(git + ["add", "src", "scripts"] + (["config"] if track_risk else []),
                   check=True, capture_output=True, timeout=120)
    subprocess.run(git + ["-c", "commit.gpgsign=false", "commit", "-qm", "t224 fixture deployment"],
                   check=True, capture_output=True, timeout=60)
    return dep


def mini_precheck(tmp_path, dep) -> subprocess.CompletedProcess:
    return run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(strategy_dir(tmp_path)),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   "-RiskConfig", str(dep / "config" / "risk.toml"),
                   "-SessionsConfig", str(REPO_ROOT / "config" / "sessions.toml"),
                   *precheck_artifact_args(tmp_path), "-PrecheckOnly",
                   script=dep / "scripts" / "demo_run.ps1")


def test_t224_tracked_risk_config_is_compared_with_the_head_blob(tmp_path):
    """【0fe4730 上红】风控配置的内容对着部署树 HEAD 跟踪的 blob 比，口径同 T111b：改了一个数字
    （日亏限额 500 → 0.5）、混合行尾、裸 CR，都拒绝——-PrecheckOnly 也拒绝（父提交上不比，改过的
    那份照常通过预检）。工作副本和 blob 逐字节相同，或者是检出时把 LF 统一换成 CRLF 的那一种，
    才算同一份。打印的 sha256 始终是实际字节的。"""
    dep = mini_deployment(tmp_path)
    risk = dep / "config" / "risk.toml"
    blob = published_risk_blob()
    assert b"daily_loss_cap_usd = 500.0" in blob and b"\r" not in blob
    edited = blob.replace(b"daily_loss_cap_usd = 500.0", b"daily_loss_cap_usd = 0.5")
    cases = [
        ("只改了一个数字", edited, False),
        ("改了一个数字、又是 CRLF", edited.replace(b"\n", b"\r\n"), False),
        ("内容没改、行尾混合", blob.replace(b"\n", b"\r\n", 1), False),
        ("内容没改、有裸 CR", blob.replace(b"\n", b"\r", 1), False),
        ("内容没改、行尾统一，但不是合法 UTF-8",
         blob.replace("日".encode("utf-8"), b"\xff\xff\xff").replace(b"\n", b"\r\n"), False),
        ("工作副本和 blob 相同", blob, True),
        ("工作副本是检出成统一 CRLF 的", blob.replace(b"\n", b"\r\n"), True),
    ]
    for label, content, accepted in cases:
        risk.write_bytes(content)
        proc = mini_precheck(tmp_path, dep)
        out = flat(out_text(proc))
        if accepted:
            assert proc.returncode == 0, f"{label}：应当通过\n" + _diag(proc)
            assert "risk-config-identity" in out and "[X]" not in out, out
        else:
            assert proc.returncode != 0, f"{label}：这份工作副本通过了预检\n" + out
            assert "risk-config-identity content" in out, out
        # sha256 取实际字节（CRLF 的那份和 LF 的那份不是同一个数）
        assert f"sha256={hashlib.sha256(content).hexdigest()}" in out, f"{label}\n" + out


def test_t224_risk_config_untracked_at_head_is_refused(tmp_path):
    """【0fe4730 上红】部署树 HEAD 里没有跟踪 config/risk.toml（工作副本在、没提交）：核对不出
    "发布时选定的那一份"，拒绝。"""
    dep = mini_deployment(tmp_path / "untracked", track_risk=False)
    proc = mini_precheck(tmp_path, dep)
    out = flat(out_text(proc))
    assert proc.returncode != 0, "HEAD 没有跟踪 config/risk.toml，预检却通过了\n" + out
    assert "risk-config-identity not-at-head" in out, out


@pytest.mark.parametrize("code", ["toml_syntax", "invalid_config"])
def test_t224_paper_soak_refuses_a_config_the_runner_cannot_load(tmp_path, code):
    """【0fe4730 上红】PaperSoak 过去不解析配置，起完运行器才由运行器自己失败（它一起来就退，登记
    里留下一条）。现在两种模式都在启动前解析每个配置：装载不了的报出 error_code，不启动任何角色。"""
    data = _data_dir(tmp_path)
    text = {"toml_syntax": CONFIG_BROKEN_TOML, "invalid_config": CONFIG_NOT_LOADABLE}[code]
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, "-ReadinessTimeoutSec", "6",
                      cfg_dir=strategy_dir(tmp_path, text))
        traces = started_roles(data, tmp_path / "demo")
        out = out_text(proc)
    assert traces == [], f"装载不了的配置，却启动了角色：{traces}\n" + out
    assert proc.returncode != 0, _diag(proc)
    assert f"error_code={code}" in flat(out), out


def test_t224_launcher_takes_no_value_out_of_toml_text_itself():
    """【0fe4730 上红】静态钉：demo_run.ps1 不再自己从 TOML 文本里取 magic 或 symbol——三处
    Select-String 都没有了，这两个值只有一个来源（scripts/config_check.py 的解析结果）；风控配置
    的身份核对排在 Demo 保险丝和拉起角色之前。"""
    src = SCRIPT.read_text(encoding="utf-8-sig")
    assert "Select-String" not in src and "Groups[1].Value" not in src
    assert src.count("config_check.py") >= 2
    identity = src.index("risk-config-identity")
    assert identity < src.index("$demoFusePy = @'") < src.index('Start-DemoProcess "runner"')
    # 解析在每个用到 magic、symbol 的地方之前
    assert src.index("$configCheckPy $c.FullName") < src.index("magic $magic 重复")


# ------------------------------------------------ T225：全新启动前机器验空
# 过去的 Demo 保险丝只核对账户类型和各品种报价，不查持仓和挂单；执行器却在策略决策之前处理残留的全平
# 指令，连读不出的指令也按"要全平"处理。全新部署时账户和数据目录干不干净只靠人工核对（runbook §6.8
# 第 7 步的"前提"）。现在启动脚本在实例锁内、首个角色启动之前机器核对：
#   · "全新"= <DataDir>\live 里没有登记（instances.json 不存在或没有条目），并且本次配置的 magic 都
#     没有待恢复的执行日志条目（execution-journal-<magic>.jsonl 里没有还没有终态的 pending / sent /
#     unknown，没有撕裂行）。已有登记或未决执行的是恢复/重启路径：不做下面两项——那些路径上账户里
#     有仓是正常的，未决执行的核对和平仓减仓都要照旧。执行日志整个读不出来的不是这两条路里的任何
#     一条：判不了就拒绝启动（评审 S1）；
#   · 账户验空（Demo）：经预检网关查全品种持仓明细和活动挂单明细，按 magic 分组。任何一张都拒绝——
#     本配置的 magic 的（多空相抵的也算）、别的 magic 的、挂单；查询失败、返回 None、读不出来也拒绝；
#     离线的 -SkipGatewayCheck 只能报告"账户未查"；
#   · 残留控制文件（两种模式）：新 live 目录里有 halt.json、halt-risk-veto.json、killSwitch、全局或
#     分 magic 的 pause、对账阻断 reconcile-block-<magic>.json、不在本次配置里的 magic 的心跳文件和
#     旧版单文件 heartbeat.json、活动的全平指令（读不出的也算）、全平确认残件（flatten.ack-*）的任何
#     一项都拒绝。
# 假账户的内容由账户台账给出（fake_roles 的 account 参数）。

OTHER_MAGIC = 777001          # 不在本次配置里的 magic：别的策略或手工单留下的


def account_book(path: Path, *, positions=(), pending_orders=(), fail=(), none=()) -> Path:
    """假账户的台账：持仓明细、活动挂单明细、查不了的查询（"positions" / "pending_orders"，fail）、
    不抛错只是返回 None 的查询（none）。"""
    path.write_text(json.dumps({"positions": list(positions),
                                "pending_orders": list(pending_orders),
                                "fail": list(fail), "none": list(none)}), encoding="utf-8")
    return path


def held(magic, side="buy", volume=0.01, ticket=7000001, symbol="XAUUSD") -> dict:
    """一张持仓（票号是编的）。"""
    return {"ticket": ticket, "symbol": symbol, "side": side, "volume": volume, "magic": magic}


def placed(magic, kind="buy_limit", volume=0.01, ticket=7100001, symbol="XAUUSD") -> dict:
    """一张活动挂单。"""
    return {"ticket": ticket, "symbol": symbol, "kind": kind, "volume": volume, "magic": magic}


def account_queries(queries) -> list[dict]:
    """预检网关被问过的持仓 / 挂单明细。"""
    return [row for row in queries if row["event"] in ("positions", "pending_orders")]


def trade_requests(queries) -> list[dict]:
    return [row for row in queries if row["event"] == "trade"]


def journal_row(decision_id="d1", status="pending") -> str:
    """执行日志（execution-journal-<magic>.jsonl）的一行，字段同执行器写的。"""
    row = {"ts": "2026-11-30T00:00:00+00:00", "decision_id": decision_id, "status": status}
    if status == "pending":
        row.update(action="open", request_uuid="r1", symbol="XAUUSD", side="buy", volume=0.01,
                   comment="t225")
    return json.dumps(row)


def write_journal(data: Path, magic: int, *lines: str) -> None:
    live = data / "live"
    live.mkdir(parents=True, exist_ok=True)
    (live / f"execution-journal-{magic}.jsonl").write_text(
        "".join(line + "\n" for line in lines), encoding="utf-8")


def demo_precheck(tmp_path, roles, cfg_dir=None, *extra) -> subprocess.CompletedProcess:
    """Demo 模式的 -PrecheckOnly（假网关，不连终端）：预检是正式启动的预演，不启动任何进程。"""
    return run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir or two_magics(tmp_path)),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   "-GatewayConfig", str(tmp_path / "gateway.json"),
                   *precheck_artifact_args(tmp_path), "-PrecheckOnly", *extra,
                   timeout=120, env=roles.env)


def test_t225_fresh_demo_start_refuses_a_hedged_pair_of_the_configured_magic(tmp_path):
    """【351f4ab 上红】账户里本配置的 magic 一多一空各 0.01 手——净持仓是零，可账户里有两张仓。全新 Demo
    启动失败、零角色、零交易请求；输出里点名这个 magic、持仓 2 张。验空查的是全品种（不带品种参数）的
    持仓明细和活动挂单明细。父提交上保险丝不查持仓，照常起了四个角色。"""
    data = _data_dir(tmp_path)
    book = account_book(tmp_path / "account.json",
                        positions=[held(MAGIC, "buy"), held(MAGIC, "sell", ticket=7000002)])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_launch(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], f"账户里有多空相抵的两张仓，全新启动却起了角色：{traces}\n" + out
    assert proc.returncode != 0, "账户里有两张仓，全新 Demo 启动却成功了\n" + out
    said = flat(out)
    assert "全新启动（T225）" in said and "账户不是空的" in said, out
    assert (f"magic {MAGIC} 持仓 2 张（buy 0.01 XAUUSD #7000001、sell 0.01 XAUUSD #7000002"
                "；多空相抵也不算空）") in said, out
    assert "不启动任何进程" in said, out
    assert [(row["event"], row["symbol"]) for row in account_queries(queries)] == [
        ("positions", None), ("pending_orders", None)], queries
    assert trade_requests(queries) == []


@pytest.mark.parametrize("book_kind", ["pending-order", "other-magic"])
def test_t225_fresh_demo_start_refuses_a_pending_order_or_another_magics_position(tmp_path, book_kind):
    """【351f4ab 上红】(a) 本配置的 magic 的一张挂单（没有持仓）；(b) 别的 magic 的一张持仓——输出里
    单列在"别的 magic 的"下面，本配置的 magic 都点名著是零。各自：全新 Demo 启动失败、零角色、零交易
    请求。"""
    data = _data_dir(tmp_path)
    if book_kind == "pending-order":
        book = account_book(tmp_path / "account.json", pending_orders=[placed(MAGIC)])
    else:
        book = account_book(tmp_path / "account.json", positions=[held(OTHER_MAGIC)])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_launch(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], f"账户不空，全新启动却起了角色：{traces}\n" + out
    assert proc.returncode != 0, f"{book_kind}：账户不空，全新 Demo 启动却成功了\n" + out
    said = flat(out)
    assert "账户不是空的" in said and "不启动任何进程" in said, out
    if book_kind == "pending-order":
        assert (f"本配置的 magic：magic {MAGIC} 持仓 0 张，活动挂单 1 张"
                f"（buy_limit 0.01 XAUUSD #7100001）") in said, out
        assert "别的 magic 的：没有" in said, out
    else:
        assert f"别的 magic 的：magic {OTHER_MAGIC} 持仓 1 张（buy 0.01 XAUUSD #7000001）" in said, out
        assert (f"本配置的 magic：magic {MAGIC} 持仓 0 张，活动挂单 0 张；"
                f"magic {MAGIC_B} 持仓 0 张，活动挂单 0 张") in said, out
    assert trade_requests(queries) == []


RESIDUE_FILES = [
    ("halt.json", "halt.json", "{}"),
    ("halt-risk-veto.json", "halt-risk-veto.json", "{}"),
    ("killSwitch", "killSwitch", ""),
    (f"pause-{MAGIC}.json", f"pause-{MAGIC}.json", '{"paused": true, "reason": "left over"}'),
    ("pause.json", "pause.json", '{"paused": true}'),
    (f"commands/flatten.json", "commands\\flatten.json——活动全平指令（id 0f0f0f0f",
     json.dumps({"command": "flatten_all", "id": "0f0f0f0f", "reason": "drill",
                 "ts": "2026-11-30T00:00:00+00:00"})),
    (f"commands/flatten.ack-{MAGIC}", f"commands\\flatten.ack-{MAGIC}",
     json.dumps({"magic": MAGIC, "id": "0f0f0f0f", "closed": 1, "ts": "2026-11-30T00:00:00+00:00"})),
    # 评审建议 S2、S3 加的三条：对账阻断（闸门每次开仓都读，存在即挡，和 pause-<magic>.json 是同一件事的
    # 两个文件）；不在本次配置里的 magic 的心跳文件和旧版单文件心跳（风控每一轮读 live 下全部心跳文件，
    # 没有人更新的那一份会让新的风控第一轮就写 halt.json）
    (f"reconcile-block-{MAGIC}.json", f"reconcile-block-{MAGIC}.json",
     json.dumps({"magic": MAGIC, "paused": True, "ts": "2026-11-30T00:00:00+00:00"})),
    (f"heartbeat-{OTHER_MAGIC}.json", f"heartbeat-{OTHER_MAGIC}.json（不在本次配置里的 magic 的心跳文件",
     json.dumps({"runner_alive": True, "ts": "2026-11-01T00:00:00+00:00", "pid": 1, "component": "runner"})),
    ("heartbeat.json", "heartbeat.json（旧版单文件心跳",
     json.dumps({"runner_alive": True, "ts": "2026-11-01T00:00:00+00:00"})),
]


@pytest.mark.parametrize("relative, marker, content", RESIDUE_FILES, ids=[row[0] for row in RESIDUE_FILES])
def test_t225_fresh_demo_start_refuses_residual_control_files(tmp_path, relative, marker, content):
    """全新启动的 live 目录里有残留的控制文件——halt.json、killSwitch、分 magic 的 pause、风险否决文件
    （halt-risk-veto.json）、全局 pause.json、活动的全平指令、全平指令的确认残件：七条在 351f4ab 上红。
    评审之后加了 reconcile-block-<magic>.json、不在本次配置里的 magic 的心跳文件、旧版单文件 heartbeat.json：
    三条在 5e0431c 上红（那时清单里没有它们，照常起角色）。各自拒绝启动，输出里点名文件，零角色、零交易
    请求；文件原样留着（由维护流程处置，脚本不动它）。"""
    data = _data_dir(tmp_path)
    live = data / "live"
    (live / relative).parent.mkdir(parents=True, exist_ok=True)
    (live / relative).write_text(content, encoding="utf-8")
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json") as roles:
        proc = demo_launch(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], f"live 里有 {relative}，全新启动却起了角色：{traces}\n" + out
    assert proc.returncode != 0, f"live 里有 {relative}，全新 Demo 启动却成功了\n" + out
    said = flat(out)
    assert f"残留控制文件：{marker}" in said, out
    assert "残留的控制文件" in said and "不启动任何进程" in said, out
    assert trade_requests(queries) == []
    assert (live / relative).read_text(encoding="utf-8") == content


def test_t225_a_heartbeat_of_a_configured_magic_is_not_residue(tmp_path):
    """【改前改后都绿】残留清单里的心跳文件只有不在本次配置里的 magic 的那一种（评审 S3 的范围）：本次配置的
    magic 的心跳会被刚启动的运行器在第一轮覆盖掉（T222：运行器完成一轮之后才起风控），风控读到的不是旧的。
    空的全新目录里多一个 heartbeat-<本次配置的 magic>.json：不算残留，预检通过。"""
    data = _data_dir(tmp_path)
    (data / "live").mkdir(parents=True)
    (data / "live" / f"heartbeat-{MAGIC}.json").write_text(
        json.dumps({"runner_alive": True, "ts": "2026-11-01T00:00:00+00:00", "pid": 1}), encoding="utf-8")
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json") as roles:
        proc = demo_precheck(tmp_path, roles)
    assert proc.returncode == 0, _diag(proc)
    said = flat(out_text(proc))
    assert "全新启动（T225）" in said and "没有残留的控制文件" in said and "[X]" not in said, said
    assert "残留控制文件" not in said, said


def test_t225_fresh_demo_start_refuses_a_corrupt_flatten_command(tmp_path):
    """【351f4ab 上红】live\\commands\\flatten.json 不是合法 JSON。执行器把读不出的指令当成"要全平"
    （一启动就全平），所以按有残留处理：拒绝启动，输出里点名文件并说明这一点；零角色、零交易请求。"""
    data = _data_dir(tmp_path)
    (data / "live" / "commands").mkdir(parents=True)
    (data / "live" / "commands" / "flatten.json").write_text("{ not json !!", encoding="utf-8")
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json") as roles:
        proc = demo_launch(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], f"坏的全平指令在，全新启动却起了角色：{traces}\n" + out
    assert proc.returncode != 0, "坏的全平指令在，全新 Demo 启动却成功了\n" + out
    said = flat(out)
    assert "commands\\flatten.json" in said and "读不出" in said and "要全平" in said, out
    assert trade_requests(queries) == []


@pytest.mark.parametrize("failed", ["positions", "pending_orders"])
def test_t225_fresh_demo_start_refuses_when_the_account_cannot_be_read(tmp_path, failed):
    """【351f4ab 上红】持仓明细 / 活动挂单明细查不出来（假网关抛连接类异常）：查不了不等于空，拒绝启动
    并说明是读不出来；零角色、零交易请求。"""
    data = _data_dir(tmp_path)
    book = account_book(tmp_path / "account.json", fail=[failed])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_launch(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], f"{failed} 查不出来，全新启动却起了角色：{traces}\n" + out
    assert proc.returncode != 0, f"{failed} 查不出来，全新 Demo 启动却成功了\n" + out
    said = flat(out)
    assert "读不出来" in said and "FakeGatewayUnavailable" in said, out
    assert "不启动任何进程" in said, out
    assert [row for row in queries if row["event"] == failed and row.get("failed")], queries
    assert trade_requests(queries) == []


def test_t225_fresh_demo_start_refuses_leftovers_on_symbols_that_are_not_configured(tmp_path):
    """【改前改后都绿】（评审 S4；变异 M01b 存活）本次配置只有 XAUUSD：本配置的 magic 在 BTCUSD 上的一张仓、
    别的 magic 在 EURUSD 上的一张挂单。验空查的是全品种，照样拒绝、照样点名品种和 magic；零角色、零交易请求。
    实现在 5e0431c 上就是对的，这条是补回归保护——只保留本次配置品种的持仓和挂单的放宽会死在这里。"""
    data = _data_dir(tmp_path)
    book = account_book(tmp_path / "account.json",
                        positions=[held(MAGIC, symbol="BTCUSD")],
                        pending_orders=[placed(OTHER_MAGIC, symbol="EURUSD")])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_launch(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], f"非配置品种上有遗留，全新启动却起了角色：{traces}\n" + out
    assert proc.returncode != 0, "非配置品种上有遗留，全新 Demo 启动却成功了\n" + out
    said = flat(out)
    assert (f"本配置的 magic：magic {MAGIC} 持仓 1 张（buy 0.01 BTCUSD #7000001），活动挂单 0 张"
            f"；magic {MAGIC_B} 持仓 0 张，活动挂单 0 张") in said, out
    assert f"别的 magic 的：magic {OTHER_MAGIC} 持仓 0 张，活动挂单 1 张（buy_limit 0.01 EURUSD #7100001）" in said, out
    assert "不启动任何进程" in said, out
    assert trade_requests(queries) == []


@pytest.mark.parametrize("none", ["positions", "pending_orders"])
def test_t225_fresh_demo_start_refuses_when_the_gateway_returns_none(tmp_path, none):
    """【改前改后都绿】（评审 S4；变异 M03b 存活）持仓明细 / 活动挂单明细的查询没有抛错、只是返回 None——
    真网关的 AccountService 不会这样（查不到就抛错，成功才给列表），这是接口层面的兜底：查不了不等于空，拒绝启动
    并说明；零角色、零交易请求。实现在 5e0431c 上就是对的，这条是补回归保护（返回 None 时放行的变异会死在这里）。"""
    data = _data_dir(tmp_path)
    book = account_book(tmp_path / "account.json", none=[none])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_launch(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], f"{none} 返回 None，全新启动却起了角色：{traces}\n" + out
    assert proc.returncode != 0, f"{none} 返回 None，全新 Demo 启动却成功了\n" + out
    said = flat(out)
    assert "读不出来" in said and "None" in said and "不启动任何进程" in said, out
    assert [row for row in queries if row["event"] == none and row.get("none")], queries
    assert trade_requests(queries) == []


def test_t225_fresh_paper_soak_start_refuses_residual_control_files(tmp_path):
    """【351f4ab 上红】残留控制文件的核对不连终端，两种模式的全新启动都做：PaperSoak 的新 live 目录里
    有 killSwitch 也拒绝启动，零角色。"""
    data = _data_dir(tmp_path)
    (data / "live").mkdir(parents=True)
    (data / "live" / "killSwitch").write_text("", encoding="utf-8")
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles)
        out = out_text(proc)
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], f"live 里有 killSwitch，PaperSoak 的全新启动却起了角色：{traces}\n" + out
    assert proc.returncode != 0, "live 里有 killSwitch，PaperSoak 的全新启动却成功了\n" + out
    assert "残留控制文件：killSwitch" in flat(out) and "不启动任何进程" in flat(out), out


def test_t225_precheck_with_the_gateway_refuses_a_dirty_account(tmp_path):
    """【351f4ab 上红】带网关的 -PrecheckOnly（假网关）是正式启动的预演：账户里有本配置 magic 的持仓，
    预检不过（退出码 1），点名 magic。"""
    data = _data_dir(tmp_path)
    book = account_book(tmp_path / "account.json", positions=[held(MAGIC)])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_precheck(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], traces
    assert proc.returncode == 1, "账户里有持仓，预检却通过了\n" + _diag(proc)
    said = flat(out)
    assert "账户不是空的" in said and f"magic {MAGIC} 持仓 1 张" in said, out
    assert "检查完成" not in said, out
    assert [row["event"] for row in account_queries(queries)] == ["positions", "pending_orders"], queries


def test_t225_offline_precheck_reports_the_account_as_unchecked_and_still_scans_the_live_dir(tmp_path):
    """【351f4ab 上红】runbook §6.8 第 2 步的离线预检（-PrecheckOnly + -SkipGatewayCheck）不连终端：
    残留控制文件那部分照样核对；账户那一项只能报告"账户未查"，不能写成通过。退出码仍是 0——T51 的
    契约：离线那部分过了，到了等待网关的边界。往 live 里放一个 halt.json 再跑：退出码 1，点名文件。"""
    args = ("-ConfigDir", str(two_magics(tmp_path)), "-LogDir", str(tmp_path / "demo"),
            "-PythonExe", sys.executable, *precheck_artifact_args(tmp_path),
            "-SkipGatewayCheck", "-PrecheckOnly")
    proc = run_ps1("-Mode", "Demo", *args)
    out = out_text(proc)
    assert proc.returncode == 0, _diag(proc)
    said = flat(out)
    assert "账户未查" in said and "gateway skipped" in said, out
    assert "全新启动（T225）" in said and "[X]" not in said, out
    assert not [ln for ln in out.splitlines() if "[OK]" in ln and "账户" in ln], out
    (_data_dir(tmp_path) / "live" / "halt.json").write_text("{}", encoding="utf-8")
    proc = run_ps1("-Mode", "Demo", *args)
    out = out_text(proc)
    assert proc.returncode == 1, "预检的目录里有 halt.json，离线预检却通过了\n" + _diag(proc)
    said = flat(out)
    assert "残留控制文件：halt.json" in said and "不启动任何进程" in said, out
    assert "账户未查" in said, out                    # 残留照报，账户那一项也照样是"未查"


def test_t225_settled_execution_journal_is_still_a_fresh_start(tmp_path):
    """【351f4ab 上红】执行日志里只有已经有终态的决策（pending → rejected）：没有待恢复的条目，仍是全新
    启动——账户里有本 magic 的持仓照样拒绝，零角色。"""
    data = _data_dir(tmp_path)
    write_journal(data, MAGIC, journal_row(), journal_row(status="rejected"))
    book = account_book(tmp_path / "account.json", positions=[held(MAGIC)])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_launch(tmp_path, roles)
        out = out_text(proc)
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], f"执行日志没有未决项，账户里有持仓，却起了角色：{traces}\n" + out
    assert proc.returncode != 0, "执行日志没有未决项（仍是全新启动），账户里有持仓，启动却成功了\n" + out
    assert "全新启动（T225）" in flat(out) and "账户不是空的" in flat(out), out


@pytest.mark.parametrize("what, expected", [
    ("pending", "pending 1"), ("sent", "sent 1"), ("unknown", "unknown 1"),
    ("torn", "撕裂/损坏行 1")])
def test_t225_an_unsettled_execution_journal_is_the_recovery_path_not_a_fresh_start(
        tmp_path, what, expected):
    """【351f4ab 上红】live 里没有登记，但本次配置的 magic 的执行日志里有待恢复的条目——没有终态的
    pending、发出后没有回音的 sent、结果未知的 unknown、撕裂 / 损坏的行——不是全新启动，是恢复路径（执行器
    启动时核对这些未决执行）：预检不做账户验空，账户里有本 magic 的仓位也不拦，输出里点名文件和原因。
    整个文件读不出来的那一种不再走这条路：判不了就拒绝启动，见下一条（评审 S1）。"""
    data = _data_dir(tmp_path)
    write_journal(data, MAGIC, *{
        "pending": [journal_row()],
        "sent": [journal_row(), journal_row(status="sent")],
        "unknown": [journal_row(), journal_row(status="unknown")],
        "torn": [journal_row(), "{ not json !!"]}[what])
    book = account_book(tmp_path / "account.json", positions=[held(MAGIC)])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_precheck(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
    assert proc.returncode == 0, f"执行日志里有 {what}：恢复路径的预检没过\n" + _diag(proc)
    said = flat(out)
    assert "不是全新启动" in said and f"execution-journal-{MAGIC}.jsonl" in said and expected in said, out
    assert "账户不是空的" not in said and account_queries(queries) == [], queries


@pytest.mark.parametrize("how", ["precheck", "start"])
def test_t225_an_unreadable_execution_journal_refuses_to_start(tmp_path, how):
    """【5e0431c 上红】（评审 S1）本次配置的 magic 的执行日志整个读不出来（名字被一个目录占着）：判不了这次
    是不是全新启动——既不能按全新启动去验空、查残留，也不能按恢复路径放过去。评审的探针 P24 就是这个现场：
    live 里放着 halt.json、账户里有本 magic 的仓位，5e0431c 上只因为执行日志读不出来，预检照样"检查完成"
    （"start" 那一支照常起角色）——验空和残留核对两项都被跳过了。现在拒绝启动：输出里点名是哪个文件读不出来，
    不启动任何进程；没有做账户验空（没有被问持仓和挂单）、零交易请求；-PrecheckOnly 同样不过。"""
    data = _data_dir(tmp_path)
    journal = data / "live" / f"execution-journal-{MAGIC}.jsonl"
    journal.mkdir(parents=True)                 # 名字被一个目录占着：读不出来
    (data / "live" / "halt.json").write_text("{}", encoding="utf-8")
    book = account_book(tmp_path / "account.json", positions=[held(MAGIC)])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_precheck(tmp_path, roles) if how == "precheck" else demo_launch(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
        traces = started_roles(data, tmp_path / "demo")
    assert traces == [], f"执行日志读不出来，却起了角色：{traces}\n" + out
    assert proc.returncode == 1, f"执行日志读不出来，{how} 却没有拒绝\n" + _diag(proc)
    said = flat(out)
    assert "执行日志读不出来" in said and f"execution-journal-{MAGIC}.jsonl" in said, out
    assert "不启动任何进程" in said and "检查完成" not in said, out
    # 不是按恢复路径放过去的（恢复路径那一行的标记），也没有被当成全新启动去验空
    assert "不是全新启动（T225" not in said and "全新启动（T225）" not in said, out
    assert "账户验空" not in said and "账户不是空的" not in said, out
    assert account_queries(queries) == [] and trade_requests(queries) == [], queries


def test_t225_an_unsettled_journal_on_the_second_magic_is_the_recovery_path(tmp_path):
    """【改前改后都绿】（评审 S4；变异 M23 存活）未决项在排序后第二个 magic 的执行日志里，第一个 magic 没有
    日志：同样是恢复路径——预检不做账户验空，账户里正好有这个 magic 的仓位也不拦（按全新启动去验空的话，合法的
    恢复会被错拦），输出里点名那一个文件。实现原来就是每个 magic 都看，这条是补回归保护（只看排序后第一个
    magic 的放宽会死在这里）。"""
    data = _data_dir(tmp_path)
    write_journal(data, MAGIC_B, journal_row())
    book = account_book(tmp_path / "account.json", positions=[held(MAGIC_B)])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_precheck(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
    assert proc.returncode == 0, "未决项在第二个 magic 的日志里：恢复路径的预检没过\n" + _diag(proc)
    said = flat(out)
    assert "不是全新启动" in said and f"execution-journal-{MAGIC_B}.jsonl" in said and "pending 1" in said, out
    assert f"execution-journal-{MAGIC}.jsonl" not in said, out       # 第一个 magic 没有日志，不该被点名
    assert "账户不是空的" not in said and account_queries(queries) == [], queries


def test_t225_an_empty_registry_counts_as_no_registry(tmp_path):
    """【改前改后都绿】（评审 §3 顺带提到的缺口）instances.json 在、条目是空数组：和没有这个文件一样算"没有
    登记"，是全新启动——账户里有持仓就拒绝并点名；账户是空的、目录也干净就通过；账户是空的、live 里有 halt.json
    就按残留拒绝。"""
    data = _data_dir(tmp_path)
    cfg_dir = two_magics(tmp_path)              # 要预检三次：策略配置目录由这里建好传进去
    write_instances(data, [])
    assert read_instances(data)["instances"] == []
    book = account_book(tmp_path / "account.json", positions=[held(MAGIC)])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        with_position = demo_precheck(tmp_path, roles, cfg_dir)
        dirty = flat(out_text(with_position))
        account_book(book)
        empty = demo_precheck(tmp_path, roles, cfg_dir)
        clean = flat(out_text(empty))
        (data / "live" / "halt.json").write_text("{}", encoding="utf-8")
        halted_run = demo_precheck(tmp_path, roles, cfg_dir)
        halted = flat(out_text(halted_run))
    assert with_position.returncode == 1, "登记是空的、账户里有持仓，预检却通过了\n" + dirty
    assert "账户不是空的" in dirty and f"magic {MAGIC} 持仓 1 张" in dirty, dirty
    assert empty.returncode == 0, "登记是空的、账户是空的、目录干净，预检却没过\n" + clean
    assert "全新启动（T225）" in clean and "没有残留的控制文件" in clean and "[X]" not in clean, clean
    assert halted_run.returncode == 1, "登记是空的、live 里有 halt.json，预检却通过了\n" + halted
    assert "残留控制文件：halt.json" in halted, halted


def test_t225_unsettled_execution_journal_with_a_position_still_starts(tmp_path):
    """【改前改后都绿】对照：live 里没有登记，本次配置的 magic 的执行日志里有一条还没有终态的 pending，
    账户里又有本 magic 的仓位——恢复路径，不是全新启动：不做账户验空，启动照常成功（执行器启动时核对
    这条未决执行、照常管理仓位）；预检网关没有被问持仓和挂单。"""
    data = _data_dir(tmp_path)
    write_journal(data, MAGIC, journal_row())
    book = account_book(tmp_path / "account.json", positions=[held(MAGIC)])
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        proc = demo_launch(tmp_path, roles)
        out, queries = out_text(proc), roles.queries()
    assert proc.returncode == 0, "执行日志有未决项、账户有仓（恢复路径），启动却被拦住了\n" + _diag(proc)
    assert "账户不是空的" not in flat(out) and "role-not-ready" not in out, out
    assert account_queries(queries) == [], queries
    assert trade_requests(queries) == []
    assert read_run_manifest(data)["runs"][-1]["kind"] == "start"


def fixed_deployment(base: Path) -> tuple[Path, str]:
    """固定部署用的最小部署树（游离在它自己的 HEAD 上），给带 -DeploymentSha 的正式启动用——对照用例
    要走"已有登记"的恢复 / 重启路径，而不带 -DeploymentSha 时登记表非空一律被拒：
    scripts\\demo_run.ps1、config_check.py、live_supervisor.py、save_run_evidence.ps1 是仓库里的那几份；
    三个角色入口是空壳——假角色在读脚本之前就接管了，万一没接管，空壳也只是退出，不连任何终端；
    src\\ 整个拷贝；config\\risk.toml 是部署树 HEAD 跟踪的那份字节。返回 (部署树, SHA)。"""
    dep = base / "deploy"
    (dep / "scripts").mkdir(parents=True)
    shutil.copytree(REPO_ROOT / "src", dep / "src",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("demo_run.ps1", "config_check.py", "live_supervisor.py", "save_run_evidence.ps1"):
        shutil.copy2(REPO_ROOT / "scripts" / name, dep / "scripts" / name)
    for name in ("live_runner.py", "risk_process.py", "live_reconcile.py"):
        (dep / "scripts" / name).write_text(
            "import sys\nsys.exit('t225 fixture: role entry stub, nothing runs here')\n",
            encoding="utf-8")
    (dep / "config").mkdir()
    (dep / "config" / "risk.toml").write_bytes(published_risk_blob())
    git = ["git", "-C", str(dep), "-c", "user.name=t225 fixture", "-c", "user.email=t225@example.invalid"]
    subprocess.run(git + ["init", "-q"], check=True, capture_output=True, timeout=60)
    subprocess.run(git + ["add", "src", "scripts", "config"], check=True, capture_output=True, timeout=120)
    subprocess.run(git + ["-c", "commit.gpgsign=false", "commit", "-qm", "t225 fixture deployment"],
                   check=True, capture_output=True, timeout=60)
    sha = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True,
                         timeout=60).stdout.strip()
    subprocess.run(git + ["checkout", "--detach", "-q", sha], check=True, capture_output=True, timeout=60)
    return dep, sha


def fixed_demo_launch(tmp_path, roles, dep, sha, cfg_dir, *extra, prelude=None) -> subprocess.CompletedProcess:
    """固定部署（带 -DeploymentSha）的 Demo 正式启动：被测的是部署树里那一份 demo_run.ps1，假网关 +
    假角色。除部署树里的 config\\risk.toml 和仓库的 config\\sessions.toml（只读）之外，路径都在临时
    目录下，部署树自己一直是干净的。同一个用例要启动两次，策略配置目录由调用方建好传进来。
    prelude（T226）：调脚本之前先点源的 .ps1（run_ps1）。"""
    return run_ps1("-Mode", "Demo", "-ConfigDir", str(cfg_dir),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   "-GatewayConfig", str(tmp_path / "gateway.json"),
                   "-RiskConfig", str(dep / "config" / "risk.toml"),
                   "-SessionsConfig", str(REPO_ROOT / "config" / "sessions.toml"),
                   "-DeploymentSha", sha, "-MinFreeGB", "0",
                   *precheck_artifact_args(tmp_path),
                   timeout=300, env=roles.env, script=dep / "scripts" / "demo_run.ps1",
                   prelude=prelude)


def _stop_registered_trees(data: Path) -> None:
    """按登记结束这次启动的启动器整棵树，等到都不在为止——和 fake_roles 退出时做的是同一件事，
    只是先不写停机文件（停机文件会让下一次启动的假角色一起来就退）。T245 8.1 起只结束真实清理
    名单（_owned_trees_to_end）：被测脚本登记、夹具经句柄核过创建时刻的启动器。"""
    _force_end_trees(data)
    left = _owned_trees_to_end(data)
    assert not left, f"登记过的启动器还有没退出的：{left}"


@pytest.mark.parametrize("variant", ["restart", "recover"])
def test_t225_registered_deployment_with_a_position_still_restarts(tmp_path, variant):
    """【改前改后都绿】对照（裁决："另以已有登记和持仓的合法恢复验证平仓仍可执行"）。固定部署（带
    -DeploymentSha，游离 HEAD）第一次启动时账户是空的；之后账户里有了本 magic 的一张仓位。再启动一次
    ——登记在：restart 是四个角色都还活着（跳过它们，运行窗追加 restart）；recover 是整棵树都已经退出
    （登记留着，全部补起，运行窗追加 start）。这是恢复 / 重启路径，不是全新启动：不做账户验空，启动照常
    成功，预检网关没有被问持仓和挂单。平仓腿不经过启动脚本——已有仓位的运行器不等待、全平指令第一轮
    就被消费，见 tests/test_t222_startup_readiness.py 的
    test_a_runner_with_a_position_does_not_wait_and_flattens_as_usual（T225 不动运行器）。"""
    dep, sha = fixed_deployment(tmp_path)
    cfg_dir = two_magics(tmp_path)
    data = _data_dir(tmp_path)
    book = tmp_path / "account.json"              # 第一次启动时还没有这个文件：账户是空的
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", account=book) as roles:
        first = fixed_demo_launch(tmp_path, roles, dep, sha, cfg_dir)
        assert first.returncode == 0, "空账户的全新启动就失败了\n" + _diag(first)
        assert sorted(e["kind"] for e in read_instances(data)["instances"]) == [
            "reconcile", "risk", "runner", "runner"], read_instances(data)
        account_book(book, positions=[held(MAGIC)])
        if variant == "recover":
            _stop_registered_trees(data)
        roles.record.unlink()
        second = fixed_demo_launch(tmp_path, roles, dep, sha, cfg_dir)
        out, queries = out_text(second), roles.queries()
    assert second.returncode == 0, f"{variant}：登记在、账户里有本 magic 的仓位，再启动却被拦住了\n" + _diag(second)
    said = flat(out)
    assert "账户不是空的" not in said and "读不出来" not in said, out
    assert "role-not-ready" not in out, out
    assert account_queries(queries) == [], f"{variant}：恢复 / 重启路径不该查账户验空\n{queries}"
    assert trade_requests(queries) == []
    assert [run["kind"] for run in read_run_manifest(data)["runs"]] == [
        "start", "restart" if variant == "restart" else "start"]


def test_t225_launcher_gates_a_fresh_start_inside_the_lock_before_the_first_role():
    """【351f4ab 上红；评审之后补的三项在 5e0431c 上红】静态钉：全新启动的三件事——判定（登记 + 执行日志的
    未决项）、账户验空（保险丝源码里的 positions() / pending_orders()，不带品种 = 全品种）、残留控制文件清单——
    都在 instances.lock 独占之后、第一个角色（Start-DemoProcess "runner"）之前；验空只在全新启动的参数里才带
    （--account-empty），恢复 / 重启路径不带；离线分支报告账户未查。清单里的对账阻断和别的心跳、执行日志读不出来
    就拒绝的那一段，也都在这同一个位置里。"""
    src = SCRIPT.read_text(encoding="utf-8-sig")
    lock = src.index("[IO.FileShare]::None")
    judged = src.index("全新启动（T225）")
    assert lock < judged < src.index('"--account-empty"') < src.index('Start-DemoProcess "runner"')
    assert src.index("残留的控制文件") < src.index('Start-DemoProcess "runner"')
    assert lock < src.index("执行日志读不出来：{0}") < src.index('Start-DemoProcess "runner"')
    for name in ("halt.json", "halt-risk-veto.json", "killSwitch", "pause.json", "pause-*.json",
                 "reconcile-block-", "不在本次配置里的 magic 的心跳", "旧版单文件心跳",
                 "flatten.json", "flatten.ack-*", "execution-journal-{0}.jsonl"):
        assert name in src, f"残留控制文件清单里少了 {name}"
    assert "不是全新启动" in src and "账户未查" in src
    fuse = fuse_source()
    assert "gw.account.positions()" in fuse and "gw.account.pending_orders()" in fuse
    assert "st = gw.account.state()" in fuse and "q = gw.market.quote(s)" in fuse   # 假网关认的就是这两行


# ------------------------------------------------ 生命周期（R8-I6 → T55）

def test_precheck_preserves_unverifiable_legacy_registry(tmp_path):
    """预检拒绝旧身份且不改登记，不凭 basename 宣称可安全补起。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    args = precheck_artifact_args(tmp_path)
    data = _data_dir(tmp_path)
    with fake_live_instance("runner") as (pid, started):
        write_instances(data, [registry_entry(pid, "runner", "PaperSoak",
                                              MAGIC, started)])
        before = (data / "live" / "instances.json").read_bytes()
        proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                       *args, "-PythonExe", sys.executable, "-PrecheckOnly")
        assert proc.returncode == 1, _diag(proc)
        assert "verified-tree-required" in out_text(proc)
        assert (data / "live" / "instances.json").read_bytes() == before


def test_legacy_pids_txt_not_used_for_detection(tmp_path):
    """pids.txt 只是追加式历史日志（T55）：里面的存活 PID 不再参与
    检测——检测唯一来源是 <DataDir>/live/instances.json。"""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    log_dir = tmp_path / "demo"
    log_dir.mkdir()
    (log_dir / "pids.txt").write_text(
        f"{os.getpid()}\trunner\t{MAGIC}\tC:\\\\old.log\tPaperSoak\t"
        "2026-10-27T00:00:00.0000000Z\n", encoding="utf-8")
    proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                   "-LogDir", str(log_dir), *precheck_artifact_args(tmp_path),
                   "-PythonExe", sys.executable, "-PrecheckOnly")
    assert proc.returncode == 0, _diag(proc)
    assert f"runner/{MAGIC}" not in out_text(proc)


def test_dead_legacy_registry_requires_verified_tree_before_replacement(tmp_path):
    """A dead launcher alone cannot prove its workers are dead."""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "strategy.toml").write_text(CONFIG_VOLUME_001_FULL, encoding="utf-8")
    write_instances(_data_dir(tmp_path),
                    [registry_entry(_dead_pid(), "runner", "PaperSoak", MAGIC)])
    before = (_data_dir(tmp_path) / "live" / "instances.json").read_bytes()
    proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                   *precheck_artifact_args(tmp_path), "-PythonExe", sys.executable, "-PrecheckOnly")
    assert proc.returncode == 1, _diag(proc)
    assert "verified-tree-required" in out_text(proc)
    assert (_data_dir(tmp_path) / "live" / "instances.json").read_bytes() == before


# ------------------------------------------------ T180：锚点证据留存（save_run_evidence.ps1）

SAVE_EVIDENCE = REPO_ROOT / "scripts" / "save_run_evidence.ps1"


def run_save_evidence(live, run_index, manifest, launcher, instances):
    """直接 -File 执行留存脚本（run_ps1 固定指向 demo_run.ps1）。"""
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(SAVE_EVIDENCE), "-LiveDir", str(live), "-RunIndex", str(run_index),
         "-Manifest", str(manifest), "-Launcher", str(launcher),
         "-Instances", str(instances)],
        capture_output=True, timeout=120)


def test_save_run_evidence_copies_bytes_and_prints_sha256(tmp_path):
    """demo_run.ps1 部署启动的留存步：三副本原字节 + 输出各 sha256。"""
    live = tmp_path / "live"
    live.mkdir()
    srcs = {}
    for name, body in (("manifest", '{"schema_version":1,"runs":[1]}'),
                       ("launcher", '{"started_utc":"2026-11-12T04:35:01Z"}'),
                       ("instances", '{"schema_version":1,"instances":[]}')):
        srcs[name] = tmp_path / f"{name}.json"
        srcs[name].write_text(body, encoding="utf-8")
    proc = run_save_evidence(live, 0, srcs["manifest"], srcs["launcher"], srcs["instances"])
    assert proc.returncode == 0, _diag(proc)
    out = out_text(proc)
    run0 = live / "evidence" / "run-0"
    for name, src in srcs.items():
        dst = run0 / f"{name}.json"
        assert dst.read_bytes() == src.read_bytes()
        digest = hashlib.sha256(src.read_bytes()).hexdigest()
        assert f"evidence run-0/{name}.json sha256={digest}" in out


def test_save_run_evidence_fails_closed_on_missing_source(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    src = tmp_path / "manifest.json"
    src.write_text("{}", encoding="utf-8")
    proc = run_save_evidence(live, 2, src, tmp_path / "nope.json", src)
    assert proc.returncode == 1
    out = proc.stdout.decode("utf-8", errors="replace")
    assert "[X] evidence run-2/launcher.json retention failed" in out
    assert "anchor evidence incomplete" in out


def test_demo_run_wires_demo_mode_retention_and_fails_closed():
    """Demo 启动路径必须接上留存步且失败退出 1（PaperSoak 不留存）。"""
    src = SCRIPT.read_text(encoding="utf-8-sig")
    assert 'save_run_evidence.ps1' in src and "-RunIndex" in src
    assert "锚点证据留存不完整" in src
    assert 'if ($Mode -eq "Demo") {\n        Write-Host ""' in src


# ------------------------------------------------ T226：宣布部署完成之前的核对、部分启动失败的处置、唯一的完成时刻
# 拿到 PID、登记成功、四个角色都能工作，是三个不同的时刻。以往启动末尾没有逐个角色的最终核对：对账一起来
# 就退出，或者一直只发不带 reconcile_clean 的心跳，启动照样"成功"、写运行窗、留存锚点证据、退出码 0。现在
# 四个角色都起来之后，在 instances.lock 内再做一次最终核对（上限同 -ReadinessTimeoutSec），全部通过才取完成
# 时刻、写运行窗：
#   · 四棵登记的进程树都在，形状是 supervisor 认的那一种（启动器 → 解释器 + conhost）：启动器的 PID 和创建
#     时刻对得上登记，命令行和登记的 argv 一致；解释器的命令行（首项除外）和登记一致、映像是 Python；别的
#     后代一律算不对；树里没有 terminal64.exe 之类的东西；
#   · 心跳里的 worker PID 属于登记的树，心跳不早于登记的启动时刻（T222 的就绪核对原样再用），心跳里的
#     deployment_sha 就是本次部署的；
#   · 两个运行器都已完成一轮（T222）；风控的心跳带 risk_cycle_ok（T222）；对账的心跳带 reconcile_clean=True，
#     并且本次配置的每个 magic 的 expected-<magic>.json 都在——对账进程读不到某个 magic 的意图时不会报错，
#     只对读到的那些判 clean；
#   任一项在上限内不成立：点名哪个角色、哪一条，非零退出。
# 启动阶段（第一个角色启动之后）的任何失败都走同一套处置：不停任何进程、登记不动、输出里列出已启动角色的
# PID 和创建时刻、写 killSwitch（风控下一轮写 halt、开仓腿被拒；平仓、减仓、全平照常可用）、运行窗里不留
# 这次启动的记录。登记文件和运行窗改成原子替换。完成时刻只取一次（含小数秒），原串写进运行窗和启动器清单，
# 并打印一行 deploy_completed_utc=<原串> 供部署记录照录。


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def completion_line(out: str) -> str | None:
    """启动输出里供部署记录照录的那一行的值（deploy_completed_utc=<原串>）；没有这一行就是 None。"""
    lines = [ln.strip() for ln in out.splitlines() if ln.strip().startswith("deploy_completed_utc=")]
    assert len(lines) <= 1, f"deploy_completed_utc= 打印了 {len(lines)} 次\n{out}"
    return lines[0].split("=", 1)[1] if lines else None


def deploy_not_ready(out: str) -> list[str]:
    """× deploy-not-ready 行点名的角色。"""
    return re.findall(r"deploy-not-ready (.+?)：\d+ 秒内", flat(out))


def assert_preserved_and_blocked(data: Path, out: str, *, listed: list[dict]):
    """部分启动失败的处置（派工 C）：输出写明现场已保留、按维护流程处置；已启动的角色逐个列出启动器 PID
    和创建时刻（$listed 是应当被点名的登记项——含登记失败、只在这段输出里留了身份的那种）；killSwitch 在；
    不停任何进程由调用方按 PID 再核。"""
    said = flat(out)
    assert "现场已保留" in said and "按维护流程处置" in said, out
    assert (data / "live" / "killSwitch").exists(), "启动失败了，killSwitch 不在——角色还能开新仓\n" + out
    for entry in listed:
        assert f"启动器 PID {entry['pid']} " in said, f"没有列出 {entry}\n" + out
        assert entry["started_utc"] in said, f"没有列出 {entry} 的创建时刻\n" + out


def assert_no_completion_anchor(data: Path, log_dir: Path, out: str, *, copies=True):
    """没有可用的完成锚点：运行窗里没有这次启动的记录（全新启动时文件根本不存在）、没有本次清单、没有打印
    完成时刻；copies（缺省）时留存目录里也没有任何证据副本。"""
    live = data / "live"
    assert not (live / "run-manifest.json").exists(), "失败了的启动在运行窗里留了记录"
    assert not list(log_dir.glob("demo-run-*.json")), list(log_dir.glob("demo-run-*.json"))
    if copies:
        assert not list((live / "evidence").glob("run-*/*.json")), list((live / "evidence").glob("run-*/*"))
    assert completion_line(out) is None, out


def test_t226_launcher_fails_when_the_reconcile_leaves_right_after_registration(tmp_path):
    """【6c95ac8 上红】假对账角色拿到 PID 之后立即退出（启动器跟着退出）。以往启动照样成功：写运行窗、留存锚点
    证据、退出码 0。现在最终核对等不到对账的进程树：报启动失败、点名对账和那一条；运行窗里没有这次的成功
    记录；先起的三个角色被保全（登记里留着、输出里列出 PID 和创建时刻、进程都还在）且被阻止开新仓（killSwitch
    在）；零交易请求。"""
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", exit_now="reconcile") as roles:
        proc = demo_launch(tmp_path, roles, two_magics(tmp_path), "-ReadinessTimeoutSec", "6")
        out, queries = out_text(proc), roles.queries()
        entries = read_instances(data)["instances"]
        launchers = _launchers(data)
        alive = {pid: _process_alive(pid) for pid in launchers}
    assert proc.returncode != 0, "对账一起来就退出，启动却成功了\n" + _diag(proc)
    assert deploy_not_ready(out) == ["reconcile"], out
    assert "reconcile" in flat(out) and "启动器 PID" in flat(out) and "不在进程表里" in flat(out), out
    assert sorted(e["kind"] for e in entries) == ["reconcile", "risk", "runner", "runner"]
    assert_preserved_and_blocked(data, out, listed=entries)
    assert_no_completion_anchor(data, log_dir, out)
    running = [e for e in entries if e["kind"] != "reconcile"]
    assert len(running) == 3 and all(alive[e["pid"]] for e in running), (entries, alive)   # 不停任何进程
    assert trade_requests(queries) == []


def test_t226_launcher_fails_while_the_reconcile_never_reports_clean(tmp_path):
    """【6c95ac8 上红】假对账角色一直活着、心跳一直新鲜，但只发不带 reconcile_clean 的心跳（查不了持仓、意图读
    不出来的轮次写的就是这种）：到上限报启动失败、点名对账和"没有报告 reconcile_clean"；处置同上一条。"""
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", reconcile_dirty=True) as roles:
        proc = demo_launch(tmp_path, roles, two_magics(tmp_path), "-ReadinessTimeoutSec", "6")
        out = out_text(proc)
        entries = read_instances(data)["instances"]
        alive = {pid: _process_alive(pid) for pid in _launchers(data)}
    assert proc.returncode != 0, "对账一直没有 reconcile_clean，启动却成功了\n" + _diag(proc)
    assert deploy_not_ready(out) == ["reconcile"], out
    assert "reconcile_clean" in flat(out), out
    assert len(entries) == 4 and all(alive[e["pid"]] for e in entries), (entries, alive)
    assert_preserved_and_blocked(data, out, listed=entries)
    assert_no_completion_anchor(data, log_dir, out)


def test_t226_launcher_fails_when_the_reconcile_has_not_seen_every_configured_intent(tmp_path):
    """【6c95ac8 上红】"对账已见到两个目标意图"：第二个 magic 的运行器不写 expected-<magic>.json，对账照样报
    reconcile_clean=True（它只对读到的意图判）。启动失败、点名对账和缺的那个意图文件；运行窗没有记录；
    处置同第一条。"""
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json",
                    no_intent=f"runner:{MAGIC_B}") as roles:
        proc = demo_launch(tmp_path, roles, two_magics(tmp_path), "-ReadinessTimeoutSec", "6")
        out = out_text(proc)
        entries = read_instances(data)["instances"]
    assert proc.returncode != 0, "对账没见到第二个 magic 的意图，启动却成功了\n" + _diag(proc)
    assert deploy_not_ready(out) == ["reconcile"], out
    assert f"expected-{MAGIC_B}.json" in flat(out), out
    assert_preserved_and_blocked(data, out, listed=entries)
    assert_no_completion_anchor(data, log_dir, out)


def test_t226_a_runner_that_never_completes_a_round_also_blocks_new_positions(tmp_path):
    """【6c95ac8 上红】T222 的启动失败（两个 magic 只有一个完成一轮）现在也走同一套处置：登记留着、两个启动器
    都还在、输出列出 PID 和创建时刻，killSwitch 在。父提交上只报失败、不阻止开新仓。"""
    data = _data_dir(tmp_path)
    with fake_roles(tmp_path, data, stall=f"runner:{MAGIC_B}") as roles:
        proc = launch(tmp_path, roles, "-ReadinessTimeoutSec", "6")
        out = out_text(proc)
        entries = read_instances(data)["instances"]
        alive = {pid: _process_alive(pid) for pid in _launchers(data)}
    assert proc.returncode != 0, _diag(proc)
    assert f"role-not-ready runner {MAGIC_B}" in flat(out), out
    assert len(entries) == 2 and all(alive[e["pid"]] for e in entries), (entries, alive)
    assert_preserved_and_blocked(data, out, listed=entries)
    assert_no_completion_anchor(data, tmp_path / "demo", out)


def add_content_hold_prelude(path: Path, registry: Path) -> Path:
    """故障注入（T226）：点源之后，demo_run.ps1 每追加一行 PID 历史就数一次；第二次（第二个运行器启动之后、
    写登记之前）用不共享删除的读句柄把 instances.json 占住——就像有人正好在读登记。原子替换撞上这种句柄会
    被拒；句柄留到会话结束才放。被测的脚本本身没有任何测试钩子。"""
    path.write_text(
        "function global:Add-Content {\n"
        "    Microsoft.PowerShell.Management\\Add-Content @args\n"
        "    $global:T226Adds = 1 + [int]$global:T226Adds\n"
        "    if ($global:T226Adds -eq 2) {\n"
        "        $global:T226Hold = [IO.File]::Open('" + str(registry).replace("'", "''") +
        "', [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)\n"
        "    }\n"
        "}\n", encoding="utf-8")
    return path


def transient_hold_prelude(path: Path, registry: Path, hold_ms=1200) -> Path:
    """同上，只是句柄只占 1.2 秒：一个恰好在读登记的进程（demo_check、人工），读完就放手。"""
    path.write_text(
        "Add-Type -TypeDefinition @\"\n"
        "using System; using System.IO; using System.Threading;\n"
        "public static class T226TransientHold {\n"
        "    static Timer kept;\n"
        "    public static void ReleaseAfter(FileStream stream, int ms) {\n"
        "        kept = new Timer(delegate { try { stream.Close(); } catch (Exception) { } }, null, ms, Timeout.Infinite);\n"
        "    }\n"
        "}\n"
        "\"@\n"
        "function global:Add-Content {\n"
        "    Microsoft.PowerShell.Management\\Add-Content @args\n"
        "    $global:T226Adds = 1 + [int]$global:T226Adds\n"
        "    if ($global:T226Adds -eq 2) {\n"
        "        $global:T226Hold = [IO.File]::Open('" + str(registry).replace("'", "''") +
        "', [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)\n"
        "        [T226TransientHold]::ReleaseAfter($global:T226Hold, " + str(hold_ms) + ")\n"
        "    }\n"
        "}\n", encoding="utf-8")
    return path


def test_t226_a_reader_that_lets_go_of_the_registry_within_the_budget_does_not_fail_the_launch(tmp_path):
    """【6c95ac8 上红】第二次写登记时恰有人在读 instances.json，1.2 秒后放手：原子替换稍候重试，换上了，启动照常
    成功（登记里两个运行器都在、没有临时文件、运行窗有记录）。父提交的整文件重写撞上读句柄立刻失败，启动失败。"""
    data = _data_dir(tmp_path)
    prelude = transient_hold_prelude(tmp_path / "hold-registry.ps1", data / "live" / "instances.json")
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, prelude=prelude)
        out = out_text(proc)
        entries = read_instances(data)["instances"]
        leftovers = [p.name for p in (data / "live").glob("instances.json.*.tmp")]
    assert proc.returncode == 0, "短暂的读句柄让启动失败了\n" + _diag(proc)
    assert sorted(e["magic"] for e in entries if e["kind"] == "runner") == [MAGIC, MAGIC_B], entries
    assert sorted(e["kind"] for e in entries) == ["reconcile", "risk", "runner", "runner"] and leftovers == [], (entries, leftovers)
    assert len(read_run_manifest(data)["runs"]) == 1 and "role-not-ready" not in flat(out), out
    assert not (data / "live" / "killSwitch").exists()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{7}Z", completion_line(out) or ""), out


def test_t226_a_failed_second_registry_write_leaves_the_whole_old_registry_and_blocks_new_positions(tmp_path):
    """【6c95ac8 上红】第二次写登记时注入失败（读句柄占着 instances.json）：登记文件仍是完整的旧内容（第一个运行器
    那一条，不是半截），没有留下临时文件；启动失败；处置同 C——两个运行器都在、都还活着，输出里两个的 PID 和
    创建时刻都在（第二个登记里没有，身份只在输出和 PID 历史里）；killSwitch 在；运行窗没有记录。父提交上整文件
    重写撞上同一个句柄也会失败、登记也是完整的旧内容，但不写 killSwitch、不列身份。"""
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    prelude = add_content_hold_prelude(tmp_path / "hold-registry.ps1", data / "live" / "instances.json")
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, "-ReadinessTimeoutSec", "6", prelude=prelude)
        out = out_text(proc)
        entries = read_instances(data)["instances"]
        leftovers = [p.name for p in (data / "live").glob("instances.json.*.tmp")]
        second = re.search(rf"runner {MAGIC_B}\s+启动器 PID (\d+)\s+创建时刻 (\S+)", flat(out))
        started = [e["pid"] for e in entries] + ([int(second.group(1))] if second else [])
        alive = {pid: _process_alive(pid) for pid in started}
    assert proc.returncode != 0, "第二次写登记失败了，启动却成功了\n" + _diag(proc)
    assert [(e["kind"], e["magic"]) for e in entries] == [("runner", MAGIC)], f"登记不是完整的旧内容：{entries}"
    assert leftovers == [], leftovers
    assert "role-not-ready" not in flat(out) and "deploy-not-ready" not in flat(out), out
    said = flat(out)
    assert second, "第二个运行器的登记没写进去，输出里却没有它的身份\n" + out
    second_pid, second_started = int(second.group(1)), second.group(2)
    assert_preserved_and_blocked(data, out, listed=entries + [{"pid": second_pid, "started_utc": second_started}])
    assert "未写进登记" in said, said                                   # 说得出哪一条只在输出里
    assert len(alive) == 2 and all(alive.values()), alive               # 不停任何进程
    assert second_pid not in {e["pid"] for e in entries}
    lines = (log_dir / "pids.txt").read_text(encoding="utf-8-sig").splitlines()
    assert sorted(line.split("\t")[0] for line in lines) == sorted(str(pid) for pid in alive), lines
    assert_no_completion_anchor(data, log_dir, out)


def test_t226_a_failed_evidence_copy_fails_the_start_and_blocks_new_positions(tmp_path):
    """【6c95ac8 上红】最后复制证据时注入失败（run-0 的 manifest.json 那个位置被一个目录占着）：启动失败（非零），
    四个角色都还在，处置同 C——killSwitch 在、输出列出身份、现场已保留；运行窗里没有这次启动的记录（已经追加的
    那一条回滚掉）、本次清单也删掉，没有可用的完成锚点。父提交上只返回非零：运行窗照留记录、不阻止开新仓。"""
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    (data / "live" / "evidence" / "run-0" / "manifest.json").mkdir(parents=True)
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json") as roles:
        proc = demo_launch(tmp_path, roles)
        out = out_text(proc)
        entries = read_instances(data)["instances"]
        alive = {pid: _process_alive(pid) for pid in _launchers(data)}
    assert proc.returncode != 0, "证据复制失败了，启动却成功了\n" + _diag(proc)
    assert "锚点证据留存不完整" in flat(out) and "evidence run-0/manifest.json retention failed" in out, out
    assert len(entries) == 4 and all(alive[e["pid"]] for e in entries), (entries, alive)
    assert_preserved_and_blocked(data, out, listed=entries)
    assert_no_completion_anchor(data, log_dir, out, copies=False)
    assert (data / "live" / "evidence" / "run-0" / "manifest.json").is_dir()     # 留存件不完整：成不了锚点


def test_t226_a_failed_evidence_copy_on_a_restart_restores_the_run_manifest(tmp_path):
    """【6c95ac8 上红】恢复 / 重启路径上的同一种失败：固定部署第一次启动成功，第二次启动时四个角色都活着（全部
    跳过，运行窗追加一条 restart），复制 run-1 的证据失败——运行窗回到启动之前的字节（完整的旧内容），killSwitch
    在，四个角色都还在，输出写明现场已保留。父提交上运行窗留着新追加的那一条、不阻止开新仓。"""
    dep, sha = fixed_deployment(tmp_path)
    cfg_dir = two_magics(tmp_path)
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json") as roles:
        first = fixed_demo_launch(tmp_path, roles, dep, sha, cfg_dir)
        assert first.returncode == 0, "空账户的全新启动就失败了\n" + _diag(first)
        before = (data / "live" / "run-manifest.json").read_bytes()
        manifests_before = sorted(p.name for p in log_dir.glob("demo-run-*.json"))
        (data / "live" / "evidence" / "run-1" / "launcher.json").mkdir(parents=True)
        second = fixed_demo_launch(tmp_path, roles, dep, sha, cfg_dir)
        out = out_text(second)
        entries = read_instances(data)["instances"]
        alive = {pid: _process_alive(pid) for pid in _launchers(data)}
    assert second.returncode != 0, "证据复制失败了，重启却成功了\n" + _diag(second)
    assert "锚点证据留存不完整" in flat(out) and "run-1" in flat(out), out
    assert (data / "live" / "run-manifest.json").read_bytes() == before, "运行窗没有回到启动之前的内容"
    assert sorted(p.name for p in log_dir.glob("demo-run-*.json")) == manifests_before   # 第二次的清单删掉了
    assert len(entries) == 4 and all(alive[e["pid"]] for e in entries), (entries, alive)
    assert_preserved_and_blocked(data, out, listed=entries)
    assert completion_line(out) is None, out


def clock_prelude(path: Path, step_ticks=10000) -> Path:
    """可控时钟（T226）：点源之后 demo_run.ps1 里每一次 Get-Date 都是"真实时钟和上一次读数里较晚的那个，再往前
    step_ticks 个 tick（100 纳秒）"。单调、永不往回拨，也不早于任何真实的时刻——登记里的启动时刻取的是进程真实的
    创建时刻（$p.StartTime，不经这个钟），完成时刻必须不早于它们；原来那个"真实的这一秒 + 固定小数"的钟会把
    时间挪回本秒的开头，比它晚启动的对账就跑到完成时刻之后去了（评审 M1）。两次读数永远不是同一个串，所以
    "完成时刻取了两次"（评审变异 M07）在这里藏不住。秒还是真的，角色心跳的新鲜度不受影响。被测的脚本本身不改。"""
    path.write_text(
        "function global:Get-Date {\n"
        "    param([string]$Format)\n"
        "    $now = [DateTime]::UtcNow\n"
        "    if ($null -ne $global:T226Clock -and $global:T226Clock -ge $now) { $now = $global:T226Clock }\n"
        "    $t = $now.AddTicks(" + str(step_ticks) + ")\n"
        "    $global:T226Clock = $t\n"
        "    if ($Format) { return $t.ToString($Format, [Globalization.CultureInfo]::InvariantCulture) }\n"
        "    return $t\n"
        "}\n", encoding="utf-8")
    return path


def formal_descriptor_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("t226_formal_descriptor", REPO_ROOT / "scripts" / "formal_descriptor.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("step_ticks", [1, 10000], ids=["1tick", "1ms"])
def test_t226_the_completion_time_is_taken_once_printed_and_written_verbatim(tmp_path, step_ticks):
    """【6c95ac8 上红】唯一的部署完成时刻：固定部署的实际启动路径（真的 demo_run.ps1、真的 Start-Process、真的登记
    和证据留存），时钟单调、带小数秒、每次读数都不同。四个角色通过最终核对之后只取一次：打印 deploy_completed_utc=
    <原串>；运行窗这次启动的 started_utc、启动器清单的 started_utc 和它是逐字相同的同一个串（父提交上运行窗是整秒、
    启动器清单另取了一次钟、也没有可照录的那一行；时钟每次读数都不同，所以"取两次"在这里也对不上）；登记里每个
    角色真实的启动时刻不晚于它，启动器清单里每个进程的时刻（都是更早的读数）严格早于它；留存的三份副本和原件逐字节
    相同。部署记录照录打印的那一行：formal_descriptor.py 的两个正则在这一行里恰好各认出一个 SHA、一个 UTC 时刻，
    而且就是打印的原串；启动器清单的时刻不晚于完成时刻（描述符生成器筛锚点的条件）。"""
    dep, sha = fixed_deployment(tmp_path)
    cfg_dir = two_magics(tmp_path)
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json") as roles:
        proc = fixed_demo_launch(tmp_path, roles, dep, sha, cfg_dir,
                                 prelude=clock_prelude(tmp_path / "clock.ps1", step_ticks))
        out = out_text(proc)
    assert proc.returncode == 0, _diag(proc)
    assert deploy_not_ready(out) == [] and "role-not-ready" not in flat(out), out
    raw = completion_line(out)
    assert raw is not None, "没有打印 deploy_completed_utc=\n" + out
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{7}Z", raw), raw
    runs = read_run_manifest(data)["runs"]
    assert len(runs) == 1 and runs[0]["started_utc"] == raw, runs
    launcher_files = list(log_dir.glob("demo-run-Demo-*.json"))
    assert len(launcher_files) == 1, launcher_files
    launcher = json.loads(launcher_files[0].read_text(encoding="utf-8-sig"))
    assert launcher["started_utc"] == raw, launcher["started_utc"]
    for copy, source in (("manifest", data / "live" / "run-manifest.json"), ("launcher", launcher_files[0]),
                         ("instances", data / "live" / "instances.json")):
        assert (data / "live" / "evidence" / "run-0" / f"{copy}.json").read_bytes() == source.read_bytes()
        assert f"evidence run-0/{copy}.json sha256={hashlib.sha256(source.read_bytes()).hexdigest()}" in out
    entries = read_instances(data)["instances"]
    assert len(entries) == 4 and all(utc(e["started_utc"]) <= utc(raw) for e in entries), entries
    stamps = [p["started_utc"] for p in launcher["processes"]]
    assert len(stamps) == 4 and len(set(stamps)) == 4, stamps                   # 单调的钟：每次读数都不同
    assert all(utc(p) < utc(raw) for p in stamps), stamps                       # 完成时刻是最后的一次读数
    # 部署记录照录这一行
    pids = "、".join(f"{e['kind']}{' ' + str(e['magic']) if e['magic'] else ''} pid={e['pid']}" for e in entries)
    record = f"| 04:35 | 部署完成：SHA {sha}，deploy_completed_utc={raw}；启动器 PID：{pids}；解释器 PID 另列 |"
    fd = formal_descriptor_module()
    assert fd.SHA_RE.findall(record) == [sha]
    assert fd.UTC_RE.findall(record) == [raw]
    # 描述符生成器筛锚点的条件：启动器清单的时刻不晚于部署记录里的完成时刻（父提交上清单的时刻晚于整秒的那一个）
    assert fd._utc(launcher["started_utc"], "launcher") <= fd._utc(fd.UTC_RE.findall(record)[0], "deploy record")
    assert not (data / "live" / "killSwitch").exists()


def test_t226_final_check_refuses_a_heartbeat_whose_deployment_sha_is_not_this_deployment_s(tmp_path):
    """【6c95ac8 上红】四个角色都"就绪"（T222 的两项核对都过），但心跳里的 deployment_sha 不是本次部署的：最终核对
    逐个点名四个角色和这一条，启动失败，处置同 C（父提交上启动成功）。"""
    dep, sha = fixed_deployment(tmp_path)
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", wrong_sha=True) as roles:
        proc = fixed_demo_launch(tmp_path, roles, dep, sha, two_magics(tmp_path), "-ReadinessTimeoutSec", "6")
        out = out_text(proc)
        entries = read_instances(data)["instances"]
    assert proc.returncode != 0, "心跳的 deployment_sha 不是本次部署的，启动却成功了\n" + _diag(proc)
    assert sorted(deploy_not_ready(out)) == sorted([f"runner {MAGIC}", f"runner {MAGIC_B}", "risk", "reconcile"]), out
    assert "deployment_sha" in flat(out) and "role-not-ready" not in flat(out), out
    assert_preserved_and_blocked(data, out, listed=entries)
    assert_no_completion_anchor(data, log_dir, out)


# ---- T226 评审之后补的（docs/reviews/2026-11-30-t226-review.md 的 S2、S3、S5、S6、S8） ----
# 角色起先是好的、后来才变坏（_t222_fake_role.py 的 T222_FAKE_GO_BAD）：最终核对里"再核一遍心跳"的那一步、
# 和"各自都过了之后同一刻再整查一遍"的那一步，只有这种角色才考得到。
#
# 这几条不靠机器快慢（CI #502 上 S3 那条就是靠时序才红的）。两样东西把次序钉死：
#   · 对账要等到变坏的那个角色的心跳真的坏了，才写带 reconcile_clean 的心跳（T222_FAKE_RECONCILE_WAIT_BAD）——
#     最终核对要等对账 clean 才能结束，所以"那个角色已经坏了"一定发生在最终核对结束之前；
#   · S3 那条还要"风控先通过一次"：prelude 盖住 Write-Host，启动器打印 [OK] deploy-ready risk 那一行之后才写
#     触发文件，假风控见到文件才变坏——所以风控一定是在最终核对里通过过一轮之后才坏的。
# 于是最终核对只有在"对账 clean"之后才可能返回真，而那时风控的心跳已经是坏的：有整查那一遍就抓到，没有就
# 放行（变异）。用例断言的是可观察的输出：[OK] deploy-ready risk 在前，[!] …整查一遍…risk… 在后，再是
# × deploy-not-ready risk。

def trigger_after_deploy_ready_prelude(path: Path, trigger: Path, label: str) -> Path:
    """点源之后，启动器每打印一行都照原样打印；打印的是 [OK] deploy-ready <label>（最终核对里那个角色刚通过）
    时写下触发文件（只写一次）。被测的脚本本身不改。"""
    path.write_text(
        "function global:Write-Host {\n"
        "    Microsoft.PowerShell.Utility\\Write-Host @args\n"
        "    foreach ($a in $args) {\n"
        "        if ($a -is [string] -and $a.Contains('deploy-ready " + label + "') -and -not (Test-Path -LiteralPath '" +
        str(trigger).replace("'", "''") + "')) {\n"
        "            [IO.File]::WriteAllText('" + str(trigger).replace("'", "''") + "', 'go')\n"
        "        }\n"
        "    }\n"
        "}\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("role_key, reason", [
    ("risk", "risk cycle not completed"), (f"runner:{MAGIC}", "still waiting for the terminal")])
def test_t226_final_check_rejects_a_role_that_was_ready_and_then_went_bad(tmp_path, role_key, reason):
    """【改前改后都绿；评审 S2，钉住变异 M15】角色先通过 T222 的核对（对账因此才起得来），对账的心跳一出现它就变坏
    ——风控的心跳不再带 risk_cycle_ok、运行器的心跳回到"还在等交易终端"（进程还在、树是完整的、SHA 是对的）。
    对账要等它真的坏了才 clean，所以最终核对结束之前它一定已经坏了：再核一遍心跳的那一步要抓到，点名它和那一条。
    把那一步去掉（M15）这条就死。"""
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    label = role_key.replace(":", " ")
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", go_bad=f"{role_key}:degraded:0",
                    reconcile_wait_bad=role_key) as roles:
        proc = demo_launch(tmp_path, roles, two_magics(tmp_path), "-ReadinessTimeoutSec", "8")
        out = out_text(proc)
        entries = read_instances(data)["instances"]
    assert proc.returncode != 0, f"{label} 变坏之后启动却成功了\n" + _diag(proc)
    assert f"[OK] role-ready {label}" in flat(out) and "role-not-ready" not in flat(out), out   # 先过了 T222 的核对
    assert deploy_not_ready(out) == [label] and reason in flat(out), out
    assert_preserved_and_blocked(data, out, listed=entries)
    assert_no_completion_anchor(data, log_dir, out)


def test_t226_final_check_looks_at_every_role_together_once_more_at_the_end(tmp_path):
    """【56b1160 上红】评审 S3：风控在最终核对里通过了一轮（启动器打印了 [OK] deploy-ready risk，prelude 这时才写触发
    文件），假风控见到文件立刻变坏；对账等风控的心跳坏了才 clean。各自都过了之后要对全部角色整查一遍——这一遍发现
    风控又没过（[!] …整查一遍…risk…），到上限报启动失败、点名风控。改前一个角色过了就不再看，对账 clean 之后就
    返回真、启动成功。次序由触发文件和"对账等风控坏"钉死，不靠机器快慢。"""
    data = _data_dir(tmp_path)
    log_dir = tmp_path / "demo"
    trigger = tmp_path / "risk-passed-once"
    prelude = trigger_after_deploy_ready_prelude(tmp_path / "after-deploy-ready.ps1", trigger, "risk")
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", go_bad="risk:degraded:0", go_bad_file=trigger,
                    reconcile_wait_bad="risk") as roles:
        proc = demo_launch(tmp_path, roles, two_magics(tmp_path), "-ReadinessTimeoutSec", "10", prelude=prelude)
        out = out_text(proc)
        entries = read_instances(data)["instances"]
    assert proc.returncode != 0, "风控在最终核对中间变坏了，启动却成功了\n" + _diag(proc)
    said = flat(out)
    assert trigger.exists(), "启动器没有打印 [OK] deploy-ready risk，触发文件没写\n" + out
    assert "[OK] role-ready risk" in said and "role-not-ready" not in said, out
    assert "[OK] deploy-ready risk" in said, out                           # 风控在最终核对里先通过了一轮
    again = re.search(r"\[!\] 各自都通过之后再整查一遍，(.+?)又没过", said)
    assert again and again.group(1).startswith("risk（risk cycle not completed）"), out   # 整查那一遍抓到它
    assert said.index("[OK] deploy-ready risk") < again.start() < said.index("deploy-not-ready"), out
    assert deploy_not_ready(out) == ["risk"], out
    assert_preserved_and_blocked(data, out, listed=entries)
    assert_no_completion_anchor(data, log_dir, out)


def test_t226_final_check_is_the_only_check_of_a_skipped_role_with_a_stale_heartbeat(tmp_path):
    """【改前改后都绿；评审 S2 的另一半】恢复 / 重启路径上因存活而跳过的角色这一次不经过 T222 的核对（对账本来就不
    等），最终核对是这次启动对它唯一的检查：两次启动之间存活的对账心跳变陈旧（ts 是 600 秒前，进程和树都还在）——
    再启动一次全部跳过，最终核对抓到，启动失败、点名对账；处置同 C（四个角色都还在）。"""
    dep, sha = fixed_deployment(tmp_path)
    cfg_dir = two_magics(tmp_path)
    data = _data_dir(tmp_path)
    trigger = tmp_path / "go-stale"
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json", go_bad="reconcile:stale:0",
                    go_bad_file=trigger) as roles:
        first = fixed_demo_launch(tmp_path, roles, dep, sha, cfg_dir)
        assert first.returncode == 0, "空账户的全新启动就失败了\n" + _diag(first)
        trigger.write_text("stale now", encoding="utf-8")
        time.sleep(2)                                   # 假对账每 0.25 秒看一次触发文件，变坏时立刻重写心跳
        second = fixed_demo_launch(tmp_path, roles, dep, sha, cfg_dir, "-ReadinessTimeoutSec", "8")
        out = out_text(second)
        entries = read_instances(data)["instances"]
        alive = {pid: _process_alive(pid) for pid in _launchers(data)}
    assert second.returncode != 0, "存活的对账心跳陈旧，重启却成功了\n" + _diag(second)
    said = flat(out)
    assert "跳过对账进程" in said and "role-not-ready" not in said, out
    assert deploy_not_ready(out) == ["reconcile"] and "heartbeat not fresh" in said, out
    assert len(entries) == 4 and all(alive[e["pid"]] for e in entries), (entries, alive)
    assert_preserved_and_blocked(data, out, listed=entries)


def failing_start_process_prelude(path: Path) -> Path:
    """故障注入（评审 S5）：第一个角色还没起，Start-Process 就失败——这次启动一个角色都没有。"""
    path.write_text("function global:Start-Process { throw 't226 injected: Start-Process failed' }\n", encoding="utf-8")
    return path


def test_t226_no_kill_switch_when_not_a_single_role_was_started(tmp_path):
    """【56b1160 上红】评审 S5：第一个角色还没起启动就失败了——登记是空的，没有东西要保护：不写 killSwitch（全新目录里
    留下一个 killSwitch，下一次全新启动会被 T225 的残留核对拒绝），输出说明不写；运行窗没有记录，退出码非零。
    改前照写。"""
    data = _data_dir(tmp_path)
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, prelude=failing_start_process_prelude(tmp_path / "fail-start.ps1"))
        out = out_text(proc)
    assert proc.returncode != 0, _diag(proc)
    said = flat(out)
    assert "一个角色都没有起" in said and "不写 killSwitch" in said, out
    assert not (data / "live" / "killSwitch").exists(), "一个角色都没起，却写了 killSwitch\n" + out
    assert not (data / "live" / "instances.json").exists() and not (data / "live" / "run-manifest.json").exists()
    assert "已启动的角色" not in said, said
    assert completion_line(out) is None


def test_t226_a_successful_start_says_when_the_risk_control_is_still_stopped(tmp_path):
    """【56b1160 上红】评审 S8（探针 P4）：固定部署第一次启动成功；live\\ 里留下 killSwitch 和 halt.json（失败的启动
    留下的就是这两样）；再启动一次——四个角色都活着、全部跳过，启动成功。这时输出里要有一行 [!] 说风控处于停机状态
    （点名这两个文件）：部署其实停着，启动器的"完成"不是"在开仓"。改前一个字都不提。
    T239（CI #524 的时序假象）：第二次启动之前先确认第一次的四个角色都还活着、不在就明确失败——假角色曾经有按秒的
    寿命，慢跑机上最先启动的那个运行器会在第二次启动的最终核对之前自退（夹具现在让假角色只在主人进程消失或收尾时退）。"""
    dep, sha = fixed_deployment(tmp_path)
    cfg_dir = two_magics(tmp_path)
    data = _data_dir(tmp_path)
    with fake_roles(tmp_path, data, gateway=tmp_path / "gateway.json") as roles:
        first = fixed_demo_launch(tmp_path, roles, dep, sha, cfg_dir)
        assert first.returncode == 0, "空账户的全新启动就失败了\n" + _diag(first)
        assert "风控处于停机状态" not in flat(out_text(first))
        (data / "live" / "killSwitch").write_text("", encoding="utf-8")
        (data / "live" / "halt.json").write_text("{}", encoding="utf-8")
        first_roles = read_instances(data)["instances"]
        alive_then = {e["pid"]: _process_alive(e["pid"]) for e in first_roles}
        assert len(first_roles) == 4 and all(alive_then.values()), \
            ("第二次启动的前提没了：第一次启动的四个假角色应该都还活着（假角色只在主人进程消失或"
             "夹具收尾时才退，T239）\n") + repr((first_roles, alive_then))
        second = fixed_demo_launch(tmp_path, roles, dep, sha, cfg_dir)
        out = out_text(second)
    assert second.returncode == 0, _diag(second)
    said = flat(out)
    warning = [ln for ln in said.split("  [!]") if ln.startswith(" 风控处于停机状态")]
    assert len(warning) == 1 and "killSwitch、halt.json" in warning[0] and "部署并没有在开仓" in warning[0], out
    assert completion_line(out) is not None and deploy_not_ready(out) == [], out
    assert [run["kind"] for run in read_run_manifest(data)["runs"]] == ["start", "restart"]


def test_t226_command_line_comparison_is_case_sensitive_except_for_paths(tmp_path):
    """【56b1160 上红】评审 S6：Test-SameArgv 的口径同 supervisor 的 _argv_matches——非路径参数逐字比（区分大小写：
    PowerShell 的 -eq 对字符串不分大小写，--PAPER 和 --paper 会被判同），绝对路径规范之后不区分大小写。
    直接调脚本里的函数，不起任何角色。"""
    proc = launcher_functions_probe(tmp_path, """
$expected = @('python', '-u', 'x.py', '--paper')
$flag = Test-SameArgv @('python', '-u', 'x.py', '--PAPER') $expected $false
$word = Test-SameArgv @('python', '-u', 'x.py', '--PAPER2') $expected $false
$path = Test-SameArgv @('python', '-u', 'C:\\X\\Py.PY', '--paper') @('python', '-u', 'C:\\x\\py.py', '--paper') $false
$rest = Test-SameArgv @('other', '-u', 'x.py', '--paper') $expected $true
Write-Host ("SAME={0}|{1}|{2}|{3}" -f $flag, $word, $path, $rest)
""")
    assert "SAME=False|False|True|True" in flat(out_text(proc)), out_text(proc)


STOP_MARKER = "# ---- Stop shares the supervisor's full-tree identity"


def launcher_functions_probe(tmp_path: Path, body: str) -> subprocess.CompletedProcess:
    """只跑 demo_run.ps1 的函数定义段（文件开头到 -Stop 分支之前的那一段：参数校验、Add-Type、各核对函数），
    再接上 $body。不启动任何角色，不碰任何登记。"""
    src = SCRIPT.read_text(encoding="utf-8-sig")
    assert STOP_MARKER in src, "demo_run.ps1 的结构变了：找不到 -Stop 分支的分隔注释"
    probe = tmp_path / "probe-functions.ps1"
    probe.write_text(src.split(STOP_MARKER, 1)[0] + "\n" + body, encoding="utf-8-sig")
    return run_ps1("-Mode", "PaperSoak", script=probe)


def test_t226_final_check_names_a_registered_pid_that_now_belongs_to_another_process(tmp_path):
    """【6c95ac8 上红（函数还不存在）】"开始时间一致"这一条：登记里的启动器 PID 还在进程表里，但创建时刻对不上登记
    （PID 被别的进程复用了）——最终核对说得出是哪一个、对不上，不把它当成登记的那个角色，也不再看它的命令行。
    直接调脚本里的 Get-RegisteredTree（给一张手写的进程表），不起任何角色。"""
    proc = launcher_functions_probe(tmp_path, """
$table = @{ 4242 = @{ parent = 0; created = ([DateTime]"2026-11-30T10:00:00Z").ToUniversalTime(); cmd = 'x'; exe = 'y' } }
$entry = @{ pid = 4242; started_utc = "2026-11-30T11:00:00.0000000Z" }
$r = Get-RegisteredTree $entry $table @('python', '-u', 'x.py')
Write-Host ("ISSUES=" + ($r.issues -join ' | ') + " PIDS=" + (@($r.pids) -join ','))
""")
    said = flat(out_text(proc))
    assert "ISSUES=启动器 PID 4242 上已经是别的进程" in said and "PIDS=" in said, said
    assert "2026-11-30T10:00:00" in said and "2026-11-30T11:00:00" in said, said   # 两个创建时刻都报出来


@pytest.mark.parametrize("spelling", ["CONFIG\\RISK.TOML", "config\\..\\config\\risk.toml", "config//./risk.toml"])
def test_t226_risk_config_path_spelling_is_normalised_before_the_comparison(tmp_path, spelling):
    """【改前改后都绿；评审 S1】同一个 config\\risk.toml 的三种写法——全大写、中间带 ..、正斜杠加 .——-PrecheckOnly
    都通过身份核对（判等先取规范绝对路径、忽略大小写）。行为原来就是对的，这里补回归保护：把判等改成区分
    大小写、或去掉规范化的，会死在这里。"""
    proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(strategy_dir(tmp_path)),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   "-RiskConfig", spelling, *precheck_artifact_args(tmp_path), "-PrecheckOnly")
    assert proc.returncode == 0, f"{spelling}：同一个文件的另一种写法被拒了\n" + _diag(proc)
    out = flat(out_text(proc))
    assert "risk-config-identity" in out and "[X]" not in out, out


def test_t226_static_pins_for_the_launch_tail():
    """【6c95ac8 上红】静态钉：最终核对排在最后一个角色（对账）启动之后、完成时刻之前；完成时刻只取一次（打印一
    行），运行窗和启动器清单写的是同一个变量，运行窗不再取整秒；登记和运行窗都经原子替换写入，不再整文件重写；
    启动阶段的失败处置写 killSwitch、不停进程。"""
    src = SCRIPT.read_text(encoding="utf-8-sig")
    assert src.index('Start-DemoProcess "reconcile"') < src.index("Wait-DeploymentReady $") \
        < src.index('"deploy_completed_utc="') , "最终核对、完成时刻的先后不对"
    assert sum(1 for ln in src.splitlines() if "deploy_completed_utc=" in ln and "Write-Host" in ln) == 1
    assert src.count("started_utc = $script:DeployCompletedUtc") == 2          # 运行窗一条、启动器清单一条
    assert "Get-UtcStamp" not in src                                          # 整秒的那个函数删掉了
    assert "function Write-TextAtomic" in src and "MoveFileEx" in src
    assert "function Write-InstancesFile" in src and "Write-TextAtomic $path" in src
    assert "[IO.File]::WriteAllText($path, ($obj" not in src                 # 整文件重写登记的那一行没有了
    assert "function Invoke-PartialStartFailure" in src
    tail = src.split("function Invoke-PartialStartFailure", 1)[1].split("    function Append-PidLine", 1)[0]
    assert '"killSwitch"' in tail and "现场已保留" in tail and "按维护流程处置" in tail
    # 评审 S4：先写 killSwitch，再取进程表、列身份；S5：一个角色都没起就不写
    assert tail.index("[IO.FileMode]::CreateNew") < tail.index("Get-ProcessTable")
    assert "这次一个角色都没有起" in tail and "不写 killSwitch" in tail
    # 评审 S3：各自都过了之后对全部角色整查一遍（$again），这一遍也全过（唯一的 return $true）才算通过；
    # S8：启动成功而风控停着时说一声，排在完成时刻那一行之前
    final = src.split("function Wait-DeploymentReady", 1)[1].split("# ---- T225", 1)[0]
    assert final.index("$again = New-Object") < final.index("return $true") < final.index("deploy-not-ready")
    assert final.count("return $true") == 1 and "各自都通过之后再整查一遍" in final
    assert src.index("[!] 风控处于停机状态") < src.index('"deploy_completed_utc="')
    assert "Stop-Process" not in src and "taskkill" not in src


def test_t239b_fake_role_survives_a_reader_holding_the_heartbeat_handle(tmp_path):
    """T239b（CI #551/#564 的假角色之死）：读者占着心跳文件的句柄（Windows 上不带
    FILE_SHARE_DELETE 的 open）的那几毫秒里 os.replace 抛 PermissionError(13)，假角色的
    原子写曾经不带重试、整进程带 traceback 退出——运行器每拍要写心跳和意图两个文件，暴露
    面最大，第二次启动的最终核对总是它不在。现在假角色对齐生产
    （src/mt5gw/snapshot.py::_atomic_replace）的预算：最多 10 次、间隔 0.3 秒。
    不起 demo_run.ps1：经 sitecustomize 注入直接起一个假运行器，测试进程自己把心跳文件
    按住 1.5 秒（比"多久写一拍 1.0 秒 + 多久看一次 0.25 秒"还长，期间必有一拍撞上），
    断言按住期间及其后 2 秒进程还活着、松开后 3 秒内心跳的 ts 前进。"""
    data = tmp_path / "data"
    live = data / "live"
    live.mkdir(parents=True)
    cfg = tmp_path / "cfg.toml"
    cfg.write_text(f"magic = {MAGIC}\n", encoding="utf-8")
    entry = tmp_path / "live_runner.py"     # 只取 basename；sitecustomize 先接管，正文不会被执行
    entry.write_text("", encoding="utf-8")
    stop = tmp_path / "stop-roles"
    env = dict(os.environ)
    env.update(PYTHONPATH=str(FAKE_ROLES), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               T222_FAKE_ROLES="1", T222_FAKE_STOP=str(stop),
               T222_FAKE_OWNER_PID=str(os.getpid()))
    proc = subprocess.Popen(
        [sys.executable, "-u", str(entry), "--data-dir", str(data), "--config", str(cfg)],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    heartbeat = live / f"heartbeat-{MAGIC}.json"

    def read_ts():
        try:
            with open(heartbeat, encoding="utf-8") as f:
                return json.load(f)["ts"]
        except (OSError, ValueError):
            return None

    def dead_reason():
        """断言消息用：进程不在了就把 stderr（traceback）带出来。"""
        if proc.poll() is None:
            return "进程还在"
        err = proc.stderr.read() if proc.stderr is not None else b""
        return "rc=%s\n[stderr] %s" % (proc.returncode, err.decode("utf-8", errors="replace")[-800:])

    try:
        first_ts = None
        deadline = time.monotonic() + 15
        while first_ts is None and time.monotonic() < deadline:
            first_ts = read_ts()
            if first_ts is None:
                time.sleep(0.1)
        assert first_ts, "假运行器 15 秒内没写出第一条心跳\n" + dead_reason()
        held = open(heartbeat, "r")          # Windows：不带 FILE_SHARE_DELETE，os.replace 必失败
        try:
            hold_until = time.monotonic() + 1.5
            while time.monotonic() < hold_until:
                time.sleep(0.05)
        finally:
            held.close()
        alive_until = time.monotonic() + 2.0     # 按住期间及其后 2 秒：进程都还在
        while time.monotonic() < alive_until:
            assert proc.poll() is None, "假角色在读者占着句柄期间/之后死了\n" + dead_reason()
            time.sleep(0.1)
        deadline = time.monotonic() + 3.0        # 松开后 <= 3 秒：心跳的 ts 前进
        advanced = False
        while time.monotonic() < deadline:
            ts = read_ts()
            if ts is not None and ts != first_ts:
                advanced = True
                break
            time.sleep(0.05)
        assert advanced, "松开句柄 3 秒内心跳没有前进\n" + dead_reason()
        assert proc.poll() is None, "心跳前进之后进程却不在了\n" + dead_reason()
    finally:
        stop.write_text("stop", encoding="utf-8")
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
            proc.wait(timeout=15)


# ------------------------------------------------ T245 8.1：测试进程表封闭
# （codex 2026-12-03 合并裁决 Q6 的 8.1；12-04 合并裁决 Q7 第 4 位）
#
# T245-b 的缺席核验（scripts/demo_run.ps1 的 Get-TreeAbsentIssues）读的是整机进程表：宿主上只要有
# 另一个命令行带角色脚本名的进程（别的数据目录的角色、另一份 pytest 起的假角色），六项要走到
# 归档／启动的用例就确定性失败——连"期望拒绝"的孤儿 pause 用例也失败：缺席核验先于残留核对，
# 它要断言的 pause 行根本不会打印。用例的输入不能取决于宿主上跑着什么。
#
#   · 接管（process_table 夹具，本文件每个用例自动装上）：经 run_ps1 现有的 prelude 点源一段
#     PowerShell（_TAKEOVER_PRELUDE），只接管 Get-CimInstance 对 Win32_Process 的查询。被测脚本
#     看到的进程表——下称"输入表"——只有两类行：
#       本用例可证明归属的真实进程：跑被测脚本的那个 PowerShell 会话（$PID）和它按创建时刻核过
#         父子链的子孙（脚本自己起的假角色都在这一支），加上台账 roots 里逐个经句柄核过
#         （PID，创建时刻）的进程及其子孙；
#       台账里显式写明的合成行：PID 取 4k+1（Windows 的进程号都是 4 的倍数），没有对应的进程。
#     其余行一律不给被测脚本看。原语义不变的四样：真查询失败照原样上抛（被测脚本于是按
#     "进程表读不出来"拒绝）；命令行不可读（真实行可以置盲，合成行可以不带命令行）；相关子进程
#     （真实行的父 PID、创建时刻原样，缺席核验认得出"登记 pid 的子进程"）；其他 CIM 类（原样
#     交给真 cmdlet）。
#   · 真实清理名单（夹具收尾会结束的进程）和输入表是两本账。名单只收两种进程：被测脚本在本次
#     启动里新登记、夹具打开句柄核过创建时刻的启动器（run_ps1 返回之后收进 ProcessTable.held），
#     和测试自己的子进程交回 PID 的那个孤儿（own_pid）。合成 PID 没有进程、打不开句柄，进不了
#     名单。结束之前经握着的句柄再核一次；句柄不关，这个 PID 就不会被别的进程复用。测试自己
#     手写进登记的 PID（诱饵、合成行）夹具不替它收尾——由持有它的用例自己结束。
#   · 旧投影（按创建时刻截整张表，只留晚于 pytest 进程创建时刻的行）不再使用，只作历史证据：
#     docs/reviews/2026-12-03-t245-supplement-review-glm54.md 第九节。
#   · 带固定部署的 Demo 路径另有一处读进程表：live_supervisor.py 的 snapshot() 自己起一个
#     PowerShell 会话发 Get-CimInstance，不经 prelude。它只按登记的 PID、创建时刻和 argv 核对
#     登记的进程树，不按角色脚本名扫全表，异目录的噪声对它不可见（8.1 的裁决只接管 prelude
#     这一路）。

SYNTHETIC_CREATED = "2026-12-01T20:00:00.0000000Z"      # 合成行的创建时刻：显式写明的固定值


def _synthetic_pid(n: int) -> int:
    """第 n 个合成行的 PID（T245 8.1）：2 000 000 001 起，每次加 4。Windows 的进程号都是 4 的倍数
    （句柄表索引左移两位），4k+1 的编号不会是这台机器上任何进程的 PID——被测脚本照常把它当
    进程表里的一行处理，测试的收尾却不可能拿它结束任何东西。"""
    return 2_000_000_001 + 4 * n


# 接管的 prelude（点源进运行被测脚本的会话）。只含函数定义和一个台账路径；被测脚本本身不改。
_TAKEOVER_PRELUDE = r'''# T245 8.1：测试进程表封闭
# 本文件由 tests/test_demo_run_ps1.py 的 process_table 夹具生成，经 run_ps1 的 prelude 点源进运行
# 被脚本的会话。只接管 Get-CimInstance 对 Win32_Process 的查询（文件末尾的 global:Get-CimInstance）。
# 被测脚本看到的进程表只有两类行：
#   · 本用例可证明归属的真实进程——这个 PowerShell 会话（$PID）按创建时刻核过父子链的子孙（脚本
#     自己起的假角色都在这一支），加上台账 roots 里逐个核过（PID，创建时刻）的进程及其子孙；
#   · 台账里显式写明的合成行。
# 其余行一律不给被测脚本看。真查询失败照原样上抛；其他 CIM 类原样交给真 cmdlet。
# 台账（UTF-8 的 JSON）：{"roots": [{"pid", "created"}], "synthetic": [{"pid", "parent",
# "created", "cmd", "exe"}], "blind": [pid]}。
$global:T245Ledger = '{ledger}'

function T245-IsProcessQuery($Arguments) {
    # 纯函数：这组实参是不是在查 Win32_Process——位置参数、-ClassName <名>、-ClassName:<名>
    # （PowerShell 把这种写法拆成 "-ClassName:" 和名字两个实参）三种写法都算
    $items = @($Arguments | ForEach-Object { if ($null -eq $_) { "" } else { [string]$_ } })
    for ($i = 0; $i -lt $items.Count; $i++) {
        $item = $items[$i]
        if ($i -eq 0 -and $item -ieq "Win32_Process") { return $true }
        if ($item -ieq "-ClassName" -and $i + 1 -lt $items.Count -and $items[$i + 1] -ieq "Win32_Process") { return $true }
        if ($item -ieq "-ClassName:" -and $i + 1 -lt $items.Count -and $items[$i + 1] -ieq "Win32_Process") { return $true }
        if ($item -match "^-ClassName:(.+)$" -and $Matches[1] -ieq "Win32_Process") { return $true }
    }
    return $false
}

function T245-ToUtc($Value) {
    # 纯函数：台账或合成行里的时刻 → UTC 的 DateTime。JSON 里的串按 DateTimeOffset 解析——
    # [DateTime]'…Z' 得到的是本地 Kind 的值，在这里是坑
    if ($null -eq $Value) { return $null }
    if ($Value -is [DateTime]) { return ([DateTime]$Value).ToUniversalTime() }
    return ([DateTimeOffset]::Parse([string]$Value, [Globalization.CultureInfo]::InvariantCulture)).UtcDateTime
}

function T245-Select-OwnedRows($Rows, $Roots) {
    # 纯函数：整张真实进程表 $Rows → 本用例可证明归属的行（原对象，不复制）。
    #   $Roots：每个是 @{ pid = <pid>; created = <登记的创建时刻，$null 表示不比> }。
    #   根：这一行在表里，且创建时刻与登记的相差不超过 1 秒（被测脚本核启动器用的同一个容差）；
    #        PID 上已经是别的进程的不算；进程已经不在的不算，也不报错。
    #   子孙：从根出发沿父 PID 走，每一环子进程的创建时刻都不早于父进程的（口径同被测脚本的
    #        Get-ChildMap：早于的是父 PID 被复用之前留下的陈旧链接）。
    $byPid = @{}
    foreach ($row in @($Rows)) { $byPid[[int]$row.ProcessId] = $row }
    $kids = @{}
    foreach ($row in @($Rows)) {
        $parentRow = $byPid[[int]$row.ParentProcessId]
        if ($null -eq $parentRow -or $null -eq $row.CreationDate -or $null -eq $parentRow.CreationDate) { continue }
        if (([DateTime]$row.CreationDate) -lt ([DateTime]$parentRow.CreationDate)) { continue }
        $parent = [int]$row.ParentProcessId
        if (-not $kids.ContainsKey($parent)) { $kids[$parent] = New-Object System.Collections.ArrayList }
        [void]$kids[$parent].Add([int]$row.ProcessId)
    }
    $owned = @{}
    $queue = New-Object System.Collections.Generic.Queue[int]
    foreach ($root in @($Roots)) {
        $row = $byPid[[int]$root.pid]
        if ($null -eq $row -or $null -eq $row.CreationDate) { continue }
        if ($null -ne $root.created) {
            $registered = T245-ToUtc $root.created
            if ($null -eq $registered) { continue }
            if ([math]::Abs((([DateTime]$row.CreationDate).ToUniversalTime() - $registered).TotalSeconds) -gt 1) { continue }
        }
        if (-not $owned.ContainsKey([int]$root.pid)) {
            $owned[[int]$root.pid] = $true
            $queue.Enqueue([int]$root.pid)
        }
    }
    while ($queue.Count -gt 0) {
        $current = $queue.Dequeue()
        if (-not $kids.ContainsKey($current)) { continue }
        foreach ($kid in @($kids[$current])) {
            if ($owned.ContainsKey($kid)) { continue }
            $owned[$kid] = $true
            $queue.Enqueue($kid)
        }
    }
    foreach ($row in @($Rows)) {
        if ($owned.ContainsKey([int]$row.ProcessId)) { $row }
    }
}

function global:T245-RealProcessQuery {
    # 真查询（模块限定名，绕开下面盖住它的同名函数）。隔离单测把它换成交回手写行的替身。
    CimCmdlets\Get-CimInstance @args
}

function global:Get-CimInstance {
    if (-not (T245-IsProcessQuery $args)) { return CimCmdlets\Get-CimInstance @args }
    try {
        $ledger = [IO.File]::ReadAllText($global:T245Ledger) | ConvertFrom-Json
    } catch {
        throw "T245 process-table takeover: the ledger cannot be read or parsed, so the process table counts as unreadable. $($_.Exception.Message)"
    }
    # 真查询：调用方的 -ErrorAction 等实参原样带过去，失败照原样上抛——不吞掉，也不换成空表
    $all = @(T245-RealProcessQuery @args)
    $roots = @(@{ pid = $PID; created = $null })
    foreach ($entry in @($ledger.roots)) { $roots += @{ pid = [int]$entry.pid; created = $entry.created } }
    $visible = @(T245-Select-OwnedRows $all $roots)
    $blind = @($ledger.blind | ForEach-Object { [int]$_ })
    $out = New-Object System.Collections.ArrayList
    foreach ($row in $visible) {
        $rowPid = [int]$row.ProcessId
        if ($blind -contains $rowPid) {
            # 命令行置盲：换成交不出命令行的五个字段的行（父 PID、创建时刻、映像原样），语义同
            # 读不到命令行的真实行
            $row = [pscustomobject]@{ ProcessId = $rowPid; ParentProcessId = [int]$row.ParentProcessId
                CreationDate = $row.CreationDate; CommandLine = $null; ExecutablePath = [string]$row.ExecutablePath }
        }
        [void]$out.Add($row)
    }
    foreach ($entry in @($ledger.synthetic)) {
        $created = T245-ToUtc $entry.created
        $command = [string]$entry.cmd
        if ([string]::IsNullOrEmpty($command)) { $command = $null }
        # 创建时刻按真行的口径给：本地 Kind 的 DateTime（CIM cmdlet 交回的就是这一种）
        [void]$out.Add([pscustomobject]@{ ProcessId = [int]$entry.pid; ParentProcessId = [int]$entry.parent
            CreationDate = $created.ToLocalTime(); CommandLine = $command; ExecutablePath = [string]$entry.exe })
    }
    return $out
}
'''

# 下面几条隔离单测共用的手写行（PowerShell）：创建时刻 = 2026-11-30T10:00:00Z 加 $Offset 秒
_STUB_ROW = '''
function Stub-Row([int]$Id, [int]$Parent, $Offset) {
    $created = $null
    if ($null -ne $Offset) {
        $created = ([DateTimeOffset]::Parse("2026-11-30T10:00:00Z", [Globalization.CultureInfo]::InvariantCulture)).UtcDateTime.AddSeconds([double]$Offset)
    }
    [pscustomobject]@{ ProcessId = $Id; ParentProcessId = $Parent; CreationDate = $created
        CommandLine = "cmd-$Id"; ExecutablePath = "exe-$Id"; Tag = "same object" }
}
'''

_FILETIME_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)


def _open_process_handle(pid: int):
    """打开进程的句柄——只要"查询"和"同步"两项权限，不结束任何东西。返回 (kernel32, 句柄)；
    打不开（进程已经不在、或没有权限）返回 None。句柄握着的时候这个 PID 不会被别的进程复用。"""
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    handle = kernel.OpenProcess(0x00100000 | 0x1000, False, pid)     # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    return kernel, handle


def _created_utc(kernel, handle) -> str | None:
    """句柄所指进程的创建时刻：GetProcessTimes，写成 UTC、七位小数——与 .NET 的 o 格式同口径
    （被测脚本登记启动器写的 $p.StartTime.ToUniversalTime().ToString('o') 就是它）。读不出来返回 None。"""
    from ctypes import wintypes
    stamps = [wintypes.FILETIME() for _ in range(4)]
    if not kernel.GetProcessTimes(handle, *[ctypes.byref(stamp) for stamp in stamps]):
        return None
    ticks = (stamps[0].dwHighDateTime << 32) | stamps[0].dwLowDateTime      # 1601-01-01 起的 100 纳秒数
    moment = _FILETIME_EPOCH + timedelta(microseconds=ticks // 10)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ticks % 10_000_000:07d}Z"


def _still_running(kernel, handle) -> bool:
    return kernel.WaitForSingleObject(handle, 0) == 0x102                # WAIT_TIMEOUT：还在


def _same_moment(created: str, started: str) -> bool:
    """两个时刻串是不是同一个时刻（相差不超过 1 秒——被测脚本核"登记的启动器还是不是那一个"
    用的也是这个容差）。任一个读不出来、或者不带时区，返回 False。"""
    try:
        gap = (utc(created) - utc(started)).total_seconds()
    except (ValueError, TypeError):
        return False
    return abs(gap) <= 1.0


def _registry_identities(data: Path) -> dict[int, str]:
    """数据目录的登记（instances.json）里每一条的身份：{pid: started_utc}。登记不存在、读不出、
    不是合法 JSON 时返回空；pid 不是正整数、started_utc 读不出的条目略过。收尾和启动前的登记
    快照都经它——坏登记不在收尾的时候再抛一次。"""
    try:
        entries = read_instances(data)["instances"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    found: dict[int, str] = {}
    for entry in entries:
        try:
            pid = int(entry["pid"])
            started = str(entry["started_utc"])
        except (KeyError, TypeError, ValueError):
            continue
        if pid > 0:
            found[pid] = started
    return found


class ProcessTable:
    """一份用例的输入表台账和真实清理名单（T245 8.1）。

    输入表（被测脚本看得到的）：roots 里可证明归属的真实进程及其子孙 + synthetic 里的显式合成行；
    blind 是输入表里命令行置盲的真实进程。台账 table.json 每次 run_ps1 起被测脚本之前写一次，
    接管的 prelude 每次被问到 Win32_Process 时读它。

    真实清理名单（夹具收尾会结束的进程）不写进台账，被测脚本看不到：held 里是夹具握着句柄、经
    句柄核过创建时刻的进程——被测脚本在本次启动里新登记的启动器（run_ps1 返回之后收进来）和
    own_pid 登记的孤儿。合成行没有进程、打不开句柄，进不了 held。"""

    def __init__(self, folder: Path):
        folder.mkdir(parents=True)
        self.prelude = folder / "win32-process.ps1"
        self.ledger = folder / "table.json"
        self.roots: dict[int, str] = {}            # 输入表：pid → 创建时刻（经句柄读出）
        self.synthetic: list[dict] = []            # 输入表：显式合成行
        self.blind: set[int] = set()               # 输入表：命令行置盲的真实进程
        self.watched: list[Path] = []              # fake_roles 交给它盯着的登记目录
        self.held: dict[int, tuple] = {}           # 真实清理名单：pid → (kernel32, 句柄, 创建时刻)
        self._before: dict[Path, dict[int, str]] = {}
        quoted = str(self.ledger).replace("'", "''")
        self.prelude.write_text(_TAKEOVER_PRELUDE.replace("{ledger}", quoted), encoding="utf-8-sig")
        self.write()

    @property
    def synthetic_pids(self) -> set[int]:
        return {row["pid"] for row in self.synthetic}

    def add_synthetic(self, *, cmd: str | None, exe: str = "", parent: int = 0,
                      created: str = SYNTHETIC_CREATED) -> int:
        """输入表里显式加一行合成的，返回它的 PID。cmd 给 None 的话这一行读不出命令行。"""
        pid = _synthetic_pid(len(self.synthetic) + 1)
        assert not _process_alive(pid), f"合成 PID {pid} 上居然有进程：换一个编号"
        self.synthetic.append({"pid": pid, "parent": parent, "created": created, "cmd": cmd, "exe": exe})
        return pid

    def unreadable_command_line(self, pid: int) -> None:
        """输入表里这个真实进程的行照给（父 PID、创建时刻、映像原样），命令行读不出来。"""
        self.blind.add(pid)

    def own(self, proc) -> int:
        """测试自己起的进程（持有 Popen 对象）登记进输入表的 roots：PID + 经句柄读出的创建时刻。
        它不在真实清理名单里——没经被测脚本登记，收尾由持有它的用例自己结束。"""
        pid = int(proc.pid)
        opened = _open_process_handle(pid)
        assert opened is not None, f"PID {pid} 上打不开进程句柄，登记不了归属"
        kernel, handle = opened
        try:
            created = _created_utc(kernel, handle)
        finally:
            kernel.CloseHandle(handle)
        assert created is not None, f"PID {pid} 的创建时刻读不出来"
        self.roots[pid] = created
        return pid

    def own_pid(self, pid: int) -> None:
        """不是经 Popen 对象、而是测试自己的子进程交回的文件里读到的 PID（孤儿用例的孙进程）：
        打开句柄、读创建时刻，登记进输入表的 roots；句柄一直握着（held）——它因此也在真实清理
        名单里，收尾经这个句柄核对后结束。"""
        opened = _open_process_handle(pid)
        assert opened is not None, f"PID {pid} 上打不开进程句柄，登记不了归属"
        kernel, handle = opened
        created = _created_utc(kernel, handle)
        if created is None:
            kernel.CloseHandle(handle)
            raise AssertionError(f"PID {pid} 的创建时刻读不出来")
        self.held[pid] = (kernel, handle, created)
        self.roots[pid] = created

    def watch(self, data: Path) -> None:
        if data not in self.watched:
            self.watched.append(data)

    def write(self) -> None:
        """把输入表写成台账（接管的 prelude 读的那一份）。真实清理名单不写在这里。"""
        doc = {"roots": [{"pid": pid, "created": created} for pid, created in sorted(self.roots.items())],
               "synthetic": self.synthetic, "blind": sorted(self.blind)}
        self.ledger.write_text(json.dumps(doc, ensure_ascii=True), encoding="utf-8")

    def before_launch(self) -> None:
        """run_ps1 起被测脚本之前：记下各登记目录现有的身份，写台账。"""
        self._before = {data: _registry_identities(data) for data in self.watched}
        self.write()

    def after_launch(self) -> None:
        """run_ps1 返回之后（超时、失败也一样）：被测脚本这次新写进登记的启动器逐个打开句柄，
        登记的 started_utc 和句柄读出的创建时刻对得上（相差不超过 1 秒）才收——收进 held（真实
        清理名单）和 roots（下次启动时被测脚本还要看得到它们：重启、恢复的用例）。测试在启动之前
        手写进登记的条目不算新；脚本没登记过的进程一律不给它背书。"""
        for data in self.watched:
            before = self._before.get(data, {})
            for pid, started in _registry_identities(data).items():
                if before.get(pid) == started or pid in self.held or pid in self.synthetic_pids:
                    continue
                opened = _open_process_handle(pid)
                if opened is None:
                    continue                    # 已经不在了：没有东西要结束，也不用给它看
                kernel, handle = opened
                created = _created_utc(kernel, handle)
                if created is None or not _same_moment(created, started):
                    kernel.CloseHandle(handle)
                    continue                    # 登记的身份和这个 PID 上的进程对不上：不背书
                self.held[pid] = (kernel, handle, created)
                self.roots[pid] = created

    def cleanup_list(self, data: Path) -> list[int]:
        """真实清理名单：登记里此刻还在、且本夹具为它握着经核对的句柄的启动器。合成 PID、测试
        手写进登记的 PID 都不在名单里。"""
        return [pid for pid in sorted(_registry_identities(data))
                if pid not in self.synthetic_pids and pid in self.held
                and _still_running(self.held[pid][0], self.held[pid][1])]

    def end(self, pids: list[int]) -> None:
        """结束名单里的进程树：每个 PID 都握着句柄——句柄不关，这个 PID 就不会被别的进程复用，
        taskkill /PID 落不到别人头上；结束之前经句柄再核一次创建时刻。之后最多等 30 秒。"""
        for pid in pids:
            kernel, handle, created = self.held[pid]
            if _created_utc(kernel, handle) != created or not _still_running(kernel, handle):
                continue
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and any(
                _still_running(self.held[pid][0], self.held[pid][1]) for pid in pids):
            time.sleep(0.2)

    def close(self) -> None:
        for kernel, handle, _created in self.held.values():
            kernel.CloseHandle(handle)
        self.held.clear()


@pytest.fixture(autouse=True)
def process_table(tmp_path, monkeypatch):
    """T245 8.1：本文件每个用例一份。装上之后 run_ps1 每次起被测脚本都先点源接管的 prelude，
    被测脚本对 Win32_Process 的查询只看得到本用例可证明归属的进程和显式的合成行。要往输入表里
    放东西的用例把 process_table 写进参数（own / own_pid / add_synthetic /
    unreadable_command_line）。用例结束时关掉握着的句柄。"""
    table = ProcessTable(tmp_path / "process-table")
    monkeypatch.setitem(globals(), "_PROCESS_TABLE", table)
    yield table
    table.close()


def _owned_trees_to_end(data: Path) -> list[int]:
    """真实清理名单（T245 8.1）：夹具装上了就是 ProcessTable.cleanup_list——被测脚本登记、夹具经
    句柄核过、此刻还在的启动器。没装上（只有别的文件不经夹具调用时才会这样）照老样子取登记里
    还活着的全部 PID。"""
    if _PROCESS_TABLE is None:
        return [pid for pid in _launchers(data) if _process_alive(pid)]
    return _PROCESS_TABLE.cleanup_list(data)


def _force_end_trees(data: Path) -> None:
    """结束真实清理名单里的启动器整棵树。"""
    pids = _owned_trees_to_end(data)
    if _PROCESS_TABLE is None:
        for pid in pids:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        _PROCESS_TABLE.end(pids)


def _ps_single_quoted(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _takeover_report(process_table, folder: Path, body: str) -> str:
    """点源接管 prelude 之后跑一段测试自己的 PowerShell，报告经 UTF-8 文件交回（conftest 的
    powershell_report）。下面几条只考 prelude 自己：真查询换成交回手写行的替身，不发 CIM 查询、
    不起任何角色、不结束任何进程。"""
    return powershell_report(folder, ". " + _ps_single_quoted(str(process_table.prelude)) + "\n" + body)


def test_t245_takeover_recognises_every_spelling_of_a_win32_process_query(tmp_path, process_table):
    """接管只认 Win32_Process 这一个类：位置参数、-ClassName <名>、-ClassName:<名>（PowerShell 把
    它拆成两个实参，或者并成一个）三种写法都算；别的类、差一个字母的类名、空实参都不算。
    只考 prelude 的纯函数 T245-IsProcessQuery。"""
    report = _takeover_report(process_table, tmp_path, """
$shapes = @(
    @('Win32_Process', '-ErrorAction', 'Stop'),
    @('-ClassName', 'Win32_Process', '-Filter', 'ProcessId = 1'),
    @('-ClassName:', 'Win32_Process'),
    @('-ClassName:Win32_Process'),
    @('win32_process'),
    @('Win32_OperatingSystem'),
    @('-ClassName', 'Win32_LogicalDisk'),
    @('Win32_ProcessExtra'),
    @(),
    @('-Filter', "Name = 'Win32_Process'")
)
$answers = @($shapes | ForEach-Object { [int](T245-IsProcessQuery $_) })
[System.IO.File]::WriteAllText($env:MT5_CHILD_REPORT, ($answers -join ''), (New-Object System.Text.UTF8Encoding($false)))
""")
    assert report == "1111100000", report


def test_t245_takeover_keeps_only_rows_this_case_can_vouch_for(tmp_path, process_table):
    """输入表的归属规则（纯函数 T245-Select-OwnedRows）：根的创建时刻与登记的对不上就不要
    （PID 已是别的进程），进程不在也不报错；子孙沿父 PID 走，每一环子进程都不早于父进程
    （陈旧链接不算），没有创建时刻的那一环断开；无关的行一律不给。交回的是原对象，不复制。"""
    report = _takeover_report(process_table, tmp_path, _STUB_ROW + """
$rows = @(
    (Stub-Row 100 1 0), (Stub-Row 101 100 1), (Stub-Row 102 101 2), (Stub-Row 103 100 -30),
    (Stub-Row 200 1 -5), (Stub-Row 104 999 3), (Stub-Row 105 100 $null), (Stub-Row 106 105 1)
)
$round1 = @(T245-Select-OwnedRows $rows @(@{ pid = 100; created = $null }))
$base = ([DateTimeOffset]::Parse("2026-11-30T10:00:00Z", [Globalization.CultureInfo]::InvariantCulture)).UtcDateTime
$more = @((Stub-Row 300 1 10.5), (Stub-Row 301 300 11), (Stub-Row 400 1 25), (Stub-Row 401 400 26))
$round2 = @(T245-Select-OwnedRows ($rows + $more) @(
    @{ pid = 300; created = "2026-11-30T10:00:10.0000000Z" },
    @{ pid = 400; created = $base.AddSeconds(20) },
    @{ pid = 500; created = "2026-11-30T10:00:00.0000000Z" }
))
$text = "r1=" + (($round1 | ForEach-Object { $_.ProcessId }) -join ',') +
    ";r2=" + (($round2 | ForEach-Object { $_.ProcessId }) -join ',') +
    ";same=" + [object]::ReferenceEquals($round2[0], $more[0]) +
    ";still-tagged=" + ($round1[1].Tag -ceq 'same object')
[System.IO.File]::WriteAllText($env:MT5_CHILD_REPORT, $text, (New-Object System.Text.UTF8Encoding($false)))
""")
    assert report == "r1=100,101,102;r2=300,301;same=True;still-tagged=True", report


def test_t245_takeover_feeds_owned_rows_blind_copies_and_synthetic_rows(tmp_path, process_table):
    """接管的 Get-CimInstance 交回什么（真查询换成交回手写行的替身）：会话自己的行和它按创建
    时刻核过的子进程、台账 roots 里身份对得上的进程及其子进程——都是原对象；命令行置盲的行
    换成交不出命令行的副本（父 PID、创建时刻、映像原样）；合成行追加在后，创建时刻是本地
    Kind（同真行的口径）。无关的行、身份对不上的 PID、没有创建时刻的那一环，都不交回。调用方
    的实参（-ErrorAction Stop）原样带到真查询。"""
    process_table.roots[300] = "2026-11-30T10:00:10.0000000Z"      # 与行上的创建时刻差半秒：算
    process_table.roots[400] = "2026-11-30T10:00:20.0000000Z"      # 行上的进程晚 5 秒才建：PID 已是别人的
    process_table.roots[500] = "2026-11-30T10:00:00.0000000Z"      # 表里没有这个进程：略过
    process_table.unreadable_command_line(101)
    command = '"C:\\elsewhere\\venv\\Scripts\\python.exe" -u C:\\elsewhere\\live_runner.py --data-dir C:\\elsewhere\\data --loop'
    synthetic = process_table.add_synthetic(cmd=command, exe="C:\\elsewhere\\venv\\Scripts\\python.exe",
                                            parent=7)
    process_table.write()
    report = json.loads(_takeover_report(process_table, tmp_path, _STUB_ROW + """
function global:T245-RealProcessQuery {
    $global:StubSeen += , @($args)
    Stub-Row $PID 1 0
    Stub-Row 101 $PID 1
    Stub-Row 200 1 -5
    Stub-Row 300 1 10.5
    Stub-Row 301 300 11
    Stub-Row 400 1 25
    Stub-Row 401 400 26
    Stub-Row 105 $PID $null
    Stub-Row 106 105 1
}
$global:StubSeen = @()
$out = @(Get-CimInstance Win32_Process -ErrorAction Stop)
$rows = @($out | ForEach-Object {
    [ordered]@{ pid = [int]$_.ProcessId; parent = [int]$_.ParentProcessId
        created = $(if ($null -ne $_.CreationDate) { $_.CreationDate.ToString('o') } else { $null })
        kind = $(if ($null -ne $_.CreationDate) { [string]$_.CreationDate.Kind } else { '' })
        cmd = $_.CommandLine; exe = $_.ExecutablePath
        same = ($_.PSObject.Properties['Tag'] -ne $null) }
})
$report = [ordered]@{ session = $PID; seen = @($global:StubSeen | ForEach-Object { $_ -join '|' }); rows = $rows }
[System.IO.File]::WriteAllText($env:MT5_CHILD_REPORT, (ConvertTo-Json -InputObject $report -Depth 5 -Compress), (New-Object System.Text.UTF8Encoding($false)))
"""))
    session = report["session"]
    assert report["seen"] == ["Win32_Process|-ErrorAction|Stop"], report
    rows = {row["pid"]: row for row in report["rows"]}
    assert sorted(rows) == sorted([session, 101, 300, 301, synthetic]), report
    assert rows[session] == {"pid": session, "parent": 1, "created": "2026-11-30T10:00:00.0000000Z",
                             "kind": "Utc", "cmd": f"cmd-{session}", "exe": f"exe-{session}", "same": True}
    # 置盲的子进程：父 PID、创建时刻、映像原样，命令行读不出来；它是副本，不是原对象
    assert rows[101] == {"pid": 101, "parent": session, "created": "2026-11-30T10:00:01.0000000Z",
                         "kind": "Utc", "cmd": None, "exe": "exe-101", "same": False}
    assert rows[300]["same"] is True and rows[300]["cmd"] == "cmd-300", report
    assert rows[301] == {"pid": 301, "parent": 300, "created": "2026-11-30T10:00:11.0000000Z",
                         "kind": "Utc", "cmd": "cmd-301", "exe": "exe-301", "same": True}
    # 合成行：创建时刻是本地 Kind 的同一个时刻
    assert rows[synthetic] == {"pid": synthetic, "parent": 7, "cmd": command, "same": False,
                               "exe": "C:\\elsewhere\\venv\\Scripts\\python.exe", "kind": "Local",
                               "created": rows[synthetic]["created"]}, report
    assert utc(rows[synthetic]["created"]) == utc(SYNTHETIC_CREATED), report


def test_t245_takeover_lets_a_failed_query_fail_and_an_unreadable_ledger_fail(tmp_path, process_table):
    """"查询失败"的原语义：真查询抛出来，接管不吞、不换成空表——带不带 -ErrorAction Stop 都
    照原样上抛（被测脚本于是按"进程表读不出来"拒绝）。台账读不出来也一样：先于真查询就抛，
    真查询根本不发。"""
    report = _takeover_report(process_table, tmp_path, """
function global:T245-RealProcessQuery { throw 'injected: the Win32_Process query failed' }
try { $null = @(Get-CimInstance Win32_Process -ErrorAction Stop); $failed = 'NO-ERROR' }
catch { $failed = $_.Exception.GetType().Name + '|' + $_.Exception.Message }
try { $null = @(Get-CimInstance Win32_Process); $plain = 'NO-ERROR' }
catch { $plain = $_.Exception.GetType().Name }
[System.IO.File]::WriteAllText($env:MT5_CHILD_REPORT, "failed=$failed;plain=$plain", (New-Object System.Text.UTF8Encoding($false)))
""")
    assert report == ("failed=RuntimeException|injected: the Win32_Process query failed;"
                      "plain=RuntimeException"), report
    process_table.ledger.unlink()
    report = _takeover_report(process_table, tmp_path, _STUB_ROW + """
function global:T245-RealProcessQuery { $global:StubCalled = $true; Stub-Row $PID 1 0 }
$global:StubCalled = $false
try { $null = @(Get-CimInstance Win32_Process -ErrorAction Stop); $unreadable = 'NO-ERROR' }
catch { $unreadable = $_.Exception.Message }
$text = "unreadable=" + ($unreadable -match 'ledger') + ";stub=" + $global:StubCalled
[System.IO.File]::WriteAllText($env:MT5_CHILD_REPORT, $text, (New-Object System.Text.UTF8Encoding($false)))
""")
    assert report == "unreadable=True;stub=False", report


def test_t245_takeover_leaves_other_cim_classes_alone_and_fails_with_the_real_query(tmp_path, process_table):
    """对着真的 CIM 查询（Windows）：其他类原样交给真 cmdlet（Win32_OperatingSystem 的标题与
    直接调真 cmdlet 的相同）；Win32_Process 只交回这个会话和它按创建时刻核过父子链的子孙——期望
    集由探针用真表独立算一遍，位置参数和 -ClassName 两种写法结果相同，交回的还是真行
    （CimInstance）；真查询失败（不存在的命名空间）照原样上抛。"""
    report = json.loads(_takeover_report(process_table, tmp_path, r"""
$os = Get-CimInstance Win32_OperatingSystem
$realOs = CimCmdlets\Get-CimInstance Win32_OperatingSystem
$byPosition = @(Get-CimInstance Win32_Process -ErrorAction Stop)
$byName = @(Get-CimInstance -ClassName Win32_Process -ErrorAction Stop)
$onlyMine = @(Get-CimInstance Win32_Process -Filter "ProcessId = $PID")
$real = @(CimCmdlets\Get-CimInstance Win32_Process -ErrorAction Stop)
$byPid = @{}
foreach ($r in $real) { $byPid[[int]$r.ProcessId] = $r }
$kids = @{}
foreach ($r in $real) {
    $p = $byPid[[int]$r.ParentProcessId]
    if ($null -eq $p) { continue }
    if (([DateTime]$r.CreationDate) -lt ([DateTime]$p.CreationDate)) { continue }
    $k = [int]$r.ParentProcessId
    if (-not $kids.ContainsKey($k)) { $kids[$k] = New-Object System.Collections.ArrayList }
    [void]$kids[$k].Add([int]$r.ProcessId)
}
$want = New-Object System.Collections.ArrayList
$queue = New-Object System.Collections.Generic.Queue[int]
$queue.Enqueue($PID)
while ($queue.Count -gt 0) {
    $c = $queue.Dequeue()
    [void]$want.Add($c)
    if ($kids.ContainsKey($c)) { foreach ($kid in @($kids[$c])) { $queue.Enqueue($kid) } }
}
try { $null = @(Get-CimInstance Win32_Process -Namespace 'root/T245Nope' -ErrorAction Stop); $failed = 'NO-ERROR' }
catch { $failed = $_.Exception.GetType().Name }
$report = [ordered]@{
    session = $PID
    otherClassUntouched = ((-not [string]::IsNullOrEmpty([string]$os.Caption)) -and ([string]$os.Caption -ceq [string]$realOs.Caption))
    want = (@($want | Sort-Object -Unique) -join ',')
    gotPositional = (@($byPosition | ForEach-Object { [int]$_.ProcessId } | Sort-Object -Unique) -join ',')
    gotNamed = (@($byName | ForEach-Object { [int]$_.ProcessId } | Sort-Object -Unique) -join ',')
    onlyMine = $onlyMine.Count
    rowType = $(if ($byPosition.Count -gt 0) { $byPosition[0].GetType().FullName } else { '' })
    failedQuery = $failed
}
[System.IO.File]::WriteAllText($env:MT5_CHILD_REPORT, (ConvertTo-Json -InputObject $report -Depth 4 -Compress), (New-Object System.Text.UTF8Encoding($false)))
"""))
    assert report["otherClassUntouched"] is True, report
    assert report["want"] == report["gotPositional"] == report["gotNamed"], report
    seen = report["gotPositional"].split(",")
    assert str(report["session"]) in seen and not {"0", "4"} & set(seen), report
    assert report["onlyMine"] == 1, report                      # -Filter 也原样带到真查询
    assert report["rowType"].endswith("CimInstance"), report    # 真行原对象
    assert "CimException" in report["failedQuery"], report      # 不存在的命名空间：真查询的异常原样上抛


def test_t245_the_creation_time_read_through_a_handle_is_the_stamp_the_script_registers(tmp_path, process_table):
    """归属核对靠的是"句柄读出的创建时刻"与"被测脚本登记的 started_utc"是同一个时刻。被测脚本
    登记（Start-DemoProcess）写的是 $p.StartTime.ToUniversalTime().ToString('o')；夹具读的是
    GetProcessTimes（_created_utc）。对一个测试自己起的短命 PowerShell 进程两样各读一次：同一
    秒、_same_moment 认它们是同一时刻；差 5 秒、读不出、不带时区的都不认。own() 登记进输入表
    的就是这个时刻。启动之前就手写进登记的活进程，after_launch 不背书（不进真实清理名单）；
    启动之后才出现在登记里的、身份对得上的才收——那是被测脚本登记的启动器的形状。

    只起一个自己会退出的 PowerShell（等放行文件），不结束任何进程。"""
    stamp_file, release = tmp_path / "stamp.txt", tmp_path / "release"
    quoted_stamp = str(stamp_file).replace("'", "''")
    quoted_release = str(release).replace("'", "''")
    proc = subprocess.Popen(
        ["powershell", "-NoProfile", "-Command",
         "[IO.File]::WriteAllText('" + quoted_stamp + "', "
         "((Get-Process -Id $PID).StartTime.ToUniversalTime().ToString('o'))); "
         "$until = (Get-Date).AddSeconds(40); "
         "while (-not (Test-Path -LiteralPath '" + quoted_release + "') -and (Get-Date) -lt $until) "
         "{ Start-Sleep -Milliseconds 50 }; exit 0"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    data = _data_dir(tmp_path)

    def entry() -> dict:
        return registry_entry(proc.pid, "runner", "PaperSoak", MAGIC, stamp)   # 下面要写两次的同一条登记

    try:
        stamp = ""
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if stamp_file.exists():
                stamp = stamp_file.read_text(encoding="utf-8").strip()   # 被测脚本登记启动器时写的那一种串
                if stamp:
                    break
            time.sleep(0.05)
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{7}Z", stamp), stamp
        opened = _open_process_handle(proc.pid)
        assert opened is not None, "打不开自己刚起的进程的句柄"
        kernel, handle = opened
        try:
            created = _created_utc(kernel, handle)
        finally:
            kernel.CloseHandle(handle)
        assert created[:19] == stamp[:19], (created, stamp)
        assert _same_moment(created, stamp), (created, stamp)
        assert not _same_moment(created, "not a time")
        assert _same_moment(created, stamp[:-1] + "5Z")         # 小数位变了、还是同一秒内：算
        later = (utc(stamp) + timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%S.%f") + "0Z"
        assert not _same_moment(created, later), later            # 差 5 秒：不是同一个进程
        assert not _same_moment(created, stamp.replace("Z", ""))  # 不带时区：判不了，不认
        assert process_table.own(proc) == proc.pid and process_table.roots[proc.pid] == created
        # 启动之前就手写进登记的活进程：不算被测脚本这次登记的，不背书
        process_table.watch(data)
        write_instances(data, [entry()])
        process_table.before_launch()
        process_table.after_launch()
        assert process_table.held == {} and process_table.cleanup_list(data) == []
        assert _owned_trees_to_end(data) == []
        # 启动之后才出现在登记里、身份对得上：收进真实清理名单和输入表的 roots
        write_instances(data, [])
        process_table.before_launch()
        write_instances(data, [entry()])
        process_table.after_launch()
        assert list(process_table.held) == [proc.pid] and process_table.roots[proc.pid] == created
        assert process_table.cleanup_list(data) == [proc.pid] and _owned_trees_to_end(data) == [proc.pid]
        assert _registry_identities(data) == {proc.pid: stamp}
    finally:
        release.write_text("go", encoding="utf-8")               # 放行：它自己退出
        with contextlib.suppress(Exception):
            proc.wait(timeout=50)
    assert proc.returncode == 0


def test_t245_synthetic_pids_are_never_live_processes_and_stay_out_of_the_cleanup_list(tmp_path, process_table):
    """合成 PID 的编号：从 2 000 000 001 起每次加 4（Windows 的进程号都是 4 的倍数，这些不是），
    彼此不同，都在 Int32 之内；本机上确实没有这些 PID 的进程。登记里只有合成 PID 的条目时，
    真实清理名单是空的——合成行只在输入表里。"""
    pids = [process_table.add_synthetic(cmd="x", parent=0) for _ in range(3)]
    assert pids == [_synthetic_pid(n) for n in (1, 2, 3)] and len(set(pids)) == 3
    assert all(pid % 4 == 1 and 0 < pid < 2 ** 31 for pid in pids)
    assert not any(_process_alive(pid) for pid in pids), "合成 PID 上有进程"
    assert process_table.synthetic_pids == set(pids)
    data = _data_dir(tmp_path)
    write_instances(data, [registry_entry(pid, "runner", "PaperSoak", MAGIC) for pid in pids])
    assert process_table.cleanup_list(data) == []
    process_table.write()
    ledger = json.loads(process_table.ledger.read_text(encoding="utf-8"))
    assert [row["pid"] for row in ledger["synthetic"]] == pids and ledger["roots"] == []
    assert "held" not in ledger and "watched" not in ledger      # 真实清理名单不写进输入表的台账


# ------------------------------------------------ T245：PaperSoak 的受支持恢复路径
# （角色已死、原目录仍有旧登记——2026-12-01 生产事故的 D118 路径，裁决
# docs/reviews/2026-12-01-papersoak-restart-codex-ruling.md 第 2 步）
# 事故现场：20:01 三个角色进程被外部结束，data-paper\live 留下三条旧登记（pid 已不在、
# mode=PaperSoak、deployment_sha=""——没有验证身份）、run-manifest.json、pause-902610.json、
# runner-902610.lock、paper\state-902610.json。20:24 经原载体重启在 3.5 秒内被拒：
# 不带 -DeploymentSha 时登记里有条目就拒（verified-tree-required: legacy entries …），
# 而 PaperSoak 拒收 -DeploymentSha——候选从此不能在"角色已死、原目录仍有旧登记"时重启。
# 修复（裁决选 (3)，不移文件、不绕过检查）：
#   · PaperSoak 的验证身份 {tree_head, deployment_dir, data_dir, mode} 写进新登记
#     （deployment_sha 语义不变，保持空串）；本版起的登记在角色死亡后再启动时，
#     身份一致 + 整棵树确证不在 → 旧登记原样归档 → 全新启动，不需要开关；
#   · 旧登记（没有验证身份）的收编入口：显式 -AdoptDeadRegistry "<原因>"，缺省不开——
#     不带开关时旧登记仍按现状拒绝（fail-closed，不自动收编）；
#   · 收编逐条核 mode/data_dir/deployment_dir 与本次一致、runner 的 magic 在本次配置里、
#     整棵树确证不在（登记 pid 不在进程表，且进程表里没有命令行同时含登记 data_dir 与
#     角色脚本的进程）；全部通过才把整份 instances.json 原样归档（evidence\instances\
#     retired-<utc>.json + sha256 + 原因，目标已存在则拒绝），再走 T225 的全新启动路径
#     （残留控制文件核对照旧生效：pause-<magic>.json 是残留，脚本不代删；<role>.lock 是
#     fileio 内核锁的残壳，进程死后锁自动失效，不算残留）；
#   · Demo 不开放收编：Demo 有更强的固定部署恢复路径（-DeploymentSha + supervisor 整树
#     核验），拒绝而不是忽略；Demo 路径（带 -DeploymentSha）的行为逐字节不变。

def head_of_repo() -> str:
    return subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
                          capture_output=True, text=True, timeout=60, check=True).stdout.strip()


def legacy_paper_entries(data: Path, cfg: Path) -> list[dict]:
    """三条旧登记（2026-12-01 事故现场形状）：pid 都已退出、mode=PaperSoak、
    deployment_sha 是空串（没有 verified_identity），data_dir/deployment_dir/argv
    与本次调用一致。"""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    common = {"mode": "PaperSoak", "started_utc": now, "data_dir": str(data),
              "deployment_dir": str(REPO_ROOT), "deployment_sha": "",
              "account_hint": "paper", "gateway_config": str(data.parent / "gateway.json")}
    script_argv = [sys.executable, "-u", "--data-dir", str(data), "--loop"]
    return [
        {**common, "pid": _dead_pid(), "kind": "runner", "magic": MAGIC,
         "log": "C:\\synthetic.log",
         "argv": [sys.executable, "-u", str(REPO_ROOT / "scripts" / "live_runner.py")]
                 + script_argv[2:] + ["--config", str(cfg), "--paper"]},
        {**common, "pid": _dead_pid(), "kind": "risk", "magic": None,
         "log": "C:\\synthetic.log",
         "argv": [sys.executable, "-u", str(REPO_ROOT / "scripts" / "risk_process.py")]
                 + script_argv[2:]},
        {**common, "pid": _dead_pid(), "kind": "reconcile", "magic": None,
         "log": "C:\\synthetic.log",
         "argv": [sys.executable, "-u", str(REPO_ROOT / "scripts" / "live_reconcile.py")]
                 + script_argv[2:]},
    ]


def incident_live_dir(data: Path, cfg: Path) -> tuple[bytes, bytes]:
    """事故现场的最小复刻：三条旧登记 + paper 状态（0.01 手多单、余额 10013.795）+
    runner 锁残壳 + 运行窗（一条 start）。返回 (instances.json 字节, run-manifest.json 字节)。"""
    live = data / "live"
    (live / "paper").mkdir(parents=True, exist_ok=True)
    write_instances(data, legacy_paper_entries(data, cfg))
    (live / "paper" / f"state-{MAGIC}.json").write_text(json.dumps(
        {"magic": MAGIC, "positions": [{"side": "buy", "volume": 0.01, "price": 2641.5}],
         "balance": 10013.795, "equity": 10019.95}, ensure_ascii=True), encoding="utf-8")
    (live / f"runner-{MAGIC}.lock").write_text("", encoding="utf-8")
    manifest = {"schema_version": 1, "mode": "PaperSoak", "magics": [MAGIC],
                "runs": [{"started_utc": "2026-12-01T11:44:00.0000000Z",
                          "log_dir": "C:\\logs", "kind": "start", "mode": "PaperSoak"}],
                "account_hint": "paper"}
    (live / "run-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return (live / "instances.json").read_bytes(), (live / "run-manifest.json").read_bytes()


def assert_refused_in_place(data: Path, log_dir: Path, *, instances: bytes,
                            manifest: bytes | None, out: str) -> None:
    """拒绝且现场原样：登记与运行窗字节不变、没有归档、零角色（日志目录没有日志、
    没有 pids.txt）。"""
    said = flat(out)
    assert (data / "live" / "instances.json").read_bytes() == instances, "登记被改动了\n" + out
    mf = data / "live" / "run-manifest.json"
    if manifest is None:
        assert not mf.exists(), "运行窗被写了\n" + out
    else:
        assert mf.read_bytes() == manifest, "运行窗被改动了\n" + out
    assert not (data / "live" / "evidence" / "instances").exists(), "发生了归档\n" + out
    assert not list(log_dir.glob("*.log")), "起了角色（日志目录里有日志）\n" + out
    assert not (log_dir / "pids.txt").exists(), "起了角色（pids.txt 有记录）\n" + out
    return said


T245_PINNED_NOW = "2026-12-01T20:30:00Z"


def fixed_clock_prelude(path: Path, now: str) -> Path:
    """把 Get-Date 钉在固定 UTC 时刻（T245）：只用于让归档的 retired-<utc> 文件名确定，
    好预先放一个同名归档来核对"目标已存在则拒绝"。拒绝发生在任何角色启动之前，钉住的
    钟不影响心跳新鲜度核对。被测的脚本本身一字不改。"""
    path.write_text(
        "function global:Get-Date {\n"
        "    param([string]$Format)\n"
        "    $t = [DateTime]'" + now + "'\n"
        "    if ($Format) { return $t.ToString($Format, [Globalization.CultureInfo]::InvariantCulture) }\n"
        "    return $t\n"
        "}\n", encoding="utf-8")
    return path


def test_t245_adopt_retires_a_dead_legacy_registry_and_starts_verified(tmp_path):
    """【T245 主案，父提交上红】本案条件：instances.json 三条旧登记（无 deployment_sha、
    pid 都不在进程表）、mode=PaperSoak、data_dir/deployment_dir/argv 与本次一致、
    paper 状态在、run-manifest 在 → -AdoptDeadRegistry 显式恢复启动成功：三角色起来；
    旧登记原样归档（retired-<utc>.json 逐字节相同 + sha256 + 原因照录）；新登记带
    PaperSoak 的验证身份（tree_head=部署树 HEAD、deployment_dir、data_dir、mode；
    deployment_sha 保持空串）；paper 状态字节不变；运行窗追加一条 restart（demo_check 的
    manifest.run 白名单只认 start/restart，收编续的是同一份运行窗与纸面状态，故复用
    restart 而不是新 kind）；runner-<magic>.lock 不算残留，不拦收编。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    instances_before, _manifest_before = incident_live_dir(data, cfg_dir)
    paper_state = data / "live" / "paper" / f"state-{MAGIC}.json"
    state_bytes = paper_state.read_bytes()
    reason = "incident 2026-12-01: three roles dead, registry has no verified identity"
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, "-AdoptDeadRegistry", reason, cfg_dir=cfg_dir)
        out = out_text(proc)
        entries = read_instances(data)["instances"]
    assert proc.returncode == 0, _diag(proc)
    assert "收编完成（T245）" in flat(out), out
    assert reason in flat(out), out
    assert sorted(e["kind"] for e in entries) == ["reconcile", "risk", "runner"], entries
    for e in entries:
        assert e["deployment_sha"] == "", entries
        vi = e["verified_identity"]
        assert vi["tree_head"] == head_of_repo(), entries
        assert vi["deployment_dir"] == str(REPO_ROOT), entries
        assert vi["data_dir"] == str(data), entries
        assert vi["mode"] == "PaperSoak", entries
    assert paper_state.read_bytes() == state_bytes, "纸面状态被改动了"
    assert (data / "live" / f"runner-{MAGIC}.lock").exists()
    ev = data / "live" / "evidence" / "instances"
    retired = [p for p in ev.glob("retired-*.json") if not p.name.endswith(".reason.json")]
    assert len(retired) == 1, list(ev.iterdir())
    assert retired[0].read_bytes() == instances_before, "归档不是原字节"
    digest = hashlib.sha256(instances_before).hexdigest()
    sidecars = list(ev.glob("retired-*.sha256"))
    assert len(sidecars) == 1
    assert sidecars[0].read_text(encoding="utf-8").strip() == f"{digest}  {retired[0].name}"
    reasons = list(ev.glob("retired-*.reason.json"))
    assert len(reasons) == 1
    meta = json.loads(reasons[0].read_text(encoding="utf-8"))
    assert meta["reason"] == "operator adoption: " + reason
    assert meta["sha256"] == digest and meta["tree_head"] == head_of_repo()
    assert meta["mode"] == "PaperSoak" and meta["entries"] == 3
    runs = read_run_manifest(data)["runs"]
    assert [r["kind"] for r in runs] == ["start", "restart"], runs
    assert runs[0]["started_utc"] == "2026-12-01T11:44:00.0000000Z"
    assert "deploy_completed_utc=" in out


def test_t245_adopt_refuses_a_registered_pid_that_is_still_alive(tmp_path, process_table):
    """【父提交上红】登记里任一 pid 仍活着（别的登记项都是死的）：收编拒绝——不归档、
    零角色、现场原样，输出点名那个 PID 和角色。

    T245 8.1：输入表只给被测脚本看本用例可证明归属的进程——睡觉进程是测试自己起的，经
    Popen 对象登记进 roots（PID + 句柄读出的创建时刻）；它不在真实清理名单里（没经被测脚本
    登记），收尾由这条用例自己结束。核对是只读的：被测脚本没有结束它。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    live = data / "live"
    (live / "paper").mkdir(parents=True, exist_ok=True)
    entries = legacy_paper_entries(data, cfg_dir)
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    process_table.own(sleeper)                # 输入表：被测脚本看得到这一行真实的命令行和创建时刻
    try:
        entries[1]["pid"] = sleeper.pid          # risk 的登记 pid 还活着
        write_instances(data, entries)
        before = (live / "instances.json").read_bytes()
        with fake_roles(tmp_path, data) as roles:
            proc = launch(tmp_path, roles, "-AdoptDeadRegistry", "should refuse a live pid",
                          cfg_dir=cfg_dir)
            out = out_text(proc)
            assert sleeper.poll() is None, "收编核对结束了登记里活着的进程"
        said = assert_refused_in_place(data, tmp_path / "demo", instances=before,
                                       manifest=None, out=out)
        assert proc.returncode != 0, "登记里有活着的 pid，收编却成功了\n" + out
        assert "还在进程表里" in said and f"PID {sleeper.pid}" in said, out
    finally:
        with contextlib.suppress(OSError):
            sleeper.kill()
        with contextlib.suppress(Exception):
            sleeper.wait(timeout=15)


def test_t245_adopt_refuses_a_live_process_matching_the_data_dir_and_role_script(tmp_path, process_table):
    """【父提交上红】登记的 pid 都已不在，但进程表里有命令行同时含登记的 data_dir 与
    该角色脚本（live_runner.py）的存活进程——登记 pid 被复用、或 launcher 死后 worker
    幸存的情形：整棵树没有确证不在，收编拒绝——不归档、零角色、现场原样。

    T245 8.1：诱饵是测试自己起的，经 Popen 对象登记进输入表的 roots。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    live = data / "live"
    (live / "paper").mkdir(parents=True, exist_ok=True)
    write_instances(data, legacy_paper_entries(data, cfg_dir))
    before = (live / "instances.json").read_bytes()
    decoy = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(600)", str(data), "live_runner.py"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    process_table.own(decoy)
    try:
        with fake_roles(tmp_path, data) as roles:
            proc = launch(tmp_path, roles, "-AdoptDeadRegistry", "should refuse a survivor",
                          cfg_dir=cfg_dir)
            out = out_text(proc)
        said = assert_refused_in_place(data, tmp_path / "demo", instances=before,
                                       manifest=None, out=out)
        assert proc.returncode != 0, "有命令行匹配 data_dir+角色脚本的活进程，收编却成功了\n" + out
        assert "没有确证不在" in said and "live_runner.py" in said, out
    finally:
        with contextlib.suppress(OSError):
            decoy.kill()
        with contextlib.suppress(Exception):
            decoy.wait(timeout=15)


@pytest.mark.parametrize("field", ["data_dir", "deployment_dir", "mode"])
def test_t245_adopt_refuses_a_foreign_registry(tmp_path, field):
    """【父提交上红】登记的 data_dir / deployment_dir / mode 与本次调用不一致（外来登记）：
    收编拒绝——不归档、零角色、现场原样；mode 不一致由既有的 mode conflict 一节先拒。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    live = data / "live"
    (live / "paper").mkdir(parents=True, exist_ok=True)
    entries = legacy_paper_entries(data, cfg_dir)
    foreign = {"data_dir": str(tmp_path / "elsewhere"),
               "deployment_dir": str(tmp_path / "other-deploy"),
               "mode": "Demo"}[field]
    for e in entries:
        e[field] = foreign
    write_instances(data, entries)
    before = (live / "instances.json").read_bytes()
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, "-AdoptDeadRegistry", "should refuse a foreign registry",
                      cfg_dir=cfg_dir)
        out = out_text(proc)
    said = assert_refused_in_place(data, tmp_path / "demo", instances=before,
                                   manifest=None, out=out)
    assert proc.returncode != 0, f"外来登记（{field} 不一致）却被收编了\n" + out
    if field == "mode":
        assert "mode conflict" in said, out
    else:
        assert f"{field} 不一致" in said and "外来登记" in said, out


def test_t245_adopt_refuses_a_corrupt_registry(tmp_path):
    """【父提交上红】instances.json 损坏：收编不能绕过既有的 fail-closed 拒绝——不归档、
    零角色、文件原样。（不起假角色：拒绝发生在任何进程之前，夹具收尾也不必读这份损坏的
    登记。）"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    live = data / "live"
    live.mkdir(parents=True)
    (live / "instances.json").write_text("{ not json !!", encoding="utf-8")
    before = (live / "instances.json").read_bytes()
    proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   *precheck_artifact_args(tmp_path),
                   "-AdoptDeadRegistry", "must not adopt a corrupt registry")
    out = out_text(proc)
    said = assert_refused_in_place(data, tmp_path / "demo", instances=before,
                                   manifest=None, out=out)
    assert proc.returncode != 0
    assert "instances.json invalid" in said, out


def test_t245_adopt_refuses_when_the_archive_target_already_exists(tmp_path):
    """【父提交上红】归档目标已存在（钉住 Get-Date 得到确定的 retired-<utc> 文件名，预先
    放一份旧归档）：绝不覆盖归档——拒绝收编，旧归档原样、登记原样、零角色。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    instances_before, manifest_before = incident_live_dir(data, cfg_dir)
    stamp = "20261201-203000-000"
    ev = data / "live" / "evidence" / "instances"
    ev.mkdir(parents=True)
    (ev / f"retired-{stamp}.json").write_bytes(b"an older archive")
    prelude = fixed_clock_prelude(tmp_path / "pin-clock.ps1", T245_PINNED_NOW)
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, "-AdoptDeadRegistry", "incident recovery",
                      cfg_dir=cfg_dir, prelude=prelude)
        out = out_text(proc)
    said = flat(out)
    assert proc.returncode != 0, "归档目标已存在，收编却成功了\n" + out
    assert "归档目标已存在" in said and f"retired-{stamp}.json" in said, out
    assert (data / "live" / "instances.json").read_bytes() == instances_before, "登记被改动了\n" + out
    assert (data / "live" / "run-manifest.json").read_bytes() == manifest_before, "运行窗被改动了\n" + out
    assert (ev / f"retired-{stamp}.json").read_bytes() == b"an older archive", "旧归档被覆盖了\n" + out
    assert not list(ev.glob("retired-*.sha256")), "半截归档（sha256 边车）被写出来了"
    assert not list(ev.glob("retired-*.reason.json")), "半截归档（原因件）被写出来了"
    assert not list((tmp_path / "demo").glob("*.log")), "起了角色（日志目录里有日志）\n" + out
    assert not (tmp_path / "demo" / "pids.txt").exists(), "起了角色（pids.txt 有记录）\n" + out


def test_t245_without_the_switch_a_dead_legacy_registry_is_still_refused(tmp_path):
    """【父提交上红】不显式要求恢复时（没有 -AdoptDeadRegistry）：旧登记仍在 → 仍按现状
    拒绝（默认 fail-closed，不自动收编）——同一行拒因（事故预检捕获的那一行）、登记原样、
    零角色。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    instances_before, manifest_before = incident_live_dir(data, cfg_dir)
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, cfg_dir=cfg_dir)
        out = out_text(proc)
    said = assert_refused_in_place(data, tmp_path / "demo", instances=instances_before,
                                   manifest=manifest_before, out=out)
    assert proc.returncode != 0, "不带开关，旧登记却被收编了\n" + out
    assert ("verified-tree-required: legacy entries cannot authorize stop/replacement; "
            "retain registry and migrate verified identity") in said, out


def test_t245_a_verified_identity_generation_recovers_without_the_switch(tmp_path):
    """【父提交上红】今后的运行：PaperSoak 新登记带验证身份后，角色死亡再次启动时，
    走验证身份的恢复路径（核身份一致 + 整棵树确证不在 → 归档 → 全新启动），不需要
    显式收编旧登记的开关；运行窗 kinds 是 [start, restart]。"""
    data = _data_dir(tmp_path)
    cfg_dir = two_magics(tmp_path)          # 只建一次：两次启动共用（launch 缺省会再建）
    with fake_roles(tmp_path, data) as roles:
        first = launch(tmp_path, roles, cfg_dir=cfg_dir)
        assert first.returncode == 0, "空目录的全新启动就失败了\n" + _diag(first)
        first_registry = (data / "live" / "instances.json").read_bytes()
        first_pids = {e["pid"] for e in read_instances(data)["instances"]}
        assert all("verified_identity" in e for e in read_instances(data)["instances"])
        _stop_registered_trees(data)
        second = launch(tmp_path, roles, cfg_dir=cfg_dir)
        out = out_text(second)
        entries = read_instances(data)["instances"]
    assert second.returncode == 0, "验证身份一致的恢复启动被拦住了\n" + _diag(second)
    assert "恢复启动（T245）" in flat(out), out
    ev = data / "live" / "evidence" / "instances"
    retired = [q for q in ev.glob("retired-*.json") if not q.name.endswith(".reason.json")]
    assert len(retired) == 1 and retired[0].read_bytes() == first_registry
    meta = json.loads(list(ev.glob("retired-*.reason.json"))[0].read_text(encoding="utf-8"))
    assert "verified-identity recovery" in meta["reason"]
    for e in entries:
        assert e["pid"] not in first_pids, entries
        assert e["verified_identity"]["tree_head"] == head_of_repo(), entries
    assert [r["kind"] for r in read_run_manifest(data)["runs"]] == ["start", "restart"]


@pytest.mark.parametrize("variant", ["tree-alive", "stale-head"])
def test_t245_verified_identity_refuses_then_the_switch_migrates(tmp_path, variant):
    """【父提交上红】验证身份一代的边界：树还活着（哪怕身份一致）→ 拒绝，登记与运行窗
    原样；身份对不上（换候选，tree_head 变了）→ 拒绝，不自动收编；显式 -AdoptDeadRegistry
    显式收编迁移 → 归档 + 全新启动 + 新身份。"""
    data = _data_dir(tmp_path)
    cfg_dir = two_magics(tmp_path)          # 只建一次：多次启动共用（launch 缺省会再建）
    with fake_roles(tmp_path, data) as roles:
        first = launch(tmp_path, roles, cfg_dir=cfg_dir)
        assert first.returncode == 0, _diag(first)
        first_manifest = read_run_manifest(data)
        if variant == "tree-alive":
            before = (data / "live" / "instances.json").read_bytes()
            second = launch(tmp_path, roles, "-ReadinessTimeoutSec", "6", cfg_dir=cfg_dir)
            out = out_text(second)
        else:
            _stop_registered_trees(data)
            doc = read_instances(data)
            for e in doc["instances"]:
                e["verified_identity"]["tree_head"] = "0" * 40
            (data / "live" / "instances.json").write_text(json.dumps(doc), encoding="utf-8")
            before = (data / "live" / "instances.json").read_bytes()
            second = launch(tmp_path, roles, "-ReadinessTimeoutSec", "6", cfg_dir=cfg_dir)
            out = out_text(second)
        assert second.returncode != 0, f"{variant}：没有拒绝\n" + out
        said = flat(out)
        assert (data / "live" / "instances.json").read_bytes() == before, "登记被改动了\n" + out
        assert read_run_manifest(data) == first_manifest, "运行窗被改动了\n" + out
        assert not (data / "live" / "evidence" / "instances").exists(), "发生了归档\n" + out
        if variant == "tree-alive":
            assert "还在进程表里" in said, out
        else:
            assert "tree_head 不一致" in said and "verified-identity mismatch" in said, out
        if variant == "stale-head":
            third = launch(tmp_path, roles, "-AdoptDeadRegistry",
                           "new candidate supersedes the retired generation", cfg_dir=cfg_dir)
            out3 = out_text(third)
            entries = read_instances(data)["instances"]
        else:
            third = None
    if variant == "stale-head":
        assert third is not None and third.returncode == 0, \
            "显式收编没有接住换代的登记\n" + _diag(third)
        assert "收编完成（T245）" in flat(out3), out3
        ev = data / "live" / "evidence" / "instances"
        retired = [q for q in ev.glob("retired-*.json") if not q.name.endswith(".reason.json")]
        assert len(retired) == 1 and retired[0].read_bytes() == before, "归档不是收编前的那份登记"
        for e in entries:
            assert e["verified_identity"]["tree_head"] == head_of_repo(), entries


def test_t245_precheck_with_the_switch_reports_without_archiving(tmp_path):
    """【父提交上红】-PrecheckOnly 与开关同用是正式启动的预演：逐条核对（mode/data_dir/
    deployment_dir、整棵树确证不在）照做并报告将归档什么，但不归档、不启动，退出码 0。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    instances_before, _m = incident_live_dir(data, cfg_dir)
    proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   *precheck_artifact_args(tmp_path),
                   "-AdoptDeadRegistry", "precheck of the supported recovery", "-PrecheckOnly")
    out = out_text(proc)
    assert proc.returncode == 0, _diag(proc)
    said = flat(out)
    assert "收编预检（T245）" in said and "没有归档" in said, out
    assert "检查完成" in said, out
    assert "旧登记已归档" not in said, "预演里打印了只在正式启动为真的那一句\n" + out
    assert (data / "live" / "instances.json").read_bytes() == instances_before
    assert not (data / "live" / "evidence" / "instances").exists()
    assert not (tmp_path / "demo" / "pids.txt").exists()


def test_t245_adopt_refuses_an_orphaned_pause_file_and_says_the_disposal_rule(tmp_path):
    """【父提交上红】收编与残留控制文件（T225 归类的核对照旧生效）：事故现场还有
    pause-<magic>.json（运行期状态文件，角色死后再也没有人更新，但在 T225 的清单里是
    残留控制文件）→ 收编拒绝：一条都没归档、零角色、文件原样——脚本不代删，输出给出
    明确的处置规则（按维护流程显式归档或移除并记录）。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    instances_before, manifest_before = incident_live_dir(data, cfg_dir)
    pause = data / "live" / f"pause-{MAGIC}.json"
    pause_body = json.dumps({"paused": True, "reason": "left over"})
    pause.write_text(pause_body, encoding="utf-8")
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, "-AdoptDeadRegistry", "incident recovery",
                      cfg_dir=cfg_dir)
        out = out_text(proc)
    said = assert_refused_in_place(data, tmp_path / "demo", instances=instances_before,
                                   manifest=manifest_before, out=out)
    assert proc.returncode != 0, "有孤儿的 pause 文件，收编却成功了\n" + out
    assert (f"残留控制文件（收编恢复按 T225 全新启动口径核对）：pause-{MAGIC}.json" in said), out
    assert "不代删" in said, out
    assert pause.read_text(encoding="utf-8") == pause_body


def test_t245_adopt_switch_validation(tmp_path):
    """【父提交上红】开关的边界（先于一切副作用）：Demo 拒绝（Demo 的恢复路径是
    -DeploymentSha + supervisor 整树核验，收编对 Demo 无效——拒绝而不是忽略）；
    空原因拒绝（归档要照录原因）；与 -Stop 互斥。"""
    proc = run_ps1("-Mode", "Demo", "-AdoptDeadRegistry", "demo has its own path")
    assert proc.returncode == 1
    assert "只接受 -Mode PaperSoak" in flat(out_text(proc))
    proc = run_ps1("-Mode", "PaperSoak", "-AdoptDeadRegistry", "")
    assert proc.returncode == 1
    assert "必须带原因" in flat(out_text(proc))
    proc = run_ps1("-Stop", "-AdoptDeadRegistry", "stop never adopts")
    assert proc.returncode == 1
    assert "与 -Stop 互斥" in flat(out_text(proc))


def test_t245_static_pins_for_the_recovery_path():
    """【父提交上红】静态钉：开关校验先于一切副作用；收编核对、归档、残留核对都在登记
    解析之后、T225 判定之前、第一个角色之前（instances.lock 独占内）；归档绝不覆盖已存在
    的目标；旧登记的拒因一行保持原样（事故预检捕获的就是它）；verified_identity 只写进
    PaperSoak 的登记（Demo 的登记与路径逐字节不变）；收编恢复续窗（kind=restart）。"""
    src = SCRIPT.read_text(encoding="utf-8-sig")
    assert '[string]$AdoptDeadRegistry = ""' in src
    assert "-AdoptDeadRegistry 只接受 -Mode PaperSoak" in src
    assert "与 -Stop 互斥" in src and "必须带原因" in src
    assert ("verified-tree-required: legacy entries cannot authorize stop/replacement; "
            "retain registry and migrate verified identity") in src
    after_registry_parse = src.index("instances.json invalid: refuse startup")
    adopt = src.index("PaperSoak 的恢复路径（角色已死、原目录仍有旧登记）", after_registry_parse)
    assert adopt > after_registry_parse
    assert adopt < src.index("全新启动（T225）"), "收编路径必须排在 T225 判定之前"
    assert adopt < src.index('Start-DemoProcess "runner"'), "收编路径必须在第一个角色之前"
    assert src.index("function Invoke-RegistryRetirement") < src.index(STOP_MARKER)
    assert "归档目标已存在" in src and "不代删" in src
    assert "tree_head" in src and src.count("rev-parse HEAD") >= 2
    sd = src.index("function Start-DemoProcess")
    guard = src.index('if ($Mode -eq "PaperSoak")', sd)
    assert guard < src.index('$newEntry["verified_identity"]', sd) < src.index("Write-InstancesFile", sd)
    assert re.search(r"aliveRunners\.Count -gt 0 -or \$aliveRoles\.Count -gt 0 -or "
                     r"\$script:Adopted", src), "收编恢复必须续窗（kind=restart）"
    # T245-b 静态钉：显式收编在锁内要求有效、非空的原登记（缺失/空表拒绝），排在第一个角色之前；
    # 缺席核验查全部三个角色种类、解析 argv（CommandLineToArgvW）、按 --data-dir 的最终路径判幸存者
    after_registry_parse = src.index("instances.json invalid: refuse startup")
    adopt_required = src.index("收编要求有")
    assert after_registry_parse < adopt_required < src.index('Start-DemoProcess "runner"'), \
        "显式收编的登记存在性核对必须在锁内、T225 判定之前"
    assert '@("runner", "risk", "reconcile")' in src, "缺席核验必须查全部三个角色种类"
    assert "GetFinalPathNameByHandleW" in src and "--data-dir" in src, \
        "幸存者判定必须解析 argv 并核 --data-dir 的最终路径"


# ------------------------------------------------ T245-b：重新定版前的三处补修
# （裁决 docs/reviews/2026-12-01-t245-design-codex-ruling.md 第 4 节；父版＝T245-a 之后
#   的当前实现，阻断条目按裁决第 4 节编号）
# 阻断一：显式收编没有收到登记也能走首次启动——带了 -AdoptDeadRegistry 而登记缺失或为空时，
#   其余预检通过就全新启动、无旧登记归档。→ 显式收编必须在锁内读到有效、非空的原登记；
#   缺失、空表均退出非零、零角色、零新增运行记录；普通首次启动（不带开关）仍走原入口。
# 阻断二：免开关恢复漏用逐条核对结果——目录/角色/runner magic 的核对结果（adoptIssues）只在
#   显式分支被看到，免开关分支只看旧格式、嵌套身份和缺席结果；显式分支又忽略全部嵌套身份
#   冲突。→ 两条路径共用目录、角色、magic 核对；已有嵌套身份时，显式换代可以授权旧
#   tree_head，目录或模式自相矛盾仍须拒绝。
# 阻断三："整树缺席"的证据有漏口——只扫登记里出现的角色种类、跳过空命令行、按登记字段的
#   原拼写做子串匹配。→ 检查全部角色种类（runner/risk/reconcile 都查），候选按 argv 里的
#   角色脚本名认、幸存者按可核的 --data-dir（最终路径：展开 8.3 短名/盘符别名/剥 \\?\）判；
#   命令行不可读的相关进程（登记 pid 的子进程，创建时刻口径同 supervisor 的
#   _require_launcher_gone）身份不可判即拒绝；合法系统 conhost 叶子照旧豁免。


def verified_paper_entries(data: Path, cfg: Path, *, kinds=("runner", "risk", "reconcile"),
                           head=None, nested=None, top=None, runner_magic=MAGIC) -> list[dict]:
    """本代验证身份登记（Start-DemoProcess 写出的形状）：嵌套身份默认与本次一致。
    top/nested 是逐条合并的覆盖字典；runner_magic 只改 runner 的顶层 magic。"""
    head = head or head_of_repo()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    scripts = {"runner": "live_runner.py", "risk": "risk_process.py",
               "reconcile": "live_reconcile.py"}
    entries = []
    for kind in kinds:
        entry = {"pid": _dead_pid(), "kind": kind,
                 "magic": runner_magic if kind == "runner" else None,
                 "mode": "PaperSoak", "started_utc": now, "log": "C:\\synthetic.log",
                 "account_hint": "paper", "data_dir": str(data),
                 "deployment_dir": str(REPO_ROOT), "deployment_sha": "",
                 "gateway_config": str(data.parent / "gateway.json"),
                 "argv": [sys.executable, "-u", str(REPO_ROOT / "scripts" / scripts[kind]),
                          "--data-dir", str(data), "--loop"],
                 "verified_identity": {"tree_head": head, "deployment_dir": str(REPO_ROOT),
                                       "data_dir": str(data), "mode": "PaperSoak"}}
        if top:
            entry.update(top)
        if nested:
            entry["verified_identity"].update(nested)
        entries.append(entry)
    return entries


def script_decoy(script: str, *args: str):
    """命令行带角色脚本与给定参数的睡觉进程（-c 宿主，不执行任何角色代码）。"""
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", *args, script],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def kill_decoy(proc) -> None:
    with contextlib.suppress(OSError):
        proc.kill()
    with contextlib.suppress(Exception):
        proc.wait(timeout=15)


def short_path_alias(p: Path) -> str | None:
    """同一目录的另一种拼写：优先 8.3 短名（FSO ShortPath），卷上没有短名再试 subst 盘符
    别名；都造不出来返回 None（调用方跳过并说明）。"""
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(New-Object -ComObject Scripting.FileSystemObject).GetFolder('" + str(p) + "').ShortPath"],
        capture_output=True, text=True, timeout=60)
    candidate = (out.stdout or "").strip()
    if out.returncode == 0 and candidate and candidate.lower() != str(p).lower():
        return candidate
    for letter in ("Q:", "X:", "Y:", "Z:"):
        made = subprocess.run(["subst", letter, str(p)], capture_output=True, timeout=30)
        if made.returncode == 0:
            return letter + "\\"
    return None


def release_alias(alias: str) -> None:
    if re.fullmatch(r"[A-Za-z]:\\", alias):
        subprocess.run(["subst", alias[:2], "/D"], capture_output=True, timeout=30)


@pytest.mark.parametrize("registry_shape", ["missing", "empty"])
def test_t245b_adopt_requires_a_valid_nonempty_registry(tmp_path, registry_shape):
    """【父版上红】显式收编必须在锁内读到有效、非空的原登记：登记缺失或为空表时带了
    -AdoptDeadRegistry 就拒绝——退出非零、零角色、零新增运行记录（父版上其余预检通过就
    全新启动、无旧登记归档）。对照：不带开关的首次启动仍走原入口、照常成功。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    empty_bytes = json.dumps({"schema_version": 1, "instances": []}, ensure_ascii=True).encode()
    if registry_shape == "empty":
        write_instances(data, [])
    proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   *precheck_artifact_args(tmp_path),
                   "-AdoptDeadRegistry", "must require an existing registry")
    out = out_text(proc)
    said = flat(out)
    assert proc.returncode != 0, f"登记{registry_shape}，显式收编却放行了\n" + _diag(proc)
    assert "收编要求有" in said and "不成立" in said, out
    if registry_shape == "empty":
        assert (data / "live" / "instances.json").read_bytes() == empty_bytes, "登记被改动了\n" + out
    else:
        assert not (data / "live" / "instances.json").exists(), "登记被造出来了\n" + out
    assert not (data / "live" / "run-manifest.json").exists(), "运行窗被写了\n" + out
    assert not (data / "live" / "evidence" / "instances").exists(), "发生了归档\n" + out
    assert not list((tmp_path / "demo").glob("*.log")), "起了角色\n" + out
    assert not (tmp_path / "demo" / "pids.txt").exists(), "起了角色\n" + out
    # 对照：同一目录、不带开关的首次启动仍走原入口
    with fake_roles(tmp_path, data) as roles:
        control = launch(tmp_path, roles, cfg_dir=cfg_dir)
    assert control.returncode == 0, "不带开关的首次启动被拦住了\n" + _diag(control)
    assert [r["kind"] for r in read_run_manifest(data)["runs"]] == ["start"]


def test_t245b_adopt_requires_a_valid_registry_in_precheck_too(tmp_path):
    """【父版上红】-PrecheckOnly 与开关同用是正式启动的预演：登记缺失同样拒绝（父版上
    预检以"检查完成"通过）。"""
    cfg_dir = strategy_dir(tmp_path)
    proc = run_ps1("-Mode", "PaperSoak", "-ConfigDir", str(cfg_dir),
                   "-LogDir", str(tmp_path / "demo"), "-PythonExe", sys.executable,
                   *precheck_artifact_args(tmp_path),
                   "-AdoptDeadRegistry", "precheck must require a registry", "-PrecheckOnly")
    out = out_text(proc)
    said = flat(out)
    assert proc.returncode != 0, "登记缺失，收编预检却通过了\n" + _diag(proc)
    assert "收编要求有" in said and "检查完成" not in said, out


@pytest.mark.parametrize("conflict", ["top-data-dir", "runner-magic"])
def test_t245b_auto_recovery_shares_the_top_level_checks(tmp_path, conflict):
    """【父版上红】免开关恢复与显式收编共用目录、角色、magic 核对：嵌套验证身份仍一致时，
    顶层 data_dir 与本次冲突、或 runner 的 magic 不在本次配置里，都不得放行（父版上免开关
    分支不看目录/角色/magic 的核对结果，照常归档并全新启动）。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    if conflict == "top-data-dir":
        entries = verified_paper_entries(data, cfg_dir,
                                         top={"data_dir": str(tmp_path / "elsewhere")})
        marker = "data_dir 不一致"
    else:
        entries = verified_paper_entries(data, cfg_dir, runner_magic=OTHER_MAGIC)
        marker = "不在本次配置"
    write_instances(data, entries)
    before = (data / "live" / "instances.json").read_bytes()
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, cfg_dir=cfg_dir)
        out = out_text(proc)
    assert proc.returncode != 0, f"{conflict}：免开关恢复放行了顶层冲突\n" + _diag(proc)
    said = flat(out)
    assert marker in said, out
    assert (data / "live" / "instances.json").read_bytes() == before, "登记被改动了\n" + out
    assert not (data / "live" / "evidence" / "instances").exists(), "发生了归档\n" + out
    assert not (data / "live" / "run-manifest.json").exists(), "运行窗被写了\n" + out
    assert not (tmp_path / "demo" / "pids.txt").exists(), "起了角色\n" + out


def test_t245b_explicit_adopt_refuses_a_nested_directory_contradiction(tmp_path):
    """【父版上红】显式换代可以授权旧 tree_head，但目录或模式自相矛盾仍须拒绝：登记的
    嵌套 verified_identity 把 data_dir 写成别的目录（顶层与本次一致、tree_head 是旧值——
    正是显式授权想放行的形状），收编必须拒绝（父版上显式分支忽略嵌套身份冲突，照常
    归档并全新启动）。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    entries = verified_paper_entries(data, cfg_dir, head="0" * 40,
                                     nested={"data_dir": str(tmp_path / "elsewhere")})
    write_instances(data, entries)
    before = (data / "live" / "instances.json").read_bytes()
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, "-AdoptDeadRegistry",
                      "old generation, but nested identity contradicts the invocation",
                      cfg_dir=cfg_dir)
        out = out_text(proc)
    assert proc.returncode != 0, "嵌套身份自相矛盾，显式收编却放行了\n" + _diag(proc)
    said = flat(out)
    assert "自相矛盾" in said and "data_dir 不一致" in said, out
    assert (data / "live" / "instances.json").read_bytes() == before, "登记被改动了\n" + out
    assert not (data / "live" / "evidence" / "instances").exists(), "发生了归档\n" + out
    assert not (tmp_path / "demo" / "pids.txt").exists(), "起了角色\n" + out


def test_t245b_tree_absence_checks_every_role_kind(tmp_path, process_table):
    """【父版上红】缺席核验查全部三个角色种类，不限于登记里出现的：登记只写了 runner，
    同目录却有 risk 的幸存进程（命令行带 risk_process.py、--data-dir 与本次一致）——收编
    必须拒绝（父版上只扫登记里出现的种类，risk 幸存被漏过、照常归档并全新启动）。

    T245 8.1：诱饵经 Popen 对象登记进输入表的 roots——被测脚本看得到它真实的命令行。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    write_instances(data, verified_paper_entries(data, cfg_dir, kinds=("runner",)))
    before = (data / "live" / "instances.json").read_bytes()
    decoy = script_decoy("risk_process.py", "--data-dir", str(data), "--loop")
    process_table.own(decoy)
    try:
        with fake_roles(tmp_path, data) as roles:
            proc = launch(tmp_path, roles, "-AdoptDeadRegistry",
                          "partial registry must still see a risk survivor", cfg_dir=cfg_dir)
            out = out_text(proc)
    finally:
        kill_decoy(decoy)
    assert proc.returncode != 0, "同目录有 risk 幸存进程，收编却放行了\n" + _diag(proc)
    said = flat(out)
    assert "risk_process.py" in said and "没有确证不在" in said, out
    assert f"PID {decoy.pid}" in said, out            # 点名的就是输入表里这一行
    assert (data / "live" / "instances.json").read_bytes() == before, "登记被改动了\n" + out
    assert not (data / "live" / "evidence" / "instances").exists(), "发生了归档\n" + out
    assert not (tmp_path / "demo" / "pids.txt").exists(), "起了角色\n" + out


def test_t245b_tree_absence_refuses_an_unreadable_related_process(tmp_path, process_table):
    """【父版上红】命令行不可读的相关进程不得跳过：登记的 runner 是已退出的父进程，它
    起的常驻子进程还在（父 PID 指向登记 pid、创建时刻晚于登记启动——口径同 supervisor 的
    _require_launcher_gone），被测脚本读不到这个子进程的命令行——子进程身份不可判，收编必须
    拒绝（父版上空命令行被静默跳过、照常放行）。

    T245 8.1：进程表经 prelude 接管——子进程是测试自己的子进程交回 PID 的那个孤儿，own_pid
    打开它的句柄、读创建时刻、登记进输入表的 roots（"相关子进程"的原语义：父 PID、创建时刻都是
    真实行原样），再对它的命令行置盲（"命令行不可读"的原语义）。句柄一直握着：收尾经它核对后
    结束——它在真实清理名单里。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    child_pid_file = tmp_path / "childpid.txt"
    self_pid_file = tmp_path / "selfpid.txt"
    # sys.executable（.venv\Scripts\python.exe）是 venv shim：Popen 出来的孙进程的父 PID
    # 是 shim 拉起的真实解释器（os.getpid()），不是 P 本身——登记它（C 的直接父进程）
    parent = subprocess.Popen(
        [sys.executable, "-c",
         "import subprocess, sys, time, os\n"
         "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
         "open(r'" + str(child_pid_file) + "', 'w').write(str(p.pid))\n"
         "open(r'" + str(self_pid_file) + "', 'w').write(str(os.getpid()))\n"
         "time.sleep(1.5)\n"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    child = None
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if child_pid_file.exists() and self_pid_file.exists():
                ctext = child_pid_file.read_text(encoding="utf-8").strip()
                stext = self_pid_file.read_text(encoding="utf-8").strip()
                if ctext.isdigit() and stext.isdigit() and _process_alive(int(ctext)):
                    child = int(ctext)
                    real_parent = int(stext)
                    break
            time.sleep(0.2)
        assert child is not None, "常驻子进程没有起来"
        # 登记的启动时刻取真实父进程的 StartTime（同 Start-DemoProcess 的口径）：子进程在
        # 父进程启动之后立刻创建，相对这个时刻才算相关（早于它 1 秒以上的是陈旧链接）
        started = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-Process -Id " + str(real_parent) +
             ").StartTime.ToUniversalTime().ToString('o')"],
            capture_output=True, text=True, timeout=30).stdout.strip()
        assert started, "真实父进程的 StartTime 读不出来"
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and _process_alive(parent.pid):
            time.sleep(0.2)
        assert not _process_alive(parent.pid), "登记的父进程没有按时退出"
        entries = verified_paper_entries(data, cfg_dir, kinds=("runner",))
        for e in entries:
            if e["kind"] == "runner":
                e["pid"] = real_parent
                e["started_utc"] = started
        write_instances(data, entries)
        before = (data / "live" / "instances.json").read_bytes()
        process_table.own_pid(child)                       # 输入表：子进程的真实行
        process_table.unreadable_command_line(child)       # ……但命令行读不出来
        with fake_roles(tmp_path, data) as roles:
            proc = launch(tmp_path, roles, "-AdoptDeadRegistry",
                          "unreadable related child must refuse", cfg_dir=cfg_dir)
            out = out_text(proc)
    finally:
        # 真实清理名单里的孤儿：句柄是 own_pid 打开并握着的，经它核对后结束
        if child is not None and child in process_table.held:
            process_table.end([child])
        kill_decoy(parent)
    assert proc.returncode != 0, "命令行不可读的相关子进程被跳过，收编却放行了\n" + _diag(proc)
    said = flat(out)
    assert "读不出来" in said and "不可判" in said, out
    assert str(child) in said, out
    assert (data / "live" / "instances.json").read_bytes() == before, "登记被改动了\n" + out
    assert not (data / "live" / "evidence" / "instances").exists(), "发生了归档\n" + out


def test_t245b_tree_absence_survivor_through_an_equivalent_path_spelling(tmp_path, process_table):
    """【父版上红】幸存 worker 用另一种路径拼写（8.3 短名或盘符别名）指向同一数据目录时，
    按登记字段原拼写的子串匹配会漏——缺席核验必须解析 argv、把 --data-dir 规范成最终路径
    再比（两者是同一目录即幸存）。造不出等价拼写的卷上跳过并说明。

    T245 8.1：诱饵经 Popen 对象登记进输入表的 roots。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    write_instances(data, verified_paper_entries(data, cfg_dir, kinds=("runner",)))
    before = (data / "live" / "instances.json").read_bytes()
    alias = short_path_alias(data)
    if alias is None:
        pytest.skip("本卷没有 8.3 短名且 subst 不可用：等价路径拼写的反例造不出来")
    decoy = script_decoy("live_runner.py", "--data-dir", alias, "--loop")
    process_table.own(decoy)
    try:
        with fake_roles(tmp_path, data) as roles:
            proc = launch(tmp_path, roles, "-AdoptDeadRegistry",
                          "equivalent path spelling must not hide a survivor", cfg_dir=cfg_dir)
            out = out_text(proc)
    finally:
        kill_decoy(decoy)
        release_alias(alias)
    assert proc.returncode != 0, "等价路径拼写把幸存者藏住了，收编却放行了\n" + _diag(proc)
    said = flat(out)
    assert "live_runner.py" in said and "--data-dir" in said and "没有确证不在" in said, out
    assert (data / "live" / "instances.json").read_bytes() == before, "登记被改动了\n" + out
    assert not (data / "live" / "evidence" / "instances").exists(), "发生了归档\n" + out
    assert not (tmp_path / "demo" / "pids.txt").exists(), "起了角色\n" + out


# ------------------------------------------------ T245 8.1：用例级的两条核对
# （输入表里显式的一条异目录角色；输入表与真实清理名单的区分）


def test_t245_an_explicit_foreign_directory_role_refuses_both_recovery_entries(tmp_path, process_table):
    """【钉住原候选的行为；8.3 的新版本改这里的预期，保留本条的拒绝证据】输入表里显式加一行
    "明确的异目录角色"——命令行带 live_runner.py、--data-dir 指向另一个真实存在的数据目录
    （不在本次数据目录之下）。原候选（c6ce181 的缺席核验，现行 scripts/demo_run.ps1 同此）此时
    确实拒绝，两条恢复入口都一样：显式收编（旧登记 + -AdoptDeadRegistry）和 verified_identity
    的免开关恢复——一条都没归档、零角色、登记与运行窗字节不变，拒因点名输入表里这一行的 PID 和
    角色脚本。合成 PID 没有进程，从头到尾不在真实清理名单里。

    这一行是合成的：本条不起任何进程，结果与宿主上跑着什么无关（宿主噪声的对照是独立宿主上的
    两组全文件读数）。"""
    data = _data_dir(tmp_path)
    cfg_dir = strategy_dir(tmp_path)
    elsewhere = tmp_path / "elsewhere" / "data-paper"       # 明确的异目录：真实存在，不在本次数据目录之下
    elsewhere.mkdir(parents=True)
    image = "C:\\elsewhere\\venv\\Scripts\\python.exe"       # 合成占位（同夹具里 C:\\synthetic.log 的口径）
    pid = process_table.add_synthetic(
        cmd=f'"{image}" -u "C:\\elsewhere\\repo\\scripts\\live_runner.py" --data-dir "{elsewhere}" '
            "--loop --paper",
        exe=image, parent=_synthetic_pid(1_000))
    # 入口一：显式收编（事故现场形状的旧登记）
    instances_before, manifest_before = incident_live_dir(data, cfg_dir)
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, "-AdoptDeadRegistry",
                      "an explicit foreign-directory role is in the table", cfg_dir=cfg_dir)
        out = out_text(proc)
    said = assert_refused_in_place(data, tmp_path / "demo", instances=instances_before,
                                   manifest=manifest_before, out=out)
    assert proc.returncode != 0, "输入表里有一条异目录角色，原候选却收编了\n" + out
    assert f"候选进程（PID {pid}）命令行带角色脚本 live_runner.py 但 --data-dir 核不出来" in said, out
    assert "没有确证不在" in said and "收编被拒绝" in said, out
    # 入口二：verified_identity 的免开关恢复（本代登记，身份与本次一致）
    write_instances(data, verified_paper_entries(data, cfg_dir))
    before = (data / "live" / "instances.json").read_bytes()
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles, cfg_dir=cfg_dir)
        out = out_text(proc)
    said = assert_refused_in_place(data, tmp_path / "demo", instances=before,
                                   manifest=manifest_before, out=out)
    assert proc.returncode != 0, "输入表里有一条异目录角色，原候选却自动恢复了\n" + out
    assert f"候选进程（PID {pid}）命令行带角色脚本 live_runner.py" in said, out
    assert "verified-identity mismatch" in said, out
    # 合成行只在输入表里：没有进程，进不了真实清理名单
    assert pid in process_table.synthetic_pids and pid not in process_table.held, process_table.held
    assert process_table.cleanup_list(data) == []


def test_t245_the_real_cleanup_list_holds_only_launchers_the_fixture_can_vouch_for(tmp_path, process_table):
    """输入表与真实清理名单是两本账。一次真实启动（四个假角色）之后：真实清理名单恰好是这次
    启动登记的启动器——它们同时是输入表的根（下次启动时被测脚本还看得到它们）；往登记里混进
    一条合成 PID 的条目，名单不变；测试自己手写进登记的活进程（诱饵）也不进名单——它由持有
    Popen 对象的这条用例自己结束。夹具退出时结束的正是名单上这四个。"""
    data = _data_dir(tmp_path)
    synthetic = process_table.add_synthetic(cmd=None)
    with fake_roles(tmp_path, data) as roles:
        proc = launch(tmp_path, roles)
        assert proc.returncode == 0, _diag(proc)
        entries = read_instances(data)["instances"]
        launchers = sorted(e["pid"] for e in entries)
        assert len(launchers) == 4, entries
        assert process_table.cleanup_list(data) == launchers, "名单不是这次启动登记的启动器"
        assert launchers == sorted(pid for pid in process_table.roots if pid in process_table.held)
        assert synthetic not in process_table.cleanup_list(data)
        write_instances(data, entries + [dict(entries[0], pid=synthetic)])
        assert process_table.cleanup_list(data) == launchers, "登记里的合成 PID 进了真实清理名单"
        decoy = script_decoy("risk_process.py", "--data-dir", str(data), "--loop")
        try:
            write_instances(data, entries + [dict(entries[0], pid=decoy.pid)])
            assert process_table.cleanup_list(data) == launchers, "手写进登记的诱饵进了真实清理名单"
        finally:
            kill_decoy(decoy)
    assert not any(_process_alive(pid) for pid in launchers), "夹具退出了，名单上的启动器还在"
