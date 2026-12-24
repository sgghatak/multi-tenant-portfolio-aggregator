import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info
import pypdf

from modules.config import settings
from modules.models import CanonicalHolding, AssetClass, BrokerSource
from modules.connectors.base import BaseBrokerConnector
from modules.xirr import calculate_xirr

PF_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "provident_fund"

MONTHS_MAP = {
    'APR': 4, 'MAY': 5, 'JUN': 6, 'JUL': 7, 'AUG': 8, 'SEP': 9,
    'OCT': 10, 'NOV': 11, 'DEC': 12, 'JAN': 1, 'FEB': 2, 'MAR': 3
}

FY_MONTH_ORDER = {
    'APR': 1, 'MAY': 2, 'JUN': 3, 'JUL': 4, 'AUG': 5, 'SEP': 6,
    'OCT': 7, 'NOV': 8, 'DEC': 9, 'JAN': 10, 'FEB': 11, 'MAR': 12
}


def _month_sort_key(p: Path) -> int:
    name = p.stem.upper()
    for m, idx in FY_MONTH_ORDER.items():
        if m in name:
            return idx
    return 0

EPF_RATES_FALLBACK = {
    "FY 2015-16": 8.80
}


class EPFConnector(BaseBrokerConnector):
    """Connector for Employees' Provident Fund (EPF / Exempted PF Trust) statements."""

    def __init__(
        self,
        *,
        pf_dir: Optional[Path] = None,
        tenant_id: Optional[str] = None,
        owner: str = "Primary",
    ):
        super().__init__(source=BrokerSource.EPF)
        self.tenant_id = tenant_id
        self.owner = owner or "Primary"
        self.pf_dir: Path = pf_dir or (
            settings.get_tenant_dir(tenant_id, "provident_fund") if tenant_id else PF_DIR
        )
        self.cached_holding: Optional[CanonicalHolding] = None
        self.cached_details: Optional[Dict[str, Any]] = None

    def is_configured(self) -> bool:
        return self.pf_dir.exists() and any(self.pf_dir.glob("*.pdf"))

    def fetch_holdings(self) -> List[CanonicalHolding]:
        details = self.get_details(force_reload=True)
        if not details:
            self.last_status = "error"
            self.last_error = "No EPF statements found"
            return []

        closing_val = details['closing_balance']
        total_inv = details['total_invested']
        pnl = round(closing_val - total_inv, 2)
        pnl_pct = round((pnl / total_inv * 100.0) if total_inv > 0 else 0.0, 2)
        uan_lbl = details.get('uan') or 'DEFAULT'
        pf_lbl = details.get('pf_no') or ''

        holding = CanonicalHolding(
            holding_id=f"EPF:TRUST:{uan_lbl}",
            source=BrokerSource.EPF,
            source_account=f"UAN: {uan_lbl}" + (f" ({pf_lbl})" if pf_lbl else ""),
            owner=self.owner,
            asset_class=AssetClass.DEBT,
            symbol="EPF_TRUST",
            isin=None,
            name="Employees' Provident Fund (EPF)",
            quantity=round(float(closing_val), 2),
            average_price=1.0,
            currency="INR",
            current_price=1.0,
            invested_value=round(float(total_inv), 2),
            current_value=round(float(closing_val), 2),
            unrealized_pnl=pnl,
            pnl_percentage=pnl_pct,
            forex_rate=1.0,
            current_value_inr=round(float(closing_val), 2),
            amc=details.get('trust_name') or "EPF Trust",
            sub_category="Statutory Provident Fund (EPF + VPF)",
            xirr_percentage=details['xirr_total'],
            statement_quantity=round(float(closing_val), 2),
            is_quantity_overridden=False,
            nav_date=details['as_of_date'],
            total_payout_inr=0.0,
            last_synced_at=datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        )

        self.cached_holding = holding
        self.last_status = "connected"
        self.last_holdings_count = 1
        self.statement_date = details['as_of_date']
        self.age_days = 0
        self.last_synced_at = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
        return [holding]

    def get_details(self, force_reload: bool = False) -> Dict[str, Any]:
        if self.cached_details and not force_reload:
            return self.cached_details

        if not self.is_configured():
            return {}

        annual_files = sorted([f for f in self.pf_dir.glob("*.pdf")])
        yearly_records = []
        monthly_cashflows = []
        member_only_cashflows = []

        total_member = 0.0
        total_vpf = 0.0
        total_company = 0.0

        uan = ""
        pf_no = ""
        member_name = self.owner
        emp_no = ""
        trust_name = "Employees' Provident Fund Trust"

        for f in annual_files:
            try:
                reader = pypdf.PdfReader(str(f))
                p1 = reader.pages[0].extract_text() or ""
                p2 = reader.pages[1].extract_text() or "" if len(reader.pages) > 1 else ""
                full_text = p1 + "\n" + p2

                m_uan = re.search(r"UAN[\s:]*([0-9]{10,14})", full_text)
                if m_uan:
                    uan = m_uan.group(1).strip()
                m_pf = re.search(r"(MH/[A-Z]+/[0-9]+/[0-9]+)", full_text)
                if m_pf:
                    pf_no = m_pf.group(1).strip()
                m_emp = re.search(r"Emp(?:loyee)?[\sNo.]*([0-9]{5,8})\s+(?:MR\.|MS\.)?\s*([A-Za-z\s.]+)", full_text)
                if m_emp:
                    emp_no = m_emp.group(1).strip()
                    member_name = m_emp.group(2).strip()

                m_yr = re.search(r"(\d{4})[-]?(\d{4})", f.stem)
                if m_yr:
                    y1, y2 = int(m_yr.group(1)), int(m_yr.group(2))
                    fy_label = f"FY {y1}-{str(y2)[-2:]}"
                else:
                    y1, y2 = 2000, 2001
                    fy_label = f.stem

                m_rate = re.search(r"Interest rate.*?@\s*([0-9.]+)\s*%", full_text, re.IGNORECASE)
                int_rate = float(m_rate.group(1)) if m_rate else EPF_RATES_FALLBACK.get(fy_label)

                # Capture carried-forward opening balance from the earliest annual statement
                if not yearly_records:
                    m_opn = re.search(
                        r"OPN\s*-\s*BAL\s+([0-9,]+\.[0-9]{2})\s+([0-9,]+\.[0-9]{2})\s+([0-9,]+\.[0-9]{2})",
                        p1,
                    )
                    if m_opn:
                        op_mem = float(m_opn.group(1).replace(",", ""))
                        op_vpf = float(m_opn.group(2).replace(",", ""))
                        op_comp = float(m_opn.group(3).replace(",", ""))
                        op_tot = op_mem + op_vpf + op_comp
                        if op_tot > 0:
                            total_member += op_mem
                            total_vpf += op_vpf
                            total_company += op_comp
                            monthly_cashflows.append((date(y1, 4, 1), -op_tot))
                            if (op_mem + op_vpf) > 0:
                                member_only_cashflows.append((date(y1, 4, 1), -(op_mem + op_vpf)))

                m_curr = re.search(r"Curr\s*-\s*Yr.*", p1)
                nums = [float(x.replace(",", "")) for x in re.findall(r"[0-9,]+\.[0-9]{2}", m_curr.group(0))] if m_curr else []

                mem_yr, vpf_yr, comp_yr = 0.0, 0.0, 0.0
                if len(nums) >= 6:
                    mem_yr = nums[0] + nums[1]
                    vpf_yr = nums[2] + nums[3]
                    comp_yr = nums[4] + nums[5]
                elif len(nums) == 4:
                    mem_yr = nums[0]
                    vpf_yr = nums[1]
                    comp_yr = nums[2]
                elif len(nums) == 3:
                    mem_yr = nums[0]
                    vpf_yr = nums[1]
                    comp_yr = nums[2]

                total_member += mem_yr
                total_vpf += vpf_yr
                total_company += comp_yr

                # Interest credited
                int_credited = 0.0
                m_tnet = re.search(r"Total Net Interest.*?([0-9,]+\.[0-9]{2})", full_text)
                m_int_line = re.search(r"Interest Amt\s*(?:\([A-Z0-9]+\))?.*", p1)
                if m_tnet:
                    int_credited = float(m_tnet.group(1).replace(",", ""))
                elif m_int_line:
                    int_nums = [float(x.replace(",", "")) for x in re.findall(r"[0-9,]+\.[0-9]{2}", m_int_line.group(0))]
                    int_credited = sum(int_nums)

                # Closing balance & date
                closing_dt = f"31-Mar-{y2}"
                closing_bal = 0.0
                m_cb_line = re.search(r"Closing Balance as on\s*([0-9A-Za-z-]+)\s*([0-9,.]+)", full_text)
                m_net_line = re.search(r"Net Closing Balance.*", full_text)

                if m_cb_line and float(m_cb_line.group(2).replace(",", "")) > 10000:
                    closing_bal = float(m_cb_line.group(2).replace(",", ""))
                elif m_net_line:
                    net_nums = [float(x.replace(",", "")) for x in re.findall(r"[0-9,]+\.[0-9]{2}", m_net_line.group(0))]
                    if net_nums:
                        closing_bal = net_nums[-1]

                # Parse monthly breakdown rows
                month_lines = re.findall(r"\b(APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC|JAN|FEB|MAR)\s*[-]?\s*(\d{4})?\s+([0-9,.]+)\s+([0-9,.]+)\s+([0-9,.]+)", p2 or p1)
                for ml in month_lines:
                    mon_code = ml[0].upper()
                    m_num = MONTHS_MAP[mon_code]
                    c_year = y1 if m_num >= 4 else y2
                    t_date = date(c_year, m_num, 28)
                    vals = [float(x.replace(",", "")) for x in re.findall(r"[0-9,.]+", ml[2] + " " + ml[3] + " " + ml[4])]
                    mem_val = vals[0] if len(vals) > 0 else 0.0
                    vpf_val = vals[1] if len(vals) > 1 else 0.0
                    comp_val = vals[2] if len(vals) > 2 else 0.0
                    tot_m = mem_val + vpf_val + comp_val
                    if tot_m > 0:
                        monthly_cashflows.append((t_date, -tot_m))
                    if (mem_val + vpf_val) > 0:
                        member_only_cashflows.append((t_date, -(mem_val + vpf_val)))

                yearly_records.append({
                    'fy': fy_label,
                    'year_start': y1,
                    'year_end': y2,
                    'closing_date': closing_dt,
                    'closing_balance': closing_bal,
                    'member_contribution': mem_yr,
                    'vpf_contribution': vpf_yr,
                    'company_contribution': comp_yr,
                    'total_year_contribution': mem_yr + vpf_yr + comp_yr,
                    'interest_rate': int_rate,
                    'interest_credited': int_credited,
                })
            except Exception as e:
                logger.error(f"[EPF] Error reading {f.name}: {e}")

        # Current FY monthly statements (discover latest YYYY-YYYY directory under self.pf_dir)
        fy_subdirs = sorted(
            [d for d in self.pf_dir.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d{4}", d.name)],
            key=lambda d: d.name,
        )
        monthly_dir = fy_subdirs[-1] if fy_subdirs else (self.pf_dir / "2026-2027")
        monthly_files = sorted(list(monthly_dir.glob("*.pdf")), key=_month_sort_key) if monthly_dir.exists() else []

        final_closing_val = float(yearly_records[-1]["closing_balance"]) if yearly_records else 0.0
        final_as_of_date = str(yearly_records[-1]["closing_date"]) if yearly_records else str(date.today())
        current_fy_monthly_breakdown = []

        if monthly_files:
            latest_m = monthly_files[-1]
            try:
                reader = pypdf.PdfReader(str(latest_m))
                m_text = reader.pages[0].extract_text() or ""

                m_net = re.search(r"Net Closing Balance\s*\{?I\+IV\}?\s*([0-9,]+)", m_text)
                if m_net:
                    final_closing_val = float(m_net.group(1).replace(",", ""))

                m_dt = re.search(r"Closing Balance as on\s*([0-9A-Za-z-]+)", m_text)
                if m_dt:
                    final_as_of_date = m_dt.group(1).strip()

                m_rows = re.findall(r"([A-Z]{3})\s*-\s*(\d{4})\s+([0-9]+)\s+([0-9,]+)\s+([0-9]+)\s+([0-9]+)\s+([0-9]+)\s+([0-9,]+)\s+([0-9,]+)", m_text)
                for mr in m_rows:
                    mon_code = mr[0].upper()
                    c_year = int(mr[1])
                    m_num = MONTHS_MAP.get(mon_code, 4)
                    t_date = date(c_year, m_num, 28)
                    mem_amt = float(mr[3].replace(",", ""))
                    comp_amt = float(mr[7].replace(",", ""))
                    pen_amt = float(mr[8].replace(",", ""))
                    tot_m = mem_amt + comp_amt

                    total_member += mem_amt
                    total_company += comp_amt
                    monthly_cashflows.append((t_date, -tot_m))
                    member_only_cashflows.append((t_date, -mem_amt))

                    current_fy_monthly_breakdown.append({
                        'month': f"{mon_code} {c_year}",
                        'date': str(t_date),
                        'member_contribution': mem_amt,
                        'company_contribution': comp_amt,
                        'pension_contribution': pen_amt,
                        'total_contribution': tot_m,
                    })
            except Exception as e:
                logger.error(f"[EPF] Error reading latest monthly statement {latest_m.name}: {e}")

        # Compute XIRR
        term_dt = date(2026, 9, 30)
        try:
            term_dt = datetime.strptime(final_as_of_date, "%d-%b-%Y").date()
        except Exception:
            pass

        xirr_total = calculate_xirr(monthly_cashflows + [(term_dt, final_closing_val)])
        xirr_mem = calculate_xirr(member_only_cashflows + [(term_dt, final_closing_val)])

        total_invested = round(total_member + total_vpf + total_company, 2)
        total_interest = round(final_closing_val - total_invested, 2)

        self.cached_details = {
            'uan': uan,
            'pf_no': pf_no,
            'member_name': member_name,
            'emp_no': emp_no,
            'trust_name': trust_name,
            'as_of_date': final_as_of_date,
            'closing_balance': round(final_closing_val, 2),
            'total_member_contribution': round(total_member, 2),
            'total_vpf_contribution': round(total_vpf, 2),
            'total_company_contribution': round(total_company, 2),
            'total_invested': total_invested,
            'total_interest_earned': total_interest,
            'xirr_total': xirr_total,
            'xirr_member_only': xirr_mem,
            'yearly_records': yearly_records,
            'current_fy_monthly': current_fy_monthly_breakdown,
            'monthly_cashflows_count': len(monthly_cashflows),
        }
        return self.cached_details
