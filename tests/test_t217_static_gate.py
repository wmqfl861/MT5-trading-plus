"""T217（第二十三轮 C23-2）：静态检查守门。

CI 原先只跑 pytest 和卫生扫描，语法错误、未定义名、没用到的导入和局部变量
都没有人查（C23-2）。这条测试在仓库根用 ``sys.executable -m ruff check .``
跑 ruff，规则集取 ``pyproject.toml`` 的 ``[tool.ruff.lint]``（E9、F401、
F821、F841），与 CI 的 lint job 读的是同一份配置。退出码必须是 0；不是 0
就把 ruff 的输出原样贴进失败信息。

门自己灵不灵敏也有人查（T217 评审的建议 J-1、J-2）：

- ``pyproject.toml`` 里选中的规则恰好是上面四条。把 ``select`` 改空，违规
  就成了 ``All checks passed!``，此前套件里没有东西会发现。
- 四条规则各自真的会报：四类违规各一处的四个小文件，配上仓库的
  ``pyproject.toml`` 跑 ruff，四类都要报出来。
- 被 per-file-ignores 豁免的 5 个研究侧文件不带项目的忽略单跑，结果恰好是
  已知的 6 处。这些文件里再出现死导入，这里失败。

本机的开发 venv 不装 ruff：导入不到时整条跳过并写明原因。CI 的严格依赖
模式（``MT5_STRICT_DEPS``，见 tests/conftest.py）下不跳过——
``requirements-dev.txt`` 钉了 ruff，缺了就是失败，不能靠跳过过关。

本地门因此有过一段真空：2026-12-02 main #663 与分支 #671 两次 CI 红都是
未用导入（F401，其中一处藏在函数里），本地跳过时没人拦住。按 codex
2026-12-02 并行裁决 §二（D126），文件下半部分补一组只依赖标准库的 F401
本地回退守卫：每次调度 T217 都执行，不调 ``require_ruff()``；覆盖范围、
路径排除与逐文件豁免沿用 ``pyproject.toml``；判别规则、验收样例表、全仓
扫描结果与两处误报的核实过程记录在
docs/research/t217-f401-guard-2026-12-02.md。近似只判 F401，E9/F821/F841
仍归正式 Ruff；另一作用域对同名变量的读取会掩盖死导入，AST 通过不能替代
分支 CI。
"""
from __future__ import annotations

import ast
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import tokenize
import warnings
from pathlib import Path

import pytest

from tests.conftest import STRICT_DEPS_ENV

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
RULES = ("E9", "F401", "F821", "F841")
# ruff 卡住时让这几条自己超时失败，看到的是超时，不是等到 CI 的 job 超时
# （T217 评审的建议 J-4）。全仓一遍本机一两秒。
RUFF_TIMEOUT = 300

# 四类违规各一处，一个文件一处：文件名 → （内容, 这个文件必须报出的规则）。语法错误在
# ruff 0.17.6 里不带规则码，标签是 invalid-syntax。规则是 None 的那个必须不被报：裸 except 是
# E722，不在这四条里。ruff 不带配置时的缺省规则会报它，而缺省规则同样会报上面四类——它不被报，
# 才说明跑的是仓库的规则集，不是 ruff 的缺省规则。
VIOLATIONS = {
    "unused_import.py": ("import os\nimport sys\n\nprint(sys.argv)\n", "F401"),
    "unused_variable.py": ("def f():\n    unused = 1\n    return 2\n", "F841"),
    "undefined_name.py": ("def f():\n    return not_defined_anywhere\n", "F821"),
    "syntax_error.py": ("def f(:\n    pass\n", "invalid-syntax"),
    "bare_except.py": ("try:\n    pass\nexcept:\n    pass\n", None),
}

# pyproject.toml 的 per-file-ignores：研究侧的 5 个文件，各豁免一条规则（理由写在那里；文件本身
# 一个字节不动）。豁免的是"这个文件里的这条规则整体不查"，所以另外钉一个基线。
EXEMPTED = {
    "src/mt5quant/validation/prob_mode.py": "F841",
    "src/mt5quant/strategies/library/prob/level_decision.py": "F401",
    "src/mt5quant/strategies/library/b6_vol_target_long.py": "F401",
    "src/mt5quant/strategies/library/prob/situations.py": "F401",
    "src/mt5quant/validation/events.py": "F401",
}
# 这 5 个文件不带豁免单跑时已知的发现：(文件, 规则)，按出现次数计，共 6 处（events.py 里两处）。
KNOWN_FINDINGS = sorted([(path, rule) for path, rule in EXEMPTED.items()]
                        + [("src/mt5quant/validation/events.py", "F401")])


