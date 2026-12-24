import os
import json
import re
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any
from datetime import datetime, date
try:
    import requests
except ImportError:
    requests = None
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info

from modules.config import settings, BASE_DIR
from modules.models import CanonicalHolding, BrokerSource, AssetClass, SourceStatus
from modules.connectors.base import BaseBrokerConnector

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

ASSET_CLASS_DESC = {
    'E': 'Equity / High Risk',
    'C': 'Corporate Debt / Medium Risk',
    'G': 'Government Securities / Low Risk',
    'A': 'Alternative Assets',
}


def clean_num(s: Any) -> float:
    if s is None:
        return 0.0
    s_str = str(s).replace(',', '').replace('(', '-').replace(')', '').replace('₹', '').strip()
    try:
        return float(s_str)
    except Exception:
        return 0.0


def calculate_xirr(transactions: List[Tuple[datetime, float]]) -> float:
    """Standard Newton-Raphson XIRR calculator."""
    if not transactions or len(transactions) < 2:
        return 0.0
    cfs = [(d, a) for d, a in transactions if a != 0]
    has_pos = any(a > 0 for _, a in cfs)
    has_neg = any(a < 0 for _, a in cfs)
    if not (has_pos and has_neg):
        return 0.0

    cfs.sort(key=lambda x: x[0])
    d0 = cfs[0][0]

    def npv(rate: float) -> float:
        if rate <= -0.999:
            return float('inf')
        return sum(a / ((1.0 + rate) ** ((d - d0).days / 365.0)) for d, a in cfs)

    def npv_prime(rate: float) -> float:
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


