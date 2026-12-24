"""Quarterly Results & Financial Earnings Tracker Engine.

Ingests and normalizes multi-quarter financial performance for Indian Equities,
Post-IPO/Unlisted Corporate Holdings, REITs, and InvITs across portfolio holdings
using Screener.in and BSE India exchange feeds.
"""

import json
import logging
import math
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from curl_cffi import requests
from bs4 import BeautifulSoup

from modules.config import settings

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_FILE = BASE_DIR / "data/cache/quarterly_results_cache.json"
CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
OVERRIDES_FILE = BASE_DIR / "data/quarterly_results_overrides.json"
HISTORICAL_DIVS_FILE = BASE_DIR / "data/historical_dividends.json"


def load_quarterly_overrides() -> Dict[str, Any]:
    """Loads manual and direct exchange filing overrides for quarterly corporate disclosures."""
    if OVERRIDES_FILE.exists():
        try:
            with open(OVERRIDES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"[Quarterly Engine] Failed to load overrides file {OVERRIDES_FILE}: {e}")
    return {}


def load_historical_dividends() -> Dict[str, Any]:
    """Loads multi-year financial year dividend & DPU payout histories."""
    if HISTORICAL_DIVS_FILE.exists():
        try:
            with open(HISTORICAL_DIVS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"[Quarterly Engine] Failed to load historical dividends {HISTORICAL_DIVS_FILE}: {e}")
    return {}


# Symbol mapping overrides for Screener where broker symbol differs or is unlisted/BSE scrip
SYMBOL_MAP = {
    # REITs / InvITs broker ticker normalization
    "MINDSPACE-RR": "MINDSPACE",
    "EMBASSY-RR": "EMBASSY",
    "BIRET-RR": "BIRET",
    "NXST-RR": "NXST",
    "PGINVIT-IV": "PGINVIT",
    "ANANTAM-IV": "ANANTAM",
    "KRT-RR": "KRT",
    "INDUSINVIT": "INDUSINVIT",
    "RIIT": "RIIT",
    "BAGMANE": "BAGMANE",
    "CITIUSINVT": "CITIUSINVT",
    "IRBINVIT": "IRBINVIT",

    # Stocks / Post-IPO & Unlisted corporate mapping
    "ICICIAMC": "ICICIAMC",
    "SBIFUNDS": "SBIFUNDS",
    "FRACTAL": "FRACTAL",
    "JPL": "JPL",
    "NSE": "544937",           # National Stock Exchange of India Ltd (BSE Scrip 544937)
    "ADROITIND": "ADROITINFO", # Adroit Infotech Ltd
    "BONFIG": "BONFIG",        # Bonfiglioli Transmissions
    "KANOHAR": "KANOHAR",      # Kanohar Electricals
    "HORIZONIND": "HORIZONIND",# Horizon Industrial Parks
    "RENTOMOJO": "RENTOMOJO",  # Rentomojo Ltd
    "TRUALT": "TRUALT",        # TruAlt Bioenergy Ltd
    "STYL": "STYL",            # Seshaasai Technologies Ltd
    "CCAVENUE": "CCAVENUE",    # Infibeam Avenues (Screener slug CCAVENUE)
    "BHARAT": "511501",        # Bharat Bhushan Finance & Commodity Brokers (BSE 511501)
}

# All domestic equity shares are listed equities
PRE_OR_POST_IPO_SYMBOLS = set()


def clean_label(text: str) -> str:
    """Cleans table row titles from Screener HTML."""
    text = text.replace("\xa0", " ")
    text = re.sub(r"^[+\-\s]+|[+\-\s]+$", "", text)
    return text.strip()


def parse_float_safe(val: Any) -> Optional[float]:
    """Safely converts string or number to float."""
    if val is None:
        return None
    val_str = str(val).replace(",", "").replace("%", "").strip()
    if not val_str or val_str in ("-", "--", "N/A", "nan", "null"):
        return None
    try:
        f = float(val_str)
        return None if math.isnan(f) else f
    except (ValueError, TypeError):
        return None


