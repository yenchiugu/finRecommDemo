from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from datetime import datetime, timedelta
from dateutil import tz
import pandas as pd
import numpy as np
import os

from .risk import RiskAnswer, calc_score
from .data import load_universe, fetch_nav, TAIPEI
from .rank import indicators, score_table
from .backtest import equal_weight, summary

app = FastAPI(title="Fund Recommender API", version="1.0.0")

# 環境變數：universe.csv 路徑
UNIVERSE = os.environ.get("UNIVERSE_PATH",
                          os.path.join(os.path.dirname(__file__), "../data/universe.csv"))

# === Request Models ===

class TopReq(BaseModel):
    """取得表現最佳的基金"""
    window: str = "1y"        # 時間窗口（6m, 1y, 3y）
    n: int = 50               # 回傳數量
    currency: str | None = None  # 幣別過濾

class RecoReq(BaseModel):
    """個人化推薦"""
    answers: RiskAnswer       # 問卷答案
    n: int = 8                # 推薦數量
    window: str = "1y"        # 推薦窗口
    rebalance: str = "M"      # 再平衡頻率
    currency: str | None = None   # 幣別過濾
    benchmark: str | None = None  # 基準（計算 Beta 用）

# === Helper Functions ===

def parse_window(w: str) -> timedelta:
    """解析時間窗口字串"""
    w = w.lower()
    if w.endswith("m"):
        return timedelta(days=30 * int(w[:-1]))
    if w.endswith("y"):
        return timedelta(days=365 * int(w[:-1]))
    raise HTTPException(400, "window 格式錯誤，需為 '6m'/'1y'/'3y' 等")

# === API Endpoints ===

@app.post("/risk/score")
def risk_score(ans: RiskAnswer):
    """計算風險分數與風險帶"""
    return calc_score(ans)

@app.post("/funds/top")
def funds_top(req: TopReq):
    """取得表現最佳的基金（依報酬率排序）"""
    uni = load_universe(UNIVERSE)
    if req.currency:
        uni = uni[uni.currency.str.upper() == req.currency.upper()]
    if uni.empty:
        raise HTTPException(400, "universe 為空（可能幣別過濾後無資料）")

    end = datetime.now(tz=TAIPEI)
    start = end - parse_window(req.window)

    rows = []
    for sym, name in uni[["symbol", "name"]].itertuples(index=False):
        nav = fetch_nav(sym, start, end)
        if nav.empty or len(nav.dropna()) < 30:
            continue
        perf = float(nav.dropna().iloc[-1] / nav.dropna().iloc[0] - 1)
        rows.append({"symbol": sym, "name": name, "Perf": perf})

    if not rows:
        raise HTTPException(500, "無法取得任何基金資料")

    df = pd.DataFrame(rows).sort_values("Perf", ascending=False).head(req.n)
    return df.to_dict("records")

@app.post("/recommend")
def recommend(req: RecoReq):
    """個人化推薦（含回測）"""
    uni = load_universe(UNIVERSE)
    if req.currency:
        uni = uni[uni.currency.str.upper() == req.currency.upper()]
    if uni.empty:
        raise HTTPException(400, "universe 為空")

    end = datetime.now(tz=TAIPEI)
    start = end - parse_window(req.window)

    rp = calc_score(req.answers)
    vmin, vmax = rp.target_vol

    pool = funds_top(TopReq(window=req.window, n=max(200, req.n * 12), currency=req.currency))

    mkt = None
    if req.benchmark:
        mkt = fetch_nav(req.benchmark, end - parse_window("3y"), end)

    rows = []
    for r in pool:
        nav = fetch_nav(r["symbol"], end - parse_window("3y"), end)
        if nav.empty:
            continue
        ind = indicators(nav, mkt)
        if np.isnan(ind.get("Vol", np.nan)):
            continue
        if not (vmin <= ind["Vol"] <= vmax):
            continue
        rows.append({**r, **ind, "nav": nav})

    if not rows:
        raise HTTPException(404, "無符合風險帶的標的（試著放寬範圍或增加 universe）")

    df = score_table([{k: v for k, v in x.items() if k != "nav"} for x in rows])
    df = df.head(req.n)

    chosen = df["symbol"].tolist()
    prices = pd.concat([next(x["nav"] for x in rows if x["symbol"] == s) for s in chosen], axis=1)
    prices.columns = chosen

    equity = equal_weight(prices, rebalance=req.rebalance)

    return {
        "risk_profile": rp.dict(),
        "selected": df.to_dict("records"),
        "portfolio_metrics": summary(equity),
        "equity_curve_monthly": [
            {"date": d.strftime("%Y-%m-%d"), "nav": float(v)}
            for d, v in equity.resample("M").last().items()
        ]
    }
