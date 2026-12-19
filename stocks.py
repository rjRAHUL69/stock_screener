import os
import pandas as pd

DATA_DIR = "data"
CSV_PATH = os.path.join(DATA_DIR, "ind_nifty50list.csv")  # Swap to ind_nifty500list.csv anytime

DEFAULT_TICKERS = [
    "HDFCBANK.NS", "RELIANCE.NS", "TCS.NS", "INFY.NS", "ICICIBANK.NS",
    "SBIN.NS", "BHARTIARTL.NS", "ITC.NS", "KOTAKBANK.NS", "LT.NS",
    "AXISBANK.NS", "HINDUNILVR.NS", "BAJFINANCE.NS", "MARUTI.NS", "TATAMOTORS.NS",
]


def get_nse_tickers(limit: int | None = None) -> list[str]:
    """Loads tickers from an NSE index CSV if present; otherwise uses DEFAULT_TICKERS."""
    if os.path.exists(CSV_PATH):
        df = pd.read_csv(CSV_PATH)
        col = "Symbol" if "Symbol" in df.columns else df.columns[0]
        tickers = [f"{str(sym).strip()}.NS" for sym in df[col].dropna().tolist()]
        print(f"[stocks.py] Loaded {len(tickers)} tickers from {CSV_PATH}")
    else:
        tickers = DEFAULT_TICKERS
        print(f"[stocks.py] Using {len(tickers)} default tickers (drop {CSV_PATH} to scale up)")

    return tickers[:limit] if limit else tickers
