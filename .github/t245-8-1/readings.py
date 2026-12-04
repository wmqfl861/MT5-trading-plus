"""T245 8.1 的读数驱动：只给 CI 变体用（旁支 t245-8-1-ci 上的 .github/workflows/tests.yml），永不合入 main。

在一个 GitHub 托管的 windows-latest runner 上，依次取五个读数，外加 D125 点名的那一个跨文件调用方：

  (i)   i-original-noise                 原夹具（合并基上的 tests/test_demo_run_ps1.py）+ 宿主噪声
  (ii)  ii-fixed-clean                   修后全文件，无外部假角色
  (iii) iii-fixed-noise                  修后全文件 + 宿主噪声
  (iv)  iv-fixed-t245-noise              修后 -k t245 子集 + 宿主噪声
  (v)   v-fixed-inject-clean             修后：显式注入一条异目录角色的那一条用例，无噪声
        d125-test_t110_supervisor-clean  改到的 run_ps1 的跨文件调用方（D125）

宿主噪声 = 一个不属于任何用例的异目录假角色：T222 的假运行器替身（tests/fake_roles 经 PYTHONPATH
接管入口脚本），数据目录在所有用例的临时目录之外。由本驱动在 pytest 之前启动、之后结束：持有
Popen 对象；写停机文件它就退，30 秒内不退才 terminate()（自己刚启动的直接子进程）。入口脚本是
驱动写下的空壳——万一替身没有接管，空壳也只是退出，真的 live_runner.py 永远不会被执行。

每个读数打印一行 `READING <标签> rc=<退出码> summary=<pytest 汇总行>`，另附失败用例、原六例的
逐例对照（PER-CASE）和判定（READINGS-VERDICT）；日志与 junit 报告写进输出目录（工作流上传为
工件）。任一读数偏离预期，退出码 1。
运行方式：在检出好的仓库根目录里 `python .github/t245-8-1/readings.py`。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

TEST_FILE = "tests/test_demo_run_ps1.py"
CROSS_FILE = "tests/test_t110_supervisor.py"     # run_ps1 的唯一跨文件调用方（D125）
INJECT = "test_t245_an_explicit_foreign_directory_role_refuses_both_recovery_entries"
PREFIX = TEST_FILE[:-3].replace("/", ".") + "::"  # tests.test_demo_run_ps1::（junit 里的用例 id 前缀）
NOISE_MAGIC = 777001                             # 噪声假角色的 magic：不在任何用例的配置里
# 原六个在宿主有异目录角色时受干扰而失败的用例（docs/reviews/2026-12-03-t245-supplement-review-glm54.md 8.1）
SIX = (
    "test_t245_adopt_retires_a_dead_legacy_registry_and_starts_verified",
    "test_t245_adopt_refuses_when_the_archive_target_already_exists",
    "test_t245_a_verified_identity_generation_recovers_without_the_switch",
    "test_t245_verified_identity_refuses_then_the_switch_migrates[stale-head]",
    "test_t245_precheck_with_the_switch_reports_without_archiving",
    "test_t245_adopt_refuses_an_orphaned_pause_file_and_says_the_disposal_rule",
)
SUMMARY = re.compile(r"\d+ (?:passed|failed|error|errors|skipped|xfailed|xpassed|deselected|warnings?)"
                     r"[^\n]*? in [0-9.]+s[^\n]*")
# 原候选在缺席核验里对"命令行带角色脚本、--data-dir 核不出来"的进程给出的拒因
CANDIDATE = re.compile(r"候选进程（PID (\d+)）命令行带角色脚本 (\S+?)\s*但\s*--data-dir\s*核不出来")

_lines: list[str] = []


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def say(text: str = "") -> None:
    print(text, flush=True)
    _lines.append(text)


def flat(text: str) -> str:
    """去掉换行：被测脚本的输出按控制台宽度折行，一句话会断在几行上。"""
    return re.sub(r"[\r\n]+", "", text)


def fuse(text: str) -> str:
    """把换行连同其后的缩进一起去掉。失败文本里的被测脚本输出有两重折行：PowerShell 按控制台
    宽度折的（续行从第一列开始），和 junit 的 message 属性给续行加的两格缩进。"""
    return re.sub(r"[\r\n]+\s*", "", text)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout.strip()


def git_bytes(*args: str) -> bytes:
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


class NoiseRole:
    """宿主噪声：不属于任何用例的异目录假角色。进：启动并等到它写出第一条心跳（确认替身接管了）；
    出：写停机文件等它自己退。"""

    def __init__(self, root: Path, repo: Path) -> None:
        self.root, self.repo = root, repo
        self.data = root / "data-noise"
        self.stop = root / "stop-roles"
        self.proc = None
        self.pid = 0

    def __enter__(self) -> "NoiseRole":
        (self.data / "live").mkdir(parents=True, exist_ok=True)
        scripts = self.root / "scripts"
        scripts.mkdir(parents=True, exist_ok=True)
        entry = scripts / "live_runner.py"       # 空壳：替身先接管；万一没接管，也只是退出
        entry.write_text("import sys\nsys.exit('noise stub: nothing runs here')\n", encoding="utf-8")
        config = self.root / "noise.toml"
        config.write_text(f'symbol = "XAUUSD"\ntimeframe = "M15"\nmagic = {NOISE_MAGIC}\n',
                          encoding="utf-8")
        if self.stop.exists():
            self.stop.unlink()
        env = dict(os.environ)
        env.update(PYTHONPATH=str(self.repo / "tests" / "fake_roles"), T222_FAKE_ROLES="1",
                   T222_FAKE_STOP=str(self.stop), T222_FAKE_OWNER_PID=str(os.getpid()),
                   PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        env.pop("T224_FAKE_GATEWAY", None)
        env.pop("T224_FAKE_ACCOUNT", None)
        self.proc = subprocess.Popen(
            [sys.executable, "-u", str(entry), "--data-dir", str(self.data), "--loop",
             "--config", str(config)],
            env=env, cwd=self.repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        heartbeat = self.data / "live" / f"heartbeat-{NOISE_MAGIC}.json"
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and not heartbeat.exists():
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"the noise role exited (rc={self.proc.returncode}) before its first heartbeat")
            time.sleep(0.2)
        if not heartbeat.exists():
            raise RuntimeError("the noise role wrote no heartbeat within 60 s")
        self.pid = self.proc.pid
        say(f"NOISE started pid={self.pid} utc={utc()} heartbeat={heartbeat.name} data={self.data.name}")
        return self

    def __exit__(self, *exc) -> bool:
        self.stop.write_text("stop", encoding="utf-8")
        how = "stop file"
        try:
            self.proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.proc.terminate()                # 自己刚启动的直接子进程（Popen 对象在手）
            self.proc.wait(timeout=30)
            how = "terminate"
        say(f"NOISE ended pid={self.pid} utc={utc()} how={how} rc={self.proc.returncode}")
        return False


def read_cases(report: Path) -> dict[str, dict]:
    """junit 报告 → {用例 id: {"outcome": passed|failed|error|skipped, "detail": 失败文本}}。"""
    cases: dict[str, dict] = {}
    for item in ET.parse(report).getroot().iter("testcase"):
        key = f"{item.get('classname')}::{item.get('name')}"
        outcome, detail = "passed", ""
        for child in item:
            if child.tag in ("failure", "error"):
                outcome = "failed" if child.tag == "failure" else "error"
                detail = f"{child.get('message') or ''}\n{child.text or ''}"
            elif child.tag == "skipped":
                outcome, detail = "skipped", child.get("message") or ""
        cases[key] = {"outcome": outcome, "detail": detail}
    return cases


def run_pytest(label: str, pytest_args: list[str], out: Path, noise_pid: int) -> dict:
    log, report = out / f"{label}.log", out / f"{label}.xml"
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", MT5_STRICT_DEPS="1")
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE",
               f"--junitxml={report}", *pytest_args]
    began, clock = utc(), time.monotonic()
    say(f"READING-BEGIN {label} utc={began} noise-pid={noise_pid or 'none'} args={' '.join(pytest_args)}")
    with open(log, "wb") as handle:
        rc = subprocess.call(command, stdout=handle, stderr=subprocess.STDOUT, env=env)
    text = log.read_text(encoding="utf-8", errors="replace")
    summaries = SUMMARY.findall(text)
    cases = read_cases(report) if report.exists() else {}
    result = {"label": label, "rc": rc, "began": began, "ended": utc(),
              "seconds": round(time.monotonic() - clock, 1), "noise_pid": noise_pid,
              "summary": summaries[-1].strip() if summaries else "(no summary line)", "cases": cases}
    say(f"READING {label} rc={rc} summary={result['summary']}")
    for key, case in sorted(cases.items()):
        if case["outcome"] not in ("passed", "skipped"):
            say(f"  {case['outcome'].upper()} {key.replace('.', '/')} - {flat(case['detail'])[:300]}")
    say(f"READING-END {label} utc={result['ended']} seconds={result['seconds']}")
    return result


def candidate_refusals(detail: str) -> list[str]:
    """失败文本里被测脚本给出的"候选进程"拒因（去重、保持次序）。"""
    seen: list[str] = []
    for pid, script in CANDIDATE.findall(fuse(detail)):
        line = f"候选进程（PID {pid}）命令行带角色脚本 {script} 但 --data-dir 核不出来"
        if line not in seen:
            seen.append(line)
    return seen


def pids_named(refusal: str) -> int:
    return int(refusal.split("PID ", 1)[1].split("）", 1)[0])


def digest(cases: dict[str, dict]) -> str:
    rows = "\n".join(f"{key} {case['outcome']}" for key, case in sorted(cases.items()))
    return hashlib.sha256(rows.encode("utf-8")).hexdigest()[:16]


def broken(result: dict) -> set[str]:
    return {key for key, case in result["cases"].items() if case["outcome"] in ("failed", "error")}


def skipped(result: dict) -> list[str]:
    return sorted(key for key, case in result["cases"].items() if case["outcome"] == "skipped")


def compare(results: dict[str, dict], head: str, base: str, dirty: str) -> list[str]:
    """逐例对照与判定；返回偏离项（空 = 全部符合预期）。"""
    six_keys = {PREFIX + name for name in SIX}
    noise_pid = results["i"]["noise_pid"]
    deviations: list[str] = []
    say("PER-CASE six (i-original-noise / ii-fixed-clean / iii-fixed-noise / iv-fixed-t245-noise):")
    six_passed_everywhere, six_in_iv, named_everywhere = True, True, True
    for name in SIX:
        key = PREFIX + name
        cells, reasons = [], []
        for tag in ("i", "ii", "iii", "iv"):
            case = results[tag]["cases"].get(key)
            cells.append("-" if case is None else case["outcome"])
            if tag == "i" and case:
                reasons = candidate_refusals(case["detail"])
        six_in_iv = six_in_iv and key in results["iv"]["cases"]
        six_passed_everywhere = six_passed_everywhere and all(
            results[tag]["cases"].get(key, {}).get("outcome") == "passed" for tag in ("ii", "iii", "iv"))
        named = bool(reasons) and {pids_named(line) for line in reasons} == {noise_pid}
        named_everywhere = named_everywhere and named
        say(f"  {name}: {' / '.join(cells)}"
            + (f" | i-refusal: {' ; '.join(reasons)} (names the noise pid: {named})" if reasons else ""))
    first, second = results["ii"]["cases"], results["iii"]["cases"]
    differ = sorted(key for key in set(first) | set(second)
                    if first.get(key, {}).get("outcome") != second.get(key, {}).get("outcome"))
    say(f"PER-CASE ii-vs-iii: cases={len(first)}/{len(second)} differing={len(differ)} "
        f"digest-ii={digest(first)} digest-iii={digest(second)}")
    for key in differ:
        say(f"  DIFFERS {key}: ii={first.get(key, {}).get('outcome')} iii={second.get(key, {}).get('outcome')}")
    for tag in ("ii", "iii", "iv", "v", "d125"):
        if skipped(results[tag]):
            say(f"PER-CASE skipped in {tag}: {len(skipped(results[tag]))}")
    others = broken(results["i"]) - six_keys
    say(f"PER-CASE i-failed={len(broken(results['i']))} outside-the-six={len(others)}")
    for key in sorted(others):
        say(f"  FAILED-OUTSIDE-THE-SIX {key}")

    if results["i"]["rc"] == 0 or broken(results["i"]) != six_keys:
        deviations.append("(i) must fail on exactly the six")
    if not named_everywhere:
        deviations.append("(i) a failure among the six does not name the noise role")
    for tag in ("ii", "iii", "iv", "v", "d125"):
        if results[tag]["rc"] != 0 or broken(results[tag]):
            deviations.append(f"({tag}) must pass entirely")
    if not six_passed_everywhere:
        deviations.append("the six do not all pass in ii, iii and iv")
    if differ:
        deviations.append("ii and iii differ case by case")
    if not six_in_iv:
        deviations.append("(iv) does not contain the six")
    if results["v"]["cases"].get(PREFIX + INJECT, {}).get("outcome") != "passed":
        deviations.append("(v) the injected foreign-directory role was not refused")
    if dirty:
        deviations.append("the worktree is not clean after the readings")
    say("READINGS-SUMMARY " + json.dumps({
        "sha": head, "base": base, "run": os.environ.get("GITHUB_RUN_ID", "?"),
        "noise_pid_i": results["i"]["noise_pid"], "noise_pid_iii": results["iii"]["noise_pid"],
        "readings": {tag: {k: r[k] for k in ("label", "rc", "summary", "began", "ended", "seconds")}
                     for tag, r in results.items()},
        "six_passed_in_ii_iii_iv": six_passed_everywhere, "six_in_iv": six_in_iv,
        "i_refusals_name_the_noise_pid": named_everywhere, "ii_vs_iii_differing": len(differ),
        "failed_outside_the_six": len(others)}, ensure_ascii=False))
    return deviations


def worktree_changes() -> str:
    """读数之后工作树里的变化：内容上有差别的已跟踪文件，和未跟踪的文件。不用 git status 判——
    autocrlf 下它会把只是行尾不同的文件也报成已修改。"""
    def lines(*args: str) -> list[str]:
        return subprocess.run(["git", *args], check=True, capture_output=True,
                              text=True, encoding="utf-8").stdout.split()
    return "\n".join([*("modified " + name for name in lines("diff", "--name-only")),
                      *("untracked " + name for name in lines("ls-files", "--others", "--exclude-standard"))])


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    repo = Path.cwd()
    out = Path(os.environ.get("RUNNER_TEMP", str(repo))) / "t245-8-1-readings"
    out.mkdir(parents=True, exist_ok=True)
    head, base = git("rev-parse", "HEAD"), git("merge-base", "HEAD", "origin/main")
    expected = os.environ.get("T245_EXPECTED_SHA", "")
    say(f"RUN id={os.environ.get('GITHUB_RUN_ID', '?')} number={os.environ.get('GITHUB_RUN_NUMBER', '?')} "
        f"attempt={os.environ.get('GITHUB_RUN_ATTEMPT', '?')} sha={head} base={base} utc={utc()} "
        f"python={sys.version.split()[0]} platform={sys.platform}")
    if expected and expected != head:
        say(f"READINGS-VERDICT deviant: checked out {head}, asked for {expected}")
        return 1
    fixed_blob, original_blob = f"HEAD:{TEST_FILE}", f"{base}:{TEST_FILE}"
    fixed, original = git_bytes("show", fixed_blob), git_bytes("show", original_blob)
    script_blob = git("rev-parse", "HEAD:scripts/demo_run.ps1")
    problems = []
    if original == fixed:
        problems.append(f"the test file at {base} equals the one at HEAD: nothing was fixed")
    if git("rev-parse", f"{base}:scripts/demo_run.ps1") != script_blob:
        problems.append("scripts/demo_run.ps1 differs between the base and HEAD: not the same script under test")
    say(f"BLOBS test@base={git('rev-parse', original_blob)} test@head={git('rev-parse', fixed_blob)} "
        f"script@head={script_blob}")
    if problems:
        say("READINGS-VERDICT deviant: " + "; ".join(problems))
        return 1

    results: dict[str, dict] = {}
    noise_root = out / "noise"
    checked_out = Path(TEST_FILE).read_bytes()                       # 检出时的那份（行尾随 autocrlf）
    with NoiseRole(noise_root, repo) as noise:                       # (i)
        try:
            Path(TEST_FILE).write_bytes(original)
            results["i"] = run_pytest("i-original-noise", [TEST_FILE], out, noise.pid)
        finally:
            # 照原样写回去，不靠 git checkout：autocrlf 下 git 可能认为文件与索引没有差别而不重写它
            Path(TEST_FILE).write_bytes(checked_out)
    if Path(TEST_FILE).read_bytes() != checked_out:
        say("READINGS-VERDICT deviant: the fixed test file could not be restored")
        return 1
    results["ii"] = run_pytest("ii-fixed-clean", [TEST_FILE], out, 0)  # (ii)
    with NoiseRole(noise_root, repo) as noise:                        # (iii) (iv)
        results["iii"] = run_pytest("iii-fixed-noise", [TEST_FILE], out, noise.pid)
        results["iv"] = run_pytest("iv-fixed-t245-noise", [TEST_FILE, "-k", "t245"], out, noise.pid)
    results["v"] = run_pytest("v-fixed-inject-clean", [f"{TEST_FILE}::{INJECT}"], out, 0)   # (v)
    results["d125"] = run_pytest("d125-test_t110_supervisor-clean", [CROSS_FILE], out, 0)
    dirty = worktree_changes()
    if dirty:
        say(f"WORKTREE not clean after the readings:\n{dirty}")

    deviations = compare(results, head, base, dirty)
    say(f"READINGS-VERDICT {'ok' if not deviations else 'deviant: ' + '; '.join(deviations)}")
    (out / "readings-summary.txt").write_text("\n".join(_lines) + "\n", encoding="utf-8")
    return 0 if not deviations else 1


if __name__ == "__main__":
    sys.exit(main())
