"""B2 迭代线的状态预测器：把每个时点的市场分到一个状态（只用已收盘 bar）。

接口（RegimeModel）——首轮只有规则式实现；机器学习分类器不做，接口给它留着：

    name: str                    模型名（进台账的配置哈希）
    states: tuple[str, ...]      状态标签表；labels() 返回的整数是它的下标
    fittable: bool               规则式为 False；会拟合的实现必须声明 True
    fit(bars, feats, *, train_end) -> self
                                 规则式无可拟合参数：原样返回 self；fittable=True
                                 的实现**必须**拿到 train_end（None 即拒绝——评审
                                 S8：没有约束的 fit 等于允许全样本拟合），且只能
                                 用 time < train_end 的 bar（铁律 21）
    labels(bars, feats) -> Series[int8]
                                 t 时刻的状态 = 看 t 及之前已收盘 bar 的判定；
                                 -1 = 预热不足、不出标签

状态在 bar t 收盘时确定，用于 t 收盘的决策，成交发生在 t+1 开盘（A 层引擎的
"下一根 bar 开盘成交"），所以标签本身不需要再平移。

**首轮预注册的路由状态（裁决三 G）**：``Er24Regime``——见类文档。

探索阶段（aee36de 的第一轮，既往暴露）用过的四个规则式模型，阈值是当时看策略
结果之前定死的，保留只为复现那份探索，**未预注册不得在真实历史上再跑**：
- S1_adx_ma  ：高波动 = vol_rank ≥ 0.80（覆盖）；否则 ADX ≥ 25 且 close > SMA200
               → 趋势向上，ADX ≥ 25 且 close < SMA200 → 趋势向下；其余震荡；
- S2_vr_spike：高波动 = atr14/atr100 ≥ 1.5（波动尖峰）；否则（vr24 ≥ 1.05 或
               acf1 ≥ 0.05）且 ret100 > 0 → 趋势向上、< 0 → 趋势向下；其余震荡；
- S3_ma_slope：三个状态，没有高波动——close > SMA200 且 sma50 的 24 根斜率 > 0
               → 趋势向上，对称地趋势向下；其余震荡；
- S0_none    ：只有一个状态（对照）。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

STATES4 = ("trend_up", "trend_down", "range", "high_vol")
STATES3 = ("trend_up", "trend_down", "range")
STATES_ROUTE = ("trend_long", "trend_short", "range", "flat")
UNLABELED = -1


class RegimeModel:
    """状态预测器接口（文档用；运行时按 duck typing 调用）。"""

    name: str = ""
    states: tuple[str, ...] = ()
    fittable: bool = False

    def fit(self, bars: pd.DataFrame, feats: pd.DataFrame, *, train_end):
        if self.fittable:
            if train_end is None:
                raise ValueError(
                    f"{type(self).__name__} 是可拟合的状态模型：fit 必须给出 "
                    "train_end（铁律 21：只能用训练窗拟合）——拒绝")
            raise NotImplementedError(
                f"{type(self).__name__} 声明了 fittable=True 但没有实现 fit")
        return self

    def labels(self, bars: pd.DataFrame, feats: pd.DataFrame) -> pd.Series:
        raise NotImplementedError

    def describe(self) -> dict:
        return {"name": self.name, "states": list(self.states)}


def _codes(index, valid: pd.Series, default: int, *ordered) -> pd.Series:
    """状态码：全部先置 default，再按 ordered（(状态码, 掩码) 的序列，后写的
    覆盖先写的——所以覆盖型状态放在最后）；valid 为 False 处 → UNLABELED。"""
    code = np.full(len(index), int(default), dtype=np.int64)
    for k, mask in ordered:
        code[mask.fillna(False).to_numpy(dtype=bool)] = int(k)
    code[~valid.fillna(False).to_numpy(dtype=bool)] = UNLABELED
    return pd.Series(code.astype("int8"), index=index)


@dataclass(frozen=True)
class AdxMaRegime(RegimeModel):
    """S1：ADX + 均线方向，高波动按波动百分位覆盖。"""

    adx_min: float = 25.0
    vol_rank_min: float = 0.80
    name: str = "S1_adx_ma"
    states: tuple[str, ...] = STATES4

    def labels(self, bars, feats):
        valid = feats["adx14"].notna() & feats["dist_sma200"].notna() \
            & feats["vol_rank"].notna()
        return _codes(
            feats.index, valid, 2,
            (0, (feats["adx14"] >= self.adx_min) & (feats["dist_sma200"] > 0)),
            (1, (feats["adx14"] >= self.adx_min) & (feats["dist_sma200"] < 0)),
            (3, feats["vol_rank"] >= self.vol_rank_min))

    def describe(self) -> dict:
        return {**super().describe(), "adx_min": self.adx_min,
                "vol_rank_min": self.vol_rank_min}


@dataclass(frozen=True)
class VrSpikeRegime(RegimeModel):
    """S2：方差比 / 自相关判趋势，收益符号判方向，波动尖峰判高波动。"""

    vr_min: float = 1.05
    acf_min: float = 0.05
    spike: float = 1.5
    name: str = "S2_vr_spike"
    states: tuple[str, ...] = STATES4

    def labels(self, bars, feats):
        trending = (feats["vr24"] >= self.vr_min) | (feats["acf1"] >= self.acf_min)
        valid = feats["vr24"].notna() & feats["ret100"].notna() \
            & feats["atr_ratio"].notna()
        return _codes(
            feats.index, valid, 2,
            (0, trending & (feats["ret100"] > 0)),
            (1, trending & (feats["ret100"] < 0)),
            (3, feats["atr_ratio"] >= self.spike))

    def describe(self) -> dict:
        return {**super().describe(), "vr_min": self.vr_min, "acf_min": self.acf_min,
                "spike": self.spike}


@dataclass(frozen=True)
class MaSlopeRegime(RegimeModel):
    """S3：均线位置 + 斜率，三个状态（没有高波动）。"""

    name: str = "S3_ma_slope"
    states: tuple[str, ...] = STATES3

    def labels(self, bars, feats):
        valid = feats["dist_sma200"].notna() & feats["slope24"].notna()
        return _codes(
            feats.index, valid, 2,
            (0, (feats["dist_sma200"] > 0) & (feats["slope24"] > 0)),
            (1, (feats["dist_sma200"] < 0) & (feats["slope24"] < 0)))

    def describe(self) -> dict:
        return dict(super().describe())


@dataclass(frozen=True)
class SingleRegime(RegimeModel):
    """S0：单一状态（对照）。"""

    name: str = "S0_none"
    states: tuple[str, ...] = ("all",)

    def labels(self, bars, feats):
        return pd.Series(np.zeros(len(feats), dtype="int8"), index=feats.index)


RULE_REGIMES = (AdxMaRegime, VrSpikeRegime, MaSlopeRegime, SingleRegime)


@dataclass(frozen=True)
class Er24Regime(RegimeModel):
    """**首轮预注册的路由状态**（裁决三 G）。

    趋势强度 = 最近 24 根收盘的效率比 er24 = |c_t − c_{t−24}| ÷ Σ|Δc|，方向取
    c_t − c_{t−24} 的符号。
    - er24 ≥ threshold → 同方向趋势：trend_long（符号为正）/ trend_short（为负）；
      首规格 threshold = 0.35，唯一允许的改进规格 0.50；
    - 其余 → range（震荡）；
    - 24 根与 120 根小时收益波动率之比 ≥ vol_ratio_max（1.5）→ flat（空仓，
      覆盖以上两条）；预热不足或分母为零（特征为 NaN）也 → flat。
    标签在 t 收盘确定，最早 t+1 开盘成交。这里不拟合任何概率。"""

    threshold: float = 0.35
    vol_ratio_max: float = 1.5
    name: str = "ER24"
    states: tuple[str, ...] = STATES_ROUTE

    def labels(self, bars, feats):
        er, chg, vr = feats["er24"], feats["chg24"], feats["vol_ratio"]
        flat = (vr >= self.vol_ratio_max) | vr.isna() | er.isna() | chg.isna()
        trend = er >= self.threshold
        everything = pd.Series(True, index=feats.index)
        return _codes(feats.index, everything, 2,
                      (0, trend & (chg > 0)),
                      (1, trend & (chg < 0)),
                      (3, flat))

    def describe(self) -> dict:
        return {**super().describe(), "er_n": 24, "vol_fast": 24, "vol_slow": 120,
                "threshold": self.threshold, "vol_ratio_max": self.vol_ratio_max}


def occupancy_profile(labels: pd.Series, states: tuple[str, ...]) -> dict:
    """只用标签的画像（不看价格）：各状态占比、切换次数、每 bar 切换率、
    各状态平均持续 bar 数、转移次数矩阵。裁决三 G 要求"各状态占比与换手"。"""
    lab = labels.to_numpy()
    valid = lab >= 0
    counts = np.bincount(lab[valid], minlength=len(states))
    total = int(counts.sum())
    both = valid[1:] & valid[:-1]
    switches = int((both & (lab[1:] != lab[:-1])).sum())
    trans = np.zeros((len(states), len(states)), dtype=np.int64)
    np.add.at(trans, (lab[:-1][both], lab[1:][both]), 1)
    runs: list[list[int]] = [[] for _ in range(len(states))]
    start = None
    for i in range(len(lab)):
        if not valid[i]:
            if start is not None:
                runs[lab[start]].append(i - start)
                start = None
            continue
        if start is None or lab[i] != lab[start]:
            if start is not None:
                runs[lab[start]].append(i - start)
            start = i
    if start is not None:
        runs[lab[start]].append(len(lab) - start)
    return {"n_bars": int(len(lab)), "n_labeled": total,
            "occupancy": {s: (float(counts[k] / total) if total else 0.0)
                          for k, s in enumerate(states)},
            "avg_run_bars": {s: (float(np.mean(runs[k])) if runs[k] else None)
                             for k, s in enumerate(states)},
            "switches": switches,
            "switch_rate": (float(switches / both.sum()) if both.sum() else None),
            "transitions": {a: {b: int(trans[i, j]) for j, b in enumerate(states)}
                            for i, a in enumerate(states)}}


def regime_diagnostics(labels: pd.Series, states: tuple[str, ...],
                       bars: pd.DataFrame, *, horizon: int = 24) -> dict:
    """状态画像：占比、切换频率、平均持续长度，以及**描述性**的前瞻统计
    （h 根之后的收益均值/标准差/绝对值均值——用到 t 之后的价格，只用于回答
    "状态把市场分成了什么样"，不进任何选择规则；开发段上的数字属样本内）。"""
    lab = labels.to_numpy()
    n_states = len(states)
    valid = lab >= 0
    counts = np.bincount(lab[valid], minlength=n_states)
    total = int(counts.sum())
    out: dict = {"n_bars": int(len(lab)), "n_labeled": total,
                 "unlabeled_share": float(1.0 - total / len(lab)) if len(lab) else None,
                 "occupancy": {}, "avg_run_bars": {}, "switches": 0,
                 "switch_rate": None, "transitions": {}, "forward": {}}
    both = valid[1:] & valid[:-1]
    same = both & (lab[1:] == lab[:-1])
    out["switches"] = int((both & ~same).sum())
    out["switch_rate"] = (float(out["switches"] / both.sum())
                          if both.sum() else None)
    trans = np.zeros((n_states, n_states), dtype=np.int64)
    np.add.at(trans, (lab[:-1][both], lab[1:][both]), 1)
    run_len: list[list[int]] = [[] for _ in range(n_states)]
    start = None
    for i in range(len(lab)):
        if not valid[i]:
            if start is not None:
                run_len[lab[start]].append(i - start)
                start = None
            continue
        if start is None or lab[i] != lab[start]:
            if start is not None:
                run_len[lab[start]].append(i - start)
            start = i
    if start is not None:
        run_len[lab[start]].append(len(lab) - start)
    logc = np.log(bars["close"].astype("float64").to_numpy())
    fwd = np.full(len(logc), np.nan)
    fwd[:-horizon] = logc[horizon:] - logc[:-horizon]
    for k, name in enumerate(states):
        sel = valid & (lab == k)
        out["occupancy"][name] = float(counts[k] / total) if total else 0.0
        runs = run_len[k]
        out["avg_run_bars"][name] = (float(np.mean(runs)) if runs else None)
        out["transitions"][name] = {
            states[j]: (float(trans[k, j] / trans[k].sum()) if trans[k].sum() else 0.0)
            for j in range(n_states)}
        f = fwd[sel]
        f = f[~np.isnan(f)]
        out["forward"][name] = {
            "n": int(f.size),
            "mean": float(f.mean()) if f.size else None,
            "std": float(f.std(ddof=1)) if f.size > 1 else None,
            "mean_abs": float(np.abs(f).mean()) if f.size else None}
    return out
