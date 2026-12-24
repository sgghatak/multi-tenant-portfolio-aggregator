import json
import os
from pathlib import Path
from datetime import date, datetime
from typing import List, Dict, Tuple, Optional, Any
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info

from modules.config import BASE_DIR

# Official / Estimated Distribution Per Unit (DPU) history for major Indian REITs & InvITs
# Format: (record_date, dpu, payout_type)
REIT_DISTRIBUTION_SCHEDULE = {
    'PGINVIT': [
        ('2021-11-18', 4.50, 'Q2 FY22 Payout'),
        ('2022-02-08', 3.00, 'Q3 FY22 Payout'),
        ('2022-06-02', 3.00, 'Q4 FY22 Payout'),
        ('2022-08-04', 3.00, 'Q1 FY23 Payout'),
        ('2022-11-17', 3.00, 'Q2 FY23 Payout'),
        ('2023-02-15', 3.00, 'Q3 FY23 Payout'),
        ('2023-05-31', 3.00, 'Q4 FY23 Payout'),
        ('2023-08-10', 3.00, 'Q1 FY24 Payout'),
        ('2023-11-17', 3.00, 'Q2 FY24 Payout'),
        ('2024-02-15', 3.00, 'Q3 FY24 Payout'),
        ('2024-05-29', 3.00, 'Q4 FY24 Payout'),
        ('2024-08-06', 3.00, 'Q1 FY25 Payout'),
        ('2024-11-14', 3.00, 'Q2 FY25 Payout'),
        ('2025-02-12', 3.00, 'Q3 FY25 Payout'),
        ('2025-05-28', 3.00, 'Q4 FY25 Payout'),
        ('2025-08-08', 3.00, 'Q1 FY26 Payout'),
        ('2025-11-14', 3.00, 'Q2 FY26 Payout'),
        ('2026-02-12', 3.00, 'Q3 FY26 Payout'),
        ('2026-05-27', 3.00, 'Q4 FY26 Payout'),
        ('2026-08-07', 3.00, 'Q1 FY27 Payout'),
    ],
    'INDIGRID': [
        ('2021-08-09', 3.19, 'Q1 FY22 Payout'),
        ('2021-11-11', 3.19, 'Q2 FY22 Payout'),
        ('2022-02-09', 3.19, 'Q3 FY22 Payout'),
        ('2022-05-26', 3.19, 'Q4 FY22 Payout'),
        ('2022-08-10', 3.30, 'Q1 FY23 Payout'),
        ('2022-11-17', 3.30, 'Q2 FY23 Payout'),
        ('2023-02-02', 3.30, 'Q3 FY23 Payout'),
        ('2023-05-19', 3.45, 'Q4 FY23 Payout'),
        ('2023-08-10', 3.45, 'Q1 FY24 Payout'),
        ('2023-11-16', 3.45, 'Q2 FY24 Payout'),
        ('2024-02-07', 3.45, 'Q3 FY24 Payout'),
        ('2024-05-29', 3.45, 'Q4 FY24 Payout'),
        ('2024-08-08', 3.55, 'Q1 FY25 Payout'),
        ('2024-11-14', 3.55, 'Q2 FY25 Payout'),
        ('2025-02-06', 3.55, 'Q3 FY25 Payout'),
        ('2025-05-21', 3.55, 'Q4 FY25 Payout'),
        ('2025-08-07', 3.55, 'Q1 FY26 Payout'),
        ('2025-11-13', 3.55, 'Q2 FY26 Payout'),
        ('2026-02-05', 3.55, 'Q3 FY26 Payout'),
        ('2026-05-20', 3.55, 'Q4 FY26 Payout'),
        ('2026-08-06', 3.55, 'Q1 FY27 Payout'),
    ],
    'IRBINVIT': [
        ('2021-08-05', 2.50, 'Q1 FY22 Payout'),
        ('2021-11-03', 2.50, 'Q2 FY22 Payout'),
        ('2022-02-03', 2.00, 'Q3 FY22 Payout'),
        ('2022-05-25', 2.00, 'Q4 FY22 Payout'),
        ('2022-08-04', 2.00, 'Q1 FY23 Payout'),
        ('2022-11-03', 2.00, 'Q2 FY23 Payout'),
        ('2023-02-09', 2.00, 'Q3 FY23 Payout'),
        ('2023-05-25', 2.00, 'Q4 FY23 Payout'),
        ('2023-08-03', 2.00, 'Q1 FY24 Payout'),
        ('2023-11-02', 2.00, 'Q2 FY24 Payout'),
        ('2024-02-08', 2.00, 'Q3 FY24 Payout'),
        ('2024-05-23', 2.00, 'Q4 FY24 Payout'),
        ('2024-08-08', 2.00, 'Q1 FY25 Payout'),
        ('2024-11-07', 2.00, 'Q2 FY25 Payout'),
        ('2025-02-06', 2.00, 'Q3 FY25 Payout'),
        ('2025-05-22', 2.00, 'Q4 FY25 Payout'),
        ('2025-08-07', 2.00, 'Q1 FY26 Payout'),
        ('2025-11-06', 2.00, 'Q2 FY26 Payout'),
        ('2026-02-05', 2.00, 'Q3 FY26 Payout'),
        ('2026-05-21', 2.00, 'Q4 FY26 Payout'),
        ('2026-08-06', 2.00, 'Q1 FY27 Payout'),
    ],
    'EMBASSY': [
        ('2020-05-28', 5.83, 'Q4 FY20 Payout'),
        ('2020-08-14', 5.34, 'Q1 FY21 Payout'),
        ('2020-11-10', 5.50, 'Q2 FY21 Payout'),
        ('2021-02-18', 5.40, 'Q3 FY21 Payout'),
        ('2021-05-19', 5.60, 'Q4 FY21 Payout'),
        ('2021-08-10', 5.64, 'Q1 FY22 Payout'),
        ('2021-11-09', 5.66, 'Q2 FY22 Payout'),
        ('2022-02-08', 5.20, 'Q3 FY22 Payout'),
        ('2022-05-06', 5.26, 'Q4 FY22 Payout'),
        ('2022-07-28', 5.33, 'Q1 FY23 Payout'),
        ('2022-10-27', 5.46, 'Q2 FY23 Payout'),
        ('2023-02-02', 5.31, 'Q3 FY23 Payout'),
        ('2023-05-04', 5.61, 'Q4 FY23 Payout'),
        ('2023-08-03', 5.38, 'Q1 FY24 Payout'),
        ('2023-11-02', 5.53, 'Q2 FY24 Payout'),
        ('2024-02-08', 5.20, 'Q3 FY24 Payout'),
        ('2024-05-03', 5.52, 'Q4 FY24 Payout'),
        ('2024-08-01', 5.60, 'Q1 FY25 Payout'),
        ('2024-10-31', 5.65, 'Q2 FY25 Payout'),
        ('2025-02-06', 5.60, 'Q3 FY25 Payout'),
        ('2025-05-08', 5.75, 'Q4 FY25 Payout'),
        ('2025-08-07', 5.80, 'Q1 FY26 Payout'),
        ('2025-11-06', 5.80, 'Q2 FY26 Payout'),
        ('2026-02-05', 5.80, 'Q3 FY26 Payout'),
        ('2026-05-07', 5.85, 'Q4 FY26 Payout'),
        ('2026-08-06', 5.85, 'Q1 FY27 Payout'),
    ],
    'MINDSPACE': [
        ('2020-11-19', 4.78, 'Q2 FY21 Payout'),
        ('2021-02-19', 4.78, 'Q3 FY21 Payout'),
        ('2021-05-24', 4.80, 'Q4 FY21 Payout'),
        ('2021-08-19', 4.60, 'Q1 FY22 Payout'),
        ('2021-11-18', 4.60, 'Q2 FY22 Payout'),
        ('2022-02-18', 4.64, 'Q3 FY22 Payout'),
        ('2022-05-19', 4.61, 'Q4 FY22 Payout'),
        ('2022-08-18', 4.74, 'Q1 FY23 Payout'),
        ('2022-11-18', 4.75, 'Q2 FY23 Payout'),
        ('2023-02-17', 4.80, 'Q3 FY23 Payout'),
        ('2023-05-12', 4.80, 'Q4 FY23 Payout'),
        ('2023-08-11', 4.80, 'Q1 FY24 Payout'),
        ('2023-11-10', 4.79, 'Q2 FY24 Payout'),
        ('2024-02-09', 4.80, 'Q3 FY24 Payout'),
        ('2024-05-10', 4.82, 'Q4 FY24 Payout'),
        ('2024-08-09', 4.90, 'Q1 FY25 Payout'),
        ('2024-11-08', 4.95, 'Q2 FY25 Payout'),
        ('2025-02-07', 4.95, 'Q3 FY25 Payout'),
        ('2025-05-09', 5.00, 'Q4 FY25 Payout'),
        ('2025-08-08', 5.05, 'Q1 FY26 Payout'),
        ('2025-11-07', 5.05, 'Q2 FY26 Payout'),
        ('2026-02-06', 5.10, 'Q3 FY26 Payout'),
        ('2026-05-08', 5.15, 'Q4 FY26 Payout'),
        ('2026-08-07', 5.15, 'Q1 FY27 Payout'),
    ],
    'BIRET': [
        ('2021-06-03', 6.00, 'Q4 FY21 Payout'),
        ('2021-08-18', 6.00, 'Q1 FY22 Payout'),
        ('2021-11-17', 5.00, 'Q2 FY22 Payout'),
        ('2022-02-18', 5.00, 'Q3 FY22 Payout'),
        ('2022-05-27', 5.10, 'Q4 FY22 Payout'),
        ('2022-08-18', 5.10, 'Q1 FY23 Payout'),
        ('2022-11-17', 5.10, 'Q2 FY23 Payout'),
        ('2023-02-17', 5.00, 'Q3 FY23 Payout'),
        ('2023-05-25', 5.00, 'Q4 FY23 Payout'),
        ('2023-08-18', 4.85, 'Q1 FY24 Payout'),
        ('2023-11-17', 4.85, 'Q2 FY24 Payout'),
        ('2024-02-16', 4.75, 'Q3 FY24 Payout'),
        ('2024-05-24', 4.75, 'Q4 FY24 Payout'),
        ('2024-08-16', 4.65, 'Q1 FY25 Payout'),
        ('2024-11-15', 4.65, 'Q2 FY25 Payout'),
        ('2025-02-14', 4.65, 'Q3 FY25 Payout'),
        ('2025-05-23', 4.70, 'Q4 FY25 Payout'),
        ('2025-08-14', 4.75, 'Q1 FY26 Payout'),
        ('2025-11-14', 4.75, 'Q2 FY26 Payout'),
        ('2026-02-13', 4.75, 'Q3 FY26 Payout'),
        ('2026-05-22', 4.80, 'Q4 FY26 Payout'),
        ('2026-08-14', 4.80, 'Q1 FY27 Payout'),
    ],
    'NXST': [
        ('2023-08-18', 0.98, 'Q1 FY24 Payout'),
        ('2023-11-17', 2.22, 'Q2 FY24 Payout'),
        ('2024-02-16', 2.24, 'Q3 FY24 Payout'),
        ('2024-05-17', 2.26, 'Q4 FY24 Payout'),
        ('2024-08-16', 2.28, 'Q1 FY25 Payout'),
        ('2024-11-15', 2.29, 'Q2 FY25 Payout'),
        ('2025-02-14', 2.30, 'Q3 FY25 Payout'),
        ('2025-05-16', 2.32, 'Q4 FY25 Payout'),
        ('2025-08-15', 2.34, 'Q1 FY26 Payout'),
        ('2025-11-14', 2.35, 'Q2 FY26 Payout'),
        ('2026-02-13', 2.36, 'Q3 FY26 Payout'),
        ('2026-05-15', 2.38, 'Q4 FY26 Payout'),
        ('2026-08-14', 2.40, 'Q1 FY27 Payout'),
    ],
    'KRT': [
        ('2025-11-14', 2.10, 'Q2 FY26 Payout'),
        ('2026-02-13', 2.15, 'Q3 FY26 Payout'),
        ('2026-05-15', 2.20, 'Q4 FY26 Payout'),
        ('2026-08-14', 2.25, 'Q1 FY27 Payout'),
    ],
    'INDUSINVIT': [
        ('2024-05-31', 3.00, 'Q4 FY24 Distribution (Post-Listing)'),
        ('2024-08-16', 3.00, 'Q1 FY25 Distribution'),
        ('2024-09-16', 1.00, 'Interim Special Distribution'),
        ('2024-11-08', 2.20, 'Q2 FY25 Distribution'),
        ('2025-02-03', 2.75, 'Q3 FY25 Distribution'),
        ('2025-05-12', 2.25, 'Q4 FY25 Distribution'),
        ('2025-08-04', 3.25, 'Q1 FY26 Distribution'),
        ('2025-11-12', 3.35, 'Q2 FY26 Distribution'),
        ('2026-02-06', 3.40, 'Q3 FY26 Distribution'),
        ('2026-05-05', 3.50, 'Q4 FY26 Distribution'),
        ('2026-08-10', 3.55, 'Q1 FY27 Distribution'),
    ],
    'BAGMANE': [
        ('2026-08-14', 2.80, 'Q1 FY27 Payout'),
    ],
    'ANANTAM': [
        ('2025-11-14', 2.40, 'Q2 FY26 Payout'),
        ('2026-02-13', 2.40, 'Q3 FY26 Payout'),
        ('2026-05-15', 2.40, 'Q4 FY26 Payout'),
        ('2026-08-14', 2.40, 'Q1 FY27 Payout'),
    ],
    'RIIT': [
        ('2026-08-13', 2.40, 'Q1 FY27 Payout'),
    ],
    'CITIUSINVT': [
        ('2026-08-14', 2.00, 'Q1 FY27 Payout'),
    ],
}

