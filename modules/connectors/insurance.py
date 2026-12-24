import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from loguru import logger
except ImportError:
    import logging

    logger = logging.getLogger(__name__)
    logger.success = logger.info  # type: ignore[attr-defined]

from modules.connectors.base import BaseBrokerConnector
from modules.models import AssetClass, BrokerSource, CanonicalHolding

DEFAULT_INSURANCE_FILE = Path(__file__).resolve().parent.parent.parent / "data" / "insurance.json"


class InsuranceConnector(BaseBrokerConnector):
    """Connector for Dynamic Life Insurance Policies."""

    def __init__(
        self,
        *,
        tenant_id: Optional[str] = None,
        member_id: Optional[str] = None,
        owner: str = "Primary",
        initial_payload: Optional[Dict[str, Any]] = None,
        data_file: Optional[Path] = None,
    ):
        super().__init__(source=BrokerSource.INSURANCE)
        self.tenant_id = tenant_id
        self.member_id = member_id
        self.owner = owner or "Primary"
        self.data_file = data_file or (None if tenant_id else DEFAULT_INSURANCE_FILE)
        self._db_payload: Optional[Dict[str, Any]] = dict(initial_payload) if initial_payload else None
        self.cached_holding: Optional[CanonicalHolding] = None
        self.cached_details: Optional[Dict[str, Any]] = None

    def is_configured(self) -> bool:
        if self._db_payload is not None:
            return bool(self._db_payload)
        return bool(self.data_file and self.data_file.exists())

    def get_details(self, force_reload: bool = False) -> Dict[str, Any]:
        if self.cached_details and not force_reload:
            return self.cached_details

        data: Optional[Dict[str, Any]] = None
        if self.tenant_id:
            if not force_reload and self._db_payload is not None:
                data = dict(self._db_payload)
            else:
                from modules.tenant_context import get_tenant_manual_assets

                rows = get_tenant_manual_assets(self.tenant_id, source_type="INSURANCE")
                if rows:
                    self._db_payload = dict(rows[0]["payload"])
                    self.member_id = rows[0]["member_id"]
                    self.owner = rows[0]["owner"]
                    data = dict(self._db_payload)
                elif self._db_payload is not None:
                    data = dict(self._db_payload)
        elif self.data_file and self.data_file.exists():
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as e:
                logger.error(f"[Insurance] Error reading {self.data_file}: {e}")
                return {}

        if not data:
            return {}

        baseline_amt = float(data.get("baseline_amount", 0.0))
        baseline_dt_str = data.get("baseline_date", datetime.now().strftime("%Y-%m-%d"))
        annual_rate = float(data.get("annual_rate", 0.0))

        try:
            base_dt = datetime.strptime(baseline_dt_str, "%Y-%m-%d").date()
            days_elapsed = max(0, (datetime.now().date() - base_dt).days)
        except Exception:
            days_elapsed = 0

        if annual_rate > 0 and days_elapsed > 0:
            growth_factor = (1.0 + (annual_rate / 100.0) / 365.0) ** days_elapsed
            current_val = round(baseline_amt * growth_factor, 2)
        else:
            current_val = round(baseline_amt, 2)

        inv_val = float(data.get("invested_amount", baseline_amt))
        accrued_growth = round(current_val - baseline_amt, 2)
        total_gain = round(current_val - inv_val, 2)
        total_gain_pct = round((total_gain / inv_val * 100.0) if inv_val > 0 else 0.0, 2)

        data["computed_current_value"] = current_val
        data["computed_invested_value"] = inv_val
        data["days_elapsed"] = days_elapsed
        data["accrued_growth"] = accrued_growth
        data["total_gain"] = total_gain
        data["total_gain_pct"] = total_gain_pct
        data["as_of_date"] = datetime.now().strftime("%d-%b-%Y")

        self.cached_details = data
        return data

    def fetch_holdings(self) -> List[CanonicalHolding]:
        details = self.get_details(force_reload=True)
        if not details or not details.get("enabled", True):
            self.last_status = "idle"
            return []

        cur_val = float(details.get("computed_current_value", details.get("baseline_amount", 0.0)))
        inv_val = float(details.get("computed_invested_value", details.get("invested_amount", 0.0)))
        pnl = float(details.get("total_gain", round(cur_val - inv_val, 2)))
        pnl_pct = float(details.get("total_gain_pct", 0.0))
        provider = details.get("provider", "Insurance Provider")

        holding = CanonicalHolding(
            holding_id=details.get("holding_id", "INSURANCE:POLICIES:CONSOLIDATED"),
            source=BrokerSource.INSURANCE,
            source_account=provider,
            owner=details.get("owner", self.owner),
            asset_class=AssetClass.DEBT,
            symbol=details.get("symbol", "INSURANCE_PORTFOLIO"),
            isin=None,
            name=details.get("name", f"Life Insurance Policies ({provider})"),
            quantity=cur_val,
            average_price=1.0,
            currency="INR",
            current_price=1.0,
            invested_value=inv_val,
            current_value=cur_val,
            unrealized_pnl=pnl,
            pnl_percentage=pnl_pct,
            forex_rate=1.0,
            current_value_inr=cur_val,
            amc=provider,
            sub_category=f"Fixed Income - Insurance ({provider})",
            xirr_percentage=None,
            statement_quantity=cur_val,
            is_quantity_overridden=False,
            nav_date=details.get("as_of_date", datetime.now().strftime("%d-%b-%Y")),
            total_payout_inr=0.0,
        )

        self.cached_holding = holding
        self.last_status = "connected"
        self.last_error = None
        return [holding]

    def update_config(
        self,
        new_amount: float,
        annual_rate: float,
        invested_amount: Optional[float] = None,
        provider: Optional[str] = None,
        name: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        details = self.get_details(force_reload=True) or {}
        details["baseline_amount"] = float(new_amount)
        details["baseline_date"] = datetime.now().strftime("%Y-%m-%d")
        details["annual_rate"] = float(annual_rate)
        if invested_amount is not None:
            details["invested_amount"] = float(invested_amount)
        if provider:
            details["provider"] = provider
        if name:
            details["name"] = name
        if notes:
            details["notes"] = notes

        if self.tenant_id and self.member_id:
            from modules.tenant_context import upsert_tenant_manual_asset

            upsert_tenant_manual_asset(self.tenant_id, self.member_id, "INSURANCE", details, label="Insurance Policies")
            self._db_payload = dict(details)
        elif self.data_file:
            self.data_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.data_file, "w", encoding="utf-8") as f:
                json.dump(details, f, indent=2)

        self.cached_details = None
        updated = self.get_details(force_reload=True)
        self.fetch_holdings()
        logger.success(f"[Insurance] Updated insurance baseline to ₹{new_amount:,.2f} @ {annual_rate}%")
        return updated
