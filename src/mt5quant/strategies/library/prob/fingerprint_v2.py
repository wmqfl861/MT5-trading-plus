"""P 线专用 v2 代码指纹（T237-5 第一段；12-01 裁决第 10 项的版本化 v2 推导）。

依据：
- docs/reviews/2026-12-01-t237-open-questions-codex-ruling.md 第 10 项——
  T237-5 对 v2 统一**逐文件文本哈希**，入口模块与整个闭包分别绑定：逐个源
  文件按 UTF-8 解码，``CRLF`` 和单独 ``CR`` 统一为 ``LF``，再以 UTF-8 编码
  取 SHA-256；``strategy_sha`` 必须等于 ``experiment_fingerprint.components.
  code.files`` 中**策略类定义模块那一项**；显式传入的 ``__fit__.strategy_sha``
  也要复算核对；指纹继续收齐传递依赖，文件键用**仓库相对 POSIX 路径**；
  仅依赖文件变化时整个实验指纹应变化、入口模块的 ``strategy_sha`` 可以相同。
- docs/reviews/2026-12-02-pline-parallel-codex-ruling.md 三项验收第二项——
  不同检出根和行尾应得同一指纹，传递依赖漂移须改变整体指纹。
- T237 规格 docs/research/t237-p2-offline-engineering-spec-2026-12-01.md
  §7 T237-5 行（模型身份口径）。

与 v1 六维指纹（``mt5quant.research.gate.experiment_fingerprint``）的关系：
v1 **原算法不动**（闭包文件按原始字节 SHA-256、路径键为绝对 POSIX 路径、
根敏感且行尾字节敏感），已有回归钉住（tests/test_t78_model_loading.py 的
test_t237_5_seg1_v1_six_dim_fingerprint_original_algorithm）。本模块是
**版本化的 v2 推导**，只服务 schema v2 的装载与重放身份：
- 六维组件语义与 v1 相同（code/data/params/features/cost/evaluator），
  code 维的 files 改走 v2 文本哈希 + 仓库相对 POSIX 键；
- ``components.code.files_version`` 显式标记推导版本——推导规则一变，
  指纹即变（不冒充同一种身份）；
- 入口模块（策略类定义模块）单独绑定：``components.code.entry_file`` 与
  ``verify_strategy_sha_v2`` 的三处核对（闭包入口项 / ``model.strategy_sha``
  / 显式 ``__fit__.strategy_sha``）。

路径规矩（D45/D62）：新文件，落点 ``strategies/library/prob/``（研究角色
可写、计入代码指纹；与 T237-4 的 level_decision_v2.py 同包）。``src/
mt5quant/prob/``（D45 主会话独占）零改动——本模块只**只读复用**其公开工件
校验无关的 ``mt5quant.research.cards.strategy_files``（闭包解析）；不改
``gate.py``、``cards.py``、``live_runner.py`` 与一切 D118 路径（T237-5
第二段由主会话接线）。不联网、不读行情、不 ``import MetaTrader5``；
不执行策略模块（importlib 定位文件，不 import 其内容入本模块命名空间）。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

__all__ = [
    "FILES_VERSION_V2",
    "normalized_text_sha256",
    "code_files_v2",
    "strategy_entry_key",
    "strategy_sha_v2",
    "experiment_fingerprint_v2",
    "verify_strategy_sha_v2",
]

#: v2 推导版本标记（进被哈希的 components.code——推导规则变更即换指纹，
#: 不冒充与旧推导同一种身份）。
FILES_VERSION_V2 = "v2-utf8-lf-text-1"


def _project_root() -> Path:
    """仓库根（``src`` 的上一级）：mt5quant 包文件 = <root>/src/mt5quant/…。"""
    import mt5quant

    pkg = Path(mt5quant.__file__).resolve().parent      # …/src/mt5quant
    if len(pkg.parents) < 2:
        raise ValueError("无法定位仓库根（mt5quant 包布局异常）")
    return pkg.parent.parent


def normalized_text_sha256(path) -> str:
    """单文件的 v2 文本哈希：UTF-8 解码 → ``CRLF``/``CR`` 统一 ``LF`` →
    UTF-8 编码 → SHA-256（12-01 裁决第 10 项的逐字规则）。

    非 UTF-8 文件拒绝（fail-closed）：v2 的代码身份是**文本**身份，解码
    不确定就没有稳定指纹，不静默退回字节哈希。
    """
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError(
            f"v2 指纹要求源文件是 UTF-8 文本：{Path(path).name}（{e}）"
            "——解码不确定即拒绝，不静默退回字节哈希") from e
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _rel_posix_key(path, root) -> str:
    """仓库相对 POSIX 键；越出仓库根的文件如实记绝对 POSIX 路径（与
    ``gate._rel_key`` 的兜底口径一致，测试钉住键相对性）。"""
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def strategy_entry_key(strategy_ref: str) -> str:
    """策略类定义模块的仓库相对 POSIX 路径（入口键；fail-closed）。"""
    mod_name, sep, cls = strategy_ref.partition(":")
    if not sep or not mod_name or not cls:
        raise ValueError(
            f"strategy_ref 必须形如 module:Class，收到 {strategy_ref!r}")
    import importlib.util

    try:
        spec = importlib.util.find_spec(mod_name)
    except (ImportError, AttributeError, ValueError):
        spec = None
    if spec is None or not spec.origin:
        raise ValueError(
            f"找不到策略模块 {mod_name!r}（strategy_ref={strategy_ref!r}）"
            "——入口模块的仓库相对键无从计算，拒绝")
    return _rel_posix_key(Path(spec.origin), _project_root())


def code_files_v2(strategy_ref: str) -> dict[str, str]:
    """v2 代码闭包：``{仓库相对 POSIX 路径: 规范化文本哈希}``。

    闭包集经 ``mt5quant.research.cards.strategy_files``（策略模块 + 传递
    import 的项目内模块——真库外依赖如 pandas 不进指纹，由实验上下文其余
    维度覆盖）；逐文件走 :func:`normalized_text_sha256`。空闭包拒绝
    （fail-closed，不静默退化为不含代码的身份）。
    """
    from mt5quant.research import cards

    files = cards.strategy_files(strategy_ref)
    if not files:
        raise ValueError(
            f"v2 代码指纹闭包为空（strategy_ref={strategy_ref!r}）——"
            "身份必须可复算，拒绝")
    root = _project_root()
    return {(_rel_posix_key(p, root)): normalized_text_sha256(p)
            for p in sorted(files, key=lambda p: p.as_posix())}


def strategy_sha_v2(strategy_ref: str) -> str:
    """入口模块的 v2 文本哈希——fit 的 ``__fit__.strategy_sha`` 缺省同款
    算法（``LevelDecisionV2._default_strategy_sha``），供装载侧复算核对。"""
    entry = strategy_entry_key(strategy_ref)
    p = Path(entry)
    return normalized_text_sha256(p if p.is_absolute()
                                  else _project_root() / entry)


def _canonical(obj) -> str:
    """规范化序列化（键排序、无冗余空白；与 gate 的 v1 同规则）。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def _require_nonempty_str(value, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"v2 实验指纹组件缺失：{name} 必须是非空字符串"
                         f"（收到 {value!r}）")
    return value


