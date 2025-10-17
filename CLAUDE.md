# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

### Core Principles
1. 每次開始作業都要從整體架構與 app 情境來思考
2. 不要幫我自動 commit & push
3. 思考、分析、解決問題時，使用 mcp sequentialthinking 加上 chain-of-thought
4. 用中文回應
5. use context 7 MCP 來查詢函式庫資料
6. 更新文件時，先取得目前日期，不要亂生今天日期 

## Development Notes

### Windows 11 Environment
開發環境是 Windows 11，需注意：
- 使用正斜線 `/` 而非反斜線 `\` 
- 避免路徑中使用空格
- 部分 shell 命令可能需要調整



### TypeScript Standards
1. 禁止使用 any
2. 先考慮 eslint 是否有問題，是否會違背 eslint
3. 使用 strict mode

## GitHub Etiquette

**IMPORTANT**: When working with GitHub issues, PRs, and comments:

- **NEVER use @ mentions** unless referring to actual repository maintainers
- Do NOT use @Gemini, @Claude, @OpenAI, etc. - these may ping unrelated GitHub users
- Instead, refer to AI agents without the @ symbol: "Gemini", "Claude", "OpenAI"
- Only @ mention users who are:
  - The repository owner (@AndrewAltimit)
  - Active contributors listed in the repository
  - Users who have explicitly asked to be mentioned
- When referencing AI reviews, use phrases like:
  - "As noted in Gemini's review..."
  - "Addressing Claude's feedback..."
  - "Per the AI agent's suggestion..."

This prevents accidentally notifying random GitHub users who happen to share names with our AI tools.

#### Expression Philosophy

**Prioritize authenticity over optimism**. Choose reactions that genuinely reflect the experience:
- Debugging can be exhausting - it's okay to show that
- Not every fix is a triumph - sometimes it's just relief
- Confusion and frustration are valid parts of development
- Partial success deserves acknowledgment too

## Code Review Philosophy (Linus Torvalds Style)

### Core Principles
1. **"Good Taste"** - 消除特殊情況，而非增加條件判斷
2. **"Never break userspace"** - 向後兼容是鐵律
3. **實用主義** - 解決實際問題，而非假想威脅
4. **簡潔執念** - 超過3層縮排就該重構

### Code Review Approach
- 直接、犀利、零廢話
- 批評針對技術問題，不針對個人
- 數據結構優於演算法
- 消除邊界情況優於增加條件判斷

### Linus式問題分解思考
1. **數據結構分析**: "Good programmers worry about data structures"
2. **特殊情況識別**: 找出所有 if/else，消除糟糕設計的補丁
3. **複雜度審查**: 超過3層縮排就重新設計
4. **破壞性分析**: 列出所有可能受影響的現有功能
5. **實用性驗證**: 解決方案的複雜度需與問題嚴重性匹配

## Project Overview

**finRecomm** is a financial fund recommendation system that combines risk profiling with quantitative metrics to recommend investment portfolios. The system uses a risk questionnaire to assess user risk tolerance, then filters and ranks funds based on multiple performance indicators within appropriate volatility bands.

### Core Architecture

**Backend**: FastAPI (Python 3.11+)
- `api/app/main.py` - Main API router and endpoints
- `api/app/risk.py` - Risk questionnaire scoring and profile calculation
- `api/app/data.py` - Yahoo Finance data fetching and universe management
- `api/app/metrics.py` - Financial metrics (Sharpe, Sortino, CAGR, MaxDD, Beta, etc.)
- `api/app/rank.py` - Multi-indicator z-score weighting and ranking
- `api/app/backtest.py` - Equal-weight portfolio backtesting with monthly rebalancing

**Frontend**: Next.js (TypeScript) with Tailwind, shadcn/ui, and Recharts
- `/questionnaire` - Risk assessment questionnaire (8 questions + 2 gates)
- `/discover` - Fund discovery with top performers by window/currency
- `/recommend` - Personalized recommendations with portfolio metrics

**Data Source**: Yahoo Finance via `yfinance` library
- Fund universe maintained in `api/data/universe.csv` (symbol, name, region, currency, kind, isin)
- Daily price data cached locally to reduce API calls

## Development Commands

### Backend Setup & Run

```bash
# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate              # Windows
source .venv/bin/activate           # macOS/Linux

