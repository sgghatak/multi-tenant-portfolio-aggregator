"""Cash Flow & Catalysts Calendar Analytics Engine.

Consolidates projected cash inflows (Dividends, REIT/InvIT Distributions, SGB Coupons)
with scheduled cash outflows (Monthly SIP Mandates) and market catalysts (Earnings & Disclosures).
"""

import json
import logging
import re
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any
from collections import defaultdict

from modules.models import AggregatedPortfolio, BrokerSource
from modules.connectors.bse_calendar import get_upcoming_bse_events
from modules.connectors.us_calendar import get_upcoming_us_events
from modules.xirr import get_cams_raw_data

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
REIT_PAYOUTS_PATH = BASE_DIR / "data/reit_payouts.json"
SGB_MASTER_PATH = BASE_DIR / "data/sgb_transactions_master.tsv"
SIP_MANDATES_PATH = BASE_DIR / "data/active_sip_mandates.json"


def get_active_sip_mandates(tenant_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Loads active running SIP mandates for the tenant from DB, master JSON (default tenant), or CAS."""
    from modules.config import settings
    tid = tenant_id or settings.DEFAULT_TENANT_ID
    try:
        from modules.tenant_context import get_tenant_sip_mandates
        db_mandates = get_tenant_sip_mandates(tid)
        if db_mandates:
            return [
                {
                    "debit_day": int(item.get("day", item.get("debit_day", 1)) or 1),
                    "name": item.get("name") or item.get("scheme_name"),
                    "scheme_name": item.get("scheme_name") or item.get("name"),
                    "monthly_amount": float(item.get("amount", item.get("monthly_amount", 0.0)) or 0.0),
                    "source": "MASTER_SIP_SCHEDULE",
                }
                for item in db_mandates
            ]
    except Exception as e:
        logger.debug(f"[Calendar Engine] DB SIP lookup note: {e}")

    if tid == settings.DEFAULT_TENANT_ID and SIP_MANDATES_PATH.exists():
        try:
            with open(SIP_MANDATES_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and len(data) > 0:
                    mandates = []
                    for item in data:
                        mandates.append({
                            "debit_day": int(item.get("day", 1)),
                            "name": item.get("name") or item.get("scheme_name"),
                            "scheme_name": item.get("scheme_name") or item.get("name"),
                            "monthly_amount": float(item.get("amount", 0.0)),
                            "source": "MASTER_SIP_SCHEDULE"
                        })
                    return mandates
        except Exception as e:
            logger.warning(f"[Calendar Engine] Error reading active_sip_mandates.json: {e}")

    raw = get_cams_raw_data(tenant_id=tenant_id)
    if not raw or not isinstance(raw, dict):
        return []

    mandates = []
    today = date.today()

    for folio in raw.get("folios", []):
        f_no = str(folio.get("folio", "")).strip()
        for scheme in folio.get("schemes", []):
            close_units = float(scheme.get("close", 0.0) or 0.0)
            if close_units <= 0.001:
                continue

            s_name = str(scheme.get("scheme", "")).strip()
            isin = str(scheme.get("isin", "")).strip()
            txns = scheme.get("transactions", [])

            # Filter for purchase / SIP transactions in the last 75 days
            recent_purchases = []
            for t in txns:
                desc = (t.get("description") or "").upper()
                t_type = (t.get("type") or "").upper()
                amt = float(t.get("amount") or 0.0)
                d_val = t.get("date")

                if not d_val or amt <= 0:
                    continue

                d_obj = None
                if isinstance(d_val, str):
                    try:
                        d_obj = datetime.strptime(d_val[:10], "%Y-%m-%d").date()
                    except Exception:
                        pass
                elif isinstance(d_val, date):
                    d_obj = d_val

                if d_obj and (today - d_obj).days <= 75:
                    if any(k in desc or k in t_type for k in ["SIP", "SYSTEMATIC", "PURCHASE"]):
                        recent_purchases.append((d_obj, amt, desc))

            if recent_purchases:
                recent_purchases.sort(key=lambda x: x[0])
                last_txn = recent_purchases[-1]
                debit_day = last_txn[0].day

                # If there are multiple purchases ~30 days apart or a confirmed SIP tag
                is_recurring = len(recent_purchases) >= 2 or "SIP" in last_txn[2] or "SYSTEMATIC" in last_txn[2]
                if is_recurring:
                    mandates.append({
                        "folio": f_no,
                        "scheme_name": s_name,
                        "isin": isin,
                        "debit_day": debit_day,
                        "monthly_amount": last_txn[1],
                        "last_debit_date": last_txn[0].isoformat()
                    })

    # Deduplicate mandates by (folio, isin/scheme)
    seen = set()
    deduped = []
    for m in mandates:
        key = (m["folio"], m["isin"] or m["scheme_name"])
        if key not in seen:
            seen.add(key)
            deduped.append(m)

    return deduped


def get_sgb_coupon_events(holdings: List[Any], days_ahead: int = 90) -> List[Dict[str, Any]]:
    """Calculates semi-annual 2.50% SGB coupon credits for all held SGB tranches."""
    events = []
    today = date.today()
    max_date = today + timedelta(days=days_ahead)

    for h in holdings:
        sym = (getattr(h, "symbol", "") or "").upper()
        if "SGB" not in sym:
            continue

        qty = float(getattr(h, "quantity", 0.0) or 0.0)
        if qty <= 0:
            continue

        # Initial issue price is approximately ₹4,000 to ₹6,500 depending on tranche.
        # Annual coupon is 2.50% on issue price, paid semi-annually (1.25% per installment).
        # We estimate issue price from average price or baseline ~₹5,000/gram
        avg_price = float(getattr(h, "average_price", 0.0) or 5000.0)
        semi_annual_rate = 0.0125 * avg_price
        coupon_amt = round(semi_annual_rate * qty, 2)

        # Detect maturity month from symbol (e.g. SGBJUN27.NS -> June & December)
        # Standard SGB coupon months:
        # JUN series: June & December
        # DC / DEC series: June & December
        # NV / NOV series: May & November
        # FB / FEB series: February & August
        # OT / OCT series: April & October
        month_match = re.search(r'SGB([A-Z]{2,3})([0-9]{2})', sym)
        target_months = [6, 12] # default
        if month_match:
            m_code = month_match.group(1)
            if "JUN" in m_code or "JN" in m_code:
                target_months = [6, 12]
            elif "DEC" in m_code or "DC" in m_code:
                target_months = [6, 12]
            elif "NOV" in m_code or "NV" in m_code:
                target_months = [5, 11]
            elif "FEB" in m_code or "FB" in m_code:
                target_months = [2, 8]
            elif "OCT" in m_code or "OT" in m_code:
                target_months = [4, 10]
            elif "AUG" in m_code or "AG" in m_code:
                target_months = [2, 8]
            elif "MAY" in m_code or "MY" in m_code:
                target_months = [5, 11]

        # Check upcoming coupon dates in target_months
        curr_year = today.year
        for y in [curr_year, curr_year + 1]:
            for m in target_months:
                try:
                    c_date = date(y, m, 15)
                    if today <= c_date <= max_date:
                        events.append({
                            "event_id": f"SGB_COUPON_{sym}_{c_date.isoformat()}",
                            "date": c_date.isoformat(),
                            "event_type": "SGB_COUPON",
                            "direction": "INFLOW",
                            "title": f"RBI SGB 2.50% Coupon: {sym}",
                            "description": f"Semi-annual coupon (1.25% on initial value) for {qty:.0f} grams held",
                            "amount_inr": coupon_amt,
                            "symbol": sym,
                            "units": qty,
                            "tax_treatment": "Slab Taxable (Interest)",
                            "source": "RBI_SGB_LEDGER"
                        })
                except Exception:
                    continue

    return events


# Symbols with taxable dividend components (can be updated dynamically as declared)
TAXABLE_DIVIDEND_SYMBOLS = {"ANANTAM"}

# Master corporate disclosures and schedule for REITs/InvITs for Q2 FY27
REIT_DISCLOSURES = {
    "EMBASSY": {
        "name": "Embassy Office Parks REIT",
        "payout_status": "CONFIRMED_ANNOUNCED",
        "dpu": 7.07,
        "payout_date": "2026-11-06",
        "record_date": "2026-10-31",
        "announcement_date": "2026-10-28",
        "breakup": {
            "dividend": 0.86,
            "interest": 0.14,
            "return_of_capital": 6.07,
            "other": 0.0,
            "dividend_taxable": False
        },
        "note": "Declared 28 Oct 2026: Highest-ever quarterly DPU ₹7.07/unit (ROC ₹6.07, Div ₹0.86, Interest ₹0.14). Record date 31 Oct, payout on/before 06 Nov.",
        "tax_treatment": "Exempt Dividend / Slab Interest / Sec 56(2)(xii)"
    },
    "ANANTAM": {
        "name": "Anantam Highways InvIT",
        "payout_status": "CONFIRMED_PAID",
        "dpu": 2.75,
        "payout_date": "2026-11-03",
        "record_date": "2026-10-27",
        "announcement_date": "2026-10-22",
        "breakup": {
            "dividend": 0.35,
            "interest": 0.61,
            "return_of_capital": 1.79,
            "other": 0.0,
            "dividend_taxable": True
        },
        "note": "Declared 22 Oct 2026: DPU ₹2.75/unit (ROC ₹1.79, Interest ₹0.61, Div ₹0.35). Payout 03 Nov 2026.",
        "tax_treatment": "Hybrid (Interest / Taxable Dividend / ROC)"
    },
    "IRBINVIT": {
        "name": "IRB InvIT Fund",
        "payout_status": "CONFIRMED_ANNOUNCED",
        "dpu": 1.625,
        "payout_date": "2026-11-11",
        "record_date": "2026-11-03",
        "announcement_date": "2026-10-29",
        "breakup": {
            "dividend": 0.0,
            "interest": 1.475,
            "return_of_capital": 0.15,
            "other": 0.0
        },
        "note": "Declared 29 Oct 2026: DPU ₹1.625/unit (Interest ₹1.475, ROC ₹0.15). Record date 03 Nov.",
        "tax_treatment": "Slab Taxable (Interest / ROC)"
    },
    "MINDSPACE": {
        "name": "Mindspace Business Parks REIT",
        "payout_status": "CONFIRMED_ANNOUNCED",
        "dpu": 6.67,
        "payout_date": "2026-11-13",
        "record_date": "2026-11-05",
        "announcement_date": "2026-11-02",
        "breakup": {
            "dividend": 4.17,
            "interest": 0.0,
            "return_of_capital": 2.50,
            "other": 0.0
        },
        "note": "Declared 02 Nov 2026: DPU ₹6.67/unit (+14.4% YoY; Div ₹4.17, ROC ₹2.50). Record date 05 Nov, payout on/before 13 Nov 2026.",
        "tax_treatment": "Exempt Dividend / Slab Interest"
    },
    "BIRET": {
        "name": "Brookfield India Real Estate Trust",
        "payout_status": "CONFIRMED_ANNOUNCED",
        "dpu": 5.70,
        "payout_date": "2026-11-13",
        "record_date": "2026-11-05",
        "announcement_date": "2026-11-02",
        "breakup": {
            "dividend": 1.72,
            "interest": 1.54,
            "return_of_capital": 2.24,
            "other": 0.20
        },
        "note": "Declared 02 Nov 2026: DPU ₹5.70/unit (ROC ₹2.24, Div ₹1.72, Interest ₹1.54, Treasury ₹0.20). Record date 05 Nov, payout 13 Nov.",
        "tax_treatment": "Hybrid (Interest / Sec 56)"
    },
    "INDUSINVIT": {
        "name": "Bharat Highways / Indus Infra Trust",
        "payout_status": "CONFIRMED_ANNOUNCED",
        "dpu": 3.55,
        "payout_date": "2026-11-16",
        "record_date": "2026-11-06",
        "announcement_date": "2026-11-03",
        "breakup": {
            "dividend": 0.0,
            "interest": 2.38,
            "return_of_capital": 1.17,
            "other": 0.0
        },
        "note": "Declared 03 Nov 2026: Indus Infra Trust declared ₹3.55 per unit distribution (Interest ₹2.38, ROC ₹1.17). Record date 06 Nov.",
        "tax_treatment": "Interest / Capital Repayment"
    },
    "NXST": {
        "name": "Nexus Select Trust REIT",
        "payout_status": "CONFIRMED_ANNOUNCED",
        "dpu": 2.367,
        "payout_date": "2026-11-16",
        "record_date": "2026-11-06",
        "announcement_date": "2026-11-03",
        "breakup": {
            "dividend": 1.574,
            "interest": 0.611,
            "return_of_capital": 0.168,
            "other": 0.014
        },
        "note": "Declared 03 Nov 2026: DPU ₹2.367/unit (Div ₹1.574, Interest ₹0.611, ROC ₹0.168, Other ₹0.014). Record date 06 Nov, payout 16 Nov.",
        "tax_treatment": "Exempt Dividend / Interest"
    },
    "KRT": {
        "name": "Knowledge Realty Trust",
        "payout_status": "CONFIRMED_ANNOUNCED",
        "dpu": 1.723,
        "payout_date": "2026-11-16",
        "record_date": "2026-11-06",
        "announcement_date": "2026-11-03",
        "breakup": {
            "dividend": 0.919,
            "interest": 0.318,
            "return_of_capital": 0.484,
            "other": 0.002
        },
        "note": "Declared 03 Nov 2026: KRT approved DPU ₹1.723/unit (Div ₹0.919, ROC ₹0.484, Interest ₹0.318, Other ₹0.002). Record date 06 Nov.",
        "tax_treatment": "Hybrid"
    },
    "BAGMANE": {
        "name": "Bagmane Commercial REIT",
        "payout_status": "CONFIRMED_ANNOUNCED",
        "dpu": 1.55,
        "payout_date": "2026-11-13",
        "record_date": "2026-11-05",
        "announcement_date": "2026-11-02",
        "breakup": {
            "dividend": 1.22,
            "interest": 0.33,
            "return_of_capital": 0.0,
            "other": 0.0
        },
        "note": "Declared 02 Nov 2026: DPU ₹1.55/unit (Div ₹1.22, Interest ₹0.33). Record date 05 Nov, payout on/before 13 Nov 2026.",
        "tax_treatment": "Commercial Rentals / Interest"
    },
    "INDIGRID": {
        "name": "India Grid Trust",
        "payout_status": "BOARD_MEETING_SCHEDULED",
        "dpu": 3.55,
        "payout_date": "2026-11-18",
        "record_date": "2026-11-11",
        "board_meeting_date": "2026-11-05",
        "breakup": {
            "dividend": 0.35,
            "interest": 2.90,
            "return_of_capital": 0.30,
            "other": 0.0
        },
        "note": "Board Meeting scheduled for 05 Nov 2026 to declare Q2 DPU. Declared Record date 11 Nov 2026.",
        "tax_treatment": "Hybrid (Interest / Dividend)"
    },
    "PGINVIT": {
        "name": "PowerGrid InvIT",
        "payout_status": "PROJECTED_RUNRATE",
        "dpu": 3.00,
        "payout_date": "2026-11-14",
        "breakup": {
            "dividend": 0.20,
            "interest": 2.80,
            "return_of_capital": 0.0,
            "other": 0.0
        },
        "note": "Trading window closed 30 Sep 2026. Projected Q2 DPU payout mid-November.",
        "tax_treatment": "Slab Taxable (Interest)"
    },
    "RIIT": {
        "name": "Raajmarg Infra Investment Trust",
        "payout_status": "BOARD_MEETING_SCHEDULED",
        "dpu": 3.00,
        "payout_date": "2026-11-14",
        "board_meeting_date": "2026-11-04",
        "breakup": {
            "dividend": 0.0,
            "interest": 2.20,
            "return_of_capital": 0.80,
            "other": 0.0
        },
        "note": "Board meeting scheduled on 4 Nov 2026 to approve Q2/H1 FY2026 results, NAV and possible distributions.",
        "tax_treatment": "Hybrid"
    },
    "CITIUSINVT": {
        "name": "Citius Real Estate InvIT",
        "payout_status": "BOARD_MEETING_SCHEDULED",
        "dpu": 2.00,
        "payout_date": "2026-11-14",
        "board_meeting_date": "2026-11-06",
        "record_date": "2026-11-12",
        "breakup": {
            "dividend": 0.0,
            "interest": 1.50,
            "return_of_capital": 0.50,
            "other": 0.0
        },
        "note": "Board meeting scheduled for 6 Nov 2026 to approve Q2 results and consider distribution, with record date set for 12 Nov 2026.",
        "tax_treatment": "Hybrid"
    }
}


def get_sip_schedule_summary(tenant_id: Optional[str] = None) -> Dict[str, Any]:
    """Computes an executive summary of the running SIP portfolio aggregated by fund."""
    mandates = get_active_sip_mandates(tenant_id=tenant_id)
    funds_dict: Dict[str, Dict[str, Any]] = {}

    for m in mandates:
        name = m.get("name") or m.get("scheme_name")
        scheme_name = m.get("scheme_name") or name
        amt = float(m.get("monthly_amount", 0.0))
        day = int(m.get("debit_day", 1))

        if name not in funds_dict:
            funds_dict[name] = {
                "name": name,
                "scheme_name": scheme_name,
                "debit_days": [],
                "installment_amount": amt,
                "total_installments": 0,
                "monthly_commitment": 0.0
            }
        funds_dict[name]["debit_days"].append(day)
        funds_dict[name]["total_installments"] += 1
        funds_dict[name]["monthly_commitment"] += amt

    funds = list(funds_dict.values())
    for f in funds:
        f["debit_days"].sort()

    funds.sort(key=lambda x: -x["monthly_commitment"])
    total_monthly = sum(f["monthly_commitment"] for f in funds)
    total_mandates = sum(f["total_installments"] for f in funds)

    return {
        "funds": funds,
        "total_funds": len(funds),
        "total_mandates": total_mandates,
        "total_monthly_commitment": round(total_monthly, 2)
    }


def get_reit_quantities(holdings: List[Any]) -> Dict[str, float]:
    """Calculates Demat quantity for all held REITs and InvITs."""
    reit_quantities = {}
    for h in holdings:
        src = getattr(h, "source", None)
        # Skip mutual fund growth schemes; only direct demat holdings distribute cash DPU
        if src in [BrokerSource.CAMS, BrokerSource.KFINTECH] or getattr(h, "asset_class", "") == "MUTUAL_FUND":
            continue

        sym = (getattr(h, "symbol", "") or "").upper()
        clean_sym = re.sub(r'(-RR|-IV|\.NS|\.BO|-GB)', '', sym).strip()
        qty = float(getattr(h, "quantity", 0.0) or 0.0)
        ac_str = str(getattr(h, "asset_class", "")).upper()
        sc_str = str(getattr(h, "sub_category", "")).upper()

        is_reit = (
            clean_sym in REIT_DISCLOSURES or
            "REIT" in ac_str or "INVIT" in ac_str or
            "REIT" in sc_str or "INVIT" in sc_str
        )
        if qty > 0 and is_reit:
            reit_quantities[clean_sym] = reit_quantities.get(clean_sym, 0.0) + qty
    return reit_quantities


def get_effective_reit_disclosures(force: bool = False) -> Dict[str, Any]:
    """Returns dynamic REIT disclosures merged with persisted cache and auto-resolved live board outcomes."""
    try:
        from modules.connectors.reit_auto_resolver import load_persisted_reit_disclosures, resolve_pending_reit_meetings
        
        # 1. Base copy from code defaults
        effective = {k: dict(v) for k, v in REIT_DISCLOSURES.items()}
        
        # 2. Layer persisted updates from data/reit_disclosures.json
        persisted = load_persisted_reit_disclosures()
        for k, v in persisted.items():
            if k in effective:
                b_orig = effective[k].get("breakup", {})
                b_new = v.get("breakup", {})
                merged_b = {**b_orig, **b_new} if (b_orig or b_new) else None
                effective[k].update(v)
                if merged_b:
                    effective[k]["breakup"] = merged_b
            else:
                effective[k] = dict(v)
                
        # 3. Auto-resolve any pending board meetings whose date has arrived (today or past)
        effective = resolve_pending_reit_meetings(effective, force=force)
        return effective
    except Exception as e:
        logger.warning(f"[Calendar Engine] Error getting effective REIT disclosures: {e}")
        return REIT_DISCLOSURES


def get_reit_disclosures_summary(holdings: List[Any], force: bool = False) -> Dict[str, Any]:
    """Builds structured summary tables for Declared Payouts, Imminent Board Meetings, and Run-Rates."""
    quantities = get_reit_quantities(holdings)
    confirmed = []
    board_meetings = []
    projected = []

    disclosures = get_effective_reit_disclosures(force=force)

    for sym, meta in disclosures.items():
        qty = quantities.get(sym, 0.0)
        if qty <= 0:
            continue
        dpu = float(meta.get("dpu", 0.0))
        inflow = round(dpu * qty, 2)
        status = meta.get("payout_status", "PROJECTED_RUNRATE")
        status_label = "Declared & Paid" if status == "CONFIRMED_PAID" else ("Declared" if "CONFIRMED" in status else ("BM Intimated" if "BOARD" in status else "Run-Rate"))

        # Component Breakup
        raw_b = meta.get("breakup") or {}
        div_dpu = float(raw_b.get("dividend", 0.0))
        int_dpu = float(raw_b.get("interest", 0.0))
        roc_dpu = float(raw_b.get("return_of_capital", 0.0))
        oth_dpu = float(raw_b.get("other", 0.0))

        if (div_dpu + int_dpu + roc_dpu + oth_dpu) == 0.0 and dpu > 0:
            if "Interest" in meta.get("tax_treatment", ""):
                int_dpu = dpu
            elif "Dividend" in meta.get("tax_treatment", ""):
                div_dpu = dpu
            else:
                roc_dpu = dpu

        div_taxable = bool(raw_b.get("dividend_taxable", False)) or sym in TAXABLE_DIVIDEND_SYMBOLS
        div_inr = round(div_dpu * qty, 2)
        tds_div_inr = round(div_inr * 0.10, 2) if div_taxable else 0.0
        tds_div_dpu = round(div_dpu * 0.10, 4) if div_taxable else 0.0

        int_inr = round(int_dpu * qty, 2)
        tds_int_inr = round(int_inr * 0.10, 2)
        tds_int_dpu = round(int_dpu * 0.10, 4)

        total_tds = round(tds_int_inr + tds_div_inr, 2)
        net_inflow = round(inflow - total_tds, 2)

        breakup_dict = {
            "dividend_dpu": div_dpu,
            "dividend_taxable": div_taxable,
            "tds_dividend_dpu": tds_div_dpu,
            "tds_dividend_inr": tds_div_inr,
            "interest_dpu": int_dpu,
            "tds_interest_dpu": tds_int_dpu,
            "roc_dpu": roc_dpu,
            "other_dpu": oth_dpu,
            "dividend_inr": div_inr,
            "interest_inr": int_inr,
            "tds_interest_inr": tds_int_inr,
            "roc_inr": round(roc_dpu * qty, 2),
            "other_inr": round(oth_dpu * qty, 2),
            "total_tds_inr": total_tds,
            "net_inflow_inr": net_inflow,
            "dividend_pct": round((div_dpu / dpu * 100), 1) if dpu > 0 else 0.0,
            "interest_pct": round((int_dpu / dpu * 100), 1) if dpu > 0 else 0.0,
            "roc_pct": round((roc_dpu / dpu * 100), 1) if dpu > 0 else 0.0,
            "other_pct": round((oth_dpu / dpu * 100), 1) if dpu > 0 else 0.0
        }

        item = {
            "symbol": sym,
            "name": meta.get("name", sym),
            "status": status,
            "status_label": status_label,
            "dpu": dpu,
            "units": qty,
            "inflow_inr": inflow,
            "net_inflow_inr": net_inflow,
            "declaration_date": meta.get("announcement_date"),
            "record_date": meta.get("record_date"),
            "board_meeting_date": meta.get("board_meeting_date"),
            "payout_date": meta.get("payout_date"),
            "note": meta.get("note", ""),
            "tax_treatment": meta.get("tax_treatment", ""),
            "breakup": breakup_dict
        }
        if "CONFIRMED" in status:
            confirmed.append(item)
        elif status == "BOARD_MEETING_SCHEDULED":
            board_meetings.append(item)
        else:
            projected.append(item)

    confirmed.sort(key=lambda x: x.get("payout_date", ""))
    board_meetings.sort(key=lambda x: x.get("board_meeting_date", ""))
    projected.sort(key=lambda x: x.get("payout_date", ""))

    total_conf_inr = round(sum(i["inflow_inr"] for i in confirmed), 2)
    tot_div = round(sum(i["breakup"]["dividend_inr"] for i in confirmed), 2)
    tot_tds_div = round(sum(i["breakup"]["tds_dividend_inr"] for i in confirmed), 2)
    tot_int = round(sum(i["breakup"]["interest_inr"] for i in confirmed), 2)
    tot_tds_int = round(sum(i["breakup"]["tds_interest_inr"] for i in confirmed), 2)
    tot_tds_all = round(tot_tds_int + tot_tds_div, 2)
    tot_roc = round(sum(i["breakup"]["roc_inr"] for i in confirmed), 2)
    tot_oth = round(sum(i["breakup"]["other_inr"] for i in confirmed), 2)
    tot_net_conf_inr = round(total_conf_inr - tot_tds_all, 2)

    breakup_summary = {
        "total_dividend_inr": tot_div,
        "total_tds_dividend_inr": tot_tds_div,
        "total_interest_inr": tot_int,
        "total_tds_interest_inr": tot_tds_int,
        "total_tds_all_inr": tot_tds_all,
        "total_roc_inr": tot_roc,
        "total_other_inr": tot_oth,
        "total_confirmed_inr": total_conf_inr,
        "total_net_confirmed_inr": tot_net_conf_inr,
        "dividend_pct": round((tot_div / total_conf_inr * 100), 1) if total_conf_inr > 0 else 0.0,
        "interest_pct": round((tot_int / total_conf_inr * 100), 1) if total_conf_inr > 0 else 0.0,
        "roc_pct": round((tot_roc / total_conf_inr * 100), 1) if total_conf_inr > 0 else 0.0,
        "other_pct": round((tot_oth / total_conf_inr * 100), 1) if total_conf_inr > 0 else 0.0,
        "tax_exempt_inr": round(tot_div + tot_roc - tot_tds_div, 2),
        "taxable_slab_inr": round(tot_int + tot_oth, 2),
        "tax_exempt_pct": round(((tot_div + tot_roc) / total_conf_inr * 100), 1) if total_conf_inr > 0 else 0.0
    }

    return {
        "confirmed": confirmed,
        "board_meetings": board_meetings,
        "projected": projected,
        "breakup_summary": breakup_summary,
        "total_confirmed_inr": total_conf_inr,
        "total_net_confirmed_inr": tot_net_conf_inr,
        "total_tds_interest_inr": tot_tds_int,
        "total_tds_dividend_inr": tot_tds_div,
        "total_tds_all_inr": tot_tds_all,
        "total_bm_inr": round(sum(i["inflow_inr"] for i in board_meetings), 2),
        "total_projected_inr": round(sum(i["inflow_inr"] for i in projected), 2),
        "grand_total_inr": round(sum(i["inflow_inr"] for i in confirmed + board_meetings + projected), 2),
        "total_units": sum(i["units"] for i in confirmed + board_meetings + projected)
    }


def get_reit_distribution_events(holdings: List[Any], days_ahead: int = 90, force: bool = False, tenant_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Calculates confirmed declarations, board meetings, and projected quarterly REIT & InvIT distributions."""
    events = []
    today = date.today()
    max_date = today + timedelta(days=days_ahead)

    reit_quantities = get_reit_quantities(holdings)
    disclosures = get_effective_reit_disclosures(force=force)

    ledger = {}
    try:
        from modules.reit_payouts import get_all_reit_payouts
        ledger = get_all_reit_payouts(tenant_id=tenant_id)
    except Exception as e:
        logger.warning(f"[Calendar Engine] Error reading REIT payouts ledger: {e}")

    for sym, qty in reit_quantities.items():
        if qty <= 0:
            continue

        meta = disclosures.get(sym, {
            "name": sym,
            "payout_status": "PROJECTED_RUNRATE",
            "dpu": 3.00,
            "payout_date": (today + timedelta(days=14)).isoformat(),
            "note": "Projected quarterly distribution.",
            "tax_treatment": "Hybrid (Exempt Dividend / Slab Interest)"
        })

        # Add Board Meeting Catalyst event if scheduled within window
        if "board_meeting_date" in meta:
            try:
                bm_date = datetime.strptime(meta["board_meeting_date"], "%Y-%m-%d").date()
                if today <= bm_date <= max_date:
                    events.append({
                        "event_id": f"CATALYST_BM_{sym}_{meta['board_meeting_date']}",
                        "date": meta["board_meeting_date"],
                        "event_type": "EARNINGS",
                        "direction": "CATALYST",
                        "title": f"{meta['name']} Board Meeting (Q2 DPU)",
                        "description": f"Board meeting scheduled on {meta['board_meeting_date']} to approve Q2 FY27 results & declare DPU. Expected DPU ~₹{meta['dpu']:.2f}/unit.",
                        "amount_inr": 0.0,
                        "symbol": sym,
                        "units": qty,
                        "tax_treatment": "Informational",
                        "source": "BSE_FILINGS"
                    })
            except Exception:
                pass

        # Cash Distribution Inflow Event
        p_date_str = meta.get("payout_date", "")
        if not p_date_str:
            continue

        try:
            p_date = datetime.strptime(p_date_str, "%Y-%m-%d").date()
        except Exception:
            continue

        if today <= p_date <= max_date:
            dpu = float(meta["dpu"])
            total_payout = round(dpu * qty, 2)
            status = meta.get("payout_status", "PROJECTED_RUNRATE")

            if status == "CONFIRMED_ANNOUNCED":
                title = f"{meta['name']} (Declared ₹{dpu:.2f})"
            elif status == "CONFIRMED_PAID":
                title = f"{meta['name']} (Declared ₹{dpu:.2f} · Paid)"
            elif status == "BOARD_MEETING_SCHEDULED":
                bm_fmt = datetime.strptime(meta["board_meeting_date"], "%Y-%m-%d").strftime("%d %b") if "board_meeting_date" in meta else "Upcoming"
                title = f"{meta['name']} (Est. ₹{dpu:.2f} · BM {bm_fmt})"
            else:
                title = f"{meta['name']} (Run-Rate ₹{dpu:.2f})"

            desc = f"{meta['note']} Held: {qty:,.0f} units."

            events.append({
                "event_id": f"REIT_DPU_{sym}_{p_date_str}",
                "date": p_date_str,
                "event_type": "REIT_DPU",
                "direction": "INFLOW",
                "title": title,
                "description": desc,
                "amount_inr": total_payout,
                "symbol": sym,
                "units": qty,
                "rate": dpu,
                "record_date": meta.get("record_date"),
                "board_meeting_date": meta.get("board_meeting_date"),
                "payout_status": status,
                "tax_treatment": meta.get("tax_treatment", "Hybrid (Exempt Dividend / Slab Interest / Sec 56(2)(xii))"),
                "source": "BSE_DISCLOSURES" if "CONFIRMED" in status or "BOARD" in status else "REIT_QUARTERLY_RUNRATE"
            })

    return events


def build_consolidated_calendar(portfolio: AggregatedPortfolio, days_ahead: int = 45, force: bool = False, tenant_id: Optional[str] = None) -> Dict[str, Any]:
    """Generates the full dual-track cash flow and catalyst calendar."""
    today = date.today()
    max_date = today + timedelta(days=days_ahead)
    holdings = portfolio.holdings

    # Symbol mappings and quantities
    stock_quantities = defaultdict(float)
    us_quantities = defaultdict(float)
    forex_rate = 94.94 # fallback live USD/INR

    for h in holdings:
        sym = (getattr(h, "symbol", "") or "").upper()
        qty = float(getattr(h, "quantity", 0.0) or 0.0)
        src = getattr(h, "source", None)

        if src in [BrokerSource.DHAN, BrokerSource.ZERODHA]:
            clean_s = re.sub(r'(\.NS|\.BO|-RR|-IV|-GB)$', '', sym)
            stock_quantities[clean_s] += qty
        elif src in [BrokerSource.INDMONEY, BrokerSource.PAASA]:
            if not sym.endswith('.L') and '~' not in sym and 'WALLET' not in sym.upper() and 'ETF' not in sym.upper() and len(sym) <= 5:
                us_quantities[sym] += qty

    all_events: List[Dict[str, Any]] = []

    # 1. Harvest Indian Corporate Actions (BSE)
    bse_raw = get_upcoming_bse_events(list(stock_quantities.keys()))
    for ev in bse_raw:
        sym = ev["clean_symbol"]
        qty = stock_quantities.get(sym, 0.0)
        rate = float(ev.get("rate_per_unit", 0.0) or 0.0)
        payout = round(rate * qty, 2) if qty > 0 else 0.0
        all_events.append({
            "event_id": f"BSE_{sym}_{ev['date']}_{ev['event_type']}",
            "date": ev["date"],
            "event_type": ev["event_type"],
            "direction": "INFLOW" if payout > 0 else "CATALYST",
            "title": f"{sym} {ev['event_type'].replace('_', ' ').title()}",
            "description": f"{ev.get('purpose', '')} (Held: {qty:.0f} shares)",
            "amount_inr": payout,
            "symbol": sym,
            "units": qty,
            "tax_treatment": ev.get("tax_treatment", "Slab Taxable"),
            "source": "BSE_INDIA"
        })

    # 2. Harvest US Corporate Actions & Earnings (yfinance)
    us_raw = get_upcoming_us_events(list(us_quantities.keys()))
    for ev in us_raw:
        sym = ev["symbol"]
        qty = us_quantities.get(sym, 0.0)
        ev_type = ev.get("event_type", "CATALYST")
        rate = float(ev.get("rate_per_unit", 0.0) or 0.0)
        payout_inr = round(rate * qty * forex_rate, 2) if (qty > 0 and ev_type == "DIVIDEND") else 0.0

        all_events.append({
            "event_id": f"US_{sym}_{ev['date']}_{ev_type}",
            "date": ev["date"],
            "event_type": ev_type,
            "direction": "INFLOW" if payout_inr > 0 else "CATALYST",
            "title": f"{sym} {ev_type.title()}",
            "description": f"{ev.get('purpose', '')} (Held: {qty:.1f} shares)",
            "amount_inr": payout_inr,
            "symbol": sym,
            "units": qty,
            "tax_treatment": ev.get("tax_treatment", "Foreign Slab Rate"),
            "source": "YFINANCE"
        })

    # 3. Harvest SGB Coupons
    sgb_events = get_sgb_coupon_events(holdings, days_ahead=days_ahead)
    all_events.extend(sgb_events)

    # 4. Harvest REIT & InvIT Distributions
    reit_events = get_reit_distribution_events(holdings, days_ahead=days_ahead, force=force, tenant_id=tenant_id)
    all_events.extend(reit_events)

    # 5. Scheduled Active Monthly SIP Outflows
    mandates = get_active_sip_mandates(tenant_id=tenant_id)
    curr_d = today
    while curr_d <= max_date:
        for m in mandates:
            if m["debit_day"] == curr_d.day:
                disp_name = m.get("name") or m.get("scheme_name")
                full_name = m.get("scheme_name") or disp_name
                amt = float(m["monthly_amount"])
                all_events.append({
                    "event_id": f"SIP_{disp_name.replace(' ', '_')}_{int(amt)}_{curr_d.isoformat()}",
                    "date": curr_d.isoformat(),
                    "event_type": "SIP_DEBIT",
                    "direction": "OUTFLOW",
                    "title": disp_name,
                    "scheme_name": full_name,
                    "symbol": disp_name,
                    "isin": "",
                    "description": f"Scheduled monthly SIP debit ({full_name})",
                    "amount_inr": -amt,
                    "units": 0,
                    "tax_treatment": "Capital Investment (Outflow)",
                    "source": m.get("source", "ACTIVE_SIP_SCHEDULE")
                })
        curr_d += timedelta(days=1)

    # 6. SEBI 10th-of-the-Month AMC Portfolio Disclosure Catalysts
    for m_offset in [0, 1]:
        d_10 = (today.replace(day=10) if m_offset == 0 else (today.replace(day=1) + timedelta(days=32)).replace(day=10))
        if today <= d_10 <= max_date:
            all_events.append({
                "event_id": f"AMC_DISCLOSURE_{d_10.isoformat()}",
                "date": d_10.isoformat(),
                "event_type": "AMC_DISCLOSURE",
                "direction": "CATALYST",
                "title": "SEBI AMC Monthly Portfolio Disclosure",
                "description": "Statutory monthly portfolio disclosures published by Indian Mutual Fund AMCs",
                "amount_inr": 0.0,
                "symbol": "AMFI",
                "units": 0,
                "tax_treatment": "Informational",
                "source": "SEBI_REGULATION"
            })

    # Filter events within window and sort chronologically
    valid_events = [e for e in all_events if today.isoformat() <= e["date"] <= max_date.isoformat()]
    valid_events.sort(key=lambda x: (x["date"], 0 if x["direction"] == "INFLOW" else 1))

    # Compute KPI Summaries for Next 30 Days
    next_30 = today + timedelta(days=30)
    inflows_30d = sum(e["amount_inr"] for e in valid_events if e["direction"] == "INFLOW" and e["date"] <= next_30.isoformat())
    outflows_30d = sum(abs(e["amount_inr"]) for e in valid_events if e["direction"] == "OUTFLOW" and e["date"] <= next_30.isoformat())
    net_cashflow_30d = inflows_30d - outflows_30d
    earnings_count_30d = sum(1 for e in valid_events if e["event_type"] == "EARNINGS" and e["date"] <= next_30.isoformat())

    # Compute REIT / InvIT Disclosures Summary
    reit_summary = get_reit_disclosures_summary(holdings, force=force)
    sip_summary = get_sip_schedule_summary(tenant_id=tenant_id)

    return {
        "as_of_date": today.isoformat(),
        "window_days": days_ahead,
        "kpis": {
            "projected_inflows_30d_inr": round(inflows_30d, 2),
            "projected_outflows_30d_inr": round(outflows_30d, 2),
            "net_cashflow_30d_inr": round(net_cashflow_30d, 2),
            "upcoming_earnings_count_30d": earnings_count_30d,
            "active_sip_mandates_count": len(mandates)
        },
        "reit_summary": reit_summary,
        "sip_summary": sip_summary,
        "events": valid_events
    }
