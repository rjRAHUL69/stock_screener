import time
import yfinance as yf
import pandas as pd
from stocks import get_nse_tickers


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


def find_fresh_1h_fvgs(df_1h: pd.DataFrame, lookback: int = 120) -> list[dict]:
    """Finds unmitigated Bullish Fair Value Gaps on 1H candles."""
    recent = df_1h.tail(lookback).reset_index()
    zones = []
    n = len(recent)

    for i in range(2, n):
        bottom = float(recent.loc[i - 2, "High"])
        top = float(recent.loc[i, "Low"])
        if top > bottom:
            # Check if any later 1H candle broke cleanly below the gap bottom
            mitigated = any(float(recent.loc[j, "Low"]) < bottom for j in range(i + 1, n))
            if not mitigated:
                zones.append({"bottom": round(bottom, 2), "top": round(top, 2)})
    return zones


def calc_atr_1h(df_1h: pd.DataFrame, period: int = 14) -> float:
    hl = df_1h["High"] - df_1h["Low"]
    hc = (df_1h["High"] - df_1h["Close"].shift()).abs()
    lc = (df_1h["Low"] - df_1h["Close"].shift()).abs()
    tr = pd.concat([hl, hc, lc], axis=1).max(axis=1)
    return float(tr.rolling(period).mean().iloc[-1])


def check_15m_confirmation(symbol: str) -> tuple[bool, str]:
    """Checks the latest completed 15m candle for bullish rejection + volume."""
    df_15m = fetch_ohlcv(symbol, period="5d", interval="15m")
    if df_15m.empty or len(df_15m) < 22:
        return False, "No15mData"

    # Use -2 if market is live so we evaluate a closed candle, or -1 if after hours
    candle = df_15m.iloc[-1]
    prev = df_15m.iloc[-2]
    avg_vol20 = float(df_15m["Volume"].iloc[-21:-1].mean())

    bullish_close = float(candle["Close"]) > float(candle["Open"])
    broke_prev_high = float(candle["Close"]) > float(prev["High"])
    vol_ok = float(candle["Volume"]) > (1.2 * avg_vol20) if avg_vol20 > 0 else False

    if bullish_close and broke_prev_high and vol_ok:
        return True, "CONFIRMED (Bullish Close + HighVol)"
    if bullish_close and vol_ok:
        return False, "WAIT (Vol OK, needs break above prev 15m high)"
    return False, "WAIT (No 15m confirmation candle yet)"


if __name__ == "__main__":
    print("--- 1H FVG + 15m Confirmation Scanner ---")
    tickers = get_nse_tickers()
    hits = []

    for sym in tickers:
        df_1h = fetch_ohlcv(sym, period="60d", interval="1h")
        if df_1h.empty or len(df_1h) < 30:
            continue

        price = float(df_1h["Close"].iloc[-1])
        last_low = float(df_1h["Low"].iloc[-1])
        atr_1h = calc_atr_1h(df_1h)
        fvgs = find_fresh_1h_fvgs(df_1h, lookback=120)

        for z in reversed(fvgs):
            if last_low <= z["top"] and price >= z["bottom"]:
                confirmed, note = check_15m_confirmation(sym)
                stop_loss = round(z["bottom"] - 0.5 * atr_1h, 2)
                risk = max(price - stop_loss, atr_1h)
                target = round(price + 2.0 * risk, 2)

                hits.append({
                    "ticker": sym,
                    "price": round(price, 2),
                    "1h_zone": f"[{z['bottom']}-{z['top']}]",
                    "stop_loss": stop_loss,
                    "target_1to2": target,
                    "confirmed": confirmed,
                    "status": note,
                })
                break

        time.sleep(0.25)  # Gentle pause to avoid Yahoo Finance throttling

    if hits:
        out_df = pd.DataFrame(hits).sort_values(by="confirmed", ascending=False)
        print("\n" + out_df.to_string(index=False))
        out_df.to_csv("data/fvg_1h_15m_signals.csv", index=False)
        print("\nSaved -> data/fvg_1h_15m_signals.csv")
    else:
        print("\nNo stocks are currently sitting inside a fresh 1H Bullish FVG.")