PAYOUTS_FILE = BASE_DIR / "data" / "reit_payouts.json"


def clean_symbol(sym: str) -> str:
    return sym.replace('-RR', '').replace('-IV', '').replace('.NS', '').strip().upper()


def get_units_on_date(trades: List[Dict], target_date: date) -> float:
    """Computes net cumulative units held on target_date from historical trade ledger."""
    cum_units = 0.0
    for t in sorted(trades, key=lambda x: x['date']):
        t_date = t['date']
        if isinstance(t_date, str):
            t_date = datetime.strptime(t_date, "%Y-%m-%d").date()
        if t_date <= target_date:
            qty = float(t.get('units', 0.0) or t.get('quantity', 0.0))
            t_type = str(t.get('type', 'BUY')).upper()
            if t_type == 'BUY':
                cum_units += qty
            elif t_type in ('SELL', 'SOLD'):
                cum_units -= qty
    return max(0.0, cum_units)


def _payouts_file_for_tenant(tenant_id: Optional[str] = None) -> Path:
    from modules.config import settings
    if tenant_id:
        tenant_file = settings.get_tenant_dir(tenant_id) / "reit_payouts.json"
        if tenant_id != settings.DEFAULT_TENANT_ID:
            return tenant_file
        if tenant_file.exists() or not PAYOUTS_FILE.exists():
            return tenant_file
    return PAYOUTS_FILE


