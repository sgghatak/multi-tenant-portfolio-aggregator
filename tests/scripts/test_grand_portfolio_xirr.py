import os
import csv
import glob
import json
import requests
from pathlib import Path
from datetime import date, datetime
from typing import List, Tuple, Dict, Optional
from collections import defaultdict

# --- Numerical Solver ---
def calculate_xirr(cashflows: List[Tuple[date, float]], guess: float = 0.12, max_iter: int = 100, tol: float = 1e-6) -> Optional[float]:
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

# --- SGB Parser ---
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

def clean_amt(s: str) -> float:
    return float(s.replace('₹', '').replace(',', '').strip())

def load_sgb_transactions(tsv_path: str) -> Dict[str, List[Tuple[date, float]]]:
    cfs = defaultdict(list)
    if not os.path.exists(tsv_path):
        return cfs
    with open(tsv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f, delimiter='\t')
        for r in reader:
            sym = r['SYMBOL'].strip().replace('.NS', '')
            dt = parse_sgb_date(r['Date'])
            amt = clean_amt(r['Amount'])
            cfs[sym].append((dt, -abs(amt)))
    return cfs

# --- Zerodha Tradebooks ---
def load_zerodha_tradebooks(tradebooks_dir: str) -> Dict[str, List[Tuple[date, float, float]]]:
    trades = defaultdict(list)
    files = sorted(glob.glob(os.path.join(tradebooks_dir, '*.csv')))
    for f in files:
        with open(f, 'r', encoding='utf-8') as fp:
            for r in csv.DictReader(fp):
                sym = r['symbol'].strip()
                p = [int(x) for x in r['trade_date'].strip().split('-')]
                dt = date(p[0], p[1], p[2])
                qty = float(r['quantity'])
                price = float(r['price'])
                ttype = r['trade_type'].strip().lower()
                amt = qty * price
                if ttype == 'buy':
                    trades[sym].append((dt, -amt, qty))
                elif ttype == 'sell':
                    trades[sym].append((dt, amt, -qty))

    # Add Primary IPO Allotments
    trades['MINDSPACE'].append((date(2020, 8, 10), -(200 * 275.0), 200.0))
    trades['MINDSPACE-RR'].append((date(2020, 8, 10), -(200 * 275.0), 200.0))
    trades['PGINVIT'].append((date(2021, 5, 10), -(1100 * 100.0), 1100.0))
    trades['PGINVIT-IV'].append((date(2021, 5, 10), -(1100 * 100.0), 1100.0))
    trades['NXST-RR'].append((date(2023, 5, 16), -(430 * 100.0), 430.0))
    trades['NXST'].append((date(2023, 5, 16), -(430 * 100.0), 430.0))
    return trades

# --- CAMS MF Transactions ---
def load_cams_scheme_transactions(cas_pdf_path: str, password: str) -> Dict[str, List[Tuple[date, float]]]:
    import casparser
    cfs_by_key = defaultdict(list)
    data = casparser.read_cas_pdf(cas_pdf_path, password, output='json')
    parsed = json.loads(data) if isinstance(data, str) else data
    
    for folio in parsed.get('folios', []):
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
                try:
                    for fmt in ('%Y-%m-%d', '%d-%b-%Y', '%d-%m-%Y', '%d/%m/%Y'):
                        try:
                            dt = datetime.strptime(t_date_str.strip(), fmt).date()
                            break
                        except Exception:
                            pass
                except Exception:
                    continue
                
                amt = float(txn.get('amount') or 0.0)
                ttype = str(txn.get('type') or '').upper()
                desc = str(txn.get('description') or '').upper()
                
                if amt > 0.001:
                    if any(x in ttype for x in ['PURCHASE', 'SIP', 'STAMP', 'SWITCH_IN']) or 'PURCHASE' in desc or 'STAMP' in desc:
                        cfs_by_key[key].append((dt, -amt))
                    elif any(x in ttype for x in ['REDEMPTION', 'SWITCH_OUT', 'DIVIDEND']) or 'REDEMPTION' in desc:
                        cfs_by_key[key].append((dt, amt))
                        
    return cfs_by_key

# --- Dhan Trades ---
def load_dhan_api_trades(client_id: str, access_token: str) -> Dict[str, List[Tuple[date, float, float]]]:
    trades = defaultdict(list)
    headers = {
        'access-token': access_token,
        'client-id': client_id,
        'Content-Type': 'application/json'
    }
    for page in range(10):
        url = f'https://api.dhan.co/v2/trades/2018-01-01/2026-10-19/{page}'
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
    return trades

