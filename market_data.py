"""Live NSE market data fetcher using yfinance with local JSON cache fallback."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

try:
    import yfinance as yf
except ImportError:  # pragma: no cover - handled gracefully if yfinance is absent
    yf = None


CACHE_PATH = Path(__file__).resolve().parent / "data" / "market_cache.json"
IST = timezone(timedelta(hours=5, minutes=30))

DEFAULT_TICKERS = [
    {"ticker": "RELIANCE.NS", "name": "Reliance Industries Ltd", "sector": "Energy & Conglomerate"},
    {"ticker": "TCS.NS", "name": "Tata Consultancy Services Ltd", "sector": "Information Technology"},
    {"ticker": "HDFCBANK.NS", "name": "HDFC Bank Ltd", "sector": "Financial Services"},
    {"ticker": "INFY.NS", "name": "Infosys Ltd", "sector": "Information Technology"},
]


def normalize_nse_ticker(raw_ticker: str) -> str:
    """Normalize user ticker input to NSE '.NS' format."""
    cleaned = (raw_ticker or "RELIANCE.NS").strip().upper()
    if not cleaned:
        return "RELIANCE.NS"
    if "." not in cleaned and not cleaned.startswith("^"):
        return f"{cleaned}.NS"
    return cleaned


def load_cache() -> Dict[str, Any]:
    """Load local JSON market data fallback cache."""
    if not CACHE_PATH.exists():
        return {"benchmark": {}, "tickers": {}}
    with CACHE_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _safe_round(val: Any, digits: int = 2, default: float = 0.0) -> float:
    try:
        num = float(val)
        if math.isnan(num) or math.isinf(num):
            return default
        return round(num, digits)
    except (TypeError, ValueError):
        return default


def _build_generic_fallback(ticker: str, now_iso: str) -> Dict[str, Any]:
    """Create a safe baseline fallback if an unknown NSE ticker is requested offline."""
    symbol = ticker.replace(".NS", "")
    return {
        "ticker": ticker,
        "company_name": f"{symbol} (NSE Listed Equity)",
        "sector": "Diversified Indian Equities",
        "currency": "INR",
        "price": 1000.0,
        "prev_close": 995.0,
        "change_pct": 0.50,
        "week4_return_pct": 1.20,
        "nifty_week4_return_pct": 1.45,
        "pe_ratio": 22.0,
        "market_cap_cr": 50000,
        "volatility_annual_pct": 24.0,
        "week52_high": 1150.0,
        "week52_low": 820.0,
        "last_updated": now_iso,
        "sources": [
            {
                "source_id": f"SRC-CACHE-{symbol}",
                "source_name": "Local Fallback Snapshot (Offline Baseline)",
                "timestamp": now_iso,
                "trust_tier": "PRIMARY_MARKET",
                "excerpt": (
                    f"{ticker} live feed unavailable; using baseline placeholder snapshot "
                    "(Price ₹1,000.00, 4-week return +1.20% vs Nifty 50 +1.45%)."
                ),
            }
        ],
    }


def fetch_market_snapshot(raw_ticker: str) -> Dict[str, Any]:
    """Fetch live NSE market data via yfinance, falling back cleanly to local JSON cache."""
    ticker = normalize_nse_ticker(raw_ticker)
    cache = load_cache()
    cached_entry = cache.get("tickers", {}).get(ticker)
    benchmark_cache = cache.get("benchmark", {})
    now_iso = datetime.now(IST).isoformat(timespec="seconds")

    # Start with cached record or generic fallback so curated NSE filing sources are always present
    base = json.loads(json.dumps(cached_entry)) if cached_entry else _build_generic_fallback(ticker, now_iso)
    base_sources: List[Dict[str, Any]] = list(base.get("sources", []))

    if yf is not None:
        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(period="3mo", interval="1d", timeout=6)
            if hist is not None and not hist.empty and len(hist) >= 2:
                closes = hist["Close"].dropna()
                latest_price = _safe_round(closes.iloc[-1], 2, base["price"])
                prev_close = _safe_round(closes.iloc[-2], 2, base["prev_close"])
                change_pct = _safe_round(((latest_price - prev_close) / prev_close) * 100, 2) if prev_close else 0.0

                lookback_idx = max(0, len(closes) - 21)
                price_4w_ago = _safe_round(closes.iloc[lookback_idx], 2, prev_close)
                week4_ret = _safe_round(((latest_price - price_4w_ago) / price_4w_ago) * 100, 2) if price_4w_ago else 0.0

                daily_returns = closes.pct_change().dropna()
                ann_vol = _safe_round(daily_returns.std() * math.sqrt(252) * 100, 2, base["volatility_annual_pct"])

                week52_high = _safe_round(closes.max(), 2, base["week52_high"])
                week52_low = _safe_round(closes.min(), 2, base["week52_low"])

                # Fetch optional metadata without breaking if fast_info/info is throttled
                company_name = base["company_name"]
                sector = base["sector"]
                pe_ratio = base["pe_ratio"]
                market_cap_cr = base["market_cap_cr"]

                try:
                    info = stock.info or {}
                    company_name = info.get("shortName") or info.get("longName") or company_name
                    sector = info.get("sector") or sector
                    if info.get("trailingPE"):
                        pe_ratio = _safe_round(info["trailingPE"], 1, pe_ratio)
                    if info.get("marketCap"):
                        market_cap_cr = round(float(info["marketCap"]) / 1e7)
                    if info.get("fiftyTwoWeekHigh"):
                        week52_high = _safe_round(info["fiftyTwoWeekHigh"], 2, week52_high)
                    if info.get("fiftyTwoWeekLow"):
                        week52_low = _safe_round(info["fiftyTwoWeekLow"], 2, week52_low)
                except Exception:
                    pass

                # Fetch Nifty 50 4-week benchmark return
                nifty_4w = benchmark_cache.get("week4_return_pct", 1.45)
                try:
                    nifty_hist = yf.Ticker("^NSEI").history(period="2mo", interval="1d", timeout=5)
                    if nifty_hist is not None and not nifty_hist.empty and len(nifty_hist) >= 5:
                        n_closes = nifty_hist["Close"].dropna()
                        n_idx = max(0, len(n_closes) - 21)
                        n_now = float(n_closes.iloc[-1])
                        n_old = float(n_closes.iloc[n_idx])
                        if n_old > 0:
                            nifty_4w = _safe_round(((n_now - n_old) / n_old) * 100, 2, nifty_4w)
                except Exception:
                    pass

                symbol_short = ticker.replace(".NS", "")
                live_src = {
                    "source_id": f"SRC-YF-{symbol_short}",
                    "source_name": "Yahoo Finance Live NSE Market Feed (yfinance)",
                    "timestamp": now_iso,
                    "trust_tier": "PRIMARY_MARKET",
                    "excerpt": (
                        f"{ticker} live quote ₹{latest_price:,.2f} ({change_pct:+.2f}% 1D), "
                        f"4-week return {week4_ret:+.2f}% vs Nifty 50 {nifty_4w:+.2f}%, "
                        f"P/E {pe_ratio}x, annualized volatility {ann_vol:.1f}%."
                    ),
                }

                # Replace any cached SRC-YF-* entry with the fresh live quote
                filtered_sources = [
                    s for s in base_sources if not s.get("source_id", "").startswith("SRC-YF-")
                ]
                merged_sources = [live_src] + filtered_sources

                return {
                    "ticker": ticker,
                    "company_name": company_name,
                    "sector": sector,
                    "currency": "INR",
                    "price": latest_price,
                    "prev_close": prev_close,
                    "change_pct": change_pct,
                    "week4_return_pct": week4_ret,
                    "nifty_week4_return_pct": nifty_4w,
                    "pe_ratio": pe_ratio,
                    "market_cap_cr": market_cap_cr,
                    "volatility_annual_pct": ann_vol,
                    "week52_high": week52_high,
                    "week52_low": week52_low,
                    "last_updated": now_iso,
                    "data_mode": "LIVE_YFINANCE",
                    "data_note": "Live NSE quotes fetched via yfinance + primary filing/macro reference sources.",
                    "sources": merged_sources,
                }
        except Exception as exc:
            fallback_reason = f"yfinance live fetch unavailable ({type(exc).__name__}); using local JSON cache."
        else:
            fallback_reason = "yfinance returned empty history; using local JSON cache."
    else:
        fallback_reason = "yfinance package not installed; using local JSON cache."

    base["data_mode"] = "CACHED_FALLBACK"
    base["data_note"] = fallback_reason
    return base