# Install dependencies
cd api
pip install -r requirements.txt

# Start development server (with auto-reload)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Access API documentation
# Navigate to http://localhost:8000/docs
```

### Frontend Setup & Run

```bash
cd web
npm install
npm run dev                         # Development server
npm run build                       # Production build
npm run start                       # Production server
```

## Key Technical Details

### Risk Profiling System

The system uses a **5-dimension questionnaire** with control gates:

**Five Dimensions** (each scored 0-4):
1. **Investing Horizon** - Time until funds needed
2. **Loss Tolerance** - Ability to handle drawdowns
3. **Income Stability** - Income and emergency fund adequacy
4. **Knowledge Level** - Understanding of diversification/rebalancing
5. **Goal Urgency** - Investment timeline pressure (reverse scored)

**Scoring Formula**:
```python
score = horizon*6 + loss*8 + income*4 + knowledge*5 + (4-urgency)*5
```

**Risk Bands** (target annualized volatility):
- Conservative: 0-8% (score 0-25)
- Balanced: 8-12% (score 26-50)
- Growth: 12-18% (score 51-75)
- Aggressive: >18% (score 76-100)

**Control Gates** (override calculated band):
- **Gate-1 (Liquidity)**: If investment horizon <1yr → cap at Conservative
- **Gate-2 (Emergency Fund)**: If emergency fund <3mo → cap at Balanced
- **Gate-3 (Concentration)**: If this investment ≥50% of assets → downgrade one level

### Fund Ranking Methodology

**Step 1 - Calculate Metrics** (using daily price data):
- Performance: Total Return, CAGR
- Risk: Annualized Volatility (Std × √252), Max Drawdown
- Risk-Adjusted: Sharpe Ratio, Sortino Ratio
- Market Relative: Beta (vs. benchmark like VT/VOO/0050)

**Step 2 - Filter by Volatility Band**:
Only include funds where `vmin <= annualized_volatility <= vmax` based on risk profile

**Step 3 - Multi-Indicator Z-Score Weighting**:
```python
Score = 0.35*z_Sharpe + 0.25*z_Sortino + 0.15*z_CAGR + 0.15*z_Perf
        - 0.05*z_Vol - 0.05*abs(z_MaxDD)