def fetch_screener_quarterly_data(symbol: str) -> Optional[Dict[str, Any]]:
    """
    Scrapes multi-quarter P&L table from Screener.in using chrome120 fingerprint.
    Checks consolidated first, falling back to standalone if consolidated lacks quarterly columns.
    """
    clean_sym = SYMBOL_MAP.get(symbol, symbol)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }

    sec = None
    quarters = []
    scraped_docs = []
    # Check consolidated first, then standalone
    for suffix in ["consolidated/", ""]:
        url = f"https://www.screener.in/company/{clean_sym}/{suffix}"
        try:
            r = requests.get(url, headers=headers, impersonate="chrome120", timeout=12)
            if r.status_code == 200:
                soup = BeautifulSoup(r.text, "html.parser")
                if not scraped_docs:
                    docs_sec = soup.find("section", id="documents")
                    if docs_sec:
                        for a in docs_sec.find_all("a", href=True):
                            href = a["href"].strip()
                            txt = a.get_text(" ", strip=True)
                            if not href.startswith("http"):
                                href = "https://www.screener.in" + href
                            href_lower = href.lower()
                            if (
                                "bseindia.com" in href_lower
                                or "nseindia.com" in href_lower
                                or href_lower.endswith(".pdf")
                                or "annpdfopen" in href_lower
                                or "attachlive" in href_lower
                                or "presentation" in href_lower
                                or "transcript" in href_lower
                            ) and "/corp-announcements/" not in href_lower:
                                txt_lower = txt.lower()
                                doc_type = "OTHER"
                                if "presentation" in txt_lower or "ppt" in txt_lower:
                                    doc_type = "PRESENTATION"
                                elif any(w in txt_lower for w in ["result", "distribution", "dpu", "financial", "unaudited", "audited", "outcome of board"]):
                                    doc_type = "OUTCOME"
                                elif "transcript" in txt_lower:
                                    doc_type = "TRANSCRIPT"
                                elif "annual report" in txt_lower:
                                    doc_type = "ANNUAL_REPORT"
                                elif any(w in txt_lower for w in ["reg 23", "compliances", "asset cover", "director", "valuation", "material", "variation"]):
                                    doc_type = "DISCLOSURE"

                                clean_title = re.sub(r'^(Reg\s+[\w\(\)]+:|Compliances-[\w\.\s\-]+:|Disclosure of\s+[\w\(\)]+:)\s*', '', txt, flags=re.IGNORECASE).strip()
                                if clean_title.startswith("PPT -->") or clean_title == "PPT":
                                    clean_title = "Investor Presentation"
                                elif clean_title.startswith("Transcript -->") or clean_title == "Transcript":
                                    clean_title = "Earnings Call Transcript"
                                
                                clean_title = clean_title.strip(" -:")
                                if not clean_title:
                                    clean_title = "Investor Presentation" if doc_type == "PRESENTATION" else "Financial Filing"
                                
                                scraped_docs.append({
                                    "title": clean_title[:80],
                                    "url": href,
                                    "type": doc_type
                                })

                q_sec = soup.find("section", {"id": "quarters"}) or soup.find("section", {"id": "quarters-row"})
                if q_sec and q_sec.find("table"):
                    t = q_sec.find("table")
                    q_th = [th.text.strip() for th in t.find("thead").find_all("th") if th.text.strip()]
                    if len(q_th) >= 2:
                        sec = q_sec
                        quarters = q_th
                        break
        except Exception as e:
            logger.debug(f"[Quarterly Engine] Request failed for {clean_sym} ({url}): {e}")

    if not sec:
        if scraped_docs:
            return {
                "symbol": symbol,
                "screener_symbol": clean_sym,
                "quarters": [],
                "data": {},
                "documents": scraped_docs
            }
        return None

    try:
        table = sec.find("table")
        if not table or not quarters:
            return None

        rows_data: Dict[str, List[str]] = {}
        tbody = table.find("tbody")
        if not tbody:
            return None

        for tr in tbody.find_all("tr"):
            tds = tr.find_all("td")
            if not tds:
                continue
            lbl = clean_label(tds[0].text)
            vals = [td.text.strip().replace(",", "") for td in tds[1:]]
            rows_data[lbl] = vals

        return {
            "symbol": symbol,
            "screener_symbol": clean_sym,
            "quarters": quarters,
            "data": rows_data,
            "documents": scraped_docs
        }
    except Exception as e:
        logger.warning(f"[Quarterly Engine] Error parsing {symbol} HTML: {e}")
        return None