def lint_settings() -> dict:
    """pyproject.toml 的 [tool.ruff.lint]，规则集只定在这一处。"""
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["ruff"]["lint"]


def require_ruff() -> None:
    """ruff 可导入才往下走。导入不到：严格模式下失败，否则跳过并写明原因（见模块说明）。"""
    if importlib.util.find_spec("ruff") is None:
        if os.environ.get(STRICT_DEPS_ENV):
            pytest.fail(
                f"{STRICT_DEPS_ENV} 严格模式下 ruff 必须可导入："
                "requirements-dev.txt 钉了 ruff，静态检查不能靠跳过过关")
        pytest.skip(
            "本机开发环境没有装 ruff（共享 venv 不装开发依赖）；"
            "CI 按 requirements-dev.txt 装了 ruff，这一条在 CI 上真的跑")


def run_ruff(args, cwd=REPO_ROOT) -> subprocess.CompletedProcess:
    """在 cwd 跑 ruff check（规则集取 cwd 下的 pyproject.toml），输出原样带回。"""
    return subprocess.run(
        [sys.executable, "-m", "ruff", "check", *args],
        cwd=cwd, capture_output=True, text=True, encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout=RUFF_TIMEOUT,
    )


def findings(args, cwd=REPO_ROOT) -> list[dict]:
    """ruff 的发现（JSON 输出，一处一个字典：filename、code……）。退出码不是 0（没有发现）也不是
    1（有发现）就失败：那是 ruff 自己出了错。"""
    proc = run_ruff([*args, "--output-format", "json"], cwd)
    assert proc.returncode in (0, 1), (
        f"ruff 退出码 {proc.returncode}\n"
        f"--- stdout ---\n{proc.stdout}\n"
        f"--- stderr ---\n{proc.stderr}")
    return json.loads(proc.stdout)


def test_ruff_error_rules_are_clean():
    """`ruff check .`（规则集在 pyproject.toml）在仓库根的退出码为 0。"""
    require_ruff()
    proc = run_ruff(["."])
    assert proc.returncode == 0, (
        f"ruff check . 退出码 {proc.returncode}\n"
        f"--- stdout ---\n{proc.stdout}\n"
        f"--- stderr ---\n{proc.stderr}")


def test_the_rule_set_is_exactly_the_four_error_rules():
    """门的灵敏度全系于 pyproject.toml 不被动：把 select 改空，违规就成了 All checks passed!，
    没有别的测试会发现（T217 评审的建议 J-1）。[tool.ruff.lint] 选中的规则必须恰好是 E9、F401、
    F821、F841——select 里的，加上 extend-select 的，减去 ignore、extend-ignore 的。"""
    lint = lint_settings()
    chosen = ((set(lint.get("select", [])) | set(lint.get("extend-select", [])))
              - set(lint.get("ignore", [])) - set(lint.get("extend-ignore", [])))
    assert sorted(chosen) == sorted(RULES), lint


def test_each_of_the_four_rules_really_reports(tmp_path):
    """四条规则各自真的会报：没用的导入、赋值后没用的局部变量、没定义的名字、语法错误，配上仓库
    的 pyproject.toml 跑 ruff，四类都要报出来，各报各的；不在这四条里的不报。规则集被改空、被
    ignore 减掉，或者跑的根本不是这份配置，这里失败（T217 评审的建议 J-1）。"""
    require_ruff()
    for name, (source, _) in VIOLATIONS.items():
        (tmp_path / name).write_text(source, encoding="utf-8")
    shutil.copyfile(PYPROJECT, tmp_path / "pyproject.toml")
    reported = {(Path(item["filename"]).name, item["code"]) for item in findings(["."], cwd=tmp_path)}
    assert reported == {(name, rule) for name, (_, rule) in VIOLATIONS.items() if rule}, reported


