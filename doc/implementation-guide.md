# 基金推薦系統 - 工程師實作指南

> **目標**：用最少的程式碼，在 1-2 天內完成一個可 demo 的 MVP。
> **原則**：能跑 > 完美。先求有，再求好。

---

## 0. MVP 範圍

### 包含什麼
- ✅ 3 個 API 端點：`/risk/score`, `/funds/top`, `/recommend`
- ✅ 5 個核心模組：metrics, data, risk, rank, backtest
- ✅ 20 檔美股 ETF 作為測試資料
- ✅ 基本的風險評分與基金推薦邏輯
- ✅ 使用 FastAPI 的 `/docs` 介面測試

### 不包含什麼
- ❌ 前端（先用 /docs）
- ❌ Redis 快取
- ❌ 資料庫（PostgreSQL/TimescaleDB）
- ❌ 排程系統（Celery/RQ）
- ❌ Docker Compose
- ❌ 多幣別支援（只做 USD）
- ❌ 使用者認證
- ❌ Gate 邏輯（流動性閥、預備金閥等）
- ❌ Parquet 快取
- ❌ 單元測試（先手動測試）

---

## 1. 環境設置（一次性）

```bash
# 確認在專案根目錄
cd D:/prj/finRecomm

# 建立 Python 虛擬環境
python -m venv .venv

# 啟動虛擬環境
# PowerShell:
.\.venv\Scripts\Activate.ps1
# 或 CMD:
.venv\Scripts\activate.bat

# 建立 api 目錄結構（PowerShell）
New-Item -ItemType Directory -Force -Path api/app
New-Item -ItemType Directory -Force -Path api/data

# 建立 requirements.txt
echo fastapi > api/requirements.txt
echo uvicorn[standard] >> api/requirements.txt
echo pandas >> api/requirements.txt
echo numpy >> api/requirements.txt
echo yfinance >> api/requirements.txt
echo pydantic >> api/requirements.txt
echo python-dateutil >> api/requirements.txt

# 安裝依賴
pip install -r api/requirements.txt

# 驗證安裝
python -c "import fastapi, pandas, yfinance; print('OK')"
```

**預期輸出**：`OK`

---

## 2. 核心概念速覽

### 系統流程
```
使用者填寫問卷（5個維度，0-4分）
    ↓
計算風險分數（0-100）→ 風險帶（Conservative/Balanced/Growth/Aggressive）
    ↓
從 universe.csv 抓取基金資料（yfinance）
    ↓
計算各基金指標（Sharpe, Sortino, CAGR, Vol, MaxDD）
    ↓
過濾：只保留波動度在風險帶範圍內的基金
    ↓
排序：使用 z-score 加權（Sharpe 權重最高）
    ↓
回測：等權配置前 N 檔，月度再平衡
    ↓
回傳：推薦清單 + 組合績效曲線
```

### 關鍵公式
- **風險分數**：`horizon*6 + loss*8 + income*4 + knowledge*5 + (4-urgency)*5`
- **風險帶**：Conservative (0-8% 波動)、Balanced (8-12%)、Growth (12-18%)、Aggressive (>18%)
- **排序權重**：`0.35*Sharpe + 0.25*Sortino + 0.15*CAGR + 0.15*Perf - 0.05*Vol - 0.05*|MaxDD|`

---

## 3. 實作步驟

### Step 1: `api/app/metrics.py` - 財務指標計算

**目的**：計算 CAGR, Sharpe, Sortino, Volatility, MaxDD, Beta

**程式碼**：
```python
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
```

**驗證**：
```python
# 測試用例
test_nav = pd.Series([100, 102, 101, 105, 110],
                     index=pd.date_range('2023-01-01', periods=5))
print(f"CAGR: {cagr(test_nav):.2%}")  # 應該是正值
print(f"MaxDD: {max_dd(test_nav):.2%}")  # 應該是負值

test_ret = test_nav.pct_change().dropna()
print(f"Sharpe: {sharpe(test_ret):.2f}")  # 應該是合理數值
```

**常見錯誤**：
- ❌ 忘記 `.dropna()`，導致 NaN 傳播
- ❌ 回傳 `numpy.float64` 而非 `float`，導致 JSON 序列化失敗
- ❌ 除以零沒處理

---

### Step 2: `api/app/data.py` - 資料抓取

**目的**：從 Yahoo Finance 抓取基金淨值資料

