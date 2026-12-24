import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.fire_engine import (
    DEFAULT_FIRE_CONFIG,
    _draw_bucket2_priority,
    build_fire_baseline_from_portfolio,
    simulate_fire_plan,
)
from modules.models import AggregatedPortfolio, AssetClass, BrokerSource, CanonicalHolding


def _h(
    hid: str,
    source: BrokerSource,
    symbol: str,
    name: str,
    ac: AssetClass,
    val_inr: float,
    owner: str = "Primary",
    sub_cat: str = "",
    acct: str = "",
) -> CanonicalHolding:
    return CanonicalHolding(
        holding_id=hid,
        source=source,
        source_account=acct,
        owner=owner,
        asset_class=ac,
        symbol=symbol,
        name=name,
        quantity=10.0,
        average_price=val_inr / 10.0,
        currency="INR",
        current_price=val_inr / 10.0,
        invested_value=val_inr * 0.7,
        current_value=val_inr,
        current_value_inr=val_inr,
        sub_category=sub_cat,
    )


def _sample_portfolio() -> AggregatedPortfolio:
    holdings = [
        _h("CASH:SAV", BrokerSource.CASH, "CASH_SAVINGS", "Liquid Bank Savings", AssetClass.DEBT, 1500000.0),
        _h("ZERODHA:MINDSPACE", BrokerSource.ZERODHA, "MINDSPACE-RR", "Mindspace REIT", AssetClass.REIT_INVIT, 4500000.0),
        _h("ZERODHA:GOLDBEES", BrokerSource.ZERODHA, "GOLDBEES", "Gold BeES", AssetClass.COMMODITIES, 4000000.0),
        _h("KFINTECH:EQ", BrokerSource.KFINTECH, "PPFCF", "India Flexi Cap", AssetClass.DOMESTIC_MF, 25000000.0),
        _h("EPF:TCS", BrokerSource.EPF, "EPF_TCS", "TCS EPF", AssetClass.DEBT, 10000000.0),
        _h("PPF:SBI", BrokerSource.PPF, "PPF_SBI", "SBI PPF", AssetClass.DEBT, 5000000.0),
        _h("NPS:E:T1", BrokerSource.NPS, "HDFC-E-TI", "HDFC NPS Scheme E Tier I", AssetClass.NPS, 4000000.0, sub_cat="NPS Tier I", acct="PRAN: 1 (Tier I)"),
    ]
    return AggregatedPortfolio(
        total_invested_inr=38000000.0,
        total_current_value_inr=54000000.0,
        holdings=holdings,
    )


def test_fire_baseline_and_retiral_bridge_invariants():
    p = _sample_portfolio()
    baseline = build_fire_baseline_from_portfolio(p)
    pools = baseline["starting_pools"]

    assert pools["bucket1_cash_inr"] == 1500000.0
    assert pools["bucket2_income_alts_inr"] == 8500000.0
    assert pools["bucket3_growth_eq_inr"] == 25000000.0
    assert pools["liquid_total_inr"] == 35000000.0
    assert pools["locked_ppf_inr"] == 5000000.0
    assert pools["locked_retiral_inr"] == 14000000.0
    assert pools["total_corpus_inr"] == 54000000.0

    # Retiral unlocks at 58, PPF at 52; early retirement at 48 must keep locked balances intact prior to unlock
    res = simulate_fire_plan(
        portfolio=p,
        config={
            "current_age": 42,
            "retire_age": 48,
            "life_expectancy": 90,
            "monthly_expense_inr": 150000.0,
            "inflation_pct": 6.5,
            "monthly_sip_inr": 100000.0,
            "retiral_monthly_contribution_inr": 40000.0,
            "retiral_unlock_age": 58,
            "ppf_unlock_age": 52,
            "monte_carlo_runs": 120,
            "seed": 42,
        },
        milestones=[{"name": "College Milestone", "year": 2033, "amount_today_inr": 3000000.0}],
        include_withdrawal_schedule=False,
    )

    rows_by_age = {r["age"]: r for r in res["timeline"]}
    assert rows_by_age[50]["locked_corpus_inr"] > 19000000.0  # Still locked at age 50!
    assert "PPF Unlocked" in (rows_by_age[52]["unlocked_event"] or "")
    assert "Retiral Unlocked" in (rows_by_age[58]["unlocked_event"] or "")
    assert rows_by_age[58]["locked_corpus_inr"] == 0.0

    summary = res["fire_summary"]
    assert summary["lean_fire_today_inr"] < summary["regular_fire_today_inr"] < summary["fat_fire_today_inr"]
    assert 0.0 <= summary["survival_probability_pct"] <= 100.0
    assert summary["deterministic_survived"] is True
    assert len(res["stress_tests"]) == 4
    if summary["readiness_pct"] < 100.0 and summary["years_to_fire"] is not None:
        assert summary["years_to_fire"] >= 1

    # Determinism check with identical seed
    res2 = simulate_fire_plan(
        portfolio=p,
        config={"current_age": 42, "retire_age": 48, "monte_carlo_runs": 120, "seed": 42},
        include_withdrawal_schedule=False,
    )
    assert res["fire_summary"]["median_ending_corpus_inr"] > 0
    assert res2["fire_summary"]["survival_probability_pct"] == simulate_fire_plan(
        portfolio=p,
        config={"current_age": 42, "retire_age": 48, "monte_carlo_runs": 120, "seed": 42},
        include_withdrawal_schedule=False,
    )["fire_summary"]["survival_probability_pct"]