def get_tracked_portfolio_assets(holdings: List[Any]) -> List[Dict[str, Any]]:
    """Filters portfolio holdings to extract distinct Indian Equities, REITs, and InvITs."""
    aggregated: Dict[str, Dict[str, Any]] = {}
    total_portfolio_val = 0.0

    for h in holdings:
        val = float(getattr(h, "current_value", 0.0) or 0.0)
        total_portfolio_val += val

        sym = getattr(h, "symbol", "") or ""
        clean_sym = sym.replace("-RR", "").replace("-IV", "").strip()
        name = getattr(h, "name", "") or sym
        isin = getattr(h, "isin", "") or ""
        source = getattr(h, "source", "") or ""
        curr = getattr(h, "currency", "INR") or "INR"
        qty = float(getattr(h, "quantity", 0.0) or 0.0)
        ac = str(getattr(h, "asset_class", "")).upper()
        sub = str(getattr(h, "sub_category", "")).upper()

        # Skip funds, US assets, fixed income / PPF / SGB / NPS
        if source in ["CAMS", "KFintech", "NPS", "PPF", "INDmoney", "DriveWealth", "Paasa"]:
            continue
        if isin.startswith("INF"):  # Mutual Fund
            continue
        if "Index Fund" in name or "Mutual Fund" in name:
            continue
        if curr != "INR":
            continue
        if "SGB" in sym.upper() or "GOLD" in sym.upper() or "BOND" in ac:
            continue
        if "EPF" in sym or "SAF" in sym or "GRATUITY" in sym or "INSURANCE" in sym or "CASH" in sym:
            continue

        is_reit = (
            "REIT" in ac or "INVIT" in ac or "REIT" in sub or "INVIT" in sub
            or clean_sym in [
                "EMBASSY", "MINDSPACE", "BIRET", "NEXUS", "NXST", "PGINVIT",
                "INDIGRID", "IRBINVIT", "INDUSINVIT", "BAGMANE", "RIIT",
                "CITIUSINVT", "KRT", "ANANTAM"
            ]
        )

        asset_type = "REIT/InvIT" if is_reit else "Equity"

        if clean_sym not in aggregated:
            aggregated[clean_sym] = {
                "symbol": clean_sym,
                "raw_symbol": sym,
                "name": name,
                "asset_type": asset_type,
                "shares": 0.0,
                "current_value": 0.0,
                "sources": set(),
            }
        aggregated[clean_sym]["shares"] += qty
        aggregated[clean_sym]["current_value"] += val
        aggregated[clean_sym]["sources"].add(source)

    assets_list = list(aggregated.values())
    for a in assets_list:
        a["sources"] = sorted(list(a["sources"]))
        a["weight_pct"] = round((a["current_value"] / total_portfolio_val * 100), 2) if total_portfolio_val > 0 else 0.0

    # Sort descending by current value
    assets_list.sort(key=lambda x: x["current_value"], reverse=True)
    return assets_list


