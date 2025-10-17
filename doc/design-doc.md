# 基金推薦系統設計（整合版設計文件）

> 目的：把「對方提案」與「我們原方案」做優缺點比對，取長補短，產出一份**可實作、可維運、可擴充**的設計。文件含技術選型、資料流程、風險問卷（升級版）、指標與回測、API 介面、前端頁面、排程與部署步驟，以及最小可行程式碼骨架與指令。

---

## 0. 兩份提案的關鍵差異與採納決策

| 面向   | 對方提案                             | 我方提案                                     | 整合決策                                                  |
| ---- | -------------------------------- | ---------------------------------------- | ----------------------------------------------------- |
| 後端框架 | Flask / Django                   | **FastAPI**（Pydantic 型別、效能佳）             | **採 FastAPI**；型別安全、文件自動化（OpenAPI）、與我們現有程式對齊           |
| 前端   | React / Vue                      | **Next.js (React + TS)**                 | **採 Next.js**（App Router、SSR/SEO、型別一致）                |
| 圖表   | Chart.js / ECharts               | **Recharts**                             | 皆可；**預設 Recharts**，如要財經圖型豐富可換 ECharts                 |
| 風險問卷 | 5 題、加總分                          | **12 題、含控制閥（流動性/預備金/集中度）與一致性檢查**         | **採「8 題 + 2 閥門」精簡版**：保留控制閥與五維度，支援「對方 5 題版 → 我方五維度」之映射 |
| 資料來源 | yfinance，需自建候選池                  | **yfinance + universe.csv（可擴充 ISIN/幣別）** | **採用 universe.csv** 策略；後續可接商業數據源                      |
| 指標   | 報酬、標準差、Beta、Sharpe、Sortino、MaxDD | **同上 + Calmar/CAGR、回撤回復時間**              | **保留共同核心（Sharpe/Sortino/Vol/MaxDD/CAGR/Beta）**        |
| 回測   | 可用 backtesting.py                | **自寫等權 + 月再平衡**                          | **保留自寫（可控、輕量）**，進階可接 `backtesting.py`                 |
| 推薦   | 風險等級 → 指標篩選 → 排序                 | **風險帶（目標波動區間） → 多指標加權 z-score → 回測驗證**   | **採風險帶 + 多指標加權 + 回測**                                 |

---

## 1. 技術架構

* **前端**：Next.js（TypeScript）、Tailwind、shadcn/ui、Recharts（或 ECharts）
* **後端**：Python 3.11、**FastAPI**、pandas、numpy、yfinance、pyarrow
  （選配：Redis 快取、PostgreSQL/TimescaleDB、Celery/RQ 排程）
* **部署**：Docker Compose（`web`、`api`、`db`、`redis`），或雲端（Railway/Fly.io/Render）

### 專案目錄建議

```
repo/
├─ web/                     # Next.js
├─ api/                     # FastAPI
│  ├─ app/
│  │  ├─ main.py            # 路由聚合
│  │  ├─ risk.py            # 問卷→風險分數與風險帶
│  │  ├─ data.py            # yfinance 抓資料、universe 管理
│  │  ├─ metrics.py         # 指標（Sharpe/Sortino/Vol/CAGR/Beta/MaxDD）
│  │  ├─ rank.py            # 多指標 z-score 加權與排序
│  │  └─ backtest.py        # 等權組合、月再平衡、績效彙整
│  ├─ requirements.txt
│  └─ data/universe.csv     # 候選池（symbol,name,region,currency,kind,isin）
└─ docker-compose.yml
```

---

## 2. 資料來源與候選池（Universe）

* **來源**：Yahoo Finance（`yfinance`）
* **限制**：Yahoo 無「全球基金排行」API，需自建候選池
* **做法**：`universe.csv` 維護欄位：`symbol,name,region,currency,kind,isin`

  * 先放常見 ETF/共同基金（可先 100–500 檔），逐步擴充
  * 保留 **ISIN** 以利日後對接商業數據源
  * 遵守來源網站 ToS，避免高頻抓取；建議**每日一次**排程 + 本地快取（Parquet）

---

## 3. 風險問卷（整合升級版）

### 3.1 問卷目標與維度

**五維度**：投資期間/流動性、損失容忍、收入/預備金、知識/行為、目標急迫度
**控制閥**：流動性、預備金、集中度；**一致性檢查**（不入分）

### 3.2 題目（**8 題 + 2 閥門**，可 2–3 分鐘完成）

