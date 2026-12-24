import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.models import AggregatedPortfolio, AssetClass, BrokerSource, CanonicalHolding
from modules.rebalance_engine import (
    LIQUIDITY_LIQUID,
    LIQUIDITY_LOCKED,
    LIQUIDITY_NPS_SWITCH,
    SCOPE_LIQUID,
    SCOPE_TOTAL,
    classify_liquidity_tier,
    compute_allocation_drift,
    compute_bucket_liquidity_breakdown,
    plan_fresh_cash_deployment,
    plan_nps_internal_switch,
    plan_sip_redirects,
    plan_tax_aware_rebalance,
    targets_from_benchmark_blend,
)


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
        invested_value=val_inr * 0.8,
        current_value=val_inr,
        current_value_inr=val_inr,
        unrealized_pnl=val_inr * 0.2,
        pnl_percentage=25.0,
        sub_category=sub_cat,
    )


def test_liquidity_tier_and_bucket_breakdown():
    holdings = [
        _h("DHAN:TCS", BrokerSource.DHAN, "TCS", "TCS Ltd", AssetClass.EQUITY, 300000.0),
        _h("PAASA:DPYA", BrokerSource.PAASA, "DPYA", "ISH DVL MKT PRPTY YLD USD A", AssetClass.ETF, 50000.0, sub_cat="International UCITS ETF (Paasa / IBKR)"),
        _h("PAASA:CASH", BrokerSource.PAASA, "PAASA_USD_WALLET", "Paasa IBKR Cash Wallet", AssetClass.DEBT, 10000.0, sub_cat="Cash & Liquid Reserves (£6.10 GBP)"),
        _h("EPF:TCS", BrokerSource.EPF, "EPF_TCS", "TCS EPF", AssetClass.DEBT, 400000.0),
        _h("PPF:SBI", BrokerSource.PPF, "PPF_SBI", "SBI PPF", AssetClass.DEBT, 100000.0, owner="Member2"),
        _h("NPS:SM008001:TI", BrokerSource.NPS, "HDFC-E-TI", "HDFC NPS Scheme E Tier I", AssetClass.NPS, 80000.0, sub_cat="NPS Tier I (Equity)", acct="PRAN: 123 (Tier I)"),
        _h("NPS:SM008002:TI", BrokerSource.NPS, "HDFC-C-TI", "HDFC NPS Scheme C Tier I", AssetClass.NPS, 40000.0, sub_cat="NPS Tier I (Corporate Debt)", acct="PRAN: 123 (Tier I)"),
        _h("NPS:SM008004:TII", BrokerSource.NPS, "HDFC-E-TII", "HDFC NPS Scheme E Tier II", AssetClass.NPS, 20000.0, sub_cat="NPS Tier II (Equity)", acct="PRAN: 123 (Tier II)"),
    ]

    assert classify_liquidity_tier(holdings[0]) == LIQUIDITY_LIQUID
    assert classify_liquidity_tier(holdings[2]) == LIQUIDITY_LIQUID
    assert classify_liquidity_tier(holdings[3]) == LIQUIDITY_LOCKED
    assert classify_liquidity_tier(holdings[4]) == LIQUIDITY_LOCKED
    assert classify_liquidity_tier(holdings[5]) == LIQUIDITY_NPS_SWITCH
    assert classify_liquidity_tier(holdings[6]) == LIQUIDITY_NPS_SWITCH
    assert classify_liquidity_tier(holdings[7]) == LIQUIDITY_LIQUID

    bd = compute_bucket_liquidity_breakdown(holdings)
    assert bd["summary"]["total_net_worth_inr"] == 1000000.0
    assert bd["summary"]["liquid_deployable_inr"] == 380000.0  # TCS 300k + DPYA 50k + Cash 10k + NPS T2 20k
    assert bd["summary"]["nps_switchable_inr"] == 120000.0   # NPS T1 E 80k + C 40k
    assert bd["summary"]["locked_illiquid_inr"] == 500000.0   # EPF 400k + PPF 100k

    by_cat = {r["category"]: r for r in bd["categories"]}
    assert by_cat["Foreign REIT"]["total_inr"] == 50000.0
    assert by_cat["Cash & Bank Balance"]["total_inr"] == 10000.0
    assert by_cat["India Equity"]["liquid_inr"] == 320000.0  # TCS + NPS T2 Scheme E
    assert by_cat["India Equity"]["nps_switch_inr"] == 80000.0
    assert by_cat["Debt"]["locked_inr"] == 500000.0
    assert by_cat["Debt"]["nps_switch_inr"] == 40000.0

    # Owner slicing parity
    m2_bd = compute_bucket_liquidity_breakdown(holdings, owner_filter="Member2")
    assert m2_bd["summary"]["total_net_worth_inr"] == 100000.0
    assert m2_bd["summary"]["locked_illiquid_inr"] == 100000.0