def test_the_exempt_research_files_hold_exactly_their_known_six():
    """per-file-ignores 是"这个文件里的这条规则整体不查"，这 5 个文件里再多出死导入也不会有人
    知道（T217 评审的建议 J-2）。豁免的清单必须还是这 5 个文件、各一条规则；它们不带项目的忽略
    单跑（--isolated，规则集显式给同样的四条），发现必须恰好是已知的 6 处，按"文件 + 规则"计：
    多一处、少一处都失败。"""
    require_ruff()
    exempt = {path: rules for path, rules in lint_settings().get("per-file-ignores", {}).items()}
    assert exempt == {path: [rule] for path, rule in EXEMPTED.items()}, exempt
    found = sorted((os.path.relpath(item["filename"], REPO_ROOT).replace(os.sep, "/"), item["code"])
                   for item in findings(["--isolated", "--select", ",".join(RULES), *EXEMPTED]))
    assert found == KNOWN_FINDINGS, found


# ==================================================================
# T217 F401 本地回退守卫（codex 2026-12-02 并行裁决 §二，D126）
#
# 本机没有 ruff（纪律禁止 pip install）时上面的 ruff 测试一律跳过，F401
# 就没人拦。这一组用标准库 ast 给 F401 做一个本地近似，每次调度 T217 都
# 执行，不调 require_ruff()。判别规则（逐条对应裁决原文）：
#
# 1. 整树遍历 Import / ImportFrom——类、函数、嵌套函数、条件与 try 分支里
#    的导入一样算（ast.walk 全树走）。
# 2. 每个导入项独立取绑定名：有 asname 取 asname；`import a.b` 绑定 `a`；
#    `from m import n` 绑定 `n`。`as _` 按普通别名处理，不作通用豁免。
# 3. 读取 = 整个模块里 ast.Name 且 ctx 为 Load 的名字。单纯赋值（Store）、
#    参数声明（ast.arg）、属性尾名（Attribute.attr 是字符串）、注释和普通
#    字符串都不算读取。
# 4. 豁免只有三种，都可静态确认：字面量 __all__ 导出（模块顶层的
#    __all__ = / += 字面量 list/tuple/set）；显式同名再导出（`import os as
#    os`、`from m import n as n`）；对该导入有效的行级 `# noqa: F401`
#    （别名所在行，或多行括号导入的语句首行——正式 Ruff 把 F401 锚在语句
#    首行，全仓扫描据此核实过两处存量）。不对整个 __init__.py、函数内导入
#    或下划线名作通用豁免。
# 5. `from __future__ import …` 豁免；星号导入没有可枚举的单个绑定，跳过、
#    交正式 Ruff。
# 6. 未获豁免的命中硬失败；解析失败（SyntaxError、UTF-8 解不开）也硬失败。
#    不降级为 warning。
#
# 近似只判 F401，且另一作用域的同名读取会掩盖死导入（裁决明言的局限）——
# AST 通过不能替代分支 CI，E9/F821/F841 与 F401 的最终裁决仍是正式 Ruff。
# ==================================================================

# 行级豁免：`# noqa`（裸的，豁免一切规则）或码单里精确含 F401（`E402,F401`
# 这类无空格写法也认）。noqa 必须小写、码必须大写——窄化处理，宁紧勿松。
F401_NOQA_RE = re.compile(r"#\s*noqa\b\s*(?::\s*(?P<codes>[A-Z]+\d+(?:[\s,]+[A-Z]+\d+)*))?")

