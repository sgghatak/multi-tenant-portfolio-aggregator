import sys
import tempfile
from datetime import date
from pathlib import Path

# Ensure root directory is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.categorizer import STRICT_8_CATEGORIES, map_to_strict_category
from modules.history_store import HistoryStore, _resolve_db_config
from modules.models import AggregatedPortfolio, AssetClass, BrokerSource, CanonicalHolding


def _make_holding(
    holding_id: str,
    source: BrokerSource,
    owner: str,
    symbol: str,
    name: str,
    asset_class: AssetClass,
    invested: float,
    current_inr: float,
    currency: str = "INR",
    forex_rate: float = 1.0,
    quantity: float = 10.0,
    day_change: float | None = None,
    day_change_pct: float | None = None,
    sub_category: str | None = None,
) -> CanonicalHolding:
    return CanonicalHolding(
        holding_id=holding_id,
        source=source,
        owner=owner,
        asset_class=asset_class,
        symbol=symbol,
        name=name,
        quantity=quantity,
        average_price=invested / quantity if quantity else 0.0,
        currency=currency,
        current_price=(current_inr / forex_rate) / quantity if quantity else 0.0,
        day_change=day_change,
        day_change_percentage=day_change_pct,
        invested_value=invested,
        current_value=current_inr / forex_rate,
        unrealized_pnl=current_inr - invested,
        pnl_percentage=((current_inr - invested) / invested * 100.0) if invested else 0.0,
        forex_rate=forex_rate,
        current_value_inr=current_inr,
        sub_category=sub_category,
    )


def test_strict_8_category_mapper():
    cases = [
        (_make_holding("DHAN:TCS", BrokerSource.DHAN, "Primary", "TCS", "TCS Ltd", AssetClass.EQUITY, 100, 120), "India Equity"),
        (_make_holding("CAMS:PPFCF", BrokerSource.CAMS, "Primary", "PPFCF", "Parag Parikh Flexi Cap", AssetClass.DOMESTIC_MF, 100, 120), "India Equity"),
        (_make_holding("NPS:E", BrokerSource.NPS, "Primary", "SM008001", "HDFC NPS Scheme E Tier I", AssetClass.NPS, 100, 120), "India Equity"),
        (_make_holding("NPS:C", BrokerSource.NPS, "Primary", "SM008002", "HDFC NPS Scheme C Tier I", AssetClass.NPS, 100, 120), "Debt"),
        (_make_holding("EPF:TCS", BrokerSource.EPF, "Primary", "EPF_TCS", "TCS EPF", AssetClass.DEBT, 100, 120), "Debt"),
        (_make_holding("CASH:BANK:SAVINGS", BrokerSource.CASH, "Primary", "CASH_SAVINGS", "Liquid Bank Savings", AssetClass.DEBT, 100, 100), "Cash & Bank Balance"),
        (_make_holding("IND:WALLET", BrokerSource.INDMONEY, "Primary", "INDMONEY_USD_WALLET", "INDmoney USD Wallet", AssetClass.DEBT, 100, 100, currency="USD", forex_rate=90.0), "Cash & Bank Balance"),
        (_make_holding("IND:NVDA", BrokerSource.INDMONEY, "Primary", "NVDA", "NVIDIA Corp", AssetClass.EQUITY, 100, 150, currency="USD", forex_rate=90.0), "Foreign Equity"),
        (_make_holding("PAASA:LGQM", BrokerSource.PAASA, "Primary", "LGQM", "L&G Quality Equity UCITS ETF", AssetClass.ETF, 100, 130, currency="EUR", forex_rate=100.0), "Foreign Equity"),
        (_make_holding("CAMS:PGIMREIT", BrokerSource.CAMS, "Primary", "PGIM_REIT", "PGIM India Global Equity Real Estate FoF", AssetClass.INTERNATIONAL_MF, 100, 110), "Foreign REIT"),
        (_make_holding("DHAN:EMBASSY", BrokerSource.DHAN, "Member2", "EMBASSY", "Embassy Office Parks REIT", AssetClass.REIT_INVIT, 100, 115), "India REIT"),
        (_make_holding("DHAN:PGINVIT", BrokerSource.DHAN, "Dependent", "PGINVIT", "PowerGrid Infrastructure InvIT", AssetClass.REIT_INVIT, 100, 112), "India InvIT"),
        (_make_holding("DHAN:SGB", BrokerSource.DHAN, "Member3", "SGBMAY28", "Sovereign Gold Bond", AssetClass.COMMODITIES, 100, 200), "Commodities"),
    ]
    seen_cats = set()
    for holding, expected in cases:
        actual = map_to_strict_category(holding)
        assert actual == expected, f"Expected {expected} for {holding.symbol}, got {actual}"
        seen_cats.add(actual)

    assert seen_cats == {c["name"] for c in STRICT_8_CATEGORIES}

    # Verify dict input parity
    assert map_to_strict_category({"source": "DHAN", "symbol": "MINDSPACE", "asset_class": "REIT_INVIT", "name": "Mindspace REIT"}) == "India REIT"

    # Verify UCITS Property ETF (DPYA on Paasa & LSE~DPYA on INDmoney) classifies as Foreign REIT
    paasa_dpya = _make_holding(
        "PAASA:DPYA:IE00BFM6T921",
        BrokerSource.PAASA,
        "Primary",
        "DPYA",
        "ISH DVL MKT PRPTY YLD USD A",
        AssetClass.ETF,
        12261.25,
        11813.25,
        currency="USD",
        forex_rate=92.94,
        sub_category="International UCITS ETF (Paasa / IBKR)",
    )
    indmoney_dpya = _make_holding(
        "INDMONEY:LSE~DPYA",
        BrokerSource.INDMONEY,
        "Primary",
        "LSE~DPYA",
        "iShares Developed Markets Property Yield UCITS ETF",
        AssetClass.ETF,
        9476.52,
        9454.21,
        currency="USD",
        forex_rate=92.98,
        sub_category="International UCITS ETF (LSE / INDmoney)",
    )
    paasa_wallet = _make_holding(
        "PAASA:PAASA_USD_WALLET:CASH",
        BrokerSource.PAASA,
        "Primary",
        "PAASA_USD_WALLET",
        "Paasa IBKR Cash Wallet",
        AssetClass.DEBT,
        743.20,
        743.20,
        currency="USD",
        forex_rate=92.90,
        sub_category="Cash & Liquid Reserves (£6.10 GBP)",
    )
    assert map_to_strict_category(paasa_dpya) == "Foreign REIT"
    assert map_to_strict_category(indmoney_dpya) == "Foreign REIT"
    assert map_to_strict_category(paasa_wallet) == "Cash & Bank Balance"


