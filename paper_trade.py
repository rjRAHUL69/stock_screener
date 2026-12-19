import os
import sqlite3
from datetime import datetime
import pandas as pd

DATA_DIR = "data"
DB_PATH = os.path.join(DATA_DIR, "paper_trades.db")

# Paper Trading Settings (adjust anytime)
VIRTUAL_CAPITAL = 100000.0   # ₹1,00,000 virtual portfolio
MAX_RISK_PCT = 0.02          # Risk max 2% (₹2,000) per trade
MIN_SCORE_TO_TRADE = 65.0    # Raise to 75.0+ once you add more stocks


def init_db(conn: sqlite3.Connection) -> None:
    """Creates the paper_trades table if it doesn't exist."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS paper_trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL,
            entry_date TEXT NOT NULL,
            entry_price REAL NOT NULL,
            stop_loss REAL NOT NULL,
            target REAL NOT NULL,
            qty INTEGER NOT NULL,
            score REAL NOT NULL,
            status TEXT DEFAULT 'OPEN',
            exit_date TEXT,
            exit_price REAL,
            pnl REAL DEFAULT 0.0
        )
    """)
    conn.commit()


def calc_position_size(entry: float, stop_loss: float) -> int:
    """Calculates how many shares to buy while risking max 2% of virtual capital."""
    risk_per_share = entry - stop_loss
    if risk_per_share <= 0:
        return 0
    max_risk_amount = VIRTUAL_CAPITAL * MAX_RISK_PCT
    qty = int(max_risk_amount // risk_per_share)
    # Also ensure total cost doesn't exceed virtual capital
    max_affordable = int(VIRTUAL_CAPITAL // entry)
    return min(qty, max_affordable)


def log_new_trades(conn: sqlite3.Connection) -> int:
    """Reads ranked_signals.csv and logs qualifying stocks as OPEN paper trades."""
    signals_path = os.path.join(DATA_DIR, "ranked_signals.csv")
    if not os.path.exists(signals_path):
        print("[ERROR] Run Stage 03 (score_stocks.py) first!")
        return 0

    df = pd.read_csv(signals_path)
    candidates = df[df["score"] >= MIN_SCORE_TO_TRADE]
    today = datetime.now().strftime("%Y-%m-%d")
    added = 0

    for _, row in candidates.iterrows():
        ticker = row["ticker"]
        # Skip if we already have an OPEN trade for this ticker
        existing = conn.execute(
            "SELECT id FROM paper_trades WHERE ticker = ? AND status = 'OPEN'",
            (ticker,),
        ).fetchone()
        if existing:
            continue

        price = float(row["price"])
        stop_loss = float(row["stop_loss"])
        target = float(row["target"])
        qty = calc_position_size(price, stop_loss)

        if qty <= 0:
            continue

        conn.execute(
            """
            INSERT INTO paper_trades
            (ticker, entry_date, entry_price, stop_loss, target, qty, score, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'OPEN')
            """,
            (ticker, today, price, stop_loss, target, qty, float(row["score"])),
        )
        print(f"  [LOGGED] {ticker} | Qty: {qty} @ ₹{price} | SL: ₹{stop_loss} | Target: ₹{target}")
        added += 1

    conn.commit()
    return added


def evaluate_open_trades(conn: sqlite3.Connection) -> None:
    """Checks all OPEN trades against latest cached CSV prices."""
    open_trades = conn.execute(
        "SELECT id, ticker, entry_price, stop_loss, target, qty FROM paper_trades WHERE status = 'OPEN'"
    ).fetchall()

    today = datetime.now().strftime("%Y-%m-%d")

    for trade_id, ticker, entry, sl, target, qty in open_trades:
        clean_name = ticker.replace(".NS", "").lower()
        csv_path = os.path.join(DATA_DIR, f"{clean_name}.csv")
        if not os.path.exists(csv_path):
            continue

        df = pd.read_csv(csv_path, index_col=0, parse_dates=True)
        if df.empty:
            continue

        latest_high = float(df["High"].iloc[-1])
        latest_low = float(df["Low"].iloc[-1])

        if latest_low <= sl:
            pnl = round((sl - entry) * qty, 2)
            conn.execute(
                "UPDATE paper_trades SET status='LOSS', exit_date=?, exit_price=?, pnl=? WHERE id=?",
                (today, sl, pnl, trade_id),
            )
            print(f"  [CLOSED - LOSS] {ticker} hit Stop-Loss ₹{sl} (PnL: ₹{pnl})")
        elif latest_high >= target:
            pnl = round((target - entry) * qty, 2)
            conn.execute(
                "UPDATE paper_trades SET status='WIN', exit_date=?, exit_price=?, pnl=? WHERE id=?",
                (today, target, pnl, trade_id),
            )
            print(f"  [CLOSED - WIN] {ticker} hit Target ₹{target} (PnL: ₹{pnl})")

    conn.commit()


def print_summary(conn: sqlite3.Connection) -> None:
    """Displays all logged paper trades and overall performance metrics."""
    df = pd.read_sql_query("SELECT * FROM paper_trades ORDER BY id DESC", conn)
    if df.empty:
        print("\nNo paper trades logged yet. Try lowering MIN_SCORE_TO_TRADE to test.")
        return

    print("\n--- Paper Trade Log ---")
    print(df[["id", "ticker", "entry_date", "entry_price", "stop_loss", "target", "qty", "score", "status", "pnl"]].to_string(index=False))

    closed = df[df["status"].isin(["WIN", "LOSS"])]
    open_count = len(df[df["status"] == "OPEN"])
    total_pnl = closed["pnl"].sum() if not closed.empty else 0.0
    win_rate = (len(closed[closed["status"] == "WIN"]) / len(closed) * 100) if not closed.empty else 0.0

    print(f"\nSummary: Open={open_count} | Closed={len(closed)} | Win Rate={win_rate:.1f}% | Realized PnL=₹{total_pnl:.2f}")


if __name__ == "__main__":
    print("--- Stage 04: Risk Manager & Paper Trading Loop ---")
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    print("Checking for new signals...")
    added = log_new_trades(conn)
    print(f"Added {added} new trade(s).")

    print("Evaluating open trades...")
    evaluate_open_trades(conn)

    print_summary(conn)
    conn.close()
