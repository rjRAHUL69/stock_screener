import subprocess
import sys

SCRIPTS = [
    "fetch_data.py",
    "filter_stocks.py",
    "news_sentiment.py",
    "score_stocks.py",
    "paper_trade.py",
]

if __name__ == "__main__":
    for script in SCRIPTS:
        print(f"\n========== Running {script} ==========")
        result = subprocess.run([sys.executable, script])
        if result.returncode != 0:
            print(f"[STOPPED] {script} failed with exit code {result.returncode}.")
            sys.exit(result.returncode)
    print("\n========== Pipeline Complete ==========")
