import os
import glob
import re
import json
from datetime import datetime
from pathlib import Path
import pypdf

# Pre-mapped known scheme codes for npsnav.in
KNOWN_SCHEME_CODES = {
    # HDFC
    ('HDFC', 'E', 'I', False): 'SM008001',
    ('HDFC', 'C', 'I', False): 'SM008002',
    ('HDFC', 'G', 'I', False): 'SM008003',
    ('HDFC', 'A', 'I', False): 'SM008008',
    ('HDFC', 'E', 'II', False): 'SM008004',
    ('HDFC', 'C', 'II', False): 'SM008005',
    ('HDFC', 'G', 'II', False): 'SM008006',
    ('HDFC', 'E', 'II', True): 'SM008021',
    ('HDFC', 'C', 'II', True): 'SM008022',
    ('HDFC', 'G', 'II', True): 'SM008023',
    # UTI
    ('UTI', 'E', 'I', False): 'SM002003',
    ('UTI', 'C', 'I', False): 'SM002004',
    ('UTI', 'G', 'I', False): 'SM002005',
    ('UTI', 'E', 'II', True): 'SM002030',
    ('UTI', 'C', 'II', True): 'SM002031',
    ('UTI', 'G', 'II', True): 'SM002032',
    # TATA
    ('TATA', 'E', 'I', False): 'SM011001',
    ('TATA', 'C', 'I', False): 'SM011002',
    ('TATA', 'G', 'I', False): 'SM011003',
    ('TATA', 'E', 'II', True): 'SM011017',
    ('TATA', 'C', 'II', True): 'SM011018',
    ('TATA', 'G', 'II', True): 'SM011019',
    # SBI
    ('SBI', 'E', 'I', False): 'SM001003',
    ('SBI', 'C', 'I', False): 'SM001004',
    ('SBI', 'G', 'I', False): 'SM001005',
    ('SBI', 'E', 'II', False): 'SM001006',
    ('SBI', 'C', 'II', False): 'SM001007',
    ('SBI', 'G', 'II', False): 'SM001008',
    # ICICI
    ('ICICI', 'E', 'I', False): 'SM007003',
    ('ICICI', 'C', 'I', False): 'SM007004',
    ('ICICI', 'G', 'I', False): 'SM007005',
}

def clean_num(s):
    if not s:
        return 0.0
    s = str(s).replace(',', '').replace('(', '-').replace(')', '').replace('₹', '').strip()
    try:
        return float(s)
    except:
        return 0.0

def xirr(transactions):
    if not transactions or len(transactions) < 2:
        return 0.0
    cfs = [(d, a) for d, a in transactions if a != 0]
    has_pos = any(a > 0 for _, a in cfs)
    has_neg = any(a < 0 for _, a in cfs)
    if not (has_pos and has_neg):
        return 0.0
        
    cfs.sort(key=lambda x: x[0])
    d0 = cfs[0][0]

    def npv(rate):
        if rate <= -0.999:
            return float('inf')
        return sum(a / ((1.0 + rate) ** ((d - d0).days / 365.0)) for d, a in cfs)

    def npv_prime(rate):
        if rate <= -0.999:
            return float('-inf')
        return sum(-((d - d0).days / 365.0) * a / ((1.0 + rate) ** (((d - d0).days / 365.0) + 1.0)) for d, a in cfs)

    rate = 0.11
    for _ in range(100):
        val = npv(rate)
        if abs(val) < 1e-3:
            return round(rate * 100.0, 2)
        deriv = npv_prime(rate)
        if abs(deriv) < 1e-7:
            break
        new_rate = rate - val / deriv
        if abs(new_rate - rate) < 1e-5:
            return round(new_rate * 100.0, 2)
        if new_rate < -0.99:
            new_rate = -0.5
        rate = new_rate
    return round(rate * 100.0, 2)

def get_scheme_code(scheme_name: str, tier: str, asset_class: str) -> str:
    s_upper = scheme_name.upper()
    t_upper = tier.upper().replace('TIER ', '').strip()
    is_direct = 'DIRECT' in s_upper
    
    mgr = 'HDFC'
    for m in ['HDFC', 'UTI', 'TATA', 'SBI', 'ICICI', 'KOTAK', 'AXIS', 'MAX', 'LIC', 'RELIANCE']:
        if m in s_upper:
            mgr = m
            break

    key = (mgr, asset_class.upper(), t_upper, is_direct)
    if key in KNOWN_SCHEME_CODES:
        return KNOWN_SCHEME_CODES[key]
    key_nodir = (mgr, asset_class.upper(), t_upper, not is_direct)
    if key_nodir in KNOWN_SCHEME_CODES:
        return KNOWN_SCHEME_CODES[key_nodir]
    return f"{mgr}-{asset_class}-T{t_upper}"

