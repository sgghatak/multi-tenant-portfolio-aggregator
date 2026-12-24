"""Consolidated Look-Through Exposure Engine.

Computes True Economic Exposure to companies by rolling up direct demat shares
with underlying stock allocations inside domestic mutual funds and global ETFs.
"""

import logging
import re
from datetime import date, datetime
from typing import Dict, List, Optional, Any
from collections import defaultdict

from modules.models import AggregatedPortfolio, BrokerSource
from modules.connectors.mf_disclosures import get_all_mutual_fund_disclosures

logger = logging.getLogger(__name__)

# Normalize common company names across direct broker tickers and AMC disclosure labels
COMPANY_NAME_NORMALIZATION = {
    "HDFCBANK": "HDFC Bank Ltd",
    "HDFC BANK": "HDFC Bank Ltd",
    "HDFC BANK LTD": "HDFC Bank Ltd",
    "ICICIBANK": "ICICI Bank Ltd",
    "ICICI BANK": "ICICI Bank Ltd",
    "ICICI BANK LTD": "ICICI Bank Ltd",
    "INFY": "Infosys Ltd",
    "INFOSYS": "Infosys Ltd",
    "INFOSYS LTD": "Infosys Ltd",
    "TCS": "Tata Consultancy Services Ltd",
    "TATA CONSULTANCY SERVICES": "Tata Consultancy Services Ltd",
    "RELIANCE": "Reliance Industries Ltd",
    "RELIANCE INDUSTRIES": "Reliance Industries Ltd",
    "RELIANCE INDUSTRIES LTD": "Reliance Industries Ltd",
    "ITC": "ITC Ltd",
    "ITC LTD": "ITC Ltd",
    "LT": "Larsen & Toubro Ltd",
    "LARSEN & TOUBRO": "Larsen & Toubro Ltd",
    "BHARTIARTL": "Bharti Airtel Ltd",
    "BHARTI AIRTEL": "Bharti Airtel Ltd",
    "KOTAKBANK": "Kotak Mahindra Bank Ltd",
    "KOTAK MAHINDRA BANK": "Kotak Mahindra Bank Ltd",
    "SBIN": "State Bank of India",
    "STATE BANK OF INDIA": "State Bank of India",
    "BAJFINANCE": "Bajaj Finance Ltd",
    "BAJAJ FINANCE": "Bajaj Finance Ltd",
    "POWERGRID": "Power Grid Corporation of India Ltd",
    "POWER GRID CORP": "Power Grid Corporation of India Ltd",
    "NTPC": "NTPC Ltd",
    "NTPC LTD": "NTPC Ltd",
    "COALINDIA": "Coal India Ltd",
    "COAL INDIA": "Coal India Ltd",
    "AXISBANK": "Axis Bank Ltd",
    "AXIS BANK": "Axis Bank Ltd",
    "SUNPHARMA": "Sun Pharmaceutical Industries Ltd",
    "SUN PHARMA": "Sun Pharmaceutical Industries Ltd",
    "TATAMOTORS": "Tata Motors Ltd",
    "TATA MOTORS": "Tata Motors Ltd",
    "TATASTEEL": "Tata Steel Ltd",
    "TATA STEEL": "Tata Steel Ltd",
    "HCLTECH": "HCL Technologies Ltd",
    "HCL TECHNOLOGIES": "HCL Technologies Ltd",
    "AAPL": "Apple Inc",
    "APPLE": "Apple Inc",
    "MSFT": "Microsoft Corporation",
    "MICROSOFT": "Microsoft Corporation",
    "GOOGL": "Alphabet Inc (Google)",
    "GOOG": "Alphabet Inc (Google)",
    "ALPHABET": "Alphabet Inc (Google)",
    "NVDA": "Nvidia Corporation",
    "NVIDIA": "Nvidia Corporation",
    "AMZN": "Amazon.com Inc",
    "AMAZON": "Amazon.com Inc",
    "TSLA": "Tesla Inc",
    "TESLA": "Tesla Inc",
    "META": "Meta Platforms Inc",
}


