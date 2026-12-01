# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：rrutil.py
# 原名：rrutil.py；来源：探针共用：沙盒目录的建立与删除（删除前核对父目录与前缀）
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
# B2 迭代线第三轮评审（对 fc854eb）的探针存档：rrutil.py
# 原名：rrutil.py；来源：探针共用：沙盒目录的建立与删除（删除前核对父目录与前缀）
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""第三轮探针共用的小工具：沙盒目录的建立与删除（删除前核对路径确实是评审临时目录下、带本探针前缀的子目录）。"""
from __future__ import annotations

import os
import shutil
import tempfile


class Sandbox:
    def __init__(self, tmp_base: str, prefix: str):
        self.base = os.path.abspath(tmp_base)
        self.prefix = prefix
        self.path = tempfile.mkdtemp(prefix=prefix + "_", dir=self.base)

    def child(self, name: str) -> str:
        p = os.path.join(self.path, name)
        os.makedirs(p, exist_ok=True)
        return p

    def remove(self) -> None:
        target = os.path.abspath(self.path)
        name = os.path.basename(target)
        if (os.path.dirname(target) != self.base or target == self.base
                or not name.startswith(self.prefix + "_")):
            raise RuntimeError(f"拒绝删除：{target} 不是评审临时目录下前缀为 {self.prefix}_ 的沙盒")
        shutil.rmtree(target, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.remove()