def test_db_url_resolution():
    assert _resolve_db_config(database_url="") == ("sqlite", str(_resolve_db_config()[1]))
    assert _resolve_db_config(database_url="sqlite:///tmp/test.db") == ("sqlite", "tmp/test.db")
    assert _resolve_db_config(database_url="postgresql://u:p@postgres:5432/db") == ("postgres", "postgresql://u:p@postgres:5432/db")
    assert _resolve_db_config(database_url="postgresql+psycopg://u:p@postgres:5432/db") == ("postgres", "postgresql://u:p@postgres:5432/db")


def test_snapshot_upsert_slicing_and_backfill_protection():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "portfolio_history.db"
        store = HistoryStore(db_path=db_file)

        # Day 1: Reconstructed history
        res_bf = store.upsert_reconstructed_rows([
            {
                "snapshot_date": "2026-11-26",
                "owner": "Primary",
                "source": "DHAN",
                "category_8": "India Equity",
                "invested_inr": 100000.0,
                "current_value_inr": 120000.0,
                "net_cashflow_inr": 0.0,
                "holdings_count": 3,
            },
            {
                "snapshot_date": "2026-11-26",
                "owner": "Primary",
                "source": "EPF",
                "category_8": "Debt",
                "invested_inr": 50000.0,
                "current_value_inr": 60000.0,
                "net_cashflow_inr": 0.0,
                "holdings_count": 1,
            },
            {
                "snapshot_date": "2026-11-27",
                "owner": "Primary",
                "source": "DHAN",
                "category_8": "India Equity",
                "invested_inr": 100000.0,
                "current_value_inr": 122000.0,
            },
        ])
        assert res_bf["rows_written"] == 3

        # Day 2 (2026-11-27): LIVE_SNAPSHOT supersedes RECONSTRUCTED on 2026-11-27
        h_primary_eq = _make_holding(
            "DHAN:TCS", BrokerSource.DHAN, "Primary", "TCS", "TCS Ltd",
            AssetClass.EQUITY, 100000.0, 125000.0, quantity=10.0, day_change=50.0,
        )
        h_primary_us = _make_holding(
            "INDMONEY:NVDA", BrokerSource.INDMONEY, "Primary", "NVDA", "NVIDIA Corp",
            AssetClass.EQUITY, 50000.0, 90000.0, currency="USD", forex_rate=90.0,
            quantity=10.0, day_change=2.0,  # 2 * 10 * 90 = +1800 INR
        )
        h_m2_reit = _make_holding(
            "DHAN:EMBASSY", BrokerSource.DHAN, "Member2", "EMBASSY", "Embassy REIT",
            AssetClass.REIT_INVIT, 40000.0, 44000.0, quantity=100.0, day_change_pct=1.0,
        )
        h_epf = _make_holding(
            "EPF:TCS", BrokerSource.EPF, "Primary", "EPF_TCS", "TCS EPF",
            AssetClass.DEBT, 50000.0, 61000.0, quantity=61000.0,
        )

        portfolio_1 = AggregatedPortfolio(
            total_invested_inr=240000.0,
            total_current_value_inr=320000.0,
            total_unrealized_pnl_inr=80000.0,
            total_pnl_percentage=33.33,
            portfolio_xirr_percentage=14.5,
            holdings=[h_primary_eq, h_primary_us, h_m2_reit, h_epf],
        )
        snap_res = store.record_portfolio_snapshot(portfolio_1, snapshot_date=date(2026, 11, 27))
        assert snap_res["buckets_written"] == 4
        assert snap_res["total_value_inr"] == 320000.0

        # Subsequent backfill attempt on 2026-11-27 MUST NOT overwrite LIVE_SNAPSHOT
        res_bf2 = store.upsert_reconstructed_rows([
            {
                "snapshot_date": "2026-11-27",
                "owner": "Primary",
                "source": "DHAN",
                "category_8": "India Equity",
                "invested_inr": 1000.0,
                "current_value_inr": 1000.0,
            }
        ])
        assert res_bf2["rows_written"] == 0
        assert res_bf2["live_dates_skipped"] == 1

        # Verify ALL vs MARKET_ONLY vs RBAC owner slicing
        all_series = store.query_daily_series(include_breakdown=True)
        assert len(all_series) == 2
        assert all_series[0]["data_quality"] == "RECONSTRUCTED"
        assert all_series[0]["portfolio_value_inr"] == 180000.0
        assert all_series[1]["data_quality"] == "LIVE_SNAPSHOT"
        assert all_series[1]["portfolio_value_inr"] == 320000.0
        assert all_series[1]["categories"]["Foreign Equity"] == 90000.0
        # 500 (TCS) + 1800 (NVDA) + 435.64 (EMBASSY 44000 - 44000/1.01)
        assert abs(all_series[1]["day_pnl_inr"] - (500.0 + 1800.0 + (44000.0 - 44000.0 / 1.01))) < 0.05

        market_series = store.query_daily_series(scope="MARKET_ONLY")
        assert market_series[0]["portfolio_value_inr"] == 120000.0
        assert market_series[1]["portfolio_value_inr"] == 259000.0  # 320k - 61k EPF

        m2_series = store.query_daily_series(owners=["Member2"])
        assert len(m2_series) == 1
        assert m2_series[0]["portfolio_value_inr"] == 44000.0

        india_eq = store.query_daily_series(scope="INDIA_EQUITY")
        assert india_eq[1]["portfolio_value_inr"] == 125000.0

        # Same-day second LIVE_SNAPSHOT with EPF removed must drop stale EPF bucket
        portfolio_2 = AggregatedPortfolio(
            total_invested_inr=190000.0,
            total_current_value_inr=259000.0,
            holdings=[h_primary_eq, h_primary_us, h_m2_reit],
        )
        store.record_portfolio_snapshot(portfolio_2, snapshot_date="2026-11-27")
        refreshed = store.query_daily_series(start_date="2026-11-27", end_date="2026-11-27")
        assert refreshed[0]["portfolio_value_inr"] == 259000.0


