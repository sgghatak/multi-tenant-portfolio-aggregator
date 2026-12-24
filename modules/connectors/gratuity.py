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

DEFAULT_GRATUITY_FILE = Path(__file__).resolve().parent.parent.parent / "data" / "gratuity.json"


class GratuityConnector(BaseBrokerConnector):
    """Connector for Statutory Defined-Benefit Gratuity."""

    def __init__(
        self,
        *,
        tenant_id: Optional[str] = None,
        member_id: Optional[str] = None,
        owner: str = "Primary",
        initial_payload: Optional[Dict[str, Any]] = None,
        data_file: Optional[Path] = None,
    ):
        super().__init__(source=BrokerSource.GRATUITY)
        self.tenant_id = tenant_id
        self.member_id = member_id
        self.owner = owner or "Primary"
        self.data_file = data_file or (None if tenant_id else DEFAULT_GRATUITY_FILE)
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

        if self.tenant_id:
            if not force_reload and self._db_payload is not None:
                self.cached_details = dict(self._db_payload)
                return self.cached_details
            from modules.tenant_context import get_tenant_manual_assets

            rows = get_tenant_manual_assets(self.tenant_id, source_type="GRATUITY")
            if rows:
                self._db_payload = dict(rows[0]["payload"])
                self.member_id = rows[0]["member_id"]
                self.owner = rows[0]["owner"]
                self.cached_details = dict(self._db_payload)
                return self.cached_details
            return dict(self._db_payload) if self._db_payload else {}

        if not self.data_file or not self.data_file.exists():
            return {}

        try:
            with open(self.data_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.cached_details = data
            return data
        except Exception as e:
            logger.error(f"[Gratuity] Error reading {self.data_file}: {e}")
            return {}

    def fetch_holdings(self) -> List[CanonicalHolding]:
        details = self.get_details(force_reload=True)
        if not details or not details.get("enabled", True):
            self.last_status = "idle"
            return []

        cur_val = float(details.get("current_value", 0.0))
        inv_val = float(details.get("invested_value", cur_val))
        pnl = round(cur_val - inv_val, 2)
        pnl_pct = round((pnl / inv_val * 100.0) if inv_val > 0 else 0.0, 2)
        org_name = details.get("organization", "Employer Gratuity Trust")
        emp_no = details.get("employee_no")
        src_acct = f"{org_name} (Emp #{emp_no})" if emp_no else org_name

        holding = CanonicalHolding(
            holding_id=details.get("holding_id", "GRATUITY:EMPLOYER:DEFAULT"),
            source=BrokerSource.GRATUITY,
            source_account=src_acct,
            owner=details.get("owner", self.owner),
            asset_class=AssetClass.DEBT,
            symbol=details.get("symbol", "GRATUITY_STATUTORY"),
            isin=None,
            name=details.get("name", "Statutory Gratuity Benefit"),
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
            amc=org_name,
            sub_category=details.get("sub_category", "Defined Benefit Retiral (Statutory Gratuity)"),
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

    def update_amount(self, new_val: float) -> Dict[str, Any]:
        details = self.get_details(force_reload=True) or {}
        details["current_value"] = float(new_val)
        details["invested_value"] = float(new_val)
        details["as_of_date"] = datetime.now().strftime("%d-%b-%Y")

        if self.tenant_id and self.member_id:
            from modules.tenant_context import upsert_tenant_manual_asset

            upsert_tenant_manual_asset(self.tenant_id, self.member_id, "GRATUITY", details, label="Statutory Gratuity")
            self._db_payload = dict(details)
        elif self.data_file:
            self.data_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.data_file, "w", encoding="utf-8") as f:
                json.dump(details, f, indent=2)

        self.cached_details = details
        self.fetch_holdings()
        logger.success(f"[Gratuity] Updated gratuity valuation to ₹{new_val:,.2f}")
        return details
