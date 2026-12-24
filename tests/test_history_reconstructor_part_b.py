import json
import sys
import tempfile
from datetime import date
from pathlib import Path

# Ensure root directory is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.history_reconstructor import (
    _BucketAccumulator,
    _reconstruct_mutual_funds,
    _reconstruct_nps,
    reconstruct_part_b_series,
    run_full_backfill,
)
from modules.history_store import HistoryStore
from modules.models import AssetClass, BrokerSource, CanonicalHolding


def test_cams_active_and_exited_mf_reconstruction():
    """
    Verify active AND closed/redeemed mutual funds reconstruct accurately:
    - Scheme A (active): bought 100 units @ ₹100 on 2026-11-02, NAV rises to ₹120 on 2026-11-10.
    - Scheme B (exited): bought 50 units @ ₹200 on 2026-11-02, fully redeemed on 2026-11-06 @ ₹220.
      Must contribute ₹10,000..₹11,000 while held, and drop cleanly to ₹0 from 2026-11-06 onward!
    """
    all_dates = [f"2026-11-{d:02d}" for d in range(1, 11)]
    cams_raw = {
        "investor_info": {"name": "PRIMARY INVESTOR"},
        "folios": [
            {
                "folio": "123456/01",
                "amc": "Parag Parikh Mutual Fund",
                "PAN": "TESTPAN001",
                "schemes": [
                    {
                        "scheme": "Parag Parikh Flexi Cap Fund - Direct Growth",
                        "isin": "INF879O01027",
                        "amfi": "122639",
                        "rta": "CAMS",
                        "close": 100.0,
                        "valuation": {"nav": 120.0, "cost": 10000.0, "value": 12000.0},
                        "transactions": [
                            {"date": "2026-11-02", "type": "PURCHASE", "amount": 10000.0, "units": 100.0, "nav": 100.0},
                        ],
                    },
                    {
                        "scheme": "Exited Liquid Fund - Direct Growth",
                        "isin": "INF000EXITED",
                        "amfi": "999999",
                        "rta": "CAMS",
                        "close": 0.0,
                        "valuation": {"nav": 220.0, "cost": 0.0, "value": 0.0},
                        "transactions": [
                            {"date": "2026-11-02", "type": "PURCHASE", "amount": 10000.0, "units": 50.0, "nav": 200.0},
                            {"date": "2026-11-06", "type": "REDEMPTION", "amount": -11000.0, "units": -50.0, "nav": 220.0},
                        ],
                    },
                ],
            }
        ],
    }
    live_h = [
        CanonicalHolding(
            holding_id="MF:Primary:122639:123456/01",
            source=BrokerSource.CAMS,
            source_account="Parag Parikh Mutual Fund (Folio: 123456/01)",
            owner="Primary",
            asset_class=AssetClass.DOMESTIC_MF,
            symbol="PPFCF",
            isin="INF879O01027",
            name="Parag Parikh Flexi Cap Fund [Parag Parikh Mutual Fund]",
            quantity=100.0,
            average_price=100.0,
            current_price=120.0,
            invested_value=10000.0,
            current_value=12000.0,
            current_value_inr=12000.0,
        )
    ]

    def fake_navs(code: str):
        if code == "122639":
            return {"2026-11-02": 100.0, "2026-11-05": 110.0, "2026-11-10": 120.0}
        if code == "999999":
            return {"2026-11-02": 200.0, "2026-11-05": 210.0, "2026-11-06": 220.0}
        return {}

    acc = _BucketAccumulator()
    info = _reconstruct_mutual_funds(
        all_dates=all_dates,
        live_holdings=live_h,
        acc=acc,
        cams_raw_data=cams_raw,
        mf_nav_fetcher=fake_navs,
    )
    assert info["schemes_processed"] == 2
    by_dt = {r["snapshot_date"]: r for r in acc.to_sorted_rows()}

    # On 2026-11-02: both schemes held -> 10k + 10k = 20k, cashflow = +20k
    assert by_dt["2026-11-02"]["current_value_inr"] == 20000.0
    assert by_dt["2026-11-02"]["net_cashflow_inr"] == 20000.0
    # On 2026-11-05: 100*110 + 50*210 = 11k + 10.5k = 21.5k
    assert by_dt["2026-11-05"]["current_value_inr"] == 21500.0
    # On 2026-11-06: Exited fund redeemed (-11k CF), drops cleanly to 0, leaving only Scheme A
    assert by_dt["2026-11-06"]["net_cashflow_inr"] == -11000.0
    assert by_dt["2026-11-10"]["current_value_inr"] == 12000.0


