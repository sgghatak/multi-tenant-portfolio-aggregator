from typing import List, Dict, Any
from modules.models import AggregatedPortfolio, CanonicalHolding


def filter_portfolio_for_user(portfolio: AggregatedPortfolio, allowed_owners: List[str]) -> AggregatedPortfolio:
    """
    Filter AggregatedPortfolio according to the user's RBAC allowed_owners.
    - If allowed_owners contains "*", returns the complete portfolio untouched.
    - Otherwise, filters holdings and recalculates totals and summary strictly
      for the user's authorized family member name(s).
    """
    if not portfolio:
        return portfolio

    # Super admin wildcard: returns full portfolio
    if "*" in allowed_owners:
        return portfolio

    # Normalize allowed owners to lowercase for case-insensitive matching
    allowed_set = {owner.lower().strip() for owner in allowed_owners}

    filtered_holdings: List[CanonicalHolding] = [
        h for h in portfolio.holdings
        if (h.owner or "").lower().strip() in allowed_set
    ]

    total_invested = sum(h.invested_value for h in filtered_holdings)
    total_current = sum(h.current_value_inr or h.current_value for h in filtered_holdings)
    total_pnl = total_current - total_invested
    pnl_pct = (total_pnl / total_invested * 100.0) if total_invested > 0 else 0.0

    # Scoped family summary
    scoped_family_summary = None
    if portfolio.family_summary:
        scoped_family_summary = {}
        for member_name, summary_data in portfolio.family_summary.items():
            if member_name.lower().strip() in allowed_set:
                scoped_family_summary[member_name] = summary_data

    # Filter active sources and source_statuses to only those present in the member's holdings
    member_sources = list({h.source for h in filtered_holdings})
    allowed_src_keys = {str(getattr(s, "value", s)).upper() for s in member_sources}
    filtered_source_statuses = [
        st for st in (portfolio.source_statuses or [])
        if str(getattr(st, "source", st.get("source") if isinstance(st, dict) else "")).upper() in allowed_src_keys
    ]

    # Return a cloned, filtered AggregatedPortfolio
    return AggregatedPortfolio(
        timestamp=portfolio.timestamp,
        total_invested_inr=round(total_invested, 2),
        total_current_value_inr=round(total_current, 2),
        total_unrealized_pnl_inr=round(total_pnl, 2),
        total_pnl_percentage=round(pnl_pct, 2),
        portfolio_xirr_percentage=None,  # Or member-level XIRR if computed
        active_sources=member_sources,
        source_statuses=filtered_source_statuses,
        holdings=filtered_holdings,
        family_summary=scoped_family_summary,
    )
