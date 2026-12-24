"""Domestic Indian Mutual Fund Disclosures and Underlying Holdings Harvester.

Fetches underlying stock holdings, sector weightings, AUM, and Total Expense Ratio (TER)
for Indian mutual fund schemes using Groww/AMFI feeds with local 30-day disk caching.
"""

import json
import logging
import re
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any
from curl_cffi import requests
from modules.config import BASE_DIR

logger = logging.getLogger(__name__)

CACHE_DIR = BASE_DIR / "data" / "cache" / "lookthrough"
CACHE_FILE = CACHE_DIR / "mf_holdings_cache.json"
CACHE_TTL_DAYS = 30

GROWW_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# Ground truth curated Groww slugs for the user's authentic portfolio schemes
CURATED_GROWW_SLUGS = {
    "INF769K01BI1": "mirae-asset-large-midcap-fund-direct-growth",
    "INF760K01EI4": "canara-robeco-large-and-mid-cap-fund-direct-growth",
    "INF109K01Z71": "icici-prudential-us-bluechip-equity-fund-direct-growth",
    "INF769K01AX2": "mirae-asset-large-cap-fund-direct-growth",
    "INF174K01LF9": "kotak-large-mid-cap-fund-direct-growth",
    "INF740KA1QP1": "dsp-global-innovation-overseas-equity-omni-fof-direct-growth",
    "INF090I01IZ5": "franklin-asian-equity-fund-direct-growth",
    "INF247L01AG2": "motilal-oswal-s-p-500-index-fund-direct-growth",
    "INF663L01W63": "pgim-india-global-select-real-estate-securities-fof-direct-growth",
    "INF204KC1303": "nippon-india-taiwan-equity-fund-direct-growth",
    "INF03VN01910": "whiteoak-capital-arbitrage-fund-direct-growth",
    "INF959L01FV0": "navi-total-stock-market-us-specific-equity-passive-fof-direct-growth",
    "INF174K01LT0": "kotak-mid-cap-fund-direct-growth",
    "INF204K01XF9": "nippon-india-multi-cap-fund-direct-growth",
    "INF204KA1SI1": "nippon-india-japan-equity-fund-direct-growth",
    "INF03VN01597": "whiteoak-capital-mid-cap-fund-direct-growth",
    "INF03VN01845": "whiteoak-capital-large-mid-cap-fund-direct-growth",
    "INF754K01LB7": "edelweiss-technology-fund-direct-growth",
    "INF247L01EP5": "motilal-oswal-active-momentum-fund-direct-growth",
    "INF843K01AO4": "edelweiss-mid-and-small-cap-fund-direct-growth",
    "INF0R8701327": "helios-mid-cap-fund-direct-growth",
    "INF109K011O5": "icici-prudential-top-100-fund-direct-growth",
    "INF03VN01803": "whiteoak-capital-multi-cap-fund-direct-growth",
    "INF205KA1270": "invesco-india-invesco-global-consumer-trends-fof-direct-growth",
    "INF179K01WM1": "hdfc-nifty-50-index-fund-direct-growth",
    "INF966L01580": "quant-multi-asset-allocation-fund-direct-growth",
    "INF205K01B49": "invesco-india-invesco-global-equity-i-come-fof-direct-growth",
    "INF336L01HF0": "hsbc-asia-pacific-ex-japan-dividend-yield-fund-direct-growth",
    "INF179K01WA6": "hdfc-balanced-advantage-fund-direct-growth",
    "INF205K01A24": "invesco-india-invesco-pan-european-equity-fof-direct-growth",
    "INF194KB1IE2": "bandhan-innovation-fund-direct-growth",
    "INF761K01EP7": "bank-of-india-small-cap-fund-direct-growth",
    "INF179KC1JO7": "hdfc-innovation-fund-direct-growth",
    "INF03VN01738": "whiteoak-capital-balanced-advantage-fund-direct-growth",
    "INF769K01FG6": "mirae-asset-overnight-fund-direct-growth",
    "WhiteOak Capital Dividend Yield Fund": "whiteoak-capital-dividend-yield-fund-direct-growth",
    "HDFC BSE REITS and Commercial Real Estate Index Fund": "hdfc-bse-reits-and-commercial-real-estate-index-fund-direct-growth",

    # Indian Domestic ETFs
    "INF732E01045": "nippon-india-etf-junior-bees",
    "INF109K012R6": "icici-prudential-nifty-50-etf",
    "INF109KB15Y7": "icici-prudential-nifty-next-50-etf",
    "INF109KC1NS5": "icici-prudential-nifty-next-50-etf",
    "INF200K01VT2": "sbi-etf-sensex",
    "INF109K015Y5": "icici-prudential-bharat-22-etf",
    "INF204KB1V68": "nippon-india-nifty-midcap-150-index-fund-direct-growth",
    "INF247L01AP3": "motilal-oswal-nifty-200-momentum-30-index-fund-direct-growth",
    "INF174K01LS2": "kotak-nifty-alpha-50-index-fund-direct-growth",
    "Edelweiss Nifty REITs & Realty Index Fund": "edelweiss-nifty-reits-realty-index-fund-direct-growth",
}


