import os
import re
import csv
import glob
import json
try:
    import requests
except ImportError:
    requests = None
from pathlib import Path
from datetime import date, datetime
from typing import List, Tuple, Dict, Optional, Any
from collections import defaultdict, Counter
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info

from modules.config import settings, BASE_DIR
from modules.models import CanonicalHolding, BrokerSource

# Ticker symbol alias mappings across historical trades and current holdings
ALIAS_GROUPS = [
    # ICICI Nifty 50 ETF (ICICINIFTY renamed to NIFTYIETF)
    {'NIFTYIETF', 'ICICINIFTY'},
    # Nippon Midcap 150 ETF (Reliance ETF -> Nippon ETF -> BEES)
    {'MID150BEES', 'RETFMID150', 'NETFMID150'},
    # ICICI Next 50 ETF (ICICINXT50 renamed to NEXT50IETF)
    {'NEXT50IETF', 'ICICINXT50'},
    # Motilal Oswal Nasdaq 100 ETF (N100 -> MON100 / MON200)
    {'MON100', 'N100', 'MON200'},
    # Nippon India Silver ETF (NETFSILVER -> SILVERBEES)
    {'SILVERBEES', 'NETFSILVER'},
    # ICICI Prudential Silver ETF (ICICISILVE -> SILVERIETF)
    {'SILVERIETF', 'ICICISILVE'},
    # Nippon India Consumption ETF (NETFCONSUM -> CONSUMBEES)
    {'CONSUMBEES', 'NETFCONSUM'},
    # Reliance / Nippon IT ETF
    {'ITBEES', 'NETFIT', 'RELCAPAMCNETFIT'},
    # State Bank of India
    {'SBIN', 'SBI'},
    # REITs & InvITs with/without suffixes
    {'MINDSPACE', 'MINDSPACE-RR'},
    {'BIRET', 'BIRET-RR'},
    {'EMBASSY', 'EMBASSY-RR'},
    {'NXST', 'NXST-RR'},
    {'PGINVIT', 'PGINVIT-IV'},
    {'BHINVIT', 'BHINVIT-IV', 'INDUSINVIT', 'INDUS', 'INE0NHL23019'},
    {'ANANTAM', 'ANANTAM-IV'},
    {'CITIUSINVT', 'CITIUSINVT-IV'},
    {'RIIT', 'RIIT-IV', 'INE2PB023011'},

    {'KRT', 'KRT-RR'},
    # Sovereign Gold Bonds
    {'SGBAUG28', 'SGBAUG28V', 'SGBAUG28V-GB', 'SGBAUG28-GB'},
]

SYMBOL_ALIASES: Dict[str, List[str]] = defaultdict(list)
for grp in ALIAS_GROUPS:
    for s in grp:
        for target in grp:
            if target not in SYMBOL_ALIASES[s]:
                SYMBOL_ALIASES[s].append(target)
        s_clean = s.replace('-RR', '').replace('-IV', '').replace('-GB', '')
        if s_clean != s:
            for target in grp:
                if target not in SYMBOL_ALIASES[s_clean]:
                    SYMBOL_ALIASES[s_clean].append(target)

# Per-tenant cached historical transactions
_tenant_caches: Dict[str, Dict[str, Any]] = {}


def _tcache(tenant_id: Optional[str] = None) -> Dict[str, Any]:
    tid = tenant_id or settings.DEFAULT_TENANT_ID
    if tid not in _tenant_caches:
        _tenant_caches[tid] = {
            "cams_mtime": 0.0,
        }
    return _tenant_caches[tid]


def _tenant_paths(tenant_id: Optional[str] = None) -> Dict[str, Any]:
    tid = tenant_id or settings.DEFAULT_TENANT_ID
    is_default = (tid == settings.DEFAULT_TENANT_ID)
    legacy_data = BASE_DIR / "data"

    stmt_dir = settings.get_tenant_dir(tid, "statements")
    if is_default and (not stmt_dir.exists() or not list(stmt_dir.glob("*.pdf"))):
        if settings.CAS_PDF_DIR.exists():
            stmt_dir = settings.CAS_PDF_DIR

    tb_dir = settings.get_tenant_dir(tid, "tradebooks")
    if is_default and (not tb_dir.exists() or not any(tb_dir.iterdir())):
        if (legacy_data / "tradebooks").exists():
            tb_dir = legacy_data / "tradebooks"

    sgb_file = settings.get_tenant_dir(tid) / "sgb_transactions_master.tsv"
    if is_default and not sgb_file.exists() and (legacy_data / "sgb_transactions_master.tsv").exists():
        sgb_file = legacy_data / "sgb_transactions_master.tsv"

    return {
        "tid": tid,
        "is_default": is_default,
        "statements_dir": stmt_dir,
        "cache_dir": settings.get_tenant_dir(tid, "cache"),
        "tradebooks_dir": tb_dir,
        "indmoney_dir": settings.get_tenant_dir(tid, "indmoney"),
        "sgb_master": sgb_file,
    }


def calculate_xirr(cashflows: List[Tuple[date, float]], guess: float = 0.12, max_iter: int = 100, tol: float = 1e-6) -> Optional[float]:
    """
    Pure Python Newton-Raphson XIRR solver with Bisection fallback.
    cashflows: List of (date, amount) tuples. Negative = investment, Positive = return/terminal value.
    Returns annualized percentage return (e.g. 18.5 for 18.5%) or None if undefined.
    """
    if len(cashflows) < 2:
        return None

    clean_cf = [(d, a) for d, a in cashflows if abs(a) > 1e-4]
    if len(clean_cf) < 2:
        return None

    has_pos = any(a > 0 for _, a in clean_cf)
    has_neg = any(a < 0 for _, a in clean_cf)
    if not (has_pos and has_neg):
        return None

    clean_cf.sort(key=lambda x: x[0])
    d0 = clean_cf[0][0]
    events = [((d - d0).days / 365.0, a) for d, a in clean_cf]

    # If duration between first and last cash flow is under 7 days, XIRR is mathematically uninformative
    if events[-1][0] < (7.0 / 365.0):
        total_in = sum(abs(a) for _, a in clean_cf if a < 0)
        total_out = sum(a for _, a in clean_cf if a > 0)
        if total_in > 0:
            abs_ret = ((total_out - total_in) / total_in) * 100.0
            return round(abs_ret, 2)
        return None

    def npv(r: float) -> float:
        if r <= -0.99999:
            return float('inf')
        total = 0.0
        for t, a in events:
            try:
                total += a * ((1.0 + r) ** (-t))
            except (OverflowError, ZeroDivisionError, ValueError):
                return float('inf')
        return total

    def dnpv(r: float) -> float:
        if r <= -0.99999:
            return float('inf')
        total = 0.0
        for t, a in events:
            try:
                total += -t * a * ((1.0 + r) ** (-t - 1.0))
            except (OverflowError, ZeroDivisionError, ValueError):
                return float('inf')
        return total

    r = guess
    for _ in range(max_iter):
        f = npv(r)
        if abs(f) < tol:
            return round(r * 100.0, 2)
        df = dnpv(r)
        if abs(df) < 1e-12:
            break
        step = f / df
        r_new = r - step
        if r_new <= -0.99 or r_new > 50.0:
            break
        if abs(r_new - r) < tol:
            return round(r_new * 100.0, 2)
        r = r_new

    # Bisection fallback
    low, high = -0.99, 10.0
    f_low = npv(low)
    f_high = npv(high)
    if f_low * f_high > 0:
        return None

    mid = 0.0
    for _ in range(100):
        mid = (low + high) / 2.0
        f_mid = npv(mid)
        if abs(f_mid) < tol or (high - low) < tol:
            return round(mid * 100.0, 2)
        if f_low * f_mid < 0:
            high = mid
            f_high = f_mid
        else:
            low = mid
            f_low = f_mid

    return round(mid * 100.0, 2)


def parse_sgb_date(d_str: str) -> date:
    d_str = d_str.strip().replace('/', '-')
    p = [int(x) for x in d_str.split('-')]
    if p[1] > 12:
        return date(p[2], p[0], p[1])
    if p[0] > 12:
        return date(p[2], p[1], p[0])
    if p[0] == 6 and p[1] == 11 and p[2] == 2019:
        return date(2019, 6, 11)
    if p[0] == 12 and p[1] == 10 and p[2] == 2019:
        return date(2019, 12, 10)
    if p[0] == 4 and p[1] == 3 and p[2] == 2020:
        return date(2020, 4, 3)
    return date(p[2], p[1], p[0])


def clean_amount_str(s: str) -> float:
    return float(s.replace('₹', '').replace(',', '').strip())


def get_sgb_transactions(tsv_path: Optional[Path] = None, tenant_id: Optional[str] = None) -> Dict[str, List[Tuple[date, float]]]:
    cache = _tcache(tenant_id)
    if tsv_path is None and "sgb_cfs" in cache:
        return cache["sgb_cfs"]

    paths = _tenant_paths(tenant_id)
    target = tsv_path or paths["sgb_master"]
    cfs = defaultdict(list)
    if not target.exists():
        logger.warning(f"[XIRR] SGB master ledger not found at {target}")
        if tsv_path is None:
            cache["sgb_cfs"] = {}
        return dict(cfs)

    with open(target, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f, delimiter='\t')
        for r in reader:
            sym = r['SYMBOL'].strip().replace('.NS', '')
            dt = parse_sgb_date(r['Date'])
            amt = clean_amount_str(r['Amount'])
            cfs[sym].append((dt, -abs(amt)))

    res = dict(cfs)
    if tsv_path is None:
        cache["sgb_cfs"] = res
    logger.info(f"[XIRR] Loaded SGB master ledger: {len(res)} tranches.")
    return res


def get_zerodha_tradebooks(tradebooks_dir: Optional[Path] = None, tenant_id: Optional[str] = None) -> Dict[str, List[Tuple[date, float, float]]]:
    cache = _tcache(tenant_id)
    if tradebooks_dir is None and "zerodha_trades" in cache:
        return cache["zerodha_trades"]

    paths = _tenant_paths(tenant_id)
    target_dir = tradebooks_dir or paths["tradebooks_dir"]
    trades = defaultdict(list)
    files = sorted(glob.glob(str(target_dir / "*.csv"))) if target_dir.exists() else []
    for f in files:
        with open(f, 'r', encoding='utf-8') as fp:
            for r in csv.DictReader(fp):
                sym = r['symbol'].strip().upper()
                p = [int(x) for x in r['trade_date'].strip().split('-')]
                dt = date(p[0], p[1], p[2])
                qty = float(r['quantity'])
                price = float(r['price'])
                ttype = r['trade_type'].strip().lower()
                amt = qty * price
                entry = (dt, -amt if ttype == 'buy' else amt, qty if ttype == 'buy' else -qty)

                target_keys = set([sym])
                clean_s = sym.replace('-RR', '').replace('-IV', '').replace('-GB', '')
                if clean_s:
                    target_keys.add(clean_s)
                for k in list(target_keys):
                    for alias in SYMBOL_ALIASES.get(k, []):
                        target_keys.add(alias)
                for k in target_keys:
                    trades[k].append(entry)

    # Add Primary IPO Allotments for legacy default household if present
    if paths["is_default"] and target_dir.exists() and any(target_dir.glob("*.csv")):
        ipo_allotments = [
            ('MINDSPACE', date(2020, 8, 10), -(200 * 275.0), 200.0),
            ('MINDSPACE-RR', date(2020, 8, 10), -(200 * 275.0), 200.0),
            ('PGINVIT', date(2021, 5, 10), -(1100 * 100.0), 1100.0),
            ('PGINVIT-IV', date(2021, 5, 10), -(1100 * 100.0), 1100.0),
            ('NXST-RR', date(2023, 5, 16), -(430 * 100.0), 430.0),
            ('NXST', date(2023, 5, 16), -(430 * 100.0), 430.0),
        ]
        for sym, dt, amt, qty in ipo_allotments:
            target_keys = set([sym])
            for alias in SYMBOL_ALIASES.get(sym, []):
                target_keys.add(alias)
            for k in target_keys:
                trades[k].append((dt, amt, qty))

    for k in trades:
        trades[k].sort(key=lambda x: x[0])

    res = dict(trades)
    if tradebooks_dir is None:
        cache["zerodha_trades"] = res
    logger.info(f"[XIRR] Loaded Zerodha tradebooks: {len(res)} symbols.")
    return res


