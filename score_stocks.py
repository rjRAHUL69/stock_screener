import os
import pandas as pd
import numpy as np

DATA_DIR = "data"


def load_csv(filename: str) -> pd.DataFrame:
    """Loads a cached CSV from data/ and returns a DataFrame."""
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        return pd.DataFrame()
    return pd.read_csv(path, index_col=0, parse_dates=True)


def calc_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(window=period).mean()
    loss = (-delta.clip(upper=0)).rolling(window=period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def calc_atr(df: pd.DataFrame, period: int = 14) -> float:
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - df["Close"].shift()).abs()
    low_close = (df["Low"] - df["Close"].shift()).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return float(tr.rolling(window=period).mean().iloc[-1])


def detect_fvg_zones(df: pd.DataFrame, lookback: int = 120) -> list[dict]:
    """
    Detects fresh (unmitigated) Bullish Fair Value Gaps (Demand Zones).
    Condition: Low[i] > High[i-2]
    Freshness: No later candle's Low drops below the bottom of the gap (High[i-2]).
    """
    recent = df.tail(lookback).reset_index()
    zones = []
    n = len(recent)

    for i in range(2, n):
        gap_bottom = float(recent.loc[i - 2, "High"])
        gap_top = float(recent.loc[i, "Low"])

        if gap_top > gap_bottom:
            # Check if any subsequent candle broke below the gap bottom
            mitigated = False
            for j in range(i + 1, n):
                if float(recent.loc[j, "Low"]) < gap_bottom:
                    mitigated = True
                    break

            if not mitigated:
                zones.append({
                    "bottom": round(gap_bottom, 2),
                    "top": round(gap_top, 2),
                })

    return zones


def score_macro() -> tuple[float, str]:
    nifty = load_csv("macro_nifty50.csv")
    vix = load_csv("macro_india_vix.csv")
    score = 0.5
    notes = []

    if not nifty.empty and len(nifty) >= 50:
        if nifty["Close"].iloc[-1] > nifty["Close"].rolling(50).mean().iloc[-1]:
            score += 0.25
            notes.append("Nifty>50DMA")
        else:
            score -= 0.20
            notes.append("Nifty<50DMA")

    if not vix.empty:
        vix_val = float(vix["Close"].iloc[-1])
        if vix_val < 15:
            score += 0.25
            notes.append(f"Low VIX ({vix_val:.1f})")
        elif vix_val > 22:
            score -= 0.25
            notes.append(f"High VIX ({vix_val:.1f})")
        else:
            notes.append(f"Mid VIX ({vix_val:.1f})")

    return float(np.clip(score, 0.0, 1.0)), " | ".join(notes)


def score_fundamentals(row: pd.Series) -> float:
    score = 0.5
    roe = row.get("roe")
    pe = row.get("pe_ratio")
    growth = row.get("earnings_growth")

    if pd.notna(roe):
        score += 0.20 if roe >= 0.20 else (0.10 if roe >= 0.15 else 0.0)
    if pd.notna(pe):
        score += 0.15 if pe < 20 else (-0.10 if pe > 35 else 0.0)
    if pd.notna(growth) and growth > 0.10:
        score += 0.15

    return float(np.clip(score, 0.0, 1.0))