**程式碼**：
```python
import pandas as pd
import yfinance as yf
from datetime import datetime, timezone
from dateutil import tz

TAIPEI = tz.gettz("Asia/Taipei")

def load_universe(path: str) -> pd.DataFrame:
    """載入基金池"""
    return pd.read_csv(path)

def fetch_nav(symbol: str, start: datetime, end: datetime, interval: str = "1d") -> pd.Series:
    """抓取單一基金的淨值序列

    Args:
        symbol: Yahoo Finance 代碼（例如 VOO）
        start: 開始日期（需有 timezone）
        end: 結束日期（需有 timezone）
        interval: 資料頻率（預設日線）

    Returns:
        pd.Series: 淨值序列（索引為 Asia/Taipei 時區）
    """
    # 轉換為 UTC 字串（yfinance 要求）
    s_utc = start.astimezone(timezone.utc).strftime("%Y-%m-%d")
    e_utc = end.astimezone(timezone.utc).strftime("%Y-%m-%d")

    # 下載資料（關閉進度條避免干擾）
    df = yf.download(symbol, start=s_utc, end=e_utc,
                     interval=interval, progress=False, threads=False)

    if df is None or df.empty:
        return pd.Series(dtype=float)

    # 取得調整後收盤價
    s = df.get("Adj Close", df.get("Close")).copy()

    # 轉換時區：UTC → Asia/Taipei
    s.index = pd.to_datetime(s.index).tz_localize("UTC").tz_convert(TAIPEI)
    s.name = symbol

    return s
```

**驗證**：
```python
from datetime import datetime, timedelta

end = datetime.now(tz=TAIPEI)
start = end - timedelta(days=30)

nav = fetch_nav("VOO", start, end)
print(f"資料點數: {len(nav)}")  # 應該有 20-30 個點
print(f"時區: {nav.index[0].tz}")  # 應該顯示 Asia/Taipei
print(f"最新價格: {nav.iloc[-1]:.2f}")  # 應該是合理的價格
```

**常見錯誤**：
- ❌ 時區混亂（UTC vs Taipei）
- ❌ symbol 格式錯誤（台股要加 .TW，例如 0050.TW）
- ❌ 網路問題導致下載失敗，沒檢查 empty

---

### Step 3: `api/app/risk.py` - 風險評分

**目的**：將問卷答案轉換為風險分數與風險帶

**程式碼**：
```python
from pydantic import BaseModel

class RiskAnswer(BaseModel):
    """風險問卷答案（5個維度，各 0-4 分）"""
    investing_horizon: int  # 投資期限（0=<1y, 4=>10y）
    loss_tolerance: int     # 損失容忍度（0=不能接受, 4=逢低加碼）
    income_stability: int   # 收入穩定度（0=波動大, 4=非常穩定）
    knowledge_level: int    # 知識水平（0=很少, 4=穩定實踐）
    goal_urgency: int       # 目標急迫度（0=很急, 4=不急）

class RiskProfile(BaseModel):
    """風險檔案"""
    score: int              # 風險分數（0-100）
    band: str               # 風險帶（conservative/balanced/growth/aggressive）
    target_vol: tuple       # 目標波動區間

def _score_to_band(score: int) -> RiskProfile:
    """將分數轉換為風險帶"""
    if score <= 25:
        return RiskProfile(score=score, band="conservative", target_vol=(0.0, 0.08))
    if score <= 50:
        return RiskProfile(score=score, band="balanced", target_vol=(0.08, 0.12))
    if score <= 75:
        return RiskProfile(score=score, band="growth", target_vol=(0.12, 0.18))
    return RiskProfile(score=score, band="aggressive", target_vol=(0.18, 1.0))

def calc_score(ans: RiskAnswer) -> RiskProfile:
    """計算風險分數

    公式：horizon*6 + loss*8 + income*4 + knowledge*5 + (4-urgency)*5
    總分範圍：0-100
    """
    s = (ans.investing_horizon * 6 +
         ans.loss_tolerance * 8 +
         ans.income_stability * 4 +
         ans.knowledge_level * 5 +
         (4 - ans.goal_urgency) * 5)

    # 限制在 0-100 範圍
    s = max(0, min(100, int(s)))

    return _score_to_band(s)
```

