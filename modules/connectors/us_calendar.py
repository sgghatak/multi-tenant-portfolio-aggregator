"""US Equities Dividend & Earnings Calendar Harvester.

Fetches upcoming quarterly earnings announcement dates, ex-dividend dates,
and consensus EPS estimates using yfinance with local caching.
"""

import json
import logging
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any
import yfinance as yf
from modules.config import BASE_DIR

logger = logging.getLogger(__name__)

CACHE_DIR = BASE_DIR / "data" / "cache" / "calendar"
CACHE_FILE = CACHE_DIR / "us_calendar_cache.json"
CACHE_TTL_HOURS = 24


def load_us_calendar_cache() -> Dict[str, Any]:
    if not CACHE_FILE.exists():
        return {}
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            cached_time = datetime.fromisoformat(data.get("updated_at", "1970-01-01T00:00:00"))
            if datetime.now() - cached_time < timedelta(hours=CACHE_TTL_HOURS):
                return data.get("events", {})
    except Exception as e:
        logger.warning(f"[US Calendar] Error reading cache: {e}")
    return {}


def save_us_calendar_cache(events: Dict[str, Any]):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": datetime.now().isoformat(),
            "events": events
        }
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
    except Exception as e:
        logger.warning(f"[US Calendar] Error writing cache: {e}")


def fetch_us_stock_calendar(symbol: str) -> List[Dict[str, Any]]:
    """Fetches upcoming earnings dates and dividend dates for a single US stock via yfinance."""
    clean_sym = symbol.upper().strip()
    events = []
    today = date.today()

    try:
        ticker = yf.Ticker(clean_sym)
        cal = ticker.calendar

        if isinstance(cal, dict):
            # 1. Earnings Date
            edates = cal.get("Earnings Date") or []
            if not isinstance(edates, list):
                edates = [edates]

            eps_avg = cal.get("Earnings Average")
            rev_avg = cal.get("Revenue Average")

            for ed in edates:
                if isinstance(ed, (date, datetime)):
                    d_obj = ed.date() if isinstance(ed, datetime) else ed
                    if d_obj >= today:
                        events.append({
                            "symbol": clean_sym,
                            "date": d_obj.isoformat(),
                            "event_type": "EARNINGS",
                            "purpose": f"Q Results Announcement (Est EPS: ${eps_avg:.2f})" if eps_avg else "Q Results Announcement",
                            "eps_estimate": eps_avg,
                            "revenue_estimate": rev_avg,
                            "currency": "USD",
                            "source": "YFINANCE"
                        })

            # 2. Ex-Dividend Date
            ex_div = cal.get("Ex-Dividend Date") or cal.get("Dividend Date")
            if isinstance(ex_div, (date, datetime)):
                d_obj = ex_div.date() if isinstance(ex_div, datetime) else ex_div
                if d_obj >= today - timedelta(days=7):
                    # Fetch latest dividend rate
                    div_rate = 0.0
                    try:
                        divs = ticker.dividends
                        if not divs.empty:
                            div_rate = float(divs.iloc[-1])
                    except Exception:
                        pass

                    events.append({
                        "symbol": clean_sym,
                        "date": d_obj.isoformat(),
                        "event_type": "DIVIDEND",
                        "purpose": f"Quarterly Cash Dividend (${div_rate:.2f}/share)" if div_rate else "Quarterly Cash Dividend",
                        "rate_per_unit": div_rate,
                        "currency": "USD",
                        "tax_treatment": "25% US Withholding Tax + Indian Slab (DTAA FTC)",
                        "source": "YFINANCE"
                    })
    except Exception as e:
        logger.warning(f"[US Calendar] Error fetching calendar for {clean_sym}: {e}")

    return events


def get_upcoming_us_events(symbols: List[str], force: bool = False) -> List[Dict[str, Any]]:
    """Returns normalized upcoming calendar events for held US direct stocks."""
    cached = load_us_calendar_cache() if not force else {}
    today_str = date.today().isoformat()

    # Filter strictly for direct US equities (e.g. AAPL, MSFT, NVDA, GOOGL, TSLA, etc.)
    clean_symbols = [
        s.upper().strip() for s in symbols
        if not s.endswith(".L")
        and "~" not in s
        and "WALLET" not in s.upper()
        and "ETF" not in s.upper()
        and s not in ["FNGS", "UPRO", "TQQQ", "SOXL", "MAGS", "SPYM", "QQQM", "KWEB", "KTEC", "VTI", "ARGT", "HEFA", "HEEM", "EWT", "HEDJ", "DXJ"]
        and len(s) <= 5
    ]
    if not clean_symbols:
        return []

    # Check cache
    if cached and not force:
        res = []
        for sym in clean_symbols:
            ev_list = cached.get(sym, [])
            for ev in ev_list:
                if ev.get("date", "") >= today_str:
                    res.append(ev)
        if res:
            return sorted(res, key=lambda x: x.get("date", ""))

    logger.info(f"[US Calendar] Harvesting calendar for {len(clean_symbols)} US stocks...")
    events_by_symbol = {}
    all_events = []

    for sym in clean_symbols:
        evs = fetch_us_stock_calendar(sym)
        events_by_symbol[sym] = evs
        for ev in evs:
            if ev.get("date", "") >= today_str:
                all_events.append(ev)

    save_us_calendar_cache(events_by_symbol)
    return sorted(all_events, key=lambda x: x.get("date", ""))
