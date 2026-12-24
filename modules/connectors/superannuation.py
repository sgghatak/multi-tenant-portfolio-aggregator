import re
from datetime import date, datetime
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

SAF_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "superannuation"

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


class SuperannuationConnector(BaseBrokerConnector):
    """Connector for Corporate Employees' Superannuation Fund (Trust / LIC)."""

    def __init__(
        self,
        *,
        saf_dir: Optional[Path] = None,
        tenant_id: Optional[str] = None,
        owner: str = "Primary",
    ):
        super().__init__(source=BrokerSource.SUPERANNUATION)
        self.tenant_id = tenant_id
        self.owner = owner or "Primary"
        self.saf_dir: Path = saf_dir or (
            settings.get_tenant_dir(tenant_id, "superannuation") if tenant_id else SAF_DIR
        )
        self.cached_holding: Optional[CanonicalHolding] = None
        self.cached_details: Optional[Dict[str, Any]] = None

    def is_configured(self) -> bool:
        return self.saf_dir.exists() and any(self.saf_dir.glob("*.pdf"))

    def fetch_holdings(self) -> List[CanonicalHolding]:
        details = self.get_details(force_reload=True)
        if not details:
            self.last_status = "error"
            self.last_error = "No Superannuation statements found"
            return []

        closing_val = details['closing_balance']
        total_inv = details['total_invested']
        pnl = round(closing_val - total_inv, 2)
        pnl_pct = round((pnl / total_inv * 100.0) if total_inv > 0 else 0.0, 2)
        emp_lbl = details.get('employee_no') or 'DEFAULT'

        holding = CanonicalHolding(
            holding_id=f"SAF:TRUST:{emp_lbl}",
            source=BrokerSource.SUPERANNUATION,
            source_account=f"Policy: {details.get('policy_no') or 'N/A'} (Mem: {details.get('membership_id') or 'N/A'})",
            owner=self.owner,
            asset_class=AssetClass.DEBT,
            symbol="SAF_TRUST",
            isin=None,
            name="Employees' Superannuation Fund (SAF)",
            quantity=closing_val,
            average_price=1.0,
            currency="INR",
            current_price=1.0,
            invested_value=total_inv,
            current_value=closing_val,
            unrealized_pnl=pnl,
            pnl_percentage=pnl_pct,
            forex_rate=1.0,
            current_value_inr=closing_val,
            amc=details.get('fund_manager', 'Life Insurance Corporation of India (LIC)'),
            sub_category="Corporate Superannuation Fund (SAF / LIC)",
            xirr_percentage=details.get('fund_xirr'),
            statement_quantity=closing_val,
            is_quantity_overridden=False,
            nav_date=details.get('as_of_date', '31-OCT-2026'),
            total_payout_inr=0.0,
        )

        self.cached_holding = holding
        self.last_status = "connected"
        self.last_error = None
        return [holding]

    def get_details(self, force_reload: bool = False) -> Dict[str, Any]:
        if self.cached_details and not force_reload:
            return self.cached_details

        if not self.saf_dir.exists():
            return {}

        annual_files = sorted([f for f in self.saf_dir.glob("*.pdf") if f.is_file() and f.name != "2026-2027"], key=lambda x: x.name)
        if not annual_files:
            return {}

        yearly_records = []
        monthly_cashflows = []
        tot_contributions = 0.0
        tot_interest = 0.0

        emp_no = ""
        emp_name = self.owner
        fund_mgr = "LIC"
        policy_no = ""
        membership_id = ""
        doj = ""
        base_branch = ""

        for f in annual_files:
            try:
                reader = pypdf.PdfReader(str(f))
                text = reader.pages[0].extract_text()

                m_yr = re.search(r"(\d{4})-(\d{4})", f.stem)
                if not m_yr:
                    continue
                y1, y2 = int(m_yr.group(1)), int(m_yr.group(2))

                # Profile details extraction
                m_emp = re.search(r"Employee Number.*?([0-9]{5,7})\s+([A-Za-z\s.]+?)(?:TCS|Active|\d{2}-)", text)
                if m_emp:
                    emp_no = m_emp.group(1).strip()
                    emp_name = m_emp.group(2).strip().title()

                m_mgr = re.search(r"Fund Manager\s+Policy No\s+Membership Id\s*([A-Za-z]+)\s+([0-9]+)\s+([0-9]+)", text)
                if m_mgr:
                    fund_mgr = m_mgr.group(1).strip()
                    policy_no = m_mgr.group(2).strip()
                    membership_id = m_mgr.group(3).strip()

                # Synthesize missing 2009-2010 year
                if y1 == 2010:
                    yearly_records.append({
                        "fy": "FY 2009-10",
                        "year_start": 2009,
                        "year_end": 2010,
                        "closing_date": "31-Mar-2010",
                        "opening_balance": 50691.0,
                        "contribution": 0.0,
                        "interest_rate": 10.93,
                        "interest_credited": 5538.0,
                        "closing_balance": 56229.0,
                        "is_backcalculated": True,
                    })
                    tot_interest += 5538.0

                # Opening Balance
                m_ob = re.search(r"Opening Balance as on\s+\d{2}-[A-Za-z]+-\d{4}\s+([0-9,]+)", text)
                ob = float(m_ob.group(1).replace(",", "")) if m_ob else 0.0

                # Contribution
                m_cont = re.search(r"(?:Total monthly contributions\s+TOTAL\s*\(II\)|Total\s*\(II\))\s+([0-9,]+)", text)
                cont = float(m_cont.group(1).replace(",", "")) if m_cont else 0.0

                # Interest Credited
                m_int = re.search(r"TOTAL\s*\(III\)\s+([0-9,]+)", text)
                interest = float(m_int.group(1).replace(",", "")) if m_int else 0.0

                # Closing Balance
                m_cb = re.search(r"Closing Balance as on.*?\(I\)\+\(II\)\+\(III\)\s+([0-9,]+)", text)
                if not m_cb:
                    m_cb = re.search(r"Total Closing Balance inclusive of interest Rs\.\s*([0-9,]+)", text)
                cb = float(m_cb.group(1).replace(",", "")) if m_cb else 0.0

                # Estimated annual interest rate
                eff_base = ob + (cont * 0.5)
                est_rate = round((interest / eff_base * 100.0), 2) if eff_base > 0 else None

                # Monthly contribution rows for cashflows
                m_rows = re.findall(r"\b(APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC|JAN|FEB|MAR)\s*[-]?\s*(\d{4})?\s+([0-9,]+)", text)
                for mr in m_rows:
                    mon = mr[0].upper()
                    amt = float(mr[2].replace(",", ""))
                    if amt > 0:
                        yr = y1 if mon in ['APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'] else y2
                        mo = MONTHS_MAP[mon]
                        monthly_cashflows.append((date(yr, mo, 25), -amt))

                tot_contributions += cont
                tot_interest += interest

                yearly_records.append({
                    "fy": f"FY {y1}-{str(y2)[2:]}",
                    "year_start": y1,
                    "year_end": y2,
                    "closing_date": f"31-Mar-{y2}",
                    "opening_balance": ob,
                    "contribution": cont,
                    "interest_rate": est_rate,
                    "interest_credited": interest,
                    "closing_balance": cb,
                    "is_backcalculated": False,
                })
            except Exception as e:
                logger.error(f"[Superannuation] Error parsing {f.name}: {e}")

        # Current FY monthly ledger (discover latest YYYY-YYYY directory under self.saf_dir)
        fy_subdirs = sorted(
            [d for d in self.saf_dir.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d{4}", d.name)],
            key=lambda d: d.name,
        )
        monthly_dir = fy_subdirs[-1] if fy_subdirs else (self.saf_dir / "2026-2027")
        monthly_files = sorted(list(monthly_dir.glob("*.pdf")), key=_month_sort_key) if monthly_dir.exists() else []

        final_closing_val = yearly_records[-1]['closing_balance'] if yearly_records else 0.0
        final_as_of_date = yearly_records[-1]['closing_date'] if yearly_records else "31-Mar-2026"
        current_fy_monthly = []
        provisional_interest = 0.0

        if monthly_files:
            latest_m = monthly_files[-1]
            try:
                m_reader = pypdf.PdfReader(str(latest_m))
                m_text = m_reader.pages[0].extract_text()

                m_cb = re.search(r"Closing Balance as on\s*([0-9A-Za-z-]+)[^\d]*([0-9,]+)", m_text)
                m_gross = re.search(r"Gross Closing Balance inclusive of interest Rs\.\s*([0-9,]+)", m_text)
                if m_gross:
                    final_closing_val = float(m_gross.group(1).replace(",", ""))
                elif m_cb:
                    final_closing_val = float(m_cb.group(2).replace(",", ""))

                if m_cb:
                    final_as_of_date = m_cb.group(1).strip()

                m_int_line = re.search(r"Interest for Financial Year.*", m_text)
                if m_int_line:
                    int_nums = [float(x.replace(",", "")) for x in re.findall(r"[0-9,]+", m_int_line.group(0)) if not x.startswith("2026")]
                    if int_nums:
                        provisional_interest = int_nums[-1]

                if provisional_interest == 0.0 and final_closing_val > 0 and yearly_records:
                    fy27_cont = sum(x["contribution"] for x in current_fy_monthly)
                    provisional_interest = max(0.0, final_closing_val - (yearly_records[-1]["closing_balance"] + fy27_cont))

                tot_interest += provisional_interest

                # Extract monthly rows
                sep_rows = re.findall(r"\b(APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC|JAN|FEB|MAR)\s*-\s*(\d{4})\s+[0-9,]+\s+([0-9,]+)", m_text)
                for mr in sep_rows:
                    mon = mr[0].upper()
                    yr = int(mr[1])
                    amt = float(mr[2].replace(",", ""))
                    if amt > 0:
                        monthly_cashflows.append((date(yr, MONTHS_MAP[mon], 25), -amt))
                        tot_contributions += amt
                        current_fy_monthly.append({
                            "month": f"{mon} {yr}",
                            "date": f"25-{mon.capitalize()}-{yr}",
                            "contribution": amt,
                        })
            except Exception as e:
                logger.error(f"[Superannuation] Error reading monthly statements: {e}")

        # Compute XIRR
        term_dt = date(2026, 9, 30)
        try:
            term_dt = datetime.strptime(final_as_of_date, "%d-%b-%Y").date()
        except Exception:
            try:
                term_dt = datetime.strptime(final_as_of_date, "%d-%B-%Y").date()
            except Exception:
                pass

        full_cfs = list(monthly_cashflows) + [(term_dt, final_closing_val)]
        fund_xirr = calculate_xirr(full_cfs)

        result = {
            "trust_name": "Employees' Superannuation Fund",
            "fund_manager": f"{fund_mgr} (Policy #{policy_no})",
            "policy_no": policy_no,
            "membership_id": membership_id,
            "employee_no": emp_no,
            "employee_name": emp_name,
            "base_branch": base_branch,
            "doj": doj,
            "as_of_date": final_as_of_date,
            "closing_balance": round(final_closing_val, 2),
            "total_invested": round(tot_contributions, 2),
            "total_interest_earned": round(tot_interest, 2),
            "provisional_interest": round(provisional_interest, 2),
            "fund_xirr": fund_xirr,
            "yearly_records": yearly_records,
            "current_fy_monthly": current_fy_monthly,
            "total_cashflow_events": len(full_cfs),
        }

        self.cached_details = result
        return result

    def get_detailed_summary(self) -> Dict[str, Any]:
        return self.get_details(force_reload=True)
