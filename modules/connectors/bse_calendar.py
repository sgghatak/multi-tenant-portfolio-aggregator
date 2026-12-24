"""BSE India Corporate Actions and Results Calendar Harvester.

Fetches corporate earnings announcements, dividend ex-dates, and REIT/InvIT distributions
using BSE public endpoints with robust local caching.
"""

import json
import logging
import os
import re
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any
from curl_cffi import requests

from modules.config import BASE_DIR

logger = logging.getLogger(__name__)

CACHE_DIR = BASE_DIR / "data" / "cache" / "calendar"
CACHE_FILE = CACHE_DIR / "bse_calendar_cache.json"
CACHE_TTL_HOURS = 24

# Canonical BSE Scrip codes for portfolio Direct Stocks and REITs/InvITs
BSE_SCRIP_CODES = {
    # Direct Stocks
    "INFY": "500209",
    "TCS": "532540",
    "HDFCBANK": "500180",
    "ICICIBANK": "532174",
    "RELIANCE": "500325",
    "ITC": "500875",
    "LT": "500510",
    "BHARTIARTL": "532454",
    "KOTAKBANK": "500247",
    "SBIN": "500112",
    "BAJFINANCE": "500034",
    "ASIANPAINT": "500820",
    "MARUTI": "532500",
    "HINDUNILVR": "500696",
    "TITAN": "500114",
    "TATAMOTORS": "500570",
    "SUNPHARMA": "524715",
    "AXISBANK": "532215",
    "WIPRO": "507685",
    "HCLTECH": "532281",
    "NTPC": "532555",
    "POWERGRID": "532898",
    "ONGC": "500312",
    "COALINDIA": "533278",
    "TATASTEEL": "500470",
    "JSWSTEEL": "500228",
    "ADANIENT": "512599",
    # REITs & InvITs
    "EMBASSY": "542602",
    "MINDSPACE": "543216",
    "BIRET": "543261",
    "NXST": "543913",
    "PGINVIT": "543290",
    "INDIGRID": "540565",
    "IRBINVIT": "540526",
    "BHARAT": "544133",
    "INDUSINVIT": "544208",
    "BAGMANE": "544299",
    "ANANTAM": "544301",
    "CITIUSINVT": "544321",
}

BSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Referer": "https://www.bseindia.com/",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}


def _clean_symbol(sym: str) -> str:
    s = (sym or "").upper().strip()
    s = re.sub(r'(\.NS|\.BO|-RR|-IV|-GB)$', '', s)
    return s


def load_bse_calendar_cache() -> Dict[str, Any]:
    if not CACHE_FILE.exists():
        return {}
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            cached_time = datetime.fromisoformat(data.get("updated_at", "1970-01-01T00:00:00"))
            if datetime.now() - cached_time < timedelta(hours=CACHE_TTL_HOURS):
                return data.get("events", {})
    except Exception as e:
        logger.warning(f"[BSE Calendar] Error reading cache: {e}")
    return {}


def save_bse_calendar_cache(events: Dict[str, Any]):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": datetime.now().isoformat(),
            "events": events
        }
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
    except Exception as e:
        logger.warning(f"[BSE Calendar] Error writing cache: {e}")


def fetch_bse_corporate_actions(from_date: Optional[date] = None, to_date: Optional[date] = None) -> List[Dict[str, Any]]:
    """Fetches upcoming corporate actions (Dividends, Splits, Bonus) from BSE API."""
    if not from_date:
        from_date = date.today() - timedelta(days=7)
    if not to_date:
        to_date = date.today() + timedelta(days=45)

    f_str = from_date.strftime("%Y%m%d")
    t_str = to_date.strftime("%Y%m%d")
    url = f"https://api.bseindia.com/BseIndiaAPI/api/CorpAction/w?scripcode=&fromdate={f_str}&todate={t_str}"

    try:
        r = requests.get(url, headers=BSE_HEADERS, impersonate="chrome120", timeout=12)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list):
                return data
    except Exception as e:
        logger.warning(f"[BSE Calendar] Failed to fetch corporate actions: {e}")
    return []