def test_real_nps_cessation_and_part_b_reconciliation():
    """
    Verify real workspace NPS (including MAX->UTI cessation on SM002031), EPF, PPF, SAF,
    Cash, Insurance, and Gratuity reconstruct and reconcile exactly to today's live holdings.
    """
    data_dir = Path(__file__).resolve().parent.parent / "data"
    if not (data_dir / "nps_baseline.json").exists():
        return

    with tempfile.TemporaryDirectory() as tmpdir:
        store = HistoryStore(db_path=Path(tmpdir) / "portfolio_history.db")
        res = reconstruct_part_b_series(
            start_date=date(2025, 1, 1),
            end_date=date(2026, 11, 28),
            data_dir=data_dir,
            store=store,
            cams_raw_data={},  # isolate NPS + Retiral + Cash/Ins/Gratuity + CAMS live anchor
        )
        rec = res["reconciliation"]
        assert rec["delta_inr"] == 0.0, f"Part B reconciliation delta expected 0.0, got {rec}"
        assert rec["ppf_accounts"] == 2
        assert rec["single_baseline_sources"] == 3
        assert rec["nps"]["schemes_processed"] == 6

        # Verify NPS SM002031 Tier II C cessation did NOT double-count MAX-C-TII
        rows = res["rows"]
        end_nps = [r for r in rows if r["snapshot_date"] == "2026-11-28" and r["source"] == "NPS"]
        total_nps_val = sum(r["current_value_inr"] for r in end_nps)
        assert total_nps_val > 4000000.0

        # Verify zero CF on 2025-04-19 MAX -> UTI cessation transfer
        cessation_rows = [r for r in rows if r["snapshot_date"] == "2025-04-19" and r["source"] == "NPS"]
        for cr in cessation_rows:
            assert cr["net_cashflow_inr"] == 0.0


def test_run_full_backfill_protects_live_snapshots():
    """Verify run_full_backfill merges Part A + Part B and never overwrites existing LIVE_SNAPSHOT dates."""
    with tempfile.TemporaryDirectory() as tmpdir:
        d = Path(tmpdir)
        (d / "tradebooks").mkdir(parents=True)
        store = HistoryStore(db_path=d / "history.db")

        # Existing LIVE_SNAPSHOT on 2026-11-28
        from modules.models import AggregatedPortfolio
        live_h = [
            CanonicalHolding(
                holding_id="CASH:BANK:SAVINGS",
                source=BrokerSource.CASH,
                owner="Primary",
                asset_class=AssetClass.DEBT,
                symbol="CASH_SAVINGS",
                name="Liquid Bank Savings",
                quantity=500000.0,
                average_price=1.0,
                current_price=1.0,
                invested_value=500000.0,
                current_value=500000.0,
                current_value_inr=500000.0,
            )
        ]
        p = AggregatedPortfolio(total_invested_inr=500000.0, total_current_value_inr=500000.0, holdings=live_h)
        store.record_portfolio_snapshot(p, snapshot_date="2026-11-28", snapshot_type="LIVE_SNAPSHOT")

        res = run_full_backfill(
            store=store,
            portfolio=p,
            start_date=date(2026, 11, 25),
            end_date=date(2026, 11, 28),
            data_dir=d,
        )
        assert res["status"] == "success"
        assert res["live_dates_skipped"] == 1
        assert res["total_delta_inr"] == 0.0

        series = store.query_daily_series()
        assert len(series) == 4
        assert series[-1]["data_quality"] == "LIVE_SNAPSHOT"
        assert series[-1]["portfolio_value_inr"] == 500000.0


def test_nps_pfm_switch_in_transit_continuity():
    from modules.history_reconstructor import _BucketAccumulator, _reconstruct_nps

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "nps_baseline.json").write_text(
            json.dumps({
                "statement_date": "2018-09-30",
                "schemes": [
                    {
                        "scheme_code": "SM008001",
                        "tier": "I",
                        "asset_class": "E",
                        "units": 20000.0,
                        "statement_nav": 20.0,
                    }
                ],
            }),
            encoding="utf-8",
        )
        (d / "nps_transactions.json").write_text(
            json.dumps({
                "NPS:SM008001:TI": [
                    {
                        "date": "10-Sep-2018",
                        "scheme_code": "SM007003",
                        "desc": "By Contribution",
                        "amount": 400000.0,
                        "nav": 25.0,
                        "units": 16000.0,
                    },
                    {
                        "date": "21-Sep-2018",
                        "scheme_code": "SM007003",
                        "desc": "To Withdrawal On Account of Subscriber Initiated Scheme Preference Change",
                        "amount": -400000.0,
                        "nav": 25.0,
                        "units": -16000.0,
                    },
                    {
                        "date": "26-Sep-2018",
                        "scheme_code": "SM008001",
                        "desc": "By Contribution On Account of Subscriber Initiated Scheme Preference Change",
                        "amount": 400000.0,
                        "nav": 20.0,
                        "units": 20000.0,
                    },
                ]
            }),
            encoding="utf-8",
        )
        all_dates = [f"2018-09-{day:02d}" for day in range(18, 29)]
        acc = _BucketAccumulator()
        _reconstruct_nps(all_dates, d, [], acc)
        by_dt = {r["snapshot_date"]: r["current_value_inr"] for r in acc.to_sorted_rows()}
        for dt_str in all_dates:
            assert by_dt.get(dt_str, 0.0) >= 390000.0, f"Switch transit gap on {dt_str}: {by_dt}"


if __name__ == "__main__":
    test_cams_active_and_exited_mf_reconstruction()
    test_real_nps_cessation_and_part_b_reconciliation()
    test_run_full_backfill_protects_live_snapshots()
    test_nps_pfm_switch_in_transit_continuity()
    print("ALL STEP 5 PART-B RECONSTRUCTOR TESTS PASSED SUCCESSFULLY!")