* **A1（期限）**：最短可不動用多久？（A <1y / B 1–3y / C 3–5y / D 5–10y / E >10y）
* **A2（大額支出）**：3 年內需大額支出的機率？（A 很高 … E 很低）→ *反向*
* **B1（-10% 1 年內）**：反應？（A 賣出 / B 減碼 / C 觀望 / D 基本面不變持有 / E 逢低加碼）
* **B2（-30% 2–3 年）**：能否持有等待回復？（A 不行 … E 可且紀律加碼）
* **C1（收入）**：收入穩定度？（A 波動很大 … E 非常穩定）
* **C2（預備金）**：可支撐多久？（A <3m … E >12m）
* **D1（知識）**：對分散/再平衡的理解與實踐？（A 很少 … E 穩定實踐）
* **D2（行為）**：熱門標的暴漲時？（A 追買 … E 遵守策略）
* **Gate-1（流動性閥）**：若 A1=A 或 A2=A ⇒ **上限 Conservative**
* **Gate-2（預備金閥）**：若 C2=A ⇒ **上限 Balanced**
* **Gate-3（集中度）**：這筆資金占可投資資產？（≥50% ⇒ **降一級**）
* **一致性檢查**（選配）：睡得著題與 B1/B2 差距 >2 級 ⇒ 提示重新檢視

### 3.3 計分（A–E → 0–4；反向 = 4–值；四捨五入到整數）

* 五維度（0–4）→ 總分（0–100）
  `score = horizon*6 + loss*8 + income*4 + knowledge*5 + (4 - urgency)*5`
* **風險帶 → 目標年化波動區間**

  * Conservative：0–8%
  * Balanced：8–12%
  * Growth：12–18%
  * Aggressive：>18%
* **控制閥優先**：限制上限/降級，套用在最終風險帶

### 3.4 與「對方 5 題版」相容的映射（臨時）

* 若僅有 5 題（5/10/15/20 分）：對應線性縮放到 0–4，缺少「收入/預備金」先用 2 作中值，並**務必保留 Gate-3 集中度降級**。

> 這樣既保留對方問卷的簡潔，也保證我們的**能力面向與安全閥門**不會缺席。

---

## 4. 指標與排名

### 4.1 計算指標（以日資料為底）

* 回報類：Total Return、**CAGR**
* 風險類：年化波動（Std × √252）、**Max Drawdown**、回撤回復時間（選配）
* 風險調整：**Sharpe**、**Sortino**
* 市場相對：**Beta**（相對基準如 VTI/VT/0050 等）

> **基準選擇**：依幣別/市場選擇合適基準（USD → VT/VOO；TWD → 0050）。跨幣別比較需留意 FX 影響，首版建議在 `universe.csv` 控制同一幣別。

### 4.2 多指標加權（z-score）

* 對各個指標做 z-score
* **Score** = `0.35*Sharpe + 0.25*Sortino + 0.15*CAGR + 0.15*Perf - 0.05*Vol - 0.05*|MaxDD|`
* **先篩後排**：先以風險帶之**目標波動區間**過濾，再按 Score 排序

---

## 5. 回測（Portfolio Backtest）

* **方法**：等權配置前 *k* 檔（k = 推薦 N），**月度再平衡**
* **輸出**：組合 NAV、CAGR、年化波動、Sharpe、Sortino、MaxDD、（選配）回撤回復時間
* **成本**：共同基金可忽略交易費用；ETF 可設定 0–10 bps 滑價做保守估計

---

## 6. API 介面（FastAPI）

### 6.1 核心端點

* `POST /risk/score`：問卷五維度（0–4）→ `{score, band, target_vol}`
* `POST /funds/top`：`{window: "1y"|"3y"..., n, currency?}` → 取前 n 名（以區間報酬排序）
* `POST /funds/indicators`：`symbols[], window` → 回傳各檔指標
* `POST /recommend`：`{answers, n, window, rebalance, currency?}` →
  `{risk_profile, selected[], portfolio_metrics, equity_curve_monthly[]}`

### 6.2 最小可行後端骨架（**完整可貼上**）

**`api/app/metrics.py`**

