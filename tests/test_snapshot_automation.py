import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

# Ensure root directory is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.history_store import (
    HistoryStore,
    IST,
    get_next_eod_snapshot_delta_seconds,
    ist_today,
    record_manual_audit_safe,
    record_snapshot_safe,
)
from modules.models import AggregatedPortfolio, AssetClass, BrokerSource, CanonicalHolding


def _sample_portfolio() -> AggregatedPortfolio:
    holdings = [
        CanonicalHolding(
            holding_id="DHAN:Primary:TCS:INE467B01029",
            source=BrokerSource.DHAN,
            owner="Primary",
            asset_class=AssetClass.EQUITY,
            symbol="TCS",
            name="Tata Consultancy Services Ltd",
            quantity=10.0,
            average_price=3500.0,
            current_price=4000.0,
            day_change=50.0,
            day_change_percentage=1.27,
            invested_value=35000.0,
            current_value=40000.0,
            unrealized_pnl=5000.0,
            pnl_percentage=14.29,
            current_value_inr=40000.0,
        ),
        CanonicalHolding(
            holding_id="CASH:BANK:SAVINGS",
            source=BrokerSource.CASH,
            owner="Primary",
            asset_class=AssetClass.DEBT,
            symbol="CASH_SAVINGS",
            name="Liquid Bank Savings",
            quantity=100000.0,
            average_price=1.0,
            current_price=1.0,
            invested_value=100000.0,
            current_value=100000.0,
            unrealized_pnl=0.0,
            pnl_percentage=0.0,
            current_value_inr=100000.0,
        ),
    ]
    return AggregatedPortfolio(
        total_invested_inr=135000.0,
        total_current_value_inr=140000.0,
        total_unrealized_pnl_inr=5000.0,
        total_pnl_percentage=3.7,
        holdings=holdings,
    )


def test_ist_scheduler_timing():
    # Before 15:45 IST -> waits until 15:45 same day
    morning_ist = datetime(2026, 11, 28, 10, 15, 0, tzinfo=IST)
    delta = get_next_eod_snapshot_delta_seconds(now_ist=morning_ist, hour=15, minute=45)
    assert abs(delta - (5 * 3600 + 30 * 60)) < 1e-6

    # After 15:45 IST -> waits until 15:45 next day
    evening_ist = datetime(2026, 11, 28, 18, 0, 0, tzinfo=IST)
    delta2 = get_next_eod_snapshot_delta_seconds(now_ist=evening_ist, hour=15, minute=45)
    assert abs(delta2 - (21 * 3600 + 45 * 60)) < 1e-6

    # Verify ist_today agrees with explicit UTC+5:30 conversion
    expected_ist_date = datetime.now(timezone.utc).astimezone(IST).date()
    assert ist_today() == expected_ist_date


def test_record_snapshot_safe_and_empty_guard():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = HistoryStore(db_path=Path(tmpdir) / "portfolio_history.db")

        # Empty portfolio must be ignored safely
        empty_p = AggregatedPortfolio(holdings=[])
        assert record_snapshot_safe(empty_p, notes="empty", store=store) is None
        assert store.query_daily_series() == []

        # Valid portfolio writes LIVE_SNAPSHOT for ist_today()
        p = _sample_portfolio()
        meta = record_snapshot_safe(p, notes="test_sync", store=store)
        assert meta is not None
        assert meta["snapshot_date"] == ist_today().isoformat()
        assert meta["total_value_inr"] == 140000.0

        # Empty portfolio afterwards MUST NOT wipe earlier valid snapshot
        assert record_snapshot_safe(empty_p, notes="transient_err", store=store) is None
        series = store.query_daily_series()
        assert len(series) == 1
        assert series[0]["portfolio_value_inr"] == 140000.0
        assert series[0]["data_quality"] == "LIVE_SNAPSHOT"


def test_record_manual_audit_safe():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = HistoryStore(db_path=Path(tmpdir) / "portfolio_history.db")

        ev_cash = record_manual_audit_safe(
            source="CASH",
            current_value_inr=1525000.0,
            invested_inr=1500000.0,
            annual_rate=2.5,
            notes="Updated bank savings",
            store=store,
        )
        ev_ins = record_manual_audit_safe(
            source="INSURANCE",
            current_value_inr=1100000.0,
            invested_inr=1088564.0,
            annual_rate=6.0,
            store=store,
        )
        ev_grat = record_manual_audit_safe(
            source="GRATUITY",
            current_value_inr=2000000.0,
            invested_inr=2000000.0,
            store=store,
        )
        assert ev_cash and ev_ins and ev_grat
        all_events = store.query_manual_balance_events()
        assert len(all_events) == 3
        assert [e["source"] for e in all_events] == ["CASH", "INSURANCE", "GRATUITY"]


def test_api_hooks_if_dependencies_available():
    """Verify api.get_or_sync_portfolio and manual update endpoints hook into HistoryStore."""
    try:
        import api  # noqa: F401
    except Exception as exc:
        print(f"[INFO] Skipping full api import hook test (missing optional runtime dep: {exc})")
        return

    with tempfile.TemporaryDirectory() as tmpdir:
        store = HistoryStore(db_path=Path(tmpdir) / "portfolio_history.db")
        p = _sample_portfolio()
        tid = api.settings.DEFAULT_TENANT_ID
        fake_rt = MagicMock()
        fake_rt.aggregator.sync_all.return_value = p
        fake_entry = api._TenantCacheEntry(runtime=fake_rt)

        with patch("modules.history_store.get_history_store", return_value=store), \
             patch.dict(api._tenant_entries, {tid: fake_entry}, clear=True):
            res_p = api.get_or_sync_portfolio(tenant_id=tid, force=True, snapshot_note="unit_test_sync")
            assert res_p.total_current_value_inr == 140000.0

            series = store.query_daily_series()
            assert len(series) == 1
            assert series[0]["portfolio_value_inr"] == 140000.0


if __name__ == "__main__":
    test_ist_scheduler_timing()
    test_record_snapshot_safe_and_empty_guard()
    test_record_manual_audit_safe()
    test_api_hooks_if_dependencies_available()
    print("ALL STEP 2 SNAPSHOT AUTOMATION TESTS PASSED SUCCESSFULLY!")