**驗證**：
```python
# 保守型測試
conservative = RiskAnswer(
    investing_horizon=0,  # <1年
    loss_tolerance=0,     # 不能接受損失
    income_stability=1,   # 收入波動
    knowledge_level=0,    # 知識少
    goal_urgency=0        # 很急
)
profile = calc_score(conservative)
print(f"{profile.band}: {profile.score}, 目標波動: {profile.target_vol}")
# 預期：conservative: 9, 目標波動: (0.0, 0.08)

# 積極型測試
aggressive = RiskAnswer(
    investing_horizon=4,  # >10年
    loss_tolerance=4,     # 逢低加碼
    income_stability=4,   # 收入穩定
    knowledge_level=4,    # 知識豐富
    goal_urgency=4        # 不急
)
profile = calc_score(aggressive)
print(f"{profile.band}: {profile.score}, 目標波動: {profile.target_vol}")
# 預期：aggressive: 100, 目標波動: (0.18, 1.0)
```

---

### Step 4: `api/app/rank.py` - 多指標排序

**目的**：計算各基金的指標並用 z-score 加權排序

**程式碼**：
```python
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
```

**驗證**：
```python
# 假設有 3 檔基金的指標
test_rows = [
    {"symbol": "A", "Sharpe": 1.5, "Sortino": 2.0, "CAGR": 0.12, "Perf": 0.15, "Vol": 0.10, "MaxDD": -0.15},
    {"symbol": "B", "Sharpe": 1.0, "Sortino": 1.5, "CAGR": 0.08, "Perf": 0.10, "Vol": 0.15, "MaxDD": -0.20},
    {"symbol": "C", "Sharpe": 2.0, "Sortino": 2.5, "CAGR": 0.15, "Perf": 0.20, "Vol": 0.12, "MaxDD": -0.10},
]

result = score_table(test_rows)
print(result[["symbol", "Sharpe", "Score"]].head())
# 預期：C 排第一（Sharpe 最高）
```

---

### Step 5: `api/app/backtest.py` - 組合回測

**目的**：等權配置 N 檔基金，月度再平衡

**程式碼**：
```python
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
```

**驗證**：
```python
# 假設有 2 檔基金的價格
dates = pd.date_range('2023-01-01', periods=60, freq='D')
test_prices = pd.DataFrame({
    'A': np.linspace(100, 110, 60),
    'B': np.linspace(100, 105, 60)
}, index=dates)

curve = equal_weight(test_prices, rebalance="M")
print(f"起始值: {curve.iloc[0]:.2f}")  # 應該是 1.0
print(f"最終值: {curve.iloc[-1]:.2f}")  # 應該 > 1.0

perf = summary(curve)
print(f"CAGR: {perf['CAGR']:.2%}")
```

---

### Step 6: `api/app/main.py` - API 整合

**目的**：整合所有模組，提供 3 個 API 端點