# 验收样例（每条判别特征一正一反；名字里的"正"= 零命中，"反"= 必须命中）。
# 反例里形如 <1, "os", "os"> 的三元组是 (行号, 原导入名, 绑定名)。
F401_CASES = [
    # 字面量 __all__ 导出
    ("__all__字面量导出-正", 'from json import dumps\n\n__all__ = ["dumps"]\n', []),
    ("__all__字面量导出-反-不在单子上",
     'from json import loads\n\n__all__ = ["dumps"]\n',
     [(1, "loads", "loads")]),
    # 显式同名再导出
    ("显式同名再导出-正", "import os as os\n", []),
    ("显式同名再导出-反-别名不同", "import os as operating_system\n", [(1, "os", "operating_system")]),
    # 行级 # noqa: F401
    ("noqa单行-正", "import os  # noqa: F401\n", []),
    ("noqa单行-反-码不对", "import os  # noqa: E501\n", [(1, "os", "os")]),
    # from __future__
    ("future导入-正", "from __future__ import annotations\n", []),
    ("future导入-反-模块拼写不同", "from _future__ import annotations\n", [(1, "annotations", "annotations")]),
    # import a.b 取 a
    ("点分导入绑顶名-正", 'import os.path\n\nPATH = os.path.join("x", "y")\n', []),
    ("点分导入绑顶名-反-顶名没读过",
     'import os.path\n\nfrom pathlib import Path\n\nKEEP = Path(".")\n',
     [(1, "os.path", "os")]),
    # 属性尾名不算读取
    ("属性尾名-正-基名真读了", 'import json\n\nVALUE = json.loads("[]")\n', []),
    ("属性尾名-反-只有尾名同拼写",
     "import json\n\n\ndef sample(value):\n    return value.json\n",
     [(1, "json", "json")]),
    # 单纯赋值不算读取
    ("单纯赋值-反-赋值不是读", "import os\n\nos = 3\n", [(1, "os", "os")]),
    ("赋值后真读了-正", "import os\n\nos = 3\n\nUSE = os.sep\n", []),
    # 参数声明不算读取
    ("参数声明-反-形参不是读", "import os\n\n\ndef f(os):\n    return 1\n", [(1, "os", "os")]),
    # 注释和普通字符串不算读取
    ("注释与字符串-反-都不是读",
     'import os\n\n# os 出现在注释里\n\nTEXT = "os 出现在字符串里"\n',
     [(1, "os", "os")]),
    # as _ 按普通别名、下划线名不作通用豁免
    ("下划线别名-反-as_也报", "import os as _\n", [(1, "os", "_")]),
    # 函数内导入不作通用豁免
    ("函数内导入-反", "def wrap():\n    import os\n", [(2, "os", "os")]),
    ("函数内导入-正-读了", "def wrap():\n    import os\n    return os.name\n", []),
    # __init__.py 不作通用豁免（包式再导出模块的样例文本）
    ("init式再导出-正-同名别名", "from .impl import Thing as Thing\n", []),
    ("init式再导出-反-普通导入", "from .impl import Thing\n", [(1, "Thing", "Thing")]),
    # 多行括号导入：语句首行的 noqa 豁免（正式 Ruff 把 F401 锚在语句首行）
    ("多行首行noqa-正",
     "from tests.test_install_terminal_keeper import (  # noqa: F401\n    located,\n)\n", []),
    ("多行noqa在尾行-反-首行才认",
     "from tests.test_install_terminal_keeper import (\n    located,\n)  # noqa: F401\n",
     [(2, "located", "located")]),
    ("多行首行码不对-反",
     "from tests.test_install_terminal_keeper import (  # noqa: E402\n    located,\n)\n",
     [(2, "located", "located")]),
    # 星号导入没有可枚举的单个绑定：跳过，交正式 Ruff
    ("星号导入-跳过交ruff", "from json import *\n", []),
]

# 验收样例（裁决原文指定的四份历史源码，SHA 全长钉死；用 git show 取文本喂给
# f401_hits，不检出历史提交）。69e3aa7 是 main #663 的 F401 前向修复、
# fee96e1 是分支 CI #671 的（函数内 `assemble_b2_costs as _`）。
F401_HISTORY = [
    ("4ba365133edf016553439fd0af6ca13ecc93686e", "tests/test_b2_cost_assembly.py",
     [(19, "os", "os"), (28, "COST_BASIS", "COST_BASIS")]),
    ("69e3aa77cbc99e641f15147ffb820d608cd2973f", "tests/test_b2_cost_assembly.py", []),
    ("0beacf9ac9034f35b2eff9fdb1eae28064af2960", "tests/test_b2_entry_costs.py",
     [(367, "assemble_b2_costs", "_")]),
    ("fee96e15939ae86e4faa41b0602c27a7d2d1b9e6", "tests/test_b2_entry_costs.py", []),
]


def ruff_config() -> dict:
    """pyproject.toml 的 [tool.ruff] 表（路径排除在这里；规则集在 lint_settings()）。"""
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["ruff"]


def ruff_glob_regex(pattern: str) -> str:
    """ruff/globset 的窄版翻译：`**` 跨段（含零段）、`*` 段内、`?` 单字符，其余按字面。"""
    pieces: list[str] = []
    parts = pattern.split("/")
    for index, part in enumerate(parts):
        last = index == len(parts) - 1
        if part == "**":
            if last:
                pieces.append("(?:[^/]+(?:/[^/]+)*)?")
                break
            pieces.append("(?:[^/]+/)*")
            continue
        pieces.append(re.escape(part).replace(r"\*", "[^/]*").replace(r"\?", "[^/]"))
        if not last:
            pieces.append("/")
    return "".join(pieces)


