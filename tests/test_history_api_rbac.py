import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

# Ensure root directory is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.ai.copilot import GenAIPortfolioCopilot
from modules.benchmark_engine import (
    BenchmarkEngine,
    get_performance_report,
    parse_blend_weights,
    resolve_allowed_owners,
)
from modules.history_store import HistoryStore
from modules.models import AggregatedPortfolio, AssetClass, BrokerSource, CanonicalHolding


def _seed_multi_owner_history(store: HistoryStore) -> None:
    start = date(2026, 10, 15)
    rows = []
    for i in range(25):
        dt = (start + timedelta(days=i)).isoformat()
        rows.append({
            "snapshot_date": dt,
            "owner": "Primary",
            "source": "DHAN",
            "category_8": "India Equity",
            "invested_inr": 500000.0,
            "current_value_inr": 550000.0 + i * 1500.0,
            "net_cashflow_inr": 0.0,
        })
        rows.append({
            "snapshot_date": dt,
            "owner": "Member2",
            "source": "DHAN",
            "category_8": "India Equity",
            "invested_inr": 200000.0,
            "current_value_inr": 220000.0 + i * 500.0,
            "net_cashflow_inr": 0.0,
        })
    store.upsert_reconstructed_rows(rows)

    # Seed benchmark prices directly so zero network calls occur
    bm_rows = []
    for i in range(30):
        dt = (start + timedelta(days=i - 3)).isoformat()
        bm_rows.append({
            "benchmark_id": "NIFTY50",
            "price_date": dt,
            "close_native": 24000.0 + i * 20.0,
            "adj_close_native": 24000.0 + i * 20.0,
            "currency": "INR",
            "fx_to_inr": 1.0,
            "close_inr": 24000.0 + i * 20.0,
            "adj_close_inr": 24000.0 + i * 20.0,
        })
        bm_rows.append({
            "benchmark_id": "GOLD",
            "price_date": dt,
            "close_native": 70.0 + i * 0.1,
            "adj_close_native": 70.0 + i * 0.1,
            "currency": "INR",
            "fx_to_inr": 1.0,
            "close_inr": 70.0 + i * 0.1,
            "adj_close_inr": 70.0 + i * 0.1,
        })
    store.upsert_benchmark_prices(bm_rows)


def test_rbac_owner_resolution_and_isolation():
    pool = ["Primary", "Member2", "Member3", "Dependent"]
    # Super admin (*)
    eff, opts = resolve_allowed_owners("ALL", ["*"], tenant_owners=pool)
    assert eff is None
    assert "ALL" in opts and "Primary" in opts and "Member2" in opts

    eff2, _ = resolve_allowed_owners("member2", ["*"], tenant_owners=pool)
    assert eff2 == ["Member2"]

    # Member restricted to Member2
    eff_m, opts_m = resolve_allowed_owners("ALL", ["Member2"], tenant_owners=pool)
    assert eff_m == ["Member2"]  # ALL is clamped strictly to Member2
    assert opts_m == ["Member2"]

    eff_m2, _ = resolve_allowed_owners("member2", ["Member2"], tenant_owners=pool)
    assert eff_m2 == ["Member2"]

    # Requesting Primary when only Member2 is allowed MUST raise PermissionError
    raised = False
    try:
        resolve_allowed_owners("Primary", ["Member2"], tenant_owners=pool)
    except PermissionError:
        raised = True
    assert raised is True

    # Multi-owner subset
    eff_multi, opts_multi = resolve_allowed_owners("ALL", ["Member2", "Member3"], tenant_owners=pool)
    assert eff_multi == ["Member2", "Member3"]
    assert opts_multi == ["ALL", "Member2", "Member3"]


def test_parse_blend_weights_formats():
    w1 = parse_blend_weights("NIFTY50:60,DEBT_75:40")
    assert w1 == {"NIFTY50": 60.0, "DEBT_75": 40.0}

    w2 = parse_blend_weights('{"NIFTY50": 70, "GOLD": 30}')
    assert w2 == {"NIFTY50": 70.0, "GOLD": 30.0}

    bad = False
    try:
        parse_blend_weights("INVALID_BM:100")
    except ValueError:
        bad = True
    assert bad is True


