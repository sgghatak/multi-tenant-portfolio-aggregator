import re
from datetime import date, datetime, timedelta
from typing import Dict, Any, List, Optional
from collections import defaultdict
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info

from modules.categorizer import map_to_strict_category
from modules.models import AggregatedPortfolio, CanonicalHolding, AssetClass, BrokerSource
from modules.xirr import get_holding_transactions_detail, is_international_security


def is_sec_112a_asset(name: str = "", symbol: str = "", source: str = "", asset_class: Any = None) -> bool:
    """
    Returns True for domestic equity securities (equities, domestic equity MFs, REITs, InvITs).
    Returns False for foreign/overseas assets and international ETFs (MAHKTECH, MONQ50, MASPTOP50, MON100, US equities, UCITS).
    International/foreign assets are taxed under Section 112 (12.5% flat) and do NOT get the Section 112A ₹1.25L exemption.
    """
    su = (symbol or "").upper()
    nu = (name or "").upper()
    FOREIGN_ETFS = {
        "MAHKTECH", "MONQ50", "MASPTOP50", "MON100", "MAFANG",
        "FANG", "HNGSNGBEES", "HANGSENGBEES", "N100", "HNDQETF", "MOM50"
    }
    if su in FOREIGN_ETFS or any(fe in su for fe in ("MAHKTECH", "MONQ50", "MASPTOP50", "MON100", "MAFANG")):
        return False
    if any(k in nu for k in ("HANG SENG", "HANGSENG", "HK TECH", "NASDAQ Q50", "S&P 500 TOP 50")):
        return False
    return not is_international_security(name, symbol, str(source or ""), str(asset_class or ""))


def parse_date_safe(dt_val: Any) -> Optional[date]:
    if isinstance(dt_val, date) and not isinstance(dt_val, datetime):
        return dt_val
    if isinstance(dt_val, datetime):
        return dt_val.date()
    if not dt_val:
        return None
    s = str(dt_val).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            pass
    return None