def excluded_by_pyproject(rel_posix: str) -> bool:
    """pyproject.toml [tool.ruff] 的 exclude / extend-exclude 是否命中这份相对路径。"""
    config = ruff_config()
    exclude = list(config.get("exclude", [])) + list(config.get("extend-exclude", []))
    return any(re.fullmatch(ruff_glob_regex(pattern), rel_posix) for pattern in exclude)


def f401_exempt_patterns() -> list[str]:
    """per-file-ignores 里豁免了 F401 的路径模式（豁免语义 = 该文件不做 F401 检查）。"""
    return [pattern for pattern, rules in lint_settings().get("per-file-ignores", {}).items()
            if "F401" in rules]


def repo_python_files() -> list[str]:
    """受版本控制、在正式 Ruff 检查范围内的 .py/.pyi 相对路径（git ls-files 减去路径排除）。

    未跟踪的本地文件不算（正式 Ruff 的 respect-gitignore 与本守卫都只看入册
    的东西）；docs/** 按仓库配置不在检查范围。
    """
    listed = subprocess.run(["git", "ls-files", "--", "*.py", "*.pyi"], cwd=REPO_ROOT, check=True,
                            capture_output=True, text=True, encoding="utf-8").stdout.splitlines()
    return [rel for rel in listed
            if rel.endswith((".py", ".pyi")) and not excluded_by_pyproject(rel)]


def noqa_f401_lines(source: str) -> set[int]:
    """带有效 F401 豁免的物理行号：`# noqa`（裸）或码单含 F401。注释按 tokenize 找，字符串里的
    "# noqa" 字样不算；tokenize 失败（ast 已判语法成立、词法却过不去的罕见写法）退回按行正则。"""
    comments: list[tuple[int, str]] = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT:
                comments.append((token.start[0], token.string))
    except tokenize.TokenError:
        comments = [(index, line) for index, line in enumerate(source.splitlines(), start=1)
                    if "#" in line]
    lines: set[int] = set()
    for lineno, text in comments:
        match = F401_NOQA_RE.search(text)
        if match is None:
            continue
        codes = match.group("codes")
        if codes is None or "F401" in re.split(r"[\s,]+", codes):
            lines.add(lineno)
    return lines


def literal_dunder_all(tree: ast.Module) -> set[str]:
    """模块顶层 `__all__` 的字面量导出（= / += 右侧是 list/tuple/set 的字符串常量）。
    拼接、推导式、按条件赋值都不是字面量，不认（窄化，宁紧勿松）。"""
    names: set[str] = set()
    for node in tree.body:
        value = None
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "__all__"
                                                for target in node.targets):
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) \
                and node.target.id == "__all__":
            value = node.value
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add) \
                and isinstance(node.target, ast.Name) and node.target.id == "__all__":
            value = node.value
        if not isinstance(value, (ast.List, ast.Tuple, ast.Set)):
            continue
        names.update(element.value for element in value.elts
                     if isinstance(element, ast.Constant) and isinstance(element.value, str))
    return names