**程式碼**：
```python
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
    """解析時間窗口字串

    Args:
        w: 例如 "6m", "1y", "3y"

    Returns:
        timedelta
    """
    w = w.lower()
    if w.endswith("m"):
        return timedelta(days=30 * int(w[:-1]))
    if w.endswith("y"):
        return timedelta(days=365 * int(w[:-1]))
    raise HTTPException(400, "window 格式錯誤，需為 '6m'/'1y'/'3y' 等")

# === API Endpoints ===

@app.post("/risk/score")
def risk_score(ans: RiskAnswer):
    """計算風險分數與風險帶

    Example:
        POST /risk/score
        {
          "investing_horizon": 3,
          "loss_tolerance": 2,
          "income_stability": 3,
          "knowledge_level": 2,
          "goal_urgency": 1
        }
    """
    return calc_score(ans)

@app.post("/funds/top")
def funds_top(req: TopReq):
    """取得表現最佳的基金（依報酬率排序）

    Example:
        POST /funds/top
        {
          "window": "1y",
          "n": 20,
          "currency": "USD"
        }
    """
    # 載入 universe
    uni = load_universe(UNIVERSE)

    # 幣別過濾
    if req.currency:
        uni = uni[uni.currency.str.upper() == req.currency.upper()]

    if uni.empty:
        raise HTTPException(400, "universe 為空（可能幣別過濾後無資料）")

    # 計算時間範圍
    end = datetime.now(tz=TAIPEI)
    start = end - parse_window(req.window)

    # 抓取各基金資料並計算報酬
    rows = []
    for sym, name in uni[["symbol", "name"]].itertuples(index=False):
        nav = fetch_nav(sym, start, end)

        # 資料品質檢查
        if nav.empty or len(nav.dropna()) < 30:
            continue

        # 計算總報酬
        perf = float(nav.dropna().iloc[-1] / nav.dropna().iloc[0] - 1)
        rows.append({"symbol": sym, "name": name, "Perf": perf})

    if not rows:
        raise HTTPException(500, "無法取得任何基金資料")

    # 依報酬率降序排列
    df = pd.DataFrame(rows).sort_values("Perf", ascending=False).head(req.n)

    return df.to_dict("records")

@app.post("/recommend")
def recommend(req: RecoReq):
    """個人化推薦（含回測）

    Example:
        POST /recommend
        {
          "answers": {
            "investing_horizon": 3,
            "loss_tolerance": 2,
            "income_stability": 3,
            "knowledge_level": 2,
            "goal_urgency": 1
          },
          "n": 8,
          "window": "1y",
          "rebalance": "M",
          "currency": "USD"
        }
    """
    # 載入 universe
    uni = load_universe(UNIVERSE)

    # 幣別過濾
    if req.currency:
        uni = uni[uni.currency.str.upper() == req.currency.upper()]

    if uni.empty:
        raise HTTPException(400, "universe 為空")

    # 計算時間範圍
    end = datetime.now(tz=TAIPEI)
    start = end - parse_window(req.window)

    # 計算風險帶
    rp = calc_score(req.answers)
    vmin, vmax = rp.target_vol

    # Step 1: 先取較大的候選池（避免過濾後不足）
    pool = funds_top(TopReq(window=req.window, n=max(200, req.n * 12), currency=req.currency))

    # Step 2: 載入市場基準（用於計算 Beta）
    mkt = None
    if req.benchmark:
        mkt = fetch_nav(req.benchmark, end - parse_window("3y"), end)

    # Step 3: 計算指標 + 風險帶過濾
    rows = []
    for r in pool:
        # 使用較長窗口計算指標（更穩定）
        nav = fetch_nav(r["symbol"], end - parse_window("3y"), end)
        if nav.empty:
            continue

        # 計算所有指標
        ind = indicators(nav, mkt)

        # 過濾：波動度必須在風險帶範圍內
        if np.isnan(ind.get("Vol", np.nan)):
            continue
        if not (vmin <= ind["Vol"] <= vmax):
            continue

        rows.append({**r, **ind, "nav": nav})

    if not rows:
        raise HTTPException(404, "無符合風險帶的標的（試著放寬範圍或增加 universe）")

    # Step 4: z-score 加權排序
    df = score_table([{k: v for k, v in x.items() if k != "nav"} for x in rows])
    df = df.head(req.n)

    chosen = df["symbol"].tolist()

    # Step 5: 組合回測
    prices = pd.concat([next(x["nav"] for x in rows if x["symbol"] == s) for s in chosen], axis=1)
    prices.columns = chosen

    equity = equal_weight(prices, rebalance=req.rebalance)

    # Step 6: 回傳結果
    return {
        "risk_profile": rp.dict(),
        "selected": df.to_dict("records"),
        "portfolio_metrics": summary(equity),
        "equity_curve_monthly": [
            {"date": d.strftime("%Y-%m-%d"), "nav": float(v)}
            for d, v in equity.resample("M").last().items()
        ]
    }
```

**驗證**：略過，下一步會整合測試

---

### Step 7: `api/data/universe.csv` - 測試資料

**目的**：建立小型基金池（20 檔美股 ETF）

**程式碼**：
```csv
symbol,name,region,currency,kind,isin
VOO,Vanguard S&P 500 ETF,US,USD,ETF,US9229083632
VTI,Vanguard Total Stock Market ETF,US,USD,ETF,US9229087690
QQQ,Invesco QQQ Trust,US,USD,ETF,US46090E1038
IWM,iShares Russell 2000 ETF,US,USD,ETF,US4642872349
AGG,iShares Core US Aggregate Bond ETF,US,USD,ETF,US4642872000
BND,Vanguard Total Bond Market ETF,US,USD,ETF,US9219378356
GLD,SPDR Gold Trust,US,USD,ETF,US78463V1070
VNQ,Vanguard Real Estate ETF,US,USD,ETF,US9229085538
VEA,Vanguard FTSE Developed Markets ETF,US,USD,ETF,US9219438580
VWO,Vanguard FTSE Emerging Markets ETF,US,USD,ETF,US9220428588
EFA,iShares MSCI EAFE ETF,US,USD,ETF,US4642874576
IEMG,iShares Core MSCI Emerging Markets ETF,US,USD,ETF,US4642858586
LQD,iShares iBoxx Investment Grade Corporate Bond ETF,US,USD,ETF,US4642872265
TLT,iShares 20+ Year Treasury Bond ETF,US,USD,ETF,US4642874230
VIG,Vanguard Dividend Appreciation ETF,US,USD,ETF,US92204A7016
VYM,Vanguard High Dividend Yield ETF,US,USD,ETF,US9219107094
VB,Vanguard Small-Cap ETF,US,USD,ETF,US9229087286
VO,Vanguard Mid-Cap ETF,US,USD,ETF,US9229085348
VUG,Vanguard Growth ETF,US,USD,ETF,US9229087538
VTV,Vanguard Value ETF,US,USD,ETF,US9229087781
```