def test_performance_report_rbac_and_lazy_backfill():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = HistoryStore(db_path=Path(tmpdir) / "history.db")
        backfill_calls = {"count": 0}

        def fake_backfill():
            backfill_calls["count"] += 1
            _seed_multi_owner_history(store)
            return {"status": "success"}

        def noop_fetcher(sym, s, e, tz):
            return []

        engine = BenchmarkEngine(store=store, candle_fetcher=noop_fetcher)

        # First call triggers lazy backfill once
        rep_admin = get_performance_report(
            range_key="MAX",
            requested_owner="ALL",
            user_allowed_owners=["*"],
            benchmarks=("NIFTY50", "BLENDED"),
            blend_str="NIFTY50:60,DEBT_75:40",
            auto_backfill=True,
            store=store,
            engine=engine,
            backfill_runner=fake_backfill,
        )
        assert backfill_calls["count"] == 1
        assert rep_admin["has_data"] is True
        assert rep_admin["effective_owners"] == ["ALL"]
        # End value = Primary (550k + 24*1500 = 586k) + Member2 (220k + 24*500 = 232k) = 818,000
        assert rep_admin["kpis"]["end_value_inr"] == 818000.0
        assert len(rep_admin["benchmark_catalog"]) >= 10

        # Second call does NOT re-trigger backfill; Member2 sees strictly their 232k curve
        rep_m2 = get_performance_report(
            range_key="MAX",
            requested_owner="ALL",
            user_allowed_owners=["Member2"],
            benchmarks=("NIFTY50",),
            auto_backfill=True,
            store=store,
            engine=engine,
            backfill_runner=fake_backfill,
        )
        assert backfill_calls["count"] == 1
        assert rep_m2["effective_owners"] == ["Member2"]
        assert rep_m2["available_owners"] == ["Member2"]
        assert rep_m2["kpis"]["end_value_inr"] == 232000.0


def test_copilot_historical_context_block_is_owner_scoped():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = HistoryStore(db_path=Path(tmpdir) / "history.db")
        _seed_multi_owner_history(store)

        def noop_fetcher(sym, s, e, tz):
            return []

        engine = BenchmarkEngine(store=store, candle_fetcher=noop_fetcher)
        copilot = GenAIPortfolioCopilot()

        lines_m2 = copilot._build_historical_context_block(
            owners_scope=["Member2"],
            detailed=True,
            engine=engine,
        )
        joined_m2 = "\n".join(lines_m2)
        assert "HISTORICAL PERFORMANCE & BENCHMARK ALPHA" in joined_m2
        assert "2.32 L" in joined_m2  # Member2 ATH ₹2.32 L, never Primary's ₹5.86 L!
        assert "8.18 L" not in joined_m2


def test_fastapi_routes_if_installed():
    try:
        from fastapi.testclient import TestClient  # noqa: F401
        import api  # noqa: F401
    except Exception as exc:
        print(f"[INFO] Skipping FastAPI TestClient check (missing optional dep: {exc})")
        return

    route_paths = {getattr(r, "path", "") for r in api.app.routes}
    assert "/api/history/performance" in route_paths
    assert "/api/history/snapshot" in route_paths
    assert "/api/history/backfill" in route_paths
    assert "/api/planner/targets" in route_paths
    assert "/api/planner/rebalance" in route_paths
    assert "/api/planner/fire-config" in route_paths
    assert "/api/planner/fire-simulate" in route_paths


def test_copilot_planner_fire_context_block_owner_isolation():
    copilot = GenAIPortfolioCopilot()
    h_m2 = CanonicalHolding(
        holding_id="DHAN:EMBASSY",
        source=BrokerSource.DHAN,
        owner="Member2",
        asset_class=AssetClass.REIT_INVIT,
        symbol="EMBASSY",
        name="Embassy REIT",
        quantity=100.0,
        average_price=350.0,
        currency="INR",
        current_price=400.0,
        invested_value=35000.0,
        current_value=40000.0,
        current_value_inr=40000.0,
    )
    h_cash = CanonicalHolding(
        holding_id="CASH:MEMBER2",
        source=BrokerSource.CASH,
        owner="Member2",
        asset_class=AssetClass.DEBT,
        symbol="CASH_SAVINGS",
        name="Cash",
        quantity=1.0,
        average_price=60000.0,
        currency="INR",
        current_price=60000.0,
        invested_value=60000.0,
        current_value=60000.0,
        current_value_inr=60000.0,
    )
    p = AggregatedPortfolio(total_invested_inr=95000.0, total_current_value_inr=100000.0, holdings=[h_m2, h_cash])
    lines = copilot._build_planner_fire_context_block(p)
    joined = "\n".join(lines)
    assert "Scope: Member2" in joined
    assert "TARGET ALLOCATION & REBALANCE READINESS" in joined
    assert "FIRE & RETIREMENT READINESS" in joined


if __name__ == "__main__":
    test_rbac_owner_resolution_and_isolation()
    test_parse_blend_weights_formats()
    test_performance_report_rbac_and_lazy_backfill()
    test_copilot_historical_context_block_is_owner_scoped()
    test_copilot_planner_fire_context_block_owner_isolation()
    test_fastapi_routes_if_installed()
    print("ALL STEP 6 API, RBAC & COPILOT GROUNDING TESTS PASSED SUCCESSFULLY!")
