from abc import ABC, abstractmethod
from typing import List, Optional
from modules.models import CanonicalHolding, BrokerSource, SourceStatus


class BaseBrokerConnector(ABC):
    """Abstract base class for all broker and RTA connectors."""

    def __init__(self, source: BrokerSource):
        self.source = source
        self.last_status: str = "disconnected"
        self.last_error: Optional[str] = None
        self.statement_date: Optional[str] = None
        self.age_days: Optional[int] = None
        self.last_holdings_count: int = 0
        self.last_synced_at: Optional[str] = None

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if required API keys / credentials exist in environment."""
        pass

    @abstractmethod
    def fetch_holdings(self) -> List[CanonicalHolding]:
        """Dynamically fetch holdings from broker and return standardized CanonicalHoldings."""
        pass

    def get_status(self) -> SourceStatus:
        """Get the current health and synchronization status of the connector."""
        is_healthy = (self.last_status == "connected")
        if self.age_days is not None and self.age_days > 3:
            is_healthy = False
        status_val = self.last_status
        if not is_healthy and self.last_status not in ("disconnected", "cached"):
            status_val = "error"
        return SourceStatus(
            source=self.source.value,
            status=status_val,
            is_healthy=is_healthy,
            holdings_count=self.last_holdings_count,
            message=self.last_error or (f"Connected ({self.last_holdings_count} holdings)" if is_healthy else "Disconnected"),
            statement_date=self.statement_date,
            age_days=self.age_days,
            last_synced_at=self.last_synced_at,
        )
