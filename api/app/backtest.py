import pandas as pd
import numpy as np
from .metrics import cagr, ann_vol, sharpe, sortino, max_dd

def equal_weight(prices: pd.DataFrame, rebalance: str = "M") -> pd.Series:
    """等權組合回測（月度再平衡）

    Args:
        prices: 各基金的價格 DataFrame（columns=symbols）
        rebalance: 再平衡頻率（"M"=月度, "Q"=季度）

    Returns:
        pd.Series: 組合淨值曲線
    """
    nav = prices.dropna(how="all").sort_index()

    # 初始化權重 DataFrame
    weights = pd.DataFrame(index=nav.index, columns=nav.columns, dtype=float)

    # 按再平衡頻率分組
    for _, grp in nav.groupby(pd.Grouper(freq=rebalance)):
        if grp.empty:
            continue

        # 找出該期有資料的基金
        cols = grp.columns[grp.iloc[0].notna()]
        if len(cols) == 0:
            continue

        # 等權配置（1/N）
        weights.loc[grp.index, cols] = 1.0 / len(cols)

    # Forward fill 權重（再平衡點之間保持不變）
    weights = weights.ffill().fillna(0.0)

    # 計算報酬
    ret = nav.pct_change().fillna(0.0)

    # 組合報酬 = 各基金報酬的加權和
    port_ret = (weights * ret).sum(axis=1)

    # 累積淨值曲線（起始值為 1.0）
    curve = (1 + port_ret).cumprod()
    curve.name = "portfolio"

    return curve

def summary(nav: pd.Series) -> dict:
    """計算組合的績效摘要

    Returns:
        dict: 包含 CAGR, AnnVol, Sharpe, Sortino, MaxDD
    """
    r = nav.pct_change().dropna()

    return {
        "CAGR": float(cagr(nav)),
        "AnnVol": float(ann_vol(r)),
        "Sharpe": float(sharpe(r)),
        "Sortino": float(sortino(r)),
        "MaxDD": float(max_dd(nav))
    }