def identify_scheme(sname, tier):
    s_up = sname.upper()
    ac = 'E'
    for l in ['E', 'C', 'G', 'A']:
        if f'SCHEME {l}' in s_up:
            ac = l
            break
    mgr = 'HDFC'
    for m in ['HDFC', 'UTI', 'TATA', 'SBI', 'ICICI', 'KOTAK', 'AXIS', 'MAX', 'LIC', 'RELIANCE']:
        if m in s_up:
            mgr = m
            break
    is_direct = 'DIRECT' in s_up
    return mgr, ac, tier, is_direct

def extract_statement_date(pdf_path: Path):
    m = re.search(r'to\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})', pdf_path.name)
    if m:
        try:
            dt = datetime.strptime(m.group(1), '%B %d, %Y')
            return dt, dt.strftime('%d-%b-%Y')
        except Exception:
            pass
    try:
        r = pypdf.PdfReader(str(pdf_path))
        txt0 = r.pages[0].extract_text() or ""
        m2 = re.search(r'to\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})', txt0)
        if m2:
            dt = datetime.strptime(m2.group(1), '%B %d, %Y')
            return dt, dt.strftime('%d-%b-%Y')
    except Exception:
        pass
    return datetime(2000, 1, 1), "01-Jan-2000"

def build_nps_dataset():
    nps_dir = Path("data/statements/nps")
    if not nps_dir.exists():
        nps_dir = Path("D:/Downloads/NPS")

    files = sorted(list(nps_dir.glob("*.pdf")))
    print(f"Reading {len(files)} NPS statements from {nps_dir}...")
    
    t1_files = [f for f in files if "Tier 1" in f.name]
    t2_files = [f for f in files if "Tier 2" in f.name]

    t1_sorted = sorted(t1_files, key=lambda f: extract_statement_date(f)[0]) if t1_files else []
    t2_sorted = sorted(t2_files, key=lambda f: extract_statement_date(f)[0]) if t2_files else []

    latest_t1 = t1_sorted[-1] if t1_sorted else None
    latest_t2 = t2_sorted[-1] if t2_sorted else None

    stmt_dt, stmt_date_str = extract_statement_date(latest_t1) if latest_t1 else (datetime.now(), datetime.now().strftime('%d-%b-%Y'))
    print(f"Latest Tier 1 Statement: {latest_t1.name if latest_t1 else 'None'} (Period ending: {stmt_date_str})")

    def parse_summary_page(pdf_path, tier):
        r = pypdf.PdfReader(str(pdf_path))
        txt0 = r.pages[0].extract_text()
        rupees = re.findall(r'₹\s*([\d,]+\.\d{2})', txt0)
        
        val = clean_num(rupees[0]) if len(rupees) > 0 else 0.0
        contrib = clean_num(rupees[1]) if len(rupees) > 1 else 0.0
        wdl = clean_num(rupees[2]) if len(rupees) > 2 else 0.0
        gain = clean_num(rupees[3]) if len(rupees) > 3 else 0.0
        charges = clean_num(rupees[4]) if len(rupees) > 4 else 0.0

        schemes = []
        if 'Investment Details - Scheme Wise Summary' in txt0:
            sec = txt0.split('Investment Details - Scheme Wise Summary')[1]
            sec = sec.split('In case of debit of units')[0]
            lines = [l.strip() for l in sec.split('\n') if l.strip()]
            i = 0
            while i < len(lines):
                if 'SCHEME' in lines[i]:
                    sname = lines[i]
                    if i > 0 and ('NPS TRUST' in lines[i-1] or 'LIMITED' in lines[i-1] or 'PRIVATE' in lines[i-1]):
                        sname = lines[i-1] + ' ' + sname
                    i += 1
                    nums = []
                    while i < len(lines) and re.match(r'^[\(\)\d,\.]+$', lines[i]):
                        nums.append(lines[i])
                        i += 1
                    if len(nums) >= 3:
                        mgr, ac, t_id, is_dir = identify_scheme(sname, tier)
                        code = get_scheme_code(sname, tier, ac)
                        schemes.append({
                            'scheme': sname,
                            'fund_manager': mgr,
                            'tier': tier,
                            'asset_class': ac,
                            'scheme_code': code,
                            'units': clean_num(nums[1]),
                            'statement_nav': clean_num(nums[2]),
                            'statement_value': clean_num(nums[0]),
                        })
                else:
                    i += 1

        return {
            'tier': tier,
            'valuation': val,
            'contribution': contrib,
            'withdrawal': wdl,
            'notional_gain': gain,
            'charges': charges,
            'schemes': schemes
        }

    sum_t1 = parse_summary_page(latest_t1, 'I') if latest_t1 else {'valuation': 0, 'contribution': 0, 'schemes': []}
    sum_t2 = parse_summary_page(latest_t2, 'II') if latest_t2 else {'valuation': 0, 'contribution': 0, 'schemes': []}

    # Parse all transactions across all statements with multi-line description handling and deduplication
    def parse_all_txns(file_list, tier):
        txns = []
        seen = set()
        for f in file_list:
            r = pypdf.PdfReader(str(f))
            txt = '\n'.join([p.extract_text() or '' for p in r.pages])
            if 'Transaction Details' not in txt:
                continue
            sec = txt.split('Transaction Details')[-1]
            lines = [l.strip() for l in sec.split('\n') if l.strip()]
            
            current_scheme = None
            i = 0
            while i < len(lines):
                line = lines[i]
                if ('PENSION FUND' in line or 'SCHEME' in line) and ('TIER I' in line or 'TIER II' in line) and not line.startswith('Date') and not line.startswith('Particulars'):
                    current_scheme = line
                    i += 1
                    continue
                m_dt = re.match(r'^(\d{2}-[A-Za-z]{3}-\d{4})$', line)
                if m_dt and current_scheme:
                    dt = m_dt.group(1)
                    i += 1
                    # Multi-line description parsing
                    desc_parts = []
                    while i < len(lines) and not re.match(r'^[\(\)\d,\.\-]+$', lines[i]) and not re.match(r'^\d{2}-[A-Za-z]{3}-\d{4}$', lines[i]) and 'SCHEME' not in lines[i]:
                        desc_parts.append(lines[i])
                        i += 1
                    desc = ' '.join(desc_parts)

                    nums = []
                    while i < len(lines) and re.match(r'^[\(\)\d,\.\-]+$', lines[i]):
                        nums.append(lines[i])
                        i += 1
                    
                    if 'balance' not in desc.lower():
                        amt = clean_num(nums[0]) if len(nums) > 0 else 0.0
                        nav = clean_num(nums[1]) if len(nums) > 1 else 0.0
                        units = clean_num(nums[2]) if len(nums) > 2 else (amt / nav if nav > 0 else 0.0)
                        
                        mgr, ac, t_id, is_dir = identify_scheme(current_scheme, tier)
                        code = get_scheme_code(current_scheme, tier, ac)

                        dedup_key = (dt, code, round(amt, 2), round(units, 4))
                        if dedup_key not in seen:
                            seen.add(dedup_key)
                            txns.append({
                                'date': dt,
                                'scheme': current_scheme,
                                'fund_manager': mgr,
                                'asset_class': ac,
                                'scheme_code': code,
                                'tier': tier,
                                'desc': desc,
                                'amount': amt,
                                'nav': nav,
                                'units': units,
                                'source_file': f.name
                            })
                else:
                    i += 1
        return txns

    t1_txns = parse_all_txns(t1_files, 'I')
    t2_txns = parse_all_txns(t2_files, 'II')
    print(f"Extracted {len(t1_txns)} unique Tier I transactions and {len(t2_txns)} unique Tier II transactions.")

    # Calculate Tier Overall XIRRs from contributions
    cfs_t1 = [(datetime.strptime(t['date'], '%d-%b-%Y'), -abs(t['amount'])) for t in t1_txns if 'contribution' in t['desc'].lower() and not ('subscriber initiated' in t['desc'].lower() or 'merger' in t['desc'].lower() or 'shift' in t['desc'].lower())]
    cfs_t1.append((stmt_dt, sum_t1['valuation']))
    t1_xirr = xirr(cfs_t1)
    sum_t1['xirr'] = t1_xirr

    cfs_t2 = [(datetime.strptime(t['date'], '%d-%b-%Y'), -abs(t['amount'])) for t in t2_txns if 'contribution' in t['desc'].lower() and not ('subscriber initiated' in t['desc'].lower() or 'merger' in t['desc'].lower() or 'shift' in t['desc'].lower())]
    cfs_t2.append((stmt_dt, sum_t2['valuation']))
    t2_xirr = xirr(cfs_t2)
    sum_t2['xirr'] = t2_xirr

    # Scheme-level cost allocation and XIRR (accounting for switches!)
    for s in sum_t1['schemes']:
        ratio = s['statement_value'] / sum_t1['valuation'] if sum_t1['valuation'] > 0 else 0.333
        s['allocated_cost'] = round(sum_t1['contribution'] * ratio, 2)
        s['tier_xirr'] = t1_xirr
        
        ac = s['asset_class']
        s_cfs = []
        for t in t1_txns:
            if t['asset_class'] == ac:
                dt = datetime.strptime(t['date'], '%d-%b-%Y')
                desc_l = t['desc'].lower()
                amt = t['amount']
                if any(k in desc_l for k in ['dormancy', 'cessation', 'regulatory guidelines']):
                    continue
                if 'to withdrawal on account of subscriber initiated' in desc_l:
                    s_cfs.append((dt, abs(amt)))
                elif 'by contribution on account of subscriber initiated' in desc_l:
                    s_cfs.append((dt, -abs(amt)))
                elif 'contribution' in desc_l:
                    s_cfs.append((dt, -abs(amt)))

        s_cfs.append((stmt_dt, s['statement_value']))
        s_x = xirr(s_cfs)
        s['scheme_xirr'] = s_x if (0 < s_x < 100) else t1_xirr

    for s in sum_t2['schemes']:
        ratio = s['statement_value'] / sum_t2['valuation'] if sum_t2['valuation'] > 0 else 0.333
        s['allocated_cost'] = round(sum_t2['contribution'] * ratio, 2)
        s['tier_xirr'] = t2_xirr
        
        ac = s['asset_class']
        s_cfs = []
        for t in t2_txns:
            if t['asset_class'] == ac:
                dt = datetime.strptime(t['date'], '%d-%b-%Y')
                desc_l = t['desc'].lower()
                amt = t['amount']
                if any(k in desc_l for k in ['dormancy', 'cessation', 'regulatory guidelines']):
                    continue
                if 'to withdrawal on account of subscriber initiated' in desc_l:
                    s_cfs.append((dt, abs(amt)))
                elif 'by contribution on account of subscriber initiated' in desc_l:
                    s_cfs.append((dt, -abs(amt)))
                elif 'tier-2 contribution' in desc_l or 'contribution' in desc_l:
                    s_cfs.append((dt, -abs(amt)))
                elif 'units adjusted due to discontinuation of scheme a' in desc_l:
                    s_cfs.append((dt, -abs(amt) if amt > 0 else abs(amt)))

        s_cfs.append((stmt_dt, s['statement_value']))
        s_x = xirr(s_cfs)
        s['scheme_xirr'] = s_x if (0 < s_x < 100) else t2_xirr

    all_schemes = sum_t1['schemes'] + sum_t2['schemes']
    baseline = {
        "statement_date": stmt_date_str,
        "pran": os.getenv("NPS_PRAN", ""),
        "subscriber_name": os.getenv("NPS_SUBSCRIBER_NAME", "Primary Subscriber"),
        "nps_sp": "PROT",
        "tier_summaries": {
            "I": sum_t1,
            "II": sum_t2
        },
        "schemes": all_schemes,
        "portfolio_summary": {
            "total_value": round(sum_t1['valuation'] + sum_t2['valuation'], 2),
            "total_contribution": round(sum_t1['contribution'] + sum_t2['contribution'], 2),
            "total_notional_gain": round(sum_t1['notional_gain'] + sum_t2['notional_gain'], 2),
            "combined_xirr": xirr(cfs_t1[:-1] + cfs_t2[:-1] + [(stmt_dt, sum_t1['valuation'] + sum_t2['valuation'])]),
            "total_transactions": len(t1_txns) + len(t2_txns)
        },
        "extracted_at": datetime.now().isoformat()
    }

    base_path = Path("data/nps_baseline.json")
    base_path.parent.mkdir(parents=True, exist_ok=True)
    base_path.write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    print(f"Saved {base_path} successfully.")

    # Index transactions by holding_id and scheme_code
    tx_by_key = {}
    active_map = {}
    for s in all_schemes:
        code = s['scheme_code']
        tier = s['tier']
        ac = s['asset_class']
        hid = f"NPS:{code}:T{tier}"
        active_map[(tier, ac)] = (hid, code)

    for t in (t1_txns + t2_txns):
        tier = t['tier']
        ac = t['asset_class']
        target = active_map.get((tier, ac))
        if target:
            hid, code = target
            if hid not in tx_by_key:
                tx_by_key[hid] = []
            tx_by_key[hid].append(t)
            if code not in tx_by_key:
                tx_by_key[code] = []
            tx_by_key[code].append(t)

        raw_code = t.get('scheme_code')
        if raw_code and raw_code not in tx_by_key:
            tx_by_key[raw_code] = []
        if raw_code:
            tx_by_key[raw_code].append(t)

    tx_file = Path("data/nps_transactions.json")
    tx_file.write_text(json.dumps(tx_by_key, indent=2), encoding="utf-8")
    print(f"Saved {tx_file} with {len(tx_by_key)} indexed scheme buckets.")

if __name__ == "__main__":
    build_nps_dataset()
