"""Mutual Fund Overlap and Portfolio Duplication Analytics Engine.

Calculates pairwise portfolio overlap % between equity mutual funds,
detecting redundant scheme holdings and fee drag.
"""

import json
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional, Any
from modules.models import AggregatedPortfolio, BrokerSource, AssetClass
from modules.connectors.mf_disclosures import get_all_mutual_fund_disclosures
from modules.us_etf_profiles import US_ETF_PROFILES

logger = logging.getLogger(__name__)

SIP_MANDATES_PATH = Path(__file__).resolve().parent.parent / "data/active_sip_mandates.json"


def clean_mf_name(raw_name: str) -> str:
    """Cleans mutual fund raw CAMS/KFintech/broker name for display."""
    if not raw_name:
        return ""
    # Remove bracketed AMC names e.g. [Mirae Asset Mutual Fund]
    name = re.sub(r'\[.*?\]', '', raw_name)
    # Remove Non Demat / Demat
    name = re.sub(r'\(Non\s*Demat\)|\(Demat\)', '', name, flags=re.I)
    # Remove trailing Direct Plan, Growth, Option, Plan
    name = re.sub(r'-\s*(Direct\s*Plan|Direct|Dir)\s*-\s*(Growth|Option|Growth\s*Option)', '', name, flags=re.I)
    name = re.sub(r'-\s*(Direct\s*Growth|Direct\s*Plan|Direct|Dir)', '', name, flags=re.I)
    name = re.sub(r'\b(Direct\s*Growth\s*Plan|Direct\s*Growth|Growth\s*Option|Growth\s*Plan|Growth|Direct\s*Plan|Direct|Plan)\b', '', name, flags=re.I)
    name = re.sub(r'-\s*$', '', name.strip())
    name = re.sub(r'\s+', ' ', name).strip()
    # Format uppercase strings nicely (e.g. NIPPON INDIA TAIWAN EQUITY FUND -> Nippon India Taiwan Equity Fund)
    if name.isupper():
        name = name.title()
    return name


def calculate_fund_overlap(fund_a: Dict[str, Any], fund_b: Dict[str, Any]) -> Dict[str, Any]:
    """Computes pairwise overlap between two mutual funds using standard min-weight overlap."""
    holdings_a = {h["company_name"].upper().strip(): float(h.get("weight_pct", 0.0) or 0.0) for h in fund_a.get("holdings", [])}
    holdings_b = {h["company_name"].upper().strip(): float(h.get("weight_pct", 0.0) or 0.0) for h in fund_b.get("holdings", [])}

    common_stocks = []
    total_overlap_pct = 0.0

    for name_a, weight_a in holdings_a.items():
        matched_b = None
        for name_b in holdings_b:
            if name_a == name_b or (len(name_a) > 5 and name_a[:6] == name_b[:6]):
                matched_b = name_b
                break

        if matched_b:
            weight_b = holdings_b[matched_b]
            overlap_weight = min(weight_a, weight_b)
            total_overlap_pct += overlap_weight
            common_stocks.append({
                "company_name": name_a.title(),
                "stock_name": name_a.title(),
                "stock": name_a.title(),
                "weight_in_fund_a": round(weight_a, 2),
                "weight_in_fund_b": round(weight_b, 2),
                "weight_a": round(weight_a, 2),
                "weight_b": round(weight_b, 2),
                "overlap_weight": round(overlap_weight, 2),
                "overlap_pct": round(overlap_weight, 2)
            })

    common_stocks.sort(key=lambda x: x["overlap_weight"], reverse=True)

    return {
        "fund_a": fund_a.get("scheme_name"),
        "fund_b": fund_b.get("scheme_name"),
        "fund_a_name": fund_a.get("scheme_name"),
        "fund_b_name": fund_b.get("scheme_name"),
        "overlap_pct": round(total_overlap_pct, 2),
        "common_stocks_count": len(common_stocks),
        "common_holdings_count": len(common_stocks),
        "total_stocks_fund_a": len(holdings_a),
        "total_stocks_fund_b": len(holdings_b),
        "top_overlapping_stocks": common_stocks[:12],
        "common_holdings": common_stocks[:12]
    }