def compute_tax_harvesting_plan(
    portfolio: AggregatedPortfolio,
    owner_filter: Optional[str] = None,
    fy: str = "2026-2027",
    include_open_lots: bool = False,
    tenant_id: Optional[str] = None,
    member_aliases: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    """
    Computes tax-loss and capital gains harvesting plan for the target FY.
    Supports individual owner filtering and consolidated ALL.
    """
    today = date.today()
    # FY 2026-27
    fy_start = date(2026, 4, 1)
    fy_end = date(2027, 3, 31)
    days_until_fy_end = max(0, (fy_end - today).days)

    # Eligible asset classes for listed capital gains
    eligible_classes = {
        AssetClass.EQUITY,
        AssetClass.ETF,
        AssetClass.DOMESTIC_MF,
        AssetClass.INTERNATIONAL_MF,
        AssetClass.REIT_INVIT,
        AssetClass.COMMODITIES,
    }

    holdings_to_process = [
        h for h in portfolio.holdings
        if h.asset_class in eligible_classes and h.quantity > 0.0001
    ]

    default_owner = holdings_to_process[0].owner if holdings_to_process else "Primary"
    selected_owner = (owner_filter or default_owner or "ALL").strip()

    # Lazy connector lookup for international brokers (INDmoney / Paasa) so open foreign lots participate in INR
    indmoney_conn = None
    paasa_conn = None

    # Containers
    realized_trades_by_owner: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    open_lots_by_owner: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for h in holdings_to_process:
        owner = h.owner or "Primary"
        try:
            src_upper = str(h.source.value if hasattr(h.source, "value") else h.source).upper()
            dtl = None
            if src_upper == "PAASA":
                if paasa_conn is None:
                    from modules.connectors.paasa import PaasaConnector
                    paasa_conn = PaasaConnector()
                dtl = paasa_conn.get_transactions_for_holding(h.holding_id)
            elif src_upper == "INDMONEY":
                if indmoney_conn is None:
                    from modules.connectors.indmoney import IndmoneyConnector
                    indmoney_conn = IndmoneyConnector()
                dtl = indmoney_conn.get_transactions_for_holding(h.holding_id)

            if not dtl or not dtl.get("transactions"):
                dtl = get_holding_transactions_detail(h.holding_id)
            if not dtl or not dtl.get("transactions"):
                # Try fallback queries
                for fallback_q in [h.isin, h.symbol, h.name]:
                    if fallback_q:
                        dtl = get_holding_transactions_detail(fallback_q)
                        if dtl and dtl.get("transactions"):
                            break
            if not dtl or not dtl.get("transactions"):
                continue

            txns = dtl.get("transactions", [])
            curr = str(getattr(h, "currency", "INR") or "INR").upper()
            fx_rate = float(getattr(h, "forex_rate", 1.0) or 1.0) if curr != "INR" else 1.0
            cur_price_native = float(h.current_price or dtl.get("current_nav") or 0.0)
            cur_price_inr = cur_price_native * fx_rate if curr != "INR" else cur_price_native
            strict_cat8 = map_to_strict_category(h)

            for t in txns:
                t_date = parse_date_safe(t.get("date"))
                if not t_date:
                    continue

                status = str(t.get("status") or "").upper()
                ttype = str(t.get("type") or "").upper()
                gain_type = str(t.get("gain_type") or "").upper()
                units = float(t.get("units") or t.get("quantity") or 0.0)
                amount = float(t.get("amount") or 0.0)
                pnl = float(t.get("pnl") or 0.0)
                holding_days = int(t.get("holding_days") or (today - t_date).days)
                tax_rate = float(t.get("tax_rate") or (12.5 if "LT" in gain_type else 20.0))

                # 1. Realized trades in current FY
                is_sold = status in ("SOLD", "SALE", "REDEMPTION") or "SALE" in ttype or "REDEMPTION" in ttype
                if is_sold and fy_start <= t_date <= fy_end:
                    is_112a = is_sec_112a_asset(h.name, h.symbol, h.source, h.asset_class)
                    is_listed_foreign = any(fe in (h.symbol or "").upper() for fe in ("MAHKTECH", "MONQ50", "MASPTOP50", "MON100", "MAFANG", "FANG"))
                    lt_days = 365 if (is_112a or is_listed_foreign) else 730
                    realized_trades_by_owner[owner].append({
                        "holding_id": h.holding_id,
                        "symbol": h.symbol,
                        "name": h.name,
                        "source": str(h.source.value if hasattr(h.source, "value") else h.source),
                        "owner": owner,
                        "date": str(t_date),
                        "type": ttype,
                        "units": round(units, 4),
                        "sale_amount": round(amount, 2),
                        "pnl": round(pnl, 2),
                        "gain_type": gain_type if gain_type in ("LTCG", "LTCL", "STCG", "STCL") else ("LTCG" if pnl >= 0 and holding_days > lt_days else ("STCG" if pnl >= 0 else ("LTCL" if holding_days > lt_days else "STCL"))),
                        "holding_days": holding_days,
                        "tax_rate": tax_rate,
                        "tax_payable": round(float(t.get("tax_payable") or 0.0), 2),
                        "is_sec_112a": is_112a,
                        "tax_section": "112A (Domestic Listed)" if is_112a else "112 (International / Foreign)",
                    })

                # 2. Open unredeemed lots
                is_buy = status == "BUY" or "PURCHASE" in ttype or "SIP" in ttype
                rem_units = float(t.get("units_remaining", units))
                if is_buy and rem_units > 0.0001:
                    buy_nav_native = float(t.get("nav") or (amount / units if units > 0 else 0.0))
                    if curr != "INR":
                        # Connectors store INR cost in `amount`; prorate by remaining lot units
                        lot_invested = (amount * (rem_units / units)) if (units > 0 and amount > 0) else (rem_units * buy_nav_native * fx_rate)
                        lot_cur_val = rem_units * cur_price_inr
                        buy_nav = (lot_invested / rem_units) if rem_units > 0 else (buy_nav_native * fx_rate)
                    else:
                        buy_nav = buy_nav_native
                        lot_invested = rem_units * buy_nav
                        lot_cur_val = rem_units * cur_price_inr
                    lot_pnl = lot_cur_val - lot_invested
                    lot_pnl_pct = (lot_pnl / lot_invested * 100.0) if lot_invested > 0 else 0.0

                    is_112a = is_sec_112a_asset(h.name, h.symbol, h.source, h.asset_class)
                    is_listed_foreign = any(fe in (h.symbol or "").upper() for fe in ("MAHKTECH", "MONQ50", "MASPTOP50", "MON100", "MAFANG", "FANG"))
                    threshold_days = 365 if (is_112a or is_listed_foreign) else 730
                    is_lt = holding_days > threshold_days
                    open_gain_type = "LTCG" if (lot_pnl >= 0 and is_lt) else ("STCG" if (lot_pnl >= 0 and not is_lt) else ("LTCL" if is_lt else "STCL"))

                    open_lots_by_owner[owner].append({
                        "holding_id": h.holding_id,
                        "symbol": h.symbol,
                        "name": h.name,
                        "source": src_upper,
                        "owner": owner,
                        "category_8": strict_cat8,
                        "currency": curr,
                        "buy_date": str(t_date),
                        "days_held": holding_days,
                        "days_to_ltcg": max(0, threshold_days - holding_days),
                        "units": round(rem_units, 4),
                        "buy_nav": round(buy_nav, 2),
                        "current_price": round(cur_price_inr, 2),
                        "invested_value": round(lot_invested, 2),
                        "current_value": round(lot_cur_val, 2),
                        "unrealized_pnl": round(lot_pnl, 2),
                        "unrealized_pnl_pct": round(lot_pnl_pct, 2),
                        "gain_type": open_gain_type,
                        "is_long_term": is_lt,
                        "tax_rate": 12.5 if is_lt else 20.0,
                        "is_sec_112a": is_112a,
                        "tax_section": "112A (Domestic Listed)" if is_112a else "112 (International / Foreign)",
                    })
        except Exception as err:
            logger.debug(f"[Tax Planner] Error processing {h.symbol} ({h.owner}): {err}")

    from modules.config import settings
    from modules.tenant_context import get_tenant_members
    tid = tenant_id or settings.DEFAULT_TENANT_ID
    members = []
    try:
        members = get_tenant_members(tid)
    except Exception:
        members = []
    default_owner = next((m["display_name"] for m in members if m.get("is_default")), default_owner or "Primary")

    _run_legacy_closed = (tenant_id is None or tenant_id == settings.DEFAULT_TENANT_ID)
    try:
        if _run_legacy_closed:
            from modules.xirr import get_consolidated_trades_detailed, get_member_trades_detailed
            processed_keys = set()
        for h in holdings_to_process:
            if h.symbol and h.owner:
                processed_keys.add((h.owner.lower(), h.symbol.upper()))
                processed_keys.add((h.owner.lower(), re.sub(r"[^A-Za-z0-9]", "", h.symbol).upper()))
            if h.isin and h.owner:
                processed_keys.add((h.owner.lower(), h.isin.upper()))

        owner_trade_sources = [
            (default_owner, get_consolidated_trades_detailed(tenant_id=tid), "Zerodha/Dhan Tradebook (Closed)"),
        ]
        for m in members:
            m_name = m["display_name"]
            if m_name.lower() == default_owner.lower():
                continue
            m_det = get_member_trades_detailed(m_name, tenant_id=tid)
            if m_det:
                owner_trade_sources.append((m_name, m_det, f"Dhan ({m_name} Demat - Closed)"))

        for def_owner, source_dict, src_label in owner_trade_sources:
            for sym, txns in source_dict.items():
                sym_clean = sym.upper()
                if (def_owner.lower(), sym_clean) in processed_keys:
                    continue

                has_fy_sell = any(
                    str(t.get("type", "")).upper() in ("SELL", "SALE") and fy_start <= t.get("date", date(2000, 1, 1)) <= fy_end
                    for t in txns
                )
                if not has_fy_sell:
                    continue

                # Query holding details with owner context
                lookup_id = f"DHAN:{def_owner}:{sym_clean}" if def_owner.lower() != default_owner.lower() else sym_clean
                dtl = get_holding_transactions_detail(lookup_id, tenant_id=tid)
                if not dtl or not dtl.get("transactions"):
                    dtl = get_holding_transactions_detail(sym_clean, tenant_id=tid)
                if not dtl or not dtl.get("transactions"):
                    continue

                processed_keys.add((def_owner.lower(), sym_clean))
                processed_keys.add((def_owner.lower(), re.sub(r"[^A-Za-z0-9]", "", sym_clean)))
                # Also mark any isin or symbol found in txns
                for tx in txns:
                    t_sym = str(tx.get("symbol") or "").upper()
                    t_isin = str(tx.get("isin") or "").upper()
                    if t_sym:
                        processed_keys.add((def_owner.lower(), t_sym))
                        processed_keys.add((def_owner.lower(), re.sub(r"[^A-Za-z0-9]", "", t_sym)))
                    if t_isin:
                        processed_keys.add((def_owner.lower(), t_isin))

                display_sym = (txns[0].get("symbol") if txns else "") or sym
                for t in dtl.get("transactions", []):
                    t_date = parse_date_safe(t.get("date"))
                    if not t_date:
                        continue

                    status = str(t.get("status") or "").upper()
                    ttype = str(t.get("type") or "").upper()
                    gain_type = str(t.get("gain_type") or "").upper()
                    units = float(t.get("units") or t.get("quantity") or 0.0)
                    amount = float(t.get("amount") or 0.0)
                    pnl = float(t.get("pnl") or 0.0)
                    holding_days = int(t.get("holding_days") or (today - t_date).days)
                    tax_rate = float(t.get("tax_rate") or (12.5 if "LT" in gain_type else 20.0))

                    is_sold = status in ("SOLD", "SALE", "REDEMPTION") or "SALE" in ttype or "REDEMPTION" in ttype
                    if is_sold and fy_start <= t_date <= fy_end:
                        is_112a = is_sec_112a_asset(dtl.get("scheme_name", display_sym), display_sym, src_label)
                        is_listed_foreign = any(fe in display_sym.upper() for fe in ("MAHKTECH", "MONQ50", "MASPTOP50", "MON100", "MAFANG", "FANG"))
                        lt_days = 365 if (is_112a or is_listed_foreign) else 730
                        realized_trades_by_owner[def_owner].append({
                            "holding_id": dtl.get("holding_id", f"CLOSED:{def_owner}:{display_sym}"),
                            "symbol": display_sym,
                            "name": dtl.get("scheme_name", display_sym),
                            "source": src_label,
                            "owner": def_owner,
                            "date": str(t_date),
                            "type": ttype,
                            "units": round(units, 4),
                            "sale_amount": round(amount, 2),
                            "pnl": round(pnl, 2),
                            "gain_type": gain_type if gain_type in ("LTCG", "LTCL", "STCG", "STCL") else ("LTCG" if pnl >= 0 and holding_days > lt_days else ("STCG" if pnl >= 0 else ("LTCL" if holding_days > lt_days else "STCL"))),
                            "holding_days": holding_days,
                            "tax_rate": tax_rate,
                            "tax_payable": round(float(t.get("tax_payable") or 0.0), 2),
                            "is_sec_112a": is_112a,
                            "tax_section": "112A (Domestic Listed)" if is_112a else "112 (International / Foreign)",
                        })
    except Exception as ce:
        logger.warning(f"[Tax Planner] Error scanning closed trades: {ce}")

    # 3b. Discover and ingest closed / fully liquidated mutual fund schemes with redemptions in target FY
    try:
        if _run_legacy_closed:
            from modules.xirr import get_cams_raw_data
            from modules.connectors.cams_kfintech import detect_family_member
            cams_raw = get_cams_raw_data()
        else:
            cams_raw = {}
        for folio in cams_raw.get("folios", []):
            f_no = str(folio.get("folio", "")).strip()
            amc = str(folio.get("amc", "")).strip()
            pan = str(folio.get("PAN", "")).strip().upper()

            from modules.connectors.cams_kfintech import detect_family_member as _detect_owner
            inv_hint = f"{folio.get('investor', '')} {pan}".strip()
            folio_owner = _detect_owner(inv_hint, member_aliases, default_owner or "Primary")

            for s in folio.get("schemes", []):
                close_units = float(s.get("close", 0.0) or 0.0)
                name = str(s.get("scheme", "")).strip()
                isin = str(s.get("isin", "")).strip()
                amfi = str(s.get("amfi", "")).strip()

                # If scheme has units remaining > 0.0001, it was processed in open holdings loop (Step 1)
                if close_units > 0.0001:
                    continue

                txns = s.get("transactions", [])
                has_fy_redemption = any(
                    ("REDEMPTION" in str(t.get("type", "")).upper() or "REDEMPTION" in str(t.get("description", "")).upper() or float(t.get("units") or 0.0) < 0)
                    and parse_date_safe(t.get("date")) and fy_start <= parse_date_safe(t.get("date")) <= fy_end
                    for t in txns
                )
                if not has_fy_redemption:
                    continue

                lookup_id = f"mf:{amfi or isin or name}:{f_no}".lower()
                dtl = get_holding_transactions_detail(lookup_id, folio_hint=f_no)
                if not dtl or not dtl.get("transactions"):
                    dtl = get_holding_transactions_detail(name, folio_hint=f_no)
                if not dtl or not dtl.get("transactions"):
                    continue

                for t in dtl.get("transactions", []):
                    t_date = parse_date_safe(t.get("date"))
                    if not t_date:
                        continue
                    status = str(t.get("status") or "").upper()
                    ttype = str(t.get("type") or "").upper()
                    gain_type = str(t.get("gain_type") or "").upper()
                    units = float(t.get("units") or 0.0)
                    amount = float(t.get("amount") or 0.0)
                    pnl = float(t.get("pnl") or 0.0)
                    holding_days = int(t.get("holding_days") or (today - t_date).days)
                    tax_rate = float(t.get("tax_rate") or (12.5 if "LT" in gain_type else 20.0))

                    is_sold = status in ("SOLD", "SALE", "REDEMPTION") or "SALE" in ttype or "REDEMPTION" in ttype
                    if is_sold and fy_start <= t_date <= fy_end:
                        is_112a = is_sec_112a_asset(name, name, f"CAMS/KFintech Closed ({amc})", AssetClass.DOMESTIC_MF)
                        realized_trades_by_owner[folio_owner].append({
                            "holding_id": dtl.get("holding_id", f"CLOSED:{folio_owner}:{name}"),
                            "symbol": name,
                            "name": name,
                            "source": f"CAMS/KFintech Closed ({amc})",
                            "owner": folio_owner,
                            "date": str(t_date),
                            "type": ttype,
                            "units": round(units, 4),
                            "sale_amount": round(amount, 2),
                            "pnl": round(pnl, 2),
                            "gain_type": gain_type if gain_type in ("LTCG", "LTCL", "STCG", "STCL") else ("LTCG" if pnl >= 0 and holding_days > 365 else ("STCG" if pnl >= 0 else ("LTCL" if holding_days > 365 else "STCL"))),
                            "holding_days": holding_days,
                            "tax_rate": tax_rate,
                            "tax_payable": round(float(t.get("tax_payable") or 0.0), 2),
                            "is_sec_112a": is_112a,
                            "tax_section": "112A (Domestic Listed)" if is_112a else "112 (International / Foreign)",
                        })
    except Exception as me:
        logger.warning(f"[Tax Planner] Error scanning closed mutual fund schemes: {me}")

    # Build calculations per owner and consolidated
    def calculate_tax_metrics(realized_list: List[Dict[str, Any]], open_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        # Split realized trades into Section 112A (Domestic Listed) vs Section 112 (International / Foreign)
        sec112a_trades = [t for t in realized_list if t.get("is_sec_112a", True)]
        sec112_other_trades = [t for t in realized_list if not t.get("is_sec_112a", True)]

        # 1. Section 112A Domestic Realized Gains & Losses
        dom_ltcg = round(sum(t["pnl"] for t in sec112a_trades if t["gain_type"] == "LTCG" and t["pnl"] > 0), 2)
        dom_ltcl = round(abs(sum(t["pnl"] for t in sec112a_trades if t["gain_type"] == "LTCL" and t["pnl"] < 0)), 2)
        dom_stcg = round(sum(t["pnl"] for t in sec112a_trades if t["gain_type"] == "STCG" and t["pnl"] > 0), 2)
        dom_stcl = round(abs(sum(t["pnl"] for t in sec112a_trades if t["gain_type"] == "STCL" and t["pnl"] < 0)), 2)

        # 2. Section 112 International / Foreign Realized Gains & Losses
        other_ltcg = round(sum(t["pnl"] for t in sec112_other_trades if t["gain_type"] == "LTCG" and t["pnl"] > 0), 2)
        other_ltcl = round(abs(sum(t["pnl"] for t in sec112_other_trades if t["gain_type"] == "LTCL" and t["pnl"] < 0)), 2)
        other_stcg = round(sum(t["pnl"] for t in sec112_other_trades if t["gain_type"] == "STCG" and t["pnl"] > 0), 2)
        other_stcl = round(abs(sum(t["pnl"] for t in sec112_other_trades if t["gain_type"] == "STCL" and t["pnl"] < 0)), 2)

        # Consolidated totals
        r_ltcg = round(dom_ltcg + other_ltcg, 2)
        r_ltcl = round(dom_ltcl + other_ltcl, 2)
        r_stcg = round(dom_stcg + other_stcg, 2)
        r_stcl = round(dom_stcl + other_stcl, 2)

        # STCL offsets STCG first
        net_stcg = max(0.0, r_stcg - r_stcl)
        stcl_surplus = max(0.0, r_stcl - r_stcg)

        # LTCL offsets LTCG
        # Domestic LTCL offsets Domestic LTCG first
        net_dom_ltcg = max(0.0, dom_ltcg - dom_ltcl)
        dom_ltcl_rem = max(0.0, dom_ltcl - dom_ltcg)

        # Other LTCL offsets Other LTCG first
        net_other_ltcg = max(0.0, other_ltcg - other_ltcl)
        other_ltcl_rem = max(0.0, other_ltcl - other_ltcg)

        # Any cross LTCL offset
        if dom_ltcl_rem > 0 and net_other_ltcg > 0:
            offset = min(dom_ltcl_rem, net_other_ltcg)
            net_other_ltcg -= offset
            dom_ltcl_rem -= offset
        if other_ltcl_rem > 0 and net_dom_ltcg > 0:
            offset = min(other_ltcl_rem, net_dom_ltcg)
            net_dom_ltcg -= offset
            other_ltcl_rem -= offset

        ltcl_unabsorbed = round(dom_ltcl_rem + other_ltcl_rem, 2)

        # STCL surplus offset:
        # Per legal tax minimization, offset against taxable Section 112 (non-exempt) gains first,
        # so that the domestic Section 112A ₹1.25L exemption is preserved to maximum benefit.
        rem_stcl = stcl_surplus
        if rem_stcl > 0 and net_other_ltcg > 0:
            offset = min(rem_stcl, net_other_ltcg)
            net_other_ltcg -= offset
            rem_stcl -= offset
        if rem_stcl > 0 and net_dom_ltcg > 0:
            offset = min(rem_stcl, net_dom_ltcg)
            net_dom_ltcg -= offset
            rem_stcl -= offset

        stcl_unabsorbed = round(rem_stcl, 2)
        carry_forward_loss = round(ltcl_unabsorbed + stcl_unabsorbed, 2)

        # Section 112A Exemption: ₹1.25 Lakh applies STRICTLY to Domestic Net LTCG
        ltcg_exemption_cap = 125000.0
        ltcg_exemption_used = round(min(ltcg_exemption_cap, net_dom_ltcg), 2)
        taxable_dom_ltcg = round(max(0.0, net_dom_ltcg - ltcg_exemption_used), 2)
        remaining_ltcg_exemption = round(max(0.0, ltcg_exemption_cap - ltcg_exemption_used), 2)

        # Section 112 International / Foreign has ZERO exemption
        taxable_other_ltcg = round(net_other_ltcg, 2)
        total_taxable_ltcg = round(taxable_dom_ltcg + taxable_other_ltcg, 2)

        stcg_tax_payable = round(net_stcg * 0.20, 2)
        ltcg_tax_payable = round(total_taxable_ltcg * 0.125, 2)
        total_tax_payable = round(stcg_tax_payable + ltcg_tax_payable, 2)

        # 1. Opportunities to Harvest ₹1.25L Tax-Free LTCG (EXCLUSIVELY Section 112A Domestic Lots)
        # Foreign / international lots MUST NOT be suggested for tax-free harvesting
        ltcg_winners = sorted(
            [lot for lot in open_list if lot.get("is_sec_112a", True) and lot["is_long_term"] and lot["unrealized_pnl"] > 0],
            key=lambda x: x["unrealized_pnl"],
            reverse=True
        )

        harvest_opportunities = []
        rem_cap = remaining_ltcg_exemption
        for lot in ltcg_winners:
            gain = lot["unrealized_pnl"]
            harvestable = min(gain, rem_cap)
            tax_saved = round(harvestable * 0.125, 2)
            # Units to sell to realize exact harvestable gain
            gain_per_unit = (lot["current_price"] - lot["buy_nav"])
            units_to_sell = round(min(lot["units"], (harvestable / gain_per_unit) if gain_per_unit > 0 else lot["units"]), 4)

            harvest_opportunities.append({
                **lot,
                "harvestable_gain": round(harvestable, 2),
                "tax_saved_this_year": tax_saved,
                "suggested_units_to_sell": units_to_sell,
                "reentry_recommendation": "Sell and immediately rebuy same day to reset cost basis higher for ₹0 tax (Sec 112A)."
            })
            if rem_cap > 0:
                rem_cap = max(0.0, rem_cap - harvestable)

        # 2. Tax-Loss Harvesting Opportunities (Losing Positions)
        loss_lots = sorted(
            [lot for lot in open_list if lot["unrealized_pnl"] < -10.0],
            key=lambda x: abs(x["unrealized_pnl"]),
            reverse=True
        )

        loss_harvest_opportunities = []
        for lot in loss_lots:
            loss_amt = abs(lot["unrealized_pnl"])
            tax_rate = 20.0 if not lot["is_long_term"] else 12.5
            potential_tax_saved = round(loss_amt * (tax_rate / 100.0), 2)
            loss_harvest_opportunities.append({
                **lot,
                "loss_to_book": round(loss_amt, 2),
                "tax_rate_saved": tax_rate,
                "potential_tax_saved": potential_tax_saved,
                "loss_category": "Short-Term Loss (STCL - Offsets 20% STCG)" if not lot["is_long_term"] else "Long-Term Loss (LTCL - Offsets 12.5% LTCG)",
                "reentry_recommendation": "Book loss before March 31 to offset taxable gains. Re-enter same day or switch to equivalent sector/index ETF."
            })

        # 3. 365-Day Aging Watchlist (STCG -> LTCG Transitions)
        # Winning lots held between 300 and 365 days
        aging_watchlist = sorted(
            [
                lot for lot in open_list
                if not lot["is_long_term"] and lot["unrealized_pnl"] > 0 and 300 <= lot["days_held"] <= 365
            ],
            key=lambda x: x["days_to_ltcg"]
        )

        aging_recommendations = []
        for lot in aging_watchlist:
            gain = lot["unrealized_pnl"]
            stcg_tax_today = round(gain * 0.20, 2)
            ltcg_tax_future = round(gain * 0.125, 2)
            tax_saved_by_waiting = round(stcg_tax_today - ltcg_tax_future, 2)
            # Days remaining
            d_left = lot["days_to_ltcg"]
            buy_d = parse_date_safe(lot["buy_date"])
            anniv_d = (buy_d + timedelta(days=366)).strftime("%Y-%m-%d") if buy_d else "In a few days"

            aging_recommendations.append({
                **lot,
                "stcg_tax_today": stcg_tax_today,
                "projected_ltcg_tax": ltcg_tax_future,
                "tax_saved_by_waiting": tax_saved_by_waiting,
                "anniversary_date": anniv_d,
                "alert_message": f"Hold for {d_left} more day(s) until {anniv_d}. Selling today triggers 20% STCG tax (₹{stcg_tax_today:,.0f}). Waiting drops tax to 12.5% (saving ₹{tax_saved_by_waiting:,.0f} in tax)!"
            })

        return {
            "realized_summary": {
                "realized_ltcg": r_ltcg,
                "realized_ltcl": r_ltcl,
                "net_realized_ltcg": round(net_dom_ltcg + net_other_ltcg, 2),
                "domestic_sec_112a_ltcg": dom_ltcg,
                "domestic_sec_112a_ltcl": dom_ltcl,
                "net_domestic_sec_112a_ltcg": round(net_dom_ltcg, 2),
                "other_sec_112_ltcg": other_ltcg,
                "other_sec_112_ltcl": other_ltcl,
                "net_other_sec_112_ltcg": round(net_other_ltcg, 2),
                "realized_stcg": r_stcg,
                "realized_stcl": r_stcl,
                "net_realized_stcg": net_stcg,
                "stcl_surplus_applied_to_ltcg": round(stcl_surplus, 2),
                "carry_forward_loss": carry_forward_loss,
                "ltcg_exemption_cap": ltcg_exemption_cap,
                "ltcg_exemption_used": ltcg_exemption_used,
                "ltcg_exemption_remaining": remaining_ltcg_exemption,
                "taxable_ltcg": total_taxable_ltcg,
                "taxable_dom_ltcg": taxable_dom_ltcg,
                "taxable_other_ltcg": taxable_other_ltcg,
                "taxable_stcg": net_stcg,
                "stcg_tax_payable": stcg_tax_payable,
                "ltcg_tax_payable": ltcg_tax_payable,
                "total_tax_payable": total_tax_payable,
            },
            "realized_trades": realized_list,
            "ltcg_harvest_opportunities": harvest_opportunities,
            "loss_harvest_opportunities": loss_harvest_opportunities,
            "aging_watchlist": aging_recommendations,
            "total_open_lots": len(open_list),
            "total_realized_trades": len(realized_list),
        }

    # Consolidated ALL
    all_realized = [t for trades in realized_trades_by_owner.values() for t in trades]
    all_open = [lot for lots in open_lots_by_owner.values() for lot in lots]

    consolidated_plan = calculate_tax_metrics(all_realized, all_open)

    # Per Owner breakdown
    owner_breakdowns = {}
    pool_names = [m["display_name"] for m in members] if members else [default_owner]
    all_owners = sorted(list(set(list(realized_trades_by_owner.keys()) + list(open_lots_by_owner.keys()) + pool_names)))
    for o in all_owners:
        owner_breakdowns[o] = calculate_tax_metrics(realized_trades_by_owner[o], open_lots_by_owner[o])

    # Case-insensitive owner plan selection
    primary_plan = consolidated_plan
    active_owner = "ALL"
    if selected_owner.upper() not in ("ALL", "ALL FAMILY"):
        for o_name, o_plan in owner_breakdowns.items():
            if o_name.lower() == selected_owner.lower():
                primary_plan = o_plan
                active_owner = o_name
                break

    result_payload = {
        "status": "success",
        "fiscal_year": fy,
        "as_of_date": today.strftime("%Y-%m-%d"),
        "fy_end_date": fy_end.strftime("%Y-%m-%d"),
        "days_until_fy_end": days_until_fy_end,
        "selected_owner": active_owner,
        "realized_summary": primary_plan["realized_summary"],
        "realized_trades": primary_plan["realized_trades"],
        "ltcg_harvest_opportunities": primary_plan["ltcg_harvest_opportunities"],
        "loss_harvest_opportunities": primary_plan["loss_harvest_opportunities"],
        "aging_watchlist": primary_plan["aging_watchlist"],
        "total_open_lots": primary_plan["total_open_lots"],
        "total_realized_trades": primary_plan["total_realized_trades"],
        "owners_available": sorted(list(all_owners)),
        "owner_summaries": {
            o: {
                "realized_summary": data["realized_summary"],
                "total_harvest_opps": len(data["ltcg_harvest_opportunities"]),
                "total_loss_opps": len(data["loss_harvest_opportunities"]),
                "total_aging_lots": len(data["aging_watchlist"]),
            }
            for o, data in owner_breakdowns.items()
        }
    }
    if include_open_lots:
        result_payload["open_lots"] = all_open if active_owner == "ALL" else list(open_lots_by_owner.get(active_owner, []))
    return result_payload
