"""T234 ``clean_checkout`` 夹具清理容错的判别用例（12-02 清理实验·问题 4）。

实测背景（docs/research/t234-fixture-cleanup-2026-12-02.md）：

- ``git worktree remove --force`` 在检出目录有被占用文件时返回非零
  （Windows 实测 rc=255 "failed to delete ... Invalid argument"），且 git
  在删目录失败前已把该工作树的元数据从 ``.git/worktrees`` 移除——此后
  重试 remove 报 128 "is not a working tree"，prune 救不回目录本身；
- 旧夹具 teardown 对 remove/prune 都用 ``check=True``：remove 一失败即抛
  ``CalledProcessError``，prune 与目录兜底删除被跳过，pytest 记 teardown
  ERROR，系统临时目录下留下清理不完整的残留（残留模式 2）；
- 进程被强停（TaskStop / 宿主超时 / faulthandler 硬退出）时 teardown 整体
  不执行，元数据与目录都残留（残留模式 1）——进程内代码无法自救，只能
  靠运行手册按本次确切路径事后清理；本判别只覆盖进程内能修的模式 2。

判别 1 用**真实失败**注入：测试体在本进程持有工作树内一个文件的写句柄
（Windows 锁删除），session 结束夹具 teardown 时 remove 真失败——旧夹具
抛 CalledProcessError（teardown ERROR，红），修复后的清理容错走完、绝不
抛（绿；目录因句柄仍在本进程手里可能删不掉，但必须留痕告警且不抛）。
判别 2 直接定义清理辅助函数的行为契约（旧代码没有该辅助函数，红）。
"""
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_TESTS_DIR = Path(__file__).resolve().parent

# clean_checkout 定义在 test_t234_runner.py 模块内（pytest 夹具不跨测试
# 文件可见）——模块级再声明一次，让本文件的判别用例用到**同一个夹具
# 定义**（同一 yield 体、同一 teardown 路径）。
if "tests" not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))
from test_t234_runner import clean_checkout  # noqa: E402,F401

# 模块级句柄容器：测试体打开、不关——句柄由本 pytest 进程持有到退出，
# teardown 的 git worktree remove / rmtree 在锁在位时运行。
_LOCK_HANDLE = None


def test_clean_checkout_teardown_survives_locked_file(clean_checkout):
    """残留模式 2（真实失败注入）：teardown 的 remove 因文件被本进程占用
    返回非零时，清理必须容错走完（prune 与目录兜底删除不得被跳过）且
    **不得抛异常**——抛出即 pytest 记 teardown ERROR、prune 被跳过（旧
    夹具在此红）。"""
    global _LOCK_HANDLE
    td = Path(clean_checkout)
    victim = td / "locked-by-test.txt"
    victim.write_text("x", encoding="utf-8")
    _LOCK_HANDLE = open(victim, "w", encoding="utf-8")  # 不关：锁到进程退出
    # 判别点全在 teardown：这里无事可做，只要夹具收尾不抛。


def test_cleanup_helper_tolerates_failed_remove_and_deletes_dir(
        tmp_path, monkeypatch):
    """清理辅助函数契约：按本次确切路径 remove --force → prune → 目录兜底
    删除；每步失败不抛、结果逐步留痕。旧代码没有该辅助函数（红）。"""
    if "tests" not in sys.path:
        sys.path.insert(0, str(_TESTS_DIR))
    # 旧代码此行 ImportError；新代码导入夹具所在测试模块的辅助函数。
    from test_t234_runner import _force_remove_temp_worktree

    target = tmp_path / "wt"
    target.mkdir()
    (target / "keep.txt").write_text("x", encoding="utf-8")
    real_run = subprocess.run

    def failing_run(cmd, **kwargs):
        if cmd[:3] == ["git", "worktree", "remove"]:
            return subprocess.CompletedProcess(
                cmd, 255, stdout="", stderr="failed to delete（注入失败）")
        return real_run(cmd, **kwargs)

    monkeypatch.setattr(subprocess, "run", failing_run)
    steps = _force_remove_temp_worktree(_REPO_ROOT, str(target))
    names = [s[0] for s in steps]
    assert names == ["worktree_remove", "worktree_prune", "dir_delete"]
    assert steps[0][1] != 0          # remove 的失败被留痕、未被吞成成功
    assert steps[1][1] == 0          # prune 仍然执行
    assert steps[2] == ("dir_delete", 0, "")
    assert not target.exists()       # 目录兜底删除生效
