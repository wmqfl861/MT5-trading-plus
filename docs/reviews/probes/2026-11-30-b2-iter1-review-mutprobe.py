"""pytest 插件：在被评审模块**导入时**于内存里做字符串替换（变异），不写任何文件。

由 mutations.py 驱动（环境变量）：
    MUT_ID     变异编号（空 = 不做任何事，插件惰性）
    MUT_MODULE 被变异的模块全名
    MUT_SPEC   JSON 列表 [[old, new, 期望出现次数], ...]
用法：python -B -m pytest <文件> -q -p no:cacheprovider -p mutprobe   （PYTHONPATH 含本文件所在目录）
每个替换必须恰好命中期望次数，否则 pytest 直接退出（变异没有生效就不算数）。
"""
from __future__ import annotations

import importlib.abc
import importlib.machinery
import importlib.util
import json
import linecache
import os
import sys

MUT_ID = os.environ.get("MUT_ID", "")
MUT_MODULE = os.environ.get("MUT_MODULE", "")
SPEC = json.loads(os.environ.get("MUT_SPEC", "[]")) if MUT_MODULE else []


class _Loader(importlib.abc.Loader):
    def __init__(self, filename, source, is_pkg):
        self.filename, self.source, self.is_pkg = filename, source, is_pkg

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        exec(compile(self.source, self.filename, "exec"), module.__dict__)

    def get_source(self, fullname):
        return self.source

    def get_filename(self, fullname):
        return self.filename


class _Finder(importlib.abc.MetaPathFinder):
    done = False

    def find_spec(self, fullname, path=None, target=None):
        if fullname != MUT_MODULE or self.done:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or not spec.origin or not spec.origin.endswith(".py"):
            return None
        type(self).done = True
        with open(spec.origin, encoding="utf-8") as f:
            src = f.read()
        for old, new, cnt in SPEC:
            got = src.count(old)
            if got != cnt:
                sys.stderr.write(f"[mutprobe] {MUT_ID}: 替换模式命中 {got} 次，期望 {cnt} 次："
                                 f"{old[:60]!r}\n")
                raise SystemExit(4)
            src = src.replace(old, new)
        linecache.cache[spec.origin] = (len(src), None, src.splitlines(True), spec.origin)
        loader = _Loader(spec.origin, src, spec.submodule_search_locations is not None)
        mark = f"[mutprobe] {MUT_ID}: 已在内存里变异 {MUT_MODULE} ({len(SPEC)} 处替换)\n"
        sys.stderr.write(mark)
        if os.environ.get("MUT_LOG"):          # pytest 会捕获 stderr，另外落一行到日志文件
            with open(os.environ["MUT_LOG"], "a", encoding="utf-8") as lg:
                lg.write(mark)
        return importlib.util.spec_from_file_location(
            fullname, spec.origin, loader=loader,
            submodule_search_locations=spec.submodule_search_locations)


if SPEC:
    sys.meta_path.insert(0, _Finder())