```python
import numpy as np, pandas as pd
TRD=252
def cagr(nav: pd.Series)->float:
    nav=nav.dropna(); 
    if len(nav)<2: return np.nan
    yrs=(nav.index[-1]-nav.index[0]).days/365.25
    return np.nan if yrs<=0 or nav.iloc[0]<=0 else (nav.iloc[-1]/nav.iloc[0])**(1/yrs)-1
def ann_vol(ret: pd.Series)->float: return ret.std(ddof=0)*np.sqrt(TRD)
def sharpe(ret: pd.Series, rf=0.0)->float:
    mu=ret.mean()-rf/TRD; sd=ret.std(ddof=0); 
    return np.nan if sd==0 or np.isnan(sd) else mu/sd*np.sqrt(TRD)
def sortino(ret: pd.Series, rf=0.0)->float:
    dn=ret.copy(); dn[dn>0]=0; sd=dn.std(ddof=0); mu=ret.mean()-rf/TRD
    return np.nan if sd==0 or np.isnan(sd) else mu/sd*np.sqrt(TRD)
def max_dd(nav: pd.Series)->float:
    nav=nav.dropna(); 
    if nav.empty: return np.nan
    return (nav/nav.cummax()-1).min()
def beta(asset_ret: pd.Series, mkt_ret: pd.Series)->float:
    df=pd.concat([asset_ret, mkt_ret], axis=1).dropna()
    if df.empty: return np.nan
    cov=np.cov(df.iloc[:,0], df.iloc[:,1])[0,1]; var=np.var(df.iloc[:,1])
    return np.nan if var==0 else cov/var
```

**`api/app/risk.py`**

```python
from pydantic import BaseModel

class RiskAnswer(BaseModel):
    investing_horizon:int  # 0..4
    loss_tolerance:int     # 0..4
    income_stability:int   # 0..4
    knowledge_level:int    # 0..4
    goal_urgency:int       # 0..4  # 越高代表越不急

class RiskProfile(BaseModel):
    score:int; band:str; target_vol:tuple

def _score_to_band(score:int)->RiskProfile:
    if score<=25: return RiskProfile(score=score,band="conservative",target_vol=(0.0,0.08))
    if score<=50: return RiskProfile(score=score,band="balanced",   target_vol=(0.08,0.12))
    if score<=75: return RiskProfile(score=score,band="growth",     target_vol=(0.12,0.18))
    return RiskProfile(score=score,band="aggressive",target_vol=(0.18,1.0))

def calc_score(ans: RiskAnswer)->RiskProfile:
    s = (ans.investing_horizon*6 + ans.loss_tolerance*8 + ans.income_stability*4
         + ans.knowledge_level*5 + (4-ans.goal_urgency)*5)
    s = max(0, min(100, int(s)))
    return _score_to_band(s)
```

**`api/app/data.py`**

```python
import pandas as pd, yfinance as yf
from datetime import datetime, timezone
from dateutil import tz
TAIPEI=tz.gettz("Asia/Taipei")
def load_universe(path:str)->pd.DataFrame: return pd.read_csv(path)
def fetch_nav(symbol:str, start:datetime, end:datetime, interval="1d")->pd.Series:
    s_utc=start.astimezone(timezone.utc).strftime("%Y-%m-%d")
    e_utc=end.astimezone(timezone.utc).strftime("%Y-%m-%d")
    df=yf.download(symbol, start=s_utc, end=e_utc, interval=interval, progress=False, threads=False)
    if df is None or df.empty: return pd.Series(dtype=float)
    s=df.get("Adj Close", df.get("Close")).copy()
    s.index=pd.to_datetime(s.index).tz_localize("UTC").tz_convert(TAIPEI)
    s.name=symbol
    return s
```

**`api/app/backtest.py`**

```python
import pandas as pd, numpy as np
from .metrics import cagr, ann_vol, sharpe, sortino, max_dd
def equal_weight(prices: pd.DataFrame, rebalance="M")->pd.Series:
    nav=prices.dropna(how="all").sort_index()
    weights=pd.DataFrame(index=nav.index, columns=nav.columns, dtype=float)
    for _,grp in nav.groupby(pd.Grouper(freq=rebalance)):
        if grp.empty: continue
        cols=grp.columns[grp.iloc[0].notna()]
        if len(cols)==0: continue
        weights.loc[grp.index, cols]=1.0/len(cols)
    weights=weights.ffill().fillna(0.0)
    ret=nav.pct_change().fillna(0.0)
    port_ret=(weights*ret).sum(axis=1)
    curve=(1+port_ret).cumprod(); curve.name="portfolio"
    return curve
def summary(nav: pd.Series)->dict:
    r=nav.pct_change().dropna()
    return dict(CAGR=float(cagr(nav)), AnnVol=float(ann_vol(r)), Sharpe=float(sharpe(r)),
                Sortino=float(sortino(r)), MaxDD=float(max_dd(nav)))
```

**`api/app/rank.py`**

