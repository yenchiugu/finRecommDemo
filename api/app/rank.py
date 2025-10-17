import numpy as np
import pandas as pd
from .metrics import cagr, ann_vol, sharpe, sortino, max_dd, beta

def indicators(nav: pd.Series, mkt: pd.Series | None = None) -> dict:
    """計算單一基金的所有指標

    Args:
        nav: 基金淨值序列
        mkt: 市場基準淨值（可選，用於計算 Beta）

    Returns:
        dict: 包含 Perf, CAGR, Vol, Sharpe, Sortino, MaxDD, Beta
    """
    ret = nav.pct_change().dropna()
    met = {}

    # 總報酬
    if len(nav.dropna()) > 1:
        met["Perf"] = float(nav.dropna().iloc[-1] / nav.dropna().iloc[0] - 1)
    else:
        met["Perf"] = np.nan

    # 各項指標
    met["CAGR"] = float(cagr(nav))
    met["Vol"] = float(ann_vol(ret))
    met["Sharpe"] = float(sharpe(ret))
    met["Sortino"] = float(sortino(ret))
    met["MaxDD"] = float(max_dd(nav))

    # Beta（可選）
    if mkt is not None:
        met["Beta"] = float(beta(ret, mkt.pct_change().dropna()))

    return met

def score_table(rows: list[dict]) -> pd.DataFrame:
    """多指標 z-score 加權排序

    Args:
        rows: 各基金的指標資料（list of dict）

    Returns:
        pd.DataFrame: 排序後的結果（依 Score 降序）
    """
    df = pd.DataFrame(rows)

    # 計算 z-score（標準化）
    for col in ["Sharpe", "Sortino", "CAGR", "Perf", "Vol", "MaxDD"]:
        if col in df.columns:
            mu = df[col].mean()
            sd = df[col].std(ddof=0) or 1.0  # 避免除以零
            df[f"z_{col}"] = (df[col] - mu) / sd

    # 加權計算總分
    # 正向指標：Sharpe(0.35), Sortino(0.25), CAGR(0.15), Perf(0.15)
    # 負向指標：Vol(-0.05), MaxDD(-0.05)
    df["Score"] = (
        0.35 * df.get("z_Sharpe", 0) +
        0.25 * df.get("z_Sortino", 0) +
        0.15 * df.get("z_CAGR", 0) +
        0.15 * df.get("z_Perf", 0) -
        0.05 * df.get("z_Vol", 0) -
        0.05 * df.get("z_MaxDD", 0).abs()
    )

    return df.sort_values("Score", ascending=False)