def compute_quarterly_metrics(
    asset: Dict[str, Any], 
    raw_scraped: Optional[Dict[str, Any]], 
    reit_meta: Optional[Dict[str, Any]],
    override: Optional[Dict[str, Any]] = None,
    historical_divs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Transforms raw Screener table rows or direct exchange filings into a structured multi-quarter series."""
    sym = asset["symbol"]
    name = asset["name"]
    asset_type = asset["asset_type"]
    is_pre_or_post_ipo = sym in PRE_OR_POST_IPO_SYMBOLS

    # Calculate CMP
    shares_count = float(asset.get("shares") or 0.0)
    curr_value = float(asset.get("current_value") or 0.0)
    cmp_price = round(curr_value / shares_count, 2) if shares_count > 0 else 0.0

    # Historical dividends & yield on current stock price
    h_meta = (historical_divs or {}).get(sym, {})
    payouts = h_meta.get("payouts", {})
    annual_div = payouts.get("FY26")
    div_yield_cmp = round((annual_div / cmp_price * 100.0), 2) if (annual_div is not None and cmp_price > 0) else None

    # Calculate 5-yr average yield on CMP (FY22 to FY26)
    last_5_payouts = [payouts.get(f"FY{y}") for y in range(22, 27) if payouts.get(f"FY{y}") is not None]
    five_yr_avg_yield = round((sum(last_5_payouts) / len(last_5_payouts) / cmp_price * 100.0), 2) if (last_5_payouts and cmp_price > 0) else None

    # If completely not found on Screener, no REIT metadata, and no override
    if not raw_scraped and not reit_meta and not override:
        return {
            "symbol": sym,
            "name": name,
            "asset_type": asset_type,
            "is_unlisted_origin": False,
            "status": "NOT_FOUND",
            "status_label": "Awaiting Filing",
            "shares": asset["shares"],
            "current_value": asset["current_value"],
            "weight_pct": asset["weight_pct"],
            "sources": asset["sources"],
            "cmp": cmp_price,
            "annual_dividend": annual_div,
            "dividend_yield_cmp": div_yield_cmp,
            "five_yr_avg_yield": five_yr_avg_yield,
            "dividend_history": payouts,
            "listing_year": h_meta.get("listing_year"),
            "latest_quarter": "Awaiting Disclosure",
            "declaration_date": None,
            "board_meeting_date": None,
            "revenue_cr": None,
            "revenue_qoq_pct": None,
            "revenue_yoy_pct": None,
            "pat_cr": None,
            "pat_qoq_pct": None,
            "pat_yoy_pct": None,
            "opm_pct": None,
            "eps": None,
            "dpu": None,
            "history": [],
            "note": "Quarterly public disclosures currently not published on Screener.",
            "filing_url": None,
            "presentation_url": None,
            "documents": [],
        }

    # If REIT/InvIT has no Screener page but has disclosures meta
    if not raw_scraped and reit_meta and not override:
        dpu = float(reit_meta.get("dpu", 0.0))
        p_status = reit_meta.get("payout_status", "PROJECTED_RUNRATE")
        status_label = "Declared" if "CONFIRMED" in p_status else ("BM Intimated" if "BOARD" in p_status else "Run-Rate")
        return {
            "symbol": sym,
            "name": name,
            "asset_type": asset_type,
            "is_unlisted_origin": False,
            "status": p_status,
            "status_label": status_label,
            "shares": asset["shares"],
            "current_value": asset["current_value"],
            "weight_pct": asset["weight_pct"],
            "sources": asset["sources"],
            "cmp": cmp_price,
            "annual_dividend": annual_div,
            "dividend_yield_cmp": div_yield_cmp,
            "five_yr_avg_yield": five_yr_avg_yield,
            "dividend_history": payouts,
            "listing_year": h_meta.get("listing_year"),
            "latest_quarter": "Q2 FY25",
            "declaration_date": reit_meta.get("announcement_date"),
            "board_meeting_date": reit_meta.get("board_meeting_date"),
            "revenue_cr": None,
            "revenue_qoq_pct": None,
            "revenue_yoy_pct": None,
            "pat_cr": None,
            "pat_qoq_pct": None,
            "pat_yoy_pct": None,
            "opm_pct": None,
            "eps": None,
            "dpu": dpu if dpu > 0 else None,
            "history": [],
            "note": reit_meta.get("note", ""),
            "filing_url": None,
            "presentation_url": None,
            "documents": [],
        }

    quarters = raw_scraped.get("quarters", []) if raw_scraped else []
    data_rows = raw_scraped.get("data", {}) if raw_scraped else {}

    sales_series = data_rows.get("Sales") or data_rows.get("Revenue") or []
    pat_series = data_rows.get("Net Profit") or data_rows.get("Profit after tax") or []
    opm_series = data_rows.get("OPM %") or []
    eps_series = data_rows.get("EPS in Rs") or []

    num_q = len(quarters)
    history = []

    for i in range(num_q):
        q_label = quarters[i]
        sales = parse_float_safe(sales_series[i]) if i < len(sales_series) else None
        pat = parse_float_safe(pat_series[i]) if i < len(pat_series) else None
        opm = parse_float_safe(opm_series[i]) if i < len(opm_series) else None
        eps = parse_float_safe(eps_series[i]) if i < len(eps_series) else None

        history.append({
            "quarter": q_label,
            "sales_cr": sales,
            "pat_cr": pat,
            "opm_pct": opm,
            "eps": eps,
        })

    # Layer direct exchange filing override (e.g. freshly declared BSE results ahead of Screener update)
    decl_date = None
    bm_date = None
    note = ""
    filing_url = None

    if override:
        if override.get("declaration_date"):
            decl_date = override["declaration_date"]
        if override.get("board_meeting_date"):
            bm_date = override["board_meeting_date"]
        if override.get("note"):
            note = override["note"]
        if override.get("filing_url"):
            filing_url = override["filing_url"]

        # Support historical quarters in override (e.g. prior year comparative quarters)
        for h_q in override.get("historical_quarters", []):
            if h_q.get("quarter"):
                h_entry = {
                    "quarter": h_q["quarter"],
                    "sales_cr": parse_float_safe(h_q.get("sales_cr")),
                    "pat_cr": parse_float_safe(h_q.get("pat_cr")),
                    "opm_pct": parse_float_safe(h_q.get("opm_pct")),
                    "eps": parse_float_safe(h_q.get("eps")),
                }
                h_idx = next((idx for idx, h in enumerate(history) if h.get("quarter") == h_q["quarter"]), None)
                if h_idx is not None:
                    history[h_idx] = h_entry
                else:
                    history.insert(0, h_entry)

        # Support appending/enriching quarterly data
        q_item = override.get("quarterly_data")
        if q_item and q_item.get("quarter"):
            target_q = q_item["quarter"]
            entry = {
                "quarter": target_q,
                "sales_cr": parse_float_safe(q_item.get("sales_cr")),
                "pat_cr": parse_float_safe(q_item.get("pat_cr")),
                "opm_pct": parse_float_safe(q_item.get("opm_pct")),
                "eps": parse_float_safe(q_item.get("eps")),
            }
            existing_idx = next((idx for idx, h in enumerate(history) if h.get("quarter") == target_q), None)
            if existing_idx is not None:
                history[existing_idx] = entry
            else:
                history.append(entry)

    # Latest Quarter is the last element
    latest = history[-1] if history else {}
    prev_q = history[-2] if len(history) >= 2 else {}
    
    # Check for same quarter 1 year ago (e.g. 'Sep 2025' for 'Sep 2026')
    latest_q_str = latest.get("quarter", "")
    target_yoy_label = None
    if " " in latest_q_str:
        parts = latest_q_str.split(" ")
        if len(parts) == 2 and parts[1].isdigit():
            target_yoy_label = f"{parts[0]} {int(parts[1]) - 1}"

    yoy_q = {}
    if target_yoy_label:
        yoy_q = next((h for h in history if h.get("quarter") == target_yoy_label), {})
    if not yoy_q and len(history) >= 5:
        yoy_q = history[-5]  # Same quarter last year is 4 quarters earlier

    def calc_pct_change(curr: Optional[float], base: Optional[float]) -> Optional[float]:
        if curr is None or base is None or base == 0:
            return None
        return round(((curr - base) / abs(base)) * 100, 2)

    rev_qoq = calc_pct_change(latest.get("sales_cr"), prev_q.get("sales_cr"))
    rev_yoy = calc_pct_change(latest.get("sales_cr"), yoy_q.get("sales_cr"))
    pat_qoq = calc_pct_change(latest.get("pat_cr"), prev_q.get("pat_cr"))
    pat_yoy = calc_pct_change(latest.get("pat_cr"), yoy_q.get("pat_cr"))

    # Direct YoY overrides if explicitly provided
    if override:
        if override.get("revenue_yoy_pct") is not None:
            rev_yoy = override["revenue_yoy_pct"]
        if override.get("pat_yoy_pct") is not None:
            pat_yoy = override["pat_yoy_pct"]
        if override.get("revenue_qoq_pct") is not None:
            rev_qoq = override["revenue_qoq_pct"]
        if override.get("pat_qoq_pct") is not None:
            pat_qoq = override["pat_qoq_pct"]

    # Determine declaration status
    latest_q_str = latest.get("quarter", "")
    is_sep_or_current = "Sep 2026" in latest_q_str or "Sep 2025" in latest_q_str or "Dec 2026" in latest_q_str
    
    if is_sep_or_current:
        status = "DECLARED"
        status_label = f"Declared ({latest_q_str})"
    elif "Jun 2026" in latest_q_str:
        status = "DECLARED"
        status_label = f"Declared ({latest_q_str})"
    else:
        status = "PENDING"
        status_label = f"Pending ({latest_q_str})"

    # Layer REIT meta if available
    dpu_val = None
    if reit_meta:
        if reit_meta.get("dpu"):
            dpu_val = float(reit_meta["dpu"])
        if reit_meta.get("payout_status"):
            p_status = reit_meta["payout_status"]
            if "CONFIRMED" in p_status:
                status = "DECLARED"
                status_label = "Declared (Q2 DPU)"
            elif "BOARD" in p_status:
                status = "BOARD_MEETING_SCHEDULED"
                status_label = "BM Intimated"
            else:
                status = "PROJECTED_RUNRATE"
                status_label = "Run-Rate"
        if reit_meta.get("announcement_date"):
            decl_date = reit_meta.get("announcement_date")
        if reit_meta.get("board_meeting_date"):
            bm_date = reit_meta.get("board_meeting_date")
        if reit_meta.get("note"):
            note = reit_meta.get("note")

    # Consolidate documents from overrides and Screener scraper
    company_docs = []
    seen_urls = set()

    if override:
        if override.get("presentation_url"):
            u = override["presentation_url"]
            company_docs.append({
                "title": f"Investor Presentation — {latest_q_str or 'Latest'}",
                "url": u,
                "type": "PRESENTATION"
            })
            seen_urls.add(u)
        if override.get("filing_url"):
            u = override["filing_url"]
            if u not in seen_urls:
                company_docs.append({
                    "title": f"Official Results & Outcome — {latest_q_str or 'Latest'}",
                    "url": u,
                    "type": "OUTCOME"
                })
                seen_urls.add(u)
        if override.get("documents"):
            for d in override["documents"]:
                if d.get("url") and d["url"] not in seen_urls:
                    company_docs.append(d)
                    seen_urls.add(d["url"])

    if reit_meta and reit_meta.get("filing_url"):
        u = reit_meta["filing_url"]
        if u not in seen_urls:
            company_docs.append({
                "title": f"Financial Results & DPU Distribution — {latest_q_str or 'Q2 FY27'}",
                "url": u,
                "type": "OUTCOME"
            })
            seen_urls.add(u)

    if raw_scraped and raw_scraped.get("documents"):
        for d in raw_scraped["documents"]:
            if d.get("url") and d["url"] not in seen_urls:
                company_docs.append(d)
                seen_urls.add(d["url"])

    # Balanced document selection across categories
    primary_outcomes = []
    presentations = []
    transcripts = []
    annual_reports = []
    other_disclosures = []

    for d in company_docs:
        t = d.get("type", "OTHER")
        title_lower = (d.get("title") or "").lower()
        is_primary_financial = (t == "OUTCOME") and any(w in title_lower for w in ["result", "distribution", "dpu", "financial", "unaudited", "outcome"]) and not any(w in title_lower for w in ["director", "appointment", "resignation", "valuation", "newspaper"])
        
        if is_primary_financial:
            primary_outcomes.append(d)
        elif t == "PRESENTATION":
            presentations.append(d)
        elif t == "TRANSCRIPT":
            transcripts.append(d)
        elif t == "ANNUAL_REPORT":
            annual_reports.append(d)
        else:
            other_disclosures.append(d)

    # Balanced interleave:
    # 1. Primary Financial Results / DPU (top 2)
    # 2. Latest Presentation (top 2)
    # 3. Latest Transcript (top 1)
    # 4. Other Disclosures (top 2)
    # 5. Annual Report (top 1)
    final_docs = []
    seen = set()
    for d in (primary_outcomes[:2] + presentations[:2] + transcripts[:1] + other_disclosures[:2] + annual_reports[:1]):
        if d.get("url") and d["url"] not in seen:
            final_docs.append(d)
            seen.add(d["url"])

    company_docs = final_docs

    pres_url = next((d["url"] for d in company_docs if d.get("type") == "PRESENTATION"), None)
    outcome_url = next((d["url"] for d in company_docs if d.get("type") == "OUTCOME" and any(w in (d.get("title") or "").lower() for w in ["result", "distribution", "dpu", "financial", "unaudited", "outcome"])), None)
    if not outcome_url:
        outcome_url = filing_url or next((d["url"] for d in company_docs if d.get("type") == "OUTCOME"), None)

    return {
        "symbol": sym,
        "name": name,
        "asset_type": asset_type,
        "is_unlisted_origin": False,
        "status": status,
        "status_label": status_label,
        "shares": asset["shares"],
        "current_value": asset["current_value"],
        "weight_pct": asset["weight_pct"],
        "sources": asset["sources"],
        "cmp": cmp_price,
        "annual_dividend": annual_div,
        "dividend_yield_cmp": div_yield_cmp,
        "five_yr_avg_yield": five_yr_avg_yield,
        "dividend_history": payouts,
        "listing_year": h_meta.get("listing_year"),
        "latest_quarter": latest_q_str or "N/A",
        "declaration_date": decl_date,
        "board_meeting_date": bm_date,
        "revenue_cr": latest.get("sales_cr"),
        "revenue_qoq_pct": rev_qoq,
        "revenue_yoy_pct": rev_yoy,
        "pat_cr": latest.get("pat_cr"),
        "pat_qoq_pct": pat_qoq,
        "pat_yoy_pct": pat_yoy,
        "opm_pct": latest.get("opm_pct"),
        "eps": latest.get("eps"),
        "dpu": dpu_val,
        "history": history[-8:],  # Last 8 quarters
        "note": note,
        "filing_url": outcome_url,
        "presentation_url": pres_url,
        "documents": company_docs[:8],
    }


def build_quarterly_results_report(holdings: List[Any], force: bool = False) -> Dict[str, Any]:
    """Main entrypoint: consolidates quarterly results for all Indian stocks, REITs, and InvITs."""
    now = datetime.now()

    # Load cache if fresh (< 12 hours) and not force
    if not force and CACHE_FILE.exists():
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                cached = json.load(f)
            cached_time_str = cached.get("generated_at")
            if cached_time_str:
                cached_time = datetime.fromisoformat(cached_time_str)
                overrides_mtime = OVERRIDES_FILE.stat().st_mtime if OVERRIDES_FILE.exists() else 0
                if overrides_mtime > cached_time.timestamp():
                    logger.info("[Quarterly Engine] Overrides file updated since cache generation. Invalidating cache.")
                elif (now - cached_time).total_seconds() < 43200:  # 12 hours
                    logger.info("[Quarterly Engine] Updating live prices on 12-hour cached quarterly results.")
                    tracked_list = get_tracked_portfolio_assets(holdings)
                    tracked_assets = {a["symbol"]: a for a in tracked_list}
                    for item in cached.get("results", []):
                        sym = item.get("symbol")
                        if sym in tracked_assets:
                            live_asset = tracked_assets[sym]
                            live_shares = float(live_asset.get("shares") or 0.0)
                            live_val = float(live_asset.get("current_value") or 0.0)
                            live_cmp = round(live_val / live_shares, 2) if live_shares > 0 else 0.0
                            item["shares"] = live_shares
                            item["current_value"] = live_val
                            item["cmp"] = live_cmp
                            item["weight_pct"] = live_asset.get("weight_pct", item.get("weight_pct", 0.0))
                            annual_div = item.get("annual_dividend")
                            if annual_div is not None and live_cmp > 0:
                                item["dividend_yield_cmp"] = round((annual_div / live_cmp * 100.0), 2)
                    if "summary" in cached and tracked_list:
                        cached["summary"]["total_tracked_value_inr"] = round(sum(a["current_value"] for a in tracked_list), 2)
                    return cached
        except Exception as e:
            logger.warning(f"[Quarterly Engine] Cache read failed: {e}")

    logger.info("[Quarterly Engine] Building fresh quarterly results report...")
    tracked_assets = get_tracked_portfolio_assets(holdings)

    # Load REIT disclosures & direct quarterly overrides
    reit_meta_map = {}
    try:
        from modules.calendar_engine import get_effective_reit_disclosures
        reit_meta_map = get_effective_reit_disclosures(force=force)
    except Exception as e:
        logger.warning(f"[Quarterly Engine] Could not load REIT disclosures: {e}")

    overrides_map = load_quarterly_overrides()
    historical_divs_map = load_historical_dividends()

    items = []
    total_tracked_val = sum(a["current_value"] for a in tracked_assets)

    # Process each asset
    for a in tracked_assets:
        sym = a["symbol"]
        reit_meta = reit_meta_map.get(sym)
        override = overrides_map.get(sym)
        scraped = fetch_screener_quarterly_data(sym)
        res = compute_quarterly_metrics(a, scraped, reit_meta, override, historical_divs_map)
        items.append(res)

    # Calculate portfolio aggregates
    declared_count = sum(1 for it in items if it.get("status") in ["DECLARED", "CONFIRMED_ANNOUNCED", "CONFIRMED_PAID"])
    scheduled_count = sum(1 for it in items if "BOARD" in str(it.get("status")))
    pending_count = len(items) - declared_count - scheduled_count

    # Weighted YoY Revenue and Profit Growth
    weighted_rev_growth_sum = 0.0
    weighted_pat_growth_sum = 0.0
    valid_rev_weight = 0.0
    valid_pat_weight = 0.0

    for it in items:
        val = it.get("current_value", 0.0)
        rev_yoy = it.get("revenue_yoy_pct")
        pat_yoy = it.get("pat_yoy_pct")

        if rev_yoy is not None:
            weighted_rev_growth_sum += rev_yoy * val
            valid_rev_weight += val

        if pat_yoy is not None:
            weighted_pat_growth_sum += pat_yoy * val
            valid_pat_weight += val

    weighted_rev_yoy = round(weighted_rev_growth_sum / valid_rev_weight, 2) if valid_rev_weight > 0 else None
    weighted_pat_yoy = round(weighted_pat_growth_sum / valid_pat_weight, 2) if valid_pat_weight > 0 else None

    report = {
        "generated_at": now.isoformat(),
        "summary": {
            "total_tracked_assets": len(items),
            "total_tracked_value_inr": round(total_tracked_val, 2),
            "declared_count": declared_count,
            "scheduled_count": scheduled_count,
            "pending_count": pending_count,
            "declared_pct": round((declared_count / len(items) * 100), 1) if items else 0.0,
            "weighted_revenue_growth_yoy": weighted_rev_yoy,
            "weighted_pat_growth_yoy": weighted_pat_yoy,
        },
        "historical_dividends": historical_divs_map,
        "results": items
    }

    # Persist cache
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        logger.info(f"[Quarterly Engine] Saved {len(items)} results to {CACHE_FILE}")
    except Exception as e:
        logger.error(f"[Quarterly Engine] Cache write failed: {e}")

    return report