---

## 4. 整合測試

### 啟動 API 伺服器

```bash
cd api
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**預期輸出**：
```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     Started reloader process
INFO:     Started server process
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

### 測試步驟

1. **開啟 Swagger UI**
   瀏覽器打開：http://localhost:8000/docs

2. **測試 `/risk/score`**
   ```json
   {
     "investing_horizon": 3,
     "loss_tolerance": 2,
     "income_stability": 3,
     "knowledge_level": 2,
     "goal_urgency": 1
   }
   ```
   預期回應：
   ```json
   {
     "score": 62,
     "band": "growth",
     "target_vol": [0.12, 0.18]
   }
   ```

3. **測試 `/funds/top`**
   ```json
   {
     "window": "1y",
     "n": 10,
     "currency": "USD"
   }
   ```
   預期：回傳 10 檔基金，依報酬率降序排列

4. **測試 `/recommend`**（完整流程）
   ```json
   {
     "answers": {
       "investing_horizon": 3,
       "loss_tolerance": 2,
       "income_stability": 3,
       "knowledge_level": 2,
       "goal_urgency": 1
     },
     "n": 5,
     "window": "1y",
     "rebalance": "M",
     "currency": "USD"
   }
   ```
   預期：回傳 5 檔推薦基金 + 組合績效 + 月度淨值曲線

---

## 5. 禁止清單（再次強調）

在 MVP 階段，**絕對不要**做以下事情：

1. ❌ **不要加 Redis**：沒有流量壓力，不需要快取
2. ❌ **不要加資料庫**：CSV 夠用了
3. ❌ **不要做排程**：手動跑就好
4. ❌ **不要做 Docker**：本機開發夠用
5. ❌ **不要做前端**：/docs 就是最好的前端
6. ❌ **不要做認證**：現在只是內部測試
7. ❌ **不要做多幣別**：匯率問題很複雜，先做 USD
8. ❌ **不要實作 Gates**：問卷邏輯已經夠複雜了
9. ❌ **不要寫單元測試**：手動測試更快
10. ❌ **不要最佳化效能**：先求能跑，再求快
11. ❌ **不要加額外指標**：核心 6 個指標夠用
12. ❌ **不要抽象化**：YAGNI（You Ain't Gonna Need It）

**Linus 會怎麼說**：
> "Don't design for the future. Design for now. When the future comes, you'll know what you actually need."

---

## 6. 常見問題 FAQ

### Q1: `yfinance.download()` 很慢或失敗

**可能原因**：
- 網路問題
- Yahoo Finance API 限流
- symbol 格式錯誤

**解決方案**：
```python
# 減少 universe 數量（先測試 5-10 檔）
# 使用較短窗口（6m 而非 3y）
# 檢查 symbol 是否正確（台股要加 .TW）
```

### Q2: JSON 序列化錯誤：`Object of type float64 is not JSON serializable`

**原因**：numpy 類型無法直接 JSON 序列化

**解決方案**：
```python
# 所有指標函數都要 return float()，不是 np.float64
def cagr(nav):
    result = ...
    return float(result)  # 強制轉換
```

### Q3: Timezone 相關錯誤：`Cannot compare tz-naive and tz-aware datetime`

**原因**：datetime 有些有時區、有些沒有

**解決方案**：
```python
# 統一使用有時區的 datetime
from dateutil import tz
TAIPEI = tz.gettz("Asia/Taipei")

end = datetime.now(tz=TAIPEI)  # 有時區
start = end - timedelta(days=365)  # 自動繼承時區
```

### Q4: `/recommend` 回傳 404 "無符合風險帶的標的"

