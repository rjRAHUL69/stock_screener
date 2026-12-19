import time
import yfinance as yf
import pandas as pd
from stocks import get_nse_tickers

# Backtest Settings
VIRTUAL_CAPITAL = 100000.0   # ₹1,00,000 starting capital
MAX_RISK_PCT = 0.02          # Risk max 2% (₹2,000) per trade
MIN_RR_RATIO = 2.0           # Minimum 1:2 Risk-to-Reward
VOL_MULTIPLIER = 1.4         # Tighter volume surge (cuts noisy trades & brokerage)
ROUND_TRIP_CHARGE_RATE = 0.00125  # ~0.25% total turnover (STT + brokerage + GST + stamp)


def fetch_ohlcv(symbol: str, period: str, interval: str) -> pd.DataFrame:
    df = yf.download(
        symbol,
        period=period,
        interval=interval,
        auto_adjust=True,
        multi_level_index=False,
        progress=False,
    )
    return df if df is not None else pd.DataFrame()


def is_daily_uptrend(symbol: str) -> bool:
    """Checks if the stock is trading above its Daily 200-DMA."""
    df_1d = fetch_ohlcv(symbol, period="1y", interval="1d")
    if df_1d.empty or len(df_1d) < 200:
        return True  # Don't block if not enough history
    close = df_1d["Close"]
    return float(close.iloc[-1]) > float(close.rolling(200).mean().iloc[-1])


def calc_atr_series(df: pd.DataFrame, period: int = 14) -> pd.Series:
    hl = df["High"] - df["Low"]
    hc = (df["High"] - df["Close"].shift()).abs()
    lc = (df["Low"] - df["Close"].shift()).abs()
    tr = pd.concat([hl, hc, lc], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def calc_qty(entry: float, sl: float, capital: float) -> int:
    risk_per_share = entry - sl
    if risk_per_share <= 0:
        return 0
    qty_by_risk = int((capital * MAX_RISK_PCT) // risk_per_share)
    qty_by_cap = int(capital // entry)
    return min(qty_by_risk, qty_by_cap)


def calc_charges(entry: float, exit_price: float, qty: int) -> float:
    turnover = (entry + exit_price) * qty
    return round(turnover * ROUND_TRIP_CHARGE_RATE, 2)


def backtest_symbol(symbol: str) -> list[dict]:
    if not is_daily_uptrend(symbol):
        print(f"  [SKIP] {symbol:<14} (Below Daily 200-DMA — downtrend filter)")
        return []

    df = fetch_ohlcv(symbol, period="60d", interval="1h")
    if df.empty or len(df) < 40:
        return []

    df = df.copy()
    df["ATR"] = calc_atr_series(df, 14)
    df["VolAvg20"] = df["Volume"].rolling(20).mean()
    df = df.dropna().reset_index()

    active_fvgs = []
    open_trade = None
    closed_trades = []

    for i in range(2, len(df)):
        row = df.iloc[i]
        low_i = float(row["Low"])
        high_i = float(row["High"])
        open_i = float(row["Open"])
        close_i = float(row["Close"])
        vol_i = float(row["Volume"])
        vol_avg = float(row["VolAvg20"])
        atr_i = float(row["ATR"])

        # 1. Manage open trade with real charge deduction
        if open_trade is not None:
            exit_price = None
            result = None
            if low_i <= open_trade["sl"]:
                exit_price, result = open_trade["sl"], "LOSS"
            elif high_i >= open_trade["target"]:
                exit_price, result = open_trade["target"], "WIN"

            if exit_price is not None:
                gross = (exit_price - open_trade["entry"]) * open_trade["qty"]
                charges = calc_charges(open_trade["entry"], exit_price, open_trade["qty"])
                net_pnl = round(gross - charges, 2)
                closed_trades.append({
                    **open_trade,
                    "result": result,
                    "exit": exit_price,
                    "charges": charges,
                    "net_pnl": net_pnl,
                })
                open_trade = None

        # 2. Check existing FVGs for mitigation or confirmed entry
        surviving = []
        for z in active_fvgs:
            if low_i < z["bottom"]:
                continue

            if open_trade is None and low_i <= z["top"] and close_i >= z["bottom"]:
                if close_i > open_i and vol_i > (VOL_MULTIPLIER * vol_avg):
                    sl = round(z["bottom"] - 0.5 * atr_i, 2)
                    risk = close_i - sl
                    if risk > 0:
                        target = round(close_i + MIN_RR_RATIO * risk, 2)
                        qty = calc_qty(close_i, sl, VIRTUAL_CAPITAL)
                        if qty > 0:
                            open_trade = {
                                "ticker": symbol,
                                "entry": round(close_i, 2),
                                "sl": sl,
                                "target": target,
                                "qty": qty,
                            }
                            continue

            surviving.append(z)
        active_fvgs = surviving

        # 3. Detect new Bullish FVG
        prev2_high = float(df.iloc[i - 2]["High"])
        if low_i > prev2_high:
            active_fvgs.append({"bottom": prev2_high, "top": low_i})
            if len(active_fvgs) > 20:
                active_fvgs.pop(0)

    return closed_trades


if __name__ == "__main__":
    print("--- Upgraded Backtest: 1H FVG + 200-DMA Filter + Charges (60d) ---")
    tickers = [t for t in get_nse_tickers() if t != "TATAMOTORS.NS"]
    all_trades = []

    for sym in tickers:
        trades = backtest_symbol(sym)
        if trades:
            wins = sum(1 for t in trades if t["result"] == "WIN")
            net = sum(t["net_pnl"] for t in trades)
            chg = sum(t["charges"] for t in trades)
            print(f"  {sym:<15} | Trades: {len(trades):<2} | Wins: {wins:<2} | Charges: ₹{chg:,.0f} | Net PnL: ₹{net:,.2f}")
            all_trades.extend(trades)
        time.sleep(0.2)

    if not all_trades:
        print("\nNo closed trades found.")
    else:
        df_res = pd.DataFrame(all_trades)
        total = len(df_res)
        wins = len(df_res[df_res["result"] == "WIN"])
        win_rate = (wins / total) * 100
        total_charges = df_res["charges"].sum()
        net_pnl = df_res["net_pnl"].sum()
        gross_win = df_res[df_res["net_pnl"] > 0]["net_pnl"].sum()
        gross_loss = abs(df_res[df_res["net_pnl"] < 0]["net_pnl"].sum())
        pf = (gross_win / gross_loss) if gross_loss > 0 else float("inf")

        print("\n================ UPGRADED SUMMARY ================")
        print(f"Total Closed Trades : {total} (Wins: {wins}, Losses: {total - wins})")
        print(f"Win Rate            : {win_rate:.1f}%")
        print(f"Profit Factor (Net) : {pf:.2f}")
        print(f"Total Est. Charges  : ₹{total_charges:,.2f}")
        print(f"Net Simulated PnL   : ₹{net_pnl:,.2f} (after est. brokerage & taxes)")
        df_res.to_csv("data/backtest_results_v2.csv", index=False)