def test_benchmarks_manual_audit_and_export():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = HistoryStore(db_path=Path(tmpdir) / "portfolio_history.db")

        written = store.upsert_benchmark_prices([
            {
                "benchmark_id": "NIFTY50",
                "price_date": "2026-11-26",
                "close_native": 24100.0,
                "adj_close_native": 24100.0,
                "currency": "INR",
                "fx_to_inr": 1.0,
                "close_inr": 24100.0,
                "adj_close_inr": 24100.0,
            },
            {
                "benchmark_id": "SP500",
                "price_date": "2026-11-26",
                "close_native": 6000.0,
                "adj_close_native": 6000.0,
                "currency": "USD",
                "fx_to_inr": 94.5,
                "close_inr": 567000.0,
                "adj_close_inr": 567000.0,
            },
        ])
        assert written == 2

        bm = store.query_benchmark_prices(["NIFTY50", "SP500"])
        assert len(bm["NIFTY50"]) == 1
        assert bm["SP500"][0]["close_inr"] == 567000.0

        ev_id = store.record_manual_balance_event(
            source="CASH",
            current_value_inr=1500000.0,
            invested_inr=1500000.0,
            event_date="2026-11-28",
            annual_rate=2.5,
            notes="Updated savings balance",
        )
        assert ev_id.startswith("cash_2026-11-28_")
        events = store.query_manual_balance_events(source="CASH")
        assert len(events) == 1
        assert events[0]["current_value_inr"] == 1500000.0

        stats = store.get_coverage_stats()
        assert stats["dialect"] == "sqlite"
        assert stats["benchmark_count"] == 2

        dump = store.export_all_tables()
        assert set(dump.keys()) == {
            "snapshot_runs",
            "daily_category_snapshots",
            "benchmark_daily_prices",
            "manual_balance_audit",
            "target_allocation_profiles",
            "fire_scenarios",
        }
        assert len(dump["benchmark_daily_prices"]) == 2
        assert len(dump["manual_balance_audit"]) == 1

        # Verify Target Allocation Profile & FIRE Scenario persistence
        saved_prof = store.upsert_target_profile(
            owner_scope="ALL",
            scope_mode="LIQUID_DEPLOYABLE",
            targets={"India Equity": 45.0, "Foreign Equity": 25.0, "Debt": 10.0, "Commodities": 10.0, "India REIT": 5.0, "India InvIT": 3.0, "Foreign REIT": 1.0, "Cash & Bank Balance": 1.0},
            tolerance_band_pct=2.5,
            constraints={"allow_stcg": False, "min_overseas_trade_inr": 45000},
        )
        assert saved_prof["profile_id"] == "ALL:LIQUID_DEPLOYABLE"
        loaded_prof = store.get_target_profile("ALL", "LIQUID_DEPLOYABLE")
        assert loaded_prof is not None
        assert loaded_prof["targets"]["India Equity"] == 45.0
        assert loaded_prof["tolerance_band_pct"] == 2.5
        assert loaded_prof["constraints"]["min_overseas_trade_inr"] == 45000

        saved_fire = store.upsert_fire_scenario(
            owner_scope="ALL",
            name="Base Plan",
            config={"current_age": 42, "retire_age": 50, "monthly_expense_inr": 200000},
            milestones=[{"name": "College Goal", "year": 2033, "amount_inr": 4000000}],
        )
        assert saved_fire["scenario_id"] == "ALL:default"
        listed_fire = store.list_fire_scenarios(owner_scope="ALL")
        assert len(listed_fire) == 1
        assert listed_fire[0]["milestones"][0]["amount_inr"] == 4000000
        assert store.delete_fire_scenario("ALL:default") is True
        assert store.get_fire_scenario("ALL:default") is None


if __name__ == "__main__":
    test_strict_8_category_mapper()
    test_db_url_resolution()
    test_snapshot_upsert_slicing_and_backfill_protection()
    test_benchmarks_manual_audit_and_export()
    print("ALL STEP 1 HISTORY STORE TESTS PASSED SUCCESSFULLY!")