def test_benchmark_blend_target_sync():
    t = targets_from_benchmark_blend(cash_target_pct=2.0)
    assert abs(sum(t.values()) - 100.0) < 1e-6
    assert t["Cash & Bank Balance"] == 2.0
    assert t["India Equity"] == 39.2  # 40% * 0.98
    assert t["Debt"] == 24.5          # 25% * 0.98
    assert t["Foreign Equity"] == 14.7  # 15% * 0.98
    assert t["Commodities"] == 9.8      # 10% * 0.98
    assert t["India REIT"] > 0.0 and t["India InvIT"] > 0.0


def test_drift_fresh_cash_sip_redirect_and_nps_switch():
    holdings = [
        _h("DHAN:TCS", BrokerSource.DHAN, "TCS", "TCS Ltd", AssetClass.EQUITY, 300000.0),
        _h("CAMS:PGIM", BrokerSource.CAMS, "PGIM_REIT", "PGIM India Global Select Real Estate FoF", AssetClass.INTERNATIONAL_MF, 150000.0),
        _h("EPF:TCS", BrokerSource.EPF, "EPF_TCS", "TCS EPF", AssetClass.DEBT, 400000.0),
        _h("NPS:E:T1", BrokerSource.NPS, "HDFC-E-TI", "HDFC NPS Scheme E Tier I", AssetClass.NPS, 50000.0, sub_cat="NPS Tier I", acct="PRAN: 1 (Tier I)"),
        _h("NPS:C:T1", BrokerSource.NPS, "HDFC-C-TI", "HDFC NPS Scheme C Tier I", AssetClass.NPS, 100000.0, sub_cat="NPS Tier I", acct="PRAN: 1 (Tier I)"),
    ]
    targets = {
        "India Equity": 45.0,
        "Foreign Equity": 10.0,
        "Debt": 30.0,
        "Commodities": 5.0,
        "India REIT": 5.0,
        "India InvIT": 0.0,
        "Foreign REIT": 3.0,
        "Cash & Bank Balance": 2.0,
    }
    drift = compute_allocation_drift(holdings, targets=targets, scope_mode=SCOPE_TOTAL, tolerance_band_pct=2.0)
    rows = {r["category"]: r for r in drift["rows"]}

    # Base = 1,000,000: Debt actual = 500k (50%), target = 300k (30%), EPF 400k locked + NPS Debt 100k internal switch
    assert rows["Debt"]["actual_inr"] == 500000.0
    assert rows["Debt"]["executable_trim_inr"] == 0.0  # NEVER proposes selling EPF!
    assert rows["Debt"]["locked_overweight_inr"] == 100000.0  # 200k overweight - 100k NPS Debt switchable = 100k locked residual
    assert rows["India Equity"]["delta_inr"] == 100000.0  # 450k target - 350k actual

    # NPS Tier I zero-tax switch moves 100k from Debt -> India Equity
    nps_switches = plan_nps_internal_switch(holdings, drift)
    assert len(nps_switches) == 1
    assert nps_switches[0]["amount_inr"] == 100000.0
    assert nps_switches[0]["tax_impact_inr"] == 0.0

    # Fresh cash Rs 1,00,000 reduces drift without any sells
    cash_plan = plan_fresh_cash_deployment(drift, 100000.0)
    assert cash_plan["post_drift_score_pp"] < cash_plan["pre_drift_score_pp"]
    assert abs(sum(a["allocate_inr"] for a in cash_plan["allocations"]) - 100000.0) < 1.0

    # SIP Redirect classifies PGIM Global Real Estate as Foreign REIT & Invesco European as Foreign Equity
    mandates = [
        {"name": "PGIM Global Real Estate", "scheme_name": "PGIM India Global Select Real Estate Securities FoF - Direct Growth", "monthly_amount": 15000.0},
        {"name": "Invesco Pan European", "scheme_name": "Invesco India - Invesco Pan European Equity FoF - Direct Growth", "monthly_amount": 10000.0},
    ]
    sip_plan = plan_sip_redirects(drift, mandates=mandates)
    assert sip_plan["total_monthly_sip_inr"] == 25000.0
    assert sip_plan["redirectable_monthly_inr"] == 15000.0  # Foreign REIT is +12%pp overweight (> 2% band)