def load_mf_holdings_cache() -> Dict[str, Any]:
    if not CACHE_FILE.exists():
        return {}
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            cached_time = datetime.fromisoformat(data.get("updated_at", "1970-01-01T00:00:00"))
            if datetime.now() - cached_time < timedelta(days=CACHE_TTL_DAYS):
                return data.get("funds", {})
    except Exception as e:
        logger.warning(f"[MF Disclosures] Error reading cache: {e}")
    return {}


def save_mf_holdings_cache(funds: Dict[str, Any]):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": datetime.now().isoformat(),
            "funds": funds
        }
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
    except Exception as e:
        logger.warning(f"[MF Disclosures] Error writing cache: {e}")


from concurrent.futures import ThreadPoolExecutor, as_completed

def search_groww_scheme_slug(scheme_name: str) -> Optional[str]:
    """Finds the Groww scheme slug with strict title validation."""
    clean_query = re.sub(r'\(Non\s*Demat\)|\(Demat\)|\[.*?\]', '', scheme_name or "", flags=re.I)
    clean_query = re.sub(r'[-\s]+(Direct|Regular)\b', ' ', clean_query, flags=re.I)
    clean_query = re.sub(r'[-\s]+(Plan|Growth|Option|IDCW|FoF|Fund of Fund)\b', ' ', clean_query, flags=re.I)
    clean_query = re.sub(r'[-\s]+', ' ', clean_query).strip()

    search_url = f"https://groww.in/v1/api/search/v1/entity?app=false&entity_type=scheme&page=0&q={requests.utils.quote(clean_query)}&size=6"
    try:
        r = requests.get(search_url, headers=GROWW_HEADERS, impersonate="chrome120", timeout=6)
        if r.status_code == 200:
            data = r.json()
            docs = data.get("content", [])
            query_words = set(re.findall(r'[a-zA-Z]{3,}', clean_query.lower()))
            stop_words = {"fund", "direct", "growth", "plan", "equity", "option", "index"}
            core_words = query_words - stop_words

            for d in docs:
                s_id = d.get("search_id", "")
                title = (d.get("title") or "").lower()
                title_words = set(re.findall(r'[a-zA-Z]{3,}', title))
                # Validate core words match
                if core_words:
                    matched_core = core_words.intersection(title_words)
                    if len(matched_core) / len(core_words) >= 0.6:
                        if "direct" in s_id.lower() or "direct" in title:
                            return s_id
            # Second pass if direct is in first high-scoring match
            for d in docs:
                title = (d.get("title") or "").lower()
                title_words = set(re.findall(r'[a-zA-Z]{3,}', title))
                if core_words and len(core_words.intersection(title_words)) / len(core_words) >= 0.5:
                    return d.get("search_id")
    except Exception as e:
        logger.debug(f"[MF Disclosures] Search failed for '{clean_query}': {e}")
    return None