**可能原因**：
- universe 太少（<20 檔）
- 資料窗口太短（<6個月）
- 風險帶範圍太窄

**解決方案**：
```python
# 1. 增加 universe.csv 的基金數量
# 2. 檢查基金資料是否完整（至少 30 個資料點）
# 3. 測試時使用 balanced 風險帶（範圍較寬）
```

### Q5: 回測結果不合理（NAV 爆炸或變 0）

**可能原因**：
- 資料有缺值
- 權重計算錯誤
- 再平衡邏輯有 bug

**檢查步驟**：
```python
# 1. 檢查 prices DataFrame 是否有太多 NaN
print(prices.isnull().sum())

# 2. 檢查權重總和是否為 1
print(weights.sum(axis=1).unique())

# 3. 檢查是否有負權重
print((weights < 0).any().any())

# 4. 檢查報酬率是否合理（不應該有 >100% 的單日報酬）
ret = prices.pct_change()
print(ret.describe())
```

---

## 7. 下一步（MVP 完成後）

當 MVP 跑通後，可以按以下順序擴充：

### Phase 1: 資料品質（1-2 天）
- [ ] 加入資料驗證（缺值率、異常跳動檢查）
- [ ] 實作簡單的快取（本地 Parquet 檔案）
- [ ] 錯誤日誌記錄

### Phase 2: 功能增強（3-5 天）

**⚠️ 重要：Gate 邏輯必須補回**

雖然 MVP 為了快速驗證而排除了 Gate 邏輯，但**這是設計文件中視為必要的安全閥機制**，在進入 Phase 2 時務必優先實作。缺少 Gate 會導致以下風險：

1. **流動性閥**（Liquidity Gate）：防止推薦流動性不足的標的（例如日均成交量 < $1M）
2. **預備金閥**（Emergency Fund Gate）：確保使用者有足夠的現金預備金再進行投資
3. **集中度閥**（Concentration Gate）：避免單一標的佔比過高（例如 >20%）

**實作方向**：
```python
# 在 rank.py 或新增 gates.py 模組
def check_liquidity_gate(symbol: str, min_volume: float = 1_000_000) -> bool:
    """檢查流動性是否足夠"""
    # 實作邏輯：查詢近 30 日平均成交量
    pass

def check_emergency_fund(user_cash: float, invest_amount: float) -> bool:
    """檢查預備金是否足夠（至少 3-6 個月生活費）"""
    # 實作邏輯：確保 user_cash >= invest_amount * 0.2
    pass

def check_concentration(weights: dict, max_weight: float = 0.2) -> bool:
    """檢查單一標的佔比"""
    # 實作邏輯：max(weights.values()) <= max_weight
    pass
```

將這些 Gate 整合到 `/recommend` 端點的過濾流程中，在 z-score 排序之前先過濾掉不符合條件的標的。

**其他增強**：
- [ ] 實作 Gate 邏輯（流動性閥、預備金閥、集中度閥）← **優先**
- [ ] 加入更多指標（Calmar, 回撤回復時間）
- [ ] 支援台股（0050.TW 等）

### Phase 3: 前端（5-7 天）
- [ ] Next.js 問卷頁面
- [ ] 推薦結果展示（表格 + 圖表）
- [ ] 組合曲線視覺化（Recharts）

### Phase 4: 生產化（7-10 天）
- [ ] Docker Compose 部署
- [ ] Redis 快取層
- [ ] 每日資料更新排程
- [ ] 簡單的使用者認證

---

## 附錄：檢查清單

開始實作前，確認以下事項：

- [ ] Python 3.11+ 已安裝
- [ ] 虛擬環境已建立並啟動
- [ ] `pip install -r requirements.txt` 成功
- [ ] `api/app/` 目錄結構正確
- [ ] `api/data/universe.csv` 已建立
- [ ] 網路可以連接 Yahoo Finance

實作完成後，驗證以下事項：

- [ ] `uvicorn` 可以正常啟動
- [ ] `/docs` 頁面可以開啟
- [ ] `/risk/score` 可以正確計算風險分數
- [ ] `/funds/top` 可以回傳至少 10 檔基金
- [ ] `/recommend` 可以完整跑通（含回測）
- [ ] 所有回應都可以 JSON 序列化
- [ ] 錯誤情況有適當的 HTTP status code

---

**最後提醒**：能跑 > 完美。先把 MVP 跑起來，再慢慢優化。Good luck!
