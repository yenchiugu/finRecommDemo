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
