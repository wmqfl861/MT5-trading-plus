"""B2 iter1 第四轮评审后的红 / 绿存档驱动（研究子代理；一次一个 pytest 进程；只跑点名的测试文件）。

用法（在工作树根目录）：
    python -B docs/reviews/probes/2026-12-01-b2-iter1-round5-redgreen.py --label "父提交 f6e99bc（红）" \
        --tests tests/test_iterate_round1.py -k "mr1_illegal or s3_forced_all"

把一次 pytest 的输出脱敏后（用户目录 → <home>，系统临时目录 → <tmp>，工作树根 → <repo>）追加进
2026-12-01-b2-iter1-round5-redgreen.txt。父提交上跑出的红与改后的绿各追加一段；不往输出里写账号、
服务器名、本机绝对路径。
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = HERE / "2026-12-01-b2-iter1-round5-redgreen.txt"


def sanitize(text: str) -> str:
    home = os.path.expanduser("~")
    tmp = tempfile.gettempdir()
    for raw, tag in ((home, "<home>"), (tmp, "<tmp>"), (str(REPO), "<repo>")):
        for variant in (raw, raw.replace("\\", "/"), raw.replace("/", "\\")):
            if variant:
                text = text.replace(variant, tag)
    text = re.sub(r"pytest-of-[A-Za-z0-9_.-]+", "pytest-of-<user>", text)
    return text


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True,
                         check=False).stdout.strip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--tests", required=True, help="点名的测试文件（只允许 tests/test_iterate_*.py）")
    ap.add_argument("-k", dest="k", default=None)
    ap.add_argument("--reset", action="store_true", help="先清空存档再写")
    args = ap.parse_args(argv)
    tests = Path(args.tests)
    if tests.name.startswith("test_iterate_") and tests.parent.name == "tests":
        target = tests
    else:
        raise SystemExit("只允许跑 tests/test_iterate_*.py")
    cmd = [sys.executable, "-B", "-m", "pytest", str(target), "-q", "-p", "no:cacheprovider", "--tb=short"]
    if args.k:
        cmd += ["-k", args.k]
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    t0 = datetime.datetime.now(datetime.timezone.utc)
    proc = subprocess.run(cmd, cwd=str(REPO), env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    text = sanitize(proc.stdout + proc.stderr)
    head = git("rev-parse", "--short", "HEAD")
    dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
    block = [
        f"## {args.label}",
        f"- 时刻（UTC）：{t0.isoformat(timespec='seconds')}；HEAD {head}；已跟踪文件{'有' if dirty else '无'}未提交改动",
        f"- 命令：python -B -m pytest {target.as_posix()} -q -p no:cacheprovider --tb=short"
        + (f" -k \"{args.k}\"" if args.k else ""),
        f"- 退出码：{proc.returncode}",
        "", "```", text.rstrip(), "```", ""]
    mode = "w" if args.reset else "a"
    if mode == "w":
        OUT.write_text(
            "B2 iter1 第四轮评审后的红 / 绿存档（研究子代理，2026-12-01；只跑点名的测试文件，一次一个 pytest 进程；"
            "输出已脱敏——用户目录、系统临时目录、工作树根都换成占位符）\n\n", encoding="utf-8")
    with open(OUT, "a", encoding="utf-8") as f:
        f.write("\n".join(block))
    print(f"rc={proc.returncode} → {OUT.name}")
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