def f401_hits(source: str) -> list[tuple[int, str, str]]:
    """一份源码的 F401 近似命中，按 (行号, 原导入名, 绑定名) 升序。解析失败原样抛 SyntaxError。

    绑定名在整棵树里没有任何 ast.Name(Load) 读取即命中；三种可静态确认的豁免
    见本节开头的注释。这是近似，不是正式 Ruff：另一作用域的同名读取会掩盖
    死导入，AST 通过不能替代分支 CI。
    """
    with warnings.catch_warnings():
        # 仓库里有个别既有文件带着 `\[` 这类无效转义（tests/test_validation_prob_mode.py），
        # Python 3.12 解析时对它们发 SyntaxWarning；那不归这个门管（正式 Ruff 与既有套件各自
        # 处置），解析外来源码时按 T209 的先例压掉，免得污染 warnings 汇总。
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(source)
    exported = literal_dunder_all(tree)
    loaded = {node.id for node in ast.walk(tree)
              if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)}
    noqa = noqa_f401_lines(source)
    hits: list[tuple[int, str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                hits.extend(_judge_f401(
                    alias.lineno, node.lineno, alias.name,
                    alias.asname or alias.name.split(".", 1)[0], alias.asname, loaded, exported, noqa))
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__" and node.level == 0:
                continue                      # from __future__ import … 豁免
            for alias in node.names:
                if alias.name == "*":
                    continue                  # 星号导入交正式 Ruff
                hits.extend(_judge_f401(
                    alias.lineno, node.lineno, alias.name, alias.asname or alias.name,
                    alias.asname, loaded, exported, noqa))
    return sorted(hits)


def _judge_f401(line: int, stmt_line: int, imported: str, bound: str, asname: str | None,
                loaded: set[str], exported: set[str], noqa: set[int]) -> list[tuple[int, str, str]]:
    """一个导入项的裁决：命中返回 [(line, imported, bound)]，豁免返回空表。"""
    if asname is not None and asname == imported:
        return []                             # 显式同名再导出
    if bound in exported:
        return []                             # 字面量 __all__ 导出
    if line in noqa or stmt_line in noqa:
        return []                             # 别名所在行或语句首行的 F401 noqa
    if bound in loaded:
        return []                             # 模块内某处以 Load 读过
    return [(line, imported, bound)]


def git_show_text(commit: str, path: str) -> str:
    """`git show <提交>:<路径>` 的文本：固定提交喂判别函数，不检出历史提交。"""
    return subprocess.run(["git", "show", f"{commit}:{path}"], cwd=REPO_ROOT, check=True,
                          capture_output=True, text=True, encoding="utf-8").stdout


@pytest.mark.parametrize(("name", "source", "expected"), F401_CASES, ids=[case[0] for case in F401_CASES])
def test_f401_guard_judges_each_import_by_whole_module_reads(name, source, expected):
    """本地判别器的合成验收样例（裁决要求的一正一反逐条落地）。每条样例都以全文文本喂给
    f401_hits，命中的 (行号, 原导入名, 绑定名) 必须与期望逐一相符。"""
    assert f401_hits(source) == expected, name


def test_f401_guard_hard_fails_on_unparsable_source():
    """解析失败也硬失败（裁决原文）。语法错误在这里抛 SyntaxError，不静默放过。"""
    with pytest.raises(SyntaxError):
        f401_hits("def f(:\n    pass\n")


@pytest.mark.parametrize(("commit", "path", "expected"), F401_HISTORY)
def test_f401_guard_acceptance_on_pinned_historical_sources(commit, path, expected):
    """裁决原文点的四份历史源码：#663/#671 两次 CI 红的父版各命中（行号、原导入名、绑定名
    逐一对上），两份前向修复版均为零。文本用 git show 取自全长 SHA 钉死的提交。"""
    assert f401_hits(git_show_text(commit, path)) == expected, f"{commit[:7]}:{path}"


def test_f401_guard_whole_repo_scan_is_clean():
    """全仓存量扫描（裁决原文）：对待验版本里所有受版本控制、在正式 Ruff 检查范围内的
    .py/.pyi（含本测试与新增文件）跑一遍 f401_hits，未获豁免的命中硬失败，解析失败也硬
    失败。不调 require_ruff()——本机没有 ruff 也要跑，这正是它存在的意义。范围与豁免
    沿用 pyproject.toml：docs/** 不扫；per-file-ignores 里豁免了 F401 的文件整份跳过
    （只豁免 F841 的照扫，例如 T217 钉死五文件里的 prob_mode.py）。"""
    files = repo_python_files()
    assert files, "git ls-files 一份 .py 都没列出来——守卫没有覆盖到任何文件"
    skipped = sorted(rel for rel in files if re.search(
        "|".join(f"(?:{ruff_glob_regex(pattern)})" for pattern in f401_exempt_patterns()), rel))
    assert skipped == sorted(path for path, rule in EXEMPTED.items() if rule == "F401"), skipped
    scanned = []
    failures = []
    for rel in files:
        if rel in skipped:
            continue
        scanned.append(rel)
        try:
            for line, imported, bound in f401_hits((REPO_ROOT / rel).read_bytes().decode("utf-8")):
                failures.append(
                    f"{rel}:{line}: 原导入 {imported}（绑定 {bound}）模块内没有 Load 读取"
                    "——若无 __all__/再导出/noqa 可依，请删掉或用起来")
        except SyntaxError as error:
            failures.append(f"{rel}: 解析失败（正式 Ruff 也会红）：{error}")
        except UnicodeDecodeError as error:
            failures.append(f"{rel}: 无法按 UTF-8 解码（正式 Ruff 也会红）：{error}")
    assert "src/mt5quant/validation/prob_mode.py" in scanned, scanned   # 只豁免 F841，F401 照扫
    assert failures == [], f"F401 本地守卫命中 {len(failures)} 处:\n" + "\n".join(failures[:30])