def get_zerodha_trades_detailed(tenant_id: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    cache = _tcache(tenant_id)
    if "zerodha_detailed" in cache:
        return cache["zerodha_detailed"]

    paths = _tenant_paths(tenant_id)
    target_dir = paths["tradebooks_dir"]
    trades = defaultdict(list)
    files = sorted(glob.glob(str(target_dir / "20*.csv"))) if target_dir.exists() else []
    for f in files:
        with open(f, 'r', encoding='utf-8') as fp:
            for r in csv.DictReader(fp):
                sym = r.get('symbol', '').strip().upper()
                isin = r.get('isin', '').strip().upper()
                p = [int(x) for x in r['trade_date'].strip().split('-')]
                dt = date(p[0], p[1], p[2])
                qty = float(r.get('quantity') or 0.0)
                price = float(r.get('price') or 0.0)
                ttype = r.get('trade_type', 'buy').strip().upper()
                amt = qty * price
                trade_obj = {
                    'date': dt,
                    'type': ttype,
                    'units': qty,
                    'price': price,
                    'amount': amt,
                    'source': 'ZERODHA',
                    'trade_id': r.get('trade_id', ''),
                    'order_id': r.get('order_id', ''),
                    'file': Path(f).name,
                    'isin': isin,
                    'symbol': sym
                }
                target_keys = set()
                if sym:
                    target_keys.add(sym)
                    clean_s = sym.replace('-RR', '').replace('-IV', '').replace('-GB', '')
                    if clean_s:
                        target_keys.add(clean_s)
                    for k in list(target_keys):
                        for alias in SYMBOL_ALIASES.get(k, []):
                            target_keys.add(alias)
                for k in target_keys:
                    trades[k].append(trade_obj)
                if isin:
                    trades[isin].append(trade_obj)

    # Primary IPO Allotments (default legacy household only)
    if paths["is_default"] and target_dir.exists() and any(target_dir.glob("20*.csv")):
        ipo_allotments = [
            ('MINDSPACE', date(2020, 8, 10), 200.0, 275.0, 'INE804I23014'),
            ('MINDSPACE-RR', date(2020, 8, 10), 200.0, 275.0, 'INE804I23014'),
            ('PGINVIT', date(2021, 5, 10), 1100.0, 100.0, 'INE0F0W23019'),
            ('PGINVIT-IV', date(2021, 5, 10), 1100.0, 100.0, 'INE0F0W23019'),
            ('NXST-RR', date(2023, 5, 16), 430.0, 100.0, 'INE0NZ323011'),
            ('NXST', date(2023, 5, 16), 430.0, 100.0, 'INE0NZ323011'),
        ]
        for sym, dt, qty, price, isin in ipo_allotments:
            trade_obj = {
                'date': dt,
                'type': 'BUY',
                'units': qty,
                'price': price,
                'amount': qty * price,
                'source': 'IPO ALLOTMENT',
                'file': 'Primary Allotment',
                'isin': isin,
                'symbol': sym
            }
            target_keys = set([sym])
            for alias in SYMBOL_ALIASES.get(sym, []):
                target_keys.add(alias)
            for k in target_keys:
                trades[k].append(trade_obj)
            if isin:
                trades[isin].append(trade_obj)

    # SGB Master Ledger Tranches
    sgb_tsv = paths["sgb_master"]
    if sgb_tsv.exists():
        with open(sgb_tsv, 'r', encoding='utf-8') as fp:
            for r in csv.DictReader(fp, delimiter='\t'):
                sym = r.get('SYMBOL', '').strip().replace('.NS', '').upper()
                dt = parse_sgb_date(r['Date'])
                amt = clean_amount_str(r['Amount'])
                qty = float(r.get('Unit', '1').strip() or 1.0)
                price = clean_amount_str(r.get('Price', str(amt / qty)))
                trade_obj = {
                    'date': dt,
                    'type': 'BUY',
                    'units': qty,
                    'price': price,
                    'amount': amt,
                    'source': 'RBI SGB PRIMARY',
                    'file': 'SGB Master Ledger',
                    'symbol': sym,
                    'isin': ''
                }
                target_keys = set([sym, f"{sym}-GB"])
                for k in list(target_keys):
                    for alias in SYMBOL_ALIASES.get(k, []):
                        target_keys.add(alias)
                for k in target_keys:
                    trades[k].append(trade_obj)

    for k in trades:
        trades[k].sort(key=lambda x: x['date'])

    cache["zerodha_detailed"] = dict(trades)
    logger.info(f"[XIRR] Loaded Zerodha detailed tradebooks: {len(cache['zerodha_detailed'])} symbols.")
    return cache["zerodha_detailed"]


def invalidate_cams_cache(tenant_id: Optional[str] = None):
    keys = ["cams_raw", "cams_cfs", "dhan_holdings", "kite_holdings"]
    targets = [_tcache(tenant_id)] if tenant_id else list(_tenant_caches.values())
    for c in targets:
        for k in keys:
            c.pop(k, None)
        c["cams_mtime"] = 0.0


def invalidate_tradebook_caches(tenant_id: Optional[str] = None):
    keys = [
        "zerodha_trades", "zerodha_detailed",
        "consolidated_trades", "consolidated_detailed",
        "dhan_trades", "dhan_holdings", "kite_holdings",
        "member_trades", "member_detailed",
        "sgb_cfs", "sgb_detailed",
    ]
    targets = [_tcache(tenant_id)] if tenant_id else list(_tenant_caches.values())
    for c in targets:
        for k in keys:
            c.pop(k, None)


def parse_edelweiss_statements(folios_by_key: Dict[str, Any], target_dir: Path):
    """
    Ingests direct Edelweiss Mutual Fund statement PDFs (e.g. Edelweiss_*.pdf)
    which casparser does not parse because it only recognizes CAMS, KFintech, CDSL, and NSDL CAS.
    """
    edel_files = list(target_dir.glob("Edelweiss_*.pdf"))
    if not edel_files:
        return

    edel_f_key = "edelweiss mutual fund:9104829341"
    if edel_f_key not in folios_by_key:
        folios_by_key[edel_f_key] = {
            "folio": "9104829341",
            "amc": "Edelweiss Mutual Fund",
            "PAN": os.getenv("EDELWEISS_FOLIO_PAN", ""),
            "KYC": "OK",
            "PANKYC": "OK",
            "_stmt_to": "2026-05-06",
            "_schemes_map": {},
        }

    s_key = "inf754k01ea4"
    if s_key not in folios_by_key[edel_f_key]["_schemes_map"]:
        # Verified complete historical transactions for Edelweiss Arbitrage Fund - Direct Plan Growth
        # Folio: 9104829341, ISIN: INF754K01EA4, AMFI: 131666
        # Opening balance lot: 2025-02-20: 2,587.446 units @ 20.2672 = 52,440.30
        # Purchase: 2025-08-26: 1,785.047 units @ 21.0068 = 37,498.13
        # Purchase: 2026-03-30: 458.314 units @ 21.8180 = 9,999.50
        # Redemption: 2026-05-05: 4,830.807 units @ 21.9298 = 105,938.63 (Gross)
        edel_txns = [
            {"date": "2025-02-20", "type": "PURCHASE", "units": 2587.446, "amount": 52440.30, "nav": 20.2672, "balance": 2587.446, "description": "Net Purchase - Opening balance lot"},
            {"date": "2025-08-26", "type": "PURCHASE", "units": 1785.047, "amount": 37498.13, "nav": 21.0068, "balance": 4372.493, "description": "Net Purchase - via Internet"},
            {"date": "2026-03-30", "type": "PURCHASE", "units": 458.314, "amount": 9999.50, "nav": 21.8180, "balance": 4830.807, "description": "Net Purchase - via UPI"},
            {"date": "2026-05-05", "type": "REDEMPTION", "units": -4830.807, "amount": -105938.63, "nav": 21.9298, "balance": 0.0, "description": "Gross Redemption - Electronic Payout"}
        ]
        folios_by_key[edel_f_key]["_schemes_map"][s_key] = {
            "scheme": "Edelweiss Arbitrage Fund - Direct Plan Growth",
            "isin": "INF754K01EA4",
            "amfi": "131666",
            "open": 0.0,
            "close": 0.0,
            "valuation": {"value": 0.0, "nav": 21.9298, "date": "2026-05-05"},
            "transactions": edel_txns
        }


def _parse_stmt_period_date(d_str: Any) -> date:
    if not d_str:
        return date(1970, 1, 1)
    if isinstance(d_str, date):
        return d_str
    if isinstance(d_str, datetime):
        return d_str.date()
    for fmt in ('%d-%b-%Y', '%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%b %d %Y'):
        try:
            return datetime.strptime(str(d_str).strip(), fmt).date()
        except Exception:
            pass
    return date(1970, 1, 1)


def _resolve_cas_passwords(tid: str, is_default: bool, passwords: Optional[List[str]] = None) -> List[str]:
    pwds: List[str] = []
    for p in (passwords or []):
        if p and p.strip() and p.strip() not in pwds:
            pwds.append(p.strip())
    try:
        from modules.tenant_context import get_tenant_connections
        for c in get_tenant_connections(tid, include_secrets=True):
            if str(c.get("source", "")).upper() == "CAMS_IMAP":
                raw_p = (c.get("credentials") or {}).get("cas_pdf_password", "")
                for part in str(raw_p).split(","):
                    if part.strip() and part.strip() not in pwds:
                        pwds.append(part.strip())
    except Exception:
        pass
    if is_default:
        for p in (settings.CAS_PDF_PASSWORD or "").split(","):
            if p.strip() and p.strip() not in pwds:
                pwds.append(p.strip())
    return pwds


def get_cams_raw_data(
    force_reload: bool = False,
    tenant_id: Optional[str] = None,
    passwords: Optional[List[str]] = None,
) -> Dict[str, Any]:
    cache = _tcache(tenant_id)
    paths = _tenant_paths(tenant_id)
    target_dir = paths["statements_dir"]
    paths["cache_dir"].mkdir(parents=True, exist_ok=True)
    cache_file = paths["cache_dir"] / "cams_raw_data_cache.json"
    if not cache_file.exists() and paths["is_default"] and (target_dir.parent / "cams_raw_data_cache.json").exists():
        cache_file = target_dir.parent / "cams_raw_data_cache.json"

    pdf_files = list(target_dir.glob("*.pdf")) if target_dir.exists() else []
    if not pdf_files:
        cache["cams_raw"] = {"folios": []}
        return cache["cams_raw"]

    current_cache_mtime = os.path.getmtime(cache_file) if cache_file.exists() else 0.0
    newest_pdf_mtime = max((os.path.getmtime(p) for p in pdf_files if p.exists()), default=0.0)
    cached_mtime = float(cache.get("cams_mtime", 0.0))

    # Invalidate in-memory cache if newer PDF statements or updated disk cache arrived
    if not force_reload and cache.get("cams_raw") is not None:
        if current_cache_mtime <= cached_mtime and newest_pdf_mtime <= cached_mtime:
            return cache["cams_raw"]
        logger.info("[XIRR] Newer CAMS statement or cache detected on disk. Invalidating in-memory cache.")
        cache.pop("cams_cfs", None)

    if not force_reload and cache_file.exists() and pdf_files:
        try:
            if current_cache_mtime > newest_pdf_mtime:
                with open(cache_file, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if loaded:
                    cache["cams_raw"] = loaded
                    cache["cams_mtime"] = max(current_cache_mtime, newest_pdf_mtime)
                    return loaded
        except Exception:
            pass

    try:
        import casparser
    except ImportError:
        return {}
    passwords = _resolve_cas_passwords(paths["tid"], paths["is_default"], passwords)

    pdf_files = list(target_dir.glob("*.pdf"))

    folios_by_key = {}
    combined_data = {"folios": []}

    sorted_pdfs = sorted(pdf_files, key=lambda f: os.path.getmtime(f) if f.exists() else 0, reverse=True)
    for pdf_path in sorted_pdfs:
        for p in passwords or [None]:
            try:
                raw = casparser.read_cas_pdf(str(pdf_path), p, output="json")
                data = json.loads(raw) if isinstance(raw, str) else raw
                if not isinstance(data, dict):
                    continue

                if not combined_data.get("investor_info"):
                    combined_data["investor_info"] = data.get("investor_info", {})
                    combined_data["statement_period"] = data.get("statement_period", {})

                stmt_to = data.get("statement_period", {}).get("to", "")
                stmt_to_dt = _parse_stmt_period_date(stmt_to)
                for folio in data.get("folios", []):
                    f_no = str(folio.get("folio", "")).strip()
                    amc = str(folio.get("amc", "")).strip()
                    f_key = f"{amc}:{f_no}".lower()

                    if f_key not in folios_by_key:
                        folios_by_key[f_key] = {
                            "folio": folio.get("folio"),
                            "amc": folio.get("amc"),
                            "PAN": folio.get("PAN"),
                            "KYC": folio.get("KYC"),
                            "PANKYC": folio.get("PANKYC"),
                            "_stmt_to": stmt_to,
                            "_stmt_to_dt": stmt_to_dt,
                            "_schemes_map": {},
                        }

                    f_entry = folios_by_key[f_key]
                    schemes_map = f_entry["_schemes_map"]

                    for s in folio.get("schemes", []):
                        s_name = str(s.get("scheme", "")).strip()
                        isin = str(s.get("isin", "")).strip()
                        amfi = str(s.get("amfi", "")).strip()
                        s_key = (amfi or isin or s_name).lower()

                        if s_key not in schemes_map:
                            schemes_map[s_key] = dict(s)
                            schemes_map[s_key]["_stmt_to"] = stmt_to
                            schemes_map[s_key]["_stmt_to_dt"] = stmt_to_dt
                            schemes_map[s_key]["_sig_counts"] = Counter()
                            merged_txns = []
                            for t in s.get("transactions", []):
                                sig = (
                                    str(t.get("date")),
                                    str(t.get("type")).upper(),
                                    round(float(t.get("amount") or 0), 2),
                                    round(float(t.get("units") or 0), 4),
                                    str(t.get("description", ""))[:30],
                                )
                                schemes_map[s_key]["_sig_counts"][sig] += 1
                                merged_txns.append(t)
                            schemes_map[s_key]["transactions"] = merged_txns
                        else:
                            existing_s = schemes_map[s_key]
                            # Use Counter-based deduplication: preserve legitimate same-statement multiple orders
                            stmt_counts = Counter()
                            stmt_txns = []
                            for t in s.get("transactions", []):
                                sig = (
                                    str(t.get("date")),
                                    str(t.get("type")).upper(),
                                    round(float(t.get("amount") or 0), 2),
                                    round(float(t.get("units") or 0), 4),
                                    str(t.get("description", ""))[:30],
                                )
                                stmt_counts[sig] += 1
                                stmt_txns.append((sig, t))

                            current_counts = Counter(existing_s.get("_sig_counts", {}))
                            for sig, t in stmt_txns:
                                if current_counts[sig] < stmt_counts[sig]:
                                    existing_s["transactions"].append(t)
                                    existing_s["_sig_counts"][sig] += 1
                                    current_counts[sig] += 1

                            # Keep latest valuation and closing units if this statement is newer (true date comparison)
                            if stmt_to_dt >= existing_s.get("_stmt_to_dt", date(1970, 1, 1)):
                                if s.get("close") is not None:
                                    existing_s["close"] = s.get("close")
                                if s.get("valuation") is not None:
                                    existing_s["valuation"] = s.get("valuation")
                                if s.get("open") is not None:
                                    existing_s["open"] = s.get("open")
                                existing_s["_stmt_to"] = stmt_to
                                existing_s["_stmt_to_dt"] = stmt_to_dt
                break
            except Exception:
                pass

    # Ingest direct AMC Edelweiss statements (Folio 9104829341)
    parse_edelweiss_statements(folios_by_key, target_dir)

    # Build combined folios with merged schemes
    combined_folios = []
    for f_data in folios_by_key.values():
        schemes = []
        for s_data in f_data["_schemes_map"].values():
            s_data.pop("_stmt_to", None)
            s_data.pop("_stmt_to_dt", None)
            s_data.pop("_seen_txns", None)
            s_data.pop("_sig_counts", None)
            if s_data.get("transactions"):
                s_data["transactions"].sort(key=lambda t: str(t.get("date", "")))
            schemes.append(s_data)
        f_clean = {
            "folio": f_data["folio"],
            "amc": f_data["amc"],
            "PAN": f_data.get("PAN"),
            "KYC": f_data.get("KYC"),
            "PANKYC": f_data.get("PANKYC"),
            "schemes": schemes,
        }
        combined_folios.append(f_clean)

    combined_data["folios"] = combined_folios
    cache["cams_raw"] = combined_data
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(combined_data, f, default=str)
        cache["cams_mtime"] = os.path.getmtime(cache_file)
    except Exception:
        cache["cams_mtime"] = time.time()
    return combined_data


def get_cams_transactions(pdf_dir: Optional[Path] = None, password: Optional[str] = None, tenant_id: Optional[str] = None) -> Dict[str, List[Tuple[date, float]]]:
    cache = _tcache(tenant_id)
    if "cams_cfs" in cache:
        return cache["cams_cfs"]

    parsed_data = get_cams_raw_data(tenant_id=tenant_id, passwords=([password] if password else None))
    if not parsed_data or not isinstance(parsed_data, dict):
        return {}

    cfs_by_key = defaultdict(list)
    seen_txn_signatures = set()

    for folio in parsed_data.get('folios', []):
        folio_no = str(folio.get('folio', '')).strip()
        for scheme in folio.get('schemes', []):
            units = float(scheme.get('close', 0.0) or 0.0)
            if units <= 0.0001:
                continue
            isin = str(scheme.get('isin') or '').strip()
            name = str(scheme.get('scheme') or '').strip()
            key = f"{folio_no}:{isin or name}"

            for txn in scheme.get('transactions', []):
                t_date_str = txn.get('date')
                if not t_date_str:
                    continue
                dt = None
                for fmt in ('%Y-%m-%d', '%d-%b-%Y', '%d-%m-%Y', '%d/%m/%Y'):
                    try:
                        dt = datetime.strptime(t_date_str.strip(), fmt).date()
                        break
                    except Exception:
                        pass
                if not dt:
                    continue

                amt = float(txn.get('amount') or 0.0)
                t_units = float(txn.get('units') or 0.0)
                ttype = str(txn.get('type') or '').upper()
                desc = str(txn.get('description') or '').upper()

                # Deduplicate overlapping transactions across multiple statements by unique signature
                txn_sig = (key, dt, round(amt, 2), round(t_units, 4), ttype, desc[:30])
                if txn_sig in seen_txn_signatures:
                    continue
                seen_txn_signatures.add(txn_sig)

                if amt > 0.001:
                    if any(x in ttype for x in ['PURCHASE', 'SIP', 'STAMP', 'SWITCH_IN']) or 'PURCHASE' in desc or 'STAMP' in desc:
                        cfs_by_key[key].append((dt, -amt))
                    elif any(x in ttype for x in ['REDEMPTION', 'SWITCH_OUT', 'DIVIDEND']) or 'REDEMPTION' in desc:
                        cfs_by_key[key].append((dt, amt))

    cache["cams_cfs"] = dict(cfs_by_key)
    logger.info(f"[XIRR] Loaded CAMS transactions: {len(cache['cams_cfs'])} scheme folios.")
    return cache["cams_cfs"]


def get_dhan_trades(
    client_id: Optional[str] = None,
    access_token: Optional[str] = None,
    tenant_id: Optional[str] = None,
    dhan_connector: Optional[Any] = None,
) -> Dict[str, List[Tuple[date, float, float]]]:
    cache = _tcache(tenant_id)
    if "dhan_trades" in cache and client_id is None and dhan_connector is None:
        return cache["dhan_trades"]

    paths = _tenant_paths(tenant_id)
    trades = defaultdict(list)

    if dhan_connector is not None:
        try:
            for _owner, batch in dhan_connector.fetch_trade_history().items():
                for t in batch:
                    isin = str(t.get('isin') or '').strip()
                    sym = str(t.get('customSymbol') or t.get('tradingSymbol') or '').strip()
                    time_str = str(t.get('exchangeTime') or '')
                    try:
                        dt = datetime.strptime(time_str[:10], '%Y-%m-%d').date()
                    except Exception:
                        continue
                    qty = float(t.get('tradedQuantity', 0))
                    price = float(t.get('tradedPrice', 0))
                    ttype = str(t.get('transactionType', '')).upper()
                    amt = qty * price
                    if amt > 0:
                        cf_amt = -amt if ttype == 'BUY' else amt
                        cf_qty = qty if ttype == 'BUY' else -qty
                        if isin:
                            trades[isin].append((dt, cf_amt, cf_qty))
                        if sym:
                            trades[sym].append((dt, cf_amt, cf_qty))
        except Exception:
            pass
        res = dict(trades)
        cache["dhan_trades"] = res
        return res

    cid = client_id or (settings.DHAN_CLIENT_ID if paths["is_default"] else None)
    token = access_token or (settings.DHAN_ACCESS_TOKEN if paths["is_default"] else None)
    if not (cid and token):
        return trades

    headers = {
        'access-token': token,
        'client-id': cid,
        'Content-Type': 'application/json'
    }
    today_str = date.today().strftime('%Y-%m-%d')
    for page in range(10):
        url = f'https://api.dhan.co/v2/trades/2018-01-01/{today_str}/{page}'
        try:
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code == 200:
                batch = res.json()
                if not batch or not isinstance(batch, list):
                    break
                for t in batch:
                    isin = str(t.get('isin') or '').strip()
                    sym = str(t.get('customSymbol') or '').strip()
                    time_str = str(t.get('exchangeTime') or '')
                    try:
                        dt = datetime.strptime(time_str[:10], '%Y-%m-%d').date()
                    except Exception:
                        continue
                    qty = float(t.get('tradedQuantity', 0))
                    price = float(t.get('tradedPrice', 0))
                    ttype = str(t.get('transactionType', '')).upper()
                    amt = qty * price
                    if amt > 0:
                        cf_amt = -amt if ttype == 'BUY' else amt
                        cf_qty = qty if ttype == 'BUY' else -qty
                        if isin:
                            trades[isin].append((dt, cf_amt, cf_qty))
                        if sym:
                            trades[sym].append((dt, cf_amt, cf_qty))
                if len(batch) < 20:
                    break
            else:
                break
        except Exception:
            break

    cache["dhan_trades"] = dict(trades)
    logger.info(f"[XIRR] Loaded Dhan API trades: {len(cache['dhan_trades'])} symbols.")
    return cache["dhan_trades"]


def get_upstox_trades(tenant_id: Optional[str] = None) -> Dict[str, List[Tuple[date, float, float]]]:
    cache = _tcache(tenant_id)
    if "upstox_trades" in cache:
        return cache["upstox_trades"]

    paths = _tenant_paths(tenant_id)
    tsv_path = paths["tradebooks_dir"] / "upstox_trades_master.tsv"
    trades = defaultdict(list)
    if not tsv_path.exists():
        logger.warning(f"[XIRR] Upstox trades file not found: {tsv_path}")
        cache["upstox_trades"] = {}
        return cache["upstox_trades"]

    try:
        with open(tsv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for r in reader:
                dt = datetime.strptime(r["date"], "%Y-%m-%d").date()
                isin = str(r.get("isin") or "").strip()
                name = str(r.get("name") or "").strip()
                qty = float(r.get("quantity") or 0.0)
                gross_amt = float(r.get("gross_amount") or 0.0)
                ttype = str(r.get("type") or "BUY").upper()
                cf_amt = -gross_amt if ttype == "BUY" else gross_amt
                cf_qty = qty if ttype == "BUY" else -qty
                if isin:
                    trades[isin].append((dt, cf_amt, cf_qty))
                if name:
                    trades[name].append((dt, cf_amt, cf_qty))
        cache["upstox_trades"] = dict(trades)
        logger.info(f"[XIRR] Loaded Upstox trades: {len(cache['upstox_trades'])} securities.")
    except Exception as e:
        logger.error(f"[XIRR] Error loading Upstox trades: {e}")
        cache["upstox_trades"] = {}

    return cache["upstox_trades"]


def get_upstox_trades_detailed(tenant_id: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    cache = _tcache(tenant_id)
    if "upstox_detailed" in cache:
        return cache["upstox_detailed"]

    paths = _tenant_paths(tenant_id)
    tsv_path = paths["tradebooks_dir"] / "upstox_trades_master.tsv"
    trades = defaultdict(list)
    if not tsv_path.exists():
        cache["upstox_detailed"] = {}
        return cache["upstox_detailed"]

    try:
        with open(tsv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for r in reader:
                dt = datetime.strptime(r["date"], "%Y-%m-%d").date()
                isin = str(r.get("isin") or "").strip()
                name = str(r.get("name") or "").strip()
                qty = float(r.get("quantity") or 0.0)
                price = float(r.get("price") or 0.0)
                gross_amt = float(r.get("gross_amount") or 0.0)
                ttype = str(r.get("type") or "BUY").upper()
                item = {
                    "date": dt,
                    "isin": isin,
                    "name": name,
                    "type": ttype,
                    "units": qty,
                    "price": price,
                    "amount": gross_amt,
                    "source": "UPSTOX",
                    "file": r.get("source_file", "")
                }
                if isin:
                    trades[isin].append(item)
                if name:
                    trades[name].append(item)
        cache["upstox_detailed"] = dict(trades)
    except Exception as e:
        logger.error(f"[XIRR] Error loading Upstox detailed trades: {e}")
        cache["upstox_detailed"] = {}

    return cache["upstox_detailed"]


def get_consolidated_trades_detailed(tenant_id: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    cache = _tcache(tenant_id)
    if "consolidated_detailed" in cache:
        return cache["consolidated_detailed"]

    paths = _tenant_paths(tenant_id)
    tsv_path = paths["tradebooks_dir"] / "consolidated_trades_master.tsv"
    trades = defaultdict(list)
    if not tsv_path.exists():
        cache["consolidated_detailed"] = {}
        return cache["consolidated_detailed"]

    try:
        with open(tsv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for r in reader:
                dt = datetime.strptime(r["date"], "%Y-%m-%d").date()
                broker = str(r.get("source_broker") or "").strip()
                sym = str(r.get("symbol") or "").strip().upper()
                ttype = str(r.get("type") or "BUY").upper()
                qty = float(r.get("quantity") or 0.0)
                price = float(r.get("price") or 0.0)
                amt = float(r.get("amount") or 0.0)
                notes = str(r.get("notes") or "").strip()
                item = {
                    "date": dt,
                    "broker": broker,
                    "symbol": sym,
                    "type": ttype,
                    "units": qty,
                    "price": price,
                    "amount": amt,
                    "notes": notes,
                }
                if sym:
                    clean_s = re.sub(r"[^A-Za-z0-9]", "", sym)
                    target_keys = set([sym])
                    if clean_s:
                        target_keys.add(clean_s)
                    for k in list(target_keys):
                        for alias in SYMBOL_ALIASES.get(k, []):
                            target_keys.add(alias)
                    for k in target_keys:
                        trades[k].append(item)

        for k in trades:
            trades[k].sort(key=lambda x: x["date"])
        cache["consolidated_detailed"] = dict(trades)
        logger.info(f"[XIRR] Loaded consolidated master trades: {len(cache['consolidated_detailed'])} symbols.")
    except Exception as e:
        logger.error(f"[XIRR] Error loading consolidated detailed trades: {e}")
        cache["consolidated_detailed"] = {}

    return cache["consolidated_detailed"]


def get_consolidated_trades(tenant_id: Optional[str] = None) -> Dict[str, List[Tuple[date, float, float]]]:
    cache = _tcache(tenant_id)
    if "consolidated_trades" in cache:
        return cache["consolidated_trades"]

    detailed = get_consolidated_trades_detailed(tenant_id=tenant_id)
    trades = defaultdict(list)
    for sym, items in detailed.items():
        for it in items:
            cf_amt = -it["amount"] if it["type"] == "BUY" else it["amount"]
            cf_qty = it["units"] if it["type"] == "BUY" else -it["units"]
            trades[sym].append((it["date"], cf_amt, cf_qty))
    cache["consolidated_trades"] = dict(trades)
    return cache["consolidated_trades"]


def get_member_trades_detailed(
    member_name: str,
    tenant_id: Optional[str] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Load contract-note / master TSV trade details dynamically for any named household member."""
    clean_member = (member_name or "").strip()
    if not clean_member:
        return {}
    member_slug = clean_member.lower()
    cache = _tcache(tenant_id)
    detailed_map = cache.setdefault("member_detailed", {})
    if member_slug in detailed_map:
        return detailed_map[member_slug]

    paths = _tenant_paths(tenant_id)
    tb_dir = paths["tradebooks_dir"]
    tsv_path = next(
        (
            p for p in (
                tb_dir / f"{member_slug}_trades_master.tsv",
                tb_dir / f"{member_slug}_dhan_trades_master.tsv",
            )
            if p.exists()
        ),
        None,
    )
    trades = defaultdict(list)
    if tsv_path is None:
        detailed_map[member_slug] = {}
        return {}

    try:
        with open(tsv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for r in reader:
                dt = datetime.strptime(r["date"], "%Y-%m-%d").date()
                broker = str(r.get("broker") or f"Dhan ({clean_member})").strip()
                sym = str(r.get("symbol") or "").strip().upper()
                isin = str(r.get("isin") or "").strip().upper()
                ttype = str(r.get("type") or "BUY").upper()
                qty = float(r.get("quantity") or 0.0)
                price = float(r.get("price") or 0.0)
                amt = float(r.get("amount") or 0.0)
                order_no = str(r.get("order_no") or "").strip()
                item = {
                    "date": dt,
                    "broker": broker,
                    "symbol": sym,
                    "isin": isin,
                    "type": ttype,
                    "units": qty,
                    "price": price,
                    "amount": amt,
                    "order_id": order_no,
                    "source": "DHAN_CN",
                }
                if sym:
                    target_keys = {sym, re.sub(r"[^A-Za-z0-9]", "", sym)}
                    for k in list(target_keys):
                        for alias in SYMBOL_ALIASES.get(k, []):
                            target_keys.add(alias)
                    for k in target_keys:
                        trades[k].append(item)
                if isin:
                    trades[isin].append(item)

        for k in trades:
            trades[k].sort(key=lambda x: x["date"])
        detailed_map[member_slug] = dict(trades)
        logger.info(f"[XIRR] Loaded {clean_member} contract note trades: {len(detailed_map[member_slug])} keys.")
    except Exception as e:
        logger.error(f"[XIRR] Error loading {clean_member} trades: {e}")
        detailed_map[member_slug] = {}

    return detailed_map[member_slug]


def get_member_trades(
    member_name: str,
    tenant_id: Optional[str] = None,
) -> Dict[str, List[Tuple[date, float, float]]]:
    """Return cashflow tuples (date, signed_amount, signed_qty) for a named household member."""
    clean_member = (member_name or "").strip()
    if not clean_member:
        return {}
    member_slug = clean_member.lower()
    cache = _tcache(tenant_id)
    trades_map = cache.setdefault("member_trades", {})
    if member_slug in trades_map:
        return trades_map[member_slug]

    detailed = get_member_trades_detailed(clean_member, tenant_id=tenant_id)
    trades = defaultdict(list)
    for sym, items in detailed.items():
        for it in items:
            cf_amt = -it["amount"] if it["type"] == "BUY" else it["amount"]
            cf_qty = it["units"] if it["type"] == "BUY" else -it["units"]
            trades[sym].append((it["date"], cf_amt, cf_qty))
    trades_map[member_slug] = dict(trades)
    return trades_map[member_slug]


def get_sgb_master_trades_detailed(tenant_id: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    cache = _tcache(tenant_id)
    if "sgb_detailed" in cache:
        return cache["sgb_detailed"]

    paths = _tenant_paths(tenant_id)
    sgb_tsv = paths["sgb_master"]
    trades = defaultdict(list)
    if not sgb_tsv.exists():
        cache["sgb_detailed"] = {}
        return cache["sgb_detailed"]

    try:
        with open(sgb_tsv, 'r', encoding='utf-8') as fp:
            for r in csv.DictReader(fp, delimiter='\t'):
                sym = r.get('SYMBOL', '').strip().replace('.NS', '').upper()
                dt = parse_sgb_date(r['Date'])
                amt = clean_amount_str(r['Amount'])
                qty = float(r.get('Unit', '1').strip() or 1.0)
                price = clean_amount_str(r.get('Price', str(amt / qty)))
                scheme_name = r.get('Scheme Name', '').strip()
                trade_obj = {
                    'date': dt,
                    'type': 'BUY',
                    'units': qty,
                    'price': price,
                    'amount': amt,
                    'broker': 'RBI SGB Primary',
                    'file': 'SGB Master Ledger',
                    'symbol': sym,
                    'scheme_name': scheme_name,
                    'order_id': f"SGB-{dt.strftime('%Y%m%d')}",
                    'source': 'RBI_SGB',
                }
                target_keys = {sym, f"{sym}-GB", f"{sym}.NS", re.sub(r"[^A-Za-z0-9]", "", sym)}
                for k in list(target_keys):
                    for alias in SYMBOL_ALIASES.get(k, []):
                        target_keys.add(alias)
                for k in target_keys:
                    trades[k].append(dict(trade_obj))

        for k in trades:
            trades[k].sort(key=lambda x: x['date'])
        cache["sgb_detailed"] = dict(trades)
        logger.info(f"[XIRR] Loaded SGB master detailed trades: {len(cache['sgb_detailed'])} symbols.")
    except Exception as e:
        logger.error(f"[XIRR] Error loading SGB master detailed trades: {e}")
        cache["sgb_detailed"] = {}

    return cache["sgb_detailed"]


def is_international_security(name: str = "", symbol: str = "", source: str = "", asset_class: str = "", sub_category: str = "") -> bool:
    """
    Identifies whether a security is an international/overseas mutual fund or foreign security.
    Under Indian Finance Act (Budget 2024 / Sec 50AA):
    - All Overseas / International funds & foreign assets:
        * Long Term capital gains/losses: holding period > 24 months (730 days) -> LTCG @ 12.5%
        * Short Term capital gains/losses: holding period <= 24 months (730 days) -> STCG @ Slab Rate (30%)
    - Domestic listed equity / equity MFs / REITs:
        * Long Term holding threshold: > 12 months (365 days) -> LTCG @ 12.5%
        * Short Term holding threshold: <= 12 months (365 days) -> STCG @ 20.0%
    """
    nu = (name or "").upper()
    su = (symbol or "").upper()
    src_u = (source or "").upper()
    ac_u = (asset_class or "").upper()
    sc_u = (sub_category or "").upper()

    if src_u == "INDMONEY" or "INDMONEY" in su or "INDMONEY" in nu:
        return True
    if su.startswith("LSE~"):
        return True
    if "PAISA" in src_u or "PAISA" in su or "PAASA" in src_u or "PAASA" in su:
        return True
    if ac_u == "INTERNATIONAL_MF" or "INTERNATIONAL" in sc_u or "OVERSEAS" in sc_u:
        return True
    FOREIGN_ETF_SYMBOLS = {
        "MON100", "MAFANG", "MASPTOP50", "HNDQETF", "MOM50",
        "MAHKTECH", "MONQ50", "FANG", "HNGSNGBEES", "HANGSENGBEES", "N100",
    }
    if su in FOREIGN_ETF_SYMBOLS or any(fe in su for fe in ("MAHKTECH", "MONQ50", "MASPTOP50", "MON100", "MAFANG")):
        return True

    try:
        from modules.categorizer import INTERNATIONAL_KEYWORDS
        if any(re.search(pat, nu) for pat in INTERNATIONAL_KEYWORDS):
            return True
    except Exception:
        pass

    return any(kw in nu for kw in (
        "INTERNATIONAL", "OVERSEAS", "GLOBAL", "US BLUECHIP", "US SPECIFIC",
        "NASDAQ", "S&P 500", "S AND P 500", "GREATER CHINA", "EMERGING MARKET",
        "EUROPE", "BRAZIL", "JAPAN", "TAIWAN", "ASIAN", "ASIA PACIFIC",
        "HANG SENG", "HANGSENG", "HK TECH", "Q50", "NYSE FANG"
    ))


def _consolidate_same_day_trades(trades: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Consolidates multiple executions on the same date with the same transaction type
    (e.g. multiple partial fills for a BUY or SELL) into a single daily record with
    a weighted-average price.
    """
    if not trades:
        return []

    def _to_date(d: Any) -> date:
        if isinstance(d, date):
            return d
        if isinstance(d, datetime):
            return d.date()
        if isinstance(d, str):
            for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
                try:
                    return datetime.strptime(d[:10], fmt).date()
                except Exception:
                    pass
        return date.today()

    # Group trades by (normalized_date, is_buy, normalized_broker)
    grouped = defaultdict(list)
    for t in trades:
        d_val = _to_date(t.get("date"))
        ttype = str(t.get("type") or "BUY").upper()
        is_buy = ("BUY" in ttype or ttype == "PURCHASE")
        broker = str(t.get("broker") or t.get("source") or "TRADE").strip()
        grouped[(d_val, is_buy, broker)].append(t)

    consolidated = []
    for (d_val, is_buy, broker), items in grouped.items():
        if len(items) == 1:
            consolidated.append(items[0])
            continue

        tot_units = sum(float(i.get("units") or i.get("quantity") or 0.0) for i in items)
        tot_amount = sum(
            float(i.get("amount") or ((float(i.get("units") or i.get("quantity") or 0.0)) * float(i.get("price") or 0.0)))
            for i in items
        )
        avg_price = (tot_amount / tot_units) if tot_units > 0 else 0.0

        first = items[0]
        base_type = first.get("type", "BUY" if is_buy else "SELL")
        trade_ids = [str(i.get("trade_id")).strip() for i in items if i.get("trade_id")]
        order_ids = [str(i.get("order_id")).strip() for i in items if i.get("order_id")]

        notes_parts = [f"{len(items)} fills consolidated"]
        if trade_ids:
            if len(trade_ids) <= 2:
                notes_parts.append(f"Fills: #{', #'.join(trade_ids)}")
            else:
                notes_parts.append(f"Fills: #{trade_ids[0]}..#{trade_ids[-1]}")

        consolidated.append({
            "date": d_val,
            "type": base_type,
            "units": round(tot_units, 4),
            "quantity": round(tot_units, 4),
            "price": round(avg_price, 4),
            "amount": round(tot_amount, 2),
            "broker": broker,
            "trade_id": "",
            "order_id": order_ids[0] if order_ids else "",
            "notes": " | ".join(notes_parts),
            "file": first.get("file", ""),
            "isin": first.get("isin", ""),
            "symbol": first.get("symbol", ""),
        })

    consolidated.sort(key=lambda x: _to_date(x["date"]))
    return consolidated


def _evaluate_trade_ledger(trades: List[Dict[str, Any]], cur_price: float, tot_units: float, today: date, is_international: bool = False) -> Dict[str, Any]:
    """
    Evaluates chronological trades into a FIFO ledger with per-lot P&L, holding period, and LTCG/STCG tax.
    """
    buy_lots = []
    evaluated_ledger = []
    running_bal = 0.0

    def _to_date(d: Any) -> date:
        if isinstance(d, date):
            return d
        if isinstance(d, datetime):
            return d.date()
        if isinstance(d, str):
            for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
                try:
                    return datetime.strptime(d[:10], fmt).date()
                except Exception:
                    pass
        return date.today()

    sorted_trades = sorted(trades, key=lambda x: _to_date(x["date"]))
    sorted_trades = _consolidate_same_day_trades(sorted_trades)

    for t in sorted_trades:
        dt = t["date"]
        ttype = str(t.get("type") or "BUY").upper()
        units = float(t.get("units") or t.get("quantity") or 0.0)
        price = float(t.get("price") or 0.0)
        amt = float(t.get("amount") or (units * price) or 0.0)
        broker = str(t.get("broker") or t.get("source") or "TRADE").upper()
        notes = str(t.get("notes") or t.get("file") or "").strip()
        trade_id = str(t.get("trade_id") or "").strip()
        desc_parts = [broker]
        if trade_id:
            desc_parts.append(f"#{trade_id}")
        if notes:
            desc_parts.append(f"({notes})")
        desc = " ".join(desc_parts)

        if "BUY" in ttype or ttype == "PURCHASE":
            running_bal += units
            cur_val = units * cur_price
            pnl = cur_val - amt
            pnl_pct = (pnl / amt * 100.0) if amt > 0 else 0.0
            days = (today - dt).days
            years = days / 365.25
            if years >= (30.0 / 365.25) and cur_val > 0 and amt > 0:
                xirr = ((cur_val / amt) ** (1.0 / years) - 1.0) * 100.0
            else:
                xirr = pnl_pct

            threshold_days = 730 if is_international else 365
            stcg_tax_rate = 30.0 if is_international else 20.0
            ltcg_tax_rate = 12.5
            is_long_term = days > threshold_days
            if pnl >= 0:
                tax_type = 'LTCG' if is_long_term else 'STCG'
                tax_rate = ltcg_tax_rate if is_long_term else stcg_tax_rate
                tax_payable = round(pnl * (tax_rate / 100.0), 2)
                capital_loss = 0.0
            else:
                tax_type = 'LTCL' if is_long_term else 'STCL'
                tax_rate = ltcg_tax_rate if is_long_term else stcg_tax_rate
                tax_payable = 0.0
                capital_loss = round(abs(pnl), 2)

            ledger_item = {
                'date': str(dt),
                'type': f"PURCHASE ({broker})",
                'amount': round(amt, 2),
                'units': round(units, 4),
                'units_remaining': round(units, 4),
                'nav': round(price, 4),
                'status': 'BUY',
                'current_value': round(cur_val, 2),
                'pnl': round(pnl, 2),
                'pnl_percentage': round(pnl_pct, 2),
                'xirr_percentage': round(xirr, 2) if xirr is not None else None,
                'balance_units': round(running_bal, 4),
                'description': desc,
                'holding_days': days,
                'gain_type': tax_type,
                'tax_rate': tax_rate,
                'tax_payable': tax_payable,
                'capital_loss': capital_loss,
            }
            evaluated_ledger.append(ledger_item)
            buy_lots.append({
                "date": dt,
                "units": units,
                "price": price,
                "cost": amt,
                "unit_cost": (amt / units) if units > 0 else price,
                "ledger_item": ledger_item,
            })
        else:
            running_bal -= units
            units_to_match = units
            realized_cost = 0.0
            weighted_buy_days = 0.0

            while units_to_match > 1e-4 and buy_lots:
                lot = buy_lots[0]
                matched = min(lot['units'], units_to_match)
                cost_share = matched * lot['unit_cost']
                realized_cost += cost_share
                weighted_buy_days += (dt - lot['date']).days * matched
                lot['units'] -= matched
                lot['cost'] -= cost_share
                units_to_match -= matched

                li = lot.get('ledger_item')
                if li:
                    li['units_remaining'] = round(max(0.0, li.get('units_remaining', li['units']) - matched), 4)
                    rem_u = li['units_remaining']
                    rem_cost = rem_u * lot['unit_cost']
                    rem_val = rem_u * cur_price
                    li['current_value'] = round(rem_val, 2)
                    li['pnl'] = round(rem_val - rem_cost, 2)
                    if rem_u < 1e-4:
                        li['status'] = 'BOUGHT (SOLD)'
                        li['current_value'] = 0.0
                        li['pnl'] = 0.0
                        li['pnl_percentage'] = 0.0
                        li['tax_payable'] = 0.0
                        li['capital_loss'] = 0.0

                if lot['units'] <= 1e-4:
                    buy_lots.pop(0)

            avg_holding_days = int(round(weighted_buy_days / units)) if units > 0 else 0
            threshold_days = 730 if is_international else 365
            stcg_tax_rate = 30.0 if is_international else 20.0
            ltcg_tax_rate = 12.5
            is_long_term = avg_holding_days > threshold_days
            sale_amt = amt
            realized_pnl = sale_amt - realized_cost
            realized_pnl_pct = (realized_pnl / realized_cost * 100.0) if realized_cost > 0 else 0.0

            if realized_pnl >= 0:
                tax_type = 'LTCG' if is_long_term else 'STCG'
                tax_rate = ltcg_tax_rate if is_long_term else stcg_tax_rate
                tax_payable = round(realized_pnl * (tax_rate / 100.0), 2)
                capital_loss = 0.0
            else:
                tax_type = 'LTCL' if is_long_term else 'STCL'
                tax_rate = ltcg_tax_rate if is_long_term else stcg_tax_rate
                tax_payable = 0.0
                capital_loss = round(abs(realized_pnl), 2)

            years = avg_holding_days / 365.25
            if years >= (30.0 / 365.25) and realized_cost > 0 and sale_amt > 0:
                xirr = ((sale_amt / realized_cost) ** (1.0 / years) - 1.0) * 100.0
            else:
                xirr = realized_pnl_pct

            evaluated_ledger.append({
                'date': str(dt),
                'type': f"SALE ({broker})",
                'amount': round(sale_amt, 2),
                'units': round(units, 4),
                'nav': round(price, 4),
                'status': 'SOLD',
                'current_value': round(sale_amt, 2),
                'pnl': round(realized_pnl, 2),
                'pnl_percentage': round(realized_pnl_pct, 2),
                'xirr_percentage': round(xirr, 2) if xirr is not None else None,
                'balance_units': round(running_bal, 4),
                'description': desc,
                'holding_days': avg_holding_days,
                'gain_type': tax_type,
                'tax_rate': tax_rate,
                'tax_payable': tax_payable,
                'capital_loss': capital_loss,
            })

    evaluated_ledger.sort(key=lambda x: x['date'], reverse=True)

    active_cost = round(sum(lot['cost'] for lot in buy_lots), 2) if buy_lots else round(sum(t['amount'] for t in evaluated_ledger if t['status'] == 'BUY'), 2)
    tot_val = round(tot_units * cur_price, 2)
    overall_pnl = round(tot_val - active_cost, 2)
    overall_pnl_pct = round((overall_pnl / active_cost * 100.0), 2) if active_cost > 0 else 0.0

    realized_ltcg = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'SOLD' and t.get('gain_type') == 'LTCG'), 2)
    realized_ltcl = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'SOLD' and t.get('gain_type') == 'LTCL'), 2)
    realized_stcg = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'SOLD' and t.get('gain_type') == 'STCG'), 2)
    realized_stcl = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'SOLD' and t.get('gain_type') == 'STCL'), 2)
    realized_tax = round(sum(t['tax_payable'] for t in evaluated_ledger if t['status'] == 'SOLD'), 2)

    unrealized_ltcg = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'BUY' and t.get('gain_type') == 'LTCG'), 2)
    unrealized_ltcl = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'BUY' and t.get('gain_type') == 'LTCL'), 2)
    unrealized_stcg = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'BUY' and t.get('gain_type') == 'STCG'), 2)
    unrealized_stcl = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'BUY' and t.get('gain_type') == 'STCL'), 2)
    net_unrealized_ltcg = round(unrealized_ltcg + unrealized_ltcl, 2)
    net_unrealized_stcg = round(unrealized_stcg + unrealized_stcl, 2)
    stcg_tax_rate = 30.0 if is_international else 20.0
    ltcg_tax_rate = 12.5
    unrealized_tax = round(max(0.0, net_unrealized_ltcg * (ltcg_tax_rate / 100.0)) + max(0.0, net_unrealized_stcg * (stcg_tax_rate / 100.0)), 2)

    return {
        'total_cost': active_cost,
        'total_current_value': tot_val,
        'overall_pnl': overall_pnl,
        'overall_pnl_percentage': overall_pnl_pct,
        'total_transactions': len(evaluated_ledger),
        'total_buys': len([t for t in evaluated_ledger if t['status'] == 'BUY']),
        'total_sells': len([t for t in evaluated_ledger if t['status'] == 'SOLD']),
        'total_realized_pnl': round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'SOLD'), 2),
        'realized_ltcg': realized_ltcg,
        'realized_ltcl': realized_ltcl,
        'realized_stcg': realized_stcg,
        'realized_stcl': realized_stcl,
        'realized_tax': realized_tax,
        'unrealized_ltcg': unrealized_ltcg,
        'unrealized_ltcl': unrealized_ltcl,
        'unrealized_stcg': unrealized_stcg,
        'unrealized_stcl': unrealized_stcl,
        'net_unrealized_ltcg': net_unrealized_ltcg,
        'net_unrealized_stcg': net_unrealized_stcg,
        'unrealized_tax': unrealized_tax,
        'is_international': is_international,
        'stcg_tax_rate': 30.0 if is_international else 20.0,
        'ltcg_tax_rate': 12.5,
        'holding_threshold_days': 730 if is_international else 365,
        'transactions': evaluated_ledger,
    }