def _require_mapping(value, name: str, *, allow_empty: bool = False) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"v2 实验指纹组件缺失：{name} 必须是字典"
                         f"（收到 {type(value).__name__}）")
    if not allow_empty and not value:
        raise ValueError(f"v2 实验指纹组件缺失：{name} 不能为空字典——"
                         "空内容不构成身份")
    return value


def experiment_fingerprint_v2(*, strategy_ref: str, card: str,
                              model_dict: dict, bars_meta: dict,
                              cost_version: str, sessions_sha: str,
                              params: dict, features,
                              evaluator_sha: str | None = None,
                              code_files: dict | None = None) -> dict:
    """v2 实验指纹（六维同 v1 语义；code 维走 v2 推导）→
    ``{"run_id", "sha256", "components"}``。

    六个显式组件（任何一个变化 → sha256 变）：
    - **code**：推导版本标记 + 策略引用 + 卡号 + 入口模块键 + 闭包文件集
      （v2 文本哈希、仓库相对 POSIX 键；``code_files`` 显式传入时用它——
      供临时根/重放侧复算，缺省经 :func:`code_files_v2` 活算）；
    - **data**：bars_meta 原样规范化；
    - **params**：运行参数 + 冻结模型（模型即参数维）；
    - **features**：排序后的特征名列表；
    - **cost**：cost_version + sessions_sha；
    - **evaluator**：evaluator_sha（None = 显式未绑定，不冒充覆盖）。

    必填组件缺失 / 闭包为空 / 闭包缺入口模块 → ValueError（fail-closed）。
    sha256 = components 规范化 JSON 的 SHA-256；run_id = 前 16 位 hex。
    """
    strategy_ref = _require_nonempty_str(strategy_ref, "code.strategy_ref")
    card = _require_nonempty_str(card, "code.card")
    bars_meta = _require_mapping(bars_meta, "data.bars_meta")
    params = _require_mapping(params, "params.params")
    _require_mapping(model_dict, "params.model_dict")
    cost_version = _require_nonempty_str(cost_version, "cost.cost_version")
    sessions_sha = _require_nonempty_str(sessions_sha, "cost.sessions_sha")
    if features is None:
        raise ValueError("v2 实验指纹组件缺失：features 不能为 None")
    feats = list(features)
    if not feats:
        raise ValueError("v2 实验指纹组件缺失：features 不能为空")
    for f in feats:
        if not isinstance(f, str) or not f.strip():
            raise ValueError(f"features 元素必须是非空字符串，收到 {f!r}")

    if code_files is not None:
        files = dict(code_files)
    else:
        files = code_files_v2(strategy_ref)
    if not files:
        raise ValueError(
            f"v2 代码指纹闭包为空（strategy_ref={strategy_ref!r}）——拒绝")
    entry = strategy_entry_key(strategy_ref)
    if entry not in files:
        raise ValueError(
            f"v2 闭包缺少策略类定义模块 {entry!r}——入口身份无从绑定，拒绝")

    if evaluator_sha is None:
        evaluator = {"sha": None, "bound": False,
                     "note": "评估代码未绑定（evaluator_sha=None；缺失必须"
                             "可见，不冒充覆盖）"}
    else:
        evaluator = {"sha": _require_nonempty_str(evaluator_sha,
                                                  "evaluator.evaluator_sha"),
                     "bound": True}

    components = {
        "code": {
            "files_version": FILES_VERSION_V2,
            "strategy_ref": strategy_ref,
            "card": card,
            "entry_file": entry,
            "files": files,
            "closure_note": "闭包经 cards.strategy_files 解析；v2 文本哈希"
                            "（UTF-8、CRLF/CR→LF）、键为仓库相对 POSIX 路径",
        },
        "data": dict(bars_meta),
        "params": {"params": dict(params), "model": dict(model_dict)},
        "features": sorted(feats),
        "cost": {"cost_version": cost_version, "sessions_sha": sessions_sha},
        "evaluator": evaluator,
    }
    sha256 = hashlib.sha256(_canonical(components).encode("utf-8")).hexdigest()
    return {"run_id": sha256[:16], "sha256": sha256,
            "components": components}