```

**Step 4 - Portfolio Backtest**:
- Equal-weight top N selected funds
- Monthly rebalancing
- Report portfolio-level CAGR, Vol, Sharpe, Sortino, MaxDD

### API Endpoints

**Core Endpoints**:
- `POST /risk/score` - Calculate risk profile from questionnaire answers
  - Input: `RiskAnswer` (5 dimension scores 0-4)
  - Output: `{score, band, target_vol}`

- `POST /funds/top` - Get top performing funds
  - Input: `{window: "1y"|"3y", n: 50, currency?: "USD"}`
  - Output: List of top N funds by performance

- `POST /recommend` - Get personalized recommendations
  - Input: `{answers: RiskAnswer, n: 8, window: "1y", rebalance: "M", currency?, benchmark?}`
  - Output: `{risk_profile, selected[], portfolio_metrics, equity_curve_monthly[]}`

### Important Data Handling Notes

**Timezone**: All timestamps are localized to `Asia/Taipei` timezone after fetching from Yahoo Finance (which returns UTC)

**Window Parsing**:
- Format: `"6m"` = 6 months, `"1y"` = 1 year, `"3y"` = 3 years
- Used for both lookback period and metric calculation

**Data Quality**:
- Minimum 30 data points required for a fund to be included
- NaN values in metrics exclude the fund from consideration
- Use longer window (e.g., 3y) for metric calculation even when recommendation window is shorter (e.g., 1y)

### Financial Metrics Implementation

All metrics are defined in `api/app/metrics.py`:

- **Trading days constant**: `TRD = 252` (used for annualization)
- **CAGR**: Compound Annual Growth Rate accounting for exact year fraction
- **Annualized Volatility**: `std(returns) * sqrt(252)`
- **Sharpe**: `(mean_return - rf) / std * sqrt(252)` with risk-free rate defaulting to 0
- **Sortino**: Like Sharpe but using downside deviation only
- **Max Drawdown**: Maximum peak-to-trough decline in NAV
- **Beta**: Covariance with benchmark divided by benchmark variance

### Currency and Benchmark Handling

- **Currency Filtering**: Filter universe by `currency` field before processing
- **Benchmark Selection**:
  - USD markets → VT (global) or VOO (US)
  - TWD markets → 0050 (Taiwan)
  - Passed as optional `benchmark` parameter to `/recommend`
- **Cross-Currency**: First version assumes same-currency comparison; FX impact handled in future iterations

## Project File Structure

```
finRecomm/
├── doc/
│   └── design-doc.md          # Complete design specification (Chinese)
├── api/                       # FastAPI backend
│   ├── app/
│   │   ├── main.py           # API routes and request handlers
│   │   ├── risk.py           # Risk scoring logic
│   │   ├── data.py           # Yahoo Finance data fetching
│   │   ├── metrics.py        # Financial calculations
│   │   ├── rank.py           # Multi-indicator ranking
│   │   └── backtest.py       # Portfolio backtesting
│   ├── data/
│   │   └── universe.csv      # Fund universe (symbol,name,region,currency,kind,isin)
│   └── requirements.txt      # Python dependencies
├── web/                       # Next.js frontend (to be created)
│   ├── app/
│   │   ├── questionnaire/    # Risk assessment UI
│   │   ├── discover/         # Fund discovery UI
│   │   └── recommend/        # Recommendation results UI
│   └── package.json
└── docker-compose.yml         # Multi-container deployment (optional)
```

## Dependencies

### Backend (Python)
- `fastapi` - Web framework
- `uvicorn[standard]` - ASGI server
- `pandas` - Data manipulation
- `numpy` - Numerical computations
- `yfinance` - Yahoo Finance API
- `pydantic` - Data validation
- `python-dateutil` - Timezone handling
- `pyarrow` - Parquet support (for caching)

### Frontend (TypeScript)
- `next` - React framework
- `axios` - HTTP client
- `zod` - Schema validation
- `react-hook-form` - Form handling
- `recharts` - Charting library
- `tailwindcss` - Styling
- `shadcn/ui` - Component library

## Implementation Status

This project is currently in the **design phase**. The design document (`doc/design-doc.md`) contains:
- Complete API specifications with minimal viable code skeletons
- Risk questionnaire design and scoring formulas
- Ranking and backtesting algorithms
- Deployment recommendations

When implementing:
1. Start with backend API skeleton from design doc section 6.2
2. Create `universe.csv` with initial fund list (100-500 entries)
3. Implement frontend pages following section 7
4. Add caching and scheduling for production (section 8)

## Future Enhancements (Roadmap)

**v1**: Beta calculation, drawdown recovery time, multi-currency support, Redis caching, daily scheduling
**v2**: FX-neutral comparisons, behavioral labels (FOMO warnings), sensitivity analysis at risk band boundaries
**v3**: Commercial data source integration, A/B testing for ranking strategies, personalized re-training

## Compliance and Safety

- **Data Source TOS**: Respect Yahoo Finance terms of service; avoid high-frequency scraping
- **Disclaimer**: All risk scores and recommendations are for reference only, not investment advice
- **Privacy**: If collecting user data, comply with local data protection regulations
- **Credentials**: Use environment variables for API keys and tokens (never commit to repo)