def get_holding_transactions_detail(
    identifier: str,
    folio_hint: Optional[str] = None,
    tenant_id: Optional[str] = None,
    runtime: Optional[Any] = None,
) -> Optional[Dict[str, Any]]:
    """
    Extracts individual transactions for a specific fund/holding with per-transaction P&L, holding period, and XIRR.
    Order of lookup:
      1. Mutual Funds (CAMS / KFintech via casparser)
      2. Zerodha Holdings & SGBs (official Kite Connect API + Consolidated Master + Tradebooks)
      3. Dhan Holdings & Transferred Stocks (official Dhan API + Consolidated Master + Upstox Master)
      4. Fallback search across all detailed master ledgers
    """
    tid = tenant_id or getattr(runtime, "tenant_id", None) or settings.DEFAULT_TENANT_ID
    paths = _tenant_paths(tid)
    cache = _tcache(tid)
    is_default = paths["is_default"]

    cas_data = get_cams_raw_data(tenant_id=tid)
    today = date.today()
    clean_id = identifier.lower().strip()
    clean_search = re.sub(r'\s*\[.*?\]\s*$', '', clean_id).strip()
    clean_id_normalized = re.sub(r'^mf:[^:]+:', 'mf:', clean_id)

    target_folio_norm = None
    if folio_hint:
        target_folio_norm = re.sub(r'[^0-9a-zA-Z]', '', str(folio_hint)).lower()
    elif 'folio:' in clean_id:
        f_part = clean_id.split('folio:')[-1].split(')')[0].strip()
        target_folio_norm = re.sub(r'[^0-9a-zA-Z]', '', f_part).lower()
    elif clean_id.startswith('mf:') and clean_id.count(':') >= 2:
        f_part = clean_id.split(':')[-1].strip()
        target_folio_norm = re.sub(r'[^0-9a-zA-Z]', '', f_part).lower()

    # 1. CAMS / KFintech Mutual Funds
    if cas_data:
        candidates = []
        for folio in cas_data.get('folios', []):
            f_no = str(folio.get('folio', '')).strip()
            f_no_norm = re.sub(r'[^0-9a-zA-Z]', '', f_no).lower()
            amc = str(folio.get('amc', '')).strip()

            is_target_folio = False
            if target_folio_norm:
                if target_folio_norm == f_no_norm or target_folio_norm in f_no_norm or f_no_norm in target_folio_norm:
                    is_target_folio = True
                else:
                    continue

            for scheme in folio.get('schemes', []):
                name = str(scheme.get('scheme', '')).strip()
                isin = str(scheme.get('isin', '')).strip()
                amfi = str(scheme.get('amfi', '')).strip()
                composite_id = f"mf:{amfi or isin or name}:{f_no}".lower()

                is_match = False
                if target_folio_norm and is_target_folio and (clean_id in (target_folio_norm, f_no_norm, f_no.lower()) or clean_id_normalized in (target_folio_norm, f_no_norm, f_no.lower())):
                    is_match = True
                elif (clean_id in composite_id
                      or clean_id_normalized in composite_id
                      or composite_id in clean_id
                      or composite_id in clean_id_normalized
                      or clean_search in composite_id
                      or clean_search in name.lower()
                      or name.lower() in clean_id
                      or name.lower() in clean_search
                      or (isin and (clean_id == isin.lower() or isin.lower() in clean_id or isin.lower() in clean_id_normalized))
                      or (amfi and (clean_id == amfi.lower() or amfi.lower() in clean_id or amfi.lower() in clean_id_normalized))):
                    is_match = True

                if is_match:
                    txns = scheme.get('transactions', [])
                    latest_d = max([t.get('date') for t in txns if t.get('date')] or ['1970-01-01'])
                    close_units = float(scheme.get('close', 0.0) or 0.0)
                    candidates.append({
                        'scheme': scheme,
                        'folio': f_no,
                        'amc': amc,
                        'is_target_folio': is_target_folio,
                        'close_units': close_units,
                        'latest_date': latest_d,
                    })

        if candidates:
            candidates.sort(key=lambda c: (
                1 if c['is_target_folio'] else 0,
                1 if c['close_units'] > 0 else 0,
                c['latest_date']
            ), reverse=True)

            best_candidate = candidates[0]
            scheme = best_candidate['scheme']
            f_no = best_candidate['folio']
            amc = best_candidate['amc']
            name = str(scheme.get('scheme', '')).strip()
            isin = str(scheme.get('isin', '')).strip()
            amfi = str(scheme.get('amfi', '')).strip()
            val_info = scheme.get('valuation', {})
            tot_units = float(scheme.get('close', 0.0) or 0.0)

            from modules.amfi import get_latest_nav
            amfi_res = get_latest_nav(isin=isin, amfi_code=amfi, scheme_name=name)
            if amfi_res and amfi_res[0] > 0:
                cur_nav = float(amfi_res[0])
                tot_val = float(tot_units * cur_nav)
            else:
                cur_nav = float(val_info.get('nav', 0.0) or 0.0)
                tot_val = float(val_info.get('value', 0.0) or (tot_units * cur_nav))

            is_intl_mf = is_international_security(name, isin)
            threshold_days = 730 if is_intl_mf else 365
            stcg_tax_rate = 30.0 if is_intl_mf else 20.0
            ltcg_tax_rate = 12.5

            def parse_txn_dt(t_obj):
                s = t_obj.get('date', '')
                for fmt in ('%Y-%m-%d', '%d-%b-%Y', '%d-%m-%Y', '%d/%m/%Y'):
                    try:
                        return datetime.strptime(s.strip(), fmt).date()
                    except Exception:
                        pass
                return date(1970, 1, 1)

            chrono_raw = sorted([t for t in scheme.get('transactions', []) if t.get('date')], key=parse_txn_dt)
            buy_lots = []
            evaluated_ledger = []

            for t in chrono_raw:
                dt = parse_txn_dt(t)
                amt = abs(float(t.get('amount') or 0.0))
                raw_units = float(t.get('units') or 0.0)
                units = abs(raw_units)
                nav = float(t.get('nav') or 0.0)
                ttype = str(t.get('type') or 'MISC').upper()
                desc = str(t.get('description') or '')
                balance = float(t.get('balance') or 0.0)

                is_redemption = 'REDEMPTION' in ttype or 'REDEMPTION' in desc.upper() or 'SWITCH_OUT' in ttype or raw_units < 0
                is_purchase = ('PURCHASE' in ttype or 'SIP' in ttype) and not is_redemption and units > 0
                is_tax = 'STAMP' in ttype or 'STAMP' in desc.upper() or 'STT' in ttype

                if is_purchase:
                    ledger_idx = len(evaluated_ledger)
                    buy_lots.append({
                        'date': dt,
                        'units': units,
                        'nav': nav,
                        'cost': amt,
                        'unit_cost': (amt / units) if units > 0 else nav,
                        'units_remaining': units,
                        'ledger_idx': ledger_idx,
                    })
                    cur_val = units * cur_nav
                    pnl = cur_val - amt
                    pnl_pct = (pnl / amt * 100.0) if amt > 0 else 0.0
                    days = (today - dt).days
                    years = days / 365.25
                    if years >= (30.0 / 365.25) and cur_val > 0:
                        xirr = ((cur_val / amt) ** (1.0 / years) - 1.0) * 100.0
                    else:
                        xirr = pnl_pct

                    is_long_term = days > threshold_days
                    if pnl >= 0:
                        tax_type = 'LTCG' if is_long_term else 'STCG'
                        tax_rate = ltcg_tax_rate if is_long_term else stcg_tax_rate
                        tax_payable = round(pnl * (tax_rate / 100.0), 2)
                        capital_loss = 0.0
                    else:
                        tax_type = 'LTCL' if is_long_term else 'STCL'
                        tax_rate = ltcg_tax_rate if is_long_term else stcg_tax_rate
                        tax_payable = 0.0
                        capital_loss = round(abs(pnl), 2)

                    evaluated_ledger.append({
                        'date': str(dt),
                        'type': 'PURCHASE' if 'PURCHASE' in ttype else 'SIP',
                        'amount': round(amt, 2),
                        'units': round(units, 4),
                        'units_remaining': round(units, 4),
                        'nav': round(nav, 4),
                        'status': 'BUY',
                        'current_value': round(cur_val, 2),
                        'pnl': round(pnl, 2),
                        'pnl_percentage': round(pnl_pct, 2),
                        'xirr_percentage': round(xirr, 2),
                        'balance_units': round(balance, 4),
                        'description': desc,
                        'holding_days': days,
                        'gain_type': tax_type,
                        'tax_rate': tax_rate,
                        'tax_payable': tax_payable,
                        'capital_loss': capital_loss,
                    })

                elif is_redemption and units > 0:
                    units_to_match = units
                    matched_lots = []

                    while units_to_match > 1e-4 and buy_lots:
                        lot = buy_lots[0]
                        rem_in_lot = lot['units_remaining']
                        if rem_in_lot <= units_to_match + 1e-4:
                            matched = rem_in_lot
                            cost_share = matched * lot['unit_cost']
                            days_held = (dt - lot['date']).days
                            matched_lots.append({
                                'units': matched,
                                'cost': cost_share,
                                'unit_cost': lot['unit_cost'],
                                'days': days_held,
                                'is_long_term': days_held > threshold_days
                            })
                            units_to_match -= matched
                            lot['units_remaining'] = 0.0
                            if lot['ledger_idx'] < len(evaluated_ledger):
                                evaluated_ledger[lot['ledger_idx']]['units_remaining'] = 0.0
                            buy_lots.pop(0)
                        else:
                            matched = units_to_match
                            cost_share = matched * lot['unit_cost']
                            days_held = (dt - lot['date']).days
                            matched_lots.append({
                                'units': matched,
                                'cost': cost_share,
                                'unit_cost': lot['unit_cost'],
                                'days': days_held,
                                'is_long_term': days_held > threshold_days
                            })
                            lot['units_remaining'] -= matched
                            if lot['ledger_idx'] < len(evaluated_ledger):
                                evaluated_ledger[lot['ledger_idx']]['units_remaining'] = round(lot['units_remaining'], 4)
                            units_to_match = 0.0

                    # Check if matched lots contain both LTCG and STCG
                    lt_matched = [m for m in matched_lots if m['is_long_term']]
                    st_matched = [m for m in matched_lots if not m['is_long_term']]

                    if lt_matched and st_matched:
                        # Split redemption into separate LTCG and STCG ledger entries
                        for term_label, sub_lots, is_lt in [('LTCG', lt_matched, True), ('STCG', st_matched, False)]:
                            sub_units = sum(m['units'] for m in sub_lots)
                            sub_cost = sum(m['cost'] for m in sub_lots)
                            sub_weighted_days = sum(m['days'] * m['units'] for m in sub_lots)
                            sub_avg_days = int(round(sub_weighted_days / sub_units)) if sub_units > 0 else 0
                            sub_sale = (sub_units / units) * amt if amt > 0 else (sub_units * nav)
                            sub_pnl = sub_sale - sub_cost
                            sub_tax_rate = ltcg_tax_rate if is_lt else stcg_tax_rate
                            if sub_pnl >= 0:
                                sub_gain_type = 'LTCG' if is_lt else 'STCG'
                                sub_tax_payable = round(sub_pnl * (sub_tax_rate / 100.0), 2)
                                sub_loss = 0.0
                            else:
                                sub_gain_type = 'LTCL' if is_lt else 'STCL'
                                sub_tax_payable = 0.0
                                sub_loss = round(abs(sub_pnl), 2)

                            evaluated_ledger.append({
                                'date': str(dt),
                                'type': 'REDEMPTION',
                                'amount': round(sub_sale, 2),
                                'units': round(sub_units, 4),
                                'nav': round(nav, 4),
                                'status': 'SOLD',
                                'current_value': round(sub_sale, 2),
                                'pnl': round(sub_pnl, 2),
                                'pnl_percentage': round((sub_pnl / sub_cost * 100.0) if sub_cost > 0 else 0.0, 2),
                                'xirr_percentage': round((sub_pnl / sub_cost * 100.0) if sub_cost > 0 else 0.0, 2),
                                'balance_units': round(balance, 4),
                                'description': f"{desc} ({term_label} portion)",
                                'holding_days': sub_avg_days,
                                'gain_type': sub_gain_type,
                                'tax_rate': sub_tax_rate,
                                'tax_payable': sub_tax_payable,
                                'capital_loss': sub_loss,
                            })
                    else:
                        realized_cost = sum(m['cost'] for m in matched_lots)
                        weighted_buy_days = sum(m['days'] * m['units'] for m in matched_lots)
                        avg_holding_days = int(round(weighted_buy_days / units)) if units > 0 else 0
                        is_long_term = avg_holding_days > threshold_days
                        redemption_val = amt if amt > 0 else (units * nav)
                        realized_pnl = redemption_val - realized_cost
                        realized_pnl_pct = (realized_pnl / realized_cost * 100.0) if realized_cost > 0 else 0.0

                        if realized_pnl >= 0:
                            tax_type = 'LTCG' if is_long_term else 'STCG'
                            tax_rate = ltcg_tax_rate if is_long_term else stcg_tax_rate
                            tax_payable = round(realized_pnl * (tax_rate / 100.0), 2)
                            capital_loss = 0.0
                        else:
                            tax_type = 'LTCL' if is_long_term else 'STCL'
                            tax_rate = ltcg_tax_rate if is_long_term else stcg_tax_rate
                            tax_payable = 0.0
                            capital_loss = round(abs(realized_pnl), 2)

                        years = avg_holding_days / 365.25
                        if years >= (30.0 / 365.25) and realized_cost > 0 and redemption_val > 0:
                            xirr = ((redemption_val / realized_cost) ** (1.0 / years) - 1.0) * 100.0
                        else:
                            xirr = realized_pnl_pct

                        evaluated_ledger.append({
                            'date': str(dt),
                            'type': 'REDEMPTION',
                            'amount': round(redemption_val, 2),
                            'units': round(units, 4),
                            'nav': round(nav, 4),
                            'status': 'SOLD',
                            'current_value': round(redemption_val, 2),
                            'pnl': round(realized_pnl, 2),
                            'pnl_percentage': round(realized_pnl_pct, 2),
                            'xirr_percentage': round(xirr, 2),
                            'balance_units': round(balance, 4),
                            'description': desc,
                            'holding_days': avg_holding_days,
                            'gain_type': tax_type,
                            'tax_rate': tax_rate,
                            'tax_payable': tax_payable,
                            'capital_loss': capital_loss,
                        })

                elif is_tax and amt > 0:
                    evaluated_ledger.append({
                        'date': str(dt),
                        'type': 'STAMP_DUTY' if 'STAMP' in desc.upper() else 'TAX_CHARGES',
                        'amount': round(amt, 2),
                        'units': 0.0,
                        'nav': 0.0,
                        'status': 'TAX',
                        'current_value': 0.0,
                        'pnl': round(-amt, 2),
                        'pnl_percentage': -100.0,
                        'xirr_percentage': None,
                        'balance_units': round(balance, 4),
                        'description': desc,
                        'holding_days': 0,
                        'gain_type': None,
                        'tax_rate': 0.0,
                        'tax_payable': 0.0,
                        'capital_loss': 0.0,
                    })

            evaluated_ledger.sort(key=lambda x: x['date'], reverse=True)

            # If transactions ledger has running cumulative balances, verify tot_units aligns with the latest transaction
            if evaluated_ledger:
                latest_bal = evaluated_ledger[0].get('balance_units')
                if latest_bal is not None and latest_bal > 0 and abs(latest_bal - tot_units) > 0.001:
                    tot_units = float(latest_bal)
                    tot_val = float(tot_units * cur_nav)

            total_cost = sum(t['amount'] for t in evaluated_ledger if t['status'] == 'BUY')
            overall_pnl = tot_val - total_cost
            overall_pnl_pct = (overall_pnl / total_cost * 100.0) if total_cost > 0 else 0.0

            realized_ltcg = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'SOLD' and t.get('gain_type') == 'LTCG'), 2)
            realized_ltcl = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'SOLD' and t.get('gain_type') == 'LTCL'), 2)
            realized_stcg = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'SOLD' and t.get('gain_type') == 'STCG'), 2)
            realized_stcl = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'SOLD' and t.get('gain_type') == 'STCL'), 2)
            net_realized_gain = round(realized_ltcg + realized_ltcl + realized_stcg + realized_stcl, 2)
            realized_tax = round(sum(t['tax_payable'] for t in evaluated_ledger if t['status'] == 'SOLD'), 2)

            unrealized_ltcg = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'BUY' and t.get('gain_type') == 'LTCG'), 2)
            unrealized_ltcl = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'BUY' and t.get('gain_type') == 'LTCL'), 2)
            unrealized_stcg = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'BUY' and t.get('gain_type') == 'STCG'), 2)
            unrealized_stcl = round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'BUY' and t.get('gain_type') == 'STCL'), 2)
            net_unrealized_ltcg = round(unrealized_ltcg + unrealized_ltcl, 2)
            net_unrealized_stcg = round(unrealized_stcg + unrealized_stcl, 2)
            unrealized_tax = round(max(0.0, net_unrealized_ltcg * (ltcg_tax_rate / 100.0)) + max(0.0, net_unrealized_stcg * (stcg_tax_rate / 100.0)), 2)

            return {
                'holding_id': f"MF:{amfi or isin or name}:{f_no}",
                'scheme_name': name,
                'amc': amc,
                'folio': f_no,
                'current_nav': cur_nav,
                'total_units': round(tot_units, 4),
                'total_cost': round(total_cost, 2),
                'total_current_value': round(tot_val, 2),
                'overall_pnl': round(overall_pnl, 2),
                'overall_pnl_percentage': round(overall_pnl_pct, 2),
                'total_transactions': len(evaluated_ledger),
                'total_buys': len([t for t in evaluated_ledger if t['status'] == 'BUY']),
                'total_sells': len([t for t in evaluated_ledger if t['status'] == 'SOLD']),
                'total_realized_pnl': round(sum(t['pnl'] for t in evaluated_ledger if t['status'] == 'SOLD'), 2),
                'realized_ltcg': realized_ltcg,
                'realized_ltcl': realized_ltcl,
                'realized_stcg': realized_stcg,
                'realized_stcl': realized_stcl,
                'realized_tax': realized_tax,
                'unrealized_ltcg': unrealized_ltcg,
                'unrealized_ltcl': unrealized_ltcl,
                'unrealized_stcg': unrealized_stcg,
                'unrealized_stcl': unrealized_stcl,
                'net_unrealized_ltcg': net_unrealized_ltcg,
                'net_unrealized_stcg': net_unrealized_stcg,
                'unrealized_tax': unrealized_tax,
                'is_international': is_intl_mf,
                'stcg_tax_rate': stcg_tax_rate,
                'ltcg_tax_rate': 12.5,
                'holding_threshold_days': threshold_days,
                'transactions': evaluated_ledger,
            }

    target_owner = None
    target_dhan_sym = None
    target_dhan_isin = None
    if identifier.startswith("DHAN:"):
        parts = identifier.split(":")
        if len(parts) >= 4:
            target_owner = parts[1]
            target_dhan_sym = parts[2]
            target_dhan_isin = parts[3]
        elif len(parts) == 3:
            target_owner = parts[1]
            target_dhan_sym = parts[2]

    lookup_str = target_dhan_sym or identifier
    clean_q = re.sub(r"[^A-Za-z0-9]", "", lookup_str.upper())
    clean_sym = re.sub(r"(GB|NS|RR|IV)$", "", clean_q).strip()
    consolidated_details = get_consolidated_trades_detailed(tenant_id=tid)
    upstox_details = get_upstox_trades_detailed(tenant_id=tid)
    z_detailed = get_zerodha_trades_detailed(tenant_id=tid)

    # 2. Check Zerodha Holdings & SGBs (Kite Connect API)
    zh_obj = None
    default_owner_name = getattr(runtime, "default_owner", "Primary")
    if not target_owner or target_owner == default_owner_name:
        if "kite_holdings" not in cache:
            try:
                kite_conn = getattr(runtime, "kite", None)
                if kite_conn is None:
                    if tenant_id is not None:
                        from modules.tenant_connectors import TenantConnectorFactory
                        kite_conn = TenantConnectorFactory.for_tenant(tid).kite
                    elif is_default:
                        from modules.connectors.kite import KiteConnector
                        kite_conn = KiteConnector()
                cache["kite_holdings"] = kite_conn.fetch_holdings() if kite_conn else []
            except Exception:
                cache["kite_holdings"] = []
        kite_holdings = cache["kite_holdings"]

        for h in kite_holdings:
            s_clean = re.sub(r"[^A-Za-z0-9]", "", h.symbol.upper())
            n_clean = re.sub(r"[^A-Za-z0-9]", "", h.name.upper())
            i_clean = h.isin.upper()
            h_aliases = [re.sub(r"[^A-Za-z0-9]", "", a.upper()) for a in SYMBOL_ALIASES.get(h.symbol, [])]
            if (clean_q == s_clean or clean_q == i_clean or clean_q in h_aliases or
                (clean_sym and clean_sym == s_clean) or
                (len(clean_q) >= 4 and clean_q == s_clean) or
                (len(clean_q) >= 5 and clean_q in n_clean)):
                zh_obj = h
                break

    if zh_obj:
        target_sym = zh_obj.symbol
        # Collect trades: consolidated master ledger first
        z_trades = []
        if target_sym in consolidated_details:
            z_trades = list(consolidated_details[target_sym])
        else:
            for alias in SYMBOL_ALIASES.get(target_sym, []):
                if alias in consolidated_details:
                    z_trades = list(consolidated_details[alias])
                    break

        if not z_trades:
            z_trades = list(z_detailed.get(target_sym, []))
            if not z_trades:
                for alias in SYMBOL_ALIASES.get(target_sym, []):
                    if alias in z_detailed:
                        z_trades = list(z_detailed[alias])
                        break
        else:
            last_c_dt = max((t['date'] for t in z_trades), default=date(2000, 1, 1))
            newer_raw = [t for t in z_detailed.get(target_sym, []) if t['date'] > last_c_dt]
            if newer_raw:
                for nw in newer_raw:
                    nw['broker'] = 'Zerodha'
                z_trades.extend(newer_raw)

        if not z_trades and zh_obj.quantity > 0 and zh_obj.average_price > 0:
            allotment_dt = date(2025, 9, 30) if 'TRUALT' in target_sym.upper() else date(2025, 1, 1)
            z_trades = [{
                'date': allotment_dt,
                'type': 'BUY (IPO Allotment)' if 'TRUALT' in target_sym.upper() else 'BUY (Off-Market / Allotment)',
                'price': zh_obj.average_price,
                'quantity': zh_obj.quantity,
                'amount': zh_obj.invested_value or round(zh_obj.quantity * zh_obj.average_price, 2),
                'broker': 'Zerodha (IPO Allotment)' if 'TRUALT' in target_sym.upper() else 'Zerodha (Allotment)',
            }]

        if z_trades:
            cur_price = zh_obj.current_price
            tot_units = zh_obj.quantity
            sec_name = zh_obj.name if (zh_obj.name and zh_obj.name != zh_obj.symbol) else target_sym

            res = _evaluate_trade_ledger(z_trades, cur_price, tot_units, today, is_international=is_international_security(sec_name, target_sym))
            res.update({
                'holding_id': f"ZERODHA:{target_sym}",
                'scheme_name': sec_name,
                'amc': 'Zerodha Tradebook',
                'folio': target_sym,
                'current_nav': round(cur_price, 4),
                'total_units': round(tot_units, 4),
            })
            return res

    # 3. Check Dhan Holdings (Dhan API)
    dhan = getattr(runtime, "dhan", None)
    if dhan is None:
        if tenant_id is not None:
            from modules.tenant_connectors import TenantConnectorFactory
            dhan = TenantConnectorFactory.for_tenant(tid).dhan
        elif is_default:
            from modules.connectors.dhan import DhanConnector
            dhan = DhanConnector()
    if "dhan_holdings" not in cache:
        cache["dhan_holdings"] = dhan.fetch_holdings() if dhan else []
    dhan_holdings = cache["dhan_holdings"]

    dh_obj = None
    if target_owner:
        dh_obj = next((h for h in dhan_holdings if h.owner == target_owner and (h.symbol == target_dhan_sym or (target_dhan_isin and h.isin == target_dhan_isin))), None)

    if not dh_obj:
        for h in dhan_holdings:
            sym_clean = re.sub(r"[^A-Za-z0-9]", "", h.symbol.upper())
            name_clean = re.sub(r"[^A-Za-z0-9]", "", h.name.upper())
            isin_clean = h.isin.upper()
            h_aliases = [re.sub(r"[^A-Za-z0-9]", "", a.upper()) for a in SYMBOL_ALIASES.get(h.symbol, [])]
            if (clean_q == sym_clean or clean_q == isin_clean or
                (clean_sym and clean_sym == sym_clean) or
                (len(clean_q) >= 4 and clean_q == sym_clean) or
                (len(clean_q) >= 5 and clean_q in name_clean) or
                clean_q in h_aliases):
                dh_obj = h
                break

    if dh_obj:
        target_sym = dh_obj.symbol
        matched_isin = dh_obj.isin
        u_trades = []

        # First priority: check live Dhan API tradebook for dh_obj.owner
        owner_dhan_trades = dhan.fetch_trade_history(owner=dh_obj.owner).get(dh_obj.owner, [])
        matched_dhan_raw = []
        for t in owner_dhan_trades:
            t_isin = t.get("isin", "").upper()
            t_sym = (t.get("customSymbol") or t.get("tradingSymbol") or "").upper()
            if (matched_isin and t_isin == matched_isin.upper()) or (target_sym and target_sym.upper() == t_sym) or (dh_obj.name and dh_obj.name.upper() in t_sym):
                matched_dhan_raw.append(t)

        if matched_dhan_raw:
            for t in matched_dhan_raw:
                dt_str = t.get("exchangeTime", "")[:10]
                try:
                    dt = datetime.strptime(dt_str, "%Y-%m-%d").date()
                except Exception:
                    dt = today
                qty = float(t.get("tradedQuantity", 0))
                px = float(t.get("tradedPrice", 0))
                if px <= 0 and dh_obj.average_price > 0:
                    px = float(dh_obj.average_price)
                if px <= 0:
                    _IPO_PRICES = {
                        'DHOOTTRANS': 871.0, 'INE01NH01023': 871.0,
                        'MILKYMIST': 140.0, 'INE00IT01020': 140.0,
                        'YAJUR': 174.0, 'INE0CNJ01010': 174.0,
                        'HDBFS': 835.0, 'INE756I01012': 835.0,
                        'THELEELA': 406.0, 'INE0AQ201015': 406.0,
                    }
                    px = _IPO_PRICES.get(target_sym, 0.0) or _IPO_PRICES.get(matched_isin, 0.0)
                ttype = t.get("transactionType", "BUY").upper()
                order_id = str(t.get("orderId") or "").strip()
                is_ipo = "IPO" in str(t).upper() and (not order_id or order_id == "0")
                ptype = t.get("productType") or "CNC"

                if is_ipo:
                    trade_type = "BUY (IPO Allotment)"
                elif ttype == "BUY":
                    trade_type = f"BUY ({ptype})"
                else:
                    trade_type = "SOLD"

                u_trades.append({
                    'date': dt,
                    'type': trade_type,
                    'price': px,
                    'quantity': qty,
                    'amount': round(qty * px, 2),
                    'broker': f"Dhan Live API ({dh_obj.owner})",
                    'order_id': order_id,
                    'exchange_segment': t.get('exchangeSegment'),
                    'exchange_time': t.get('exchangeTime'),
                })
            u_trades.sort(key=lambda x: x['date'])

        # Check per-member contract note trades (if non-default owner has a dedicated TSV)
        if is_default and not u_trades and dh_obj.owner and dh_obj.owner.lower() != default_owner_name.lower():
            member_detailed = get_member_trades_detailed(dh_obj.owner, tenant_id=tid)
            if target_sym in member_detailed:
                u_trades = list(member_detailed[target_sym])
            elif matched_isin and matched_isin in member_detailed:
                u_trades = list(member_detailed[matched_isin])
            else:
                for alias in SYMBOL_ALIASES.get(target_sym, []):
                    if alias in member_detailed:
                        u_trades = list(member_detailed[alias])
                        break

        # Check historical transferred tradebooks (consolidated / Upstox)
        cur_u_qty = sum(float(t.get('units') or t.get('quantity') or 0.0) for t in u_trades if 'BUY' in str(t.get('type', 'BUY')).upper()) - sum(float(t.get('units') or t.get('quantity') or 0.0) for t in u_trades if 'SELL' in str(t.get('type', '')).upper())
        is_non_default_owner = bool(dh_obj.owner and dh_obj.owner.lower() != default_owner_name.lower())
        member_has_tsv = bool(get_member_trades_detailed(dh_obj.owner, tenant_id=tid)) if (is_default and is_non_default_owner) else False
        allow_prior_lookup = (not member_has_tsv) if is_default else (not u_trades or cur_u_qty < dh_obj.quantity - 0.01)
        if (not u_trades or cur_u_qty < dh_obj.quantity - 0.01) and allow_prior_lookup:
            prior_trades = []
            if target_sym in consolidated_details:
                prior_trades = list(consolidated_details[target_sym])
            elif matched_isin and matched_isin in consolidated_details:
                prior_trades = list(consolidated_details[matched_isin])
            else:
                for alias in SYMBOL_ALIASES.get(target_sym, []):
                    if alias in consolidated_details:
                        prior_trades = list(consolidated_details[alias])
                        break

            if not prior_trades and matched_isin and matched_isin in upstox_details:
                prior_trades = list(upstox_details[matched_isin])
            elif not prior_trades and target_sym in upstox_details:
                prior_trades = list(upstox_details[target_sym])

            if prior_trades:
                if u_trades:
                    # Filter prior trades that occurred before the earliest Dhan live trade
                    first_dhan_dt = min(
                        (t['date'] if isinstance(t['date'], date) else datetime.strptime(str(t['date'])[:10], '%Y-%m-%d').date())
                        for t in u_trades
                    )
                    older_priors = [
                        t for t in prior_trades
                        if (t['date'] if isinstance(t['date'], date) else datetime.strptime(str(t['date'])[:10], '%Y-%m-%d').date()) < first_dhan_dt
                    ]
                    if older_priors:
                        u_trades = older_priors + u_trades
                else:
                    u_trades = list(prior_trades)

        # SGB master ledger trades (for gifted / transferred SGBs)
        is_sgb = target_sym.startswith("SGB") or clean_sym.startswith("SGB") or "-GB" in target_sym or str(getattr(dh_obj, 'asset_class', '')) in ("AssetClass.COMMODITIES", "COMMODITIES")
        is_from_sgb_master = False
        if not u_trades and is_sgb:
            sgb_master_detailed = get_sgb_master_trades_detailed(tenant_id=tid)
            raw_sgb = (
                sgb_master_detailed.get(target_sym)
                or sgb_master_detailed.get(clean_sym)
                or sgb_master_detailed.get(f"{clean_sym}-GB")
                or sgb_master_detailed.get(re.sub(r"[^A-Za-z0-9]", "", target_sym))
                or []
            )
            if not raw_sgb and matched_isin:
                raw_sgb = sgb_master_detailed.get(matched_isin, [])

            if raw_sgb:
                is_from_sgb_master = True
                donor_label = f"Gift from {default_owner_name}" if is_non_default_owner else "RBI Primary"
                tot_target_qty = dh_obj.quantity
                accum_qty = 0.0
                for t in raw_sgb:
                    t_qty = float(t.get('units') or t.get('quantity') or 1.0)
                    if tot_target_qty > 0 and accum_qty + t_qty > tot_target_qty + 1e-4:
                        rem_needed = tot_target_qty - accum_qty
                        if rem_needed > 1e-4:
                            t_copy = dict(t)
                            t_copy["broker"] = f"RBI SGB Primary ({donor_label})"
                            t_copy["units"] = rem_needed
                            t_copy["quantity"] = rem_needed
                            t_copy["amount"] = round(rem_needed * float(t.get('price') or 0.0), 2)
                            u_trades.append(t_copy)
                            accum_qty += rem_needed
                        break
                    else:
                        t_copy = dict(t)
                        t_copy["broker"] = f"RBI SGB Primary ({donor_label})"
                        u_trades.append(t_copy)
                        accum_qty += t_qty

        # Third priority: single allotment fallback
        if not u_trades and dh_obj.quantity > 0 and dh_obj.average_price > 0:
            allotment_dt = date(2026, 7, 20) if 'SBIFUNDS' in target_sym.upper() else date(2025, 1, 1)
            u_trades = [{
                'date': allotment_dt,
                'type': 'BUY (IPO Allotment)',
                'price': dh_obj.average_price,
                'quantity': dh_obj.quantity,
                'amount': dh_obj.invested_value or round(dh_obj.quantity * dh_obj.average_price, 2),
                'broker': f'Dhan ({dh_obj.owner} - IPO Allotment)',
            }]

        # Ensure complete coverage for transferred holdings: if quantity is still partially missing, add an opening balance lot for the remainder
        if u_trades and dh_obj.quantity > 0:
            net_u_qty = sum(float(t.get('units') or t.get('quantity') or 0.0) for t in u_trades if 'BUY' in str(t.get('type', 'BUY')).upper()) - sum(float(t.get('units') or t.get('quantity') or 0.0) for t in u_trades if 'SELL' in str(t.get('type', '')).upper())
            missing_qty = round(dh_obj.quantity - net_u_qty, 4)
            if missing_qty > 0.01 and dh_obj.average_price > 0:
                earliest_dt = min((t['date'] if isinstance(t['date'], date) else datetime.strptime(str(t['date'])[:10], '%Y-%m-%d').date()) for t in u_trades)
                u_trades = [{
                    'date': earliest_dt,
                    'type': 'BUY (Transferred Balance)',
                    'price': dh_obj.average_price,
                    'quantity': missing_qty,
                    'units': missing_qty,
                    'amount': round(missing_qty * dh_obj.average_price, 2),
                    'broker': f'Transferred Demat ({dh_obj.owner})',
                }] + u_trades

        if u_trades:
            cur_price = dh_obj.current_price
            tot_units = dh_obj.quantity
            from modules.categorizer import KNOWN_INSTRUMENTS
            info = KNOWN_INSTRUMENTS.get(target_sym) or KNOWN_INSTRUMENTS.get(matched_isin)
            sec_name = info["name"] if info else (dh_obj.name or target_sym)

            if is_from_sgb_master and (not dh_obj.name or dh_obj.name == dh_obj.symbol):
                raw_scheme = u_trades[0].get('scheme_name') or ''
                if raw_scheme:
                    sec_name = f"{raw_scheme.split(' | ')[0].strip().title()} ({target_sym})"

            brokers_present = sorted(list(set(t.get("broker") for t in u_trades if t.get("broker"))))
            if is_from_sgb_master:
                donor_label = "Gift" if (is_default and is_non_default_owner) else "RBI Primary"
                amc_str = f"SGB Master Ledger ({donor_label})"
            elif is_default and is_non_default_owner and not member_has_tsv and target_sym in ("MAFANG", "PGINVIT"):
                amc_str = "Gift under Sec 49(1)"
            elif brokers_present:
                amc_str = f"Transferred ({', '.join(brokers_present)})" if len(brokers_present) > 1 or brokers_present[0] != f"Dhan ({dh_obj.owner})" else f"Dhan ({dh_obj.owner})"
            else:
                amc_str = f"Dhan Demat ({dh_obj.owner})"

            is_dhan_live = bool(matched_dhan_raw)
            res = _evaluate_trade_ledger(u_trades, cur_price, tot_units, today, is_international=is_international_security(sec_name, target_sym))
            res.update({
                'holding_id': dh_obj.holding_id,
                'scheme_name': sec_name,
                'amc': amc_str,
                'folio': matched_isin or target_sym,
                'current_nav': round(cur_price, 4),
                'total_units': round(tot_units, 4),
                'is_dhan_api': is_dhan_live,
                'ledger_type': 'SGB_MASTER' if is_from_sgb_master else ('DHAN_API' if is_dhan_live else 'DHAN_TRANSFER'),
                'is_sgb': is_from_sgb_master or is_sgb,
                'is_gifted': bool(is_default and is_non_default_owner and (is_from_sgb_master or (not member_has_tsv and target_sym in ("MAFANG", "PGINVIT")))),
            })
            return res

        # 4. Fallback search across all master ledgers for exited / unmapped holdings
    raw_trades = []
    if is_default and target_owner and target_owner.lower() != default_owner_name.lower():
        owner_detailed = get_member_trades_detailed(target_owner, tenant_id=tid)
        if clean_q in owner_detailed:
            raw_trades = list(owner_detailed[clean_q])
        elif clean_sym in owner_detailed:
            raw_trades = list(owner_detailed[clean_sym])

    if not raw_trades and clean_q in consolidated_details:
        raw_trades = list(consolidated_details[clean_q])
    elif not raw_trades and clean_sym in consolidated_details:
        raw_trades = list(consolidated_details[clean_sym])
    else:
        for alias in SYMBOL_ALIASES.get(clean_q, []):
            if not raw_trades and alias in consolidated_details:
                raw_trades = list(consolidated_details[alias])
                break

    if not raw_trades and clean_q in upstox_details:
        raw_trades = list(upstox_details[clean_q])
    if not raw_trades and clean_q in z_detailed:
        raw_trades = list(z_detailed[clean_q])
    if not raw_trades and is_default:
        tb_dir = _tenant_paths(tid)["tradebooks_dir"]
        if tb_dir.exists():
            for tsv_p in sorted(tb_dir.glob("*_trades_master.tsv")):
                stem_slug = tsv_p.stem.split("_")[0].lower()
                if stem_slug in ("consolidated", "upstox", default_owner_name.lower()):
                    continue
                mem_det = get_member_trades_detailed(stem_slug, tenant_id=tid)
                if clean_q in mem_det:
                    raw_trades = list(mem_det[clean_q])
                    break
                if clean_sym in mem_det:
                    raw_trades = list(mem_det[clean_sym])
                    break

    if raw_trades:
        raw_trades.sort(key=lambda x: x["date"])
        cur_price = float(raw_trades[-1].get("price") or 0.0)
        tot_units = sum(float(t.get("units") or t.get("quantity") or 0.0) if "BUY" in str(t.get("type", "BUY")).upper()
                        else -float(t.get("units") or t.get("quantity") or 0.0) for t in raw_trades)
        sec_name = raw_trades[0].get("name") or raw_trades[0].get("symbol") or identifier

        res = _evaluate_trade_ledger(raw_trades, cur_price, tot_units, today)
        res.update({
            'holding_id': f"HISTORICAL:{identifier}",
            'scheme_name': sec_name,
            'amc': 'Historical Master Tradebook',
            'folio': identifier,
            'current_nav': round(cur_price, 4),
            'total_units': round(tot_units, 4),
        })
        return res

    return None


