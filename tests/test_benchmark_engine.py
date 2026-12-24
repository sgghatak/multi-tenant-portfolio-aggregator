import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

# Ensure root directory is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.benchmark_engine import (
    BenchmarkEngine,
    compute_blended_twr_series,
    compute_drawdown_series,
    compute_fy_monthly_heatmap,
    compute_pme_series,
    compute_twr_series,
    downsample_series,
)
from modules.history_store import HistoryStore


def test_twr_immunity_to_large_deposit():
    """
    A ₹10,00,000 mid-period deposit with 0% market movement MUST produce 0.0% TWR,
    never inflating returns!
    """
    rows = [
        {"date": "2026-01-01", "portfolio_value_inr": 1000000.0, "net_cashflow_inr": 0.0},
        {"date": "2026-01-02", "portfolio_value_inr": 1050000.0, "net_cashflow_inr": 0.0},   # +5%
        {"date": "2026-01-03", "portfolio_value_inr": 2050000.0, "net_cashflow_inr": 1000000.0},  # +₹10L deposit, 0% return
        {"date": "2026-01-04", "portfolio_value_inr": 2050000.0, "net_cashflow_inr": 0.0},   # flat
    ]
    twr = compute_twr_series(rows)
    assert abs(twr[0] - 100.0) < 1e-6
    assert abs(twr[1] - 105.0) < 1e-6
    assert abs(twr[2] - 105.0) < 1e-6  # Strictly immune to ₹10L inflow!
    assert abs(twr[3] - 105.0) < 1e-6

    # Also check deposit + market gain on same day
    rows_flat = [
        {"date": "2026-01-01", "portfolio_value_inr": 500000.0, "net_cashflow_inr": 0.0},
        {"date": "2026-01-02", "portfolio_value_inr": 1500000.0, "net_cashflow_inr": 1000000.0},
    ]
    twr_flat = compute_twr_series(rows_flat)
    assert abs(twr_flat[-1] - 100.0) < 1e-6


def test_pme_what_if_sip_and_xirr():
    """
    Verify PME simulates exact cashflows into benchmark and matches exact XIRR.
    Scenario: Start with ₹100 on Day 0 (BM=100), add ₹100 on Day 182 (BM=110),
    Benchmark ends at 121 on Day 365.
    Expected PME units = 1 + 100/110 = 1.9090909, final value = 1.9090909 * 121 = 231.0
    """
    rows = [
        {"date": "2025-01-01", "portfolio_value_inr": 100.0, "net_cashflow_inr": 0.0},
        {"date": "2025-07-02", "portfolio_value_inr": 220.0, "net_cashflow_inr": 100.0},
        {"date": "2026-01-01", "portfolio_value_inr": 250.0, "net_cashflow_inr": 0.0},
    ]
    bm_prices = {
        "2025-01-01": 100.0,
        "2025-07-02": 110.0,
        "2026-01-01": 121.0,
    }
    pme_vals, pme_xirr = compute_pme_series(rows, bm_prices)
    assert len(pme_vals) == 3
    assert abs(pme_vals[0] - 100.0) < 1e-4
    assert abs(pme_vals[1] - 210.0) < 1e-4  # 1*110 + 100 = 210
    assert abs(pme_vals[2] - 231.0) < 0.05  # (1 + 100/110)*121 = 231.0
    assert pme_xirr is not None and 19.5 < pme_xirr < 22.5


def test_drawdown_blend_and_heatmap():
    dates = ["2025-03-31", "2025-04-30", "2025-05-31", "2026-03-31"]
    twr = [100.0, 110.0, 99.0, 121.0]
    dd, info = compute_drawdown_series(twr)
    assert dd == [0.0, 0.0, -10.0, 0.0]
    assert info["max_drawdown_pct"] == -10.0

    # Blended 50/50 benchmark
    comp = {
        "A": {"2025-03-31": 100.0, "2025-04-30": 120.0, "2025-05-31": 120.0, "2026-03-31": 120.0},
        "B": {"2025-03-31": 100.0, "2025-04-30": 100.0, "2025-05-31": 100.0, "2026-03-31": 100.0},
    }
    blend = compute_blended_twr_series(dates, comp, {"A": 50.0, "B": 50.0})
    assert abs(blend[1] - 110.0) < 1e-6  # 50% of +20% = +10%

    heatmap = compute_fy_monthly_heatmap(dates, twr, benchmark_twr=[100.0, 105.0, 105.0, 115.5])
    # FY 25-26 should include Apr (+10%), May (-10%), Mar (+22.22%) -> total 121/100 = +21%
    fy26 = [r for r in heatmap if r["fy_label"] == "FY 25-26"][0]
    assert abs(fy26["fy_portfolio_pct"] - 21.0) < 0.1
    assert abs(fy26["fy_benchmark_pct"] - 15.5) < 0.1
    assert abs(fy26["fy_alpha_pct"] - 5.5) < 0.1