```python
import numpy as np, pandas as pd
from .metrics import cagr, ann_vol, sharpe, sortino, max_dd, beta
def indicators(nav: pd.Series, mkt: pd.Series|None=None)->dict:
    ret=nav.pct_change().dropna(); met={}
    met["Perf"]=float(nav.dropna().iloc[-1]/nav.dropna().iloc[0]-1) if len(nav.dropna())>1 else np.nan
    met["CAGR"]=float(cagr(nav)); met["Vol"]=float(ann_vol(ret))
    met["Sharpe"]=float(sharpe(ret)); met["Sortino"]=float(sortino(ret))
    met["MaxDD"]=float(max_dd(nav))
    if mkt is not None: met["Beta"]=float(beta(ret, mkt.pct_change().dropna()))
    return met

def score_table(rows: list[dict])->pd.DataFrame:
    df=pd.DataFrame(rows)
    for col in ["Sharpe","Sortino","CAGR","Perf","Vol","MaxDD"]:
        if col in df.columns:
            mu,sd=df[col].mean(), df[col].std(ddof=0) or 1.0
            df[f"z_{col}"]=(df[col]-mu)/sd
    df["Score"]=(0.35*df.get("z_Sharpe",0)+0.25*df.get("z_Sortino",0)+
                 0.15*df.get("z_CAGR",0)+0.15*df.get("z_Perf",0)-
                 0.05*df.get("z_Vol",0)-0.05*df.get("z_MaxDD",0).abs())
    return df.sort_values("Score", ascending=False)
```

**`api/app/main.py`**

```python
from fastapi import FastAPI, HTTPException, Body
from pydantic import BaseModel
from datetime import datetime, timedelta
from dateutil import tz
import pandas as pd, numpy as np, os
from .risk import RiskAnswer, calc_score
from .data import load_universe, fetch_nav, TAIPEI
from .rank import indicators, score_table
from .backtest import equal_weight, summary

app=FastAPI(title="Fund Recommender API", version="0.2.0")
UNIVERSE=os.environ.get("UNIVERSE_PATH", os.path.join(os.path.dirname(__file__),"../data/universe.csv"))

class TopReq(BaseModel): window:str="1y"; n:int=50; currency:str|None=None
class RecoReq(BaseModel):
    answers: RiskAnswer; n:int=8; window:str="1y"; rebalance:str="M"; currency:str|None=None; benchmark:str|None=None

def parse_window(w:str)->timedelta:
    w=w.lower()
    if w.endswith("m"): return timedelta(days=30*int(w[:-1]))
    if w.endswith("y"): return timedelta(days=365*int(w[:-1]))
    raise HTTPException(400, "window 需為 '6m'/'1y'/'3y' 等")

@app.post("/risk/score")
def risk_score(ans: RiskAnswer): return calc_score(ans)

@app.post("/funds/top")
def funds_top(req: TopReq):
    uni=load_universe(UNIVERSE)
    if req.currency: uni=uni[uni.currency.str.upper()==req.currency.upper()]
    if uni.empty: raise HTTPException(400, "universe 為空")
    end=datetime.now(tz=TAIPEI); start=end-parse_window(req.window)
    rows=[]
    for sym, name in uni[["symbol","name"]].itertuples(index=False):
        nav=fetch_nav(sym, start, end)
        if nav.empty or len(nav.dropna())<30: continue
        perf=float(nav.dropna().iloc[-1]/nav.dropna().iloc[0]-1)
        rows.append(dict(symbol=sym, name=name, Perf=perf))
    if not rows: raise HTTPException(500, "無資料")
    return pd.DataFrame(rows).sort_values("Perf", ascending=False).head(req.n).to_dict("records")

@app.post("/recommend")
def recommend(req: RecoReq):
    uni=load_universe(UNIVERSE)
    if req.currency: uni=uni[uni.currency.str.upper()==req.currency.upper()]
    if uni.empty: raise HTTPException(400, "universe 為空")
    end=datetime.now(tz=TAIPEI); start=end-parse_window(req.window)
    # 風險帶
    rp=calc_score(req.answers); vmin, vmax=rp.target_vol
    # 先取較大池
    pool=funds_top(TopReq(window=req.window, n=max(200, req.n*12), currency=req.currency))
    # 基準（計 Beta 用），可選
    mkt=None
    if req.benchmark:
        mkt=fetch_nav(req.benchmark, end-parse_window("3y"), end)
    # 指標＋風險帶過濾
    rows=[]
    for r in pool:
        nav=fetch_nav(r["symbol"], end-parse_window("3y"), end)  # 指標用較長視窗
        if nav.empty: continue
        ind=indicators(nav, mkt)
        if np.isnan(ind.get("Vol", np.nan)): continue
        if not (vmin<=ind["Vol"]<=vmax): continue
        rows.append({**r, **ind, "nav":nav})
    if not rows: raise HTTPException(404, "無符合風險帶的標的")
    df=score_table([{k:v for k,v in x.items() if k!="nav"} for x in rows]).head(req.n)
    chosen=df["symbol"].tolist()
    prices=pd.concat([next(x["nav"] for x in rows if x["symbol"]==s) for s in chosen], axis=1); prices.columns=chosen
    equity=equal_weight(prices, rebalance=req.rebalance)
    return {
        "risk_profile": rp.dict(),
        "selected": df.to_dict("records"),
        "portfolio_metrics": summary(equity),
        "equity_curve_monthly": [{"date":d.strftime("%Y-%m-%d"), "nav":float(v)} for d,v in equity.resample("M").last().items()]
    }
```