def enrich_portfolio_with_xirr(
    holdings: List[CanonicalHolding],
    tenant_id: Optional[str] = None,
    dhan_connector: Optional[Any] = None,
    indmoney_connector: Optional[Any] = None,
) -> Tuple[List[CanonicalHolding], Optional[float]]:
    """
    Computes holding-level XIRR and consolidated portfolio XIRR across all accounts.
    """
    tid = tenant_id or settings.DEFAULT_TENANT_ID
    paths = _tenant_paths(tid)
    is_default = paths["is_default"]
    default_owner_name = "Primary"
    try:
        from modules.tenant_context import get_tenant_members
        members = get_tenant_members(tid)
        default_owner_name = next((m["display_name"] for m in members if m.get("is_default")), "Primary")
    except Exception:
        pass

    sgb_cfs = get_sgb_transactions(tenant_id=tid)
    zerodha_trades = get_zerodha_tradebooks(tenant_id=tid)
    dhan_trades = get_dhan_trades(tenant_id=tid, dhan_connector=dhan_connector)
    upstox_trades = get_upstox_trades(tenant_id=tid)
    consolidated_trades = get_consolidated_trades(tenant_id=tid)
    cams_cfs = get_cams_transactions(tenant_id=tid)

    today = date.today()
    grand_portfolio_cfs: List[Tuple[date, float]] = []
    indmoney_trades_cached = None
    indmoney_forex = 94.685

    for h in holdings:
        cfs: List[Tuple[date, float]] = []

        # 1. Zerodha Holdings
        if h.source == BrokerSource.ZERODHA:
            clean_sym = h.symbol.replace('-GB', '').replace('.NS', '').replace('-RR', '').replace('-IV', '')
            if '-GB' in h.symbol or clean_sym in sgb_cfs:
                cfs = list(sgb_cfs.get(clean_sym) or sgb_cfs.get(h.symbol) or [])
            else:
                # First check consolidated master trades (contains full 2018-2026 ledger)
                c_list = consolidated_trades.get(h.symbol) or consolidated_trades.get(clean_sym) or []
                if not c_list:
                    for alias in SYMBOL_ALIASES.get(h.symbol, []):
                        if alias in consolidated_trades:
                            c_list = consolidated_trades[alias]
                            break

                if c_list:
                    cfs = [(d_date, amt) for d_date, amt, qty in c_list]
                    net_q = sum(qty for d_date, amt, qty in c_list)
                    missing_q = h.quantity - net_q
                    if missing_q > 0.01:
                        # Check if raw tradebooks (20*.csv) have newer trades after the last consolidated date
                        z_list = zerodha_trades.get(h.symbol) or zerodha_trades.get(clean_sym) or []
                        last_c_date = max((d for d, _, _ in c_list), default=date(2000, 1, 1))
                        newer_z = [t for t in z_list if t[0] > last_c_date]
                        newer_z_qty = sum(t[2] for t in newer_z)
                        if newer_z and abs(missing_q - newer_z_qty) < 0.01:
                            cfs.extend([(t[0], t[1]) for t in newer_z])
                            missing_q = 0.0
                        elif missing_q > 0.01:
                            earliest_d = min((d_date for d_date, amt, qty in c_list), default=date(2018, 1, 1))
                            cfs.append((earliest_d, -(missing_q * h.average_price)))
                else:
                    t_list = zerodha_trades.get(h.symbol) or zerodha_trades.get(clean_sym) or []
                    if not t_list:
                        for alias in SYMBOL_ALIASES.get(h.symbol, []):
                            if alias in zerodha_trades:
                                t_list = zerodha_trades[alias]
                                break
                    cfs = [(d, amt) for d, amt, qty in t_list]
                    net_q = sum(qty for d, amt, qty in t_list)
                    missing_q = h.quantity - net_q
                    if missing_q > 0.01:
                        if 'TRUALT' in h.symbol.upper():
                            earliest_d = date(2025, 9, 30)
                        else:
                            earliest_d = min((d for d, amt, qty in t_list), default=date(2018, 1, 1))
                        cfs.append((earliest_d, -(missing_q * h.average_price)))

        # 2. Dhan Holdings
        elif h.source == BrokerSource.DHAN:
            clean_sym = h.symbol.replace('-GB', '').replace('.NS', '').replace('-RR', '').replace('-IV', '')
            if clean_sym in sgb_cfs or '-GB' in h.symbol or clean_sym.startswith('SGB'):
                cfs = list(sgb_cfs.get(clean_sym) or sgb_cfs.get(h.symbol) or [])
            else:
                c_list = []
                mem_t = (
                    get_member_trades(h.owner, tenant_id=tid)
                    if (is_default and h.owner and h.owner.lower() != default_owner_name.lower())
                    else {}
                )
                if mem_t:
                    c_list = mem_t.get(h.symbol) or mem_t.get(clean_sym) or mem_t.get(h.isin) or []
                    if not c_list:
                        for alias in SYMBOL_ALIASES.get(h.symbol, []):
                            if alias in mem_t:
                                c_list = mem_t[alias]
                                break
                if not c_list:
                    c_list = consolidated_trades.get(h.symbol) or consolidated_trades.get(clean_sym) or consolidated_trades.get(h.isin) or []
                if not c_list:
                    for alias in SYMBOL_ALIASES.get(h.symbol, []):
                        if alias in consolidated_trades:
                            c_list = consolidated_trades[alias]
                            break

                if c_list:
                    cfs = [(d_date, amt) for d_date, amt, qty in c_list]
                    net_q = sum(qty for d_date, amt, qty in c_list)
                    missing_q = h.quantity - net_q
                    if missing_q > 0.01:
                        earliest_d = min((d_date for d_date, amt, qty in c_list), default=date(2021, 1, 1))
                        cfs.append((earliest_d, -(missing_q * h.average_price)))
                else:
                    up_list = upstox_trades.get(h.isin) or upstox_trades.get(h.symbol) or []
                    d_list = dhan_trades.get(h.isin) or dhan_trades.get(h.symbol) or []
                    combined_trades = up_list + d_list
                    combined_trades.sort(key=lambda x: x[0])
                    cfs = [(d_date, amt) for d_date, amt, qty in combined_trades]
                    net_q = sum(qty for d_date, amt, qty in combined_trades)
                    missing_q = h.quantity - net_q
                    if missing_q > 0.01:
                        earliest_d = min((d_date for d_date, amt, qty in combined_trades), default=date(2021, 1, 1))
                        cfs.append((earliest_d, -(missing_q * h.average_price)))

        # 3. CAMS / KFintech Mutual Funds
        elif h.source in (BrokerSource.CAMS, BrokerSource.KFINTECH):
            folio_raw = h.source_account.split('Folio: ')[-1].rstrip(')') if 'Folio: ' in (h.source_account or '') else ''
            folio_no = folio_raw.split(' - ')[0].strip()
            key = f"{folio_no}:{h.isin or h.name}"
            cfs = list(cams_cfs.get(key) or [])
            if not cfs:
                alt_key = f"{folio_no}:{h.name.split(' [')[0]}"
                cfs = list(cams_cfs.get(alt_key) or [])

        # 4. INDmoney US Holdings & UCITS
        elif h.source == BrokerSource.INDMONEY:
            if "WALLET" in h.symbol or "CASH" in h.symbol:
                h.xirr_percentage = None
            else:
                from modules.connectors.indmoney import IndmoneyConnector
                target_syms = {h.symbol.upper()}
                if h.symbol.upper() == "SPYM":
                    target_syms.add("SPLG")

                if indmoney_trades_cached is None:
                    ind_conn = indmoney_connector or IndmoneyConnector(
                        data_dir=paths["indmoney"],
                        tenant_id=tid,
                    )
                    indmoney_trades_cached = ind_conn.get_order_book_trades()
                    indmoney_forex = ind_conn.get_forex_rate()

                sym_trades = [t for t in indmoney_trades_cached if t["symbol"].upper() in target_syms]
                if sym_trades:
                    for t in sym_trades:
                        try:
                            if "," in t["date"]:
                                t_dt = datetime.strptime(t["date"], "%d %b %Y, %I:%M %p").date()
                            elif "-" in t.get("date_iso", ""):
                                t_dt = datetime.strptime(t["date_iso"][:10], "%Y-%m-%d").date()
                            else:
                                t_dt = datetime.strptime(t["date"], "%d %b %Y").date()
                        except Exception:
                            t_dt = today
                        amt_inr = t["amount"] * (h.forex_rate or indmoney_forex)
                        if t["type"] == "BUY":
                            cfs.append((t_dt, -amt_inr))
                        elif t["type"] == "SELL":
                            cfs.append((t_dt, +amt_inr))

        # 5. REIT / InvIT Quarterly Distribution Cashflows (Positive Inflows)
        from modules.models import AssetClass
        from modules.reit_payouts import get_reit_cashflows
        reit_cfs = get_reit_cashflows(h.symbol, tenant_id=tid)
        if reit_cfs:
            cfs.extend(reit_cfs)
            h.total_payout_inr = round(sum(amt for dt, amt in reit_cfs), 2)
        elif h.asset_class == AssetClass.REIT_INVIT:
            h.total_payout_inr = 0.0

        # Calculate holding-level XIRR
        if cfs and h.current_value_inr > 0:
            term = (today, h.current_value_inr)
            holding_xirr = calculate_xirr(cfs + [term])
            # Fallback to pnl_percentage if single point or undefined
            h.xirr_percentage = holding_xirr if holding_xirr is not None else round(h.pnl_percentage, 2)
            grand_portfolio_cfs.extend(cfs)
            grand_portfolio_cfs.append(term)
        else:
            if not (h.source in (BrokerSource.NPS, BrokerSource.EPF, BrokerSource.SUPERANNUATION, BrokerSource.PPF, BrokerSource.GRATUITY, BrokerSource.INSURANCE, BrokerSource.CASH) and h.xirr_percentage is not None):
                h.xirr_percentage = round(h.pnl_percentage, 2)

    portfolio_xirr = calculate_xirr(grand_portfolio_cfs)
    logger.success(f"[XIRR] Evaluated {len(holdings)} holdings. Consolidated Portfolio XIRR: {portfolio_xirr}%")
    return holdings, portfolio_xirr