def score_technicals(symbol: str) -> tuple[float, dict]:
    clean_name = symbol.replace(".NS", "").lower()
    df = load_csv(f"{clean_name}.csv")
    if df.empty or len(df) < 50:
        return 0.5, {
            "price": None, "rsi": None, "atr": None,
            "fvg_status": "NoData", "zone_bottom": None, "signal": "Insufficient data",
        }

    close = df["Close"]
    price = float(close.iloc[-1])
    low_today = float(df["Low"].iloc[-1])
    sma50 = float(close.rolling(50).mean().iloc[-1])
    sma200 = float(close.rolling(200).mean().iloc[-1]) if len(df) >= 200 else sma50
    rsi = float(calc_rsi(close).iloc[-1])
    vol_today = float(df["Volume"].iloc[-1])
    vol_avg20 = float(df["Volume"].rolling(20).mean().iloc[-1])
    atr = calc_atr(df)

    # Detect fresh Fair Value Gaps (Demand Zones)
    fresh_fvgs = detect_fvg_zones(df, lookback=120)
    in_fvg = False
    matched_bottom = None
    fvg_status = f"{len(fresh_fvgs)} fresh FVG"

    for z in reversed(fresh_fvgs):  # Check most recent zones first
        # Price is inside the zone or wicked into it
        if low_today <= z["top"] and price >= z["bottom"]:
            in_fvg = True
            matched_bottom = z["bottom"]
            fvg_status = f"IN FVG [{z['bottom']}-{z['top']}]"
            break

    score = 0.30
    signals = []

    if price > sma200:
        score += 0.15
        signals.append("Uptrend(>200DMA)")
    if sma50 > sma200:
        score += 0.10
        signals.append("GoldenCross")

    if in_fvg:
        score += 0.25
        signals.append("InsideFreshFVG")

    if 30 <= rsi <= 48:
        score += 0.10
        signals.append(f"Pullback(RSI={rsi:.1f})")
    elif rsi > 70:
        score -= 0.15
        signals.append(f"Overbought(RSI={rsi:.1f})")

    if vol_today > 1.2 * vol_avg20:
        score += 0.10
        signals.append("HighVol")

    return float(np.clip(score, 0.0, 1.0)), {
        "price": round(price, 2),
        "rsi": round(rsi, 1),
        "atr": round(atr, 2),
        "fvg_status": fvg_status,
        "zone_bottom": matched_bottom,
        "signal": ", ".join(signals) if signals else "Neutral",
    }


if __name__ == "__main__":
    print("--- Stage 03 (Upgraded with FVG Demand Zones) ---")
    watchlist_path = os.path.join(DATA_DIR, "filtered_watchlist.csv")
    if not os.path.exists(watchlist_path):
        print("[ERROR] Run Stage 02 (filter_stocks.py) first!")
        raise SystemExit(1)

    watchlist = pd.read_csv(watchlist_path)
    macro_score, macro_note = score_macro()
    print(f"Global Macro Score: {macro_score:.2f} ({macro_note})\n")

    results = []
    news_path = os.path.join(DATA_DIR, "news_sentiment.csv")
    news_map = {}
    if os.path.exists(news_path):
        ndf = pd.read_csv(news_path)
        news_map = dict(zip(ndf["ticker"], ndf["news_score"]))

    for _, row in watchlist.iterrows():
        ticker = row["ticker"]
        f_score = score_fundamentals(row)
        t_score, t_info = score_technicals(ticker)
        news_score = float(news_map.get(ticker, 0.50))  # Real RSS sentiment (fallback 0.50)


        total_score = round(
            100 * (0.35 * f_score + 0.25 * t_score + 0.20 * macro_score + 0.20 * news_score),
            1,
        )

        price = t_info["price"]
        atr = t_info["atr"]
        zone_bottom = t_info["zone_bottom"]

        # Smarter Stop-Loss: below FVG bottom + 0.5x ATR buffer (avoids stop hunts)
        if price and atr:
            if zone_bottom:
                stop_loss = round(zone_bottom - 0.5 * atr, 2)
            else:
                stop_loss = round(price - 2 * atr, 2)
            risk = max(price - stop_loss, atr)
            target = round(price + 2.0 * risk, 2)  # Minimum 1:2 Risk-to-Reward
        else:
            stop_loss, target = None, None

        results.append({
            "ticker": ticker,
            "score": total_score,
            "price": price,
            "stop_loss": stop_loss,
            "target": target,
            "rsi": t_info["rsi"],
            "fvg_status": t_info["fvg_status"],
            "signals": t_info["signal"],
        })

    ranked_df = pd.DataFrame(results).sort_values(by="score", ascending=False)
    out_path = os.path.join(DATA_DIR, "ranked_signals.csv")
    ranked_df.to_csv(out_path, index=False)

    print(ranked_df.to_string(index=False))
    print(f"\nDone! Saved upgraded signals -> {out_path}")
