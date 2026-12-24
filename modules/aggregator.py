from typing import List, Optional
from datetime import datetime, timezone
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info
from modules.models import CanonicalHolding, AggregatedPortfolio, BrokerSource, SourceStatus
from modules.connectors.base import BaseBrokerConnector


class PortfolioAggregator:
    """Aggregates holdings across all connected brokers and accounts."""

    def __init__(self, connectors: List[BaseBrokerConnector], member_names: Optional[List[str]] = None, tenant_id: Optional[str] = None):
        self.connectors = connectors
        self.tenant_id = tenant_id
        self.member_names = [m.strip() for m in (member_names or []) if m and m.strip()]

    def sync_all(self) -> AggregatedPortfolio:
        """Run synchronization across all configured connectors."""
        all_holdings: List[CanonicalHolding] = []
        active_sources: List[BrokerSource] = []
        source_statuses: List[SourceStatus] = []

        for connector in self.connectors:
            source_name = connector.source.value
            if not connector.is_configured():
                logger.debug(f"Connector {source_name} is not configured.")
                source_statuses.append(SourceStatus(
                    source=source_name,
                    status="disconnected",
                    is_healthy=False,
                    holdings_count=0,
                    message=f"{source_name} credentials not configured in .env",
                    last_synced_at=datetime.utcnow().isoformat(),
                ))
                continue

            try:
                holdings = connector.fetch_holdings()
                all_holdings.extend(holdings)

                status_obj = connector.get_status()
                source_statuses.append(status_obj)

                if status_obj.is_healthy or status_obj.status == "cached":
                    active_sources.append(connector.source)

            except Exception as e:
                logger.error(f"Failed to sync {source_name}: {e}")
                source_statuses.append(SourceStatus(
                    source=source_name,
                    status="error",
                    is_healthy=False,
                    holdings_count=0,
                    message=f"Sync failure: {str(e)}",
                    last_synced_at=datetime.utcnow().isoformat(),
                ))

        from modules.categorizer import categorize_holding
        all_holdings = [categorize_holding(h) for h in all_holdings]

        # Enrich holdings with XIRR calculation
        portfolio_xirr = None
        try:
            from modules.xirr import enrich_portfolio_with_xirr
            dhan_conn = next((c for c in self.connectors if c.source == BrokerSource.DHAN), None)
            ind_conn = next((c for c in self.connectors if c.source == BrokerSource.INDMONEY), None)
            all_holdings, portfolio_xirr = enrich_portfolio_with_xirr(
                all_holdings,
                tenant_id=self.tenant_id,
                dhan_connector=dhan_conn,
                indmoney_connector=ind_conn,
            )
        except Exception as e:
            logger.error(f"Error enriching portfolio with XIRR: {e}")

        # Compute portfolio aggregations
        total_invested = sum(h.invested_value for h in all_holdings)
        total_current_val = sum(h.current_value_inr for h in all_holdings)
        total_pnl = total_current_val - total_invested
        total_pnl_pct = (total_pnl / total_invested * 100.0) if total_invested > 0 else 0.0

        # Compute family member breakdown dynamically from configured members + observed owners
        ordered_members: List[str] = list(self.member_names)
        seen_lower = {m.lower() for m in ordered_members}
        for h in all_holdings:
            owner_name = (getattr(h, "owner", None) or "Primary").strip() or "Primary"
            if owner_name.lower() not in seen_lower:
                seen_lower.add(owner_name.lower())
                ordered_members.append(owner_name)

        family_summary = {}
        for member in ordered_members:
            m_holdings = [
                h for h in all_holdings
                if ((getattr(h, "owner", None) or "Primary").strip() or "Primary").lower() == member.lower()
            ]
            m_inv = sum(h.invested_value for h in m_holdings)
            m_val = sum(h.current_value_inr for h in m_holdings)
            m_pnl = m_val - m_inv
            m_pnl_pct = (m_pnl / m_inv * 100.0) if m_inv > 0 else 0.0
            family_summary[member] = {
                "owner": member,
                "holdings_count": len(m_holdings),
                "invested_value_inr": round(m_inv, 2),
                "current_value_inr": round(m_val, 2),
                "unrealized_pnl_inr": round(m_pnl, 2),
                "pnl_percentage": round(m_pnl_pct, 2),
                "share_percentage": round((m_val / total_current_val * 100.0) if total_current_val > 0 else 0.0, 2),
            }

        return AggregatedPortfolio(
            total_invested_inr=round(total_invested, 2),
            total_current_value_inr=round(total_current_val, 2),
            total_unrealized_pnl_inr=round(total_pnl, 2),
            total_pnl_percentage=round(total_pnl_pct, 2),
            portfolio_xirr_percentage=portfolio_xirr,
            active_sources=active_sources,
            source_statuses=source_statuses,
            holdings=all_holdings,
            family_summary=family_summary,
        )