def verify_strategy_sha_v2(*, model: dict, strategy_ref: str,
                           fit_params: dict | None = None,
                           code_files: dict | None = None) -> dict:
    """v2 装载/重放的 strategy_sha 三处核对（12-01 裁决第 10 项）。

    1. 闭包中**策略类定义模块那一项**（入口项，经 :func:`strategy_entry_key`
       定位、:func:`normalized_text_sha256` 复算——``code_files`` 显式传入
       时以传入集为准，供临时根/重放侧复算）；
    2. ``model["strategy_sha"]`` 必须等于入口项；
    3. ``fit_params["__fit__"]["strategy_sha"]`` 显式传入时复算核对（None
       或缺失 = fit 走了类缺省，只受 2 约束）。

    另核 ``model["strategy_ref"]``（给了且不符即拒——错策略）。返回
    ``{"entry_file", "strategy_sha", "files", "files_version"}``。
    闭包为空 / 缺入口模块 / 任一处不符 → ValueError（fail-closed）。
    """
    if not isinstance(model, dict):
        raise ValueError("v2 模型须为 JSON 对象")
    ref = model.get("strategy_ref")
    if ref is not None and ref != strategy_ref:
        raise ValueError(
            f"模型 strategy_ref={ref!r} 与装载策略 {strategy_ref!r} 不一致"
            "——错策略拒载（fail-closed）")
    files = dict(code_files) if code_files is not None \
        else code_files_v2(strategy_ref)
    if not files:
        raise ValueError(
            f"v2 代码指纹闭包为空（strategy_ref={strategy_ref!r}）——"
            "闭包缺失，拒载")
    entry = strategy_entry_key(strategy_ref)
    if entry not in files:
        raise ValueError(
            f"v2 闭包缺少策略类定义模块 {entry!r}——闭包缺失，拒载"
            "（rehash 也不能弥补缺失的闭包）")
    entry_sha = files[entry]
    claimed = model.get("strategy_sha")
    if claimed != entry_sha:
        raise ValueError(
            f"model.strategy_sha={claimed!r} 与闭包入口项 {entry!r} 的 v2 "
            f"文本哈希 {entry_sha!r} 不符——入口哈希不符，拒载"
            "（12-01 裁决第 10 项：strategy_sha 必须等于闭包中策略类定义"
            "模块那一项）")
    if fit_params is not None:
        meta = fit_params.get("__fit__") or {}
        if not isinstance(meta, dict):
            raise ValueError("__fit__ 须为 dict")
        explicit = meta.get("strategy_sha")
        if explicit is not None and explicit != entry_sha:
            raise ValueError(
                f"显式 __fit__.strategy_sha={explicit!r} 复算不符（入口 "
                f"{entry!r} 的 v2 文本哈希为 {entry_sha!r}）——拒载")
    return {"entry_file": entry, "strategy_sha": entry_sha,
            "files": dict(files), "files_version": FILES_VERSION_V2}
