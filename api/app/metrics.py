import numpy as np
import pandas as pd

TRD = 252  # 交易日常數

def cagr(nav: pd.Series) -> float:
    """年化複合成長率"""
    nav = nav.dropna()
    if len(nav) < 2:
        return np.nan
    yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    if yrs <= 0 or nav.iloc[0] <= 0:
        return np.nan
    return float((nav.iloc[-1] / nav.iloc[0]) ** (1/yrs) - 1)

def ann_vol(ret: pd.Series) -> float:
    """年化波動度"""
    return float(ret.std(ddof=0) * np.sqrt(TRD))

def sharpe(ret: pd.Series, rf: float = 0.0) -> float:
    """Sharpe Ratio"""
    mu = ret.mean() - rf/TRD
    sd = ret.std(ddof=0)
    if sd == 0 or np.isnan(sd):
        return np.nan
    return float(mu / sd * np.sqrt(TRD))

def sortino(ret: pd.Series, rf: float = 0.0) -> float:
    """Sortino Ratio（只考慮下行風險）"""
    dn = ret.copy()
    dn[dn > 0] = 0
    sd = dn.std(ddof=0)
    mu = ret.mean() - rf/TRD
    if sd == 0 or np.isnan(sd):
        return np.nan
    return float(mu / sd * np.sqrt(TRD))

def max_dd(nav: pd.Series) -> float:
    """最大回撤"""
    nav = nav.dropna()
    if nav.empty:
        return np.nan
    return float((nav / nav.cummax() - 1).min())

def beta(asset_ret: pd.Series, mkt_ret: pd.Series) -> float:
    """Beta（相對基準）"""
    df = pd.concat([asset_ret, mkt_ret], axis=1).dropna()
    if df.empty:
        return np.nan
    cov = np.cov(df.iloc[:,0], df.iloc[:,1])[0,1]
    var = np.var(df.iloc[:,1])
    if var == 0:
        return np.nan
    return float(cov / var)
