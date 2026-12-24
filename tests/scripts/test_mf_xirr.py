import os
import json
from pathlib import Path
from datetime import date, datetime
from typing import List, Tuple, Dict, Optional
from collections import defaultdict
from test_xirr import calculate_xirr

def parse_date(d_str: str) -> date:
    for fmt in ('%Y-%m-%d', '%d-%b-%Y', '%d-%m-%Y', '%d/%m/%Y'):
        try:
            return datetime.strptime(d_str.strip(), fmt).date()
        except Exception:
            pass
    raise ValueError(f"Unknown date: {d_str}")

def load_cams_cashflows(cas_pdf_path: str, password: str) -> Dict[str, List[Tuple[date, float]]]:
    import casparser
    cfs_by_isin = defaultdict(list)
    cfs_by_name = defaultdict(list)
    data = casparser.read_cas_pdf(cas_pdf_path, password, output='json')
    parsed = json.loads(data) if isinstance(data, str) else data
    
    for folio in parsed.get('folios', []):
        for scheme in folio.get('schemes', []):
            units = float(scheme.get('close', 0.0) or 0.0)
            if units <= 0.0001:
                continue
            isin = str(scheme.get('isin') or '').strip()
            name = str(scheme.get('scheme') or '').strip()
            
            for txn in scheme.get('transactions', []):
                t_date_str = txn.get('date')
                if not t_date_str:
                    continue
                try:
                    dt = parse_date(t_date_str)
                except Exception:
                    continue
                
                amt = float(txn.get('amount') or 0.0)
                ttype = str(txn.get('type') or '').upper()
                desc = str(txn.get('description') or '').upper()
                
                # If amount > 0:
                if amt > 0.001:
                    if any(x in ttype for x in ['PURCHASE', 'SIP', 'STAMP', 'SWITCH_IN']) or 'PURCHASE' in desc or 'STAMP' in desc:
                        # Outflow
                        cfs_by_isin[isin].append((dt, -amt))
                        cfs_by_name[name].append((dt, -amt))
                    elif any(x in ttype for x in ['REDEMPTION', 'SWITCH_OUT', 'DIVIDEND']) or 'REDEMPTION' in desc:
                        # Inflow
                        cfs_by_isin[isin].append((dt, amt))
                        cfs_by_name[name].append((dt, amt))

    return cfs_by_isin, cfs_by_name

if __name__ == '__main__':
    from modules.connectors.cams_kfintech import CamsKfintechConnector
    c = CamsKfintechConnector()
    holdings = c.fetch_holdings()
    print(f'Fetched {len(holdings)} active mutual fund schemes.')
    
    import os
    cams_pdf = os.getenv("CAMS_CAS_PDF", "data/statements/CAS_sample.pdf")
    cams_pwd = os.getenv("CAMS_CAS_PASSWORD", "")
    by_isin, by_name = load_cams_cashflows(cams_pdf, cams_pwd)
    
    today = date.today()
    mf_results = []
    total_mf_cfs = []
    
    for h in holdings:
        cfs = list(by_isin.get(h.isin) or by_name.get(h.name) or [])
        if not cfs:
            continue
        term_cf = (today, h.current_value_inr)
        h_cfs = cfs + [term_cf]
        xirr = calculate_xirr(h_cfs)
        mf_results.append((h.name[:35], h.quantity, h.invested_value, h.current_value_inr, xirr))
        total_mf_cfs.extend(cfs)
        total_mf_cfs.append(term_cf)
        
    print('\n--- Mutual Funds Individual XIRRs (Top 15) ---')
    for name, q, inv, cur, x in sorted(mf_results, key=lambda x: x[3], reverse=True)[:15]:
        print(f'{name:35}: Invested=₹{inv:9,.2f} | Current=₹{cur:9,.2f} | XIRR: {x}%')
        
    total_mf_xirr = calculate_xirr(total_mf_cfs)
    print(f'\n>>> Grand Consolidated Mutual Funds XIRR: {total_mf_xirr}%\n')
