import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import pandas as pd

POSITIVE_WORDS = {
    "surge", "jump", "profit", "growth", "beat", "record", "upgrade", "buy",
    "win", "deal", "contract", "dividend", "buyback", "bullish", "strong",
    "rally", "expand", "rise", "high", "outperform", "boost",
}

NEGATIVE_WORDS = {
    "fall", "drop", "loss", "miss", "downgrade", "sell", "fraud", "probe",
    "notice", "sebi", "fine", "penalty", "weak", "crash", "cut", "decline",
    "bearish", "warning", "debt", "lawsuit", "slump", "plunge",
}


def fetch_google_news_headlines(company_name: str, max_items: int = 8) -> list[str]:
    """Fetches recent Indian financial headlines via Google News RSS."""
    query = urllib.parse.quote(f"{company_name} NSE stock")
    url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        titles = [item.find("title").text for item in root.findall(".//item")[:max_items] if item.find("title") is not None]
        return titles
    except Exception as e:
        print(f"  [WARN] News fetch failed for {company_name}: {e}")
        return []


def score_headlines(headlines: list[str]) -> float:
    """Returns a normalized sentiment score from 0.0 (bearish) to 1.0 (bullish)."""
    if not headlines:
        return 0.50

    pos_hits = 0
    neg_hits = 0
    for title in headlines:
        words = set(title.lower().replace(":", " ").replace("-", " ").split())
        pos_hits += len(words & POSITIVE_WORDS)
        neg_hits += len(words & NEGATIVE_WORDS)

    total = pos_hits + neg_hits
    if total == 0:
        return 0.50
    return round(pos_hits / total, 2)


if __name__ == "__main__":
    print("--- Testing News Sentiment Engine ---")
    sample_tickers = ["HDFCBANK.NS", "RELIANCE.NS", "TCS.NS", "INFY.NS", "ICICIBANK.NS"]
    rows = []

    for sym in sample_tickers:
        name = sym.replace(".NS", "")
        headlines = fetch_google_news_headlines(name)
        score = score_headlines(headlines)
        print(f"  {sym:<14} | Headlines: {len(headlines):<2} | Sentiment Score: {score:.2f}")
        rows.append({"ticker": sym, "news_score": score, "headlines_checked": len(headlines)})

    out_df = pd.DataFrame(rows)
    out_df.to_csv("data/news_sentiment.csv", index=False)
    print("\nSaved -> data/news_sentiment.csv")
