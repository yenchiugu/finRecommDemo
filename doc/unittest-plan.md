# 基金推薦系統 MVP API - Unittest 測試規劃文檔

## 目錄
1. [測試原則與目標](#測試原則與目標)
2. [測試優先級分類](#測試優先級分類)
3. [模組測試策略](#模組測試策略)
4. [整合測試建議](#整合測試建議)
5. [測試工具與環境配置](#測試工具與環境配置)
6. [排除清單](#排除清單)
7. [測試覆蓋率目標](#測試覆蓋率目標)

---

## 測試原則與目標

### 核心原則
- **高價值優先**: 測試關鍵業務邏輯，避免測試第三方庫或簡單包裝器
- **快速執行**: 使用 mock 避免網絡調用，單元測試應在秒級完成
- **可維護性**: 測試代碼應清晰易讀，使用 fixture 減少重複
- **邊界優先**: 重點測試邊界條件、錯誤處理和極端輸入

### 目標
1. 確保財務計算的數學準確性（metrics 模組）
2. 驗證風險評分邏輯的正確性（risk 模組）
3. 保證排序與回測邏輯的穩定性（rank, backtest 模組）
4. 驗證 API 端點的錯誤處理與邊界情況（main 模組）

---

## 測試優先級分類

### Critical（必須測試）- P0
這些測試影響核心業務邏輯，失敗會導致嚴重的金融計算錯誤或系統崩潰。

#### 1. `metrics.py` - 財務指標計算
- **cagr()**: 年化複合成長率計算
- **sharpe()**: Sharpe Ratio 計算
- **sortino()**: Sortino Ratio 計算
- **max_dd()**: 最大回撤計算
- **beta()**: Beta 係數計算

#### 2. `risk.py` - 風險評分系統
- **calc_score()**: 風險分數計算與風險帶分類
- **_score_to_band()**: 分數到風險帶的映射

#### 3. `rank.py` - 排序邏輯
- **score_table()**: z-score 加權計算與排序

#### 4. `backtest.py` - 回測引擎
- **equal_weight()**: 等權組合再平衡邏輯
- **summary()**: 組合績效計算

#### 5. `main.py` - API 端點
- **parse_window()**: 時間窗口解析
- **/risk/score**: 風險評分端點
- **/funds/top**: 基金排序端點（錯誤處理）
- **/recommend**: 推薦端點（錯誤處理）

---

### Important（應該測試）- P1
這些測試覆蓋重要的輔助邏輯和邊界情況。

#### 1. `metrics.py`
- **ann_vol()**: 年化波動度計算
- 所有函數的邊界條件：空 Series、單值 Series、全 NaN

#### 2. `rank.py`
- **indicators()**: 整合多個指標的計算（依賴 metrics，重點測試整合邏輯）

#### 3. `data.py`
- **load_universe()**: CSV 載入（僅測試錯誤處理）

---

### Nice-to-have（可選測試）- P2
這些測試覆蓋低風險功能或已由 P0/P1 間接覆蓋的邏輯。

#### 1. `data.py`
- **fetch_nav()**: yfinance 包裝器（應使用 mock，但優先級低）

#### 2. Pydantic Models
- `RiskAnswer`, `RiskProfile`, `TopReq`, `RecoReq` 的驗證邏輯（Pydantic 已內建測試）

---

## 模組測試策略

### 1. `metrics.py` - 財務指標計算模組

#### 測試策略
- 使用精心設計的固定數據集驗證數學準確性
- 測試邊界條件（空數據、單值、全 NaN）
- 驗證特殊情況（零波動度、負淨值）

#### 測試案例

##### **cagr() - Critical**

**正常情況**:
```python
# 測試案例 1: 簡單倍增
nav = pd.Series([100, 200], index=pd.date_range("2020-01-01", periods=2, freq="365D"))
expected = 1.0  # 1年倍增，CAGR = 100%
assert abs(cagr(nav) - expected) < 0.01

# 測試案例 2: 負報酬
nav = pd.Series([100, 50], index=pd.date_range("2020-01-01", periods=2, freq="365D"))
expected = -0.5  # 1年虧損50%，CAGR = -50%
assert abs(cagr(nav) - expected) < 0.01

# 測試案例 3: 多年複合
nav = pd.Series([100, 121], index=pd.date_range("2020-01-01", periods=2, freq="730D"))
expected = 0.1  # 2年成長21%，CAGR ≈ 10%
assert abs(cagr(nav) - expected) < 0.01
```

**邊界條件**:
```python
# 空 Series
assert np.isnan(cagr(pd.Series(dtype=float)))

# 單值 Series
assert np.isnan(cagr(pd.Series([100], index=[pd.Timestamp("2020-01-01")])))

# 時間跨度為零（同日期）
nav = pd.Series([100, 200], index=[pd.Timestamp("2020-01-01")] * 2)
assert np.isnan(cagr(nav))

# 起始值為負或零
nav = pd.Series([0, 100], index=pd.date_range("2020-01-01", periods=2, freq="365D"))
assert np.isnan(cagr(nav))

# 包含 NaN（應自動過濾）
nav = pd.Series([100, np.nan, 200], index=pd.date_range("2020-01-01", periods=3, freq="365D"))
# 驗證 NaN 被正確過濾後計算
```

##### **sharpe() - Critical**

**正常情況**:
```python
# 測試案例 1: 正 Sharpe（正報酬，低波動）
ret = pd.Series([0.01, 0.01, 0.01] * 100)  # 穩定正報酬
result = sharpe(ret)
assert result > 0

# 測試案例 2: 無風險利率調整
ret = pd.Series([0.01] * 252)
result_with_rf = sharpe(ret, rf=0.02)
result_no_rf = sharpe(ret)
assert result_with_rf < result_no_rf  # 扣除無風險利率後 Sharpe 應降低

# 測試案例 3: 負 Sharpe（負報酬）
ret = pd.Series([-0.01] * 252)
assert sharpe(ret) < 0
```

**邊界條件**:
```python
# 零波動（所有報酬相同）
ret = pd.Series([0.0] * 252)
assert np.isnan(sharpe(ret))

# 單值
ret = pd.Series([0.01])
result = sharpe(ret)
# 驗證行為（標準差為 0，應返回 NaN）

# 全 NaN
ret = pd.Series([np.nan] * 10)
assert np.isnan(sharpe(ret))
```

##### **sortino() - Critical**

**正常情況**:
```python
# 測試案例: 不對稱分佈（Sortino 應高於 Sharpe）
ret = pd.Series([0.02, 0.02, 0.02, -0.01] * 63)  # 正報酬多，負報酬少
sortino_val = sortino(ret)
sharpe_val = sharpe(ret)
assert sortino_val > sharpe_val  # Sortino 只懲罰下行風險
```

**邊界條件**:
```python
# 無下行風險（全部正報酬）
ret = pd.Series([0.01] * 252)
result = sortino(ret)
# 驗證結果（下行標準差為 0，應返回 NaN 或無窮大）

# 全部負報酬
ret = pd.Series([-0.01] * 252)
assert sortino(ret) < 0
```

##### **max_dd() - Critical**

**正常情況**:
```python
# 測試案例 1: 簡單回撤
nav = pd.Series([100, 120, 80, 100])
expected = -1/3  # 從 120 跌到 80，回撤 (80-120)/120 = -33.33%
assert abs(max_dd(nav) - expected) < 0.01

# 測試案例 2: 無回撤（持續上漲）
nav = pd.Series([100, 110, 120, 130])
expected = 0.0
assert max_dd(nav) >= expected  # 應為 0 或極小負值

# 測試案例 3: 多次回撤（找最大）
nav = pd.Series([100, 90, 95, 80, 100])  # 兩次回撤
result = max_dd(nav)
assert result < -0.19  # 最大回撤應是從 100 到 80 (-20%)
```

**邊界條件**:
```python
# 空 Series
assert np.isnan(max_dd(pd.Series(dtype=float)))

# 單值
assert np.isnan(max_dd(pd.Series([100]))) or max_dd(pd.Series([100])) == 0.0

# 全 NaN
assert np.isnan(max_dd(pd.Series([np.nan, np.nan])))
```

##### **beta() - Critical**

**正常情況**:
```python
# 測試案例 1: 完全相關 (Beta = 1)
asset_ret = pd.Series([0.01, 0.02, -0.01] * 100)
mkt_ret = asset_ret.copy()
assert abs(beta(asset_ret, mkt_ret) - 1.0) < 0.01

# 測試案例 2: 高 Beta 資產（波動大於市場）
asset_ret = pd.Series([0.02, 0.04, -0.02] * 100)
mkt_ret = pd.Series([0.01, 0.02, -0.01] * 100)
result = beta(asset_ret, mkt_ret)
assert result > 1.0

# 測試案例 3: 零相關
asset_ret = pd.Series([0.01, -0.01, 0.01] * 100)
mkt_ret = pd.Series([0.01, 0.01, 0.01] * 100)
result = beta(asset_ret, mkt_ret)
# 驗證結果接近 0
```

**邊界條件**:
```python
# 長度不一致（應自動對齊）
asset_ret = pd.Series([0.01] * 100, index=pd.date_range("2020-01-01", periods=100))
mkt_ret = pd.Series([0.01] * 50, index=pd.date_range("2020-01-01", periods=50))
result = beta(asset_ret, mkt_ret)
# 驗證結果基於交集

# 市場波動度為零
asset_ret = pd.Series([0.01, 0.02])
mkt_ret = pd.Series([0.01, 0.01])
assert np.isnan(beta(asset_ret, mkt_ret))

# 無交集
asset_ret = pd.Series([0.01], index=[pd.Timestamp("2020-01-01")])
mkt_ret = pd.Series([0.01], index=[pd.Timestamp("2021-01-01")])
assert np.isnan(beta(asset_ret, mkt_ret))
```

##### **ann_vol() - Important**

**正常情況**:
```python
# 測試案例: 已知波動度
ret = pd.Series([0.01] * 252)  # 零波動
assert ann_vol(ret) == 0.0

ret = pd.Series(np.random.randn(252) * 0.01)  # 隨機報酬
result = ann_vol(ret)
assert result > 0
```

#### Mock/Fixture 需求
- 不需要 mock（純數學計算）
- **Fixture**: 建立標準數據集（small_nav, large_nav, volatile_ret, stable_ret）

---

### 2. `risk.py` - 風險評分模組

#### 測試策略
- 驗證評分公式的準確性
- 測試邊界分數的風險帶分類
- 確保分數限制在 0-100 範圍

#### 測試案例

##### **calc_score() - Critical**

**正常情況**:
```python
# 測試案例 1: 最保守（全 0）
ans = RiskAnswer(investing_horizon=0, loss_tolerance=0, income_stability=0,
                 knowledge_level=0, goal_urgency=4)
result = calc_score(ans)
assert result.score == 0
assert result.band == "conservative"

# 測試案例 2: 最激進（全 4）
ans = RiskAnswer(investing_horizon=4, loss_tolerance=4, income_stability=4,
                 knowledge_level=4, goal_urgency=0)
result = calc_score(ans)
assert result.score == 100
assert result.band == "aggressive"

# 測試案例 3: 中等風險
ans = RiskAnswer(investing_horizon=2, loss_tolerance=2, income_stability=2,
                 knowledge_level=2, goal_urgency=2)
result = calc_score(ans)
expected_score = 2*6 + 2*8 + 2*4 + 2*5 + (4-2)*5  # = 12+16+8+10+10 = 56
assert result.score == expected_score
assert result.band == "growth"

# 測試案例 4: 驗證公式
ans = RiskAnswer(investing_horizon=1, loss_tolerance=2, income_stability=3,
                 knowledge_level=1, goal_urgency=3)
expected = 1*6 + 2*8 + 3*4 + 1*5 + (4-3)*5  # = 6+16+12+5+5 = 44
result = calc_score(ans)
assert result.score == expected
```

**邊界條件**:
```python
# 測試邊界分數的風險帶分類
test_cases = [
    (0, "conservative"),
    (25, "conservative"),
    (26, "balanced"),
    (50, "balanced"),
    (51, "growth"),
    (75, "growth"),
    (76, "aggressive"),
    (100, "aggressive"),
]

for score, expected_band in test_cases:
    # 構造出該分數的 RiskAnswer（可能需要逆推）
    # 或直接測試 _score_to_band()
    profile = _score_to_band(score)
    assert profile.band == expected_band
```

##### **_score_to_band() - Critical**

**正常情況**:
```python
# 測試所有風險帶邊界
assert _score_to_band(0).band == "conservative"
assert _score_to_band(25).band == "conservative"
assert _score_to_band(26).band == "balanced"
assert _score_to_band(50).band == "balanced"
assert _score_to_band(51).band == "growth"
assert _score_to_band(75).band == "growth"
assert _score_to_band(76).band == "aggressive"
assert _score_to_band(100).band == "aggressive"

# 驗證目標波動區間
assert _score_to_band(10).target_vol == (0.0, 0.08)
assert _score_to_band(40).target_vol == (0.08, 0.12)
assert _score_to_band(60).target_vol == (0.12, 0.18)
assert _score_to_band(90).target_vol == (0.18, 1.0)
```

#### Mock/Fixture 需求
- 不需要 mock（純邏輯計算）

---

### 3. `rank.py` - 排序邏輯模組

#### 測試策略
- 驗證 z-score 標準化的正確性
- 測試加權計算邏輯
- 確保排序結果穩定

#### 測試案例

##### **score_table() - Critical**

**正常情況**:
```python
# 測試案例 1: 簡單排序（明確的最佳選擇）
rows = [
    {"symbol": "A", "Sharpe": 1.5, "Sortino": 1.2, "CAGR": 0.1, "Perf": 0.15, "Vol": 0.1, "MaxDD": -0.1},
    {"symbol": "B", "Sharpe": 0.5, "Sortino": 0.4, "CAGR": 0.05, "Perf": 0.08, "Vol": 0.15, "MaxDD": -0.2},
]
result = score_table(rows)
assert result.iloc[0]["symbol"] == "A"  # A 應排第一

# 測試案例 2: 驗證 z-score 計算
rows = [
    {"symbol": "A", "Sharpe": 1.0, "Sortino": 1.0, "CAGR": 0.1, "Perf": 0.1, "Vol": 0.1, "MaxDD": -0.1},
    {"symbol": "B", "Sharpe": 2.0, "Sortino": 2.0, "CAGR": 0.2, "Perf": 0.2, "Vol": 0.2, "MaxDD": -0.2},
]
result = score_table(rows)
# 驗證 z_Sharpe 列的值（均值為 1.5，標準差為 0.5）
# A 的 z_Sharpe 應為 (1.0 - 1.5) / 0.5 = -1.0
# B 的 z_Sharpe 應為 (2.0 - 1.5) / 0.5 = 1.0
assert abs(result[result.symbol == "A"]["z_Sharpe"].values[0] - (-1.0)) < 0.01
assert abs(result[result.symbol == "B"]["z_Sharpe"].values[0] - 1.0) < 0.01

# 測試案例 3: 驗證加權公式
# 手動計算 Score 並驗證
```

**邊界條件**:
```python
# 單一標的（標準差為 0）
rows = [{"symbol": "A", "Sharpe": 1.0, "Sortino": 1.0, "CAGR": 0.1, "Perf": 0.1, "Vol": 0.1, "MaxDD": -0.1}]
result = score_table(rows)
# 驗證不會拋出除零錯誤，z-score 應為 0

# 缺少某些指標列
rows = [
    {"symbol": "A", "Sharpe": 1.0},
    {"symbol": "B", "Sharpe": 2.0},
]
result = score_table(rows)
# 驗證 Score 計算使用 df.get() 的 fallback
```

##### **indicators() - Important**

**正常情況**:
```python
# 測試案例: 整合計算
nav = pd.Series([100, 105, 110, 108, 115], index=pd.date_range("2020-01-01", periods=5, freq="D"))
result = indicators(nav)

# 驗證所有指標都被計算
required_keys = ["Perf", "CAGR", "Vol", "Sharpe", "Sortino", "MaxDD"]
for key in required_keys:
    assert key in result

# 驗證 Perf 計算
assert abs(result["Perf"] - (115/100 - 1)) < 0.01

# 測試案例: 帶市場基準
mkt = pd.Series([100, 102, 105, 104, 108], index=pd.date_range("2020-01-01", periods=5, freq="D"))
result = indicators(nav, mkt)
assert "Beta" in result
```

**邊界條件**:
```python
# 空 NAV
nav = pd.Series(dtype=float)
result = indicators(nav)
assert np.isnan(result["Perf"])

# 單值 NAV
nav = pd.Series([100])
result = indicators(nav)
assert np.isnan(result["Perf"])
```

#### Mock/Fixture 需求
- 不需要 mock（依賴 metrics 模組，但已在 metrics 測試中覆蓋）
- **Fixture**: 標準基金數據集（多個基金的指標數據）

---

### 4. `backtest.py` - 回測引擎模組

#### 測試策略
- 驗證再平衡邏輯的正確性
- 測試等權配置計算
- 確保淨值曲線計算準確

#### 測試案例

##### **equal_weight() - Critical**

**正常情況**:
```python
# 測試案例 1: 簡單兩檔基金，月度再平衡
prices = pd.DataFrame({
    "A": [100, 105, 110, 108, 115],
    "B": [100, 98, 102, 105, 110],
}, index=pd.date_range("2020-01-01", periods=5, freq="D"))

result = equal_weight(prices, rebalance="M")
# 驗證起始值為 1.0
assert result.iloc[0] == 1.0

# 驗證最終值（手動計算等權組合報酬）
# 第一天：50% A (100) + 50% B (100)
# 最後一天：組合應接近 (115/100 * 0.5 + 110/100 * 0.5) = 1.125
# 注意：實際計算需考慮再平衡點

# 測試案例 2: 單一基金
prices = pd.DataFrame({"A": [100, 110, 120]}, index=pd.date_range("2020-01-01", periods=3, freq="D"))
result = equal_weight(prices, rebalance="M")
# 單一基金時，淨值曲線應等於該基金的標準化報酬
assert abs(result.iloc[-1] - 1.2) < 0.01

# 測試案例 3: 再平衡效果
# 創建兩個基金：一個上漲，一個下跌
# 驗證再平衡後組合淨值與 buy-and-hold 的差異
```

**邊界條件**:
```python
# 空 DataFrame
prices = pd.DataFrame()
result = equal_weight(prices)
# 驗證不會拋出錯誤

# 包含 NaN（部分基金缺失數據）
prices = pd.DataFrame({
    "A": [100, 110, 120],
    "B": [np.nan, 105, 110],
}, index=pd.date_range("2020-01-01", periods=3, freq="D"))
result = equal_weight(prices)
# 驗證第一天只配置 A（B 無數據）

# 全部 NaN 的某一天
prices = pd.DataFrame({
    "A": [100, np.nan, 120],
    "B": [100, np.nan, 110],
}, index=pd.date_range("2020-01-01", periods=3, freq="D"))
result = equal_weight(prices)
# 驗證處理邏輯
```

##### **summary() - Critical**

**正常情況**:
```python
# 測試案例: 標準淨值曲線
nav = pd.Series([1.0, 1.05, 1.1, 1.08, 1.15], index=pd.date_range("2020-01-01", periods=5, freq="M"))
result = summary(nav)

# 驗證所有指標都被計算
required_keys = ["CAGR", "AnnVol", "Sharpe", "Sortino", "MaxDD"]
for key in required_keys:
    assert key in result

# 驗證數值合理性
assert result["CAGR"] > 0  # 正報酬
assert result["AnnVol"] > 0  # 有波動
```

#### Mock/Fixture 需求
- 不需要 mock（依賴 metrics 模組）
- **Fixture**: 標準價格 DataFrame（多檔基金的歷史價格）

---

### 5. `data.py` - 資料處理模組

#### 測試策略
- 主要測試錯誤處理（檔案不存在、格式錯誤）
- fetch_nav() 使用 mock 避免真實網絡調用

#### 測試案例

##### **load_universe() - Important**

**正常情況**:
```python
# 測試案例: 載入真實 CSV
result = load_universe("D:/prj/finRecomm/api/data/universe.csv")
assert isinstance(result, pd.DataFrame)
assert "symbol" in result.columns
assert "name" in result.columns
assert len(result) == 20  # 20 檔 ETF
```

**邊界條件**:
```python
# 檔案不存在
with pytest.raises(FileNotFoundError):
    load_universe("nonexistent.csv")

# 空檔案
# 創建臨時空 CSV 並測試
```

##### **fetch_nav() - Nice-to-have**

**測試策略**: 使用 `unittest.mock.patch` mock `yfinance.download`

```python
# 測試案例: Mock yfinance 返回
from unittest.mock import patch, MagicMock

@patch('yfinance.download')
def test_fetch_nav_success(mock_download):
    # Mock 返回值
    mock_df = pd.DataFrame({
        "Adj Close": [100, 105, 110]
    }, index=pd.date_range("2020-01-01", periods=3, freq="D", tz="UTC"))
    mock_download.return_value = mock_df

    start = datetime(2020, 1, 1, tzinfo=TAIPEI)
    end = datetime(2020, 1, 3, tzinfo=TAIPEI)
    result = fetch_nav("VOO", start, end)

    # 驗證時區轉換
    assert result.index[0].tzinfo.zone == "Asia/Taipei"

    # 驗證數值
    assert result.iloc[0] == 100

@patch('yfinance.download')
def test_fetch_nav_empty(mock_download):
    # Mock 空 DataFrame
    mock_download.return_value = pd.DataFrame()

    start = datetime(2020, 1, 1, tzinfo=TAIPEI)
    end = datetime(2020, 1, 3, tzinfo=TAIPEI)
    result = fetch_nav("INVALID", start, end)

    assert result.empty
```

#### Mock/Fixture 需求
- **Mock**: `yfinance.download`
- **Fixture**: 臨時 CSV 檔案（用於測試 load_universe 錯誤處理）

---

### 6. `main.py` - FastAPI 端點模組

#### 測試策略
- 使用 FastAPI 的 `TestClient` 進行端點測試
- Mock 外部依賴（yfinance, load_universe）
- 重點測試錯誤處理和邊界情況

#### 測試案例

##### **parse_window() - Critical**

**正常情況**:
```python
# 測試案例: 有效格式
assert parse_window("6m") == timedelta(days=180)
assert parse_window("1y") == timedelta(days=365)
assert parse_window("3y") == timedelta(days=1095)
assert parse_window("12M") == timedelta(days=360)  # 大小寫不敏感

# 測試案例: 多位數
assert parse_window("24m") == timedelta(days=720)
```

**邊界條件**:
```python
# 無效格式
with pytest.raises(HTTPException) as exc:
    parse_window("invalid")
assert exc.value.status_code == 400

with pytest.raises(HTTPException):
    parse_window("1d")  # 不支援日

with pytest.raises(HTTPException):
    parse_window("")
```

##### **/risk/score - Critical**

**測試策略**: 使用 `TestClient`

```python
from fastapi.testclient import TestClient
client = TestClient(app)

# 測試案例: 正常請求
response = client.post("/risk/score", json={
    "investing_horizon": 2,
    "loss_tolerance": 2,
    "income_stability": 2,
    "knowledge_level": 2,
    "goal_urgency": 2
})
assert response.status_code == 200
data = response.json()
assert "score" in data
assert "band" in data
assert "target_vol" in data

# 測試案例: 邊界值
response = client.post("/risk/score", json={
    "investing_horizon": 0,
    "loss_tolerance": 0,
    "income_stability": 0,
    "knowledge_level": 0,
    "goal_urgency": 4
})
assert response.status_code == 200
assert response.json()["score"] == 0

# 測試案例: 無效輸入（Pydantic 驗證）
response = client.post("/risk/score", json={
    "investing_horizon": 5,  # 超出範圍（應為 0-4）
    "loss_tolerance": 2,
    "income_stability": 2,
    "knowledge_level": 2,
    "goal_urgency": 2
})
assert response.status_code == 422  # Validation error
```

##### **/funds/top - Critical**

**測試策略**: Mock `load_universe` 和 `fetch_nav`

```python
@patch('app.main.load_universe')
@patch('app.main.fetch_nav')
def test_funds_top_success(mock_fetch_nav, mock_load_universe):
    # Mock universe
    mock_load_universe.return_value = pd.DataFrame({
        "symbol": ["VOO", "VTI"],
        "name": ["Vanguard S&P 500", "Vanguard Total Stock"],
        "currency": ["USD", "USD"]
    })

    # Mock fetch_nav 返回
    def mock_nav(symbol, start, end):
        if symbol == "VOO":
            return pd.Series([100, 110, 120], index=pd.date_range("2020-01-01", periods=3, freq="M"))
        return pd.Series([100, 105, 108], index=pd.date_range("2020-01-01", periods=3, freq="M"))

    mock_fetch_nav.side_effect = mock_nav

    response = client.post("/funds/top", json={"window": "1y", "n": 10})
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["symbol"] == "VOO"  # 報酬較高，排第一

# 測試案例: 空 universe（幣別過濾後）
@patch('app.main.load_universe')
def test_funds_top_empty_universe(mock_load_universe):
    mock_load_universe.return_value = pd.DataFrame({
        "symbol": ["VOO"],
        "name": ["Vanguard S&P 500"],
        "currency": ["USD"]
    })

    response = client.post("/funds/top", json={"window": "1y", "n": 10, "currency": "EUR"})
    assert response.status_code == 400

# 測試案例: 無法抓取任何資料
@patch('app.main.load_universe')
@patch('app.main.fetch_nav')
def test_funds_top_no_data(mock_fetch_nav, mock_load_universe):
    mock_load_universe.return_value = pd.DataFrame({
        "symbol": ["VOO"],
        "name": ["Vanguard S&P 500"],
        "currency": ["USD"]
    })
    mock_fetch_nav.return_value = pd.Series(dtype=float)  # 空 Series

    response = client.post("/funds/top", json={"window": "1y", "n": 10})
    assert response.status_code == 500
```

##### **/recommend - Critical**

**測試策略**: Mock 所有外部依賴，重點測試錯誤處理

```python
@patch('app.main.load_universe')
@patch('app.main.fetch_nav')
def test_recommend_success(mock_fetch_nav, mock_load_universe):
    # Mock universe
    mock_load_universe.return_value = pd.DataFrame({
        "symbol": ["VOO", "VTI", "AGG"],
        "name": ["S&P 500", "Total Stock", "Aggregate Bond"],
        "currency": ["USD", "USD", "USD"]
    })

    # Mock fetch_nav（返回不同波動度的基金）
    def mock_nav(symbol, start, end):
        if symbol == "VOO":
            # 高波動 (growth)
            return pd.Series(np.random.randn(252) * 0.02 + 1.0005,
                           index=pd.date_range("2020-01-01", periods=252, freq="D")).cumprod()
        elif symbol == "AGG":
            # 低波動 (conservative)
            return pd.Series(np.random.randn(252) * 0.005 + 1.0001,
                           index=pd.date_range("2020-01-01", periods=252, freq="D")).cumprod()
        return pd.Series(np.random.randn(252) * 0.01 + 1.0002,
                       index=pd.date_range("2020-01-01", periods=252, freq="D")).cumprod()

    mock_fetch_nav.side_effect = mock_nav

    response = client.post("/recommend", json={
        "answers": {
            "investing_horizon": 2,
            "loss_tolerance": 2,
            "income_stability": 2,
            "knowledge_level": 2,
            "goal_urgency": 2
        },
        "n": 5,
        "window": "1y"
    })

    assert response.status_code == 200
    data = response.json()
    assert "risk_profile" in data
    assert "selected" in data
    assert "portfolio_metrics" in data
    assert "equity_curve_monthly" in data

# 測試案例: 無符合風險帶的標的
@patch('app.main.load_universe')
@patch('app.main.fetch_nav')
def test_recommend_no_match(mock_fetch_nav, mock_load_universe):
    mock_load_universe.return_value = pd.DataFrame({
        "symbol": ["VOO"],
        "name": ["S&P 500"],
        "currency": ["USD"]
    })

    # 返回高波動基金，但請求保守風險帶
    mock_fetch_nav.return_value = pd.Series(
        np.random.randn(252) * 0.03 + 1.0005,  # 高波動
        index=pd.date_range("2020-01-01", periods=252, freq="D")
    ).cumprod()

    response = client.post("/recommend", json={
        "answers": {  # 保守風險帶
            "investing_horizon": 0,
            "loss_tolerance": 0,
            "income_stability": 0,
            "knowledge_level": 0,
            "goal_urgency": 4
        },
        "n": 5
    })

    assert response.status_code == 404
```

#### Mock/Fixture 需求
- **Mock**: `load_universe`, `fetch_nav`, `yfinance.download`
- **Fixture**: TestClient instance

---

## 整合測試建議

### 端到端流程測試（在 unittest 層級）

#### 測試案例 1: 完整推薦流程
```python
def test_full_recommendation_pipeline():
    """測試從風險評分到推薦的完整流程"""
    # Step 1: 計算風險分數
    ans = RiskAnswer(investing_horizon=2, loss_tolerance=2,
                     income_stability=2, knowledge_level=2, goal_urgency=2)
    risk_profile = calc_score(ans)

    # Step 2: 模擬基金池
    # (使用 fixture 或 mock data)

    # Step 3: 計算指標並排序
    # ...

    # Step 4: 回測組合
    # ...

    # 驗證整個流程的一致性
```

#### 測試案例 2: 錯誤傳播測試
```python
def test_error_propagation():
    """測試錯誤在模組間的傳播"""
    # 例如：空 NAV 導致 metrics 返回 NaN
    # 驗證 rank 模組能正確處理 NaN
    # 驗證 API 端點返回適當的錯誤
```

---

## 測試工具與環境配置

### 推薦測試框架

#### **pytest** (強烈推薦)
- **優點**: 簡潔語法、強大的 fixture 系統、豐富的插件生態
- **必備插件**:
  - `pytest-cov`: 測試覆蓋率報告
  - `pytest-mock`: 簡化 mock 操作
  - `pytest-asyncio`: FastAPI 異步測試支持

#### 安裝指令
```bash
pip install pytest pytest-cov pytest-mock httpx
```

### 測試目錄結構
```
api/
├── app/
│   ├── metrics.py
│   ├── risk.py
│   ├── ...
├── tests/
│   ├── __init__.py
│   ├── conftest.py          # 共用 fixtures
│   ├── test_metrics.py      # metrics 模組測試
│   ├── test_risk.py         # risk 模組測試
│   ├── test_rank.py         # rank 模組測試
│   ├── test_backtest.py     # backtest 模組測試
│   ├── test_data.py         # data 模組測試
│   ├── test_main.py         # main 模組測試
│   └── test_integration.py  # 整合測試
```

### conftest.py 範例
```python
import pytest
import pandas as pd
import numpy as np
from datetime import datetime
from dateutil import tz

@pytest.fixture
def sample_nav():
    """標準淨值曲線"""
    return pd.Series(
        [100, 105, 110, 108, 115, 120],
        index=pd.date_range("2020-01-01", periods=6, freq="M")
    )

@pytest.fixture
def sample_returns():
    """標準報酬序列"""
    np.random.seed(42)
    return pd.Series(np.random.randn(252) * 0.01 + 0.0005)

@pytest.fixture
def mock_universe():
    """Mock 基金池"""
    return pd.DataFrame({
        "symbol": ["VOO", "VTI", "AGG"],
        "name": ["S&P 500", "Total Stock", "Aggregate Bond"],
        "region": ["US", "US", "US"],
        "currency": ["USD", "USD", "USD"],
        "kind": ["ETF", "ETF", "ETF"],
        "isin": ["US000001", "US000002", "US000003"]
    })

@pytest.fixture
def test_client():
    """FastAPI TestClient"""
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)
```

### 執行測試指令
```bash
# 執行所有測試
pytest

# 執行特定模組
pytest tests/test_metrics.py

# 顯示覆蓋率
pytest --cov=app --cov-report=html

# 只執行關鍵測試（使用標記）
pytest -m critical

# 詳細輸出
pytest -v

# 並行執行（需安裝 pytest-xdist）
pytest -n auto
```

---

## 排除清單

### 不需要測試的部分

#### 1. 第三方庫功能
- ❌ `pandas.DataFrame.sort_values()` 的正確性
- ❌ `numpy.mean()` 的數學準確性
- ❌ `yfinance.download()` 的下載邏輯（僅需 mock）

#### 2. 簡單的數據結構
- ❌ Pydantic models 的基本驗證（Pydantic 已測試）
- ❌ 常數定義 (`TRD = 252`, `TAIPEI = tz.gettz(...)`)

#### 3. 簡單包裝器（除非有邏輯）
- ❌ `load_universe()` 的成功路徑（只是 `pd.read_csv()` 的包裝）
- ✅ `load_universe()` 的錯誤處理（值得測試）

#### 4. 純配置或環境變數
- ❌ `UNIVERSE` 環境變數的讀取

#### 5. 日誌或打印語句
- ❌ 任何 `print()` 或 `logger.info()` 語句

---

## 測試覆蓋率目標

### 整體目標
- **Critical 模組**: 90%+ 覆蓋率
  - `metrics.py`: 95%
  - `risk.py`: 95%
  - `rank.py`: 90%
  - `backtest.py`: 90%

- **Important 模組**: 70%+ 覆蓋率
  - `main.py`: 80% (重點測試錯誤處理)

- **Nice-to-have 模組**: 50%+ 覆蓋率
  - `data.py`: 60%

### 衡量標準
- **Line Coverage**: 程式碼行覆蓋率
- **Branch Coverage**: 分支覆蓋率（if/else 都測到）
- **Function Coverage**: 函數覆蓋率（所有函數都被調用）

### 覆蓋率報告
```bash
# 生成 HTML 報告
pytest --cov=app --cov-report=html

# 查看報告
# 打開 htmlcov/index.html
```

---

## 測試優先級時間分配建議

### Week 1-2: Critical 測試（P0）
- `metrics.py` - 2 天
- `risk.py` - 1 天
- `rank.py` - 1 天
- `backtest.py` - 2 天
- `main.py` (parse_window + 端點錯誤處理) - 2 天

### Week 3: Important 測試（P1）
- `data.py` 錯誤處理 - 1 天
- `main.py` 整合測試 - 2 天

### Week 4: Nice-to-have 測試（P2）
- 邊緣案例補充 - 2 天
- 測試優化與重構 - 1 天

---

## 測試案例優先級標記

使用 pytest markers 標記測試優先級：

```python
# pytest.ini 或 pyproject.toml
[tool.pytest.ini_options]
markers = [
    "critical: Critical tests that must pass",
    "important: Important tests that should pass",
    "edge_case: Edge case tests",
]

# 測試文件中
@pytest.mark.critical
def test_cagr_basic():
    ...

@pytest.mark.important
def test_cagr_with_nan():
    ...
```

執行特定優先級：
```bash
pytest -m critical  # 只跑關鍵測試
pytest -m "critical or important"  # 跑 P0 + P1
```

---

## 關鍵測試檢查清單

在開始實作前，確保以下測試都在計劃中：

### Metrics 模組
- [x] CAGR: 正常、負報酬、多年、邊界（空/單值/零時間/負起始值）
- [x] Sharpe: 正/負/零波動、無風險利率調整
- [x] Sortino: 不對稱分佈、無下行風險
- [x] MaxDD: 簡單回撤、多次回撤、無回撤
- [x] Beta: 完全相關、高 Beta、零相關、零市場波動

### Risk 模組
- [x] calc_score: 最保守、最激進、中等、公式驗證
- [x] _score_to_band: 所有邊界分數、目標波動區間

### Rank 模組
- [x] score_table: 簡單排序、z-score 計算、加權公式、單一標的、缺失列
- [x] indicators: 整合計算、帶基準、空 NAV

### Backtest 模組
- [x] equal_weight: 多檔基金、單一基金、再平衡效果、空 DataFrame、包含 NaN
- [x] summary: 標準淨值曲線、所有指標存在

### Main 模組
- [x] parse_window: 有效格式、多位數、無效格式
- [x] /risk/score: 正常請求、邊界值、無效輸入
- [x] /funds/top: 成功、空 universe、無資料
- [x] /recommend: 成功、無符合標的

---

## 總結

這份測試規劃聚焦於**高價值、高風險**的核心邏輯，避免無意義的測試。重點是：

1. **財務計算準確性** - 任何數學錯誤都可能導致嚴重的投資建議失誤
2. **風險評分正確性** - 確保用戶被分類到正確的風險帶
3. **排序與回測穩定性** - 確保推薦結果可靠且可重現
4. **API 錯誤處理** - 確保異常情況下系統不會崩潰

建議**先實作 P0 Critical 測試**，這些測試覆蓋了 80% 的核心風險。P1 和 P2 測試可根據時間和資源逐步補充。

**檔案路徑參考**:
- 核心模組: `D:\prj\finRecomm\api\app\`
- 測試目錄: `D:\prj\finRecomm\api\tests\` (需創建)
- 測試資料: `D:\prj\finRecomm\api\data\universe.csv`