def test_end_to_end_benchmark_engine_with_mocked_candles():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = HistoryStore(db_path=Path(tmpdir) / "portfolio_history.db")

        # Seed 45 weekday/calendar days of reconstructed portfolio snapshots
        start = date(2026, 10, 1)
        rows = []
        val = 1000000.0
        inv = 900000.0
        for i in range(45):
            dt = start + timedelta(days=i)
            cf = 50000.0 if i == 15 else 0.0
            if i == 15:
                inv += cf
                val += cf
            elif i % 2 == 1:
                val *= 1.003
            else:
                val *= 0.999
            rows.append({
                "snapshot_date": dt.isoformat(),
                "owner": "Primary",
                "source": "DHAN",
                "category_8": "India Equity",
                "invested_inr": round(inv, 2),
                "current_value_inr": round(val, 2),
                "net_cashflow_inr": cf,
            })
        store.upsert_reconstructed_rows(rows)

        # Mock candle fetcher for ^NSEI, ^GSPC, GOLDBEES.NS, and USDINR=X
        def fake_fetcher(symbol: str, s_dt: date, e_dt: date, tz_off: float):
            out = []
            cur = s_dt
            step = 0
            while cur <= e_dt:
                if cur.weekday() < 5:
                    if symbol == "^NSEI":
                        px = 24000.0 + step * 25.0
                    elif symbol == "^GSPC":
                        px = 5800.0 + step * 5.0
                    elif symbol == "GOLDBEES.NS":
                        px = 65.0 + step * 0.05
                    elif symbol in ("USDINR=X", "INR=X"):
                        px = 88.0 + step * 0.02
                    else:
                        px = 100.0 + step
                    out.append({"price_date": cur.isoformat(), "close": px, "adj_close": px})
                    step += 1
                cur += timedelta(days=1)
            return out

        engine = BenchmarkEngine(store=store, candle_fetcher=fake_fetcher)
        report = engine.compute_performance_analytics(
            range_key="MAX",
            owners=["Primary"],
            scope="ALL",
            benchmarks=["NIFTY50", "SP500_INR", "BLENDED"],
            granularity="daily",
        )

        assert report["has_data"] is True
        assert len(report["series"]) == 45
        assert len(report["benchmarks_meta"]) == 3
        kpis = report["kpis"]
        assert kpis["period_net_inflows_inr"] == 50000.0
        assert kpis["pme_rupee_alpha_inr"] is not None
        assert kpis["volatility_ann_pct"] > 0.0
        assert kpis["beta_vs_benchmark"] is not None
        assert kpis["ath_net_worth_inr"] >= kpis["end_value_inr"]

        # Verify weekly downsampling preserves total cashflow sum
        weekly = downsample_series(report["series"], granularity="weekly")
        assert len(weekly) < len(report["series"])
        assert abs(sum(r["net_cashflow_inr"] for r in weekly) - 50000.0) < 0.01


def test_sanitize_yahoo_split_glitches_and_blended_stability():
    from modules.benchmark_engine import sanitize_transient_price_glitches, compute_blended_twr_series

    # Simulate Dec 2019 NSE ETF 100:1 / 10:1 Yahoo split-inversion glitch for 2 trading days
    raw_gold = {
        "2019-12-17": 33.50,
        "2019-12-18": 33.60,
        "2019-12-19": 0.336,  # -99% Yahoo glitch
        "2019-12-20": 0.337,
        "2019-12-23": 33.65,
        "2019-12-24": 33.80,
    }
    raw_nifty_tri = {
        "2019-12-17": 129.00,
        "2019-12-18": 129.25,
        "2019-12-19": 13.02,  # -90% Yahoo glitch
        "2019-12-20": 13.03,
        "2019-12-23": 129.93,
        "2019-12-24": 130.10,
    }

    healed_gold = sanitize_transient_price_glitches(raw_gold)
    healed_tri = sanitize_transient_price_glitches(raw_nifty_tri)

    assert healed_gold["2019-12-19"] > 30.0
    assert healed_tri["2019-12-19"] > 120.0

    # Verify real crash (no snapback) is preserved untouched
    real_crash = {
        "2020-03-01": 100.0,
        "2020-03-10": 30.0,
        "2020-03-11": 31.0,
        "2020-03-12": 29.0,
        "2020-03-13": 28.0,
        "2020-03-16": 27.0,
        "2020-03-17": 26.0,
    }
    assert sanitize_transient_price_glitches(real_crash)["2020-03-10"] == 30.0

    dts = sorted(raw_gold.keys())
    blended = compute_blended_twr_series(
        dts,
        {"GOLD": healed_gold, "NIFTY50_TRI": healed_tri},
        {"NIFTY50_TRI": 70.0, "GOLD": 30.0},
    )
    assert 99.0 <= blended[-1] <= 103.0, f"Unexpected blended drift: {blended[-1]}"