def test_tax_aware_sell_lot_ranking_and_guards():
    holdings = [
        _h("DHAN:LOSER", BrokerSource.DHAN, "LOSER", "Loser Stock", AssetClass.EQUITY, 50000.0),
        _h("DHAN:FREE112A", BrokerSource.DHAN, "FREE112A", "Long Term Winner", AssetClass.EQUITY, 200000.0),
        _h("DHAN:AGEDSTCG", BrokerSource.DHAN, "AGEDSTCG", "Soon LTCG Stock", AssetClass.EQUITY, 150000.0),
        _h("PAASA:DPYA", BrokerSource.PAASA, "DPYA", "ISH DVL MKT PRPTY YLD USD A", AssetClass.ETF, 20000.0, sub_cat="UCITS"),
        _h("ZERODHA:GOLDBEES", BrokerSource.ZERODHA, "GOLDBEES", "Nippon Gold BeES", AssetClass.COMMODITIES, 100000.0),
    ]
    portfolio = AggregatedPortfolio(
        total_invested_inr=400000.0,
        total_current_value_inr=520000.0,
        holdings=holdings,
    )
    # Liquid India Equity = 400k (76.9%); target = 40% (~208k) -> sell target ~192k
    # Foreign REIT = 20k (3.85%) target = 0% -> overweight by 20k (< 45k min overseas ticket!)
    targets = {
        "India Equity": 40.0,
        "Foreign Equity": 10.0,
        "Debt": 10.0,
        "Commodities": 40.0,
        "India REIT": 0.0,
        "India InvIT": 0.0,
        "Foreign REIT": 0.0,
        "Cash & Bank Balance": 0.0,
    }
    synthetic_tax_plan = {
        "owner_summaries": {"Primary": {"realized_summary": {"ltcg_exemption_remaining": 125000.0}}},
        "open_lots": [
            {
                "holding_id": "DHAN:AGEDSTCG",
                "symbol": "AGEDSTCG",
                "name": "Soon LTCG Stock",
                "source": "DHAN",
                "owner": "Primary",
                "category_8": "India Equity",
                "buy_date": "2026-01-10",
                "days_held": 325,
                "days_to_ltcg": 41,
                "units": 100.0,
                "current_value": 150000.0,
                "unrealized_pnl": 60000.0,
                "is_long_term": False,
                "is_sec_112a": True,
            },
            {
                "holding_id": "DHAN:LOSER",
                "symbol": "LOSER",
                "name": "Loser Stock",
                "source": "DHAN",
                "owner": "Primary",
                "category_8": "India Equity",
                "buy_date": "2026-08-01",
                "days_held": 120,
                "days_to_ltcg": 245,
                "units": 50.0,
                "current_value": 50000.0,
                "unrealized_pnl": -15000.0,
                "is_long_term": False,
                "is_sec_112a": True,
            },
            {
                "holding_id": "DHAN:FREE112A",
                "symbol": "FREE112A",
                "name": "Long Term Winner",
                "source": "DHAN",
                "owner": "Primary",
                "category_8": "India Equity",
                "buy_date": "2024-01-01",
                "days_held": 900,
                "days_to_ltcg": 0,
                "units": 200.0,
                "current_value": 200000.0,
                "unrealized_pnl": 100000.0,
                "is_long_term": True,
                "is_sec_112a": True,
            },
            {
                "holding_id": "PAASA:DPYA",
                "symbol": "DPYA",
                "name": "ISH DVL MKT PRPTY YLD USD A",
                "source": "PAASA",
                "owner": "Primary",
                "category_8": "Foreign REIT",
                "buy_date": "2024-04-24",
                "days_held": 800,
                "days_to_ltcg": 0,
                "units": 20.0,
                "current_value": 20000.0,
                "unrealized_pnl": 2000.0,
                "is_long_term": True,
                "is_sec_112a": False,
            },
        ],
    }

    plan = plan_tax_aware_rebalance(
        portfolio=portfolio,
        targets=targets,
        scope_mode=SCOPE_LIQUID,
        tolerance_band_pct=2.0,
        allow_stcg=False,
        min_overseas_trade_inr=45000.0,
        tax_plan=synthetic_tax_plan,
        mandates=[],
    )

    sells = plan["sell_trades"]
    # Must pick LOSER (STCL) FIRST, then FREE112A (Sec 112A exempt), NEVER AGEDSTCG (STCG guard)!
    assert len(sells) == 2
    assert sells[0]["symbol"] == "LOSER"
    assert sells[0]["tax_tier"] == "LOSS_STCL"
    assert sells[1]["symbol"] == "FREE112A"
    assert sells[1]["tax_tier"] == "SEC_112A_FREE"
    assert sells[1]["estimated_tax_inr"] == 0.0
    assert plan["tax_summary"]["net_estimated_tax_inr"] == 0.0
    assert plan["tax_summary"]["loss_offset_tax_saved_inr"] == 3000.0  # 20% * 15,000 loss
    assert any(a["symbol"] == "AGEDSTCG" and a["days_to_ltcg"] == 41 for a in plan["deferred_stcg_alerts"])
    assert any(w["symbol"] == "DPYA" for w in plan["commission_warnings"])


if __name__ == "__main__":
    test_liquidity_tier_and_bucket_breakdown()
    test_benchmark_blend_target_sync()
    test_drift_fresh_cash_sip_redirect_and_nps_switch()
    test_tax_aware_sell_lot_ranking_and_guards()
    print("ALL STEP 1, STEP 2 & STEP 3 REBALANCE ENGINE TESTS PASSED SUCCESSFULLY!")