def test_liquid_gap_failure_caught_even_with_locked_retiral():
    # Small liquid corpus + huge locked EPF: retiring immediately should detect early-retirement bridge exhaustion
    holdings = [
        _h("CASH:SAV", BrokerSource.CASH, "CASH_SAVINGS", "Cash", AssetClass.DEBT, 500000.0),
        _h("KFINTECH:EQ", BrokerSource.KFINTECH, "EQ", "MF", AssetClass.DOMESTIC_MF, 2500000.0),
        _h("EPF:TCS", BrokerSource.EPF, "EPF_TCS", "EPF", AssetClass.DEBT, 40000000.0),
    ]
    p = AggregatedPortfolio(total_invested_inr=30000000.0, total_current_value_inr=43000000.0, holdings=holdings)
    res = simulate_fire_plan(
        portfolio=p,
        config={
            "current_age": 42,
            "retire_age": 42,
            "life_expectancy": 90,
            "monthly_expense_inr": 250000.0,
            "retiral_unlock_age": 60,
            "passive_income_annual_inr": 0.0,
            "monthly_sip_inr": 0.0,
            "monte_carlo_runs": 60,
            "seed": 42,
        },
        include_stress_tests=False,
        include_withdrawal_schedule=False,
    )
    assert res["fire_summary"]["deterministic_survived"] is False
    assert res["fire_summary"]["deterministic_ruin_age"] is not None
    assert res["fire_summary"]["deterministic_ruin_age"] < 60