def generate_reit_payouts_ledger(
    tenant_id: Optional[str] = None,
    dhan_connector: Optional[Any] = None,
) -> Dict[str, List[Dict]]:
    """
    Matches trades from master trade ledgers against the official distribution schedules
    and produces a structured ledger of all quarterly payouts.
    Preserves user edits if reit_payouts.json already exists!
    """
    from modules.config import settings
    from modules.xirr import get_consolidated_trades_detailed
    tid = tenant_id or settings.DEFAULT_TENANT_ID
    is_default = (tid == settings.DEFAULT_TENANT_ID)
    payouts_file = _payouts_file_for_tenant(tenant_id)

    master_trades = get_consolidated_trades_detailed(tenant_id=tenant_id)

    # Load existing overrides/edits if present
    existing_data: Dict[str, List[Dict]] = {}
    if payouts_file.exists():
        try:
            existing_data = json.loads(payouts_file.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"[REIT Payouts] Could not read existing {payouts_file}: {e}")

    # Build existing map by id for quick lookup
    existing_by_id = {}
    for sym, payouts in existing_data.items():
        for p in payouts:
            existing_by_id[p['id']] = p

    # Also incorporate Dhan trade history from tenant accounts
    try:
        dhan_conn = dhan_connector
        if dhan_conn is None:
            if is_default and tenant_id is None:
                from modules.connectors.dhan import DhanConnector
                dhan_conn = DhanConnector()
            elif tenant_id is not None:
                from modules.tenant_connectors import TenantConnectorFactory
                dhan_conn = TenantConnectorFactory.for_tenant(tid).dhan
        if dhan_conn is not None:
            for d_owner, d_trades in dhan_conn.fetch_trade_history().items():
                for dt_item in d_trades:
                    dt_str = dt_item.get("exchangeTime", "")[:10]
                    try:
                        pdt = datetime.strptime(dt_str, "%Y-%m-%d").date()
                    except Exception:
                        continue
                    tsym = (dt_item.get("tradingSymbol") or dt_item.get("customSymbol") or "").upper()
                    tisin = (dt_item.get("isin") or "").upper()
                    tqty = float(dt_item.get("tradedQuantity", 0))
                    tpx = float(dt_item.get("tradedPrice", 0))
                    ttype = dt_item.get("transactionType", "BUY").upper()
                    t_obj = {
                        "date": pdt,
                        "broker": f"Dhan ({d_owner})",
                        "symbol": tsym,
                        "type": ttype,
                        "units": tqty,
                        "price": tpx,
                        "amount": round(tqty * tpx, 2),
                    }
                    master_trades.setdefault(tsym, []).append(t_obj)
                    if tisin:
                        master_trades.setdefault(tisin, []).append(t_obj)
                    if 'RAAJMARG' in tsym or tisin == 'INE2PB023011' or tsym == 'RIIT':
                        master_trades.setdefault('RIIT', []).append(t_obj)
    except Exception as d_err:
        logger.debug(f"[REIT Payouts] Error merging Dhan trades: {d_err}")

    result: Dict[str, List[Dict]] = {}

    for sym, schedule in REIT_DISTRIBUTION_SCHEDULE.items():
        # Find all trades matching this symbol or its variants
        sym_trades = []
        target_keys = {sym, f"{sym}-RR", f"{sym}-IV", f"{sym}INVT"}
        try:
            from modules.xirr import SYMBOL_ALIASES
            for alias in SYMBOL_ALIASES.get(sym, []):
                target_keys.add(alias)
                target_keys.add(f"{alias}-RR")
                target_keys.add(f"{alias}-IV")
        except Exception:
            pass
        for k in target_keys:
            if k in master_trades:
                sym_trades.extend(master_trades[k])

        # Deduplicate trades by (date, units, amount)
        seen_t = set()
        uniq_trades = []
        for t in sym_trades:
            t_d = t['date']
            if isinstance(t_d, str):
                t_d = datetime.strptime(t_d, "%Y-%m-%d").date()
            t_amt = round(float(t.get('amount', 0.0)), 2)
            t_q = round(float(t.get('units', 0.0) or t.get('quantity', 0.0)), 4)
            key = (t_d, t_q, t_amt)
            if key not in seen_t:
                seen_t.add(key)
                uniq_trades.append({'date': t_d, 'units': t_q, 'type': t.get('type', 'BUY')})

        payouts_for_sym = []
        for dt_str, dpu, desc in schedule:
            p_date = datetime.strptime(dt_str, "%Y-%m-%d").date()
            units_held = get_units_on_date(uniq_trades, p_date)
            p_id = f"{sym}_{dt_str}"

            if units_held > 0 or p_id in existing_by_id:
                if p_id in existing_by_id:
                    # Keep existing user-edited or saved entry
                    entry = existing_by_id[p_id]
                else:
                    amt = round(units_held * dpu, 2)
                    entry = {
                        "id": p_id,
                        "symbol": sym,
                        "date": dt_str,
                        "units": round(units_held, 4),
                        "dpu": dpu,
                        "amount": amt,
                        "description": desc,
                        "is_edited": False,
                        "is_included": True,
                        "created_at": datetime.utcnow().isoformat(),
                    }
                payouts_for_sym.append(entry)

        # Also preserve any manual user-added payouts for this symbol that were not in schedule
        if sym in existing_data:
            for p in existing_data[sym]:
                if p.get("is_manual_addition") and p['id'] not in [x['id'] for x in payouts_for_sym]:
                    payouts_for_sym.append(p)

        payouts_for_sym.sort(key=lambda x: x['date'])
        result[sym] = payouts_for_sym

    # Save to disk
    payouts_file.parent.mkdir(parents=True, exist_ok=True)
    payouts_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
    logger.success(f"[REIT Payouts] Successfully generated payouts ledger across {len(result)} REITs/InvITs.")
    return result


