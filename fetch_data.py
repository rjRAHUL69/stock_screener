import os
import yfinance as yf
import pandas as pd

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)

# Starter NSE watchlist (Nifty 50 heavyweights)
NSE_TICKERS = [
    "HDFCBANK.NS",
    "RELIANCE.NS",
    "TCS.NS",
    "INFY.NS",
    "ICICIBANK.NS",
]

# Global & Macro context tickers
MACRO_TICKERS = {
    "nifty50": "^NSEI",
    "india_vix": "^INDIAVIX",
    "brent_crude": "BZ=F",
    "usd_inr": "INR=X",
}


def fetch_and_save(symbol: str, filename: str, period: str = "1y") -> pd.DataFrame:
    """Downloads OHLCV data using yfinance and caches it to CSV."""
    print(f"Fetching {symbol}...")
    df = yf.download(
        symbol,
        period=period,
        interval="1d",
        auto_adjust=True,
        multi_level_index=False,  # Keeps clean flat Open/High/Low/Close/Volume columns
        progress=False,
    )
    if df.empty:
        print(f"  [WARN] No data returned for {symbol}")
        return df

    filepath = os.path.join(DATA_DIR, f"{filename}.csv")
    df.to_csv(filepath)
    print(f"  [OK] Saved {len(df)} rows -> {filepath}")
    return df


if __name__ == "__main__":
    print("--- Stage 01: Downloading NSE Stocks ---")
    for ticker in NSE_TICKERS:
        clean_name = ticker.replace(".NS", "").lower()
        fetch_and_save(ticker, clean_name)

    print("\n--- Stage 01: Downloading Macro Context ---")
    for label, symbol in MACRO_TICKERS.items():
        fetch_and_save(symbol, f"macro_{label}")

    print("\nDone! Check the data/ folder.")