def test_new_benchmarks_next50_and_source_currency_fx():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = HistoryStore(db_path=Path(tmpdir) / "history.db")
        rows = []
        d0 = date(2026, 9, 1)
        for i in range(15):
            dt = (d0 + timedelta(days=i)).isoformat()
            rows.append({
                "snapshot_date": dt,
                "owner": "Primary",
                "source": "ZERODHA",
                "category_8": "India Equity",
                "invested_inr": 100000.0,
                "current_value_inr": 100000.0 + i * 500.0,
                "net_cashflow_inr": 0.0,
            })
        store.upsert_reconstructed_rows(rows)

        def fake_fetcher(symbol, s_dt, e_dt, tz=5.5):
            out = []
            cur = s_dt
            step = 0
            while cur <= e_dt:
                if cur.weekday() < 5:
                    if symbol == "^NSMIDCP":
                        px = 70000.0 + step * 150.0
                    elif symbol == "^NDX":
                        px = 20000.0 + step * 60.0
                    elif symbol == "VT":
                        px = 120.0 + step * 0.4
                    elif symbol in ("USDINR=X", "INR=X"):
                        px = 88.0 + step * 0.05
                    else:
                        px = 100.0 + step
                    out.append({"price_date": cur.isoformat(), "close": px, "adj_close": px})
                    step += 1
                cur += timedelta(days=1)
            return out

        engine = BenchmarkEngine(store=store, candle_fetcher=fake_fetcher)
        report = engine.compute_performance_analytics(
            range_key="MAX",
            owners=["Primary"],
            scope="ALL",
            benchmarks=["NIFTYNEXT50", "NASDAQ100_INR", "GLOBAL_INR"],
            granularity="daily",
        )
        assert report["has_data"] is True
        ids = {m["id"] for m in report["benchmarks_meta"]}
        assert ids == {"NIFTYNEXT50", "NASDAQ100_INR", "GLOBAL_INR"}
        assert report["kpis"]["primary_benchmark"] == "NIFTYNEXT50"
        # Verify USD -> INR FX multiplication occurred for NASDAQ100_INR & GLOBAL_INR
        bm_rows = store.query_benchmark_prices(["NASDAQ100_INR", "GLOBAL_INR"])
        assert bm_rows["NASDAQ100_INR"][0]["fx_to_inr"] >= 88.0
        assert bm_rows["GLOBAL_INR"][0]["adj_close_inr"] > bm_rows["GLOBAL_INR"][0]["adj_close_native"] * 80.0

        # Verify COMPOSITE REIT_INVIT & blend with REIT_INVIT weight
        rep_reit = engine.compute_performance_analytics(
            range_key="MAX",
            owners=["Primary"],
            scope="ALL",
            benchmarks=["REIT_INVIT", "US_REIT_INR", "BLENDED"],
            blend_weights={"NIFTY50": 45.0, "DEBT_75": 25.0, "SP500_INR": 15.0, "REIT_INVIT": 8.0, "GOLD": 7.0},
            granularity="daily",
        )
        assert rep_reit["has_data"] is True
        reit_ids = {m["id"] for m in rep_reit["benchmarks_meta"]}
        assert reit_ids == {"REIT_INVIT", "US_REIT_INR", "BLENDED"}


if __name__ == "__main__":
    test_twr_immunity_to_large_deposit()
    test_pme_what_if_sip_and_xirr()
    test_drawdown_blend_and_heatmap()
    test_end_to_end_benchmark_engine_with_mocked_candles()
    test_sanitize_yahoo_split_glitches_and_blended_stability()
    test_new_benchmarks_next50_and_source_currency_fx()
    print("ALL STEP 3 BENCHMARK ENGINE TESTS PASSED SUCCESSFULLY!")