def build_portfolio_overlap_matrix(portfolio: AggregatedPortfolio, force: bool = False) -> Dict[str, Any]:
    """Builds pairwise overlap matrix and unified catalog across all 8 canonical asset categories:
    1. INDIAN_MF: Domestic active mutual funds
    2. INTERNATIONAL_MF: International mutual funds & overseas feeder FoFs
    3. FOREIGN_ETF: Indian-listed foreign ETFs (MON100, MAFANG, MASPTOP50, etc.)
    4. INDIAN_ETF: Indian domestic ETFs (BHARAT22, GOLDBEES, NIFTYBEES, etc.)
    5. STOCKS: Direct Indian equities (Reliance, SBI, Jio Platforms, Infibeam, etc.)
    6. REIT: Real Estate Investment Trusts (Embassy, Brookfield, Mindspace, Nexus, etc.)
    7. INVIT: Infrastructure Investment Trusts (IndiGrid, IRB InvIT, Bharat Highways, etc.)
    8. US_ETF: Direct US ETFs & UCITS (SOXL, TQQQ, UPRO, SPYL, VTI, HEDJ, etc.)
    """
    holdings = portfolio.holdings

    # Total portfolio value in INR
    portfolio_tot = float(getattr(portfolio, "total_current_value_inr", 0.0) or 0.0)
    if portfolio_tot <= 0:
        portfolio_tot = sum(float(getattr(h, "current_value_inr", 0.0) or 0.0) for h in holdings) or 1.0

    foreign_etf_tickers = ["MON100", "FANG", "MAFANG", "MASPTOP50", "HNGSNGBEES", "MOM100", "N100", "MAHKTECH", "MONQ50"]
    intl_mf_keywords = [
        "FOF", "FUND OF FUND", "PASSIVE FOF", "OFF-SHORE", "OVERSEAS", "FEEDER",
        "US BLUECHIP", "TAIWAN", "EUROPE DYNAMIC", "ASIAN EQUITY",
        "GREATER CHINA", "GLOBAL INNOVATION", "ARTIFICIAL INTELLIGENCE", "DEVELOPED MARKET"
    ]

    groups: Dict[str, Dict[str, Dict[str, Any]]] = {
        "INDIAN_MF": {},
        "INTERNATIONAL_MF": {},
        "COMMODITY_ETF": {},
        "FOREIGN_ETF": {},
        "INDIAN_ETF": {},
        "STOCKS": {},
        "REIT": {},
        "INVIT": {},
        "US_ETF": {},
        "NPS": {},
        "SGB": {},
        "RETIREMENT_DEBT": {},
    }

    for h in holdings:
        sym = (getattr(h, "symbol", "") or "").upper()
        clean_sym = sym.replace("LSE~", "").strip()
        raw_name = getattr(h, "name", "") or sym
        name_upper = raw_name.upper()
        ac = str(getattr(h, "asset_class", ""))
        src = getattr(h, "source", None)
        src_str = str(src).lower()
        curr = getattr(h, "currency", "INR")
        val_inr = float(getattr(h, "current_value_inr", 0.0) or 0.0)
        inv_inr = float(getattr(h, "invested_value", 0.0) or 0.0)
        qty = float(getattr(h, "quantity", 0.0) or getattr(h, "units", 0.0) or 0.0)
        owner = getattr(h, "owner", "")
        isin = getattr(h, "isin", "") or ""
        h_xirr = getattr(h, "xirr_percentage", None)

        # Skip zero balance or micro dust (< ₹500)
        if val_inr < 500.0:
            continue

        # 1. Sovereign Gold Bonds (SGBs)
        if "SGB" in sym or "SOVEREIGN GOLD BOND" in name_upper:
            cat = "SGB"
            key = sym or isin or name_upper[:30]
            disp_name = raw_name

        # 2. National Pension System (NPS Tier-I Schemes)
        elif "nps" in src_str or "NPS" in ac or "PENSION FUND" in name_upper:
            cat = "NPS"
            key = isin or sym or name_upper[:30]
            if "HDFC PENSION" in name_upper and "SCHEME E" in name_upper:
                disp_name = "HDFC Pension Fund - Scheme E (Tier-I Equity)"
            elif "HDFC PENSION" in name_upper and "SCHEME C" in name_upper:
                disp_name = "HDFC Pension Fund - Scheme C (Tier-I Corporate Debt)"
            elif "HDFC PENSION" in name_upper and "SCHEME G" in name_upper:
                disp_name = "HDFC Pension Fund - Scheme G (Tier-I Govt Gilts)"
            elif "HDFC PENSION" in name_upper and "SCHEME A" in name_upper:
                disp_name = "HDFC Pension Fund - Scheme A (Tier-I Alternatives)"
            elif "TATA PENSION" in name_upper:
                disp_name = "Tata Pension Fund - Scheme E (Tier-I Equity)"
            elif "UTI PENSION" in name_upper:
                disp_name = "UTI Pension Fund - Scheme C (Tier-I Corporate Debt)"
            else:
                disp_name = raw_name

        # 3. Retirement & Guaranteed Fixed Income Debt (EPF, PPF, SAF, Gratuity, Liquid Cash, Insurance)
        elif any(k in src_str for k in ["epf", "ppf", "superannuation", "gratuity", "cash", "insurance"]) or "DEBT" in ac:
            cat = "RETIREMENT_DEBT"
            key = isin or sym or name_upper[:30]
            if "EPF" in name_upper:
                disp_name = "TCS Employees' Provident Fund (EPF)"
            elif "SUPERANNUATION" in name_upper or "SAF" in name_upper:
                disp_name = "TCS Employees' Superannuation Fund (SAF)"
            elif "PPF" in name_upper or "PUBLIC PROVIDENT" in name_upper:
                disp_name = f"Public Provident Fund ({owner or 'SBI PPF'})"
            elif "GRATUITY" in name_upper:
                disp_name = "TCS Statutory Gratuity Benefit"
            elif "CASH" in name_upper or "SAVINGS" in name_upper:
                disp_name = "Liquid Bank Savings & Sweep FDs"
            elif "INSURANCE" in name_upper or "LIC" in name_upper:
                disp_name = "Life Insurance Policies (LIC, Tata & Max Life)"
            else:
                disp_name = raw_name

        # 4. Direct US ETFs & UCITS
        elif (
            src in [BrokerSource.INDMONEY, BrokerSource.PAASA]
            or "indmoney" in src_str
            or "paasa" in src_str
            or curr in ["USD", "EUR", "GBP"]
            or "UCITS" in name_upper
            or "LSE~" in sym
            or clean_sym in US_ETF_PROFILES
            or any(tk in sym for tk in ["XMAF", "LGQM", "XMKA", "SPYL", "WSML", "EIMI", "DPYA", "WTAI", "IART", "XUSE"])
        ):
            cat = "US_ETF"
            key = clean_sym
            profile = US_ETF_PROFILES.get(clean_sym, {})
            disp_name = profile.get("name") or raw_name or clean_sym

        # 5. InvITs (Infrastructure Investment Trusts)
        elif (
            any(w in name_upper or w in sym for w in ["INVIT", "INDIGRID", "PGIT", "POWERGRID INFRA", "BHARAT HIGHWAYS", "CITIUS REAL ESTATE INVIT", "IRB INVIT", "RAAJMARG", "RIIT", "CUBE HIGHWAYS", "NHIT"])
            and not any(w in name_upper for w in ["FUND OF FUND", "FOF", "OVERSEAS", "FEEDER", "MUTUAL FUND", "INDEX FUND", "DIRECT - GROWTH", "DIRECT PLAN"])
            and src not in [BrokerSource.CAMS, BrokerSource.KFINTECH]
            and not isin.startswith("INF")
        ):
            cat = "INVIT"
            key = sym.replace("-RR", "").strip() or isin or name_upper[:20]
            if "RIIT" in sym or "RAAJMARG" in name_upper:
                disp_name = "Raajmarg Infra Investment Trust (RIIT)"
            else:
                disp_name = raw_name

        # 6. REITs (Direct exchange-traded Real Estate Investment Trusts)
        elif (
            any(w in name_upper or w in sym for w in ["REIT", "EMBASSY", "BROOKFIELD", "NEXUS", "MINDSPACE", "BAGMANE", "KRT", "KNOWLEDGE"])
            and not any(w in name_upper for w in ["FUND OF FUND", "FOF", "OVERSEAS", "FEEDER", "MUTUAL FUND", "INDEX FUND", "DIRECT - GROWTH", "DIRECT PLAN"])
            and src not in [BrokerSource.CAMS, BrokerSource.KFINTECH]
            and not isin.startswith("INF")
        ):
            cat = "REIT"
            key = sym.replace("-RR", "").strip() or isin or name_upper[:20]
            if "KRT" in sym or "KNOWLEDGE" in name_upper:
                disp_name = "Knowledge Realty Trust (KRT)"
            elif "NXST" in sym or "NEXUS" in name_upper:
                disp_name = "Nexus Select Trust REIT"
            elif "EMBASSY" in sym or "EMBASSY" in name_upper:
                disp_name = "Embassy Office Parks REIT"
            elif "MINDSPACE" in sym or "MINDSPACE" in name_upper:
                disp_name = "Mindspace Business Parks REIT"
            elif "BIRET" in sym or "BROOKFIELD" in name_upper:
                disp_name = "Brookfield India Real Estate Trust (BIRET)"
            elif "BAGMANE" in sym or "BAGMANE" in name_upper:
                disp_name = "Bagmane Prime Office REIT"
            else:
                disp_name = raw_name

        # 7. Foreign ETFs listed on Indian exchanges (Exchange-Traded ETFs on NSE/BSE only)
        elif (
            (any(tk in sym for tk in foreign_etf_tickers) or (
                "ETF" in name_upper and any(w in name_upper for w in ["NASDAQ", "FANG", "S&P 500", "HANG SENG", "US TECH", "GLOBAL"])
            ))
            and not any(w in name_upper for w in ["FUND OF FUND", "FOF", "OVERSEAS", "FEEDER", "MUTUAL FUND", "NON DEMAT", "PASSIVE FOF", "DEVELOPED MARKET"])
            and src not in [BrokerSource.CAMS, BrokerSource.KFINTECH]
        ):
            cat = "FOREIGN_ETF"
            key = sym or isin or name_upper[:20]
            disp_name = raw_name

        # 7b. Indian Domestic Commodity ETFs (Physical Gold & Silver Bullion)
        elif (
            any(w in name_upper or w in sym for w in [
                "GOLDBEES", "SILVERBEES", "GOLD ETF", "SILVER ETF", "TATAGOLD", "TATSILV", "SILVERIETF", "GOLD BEES", "SILVER BEES"
            ])
            and "SGB" not in sym
            and "SOVEREIGN GOLD" not in name_upper
            and src not in [BrokerSource.INDMONEY, BrokerSource.PAASA]
        ):
            cat = "COMMODITY_ETF"
            key = sym or isin or name_upper[:20]
            disp_name = raw_name

        # 8. Indian Domestic Equity Index / Factor ETFs
        elif (
            ("ETF" in ac or "ETF" in name_upper or "BEES" in sym or "BEES" in name_upper)
            and not any(w in name_upper for w in ["FUND OF FUND", "FOF", "OVERSEAS", "FEEDER", "UCITS", "GOLD", "SILVER"])
            and not any(w in sym for w in ["GOLDBEES", "SILVERBEES", "TATAGOLD", "TATSILV", "SILVERIETF", "XMAF", "LGQM", "XMKA"])
        ):
            cat = "INDIAN_ETF"
            key = sym or isin or name_upper[:20]
            disp_name = raw_name

        # 9. International Mutual Funds (Overseas Feeder FoFs)
        elif "INTERNATIONAL_MF" in ac or any(w in name_upper for w in intl_mf_keywords) or "DEVELOPED MARKET" in name_upper:
            cat = "INTERNATIONAL_MF"
            disp_name = clean_mf_name(raw_name)
            key = isin if isin else disp_name.lower()

        # 10. Indian Domestic Mutual Funds
        elif (
            src in [BrokerSource.CAMS, BrokerSource.KFINTECH]
            or "cams" in src_str
            or "kfintech" in src_str
            or "DOMESTIC_MF" in ac
            or "MUTUAL_FUND" in ac
        ):
            cat = "INDIAN_MF"
            disp_name = clean_mf_name(raw_name)
            key = isin if isin else disp_name.lower()

        # 11. Direct Indian Stocks
        elif (
            src in [BrokerSource.ZERODHA, BrokerSource.DHAN]
            or "zerodha" in src_str
            or "dhan" in src_str
            or "EQUITY" in ac
        ):
            cat = "STOCKS"
            key = sym or isin or name_upper[:20]
            disp_name = raw_name

        else:
            continue

        # Genuine USD valuation (Only for US ETFs & UCITS via INDmoney/Paasa or currency == "USD")
        if cat == "US_ETF" or curr == "USD":
            val_usd = float(getattr(h, "current_value_usd", 0.0) or (getattr(h, "current_value", 0.0) if curr == "USD" else 0.0) or 0.0)
            inv_usd = float(getattr(h, "invested_value_usd", 0.0) or (getattr(h, "invested_value", 0.0) if curr == "USD" else 0.0) or 0.0)
        else:
            val_usd = 0.0
            inv_usd = 0.0

        target_dict = groups[cat]
        if key not in target_dict:
            target_dict[key] = {
                "key": key,
                "symbol": sym,
                "scheme_name": disp_name,
                "clean_name": disp_name,
                "raw_name": raw_name,
                "isin": isin,
                "category_type": cat,
                "quantity": 0.0,
                "current_value_inr": 0.0,
                "invested_value_inr": 0.0,
                "current_value_usd": 0.0,
                "invested_value_usd": 0.0,
                "owners": set(),
                "sources": set(),
                "profile": US_ETF_PROFILES.get(clean_sym, {}) if cat == "US_ETF" else None,
                "xirr_weighted_sum": 0.0,
                "xirr_weight_total": 0.0,
            }

        # Source label normalization
        src_label = str(src).replace("BrokerSource.", "")
        if "indmoney" in src_label.lower():
            src_label = "INDmoney"
        elif "paasa" in src_label.lower():
            src_label = "Paasa"
        elif "zerodha" in src_label.lower():
            src_label = "Zerodha Kite"
        elif "dhan" in src_label.lower():
            src_label = "Dhan"
        elif "cams" in src_label.lower():
            src_label = "CAMS"
        elif "kfintech" in src_label.lower():
            src_label = "KFintech"

        target_dict[key]["sources"].add(src_label)
        target_dict[key]["quantity"] += qty
        target_dict[key]["current_value_inr"] += val_inr
        target_dict[key]["invested_value_inr"] += inv_inr
        target_dict[key]["current_value_usd"] += val_usd
        target_dict[key]["invested_value_usd"] += inv_usd
        if owner:
            target_dict[key]["owners"].add(owner)
        if h_xirr is not None and val_inr > 0:
            target_dict[key]["xirr_weighted_sum"] += float(h_xirr) * val_inr
            target_dict[key]["xirr_weight_total"] += val_inr

    # 2. Fetch lookthrough disclosures for domestic mutual funds
    schemes_to_fetch = [{"name": v["scheme_name"], "isin": v["isin"]} for v in groups["INDIAN_MF"].values()]
    disclosures = get_all_mutual_fund_disclosures(schemes_to_fetch, force=force)

    # 3. Build valid funds list for pairwise overlap (domestic equity MFs with stock holdings)
    funds_for_overlap = []
    for key, g in groups["INDIAN_MF"].items():
        s_name = g.get("scheme_name", "")
        raw = g.get("raw_name", "")
        
        # Check if this is an Arbitrage fund
        is_arbitrage = (
            "ARBITRAGE" in s_name.upper()
            or "ARBITRAGE" in raw.upper()
        )
        disc = disclosures.get(g["isin"]) or disclosures.get(g["scheme_name"])
        if disc:
            cat_desc = str(disc.get("category") or "").upper()
            if "ARBITRAGE" in cat_desc:
                is_arbitrage = True

        # Exclude Arbitrage funds: Arbitrage funds hold fully-hedged cash-futures equity positions
        # purely to harvest risk-free spreads (debt/liquid-like risk profile). Comparing them against
        # directional equity/index funds generates false-positive duplication warnings.
        if is_arbitrage:
            logger.info(f"[MF Analytics] Excluding arbitrage fund from equity overlap matrix: {s_name}")
            continue

        if disc and disc.get("holdings"):
            funds_for_overlap.append({
                "key": key,
                "scheme_name": g["scheme_name"],
                "holdings": disc["holdings"],
                "aum_cr": disc.get("aum_cr"),
                "expense_ratio": disc.get("expense_ratio"),
                "category": disc.get("category"),
            })

    # 4. Pairwise combinations for domestic equity funds
    pairwise_results = []
    high_overlap_pairs = []

    for i in range(len(funds_for_overlap)):
        for j in range(i + 1, len(funds_for_overlap)):
            f_a = funds_for_overlap[i]
            f_b = funds_for_overlap[j]
            overlap_res = calculate_fund_overlap(f_a, f_b)
            overlap_res["overlap_pct"] = min(100.0, overlap_res["overlap_pct"])
            pairwise_results.append(overlap_res)
            if overlap_res["overlap_pct"] >= 35.0:
                high_overlap_pairs.append(overlap_res)

    pairwise_results.sort(key=lambda x: x["overlap_pct"], reverse=True)
    high_overlap_pairs.sort(key=lambda x: x["overlap_pct"], reverse=True)
    avg_overlap = round(sum(p["overlap_pct"] for p in pairwise_results) / len(pairwise_results), 2) if pairwise_results else 0.0

    # 5. Load active SIP mandates
    active_sip_map = {}
    if SIP_MANDATES_PATH.exists():
        try:
            with open(SIP_MANDATES_PATH, "r", encoding="utf-8") as f:
                mandates_data = json.load(f)
                for m in mandates_data:
                    m_name = (m.get("name") or m.get("scheme_name") or "").strip().lower()
                    if m_name not in active_sip_map:
                        active_sip_map[m_name] = {
                            "name": m.get("name") or m.get("scheme_name"),
                            "installment_amount": float(m.get("amount", 0.0)),
                            "debit_days": [],
                            "monthly_amount": 0.0,
                            "installments_count": 0
                        }
                    active_sip_map[m_name]["debit_days"].append(int(m.get("day", 1)))
                    active_sip_map[m_name]["monthly_amount"] += float(m.get("amount", 0.0))
                    active_sip_map[m_name]["installments_count"] += 1
                for v in active_sip_map.values():
                    v["debit_days"].sort()
        except Exception as e:
            logger.debug(f"[MF Analytics] Error reading active SIP mandates: {e}")

    # 6. Build unified funds_meta across all 8 canonical categories
    funds_meta = []

    category_badge_names = {
        "INDIAN_MF": "Indian Mutual Fund",
        "INTERNATIONAL_MF": "International Mutual Fund (FoF)",
        "COMMODITY_ETF": "Commodity ETF (Gold/Silver)",
        "FOREIGN_ETF": "Foreign ETF (NSE/BSE)",
        "INDIAN_ETF": "Indian ETF",
        "STOCKS": "Direct Indian Stock",
        "REIT": "Real Estate Investment Trust (REIT)",
        "INVIT": "Infrastructure Investment Trust (InvIT)",
        "US_ETF": "US ETF",
        "NPS": "National Pension System (NPS)",
        "SGB": "Sovereign Gold Bond (SGB)",
        "RETIREMENT_DEBT": "Retirement & Guaranteed Debt",
    }

    for cat_key, cat_dict in groups.items():
        for key, g in cat_dict.items():
            s_name = g["scheme_name"]
            sym = g["symbol"]
            f_isin = g["isin"]
            tot_val_inr = g["current_value_inr"]
            tot_inv_inr = g["invested_value_inr"]
            tot_val_usd = g["current_value_usd"]
            tot_inv_usd = g["invested_value_usd"]
            qty = g["quantity"]
            pnl_inr = tot_val_inr - tot_inv_inr
            pnl_pct = round((pnl_inr / tot_inv_inr * 100), 2) if tot_inv_inr > 0 else 0.0
            weight_pct = round((tot_val_inr / portfolio_tot * 100), 2)
            owners = sorted(list(g["owners"]))
            sources = sorted(list(g["sources"]))

            # Weighted XIRR calculation across folios/accounts
            fund_xirr = None
            if g.get("xirr_weight_total", 0.0) > 0:
                fund_xirr = round(g["xirr_weighted_sum"] / g["xirr_weight_total"], 2)

            # Match active running SIP
            sip_match = None
            s_name_lower = s_name.lower()
            sym_lower = sym.lower() if sym else ""
            for k_sip, v_sip in active_sip_map.items():
                k_sip_tokens = [w for w in k_sip.split() if len(w) > 3 and w not in ["fund", "direct", "growth", "plan"]]
                if (
                    k_sip in s_name_lower
                    or (sym_lower and k_sip in sym_lower)
                    or (k_sip_tokens and all(tok in s_name_lower for tok in k_sip_tokens))
                ):
                    sip_match = v_sip
                    break

            # Highest overlap (for domestic MFs)
            highest_overlap = None
            for p in pairwise_results:
                if p["fund_a"] == s_name:
                    if not highest_overlap or p["overlap_pct"] > highest_overlap["overlap_pct"]:
                        highest_overlap = {"with_fund": p["fund_b"], "overlap_pct": p["overlap_pct"]}
                elif p["fund_b"] == s_name:
                    if not highest_overlap or p["overlap_pct"] > highest_overlap["overlap_pct"]:
                        highest_overlap = {"with_fund": p["fund_a"], "overlap_pct": p["overlap_pct"]}

            # Specialized attributes by category
            prof = g.get("profile") or {}
            is_leveraged = prof.get("is_leveraged_3x", False) or any(t in sym for t in ["SOXL", "TQQQ", "UPRO", "YINN"])
            is_ucits = prof.get("is_ucits", False) or "UCITS" in s_name.upper() or any(t in sym for t in ["SPYL", "WSML", "EIMI", "DPYA", "WTAI", "IART", "XUSE"])

            from modules.etf_profiles import get_unified_lookthrough
            lt = get_unified_lookthrough(f_isin or sym, s_name)
            disc = disclosures.get(f_isin) or disclosures.get(s_name) or {}
            raw_holdings = (lt.get("holdings", []) if lt else None) or disc.get("holdings", []) or (prof.get("top_holdings", []) if cat_key == "US_ETF" else [])
            top_holdings = [
                {
                    "company_name": h.get("company_name") or h.get("name") or "Unknown",
                    "weight_pct": round(float(h.get("weight_pct", 0.0) or 0.0), 3),
                    "sector": h.get("sector") or "General",
                    "nature": h.get("nature") or "EQUITY"
                }
                for h in raw_holdings[:20]
            ]
            ter = (lt.get("expense_ratio") if lt else None) or prof.get("ter") or disc.get("expense_ratio") or "—"
            if ter not in [None, "", "—"] and "%" not in str(ter):
                try:
                    ter = f"{float(str(ter)):.2f}%"
                except Exception:
                    pass

            # Category label
            display_category = category_badge_names.get(cat_key, "Asset")
            if cat_key == "US_ETF":
                if is_leveraged:
                    display_category = "US 3X Leveraged ETF"
                elif is_ucits:
                    display_category = "UCITS Global ETF (LSE/IFSC)"
                else:
                    display_category = prof.get("category") or "US Equity / Thematic ETF"
            elif cat_key == "COMMODITY_ETF":
                display_category = "Commodity ETF (Gold/Silver)"
            elif cat_key == "SGB":
                display_category = "Sovereign Gold Bond (SGB)"
            elif cat_key == "NPS":
                display_category = "National Pension System (NPS)"
            elif cat_key == "RETIREMENT_DEBT":
                s_up = s_name.upper()
                if "EPF" in s_up:
                    display_category = "Employees' Provident Fund (EPF)"
                elif "SUPERANNUATION" in s_up or "SAF" in s_up:
                    display_category = "Superannuation Trust Fund"
                elif "PPF" in s_up:
                    display_category = "Public Provident Fund (PPF)"
                elif "GRATUITY" in s_up:
                    display_category = "Statutory Gratuity Entitlement"
                elif "CASH" in s_up or "SAVINGS" in s_up:
                    display_category = "Liquid Bank Savings & FDs"
                elif "INSURANCE" in s_up:
                    display_category = "Life Insurance Policy"
                else:
                    display_category = "Guaranteed Retirement Debt"
            fund_is_arbitrage = (
                "ARBITRAGE" in s_name.upper()
                or "ARBITRAGE" in sym.upper()
                or (disc.get("category") and "ARBITRAGE" in str(disc.get("category")).upper())
            )
            if fund_is_arbitrage:
                display_category = "Arbitrage Fund (Hedged Cash-Futures)"
            elif disc.get("category"):
                display_category = disc.get("category")

            funds_meta.append({
                "scheme_name": s_name,
                "clean_name": g["clean_name"],
                "isin": f_isin or sym,
                "symbol": sym,
                "category_type": cat_key,
                "category": display_category,
                "current_value_inr": round(tot_val_inr, 2),
                "invested_value_inr": round(tot_inv_inr, 2),
                "current_value_usd": round(tot_val_usd, 2) if (tot_val_usd > 0 and cat_key == "US_ETF") else None,
                "invested_value_usd": round(tot_inv_usd, 2) if (tot_inv_usd > 0 and cat_key == "US_ETF") else None,
                "quantity": round(qty, 4),
                "pnl_percentage": pnl_pct,
                "xirr_percentage": fund_xirr,
                "portfolio_weight_pct": weight_pct,
                "owners": owners,
                "sources": sources,
                "holdings_count": len(raw_holdings) if raw_holdings else (len(prof.get("top_holdings", [])) if cat_key == "US_ETF" else 0),
                "top_holdings": top_holdings,
                "is_stock": cat_key == "STOCKS",
                "is_reit": cat_key == "REIT",
                "is_invit": cat_key == "INVIT",
                "is_foreign_etf": cat_key == "FOREIGN_ETF",
                "is_commodity_etf": cat_key == "COMMODITY_ETF",
                "is_indian_etf": cat_key == "INDIAN_ETF",
                "is_indian_mf": cat_key == "INDIAN_MF",
                "is_arbitrage": fund_is_arbitrage,
                "is_international_mf": cat_key == "INTERNATIONAL_MF",
                "is_fof": cat_key == "INTERNATIONAL_MF",
                "is_etf_or_index": cat_key in ["INDIAN_ETF", "COMMODITY_ETF", "FOREIGN_ETF", "US_ETF"],
                "is_us_etf": cat_key == "US_ETF",
                "is_ucits": is_ucits,
                "is_leveraged_3x": is_leveraged,
                "is_nps": cat_key == "NPS",
                "is_sgb": cat_key == "SGB",
                "is_retirement_debt": cat_key == "RETIREMENT_DEBT",
                "sip": sip_match,
                "highest_overlap": highest_overlap,
                "aum_cr": disc.get("aum_cr"),
                "expense_ratio": ter,
                "benchmark": (lt.get("benchmark") if lt else None) or prof.get("benchmark", ""),
                "domicile": prof.get("domicile", "IN" if cat_key != "US_ETF" else "US"),
                "description": prof.get("description", "")
            })

    # Sort funds by current market value descending
    funds_meta.sort(key=lambda x: x["current_value_inr"], reverse=True)

    return {
        "funds_evaluated_count": len(funds_for_overlap),
        "total_holdings_count": len(funds_meta),
        "total_pairs_count": len(pairwise_results),
        "high_overlap_pairs_count": len(high_overlap_pairs),
        "average_overlap_pct": avg_overlap,
        "high_overlap_pairs": high_overlap_pairs,
        "all_pairs": pairwise_results,
        "funds": funds_meta
    }