def fetch_screener_stock_fundamentals(symbol: str) -> Dict[str, Any]:
    """Fetches key valuation, growth, and dividend metrics from Screener.in."""
    clean_sym = _clean_symbol(symbol)
    url = f"https://www.screener.in/company/{clean_sym}/consolidated/"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    try:
        r = requests.get(url, headers=headers, impersonate="chrome120", timeout=10)
        if r.status_code == 404:
            # Try standalone URL if consolidated 404s
            url = f"https://www.screener.in/company/{clean_sym}/"
            r = requests.get(url, headers=headers, impersonate="chrome120", timeout=10)

        if r.status_code == 200:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(r.text, "html.parser")
            ratios = {}
            for li in soup.find_all("li", class_="flex"):
                name_el = li.find("span", class_="name")
                val_el = li.find("span", class_="nowrap value") or li.find("span", class_="number")
                if name_el and val_el:
                    clean_name = re.sub(r'\s+', ' ', name_el.text).strip()
                    clean_val = re.sub(r'\s+', ' ', val_el.text).strip()
                    ratios[clean_name] = clean_val

            return {
                "symbol": clean_sym,
                "market_cap": ratios.get("Market Cap", "N/A"),
                "current_price": ratios.get("Current Price", "N/A"),
                "pe_ratio": ratios.get("Stock P/E", "N/A"),
                "book_value": ratios.get("Book Value", "N/A"),
                "dividend_yield": ratios.get("Dividend Yield", "N/A"),
                "roce": ratios.get("ROCE", "N/A"),
                "roe": ratios.get("ROE", "N/A"),
                "debt_to_equity": ratios.get("Debt to equity", ratios.get("Debt / Eq", "N/A")),
            }
    except Exception as e:
        logger.warning(f"[Screener] Failed to fetch fundamentals for {clean_sym}: {e}")
    return {"symbol": clean_sym}


def get_upcoming_bse_events(symbols: List[str], force: bool = False) -> List[Dict[str, Any]]:
    """Returns normalized upcoming calendar events for held Indian stocks and REITs."""
    cached = load_bse_calendar_cache() if not force else {}
    today_str = date.today().isoformat()

    clean_map = {_clean_symbol(s): s for s in symbols}
    target_clean_symbols = set(clean_map.keys())

    # Check if cache is fresh and covers our symbols
    if cached and not force:
        res = []
        for sym, ev_list in cached.items():
            if sym in target_clean_symbols:
                for ev in ev_list:
                    if ev.get("date", "") >= today_str:
                        res.append(ev)
        if res:
            return sorted(res, key=lambda x: x.get("date", ""))

    logger.info(f"[BSE Calendar] Harvesting fresh corporate events for {len(target_clean_symbols)} symbols...")
    raw_actions = fetch_bse_corporate_actions()
    events_by_symbol = {s: [] for s in target_clean_symbols}
    all_events = []

    for action in raw_actions:
        bse_code = str(action.get("Code", "")).strip()
        sec_name = str(action.get("Security", "")).upper().strip()
        purpose = str(action.get("Purpose", "")).strip()
        ex_date_raw = str(action.get("ExDate", "")).strip()

        matched_sym = None
        # Match by BSE Scrip Code
        for sym, code in BSE_SCRIP_CODES.items():
            if code == bse_code and sym in target_clean_symbols:
                matched_sym = sym
                break
        
        # Match by Security name if not matched by code
        if not matched_sym:
            if sec_name in target_clean_symbols:
                matched_sym = sec_name

        if matched_sym and ex_date_raw:
            try:
                # Parse date format dd/mm/yyyy
                d_obj = datetime.strptime(ex_date_raw, "%d/%m/%Y").date()
                d_iso = d_obj.isoformat()
            except Exception:
                continue

            # Parse dividend amount
            amt_match = re.search(r'Rs\.?\s*-?\s*([0-9\.]+)', purpose, re.I)
            dps = float(amt_match.group(1)) if amt_match else 0.0

            is_reit = matched_sym in ["EMBASSY", "MINDSPACE", "BIRET", "NXST", "PGINVIT", "INDIGRID", "IRBINVIT", "BHARAT", "INDUSINVIT"]
            ev_type = "REIT_DPU" if is_reit else "DIVIDEND"

            event = {
                "symbol": clean_map.get(matched_sym, matched_sym),
                "clean_symbol": matched_sym,
                "date": d_iso,
                "event_type": ev_type,
                "purpose": purpose,
                "rate_per_unit": dps,
                "currency": "INR",
                "tax_treatment": "Slab Taxable" if not is_reit else "Hybrid (Interest/Dividend/Capital Repayment)",
                "source": "BSE_INDIA"
            }
            events_by_symbol[matched_sym].append(event)
            if d_iso >= today_str:
                all_events.append(event)

    # Save to cache
    save_bse_calendar_cache(events_by_symbol)
    return sorted(all_events, key=lambda x: x.get("date", ""))