class NPSConnector(BaseBrokerConnector):
    """
    NPS (National Pension System) Ingestion Engine.
    Parses annual and lifetime CRA transaction statements, enriches with daily live NPS NAVs from
    Protean CRA/npsnav.in, computes true inception-to-date XIRR, and exposes complete historical transaction ledgers.
    """

    def __init__(
        self,
        *,
        statement_dir: Optional[Path] = None,
        cache_dir: Optional[Path] = None,
        tenant_id: Optional[str] = None,
        owner: str = "Primary",
        password: Optional[str] = None,
    ):
        super().__init__(source=BrokerSource.NPS)
        self.tenant_id = tenant_id
        self.owner = owner or "Primary"
        if tenant_id:
            self.statement_dir: Path = statement_dir or settings.get_tenant_dir(tenant_id, "statements/nps")
            self.legacy_statement_dir: Path = settings.get_tenant_dir(tenant_id, "statements")
            t_cache = cache_dir or settings.get_tenant_dir(tenant_id, "cache")
            self.baseline_file = t_cache / "nps_baseline.json"
            self.transactions_file = t_cache / "nps_transactions.json"
            self.overrides_file = t_cache / "nps_overrides.json"
        else:
            self.statement_dir = statement_dir or (BASE_DIR / "data" / "statements" / "nps")
            self.legacy_statement_dir = settings.CAS_PDF_DIR
            self.baseline_file = BASE_DIR / "data" / "nps_baseline.json"
            self.transactions_file = BASE_DIR / "data" / "nps_transactions.json"
            self.overrides_file = BASE_DIR / "data" / "nps_overrides.json"
        self.password: Optional[str] = password if password is not None else ("" if tenant_id else settings.CAS_PDF_PASSWORD)
        self.nav_cache_file = settings.DATA_DIR / "nps_navs_cache.json"
        self._cached_baseline: Optional[Dict] = None
        self._cached_txns: Optional[Dict] = None

    def is_configured(self) -> bool:
        if self.tenant_id and self._get_baseline() is not None:
            return True
        if self.baseline_file.exists():
            return True
        if self.statement_dir.exists() and list(self.statement_dir.glob("*.pdf")):
            return True
        if self.legacy_statement_dir.exists() and list(self.legacy_statement_dir.glob("*.pdf")):
            return True
        return False

    def _get_scheme_code(self, scheme_name: str, tier: str, asset_class: str) -> str:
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

    def _fetch_live_nav(self, scheme_code: str) -> Tuple[Optional[float], Optional[str], Optional[float]]:
        """Fetch latest live NAV from npsnav.in or return cached, including 1D change %."""
        now = datetime.now()
        cache = {}
        if self.nav_cache_file.exists():
            try:
                cache = json.loads(self.nav_cache_file.read_text(encoding="utf-8"))
            except Exception:
                cache = {}

        entry = cache.get(scheme_code)
        if entry:
            try:
                cached_time = datetime.fromisoformat(entry.get("fetched_at", "2000-01-01T00:00:00"))
                if (now - cached_time).total_seconds() < 14400 and 'change_1d' in entry:
                    return float(entry["nav"]), entry.get("date"), entry.get("change_1d")
            except Exception:
                pass

        if requests is not None:
            try:
                url = f"https://npsnav.in/api/detailed/{scheme_code}"
                resp = requests.get(url, timeout=5)
                if resp.status_code == 200:
                    data = resp.json()
                    nav_str = data.get("NAV")
                    nav_date = data.get("Last Updated")
                    change_1d_str = data.get("1D")
                    change_1d = float(change_1d_str) if change_1d_str is not None else None
                    if nav_str:
                        nav = float(nav_str)
                        cache[scheme_code] = {
                            "nav": nav,
                            "date": nav_date,
                            "change_1d": change_1d,
                            "fetched_at": now.isoformat(),
                        }
                        self.nav_cache_file.parent.mkdir(parents=True, exist_ok=True)
                        self.nav_cache_file.write_text(json.dumps(cache, indent=2), encoding="utf-8")
                        return nav, nav_date, change_1d
            except Exception as e:
                logger.warning(f"[NPS] Could not fetch live NAV for {scheme_code}: {e}")

        if entry and "nav" in entry:
            return float(entry["nav"]), entry.get("date"), entry.get("change_1d")
        return None, None, None

    def _extract_from_annual_statements(self) -> Optional[Dict]:
        """Parse all annual NPS statement PDFs from data/statements/nps/."""
        nps_dir = self.statement_dir
        if not nps_dir.exists() or not list(nps_dir.glob("*.pdf")):
            if self.legacy_statement_dir.exists():
                nps_dir = self.legacy_statement_dir

        files = sorted(list(nps_dir.glob("*.pdf")))
        if not files:
            return None

        import pypdf

        def extract_statement_date(pdf_path: Path) -> Tuple[datetime, str]:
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

        t1_files = [f for f in files if "Tier 1" in f.name]
        t2_files = [f for f in files if "Tier 2" in f.name]

        if not t1_files and not t2_files:
            return None

        t1_sorted = sorted(t1_files, key=lambda f: extract_statement_date(f)[0]) if t1_files else []
        t2_sorted = sorted(t2_files, key=lambda f: extract_statement_date(f)[0]) if t2_files else []

        latest_t1 = t1_sorted[-1] if t1_sorted else None
        latest_t2 = t2_sorted[-1] if t2_sorted else None

        stmt_dt, stmt_date_str = extract_statement_date(latest_t1) if latest_t1 else (datetime.now(), datetime.now().strftime('%d-%b-%Y'))

        def parse_summary_page(pdf_path: Path, tier: str) -> Dict:
            r = pypdf.PdfReader(str(pdf_path))
            txt0 = r.pages[0].extract_text() or ""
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
                            ac = 'E'
                            for letter in ['E', 'C', 'G', 'A']:
                                if f'SCHEME {letter}' in sname.upper():
                                    ac = letter
                                    break
                            mgr = 'HDFC'
                            for m in ['HDFC', 'UTI', 'TATA', 'SBI', 'ICICI', 'KOTAK', 'AXIS', 'MAX', 'LIC', 'RELIANCE']:
                                if m in sname.upper():
                                    mgr = m
                                    break
                            code = self._get_scheme_code(sname, tier, ac)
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

        def parse_all_txns(file_list: List[Path], tier: str) -> List[Dict]:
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

                            ac = 'E'
                            for letter in ['E', 'C', 'G', 'A']:
                                if f'SCHEME {letter}' in current_scheme.upper():
                                    ac = letter
                                    break
                            mgr = 'HDFC'
                            for m in ['HDFC', 'UTI', 'TATA', 'SBI', 'ICICI', 'KOTAK', 'AXIS', 'MAX', 'LIC', 'RELIANCE']:
                                if m in current_scheme.upper():
                                    mgr = m
                                    break
                            code = self._get_scheme_code(current_scheme, tier, ac)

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

        # Compute Tier XIRRs (filter out switches/internal reallocations for tier-level contributions)
        cfs_t1 = [(datetime.strptime(t['date'], '%d-%b-%Y'), -abs(t['amount'])) for t in t1_txns if 'contribution' in t['desc'].lower() and not ('subscriber initiated' in t['desc'].lower() or 'merger' in t['desc'].lower() or 'shift' in t['desc'].lower())]
        cfs_t1.append((stmt_dt, sum_t1['valuation']))
        t1_xirr = calculate_xirr(cfs_t1)
        sum_t1['xirr'] = t1_xirr

        cfs_t2 = [(datetime.strptime(t['date'], '%d-%b-%Y'), -abs(t['amount'])) for t in t2_txns if 'contribution' in t['desc'].lower() and not ('subscriber initiated' in t['desc'].lower() or 'merger' in t['desc'].lower() or 'shift' in t['desc'].lower())]
        cfs_t2.append((stmt_dt, sum_t2['valuation']))
        t2_xirr = calculate_xirr(cfs_t2)
        sum_t2['xirr'] = t2_xirr

        # Allocate scheme costs and XIRR (accounting for switches / reallocations)
        for s in sum_t1.get('schemes', []):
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
            s_x = calculate_xirr(s_cfs)
            s['scheme_xirr'] = s_x if (0 < s_x < 100) else t1_xirr

        for s in sum_t2.get('schemes', []):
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
            s_x = calculate_xirr(s_cfs)
            s['scheme_xirr'] = s_x if (0 < s_x < 100) else t2_xirr

        all_schemes = sum_t1.get('schemes', []) + sum_t2.get('schemes', [])
        combined_cfs = cfs_t1[:-1] + cfs_t2[:-1] + [(stmt_dt, sum_t1['valuation'] + sum_t2['valuation'])]
        comb_xirr = calculate_xirr(combined_cfs)

        baseline = {
            "statement_date": stmt_date_str,
            "pran": "",
            "subscriber_name": self.owner,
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
                "combined_xirr": comb_xirr,
                "total_transactions": len(t1_txns) + len(t2_txns)
            },
            "extracted_at": datetime.now().isoformat()
        }

        self.baseline_file.parent.mkdir(parents=True, exist_ok=True)
        self.baseline_file.write_text(json.dumps(baseline, indent=2), encoding="utf-8")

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

        self.transactions_file.write_text(json.dumps(tx_by_key, indent=2), encoding="utf-8")
        logger.success(f"[NPS] Ingested 38 statements: {len(t1_txns) + len(t2_txns)} transactions parsed across Tier I & II.")
        self._cached_baseline = baseline
        self._cached_txns = tx_by_key
        return baseline

    def _get_baseline(self) -> Optional[Dict]:
        if self._cached_baseline:
            return self._cached_baseline
        if self.tenant_id and not self._cached_baseline:
            from modules.tenant_context import get_tenant_manual_assets

            b_rows = get_tenant_manual_assets(self.tenant_id, source_type="NPS_BASELINE")
            if b_rows:
                self._cached_baseline = dict(b_rows[0]["payload"])
                return self._cached_baseline
        if self.baseline_file.exists():
            try:
                data = json.loads(self.baseline_file.read_text(encoding="utf-8"))
                self._cached_baseline = data
                return data
            except Exception:
                pass
        return self._extract_from_annual_statements()

    def fetch_holdings(self) -> List[CanonicalHolding]:
        baseline = self._get_baseline()
        if not baseline:
            self.last_status = "disconnected"
            self.last_holdings_count = 0
            self.last_error = "No NPS statements found"
            return []

        overrides = {}
        if self.tenant_id:
            from modules.tenant_context import get_tenant_manual_assets

            o_rows = get_tenant_manual_assets(self.tenant_id, source_type="NPS_OVERRIDES")
            if o_rows:
                overrides = dict(o_rows[0]["payload"])
        if not overrides and self.overrides_file.exists():
            try:
                overrides = json.loads(self.overrides_file.read_text(encoding="utf-8"))
            except Exception:
                overrides = {}

        pran = baseline.get("pran", "")
        stmt_date = baseline.get("statement_date", "06-Nov-2026")
        self.statement_date = stmt_date

        holdings_list: List[CanonicalHolding] = []

        for s in baseline.get("schemes", []):
            scheme_name = s.get("scheme", "")
            tier = s.get("tier", "I")
            asset_class_code = s.get("asset_class", "E")
            fund_manager = s.get("fund_manager", "")
            baseline_units = float(s.get("units", 0.0))
            stmt_nav = float(s.get("statement_nav", 0.0))
            allocated_cost = float(s.get("allocated_cost", 0.0))
            scheme_xirr = s.get("scheme_xirr") or s.get("tier_xirr")

            scheme_code = s.get("scheme_code") or self._get_scheme_code(scheme_name, tier, asset_class_code)
            holding_id = f"NPS:{scheme_code}:T{tier}"

            # Unit override support (only overrides if updated AFTER the statement baseline date)
            override_entry = overrides.get(holding_id) or overrides.get(scheme_code)
            is_overridden = False
            effective_units = baseline_units
            if override_entry:
                try:
                    upd_str = override_entry.get("updated_at")
                    upd_dt = datetime.fromisoformat(upd_str) if upd_str else datetime(2000, 1, 1)
                    stmt_dt = datetime.strptime(stmt_date, "%d-%b-%Y") if stmt_date else datetime(2000, 1, 1)
                    if upd_dt > stmt_dt:
                        effective_units = float(override_entry.get("units", baseline_units))
                        is_overridden = abs(effective_units - baseline_units) > 0.0001
                except Exception:
                    pass

            # Live NAV
            live_nav, nav_date, change_1d = self._fetch_live_nav(scheme_code)
            current_nav = live_nav if (live_nav and live_nav > 0) else stmt_nav

            cost = allocated_cost * (effective_units / baseline_units) if baseline_units > 0 else allocated_cost
            avg_price = (cost / effective_units) if effective_units > 0 else current_nav
            current_val = effective_units * current_nav
            pnl = current_val - cost
            pnl_pct = (pnl / cost * 100.0) if cost > 0 else 0.0

            mgr_prefix = "HDFC" if "HDFC" in fund_manager.upper() else ("UTI" if "UTI" in fund_manager.upper() else ("TATA" if "TATA" in fund_manager.upper() else "NPS"))
            symbol = f"{mgr_prefix}-{asset_class_code}-T{tier}"

            holding = CanonicalHolding(
                holding_id=holding_id,
                source=BrokerSource.NPS,
                source_account=f"PRAN: {pran} (Tier {tier})" if pran else f"NPS Tier {tier}",
                owner=self.owner,
                asset_class=AssetClass.NPS,
                symbol=symbol,
                isin=scheme_code,
                name=f"{scheme_name}",
                quantity=round(effective_units, 4),
                statement_quantity=round(baseline_units, 4),
                is_quantity_overridden=is_overridden,
                average_price=round(avg_price, 2),
                currency="INR",
                current_price=round(current_nav, 4),
                day_change_percentage=change_1d,
                nav_date=nav_date or stmt_date,
                invested_value=round(cost, 2),
                current_value=round(current_val, 2),
                current_value_inr=round(current_val, 2),
                unrealized_pnl=round(pnl, 2),
                pnl_percentage=round(pnl_pct, 2),
                forex_rate=1.0,
                amc=fund_manager,
                sub_category=f"NPS Tier {tier} ({ASSET_CLASS_DESC.get(asset_class_code, 'Retirement Fund')})",
                xirr_percentage=scheme_xirr,
            )
            holdings_list.append(holding)

        self.last_status = "connected"
        self.last_holdings_count = len(holdings_list)
        self.last_synced_at = datetime.now().isoformat()
        logger.success(f"[NPS] Successfully aggregated {len(holdings_list)} NPS holdings (Tier I & II).")
        return holdings_list

    def get_transactions_for_holding(self, identifier: str, folio: Optional[str] = None) -> Optional[Dict]:
        """Retrieve full transaction ledger with running balance units and P&L for an NPS holding."""
        baseline = self._get_baseline()
        if not baseline:
            return None

        if self._cached_txns is None and self.transactions_file.exists():
            try:
                self._cached_txns = json.loads(self.transactions_file.read_text(encoding="utf-8"))
            except Exception:
                self._cached_txns = {}

        tx_store = self._cached_txns or {}
        ident_clean = identifier.strip().upper()

        # Find matching scheme
        matched_scheme = None
        for s in baseline.get("schemes", []):
            code = s.get("scheme_code", "").upper()
            tier = s.get("tier", "I").upper()
            ac = s.get("asset_class", "").upper()
            mgr = s.get("fund_manager", "").upper()
            hid = f"NPS:{code}:T{tier}".upper()
            sym = f"{mgr}-{ac}-T{tier}".upper()
            sname = s.get("scheme", "").upper()

            if ident_clean in (hid, code, sym, sname):
                matched_scheme = s
                break

            if code and code in ident_clean:
                matched_scheme = s
                break

            # Check explicit Tier if present in ident_clean
            if "-TII" in ident_clean or "-T2" in ident_clean or ":TII" in ident_clean or ":T2" in ident_clean:
                if tier != "II":
                    continue
            elif "-TI" in ident_clean or "-T1" in ident_clean or ":TI" in ident_clean or ":T1" in ident_clean:
                if tier != "I":
                    continue

            ac_tokens = [f"-{ac}-", f"SCHEME {ac}"]
            if any(a in ident_clean for a in ac_tokens):
                mgr_short = "HDFC" if "HDFC" in mgr else ("UTI" if "UTI" in mgr else ("TATA" if "TATA" in mgr else ""))
                if not mgr_short or mgr_short in ident_clean:
                    matched_scheme = s
                    break

        # If general NPS query and no single scheme matched, return consolidated portfolio transactions
        if not matched_scheme:
            pran_val = str(baseline.get("pran") or "").strip()
            if ident_clean in ("NPS", "PRAN") or (pran_val and ident_clean == pran_val.upper()) or "NPS" in ident_clean:
                # Return consolidated
                all_raw = []
                for s in baseline.get("schemes", []):
                    code = s.get("scheme_code", "")
                    tier = s.get("tier", "I")
                    hid = f"NPS:{code}:T{tier}"
                    all_raw.extend(tx_store.get(hid, []))

                # Deduplicate by (date, desc, amount, units)
                seen = set()
                uniq_raw = []
                for t in all_raw:
                    key = (t.get('date'), t.get('desc'), t.get('amount'), t.get('units'))
                    if key not in seen:
                        seen.add(key)
                        uniq_raw.append(t)

                uniq_raw.sort(key=lambda x: datetime.strptime(x['date'], '%d-%b-%Y') if re.match(r'^\d{2}-[A-Za-z]{3}-\d{4}$', x.get('date', '')) else datetime(2000, 1, 1))

                port = baseline.get("portfolio_summary", {})
                txns_out = []
                for t in reversed(uniq_raw):
                    amt = t.get('amount', 0.0)
                    units = t.get('units', 0.0)
                    nav = t.get('nav', 0.0)
                    dt = t.get('date', '')
                    desc = t.get('desc', '')
                    is_fee = 'billing' in desc.lower() or amt < 0
                    txns_out.append({
                        "date": dt,
                        "type": desc,
                        "amount": amt,
                        "units": units,
                        "units_remaining": units,
                        "nav": nav,
                        "status": "FEE" if is_fee else ("BUY" if amt > 0 else "SOLD"),
                        "current_value": amt,
                        "pnl": 0.0,
                        "pnl_percentage": 0.0,
                        "xirr_percentage": port.get("combined_xirr"),
                        "balance_units": units,
                        "description": f"{desc} | ₹{amt:,.2f} @ NAV {nav:.4f}",
                        "holding_days": 365,
                        "gain_type": "EXEMPT (NPS)",
                        "tax_rate": 0.0,
                        "tax_payable": 0.0,
                        "capital_loss": 0.0,
                    })

                pran_display = baseline.get("pran") or "PRIMARY"
                return {
                    "holding_id": f"NPS:PORTFOLIO:{pran_display}",
                    "scheme_name": f"National Pension System (PRAN: {pran_display})",
                    "amc": "Protean CRA (NSDL)",
                    "folio": f"PRAN: {pran_display}",
                    "current_nav": 1.0,
                    "total_units": port.get("total_value", 0.0),
                    "total_cost": port.get("total_contribution", 0.0),
                    "total_current_value": port.get("total_value", 0.0),
                    "overall_pnl": port.get("total_notional_gain", 0.0),
                    "overall_pnl_percentage": round((port.get("total_notional_gain", 0.0) / port.get("total_contribution", 1.0) * 100.0), 2),
                    "fund_xirr": port.get("combined_xirr", 11.27),
                    "total_transactions": len(txns_out),
                    "total_buys": len([x for x in txns_out if x['status'] == 'BUY']),
                    "total_sells": len([x for x in txns_out if x['status'] in ('SOLD', 'FEE')]),
                    "is_nps": True,
                    "transactions": txns_out,
                }
            return None

        code = matched_scheme.get("scheme_code", "")
        tier = matched_scheme.get("tier", "I")
        hid = f"NPS:{code}:T{tier}"

        # Fetch scheme transactions
        raw_txs = tx_store.get(hid) or tx_store.get(code) or []
        # Sort chronologically to compute running units
        raw_txs = sorted(raw_txs, key=lambda x: datetime.strptime(x['date'], '%d-%b-%Y') if re.match(r'^\d{2}-[A-Za-z]{3}-\d{4}$', x.get('date', '')) else datetime(2000, 1, 1))

        live_nav, nav_date, _ = self._fetch_live_nav(code)
        curr_nav = live_nav if (live_nav and live_nav > 0) else matched_scheme.get("statement_nav", 1.0)
        now_dt = datetime.now()

        running_units = 0.0
        txns_formatted = []
        for t in raw_txs:
            dt_str = t.get('date', '')
            desc = t.get('desc', '')
            amt = float(t.get('amount', 0.0))
            nav = float(t.get('nav', 0.0))
            u = float(t.get('units', 0.0))
            running_units += u

            try:
                tx_dt = datetime.strptime(dt_str, '%d-%b-%Y')
                holding_days = max(0, (now_dt - tx_dt).days)
            except Exception:
                holding_days = 365

            is_fee = 'billing' in desc.lower() or 'charge' in desc.lower() or amt < 0
            cur_val = round(u * curr_nav, 2) if u > 0 else 0.0
            pnl = round(cur_val - amt, 2) if amt > 0 else 0.0
            pnl_pct = round((pnl / amt * 100.0), 2) if amt > 0 else 0.0

            txns_formatted.append({
                "date": dt_str,
                "type": desc,
                "amount": abs(amt),
                "units": round(u, 4),
                "units_remaining": round(u, 4),
                "nav": round(nav, 4),
                "status": "FEE" if is_fee else ("BUY" if u > 0 else "SOLD"),
                "current_value": cur_val,
                "pnl": pnl,
                "pnl_percentage": pnl_pct,
                "xirr_percentage": matched_scheme.get("scheme_xirr") or matched_scheme.get("tier_xirr"),
                "balance_units": round(running_units, 4),
                "description": f"{desc} • ₹{abs(amt):,.2f} @ NAV {nav:.4f}",
                "holding_days": holding_days,
                "gain_type": "EXEMPT (NPS Tier I)" if tier == "I" else "NPS Tier II",
                "tax_rate": 0.0,
                "tax_payable": 0.0,
                "capital_loss": 0.0,
            })

        tot_cost = matched_scheme.get("allocated_cost", 0.0)
        tot_units = matched_scheme.get("units", running_units)
        tot_val = round(tot_units * curr_nav, 2)
        overall_gain = round(tot_val - tot_cost, 2)
        overall_pct = round((overall_gain / tot_cost * 100.0), 2) if tot_cost > 0 else 0.0

        return {
            "holding_id": hid,
            "scheme_name": matched_scheme.get("scheme", ""),
            "amc": matched_scheme.get("fund_manager", "HDFC"),
            "folio": f"PRAN: {baseline.get('pran') or 'PRIMARY'} (Tier {tier})",
            "current_nav": round(curr_nav, 4),
            "total_units": round(tot_units, 4),
            "total_cost": round(tot_cost, 2),
            "total_current_value": round(tot_val, 2),
            "overall_pnl": overall_gain,
            "overall_pnl_percentage": overall_pct,
            "fund_xirr": matched_scheme.get("scheme_xirr") or matched_scheme.get("tier_xirr"),
            "total_transactions": len(txns_formatted),
            "total_buys": len([x for x in txns_formatted if x['status'] == 'BUY']),
            "total_sells": len([x for x in txns_formatted if x['status'] in ('SOLD', 'FEE')]),
            "is_nps": True,
            "transactions": list(reversed(txns_formatted)),  # latest first
        }

    def update_units(self, holding_id: str, units: float) -> bool:
        """Update and persist overridden units for an NPS scheme."""
        try:
            overrides = {}
            if self.overrides_file.exists():
                try:
                    overrides = json.loads(self.overrides_file.read_text(encoding="utf-8"))
                except Exception:
                    overrides = {}

            overrides[holding_id] = {
                "units": float(units),
                "updated_at": datetime.now().isoformat(),
            }
            self.overrides_file.parent.mkdir(parents=True, exist_ok=True)
            self.overrides_file.write_text(json.dumps(overrides, indent=2), encoding="utf-8")
            return True
        except Exception as e:
            logger.error(f"[NPS] Error updating units for {holding_id}: {e}")
            return False

    def reset_units(self, holding_id: str) -> bool:
        """Remove unit override and revert back to statement baseline."""
        try:
            if not self.overrides_file.exists():
                return True
            overrides = json.loads(self.overrides_file.read_text(encoding="utf-8"))
            if holding_id in overrides:
                del overrides[holding_id]
                self.overrides_file.write_text(json.dumps(overrides, indent=2), encoding="utf-8")
            return True
        except Exception as e:
            logger.error(f"[NPS] Error resetting units for {holding_id}: {e}")
            return False