def _canonical_company_name(raw_name: str, symbol: Optional[str] = None) -> str:
    """Standardizes company names to consolidate direct and indirect entries."""
    if symbol:
        s_clean = re.sub(r'(\.NS|\.BO|-RR|-IV|-GB)$', '', symbol.upper().strip())
        if s_clean in COMPANY_NAME_NORMALIZATION:
            return COMPANY_NAME_NORMALIZATION[s_clean]

    clean_n = re.sub(r'\s+', ' ', (raw_name or "").strip()).upper()
    # Strip common suffixes
    clean_stripped = re.sub(r'\b(LTD|LIMITED|INC|CORP|CORPORATION|PLC)\b', '', clean_n).strip()

    for k, v in COMPANY_NAME_NORMALIZATION.items():
        if len(k) <= 2:
            if re.search(rf'\b{re.escape(k)}\b', clean_n):
                return v
        else:
            if k in clean_n or k in clean_stripped:
                return v

    return re.sub(r'\s+', ' ', (raw_name or symbol or "Unknown").strip()).title()


def build_consolidated_look_through(portfolio: AggregatedPortfolio, force: bool = False) -> Dict[str, Any]:
    """Builds complete consolidated economic exposure across direct equities and mutual funds."""
    total_net_worth = float(portfolio.total_current_value_inr or 1.0)
    holdings = portfolio.holdings

    # 1. Harvest Domestic Mutual Fund Holdings
    mf_schemes = []
    mf_holdings_map = {}
    for h in holdings:
        src = getattr(h, "source", None)
        ac = getattr(h, "asset_class", "")
        if src in [BrokerSource.CAMS, BrokerSource.KFINTECH] or ac == "MUTUAL_FUND":
            s_name = getattr(h, "name", "") or getattr(h, "symbol", "")
            isin = getattr(h, "isin", "")
            cur_val = float(getattr(h, "current_value_inr", 0.0) or 0.0)
            if cur_val >= 25000:
                mf_schemes.append({"name": s_name, "isin": isin, "value": cur_val})
                mf_holdings_map[isin or s_name] = (s_name, cur_val)

    # Ingest underlying disclosures for these schemes
    logger.info(f"[Look-Through] Processing disclosures for {len(mf_schemes)} mutual fund schemes...")
    disclosures = get_all_mutual_fund_disclosures(mf_schemes, force=force)

    # Aggregate company exposures
    company_data = defaultdict(lambda: {
        "canonical_name": "",
        "sector": "Unspecified",
        "direct_value_inr": 0.0,
        "direct_units": 0.0,
        "indirect_value_inr": 0.0,
        "contributing_funds": [],
    })

    # 2. Add Direct Indian and US Equities
    for h in holdings:
        src = getattr(h, "source", None)
        sym = getattr(h, "symbol", "")
        name = getattr(h, "name", "")
        ac = getattr(h, "asset_class", "")
        qty = float(getattr(h, "quantity", 0.0) or 0.0)
        val = float(getattr(h, "current_value_inr", 0.0) or 0.0)

        # Exclude commodities, debt, cash, and REITs (REITs are real estate trusts, not operating equities)
        if src in [BrokerSource.DHAN, BrokerSource.ZERODHA] and not sym.endswith("BEES") and "SGB" not in sym and ac != "DEBT":
            c_name = _canonical_company_name(name, sym)
            sec = getattr(h, "sub_category", "Equity") or "Equity"
            company_data[c_name]["canonical_name"] = c_name
            company_data[c_name]["direct_value_inr"] += val
            company_data[c_name]["direct_units"] += qty
            if company_data[c_name]["sector"] == "Unspecified":
                company_data[c_name]["sector"] = sec

        elif src in [BrokerSource.INDMONEY, BrokerSource.PAASA] and not sym.endswith(".L") and "ETF" not in name.upper():
            c_name = _canonical_company_name(name, sym)
            company_data[c_name]["canonical_name"] = c_name
            company_data[c_name]["direct_value_inr"] += val
            company_data[c_name]["direct_units"] += qty
            if company_data[c_name]["sector"] == "Unspecified":
                company_data[c_name]["sector"] = "Global Equity"

    # 3. Add Indirect Holdings from Mutual Funds
    for key, (scheme_name, scheme_val) in mf_holdings_map.items():
        fund_info = disclosures.get(key)
        if not fund_info:
            continue

        underlying_list = fund_info.get("holdings", [])
        for u in underlying_list:
            u_name = u.get("company_name", "")
            u_weight = float(u.get("weight_pct", 0.0) or 0.0) / 100.0
            u_sector = u.get("sector", "Unspecified")

            if not u_name or u_weight <= 0:
                continue

            c_name = _canonical_company_name(u_name)
            indirect_val = scheme_val * u_weight

            company_data[c_name]["canonical_name"] = c_name
            company_data[c_name]["indirect_value_inr"] += indirect_val
            if company_data[c_name]["sector"] == "Unspecified" and u_sector != "Unspecified":
                company_data[c_name]["sector"] = u_sector

            company_data[c_name]["contributing_funds"].append({
                "scheme_name": scheme_name[:35],
                "fund_weight_pct": round(u_weight * 100, 2),
                "allocated_value_inr": round(indirect_val, 2)
            })

    # 4. Consolidate and Rank
    ranked = []
    for c_name, d in company_data.items():
        total_val = d["direct_value_inr"] + d["indirect_value_inr"]
        if total_val <= 1000: # filter out microscopic fractional remnants
            continue

        total_weight_pct = (total_val / total_net_worth) * 100.0
        direct_weight_pct = (d["direct_value_inr"] / total_net_worth) * 100.0
        indirect_weight_pct = (d["indirect_value_inr"] / total_net_worth) * 100.0

        # Sort contributing funds by allocated value descending
        d["contributing_funds"].sort(key=lambda x: x["allocated_value_inr"], reverse=True)

        ranked.append({
            "company_name": c_name,
            "sector": d["sector"],
            "total_value_inr": round(total_val, 2),
            "total_weight_pct": round(total_weight_pct, 2),
            "direct_value_inr": round(d["direct_value_inr"], 2),
            "direct_weight_pct": round(direct_weight_pct, 2),
            "indirect_value_inr": round(d["indirect_value_inr"], 2),
            "indirect_weight_pct": round(indirect_weight_pct, 2),
            "funds_count": len(d["contributing_funds"]),
            "top_contributing_funds": d["contributing_funds"][:4]
        })

    # Sort descending by total exposure
    ranked.sort(key=lambda x: x["total_value_inr"], reverse=True)

    # Top 25 exposures
    top_25 = ranked[:25]
    top_25_concentration = sum(r["total_weight_pct"] for r in top_25)

    return {
        "as_of_date": date.today().isoformat(),
        "total_portfolio_value_inr": total_net_worth,
        "companies_tracked_count": len(ranked),
        "top_25_concentration_pct": round(top_25_concentration, 2),
        "top_exposures": top_25,
        "exposures": ranked,
        "all_exposures_count": len(ranked)
    }


def get_single_company_look_through(company_query: str, portfolio: AggregatedPortfolio) -> Dict[str, Any]:
    """Finds detailed direct and indirect exposure for a specific company query."""
    full_matrix = build_consolidated_look_through(portfolio)
    query_clean = _canonical_company_name(company_query).lower()

    matches = []
    for exp in full_matrix.get("top_exposures", []):
        if query_clean in exp["company_name"].lower():
            matches.append(exp)

    if not matches:
        return {"found": False, "query": company_query, "message": f"No material exposure found for '{company_query}'."}

    best_match = matches[0]
    return {"found": True, "details": best_match}