def get_all_reit_payouts(tenant_id: Optional[str] = None) -> Dict[str, List[Dict]]:
    if tenant_id:
        from modules.tenant_context import get_tenant_reit_payouts
        db_payouts = get_tenant_reit_payouts(tenant_id)
        if db_payouts:
            return db_payouts
    payouts_file = _payouts_file_for_tenant(tenant_id)
    if not payouts_file.exists():
        return generate_reit_payouts_ledger(tenant_id=tenant_id)
    try:
        return json.loads(payouts_file.read_text(encoding="utf-8"))
    except Exception:
        return generate_reit_payouts_ledger(tenant_id=tenant_id)


def get_reit_cashflows(symbol: str, tenant_id: Optional[str] = None) -> List[Tuple[date, float]]:
    """
    Returns list of (date, amount) positive cash flows for XIRR computation.
    """
    sym = clean_symbol(symbol)
    all_payouts = get_all_reit_payouts(tenant_id=tenant_id)
    entries = all_payouts.get(sym, [])
    if not entries:
        try:
            from modules.xirr import SYMBOL_ALIASES
            for alias in SYMBOL_ALIASES.get(sym, []):
                if alias in all_payouts:
                    entries = all_payouts[alias]
                    break
        except Exception:
            pass
    cfs = []
    for e in entries:
        if e.get("is_included", True) and float(e.get("amount", 0.0)) > 0:
            d = datetime.strptime(e['date'], "%Y-%m-%d").date()
            cfs.append((d, float(e['amount'])))
    return cfs


