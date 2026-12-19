import os
import yfinance as yf
import pandas as pd

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)

NSE_TICKERS = [
    "HDFCBANK.NS",
    "RELIANCE.NS",
    "TCS.NS",
    "INFY.NS",
    "ICICIBANK.NS",
]

# Filter Thresholds (adjust anytime as you test)
MAX_DEBT_TO_EQUITY = 150.0   # yfinance reports D/E as a percentage (150 = 1.5x)
MIN_ROE = 0.12               # 12% minimum Return on Equity
MAX_PE_RATIO = 45.0          # Valuation ceiling to avoid extreme hype
MIN_EARNINGS_GROWTH = 0.0    # Must have positive earnings growth (or None)


def fetch_fundamentals(symbol: str) -> dict:
    """Pulls key fundamental ratios for a single NSE ticker."""
    ticker = yf.Ticker(symbol)
    info = ticker.info or {}

    return {
        "ticker": symbol,
        "sector": info.get("sector", "Unknown"),
        "price": info.get("currentPrice") or info.get("regularMarketPrice"),
        "pe_ratio": info.get("trailingPE"),
        "roe": info.get("returnOnEquity"),
        "debt_to_equity": info.get("debtToEquity"),
        "earnings_growth": info.get("earningsGrowth"),
        "market_cap_cr": round(info.get("marketCap", 0) / 1e7, 2) if info.get("marketCap") else None,
    }


def apply_filters(row: dict) -> tuple[bool, list[str]]:
    """Checks boolean predicates. Returns (passed, list_of_reasons_failed)."""
    reasons = []

    pe = row["pe_ratio"]
    roe = row["roe"]
    de = row["debt_to_equity"]
    growth = row["earnings_growth"]

    # Gate 1: Debt-to-Equity (skip for banks/financials where D/E behaves differently)
    if row["sector"] != "Financial Services":
        if de is not None and de > MAX_DEBT_TO_EQUITY:
            reasons.append(f"High D/E ({de:.1f}%)")

    # Gate 2: Profitability (ROE)
    if roe is not None and roe < MIN_ROE:
        reasons.append(f"Low ROE ({roe*100:.1f}%)")

    # Gate 3: Valuation Ceiling (P/E boundary)
    if pe is not None and pe > MAX_PE_RATIO:
        reasons.append(f"High P/E ({pe:.1f})")

    # Gate 4: Earnings Growth
    if growth is not None and growth < MIN_EARNINGS_GROWTH:
        reasons.append(f"Neg Growth ({growth*100:.1f}%)")

    return (len(reasons) == 0), reasons


if __name__ == "__main__":
    print("--- Stage 02: Fundamental Filter ---")
    all_rows = []
    passed_rows = []

    for symbol in NSE_TICKERS:
        print(f"Checking {symbol}...")
        data = fetch_fundamentals(symbol)
        passed, reasons = apply_filters(data)

        data["passed"] = passed
        data["fail_reasons"] = "; ".join(reasons) if reasons else "PASS"
        all_rows.append(data)

        if passed:
            print(f"  [PASS] P/E={data['pe_ratio']} | ROE={data['roe']} | Sector={data['sector']}")
            passed_rows.append(data)
        else:
            print(f"  [DROP] {data['fail_reasons']}")

    # Save full report and filtered watchlist
    pd.DataFrame(all_rows).to_csv(os.path.join(DATA_DIR, "fundamentals_report.csv"), index=False)
    pd.DataFrame(passed_rows).to_csv(os.path.join(DATA_DIR, "filtered_watchlist.csv"), index=False)

    print(f"\nDone! {len(passed_rows)}/{len(NSE_TICKERS)} stocks passed -> data/filtered_watchlist.csv")