### 6.3 安裝與啟動指令

```bash
# 建環境
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

cd api
cat > requirements.txt << 'EOF'
fastapi
uvicorn[standard]
pandas
numpy
yfinance
pydantic
python-dateutil
pyarrow
EOF
pip install -r requirements.txt

# 啟動 API
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 健康檢查
curl http://localhost:8000/docs
```

---

## 7. 前端（Next.js）頁面與流程

* **/questionnaire**：8 題 + 2 門檻 → 計算五維度（0–4）→ `POST /risk/score` → 顯示風險帶/目標波動
* **/discover**：選視窗/幣別 → `POST /funds/top` → 表格 + 迷你走勢
* **/recommend**：輸入 `n/window/rebalance`，傳 `answers` → `POST /recommend` → 顯示清單（Sharpe/Vol/MaxDD）與組合曲線（Recharts）

**前端必要套件**

```bash
cd web
npm i axios zod react-hook-form recharts
npm run dev
```

**5 題版 → 五維度映射（臨時）**

```ts
// 將 5/10/15/20 分線性映射到 0..4
const to04 = (p: number) => Math.round(((p - 5) / 15) * 4); // 5→0, 20→4
export function mapFiveQ(f:{q1:number,q2:number,q3:number,q4:number,q5:number}) {
  const investing_horizon = to04(f.q1);
  const knowledge_level   = to04(f.q2);
  const loss_tolerance    = to04(f.q3);
  const goal_urgency      = 4 - to04(f.q4); // 高報酬期待 → 當作較「急」
  const income_stability  = 2;              // 臨時中值（正式版請用 C1/C2 題）
  const gates = { concentration: (f.q5>=10), liquidity:false }; // q5≥10(≥50%)降級
  return { answers:{investing_horizon,loss_tolerance,income_stability,knowledge_level,goal_urgency}, gates };
}
```

---

## 8. 排程與快取

* **每日收盤後**：抓取全 universe 的收盤資料 → 存 Parquet / DB
* **快取策略**：Redis（1–3 小時）快取指標與 top 清單；避免重算與打爆來源
* **監控**：資料缺值率、異常跳動（單日變動 > ±20%）告警

---

## 9. 安全與合規

* 尊重資料來源 ToS；避免高頻爬取
* 清楚標示：問卷結果與推薦僅供參考，非投資建議
* PII：如收集使用者資訊，遵循個資法；token 與金鑰使用環境變數管理

---

## 10. 迭代路線圖（從 MVP 到進階）

1. **MVP（2 週）**：
   風險問卷（8+2）→ `/risk/score`、`/funds/top`、`/recommend` → 前端三頁
2. **v1**：
   加入 Beta、回撤回復時間；多幣別支援；Redis 快取；每日排程
3. **v2**：
   匯率中性化（轉同一計價）、行為標籤（FOMO 提醒）、敏感度分析（風險帶邊界提示）
4. **v3**：
   商業數據源接入、A/B 測試（權重/排名策略）、個人化再訓練

---

## 11. 結論

* **採 FastAPI + Next.js** 能與我們現有程式與型別系統無縫整合。
* **問卷升級為 8 題 + 2 門檻**，保留對方簡潔性，同時補齊承擔能力與安全閥。
* **推薦邏輯**：風險帶（目標波動）→ 先篩後排（Sharpe/Sortino/CAGR/Vol/MaxDD/Beta）→ 月再平衡回測驗證。
* **可立即落地**：本文件附上最小可行後端骨架與安裝指令，前端對接三頁即可 Demo。
