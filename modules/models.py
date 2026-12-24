import math
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, model_validator


def finite_float(val: Any, positive: bool = False) -> Optional[float]:
    """Return float(val) if finite (and > 0 when positive=True), else None."""
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    if positive and num <= 0:
        return None
    return num


def sanitize_json_floats(obj: Any) -> Any:
    """Recursively replace NaN/Inf floats with None so JSON serialization cannot fail."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: sanitize_json_floats(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_json_floats(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(sanitize_json_floats(v) for v in obj)
    return obj


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat()


class AssetClass(str, Enum):
    EQUITY = "EQUITY"
    ETF = "ETF"
    REIT_INVIT = "REIT_INVIT"
    COMMODITIES = "COMMODITIES"
    DOMESTIC_MF = "DOMESTIC_MF"
    INTERNATIONAL_MF = "INTERNATIONAL_MF"
    NPS = "NPS"
    DEBT = "DEBT"
    OTHER = "OTHER"


class BrokerSource(str, Enum):
    DHAN = "DHAN"
    ZERODHA = "ZERODHA"
    CAMS = "CAMS"
    KFINTECH = "KFINTECH"
    INDMONEY = "INDMONEY"
    NPS = "NPS"
    EPF = "EPF"
    SUPERANNUATION = "SUPERANNUATION"
    PPF = "PPF"
    GRATUITY = "GRATUITY"
    INSURANCE = "INSURANCE"
    CASH = "CASH"
    MANUAL = "MANUAL"
    PAASA = "PAASA"


class CanonicalHolding(BaseModel):
    """Standardized representation of an individual asset holding across any broker."""
    holding_id: str = Field(description="Unique composite ID: {source}:{symbol}:{isin}")
    source: BrokerSource
    source_account: Optional[str] = "Primary"
    owner: str = Field(default="Primary", description="Portfolio owner / household member display name")
    asset_class: AssetClass = AssetClass.EQUITY
    symbol: str
    isin: Optional[str] = None
    name: str
    quantity: float
    average_price: float
    currency: str = "INR"
    current_price: float = 0.0
    previous_close: Optional[float] = None
    day_change: Optional[float] = None
    day_change_percentage: Optional[float] = None
    invested_value: float = 0.0
    current_value: float = 0.0
    unrealized_pnl: float = 0.0
    pnl_percentage: float = 0.0
    forex_rate: float = 1.0
    current_value_inr: float = 0.0
    amc: Optional[str] = None
    sub_category: Optional[str] = None
    xirr_percentage: Optional[float] = None
    statement_quantity: Optional[float] = None
    is_quantity_overridden: Optional[bool] = False
    nav_date: Optional[str] = None
    total_payout_inr: Optional[float] = None
    invested_value_usd: Optional[float] = None
    current_value_usd: Optional[float] = None
    unrealized_pnl_usd: Optional[float] = None
    last_synced_at: str = Field(default_factory=_utc_now_iso)

    @model_validator(mode="before")
    @classmethod
    def _sanitize_non_finite_floats(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        optional_float_fields = (
            "previous_close",
            "day_change",
            "day_change_percentage",
            "xirr_percentage",
            "statement_quantity",
            "total_payout_inr",
            "invested_value_usd",
            "current_value_usd",
            "unrealized_pnl_usd",
        )
        required_float_defaults = {
            "quantity": 0.0,
            "average_price": 0.0,
            "current_price": 0.0,
            "invested_value": 0.0,
            "current_value": 0.0,
            "unrealized_pnl": 0.0,
            "pnl_percentage": 0.0,
            "forex_rate": 1.0,
            "current_value_inr": 0.0,
        }
        cleaned = dict(data)
        for field in optional_float_fields:
            if field in cleaned and isinstance(cleaned[field], float) and not math.isfinite(cleaned[field]):
                cleaned[field] = None
        for field, default_val in required_float_defaults.items():
            if field in cleaned and isinstance(cleaned[field], float) and not math.isfinite(cleaned[field]):
                cleaned[field] = default_val
        return cleaned


class SourceStatus(BaseModel):
    source: str
    status: str = "disconnected"  # "connected", "error", "stale", "disconnected"
    is_healthy: bool = False
    holdings_count: int = 0
    message: Optional[str] = None
    statement_date: Optional[str] = None
    age_days: Optional[int] = None
    last_synced_at: Optional[str] = None


class AggregatedPortfolio(BaseModel):
    """Aggregated portfolio summary across all connected accounts."""
    timestamp: str = Field(default_factory=_utc_now_iso)
    total_invested_inr: float = 0.0
    total_current_value_inr: float = 0.0
    total_unrealized_pnl_inr: float = 0.0
    total_pnl_percentage: float = 0.0
    portfolio_xirr_percentage: Optional[float] = None
    active_sources: List[BrokerSource] = []
    source_statuses: List[SourceStatus] = []
    holdings: List[CanonicalHolding] = []
    family_summary: Optional[Dict[str, Any]] = None

    def model_dump(self, *args, **kwargs) -> Dict[str, Any]:
        return sanitize_json_floats(super().model_dump(*args, **kwargs))