def test_monthly_withdrawal_schedule_ppf_1x_fy_and_bear_priority():
    assert DEFAULT_FIRE_CONFIG["monthly_expense_inr"] == 125000.0

    # Strict Bucket 2 bear priority order: Debt/Arbitrage -> Gold -> REIT
    td, tg, tr, rem_d, rem_g, rem_r = _draw_bucket2_priority(600000.0, 400000.0, 300000.0, 500000.0)
    assert td == 400000.0 and tg == 200000.0 and tr == 0.0
    assert rem_d == 0.0 and rem_g == 100000.0 and rem_r == 500000.0

    holdings = [
        _h("CASH:SAV", BrokerSource.CASH, "CASH_SAVINGS", "Liquid Cash", AssetClass.DEBT, 1500000.0),
        _h("DHAN:LIQUID", BrokerSource.DHAN, "LIQUIDBEES", "Nippon Liquid BeES", AssetClass.DEBT, 1200000.0),
        _h("ZERODHA:GOLDBEES", BrokerSource.ZERODHA, "GOLDBEES", "Gold BeES", AssetClass.COMMODITIES, 1500000.0),
        _h("ZERODHA:MINDSPACE", BrokerSource.ZERODHA, "MINDSPACE-RR", "Mindspace REIT", AssetClass.REIT_INVIT, 3000000.0),
        _h("KFINTECH:EQ", BrokerSource.KFINTECH, "PPFCF", "India Flexi Cap", AssetClass.DOMESTIC_MF, 15000000.0),
        _h("PPF:PRIMARY", BrokerSource.PPF, "PPF_PRIMARY", "SBI PPF Primary", AssetClass.DEBT, 2500000.0, owner="Primary"),
        _h("PPF:MEMBER2", BrokerSource.PPF, "PPF_MEMBER2", "SBI PPF Member2", AssetClass.DEBT, 2000000.0, owner="Member2"),
    ]
    p = AggregatedPortfolio(total_invested_inr=18000000.0, total_current_value_inr=26700000.0, holdings=holdings)
    synthetic_lot_idx = {
        "open_lots": [
            {
                "holding_id": "KFINTECH:EQ",
                "symbol": "PPFCF",
                "name": "India Flexi Cap",
                "owner": "Primary",
                "asset_class": "DOMESTIC_MF",
                "units": 100.0,
                "current_value": 500000.0,
                "unrealized_pnl": 100000.0,
                "is_long_term": True,
                "is_sec_112a": True,
                "days_to_ltcg": 0,
            },
            {
                "holding_id": "KFINTECH:EQ",
                "symbol": "PPFCF",
                "name": "India Flexi Cap",
                "owner": "Primary",
                "asset_class": "DOMESTIC_MF",
                "units": 20.0,
                "current_value": 100000.0,
                "unrealized_pnl": 20000.0,
                "is_long_term": True,
                "is_sec_112a": True,
                "days_to_ltcg": 0,
            },
            {
                "holding_id": "KFINTECH:EQ",
                "symbol": "PPFCF_NEW",
                "name": "India Flexi Cap (Recent)",
                "owner": "Member2",
                "asset_class": "DOMESTIC_MF",
                "units": 50.0,
                "current_value": 250000.0,
                "unrealized_pnl": 40000.0,
                "is_long_term": False,
                "is_sec_112a": True,
                "days_to_ltcg": 45,
            },
        ],
        "pan_rem_112a": {"Primary": 125000.0, "Member2": 125000.0},
        "seen_holding_ids": {"KFINTECH:EQ"},
    }
    with patch("modules.fire_engine._extract_lot_index", return_value=synthetic_lot_idx):
        res = simulate_fire_plan(
            portfolio=p,
            config={
                "current_age": 50,
                "retire_age": 52,
                "stop_work_age": 50,
                "monthly_expense_inr": 125000.0,
                "monthly_sip_inr": 80000.0,
                "retiral_monthly_contribution_inr": 45000.0,
                "ppf_unlock_age": 55,
                "monte_carlo_runs": 60,
                "seed": 42,
            },
            include_stress_tests=False,
            include_withdrawal_schedule=True,
        )

    # Firing at 50 drops earned SIP/EPF inflows strictly to 0 immediately
    assert res["timeline"][0]["sip_inflow_inr"] == 0.0
    assert res["timeline"][0]["living_expense_inr"] > 0.0

    # Monthly schedule: 24 rows, cash conservation, max 1 PPF withdrawal per FY per holder
    m_sched = res["monthly_schedule"]
    assert len(m_sched) == 24
    ppf_counts_by_fy = {}
    for row in m_sched:
        expected_close = row["opening_cash_inr"] + row["passive_income_inr"] + row["refill_inflow_inr"] - row["living_expense_inr"] - row["milestone_outflow_inr"]
        if expected_close >= 0:
            assert abs(expected_close - row["closing_cash_inr"]) <= 1.0
        for owner, amt in (row.get("ppf_draws_by_owner") or {}).items():
            if amt > 0:
                key = (row["fy"], owner)
                ppf_counts_by_fy[key] = ppf_counts_by_fy.get(key, 0) + 1
    assert all(cnt <= 1 for cnt in ppf_counts_by_fy.values())

    # Sell ladder, SIP grouping & Bear standby priority order checks
    ladder = res["sell_ladder"]
    assert ladder["summary"]["bear_priority_order"] == ["Arbitrage / Liquid Debt", "Gold", "Overweight REIT / InvIT"]
    standby_priorities = [b["priority"] for b in ladder["bear_standby"]]
    assert standby_priorities == sorted(standby_priorities)
    ppfcf_rows = [t for t in ladder["tranches"] if t["symbol"] == "PPFCF" and t["tax_tier"] == "SEC_112A_FREE"]
    assert len(ppfcf_rows) == 1
    assert ppfcf_rows[0]["proceeds_inr"] == 600000.0  # 2 FIFO lots grouped cleanly

    # Force April PPF need on tight cash to verify proportional Primary/Member2 split
    tight_holdings = [
        _h("CASH:SAV", BrokerSource.CASH, "CASH_SAVINGS", "Liquid Cash", AssetClass.DEBT, 500000.0),
        _h("KFINTECH:EQ", BrokerSource.KFINTECH, "PPFCF", "India Flexi Cap", AssetClass.DOMESTIC_MF, 1500000.0),
        _h("PPF:PRIMARY", BrokerSource.PPF, "PPF_PRIMARY", "SBI PPF Primary", AssetClass.DEBT, 2500000.0, owner="Primary"),
        _h("PPF:MEMBER2", BrokerSource.PPF, "PPF_MEMBER2", "SBI PPF Member2", AssetClass.DEBT, 2000000.0, owner="Member2"),
    ]
    tight_p = AggregatedPortfolio(total_invested_inr=4000000.0, total_current_value_inr=6500000.0, holdings=tight_holdings)
    with patch("modules.fire_engine._extract_lot_index", return_value={"open_lots": [], "pan_rem_112a": {}, "seen_holding_ids": set()}):
        tight_res = simulate_fire_plan(
            portfolio=tight_p,
            config={
                "current_age": 50,
                "retire_age": 50,
                "stop_work_age": 50,
                "monthly_expense_inr": 125000.0,
                "passive_income_annual_inr": 0.0,
                "ppf_unlock_age": 55,
                "monte_carlo_runs": 50,
                "seed": 42,
            },
            include_stress_tests=False,
            include_withdrawal_schedule=True,
        )
    apr_draws = [r["ppf_draws_by_owner"] for r in tight_res["monthly_schedule"] if len(r.get("ppf_draws_by_owner") or {}) == 2]
    assert len(apr_draws) >= 1
    assert apr_draws[0]["Primary"] > 0 and apr_draws[0]["Member2"] > 0
    ratio = apr_draws[0]["Primary"] / apr_draws[0]["Member2"]
    assert 1.15 <= ratio <= 1.35  # 25L / 20L = 1.25 proportional split


if __name__ == "__main__":
    test_fire_baseline_and_retiral_bridge_invariants()
    test_liquid_gap_failure_caught_even_with_locked_retiral()
    test_monthly_withdrawal_schedule_ppf_1x_fy_and_bear_priority()
    print("ALL STEP 4 FIRE ENGINE TESTS PASSED SUCCESSFULLY!")