if __name__ == '__main__':
    from modules.connectors.dhan import DhanConnector
    from modules.connectors.kite import KiteConnector
    from modules.connectors.cams_kfintech import CamsKfintechConnector
    from modules.config import settings

    print("Loading all trade history sources...")
    sgb_cfs = load_sgb_transactions('data/sgb_transactions_master.tsv')
    zerodha_trades = load_zerodha_tradebooks('data/tradebooks')
    dhan_trades = load_dhan_api_trades(settings.DHAN_CLIENT_ID, settings.DHAN_ACCESS_TOKEN)
    cams_pdf = os.getenv("CAMS_CAS_PDF", "data/statements/CAS_sample.pdf")
    cams_pwd = os.getenv("CAMS_CAS_PASSWORD", "")
    cams_cfs = load_cams_scheme_transactions(cams_pdf, cams_pwd)

    print(f"Loaded: SGB tranches={len(sgb_cfs)}, Zerodha symbols={len(zerodha_trades)}, Dhan trade symbols={len(dhan_trades)}, CAMS schemes={len(cams_cfs)}")

    today = date.today()
    grand_portfolio_cfs = []
    holding_xirrs = {}

    # 1. Kite Holdings
    k = KiteConnector()
    kite_holdings = k.fetch_holdings()
    for h in kite_holdings:
        clean_sym = h.symbol.replace('-GB', '').replace('.NS', '').replace('-RR', '').replace('-IV', '')
        cfs = []
        if '-GB' in h.symbol or clean_sym in sgb_cfs:
            cfs = list(sgb_cfs.get(clean_sym) or sgb_cfs.get(h.symbol) or [])
        else:
            t_list = zerodha_trades.get(h.symbol) or zerodha_trades.get(clean_sym) or []
            cfs = [(d, amt) for d, amt, qty in t_list]
            net_q = sum(qty for d, amt, qty in t_list)
            missing_q = h.quantity - net_q
            if missing_q > 0.01:
                earliest_d = min((d for d, amt, qty in t_list), default=date(2018, 1, 1))
                cfs.append((earliest_d, -(missing_q * h.average_price)))

        if cfs:
            term = (today, h.current_value_inr)
            hx = calculate_xirr(cfs + [term])
            holding_xirrs[h.holding_id] = hx
            grand_portfolio_cfs.extend(cfs)
            grand_portfolio_cfs.append(term)

    # 2. Dhan Holdings
    d = DhanConnector()
    dhan_holdings = d.fetch_holdings()
    for h in dhan_holdings:
        cfs = []
        # Transferred from Zerodha: MON100, MAFANG
        if 'MON100' in h.symbol or 'MAFANG' in h.symbol:
            z_sym = 'MON100' if 'MON100' in h.symbol else 'MAFANG'
            z_list = zerodha_trades.get(z_sym, [])
            cfs = [(d_date, amt) for d_date, amt, qty in z_list]
            net_z_q = sum(qty for d_date, amt, qty in z_list)
            # Add Dhan trades if any
            d_list = dhan_trades.get(h.isin) or dhan_trades.get(h.symbol) or []
            for d_date, amt, qty in d_list:
                cfs.append((d_date, amt))
                net_z_q += qty
            missing_q = h.quantity - net_z_q
            if missing_q > 0.01:
                earliest_d = min((d_date for d_date, amt, qty in z_list), default=date(2021, 1, 1))
                cfs.append((earliest_d, -(missing_q * h.average_price)))
        else:
            d_list = dhan_trades.get(h.isin) or dhan_trades.get(h.symbol) or []
            cfs = [(d_date, amt) for d_date, amt, qty in d_list]
            net_d_q = sum(qty for d_date, amt, qty in d_list)
            missing_q = h.quantity - net_d_q
            if missing_q > 0.01:
                earliest_d = min((d_date for d_date, amt, qty in d_list), default=date(2024, 1, 1))
                cfs.append((earliest_d, -(missing_q * h.average_price)))

        if cfs:
            term = (today, h.current_value_inr)
            hx = calculate_xirr(cfs + [term])
            holding_xirrs[h.holding_id] = hx
            grand_portfolio_cfs.extend(cfs)
            grand_portfolio_cfs.append(term)

    # 3. CAMS Mutual Funds
    c = CamsKfintechConnector()
    mf_holdings = c.fetch_holdings()
    for h in mf_holdings:
        folio_no = h.source_account.split('Folio: ')[-1].rstrip(')') if 'Folio: ' in (h.source_account or '') else ''
        key = f"{folio_no}:{h.isin or h.name}"
        cfs = list(cams_cfs.get(key) or [])
        if not cfs:
            # fallback key with scheme name
            alt_key = f"{folio_no}:{h.name.split(' [')[0]}"
            cfs = list(cams_cfs.get(alt_key) or [])

        if cfs:
            term = (today, h.current_value_inr)
            hx = calculate_xirr(cfs + [term])
            holding_xirrs[h.holding_id] = hx
            grand_portfolio_cfs.extend(cfs)
            grand_portfolio_cfs.append(term)

    grand_portfolio_xirr = calculate_xirr(grand_portfolio_cfs)
    print("\n=======================================================")
    print(f" TOTAL EVALUATED HOLDINGS WITH XIRR: {len(holding_xirrs)}")
    print(f" GRAND CONSOLIDATED MULTI-BROKER PORTFOLIO XIRR: {grand_portfolio_xirr}%")
    print("=======================================================\n")