def update_reit_payout(payout_id: str, new_amount: float, new_units: Optional[float] = None, is_included: bool = True, tenant_id: Optional[str] = None) -> bool:
    payouts_file = _payouts_file_for_tenant(tenant_id)
    all_payouts = get_all_reit_payouts(tenant_id=tenant_id)
    found = False
    for sym, payouts in all_payouts.items():
        for p in payouts:
            if p['id'] == payout_id:
                p['amount'] = round(float(new_amount), 2)
                if new_units is not None:
                    p['units'] = round(float(new_units), 4)
                p['is_included'] = bool(is_included)
                p['is_edited'] = True
                p['updated_at'] = datetime.utcnow().isoformat()
                found = True
                break
        if found:
            break
    if found:
        payouts_file.parent.mkdir(parents=True, exist_ok=True)
        payouts_file.write_text(json.dumps(all_payouts, indent=2), encoding="utf-8")
    return found


def add_reit_payout(symbol: str, date_str: str, amount: float, units: float, description: str = "Quarterly Distribution", tenant_id: Optional[str] = None) -> bool:
    payouts_file = _payouts_file_for_tenant(tenant_id)
    sym = clean_symbol(symbol)
    all_payouts = get_all_reit_payouts(tenant_id=tenant_id)
    if sym not in all_payouts:
        all_payouts[sym] = []
    
    p_id = f"{sym}_{date_str}_{int(datetime.utcnow().timestamp())}"
    dpu = round(amount / units, 4) if units > 0 else 0.0
    entry = {
        "id": p_id,
        "symbol": sym,
        "date": date_str,
        "units": round(float(units), 4),
        "dpu": dpu,
        "amount": round(float(amount), 2),
        "description": description,
        "is_edited": True,
        "is_manual_addition": True,
        "is_included": True,
        "created_at": datetime.utcnow().isoformat(),
    }
    all_payouts[sym].append(entry)
    all_payouts[sym].sort(key=lambda x: x['date'])
    payouts_file.parent.mkdir(parents=True, exist_ok=True)
    payouts_file.write_text(json.dumps(all_payouts, indent=2), encoding="utf-8")
    return True


def delete_reit_payout(payout_id: str, tenant_id: Optional[str] = None) -> bool:
    payouts_file = _payouts_file_for_tenant(tenant_id)
    all_payouts = get_all_reit_payouts(tenant_id=tenant_id)
    found = False
    for sym, payouts in all_payouts.items():
        for i, p in enumerate(payouts):
            if p['id'] == payout_id:
                payouts.pop(i)
                found = True
                break
        if found:
            break
    if found:
        payouts_file.parent.mkdir(parents=True, exist_ok=True)
        payouts_file.write_text(json.dumps(all_payouts, indent=2), encoding="utf-8")
    return found


def reset_reit_payouts(symbol: Optional[str] = None, tenant_id: Optional[str] = None) -> bool:
    """Reset to auto-calculated corporate action baseline."""
    payouts_file = _payouts_file_for_tenant(tenant_id)
    if symbol:
        sym = clean_symbol(symbol)
        if payouts_file.exists():
            data = json.loads(payouts_file.read_text(encoding="utf-8"))
            if sym in data:
                del data[sym]
                payouts_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    else:
        if payouts_file.exists():
            payouts_file.unlink()
    generate_reit_payouts_ledger(tenant_id=tenant_id)
    return True