def fetch_scheme_portfolio_holdings(slug: str) -> Optional[Dict[str, Any]]:
    """Extracts underlying portfolio holdings, weights, and TER from Groww scheme page."""
    url = f"https://groww.in/mutual-funds/{slug}"
    try:
        r = requests.get(url, headers=GROWW_HEADERS, impersonate="chrome120", timeout=6)
        if r.status_code == 200:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(r.text, "html.parser")
            next_data = soup.find("script", id="__NEXT_DATA__")
            if next_data and next_data.string:
                payload = json.loads(next_data.string)
                mf_data = payload.get("props", {}).get("pageProps", {}).get("mfServerSideData", {})
                if not mf_data:
                    return None

                raw_holdings = mf_data.get("holdings", [])
                clean_holdings = []
                for h in raw_holdings:
                    c_name = h.get("company_name", "").strip()
                    weight = float(h.get("corpus_per", 0.0) or 0.0)
                    sector = h.get("sector_name", "Unspecified").strip()
                    nature = h.get("nature_name", "EQUITY").strip()
                    stock_search_id = h.get("stock_search_id", "")
                    if c_name and weight > 0:
                        clean_holdings.append({
                            "company_name": c_name,
                            "stock_search_id": stock_search_id,
                            "weight_pct": round(weight, 3),
                            "sector": sector,
                            "nature": nature
                        })

                return {
                    "scheme_name": mf_data.get("scheme_name"),
                    "fund_house": mf_data.get("fund_house"),
                    "fund_manager": mf_data.get("fund_manager"),
                    "category": mf_data.get("category"),
                    "sub_category": mf_data.get("sub_category"),
                    "aum_cr": mf_data.get("aum"),
                    "expense_ratio": mf_data.get("expense_ratio"),
                    "holdings_count": len(clean_holdings),
                    "holdings": clean_holdings
                }
    except Exception as e:
        logger.debug(f"[MF Disclosures] Error fetching portfolio for slug '{slug}': {e}")
    return None


def _fetch_single_scheme_worker(s: Dict[str, str]) -> tuple:
    name = s.get("name") or s.get("scheme") or ""
    isin = s.get("isin", "")
    key = isin if isin else name
    if not key:
        return (None, None)

    # 1. Curated slug check
    slug = None
    if isin and isin in CURATED_GROWW_SLUGS:
        slug = CURATED_GROWW_SLUGS[isin]
    else:
        for cur_key, cur_slug in CURATED_GROWW_SLUGS.items():
            if cur_key.lower() in name.lower():
                slug = cur_slug
                break

    # 2. Strict search fallback
    if not slug:
        slug = search_groww_scheme_slug(name)

    if slug:
        fund_data = fetch_scheme_portfolio_holdings(slug)
        if fund_data and fund_data.get("holdings"):
            fund_data["isin"] = isin
            return (key, fund_data)
    return (key, None)


def get_all_mutual_fund_disclosures(schemes: List[Dict[str, str]], force: bool = False) -> Dict[str, Any]:
    """Returns underlying holdings map for all active mutual funds in the portfolio."""
    cached = load_mf_holdings_cache() if not force else {}
    results = dict(cached)

    schemes_to_fetch = []
    for s in schemes:
        name = s.get("name") or s.get("scheme") or ""
        isin = s.get("isin", "")
        key = isin if isin else name
        if key and (key not in results or force):
            schemes_to_fetch.append(s)

    if schemes_to_fetch:
        logger.info(f"[MF Disclosures] Concurrently fetching disclosures for {len(schemes_to_fetch)} mutual fund schemes...")
        with ThreadPoolExecutor(max_workers=6) as executor:
            future_to_scheme = {executor.submit(_fetch_single_scheme_worker, s): s for s in schemes_to_fetch}
            for future in as_completed(future_to_scheme):
                try:
                    key, fund_data = future.result()
                    if key and fund_data:
                        results[key] = fund_data
                        logger.info(f"[MF Disclosures] Ingested {fund_data['holdings_count']} holdings for {fund_data.get('scheme_name', key)[:30]}")
                except Exception as e:
                    logger.debug(f"[MF Disclosures] Worker error: {e}")

        save_mf_holdings_cache(results)

    return results
