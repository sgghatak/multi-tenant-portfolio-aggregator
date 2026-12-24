import os
import csv
import glob
import json
import requests
from pathlib import Path
from datetime import date, datetime
from typing import List, Tuple, Dict, Optional
from collections import defaultdict

# --- XIRR Solver ---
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
    if (p[0] == 6 and p[1] == 11 and p[2] == 2019):
        return date(2019, 6, 11)
    if (p[0] == 12 and p[1] == 10 and p[2] == 2019):
        return date(2019, 12, 10)
    if (p[0] == 4 and p[1] == 3 and p[2] == 2020):
        return date(2020, 4, 3)
    return date(p[2], p[1], p[0])

def clean_amt(s: str) -> float:
    return float(s.replace('₹', '').replace(',', '').strip())

def load_sgb_cashflows(tsv_path: str) -> Dict[str, List[Tuple[date, float]]]:
    cf_by_sym = defaultdict(list)
    if not os.path.exists(tsv_path):
        return cf_by_sym
    with open(tsv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f, delimiter='\t')
        for r in reader:
            sym = r['SYMBOL'].strip().replace('.NS', '')
            dt = parse_sgb_date(r['Date'])
            amt = clean_amt(r['Amount'])
            cf_by_sym[sym].append((dt, -abs(amt)))
    return cf_by_sym

# --- Zerodha Tradebook Parser ---
def load_zerodha_tradebook_cashflows(tradebooks_dir: str) -> Dict[str, List[Tuple[date, float, float]]]: # (date, amount, qty)
    trades_by_sym = defaultdict(list)
    files = sorted(glob.glob(os.path.join(tradebooks_dir, '*.csv')))
    for f in files:
        with open(f, 'r', encoding='utf-8') as fp:
            for r in csv.DictReader(fp):
                sym = r['symbol'].strip()
                d_parts = [int(x) for x in r['trade_date'].strip().split('-')]
                dt = date(d_parts[0], d_parts[1], d_parts[2])
                qty = float(r['quantity'])
                price = float(r['price'])
                ttype = r['trade_type'].strip().lower()
                amt = qty * price
                if ttype == 'buy':
                    trades_by_sym[sym].append((dt, -amt, qty))
                elif ttype == 'sell':
                    trades_by_sym[sym].append((dt, amt, -qty))

    # Add Primary IPO Allotments
    # Mindspace REIT: 200 units @ 275 on 2020-08-10
    trades_by_sym['MINDSPACE'].append((date(2020, 8, 10), -(200 * 275.0), 200.0))
    trades_by_sym['MINDSPACE-RR'].append((date(2020, 8, 10), -(200 * 275.0), 200.0))
    # PowerGrid InvIT: 1100 units @ 100 on 2021-05-10
    trades_by_sym['PGINVIT'].append((date(2021, 5, 10), -(1100 * 100.0), 1100.0))
    trades_by_sym['PGINVIT-IV'].append((date(2021, 5, 10), -(1100 * 100.0), 1100.0))
    # Nexus Select Trust: 430 units @ 100 on 2023-05-16
    trades_by_sym['NXST-RR'].append((date(2023, 5, 16), -(430 * 100.0), 430.0))
    trades_by_sym['NXST'].append((date(2023, 5, 16), -(430 * 100.0), 430.0))

    return trades_by_sym

# --- Main Test Runner ---
if __name__ == '__main__':
    sgb_cfs = load_sgb_cashflows('data/sgb_transactions_master.tsv')
    print('SGB tranches loaded:', len(sgb_cfs))

    zerodha_cfs = load_zerodha_tradebook_cashflows('data/tradebooks')
    print('Zerodha symbols with trades loaded:', len(zerodha_cfs))

    # Test SGB XIRR against current Kite holdings
    from modules.connectors.kite import KiteConnector
    k = KiteConnector()
    kite_holdings = k.fetch_holdings()

    today = date.today()
    sgb_results = []
    total_sgb_cfs = []

    for h in kite_holdings:
        clean_sym = h.symbol.replace('-GB', '').replace('.NS', '')
        if clean_sym in sgb_cfs or h.symbol in sgb_cfs:
            cfs = list(sgb_cfs.get(clean_sym) or sgb_cfs.get(h.symbol))
            # Terminal valuation
            term_cf = (today, h.current_value_inr)
            holding_cfs = cfs + [term_cf]
            xirr = calculate_xirr(holding_cfs)
            sgb_results.append((h.symbol, h.quantity, h.invested_value, h.current_value_inr, xirr))
            total_sgb_cfs.extend(cfs)
            total_sgb_cfs.append(term_cf)

    print('\n--- SGB Individual XIRRs ---')
    for sym, q, inv, cur, x in sorted(sgb_results, key=lambda x: x[0]):
        print(f'{sym:16}: Qty={q:3.0f} | Invested=₹{inv:9,.2f} | Current=₹{cur:9,.2f} | XIRR: {x}%')

    total_sgb_xirr = calculate_xirr(total_sgb_cfs)
    print(f'\n>>> Grand Consolidated SGB Portfolio XIRR: {total_sgb_xirr}%\n')

    # Test Zerodha Equity / ETF / REIT XIRR
    equity_results = []
    total_zerodha_cfs = []
    for h in kite_holdings:
        if '-GB' in h.symbol:
            continue
        clean_sym = h.symbol.replace('-RR', '').replace('-IV', '')
        t_list = zerodha_cfs.get(h.symbol) or zerodha_cfs.get(clean_sym) or []
        if not t_list:
            continue
        cfs = [(d, amt) for d, amt, qty in t_list]
        net_traded_qty = sum(qty for d, amt, qty in t_list)
        missing_qty = h.quantity - net_traded_qty
        if missing_qty > 0.01:
            # Anchor missing units at average price on earliest trade date
            earliest_date = min(d for d, amt, qty in t_list)
            anchor_amt = -(missing_qty * h.average_price)
            cfs.append((earliest_date, anchor_amt))

        holding_cfs = cfs + [(today, h.current_value_inr)]
        xirr = calculate_xirr(holding_cfs)
        equity_results.append((h.symbol, h.quantity, h.invested_value, h.current_value_inr, xirr))
        total_zerodha_cfs.extend(cfs)
        total_zerodha_cfs.append((today, h.current_value_inr))

    print('--- Zerodha Equity/ETF/REIT Individual XIRRs ---')
    for sym, q, inv, cur, x in sorted(equity_results, key=lambda x: x[0]):
        print(f'{sym:16}: Qty={q:6.1f} | Invested=₹{inv:10,.2f} | Current=₹{cur:10,.2f} | XIRR: {x}%')

    total_zerodha_xirr = calculate_xirr(total_zerodha_cfs)
    print(f'\n>>> Grand Consolidated Zerodha Equity/ETF/REIT XIRR: {total_zerodha_xirr}%\n')
