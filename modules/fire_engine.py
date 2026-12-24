from __future__ import annotations

import json
import math
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from modules.categorizer import map_to_strict_category
from modules.rebalance_engine import (
    LIQUIDITY_LIQUID,
    LIQUIDITY_LOCKED,
    LIQUIDITY_NPS_SWITCH,
    _extract_lot_index,
    _load_sip_mandates_safe,
    _select_tax_minimized_sells,
    classify_liquidity_tier,
    compute_bucket_liquidity_breakdown,
    get_holding_inr_value,
)

BASE_DIR = Path(__file__).resolve().parent.parent

DEFAULT_FIRE_CONFIG: Dict[str, Any] = {
    "current_age": 42,
    "retire_age": 50,
    "stop_work_age": None,  # Hypothetical firing/layoff age; defaults to retire_age when omitted
    "life_expectancy": 90,
    "monthly_expense_inr": 125000.0,
    "inflation_pct": 6.5,
    "post_retire_expense_adj_pct": 0.0,
    "monthly_sip_inr": None,  # Auto-filled from active SIP mandates if omitted
    "sip_stepup_pct": 5.0,
    "retiral_monthly_contribution_inr": 45000.0,
    "retiral_unlock_age": 58,
    "ppf_unlock_age": 52,
    "ppf_annual_withdrawal_enabled": True,
    "ppf_annual_withdrawal_pct": 50.0,
    "cash_buffer_years": 2.5,
    "swr_pct": 3.5,
    "equity_return_pct": 12.0,
    "equity_vol_pct": 17.5,
    "alts_return_pct": 9.5,
    "alts_vol_pct": 10.0,
    "debt_return_pct": 7.6,
    "debt_vol_pct": 2.0,
    "cash_return_pct": 4.0,
    "annual_tax_free_ltcg_inr": 125000.0,
    "ltcg_tax_rate_pct": 12.5,
    "assumed_gain_fraction_on_withdrawal": 0.55,
    "passive_income_annual_inr": None,  # Auto-estimated from REIT payouts, SGB coupons & equity dividends
    "passive_income_growth_pct": 4.0,
    "monte_carlo_runs": 500,
    "seed": 42,
}


def _classify_bucket2_subpool(cat: str) -> str:
    if "REIT" in cat or "InvIT" in cat:
        return "reit"
    if cat == "Commodities":
        return "gold"
    return "debt"


def _estimate_passive_profile(
    holdings: Iterable[Any],
    breakdown: Dict[str, Any],
    tenant_id: Optional[str] = None,
) -> Tuple[float, List[float]]:
    """
    Estimate recurring annual passive cashflow plus a 12-month calendar distribution (index 0=Jan..11=Dec)
    reflecting quarterly REIT/InvIT payouts, semi-annual SGB coupons, and equity dividends.
    """
    reit_by_month = [0.0] * 12
    reit_payout_12m = 0.0
    cutoff = date.today() - timedelta(days=366)
    reit_raw: Optional[Dict[str, Any]] = None
    if tenant_id:
        from modules.tenant_context import get_tenant_reit_payouts
        reit_raw = get_tenant_reit_payouts(tenant_id)
    else:
        reit_path = BASE_DIR / "data" / "reit_payouts.json"
        if reit_path.exists():
            try:
                reit_raw = json.loads(reit_path.read_text(encoding="utf-8"))
            except Exception:
                reit_raw = None

    if isinstance(reit_raw, dict):
        for entries in reit_raw.values():
            for item in entries or []:
                if not item.get("is_included", True):
                    continue
                dt_s = str(item.get("date") or "")[:10]
                try:
                    d = datetime.strptime(dt_s, "%Y-%m-%d").date()
                    if d >= cutoff:
                        amt = float(item.get("amount") or 0.0)
                        reit_payout_12m += amt
                        reit_by_month[d.month - 1] += amt
                except Exception:
                    pass

    by_cat = {r["category"]: r for r in breakdown.get("categories", [])}
    reit_invit_val = by_cat.get("India REIT", {}).get("total_inr", 0.0) + by_cat.get("India InvIT", {}).get("total_inr", 0.0)
    if reit_payout_12m <= 0 and reit_invit_val > 0:
        reit_payout_12m = reit_invit_val * 0.065
        for q_m in (1, 4, 7, 10):  # Feb, May, Aug, Nov typical REIT distribution months
            reit_by_month[q_m] = reit_payout_12m / 4.0

    eq_liquid = (
        by_cat.get("India Equity", {}).get("liquid_inr", 0.0)
        + by_cat.get("Foreign Equity", {}).get("liquid_inr", 0.0)
    )
    eq_div_est = eq_liquid * 0.008  # Conservative 0.8% trailing cash dividend yield on direct/MF equity

    sgb_coupon_est = 0.0
    sgb_by_month = [0.0] * 12
    sgb_months_map: Dict[str, int] = {}
    if not tenant_id:
        sgb_tsv = BASE_DIR / "data" / "sgb_transactions_master.tsv"
        if sgb_tsv.exists():
            try:
                for line in sgb_tsv.read_text(encoding="utf-8", errors="ignore").splitlines()[1:]:
                    parts = line.split("\t")
                    if len(parts) >= 3:
                        dt_str = parts[0].strip()
                        sym_key = parts[2].strip().upper()
                        for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%m-%d-%Y"):
                            try:
                                d = datetime.strptime(dt_str, fmt).date()
                                sgb_months_map.setdefault(sym_key, d.month)
                                break
                            except Exception:
                                pass
            except Exception:
                pass

    for h in holdings or []:
        sym = str(getattr(h, "symbol", None) or (h.get("symbol") if isinstance(h, dict) else "") or "").upper()
        if "SGB" in sym:
            inv_v = float(getattr(h, "invested_value", 0.0) if not isinstance(h, dict) else h.get("invested_value", 0.0) or 0.0)
            annual_c = inv_v * 0.025
            sgb_coupon_est += annual_c
            m1 = sgb_months_map.get(sym) or sgb_months_map.get(f"{sym}.NS") or 6
            m2 = ((m1 + 5) % 12) + 1
            sgb_by_month[m1 - 1] += annual_c / 2.0
            sgb_by_month[m2 - 1] += annual_c / 2.0

    total_annual = round(reit_payout_12m + eq_div_est + sgb_coupon_est, 2)
    if total_annual <= 0:
        return 0.0, [1.0 / 12.0] * 12

    combined_m = [
        reit_by_month[i] + sgb_by_month[i] + (eq_div_est / 12.0)
        for i in range(12)
    ]
    c_sum = sum(combined_m)
    weights = [v / c_sum for v in combined_m] if c_sum > 0 else [1.0 / 12.0] * 12
    return total_annual, weights


def _estimate_annual_passive_income(holdings: Iterable[Any], breakdown: Dict[str, Any]) -> float:
    """Estimate recurring annual passive cashflow from trailing REIT payouts, SGB interest, and equity yield."""
    total, _ = _estimate_passive_profile(holdings, breakdown)
    return total


def build_fire_baseline_from_portfolio(
    portfolio: Any,
    owner_filter: str = "ALL",
    tenant_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Convert live consolidated portfolio holdings into 4 FIRE pools:
    - bucket1_cash: Liquid Cash & Bank Balance
    - bucket2_income_alts: Liquid REITs, InvITs, Commodities, Liquid Debt, NPS Tier II Debt
    - bucket3_growth_eq: Liquid India Equity, Foreign Equity, NPS Tier II Equity
    - locked_retiral / locked_ppf: EPF, Superannuation, Gratuity, Insurance, NPS Tier I (age-gated) + PPF
    """
    holdings = (portfolio.get("holdings") if isinstance(portfolio, dict) else getattr(portfolio, "holdings", [])) or []
    breakdown = compute_bucket_liquidity_breakdown(holdings, owner_filter=owner_filter)

    bucket1_cash = 0.0
    bucket2_alts = 0.0
    b2_subpools: Dict[str, float] = {"debt": 0.0, "gold": 0.0, "reit": 0.0}
    bucket3_eq = 0.0
    locked_retiral = 0.0
    locked_ppf = 0.0
    ppf_by_owner: Dict[str, float] = {}
    clean_owner = (owner_filter or "ALL").strip()

    for h in holdings:
        owner = str(h.get("owner") if isinstance(h, dict) else getattr(h, "owner", "Primary") or "Primary").strip()
        if clean_owner.upper() != "ALL" and owner.lower() != clean_owner.lower():
            continue
        val = get_holding_inr_value(h)
        if val <= 0:
            continue
        cat = map_to_strict_category(h)
        tier = classify_liquidity_tier(h)
        src = str((h.get("source") if isinstance(h, dict) else getattr(h, "source", "")) or "").upper()
        if "." in src:
            src = src.split(".")[-1]

        if tier == LIQUIDITY_LOCKED:
            if src == "PPF":
                locked_ppf += val
                ppf_by_owner[owner] = ppf_by_owner.get(owner, 0.0) + val
            else:
                locked_retiral += val
        elif tier == LIQUIDITY_NPS_SWITCH:
            # NPS Tier I stays age-gated until retirement age
            locked_retiral += val
        else:
            if cat == "Cash & Bank Balance":
                bucket1_cash += val
            elif cat in ("India Equity", "Foreign Equity"):
                bucket3_eq += val
            else:
                # India REIT, India InvIT, Foreign REIT, Commodities, Liquid Debt
                bucket2_alts += val
                b2_subpools[_classify_bucket2_subpool(cat)] += val

    sip_mandates = _load_sip_mandates_safe()
    monthly_sip_default = round(sum(float(m.get("monthly_amount") or m.get("amount") or 0.0) for m in sip_mandates), 2)
    annual_passive_est, passive_month_weights = _estimate_passive_profile(holdings, breakdown, tenant_id=tenant_id)

    liquid_total = bucket1_cash + bucket2_alts + bucket3_eq
    locked_total = locked_retiral + locked_ppf
    return {
        "owner_filter": breakdown["owner_filter"],
        "starting_pools": {
            "bucket1_cash_inr": round(bucket1_cash, 2),
            "bucket2_income_alts_inr": round(bucket2_alts, 2),
            "bucket2_subpools": {k: round(v, 2) for k, v in b2_subpools.items()},
            "bucket3_growth_eq_inr": round(bucket3_eq, 2),
            "liquid_total_inr": round(liquid_total, 2),
            "locked_retiral_inr": round(locked_retiral, 2),
            "locked_ppf_inr": round(locked_ppf, 2),
            "ppf_accounts": {k: round(v, 2) for k, v in ppf_by_owner.items()},
            "locked_total_inr": round(locked_total, 2),
            "total_corpus_inr": round(liquid_total + locked_total, 2),
        },
        "observed_monthly_sip_inr": monthly_sip_default,
        "observed_annual_passive_income_inr": annual_passive_est,
        "passive_month_weights": passive_month_weights,
    }


def _merge_fire_config(config: Optional[Dict[str, Any]], baseline: Dict[str, Any]) -> Dict[str, Any]:
    cfg = dict(DEFAULT_FIRE_CONFIG)
    if config:
        for k, v in config.items():
            if v is not None:
                cfg[k] = v

    if cfg.get("monthly_sip_inr") is None:
        cfg["monthly_sip_inr"] = baseline.get("observed_monthly_sip_inr", 0.0)
    if cfg.get("passive_income_annual_inr") is None:
        cfg["passive_income_annual_inr"] = baseline.get("observed_annual_passive_income_inr", 0.0)

    cfg["current_age"] = int(cfg["current_age"])
    cfg["retire_age"] = max(cfg["current_age"], int(cfg["retire_age"]))
    if cfg.get("stop_work_age") is None:
        cfg["stop_work_age"] = cfg["retire_age"]
    else:
        cfg["stop_work_age"] = max(cfg["current_age"], int(cfg["stop_work_age"]))
    cfg["life_expectancy"] = max(cfg["retire_age"] + 5, int(cfg["life_expectancy"]))
    cfg["retiral_unlock_age"] = max(cfg["current_age"], int(cfg["retiral_unlock_age"]))
    cfg["ppf_unlock_age"] = max(cfg["current_age"], int(cfg["ppf_unlock_age"]))
    cfg["ppf_annual_withdrawal_enabled"] = bool(cfg.get("ppf_annual_withdrawal_enabled", True))
    cfg["ppf_annual_withdrawal_pct"] = max(0.0, min(100.0, float(cfg.get("ppf_annual_withdrawal_pct", 50.0))))
    return cfg


def _milestone_map(milestones: Optional[List[Dict[str, Any]]], start_year: int, default_infl: float) -> Dict[int, List[Dict[str, Any]]]:
    by_year_idx: Dict[int, List[Dict[str, Any]]] = {}
    for m in milestones or []:
        yr = int(m.get("year") or start_year)
        amt_today = max(0.0, float(m.get("amount_today_inr") or m.get("amount_inr") or 0.0))
        if amt_today <= 0:
            continue
        idx = max(0, yr - start_year)
        infl = float(m.get("inflation_pct") if m.get("inflation_pct") is not None else default_infl) / 100.0
        inflated_amt = amt_today * ((1.0 + infl) ** idx)
        by_year_idx.setdefault(idx, []).append({
            "name": str(m.get("name") or "Milestone"),
            "amount_today_inr": round(amt_today, 2),
            "inflated_inr": round(inflated_amt, 2),
        })
    return by_year_idx


def _estimate_withdrawal_tax(
    net_needed: float,
    tax_free_ltcg: float,
    ltcg_rate: float,
    gain_fraction: float,
) -> Tuple[float, float]:
    """Compute (gross_withdrawal, tax_paid) using Indian Sec 112A exemption + 12.5% LTCG approximation."""
    if net_needed <= 0:
        return 0.0, 0.0
    eff_gain_ratio = max(0.0, min(0.95, gain_fraction))
    eff_tax_slope = eff_gain_ratio * (ltcg_rate / 100.0)
    if eff_tax_slope <= 0:
        return net_needed, 0.0

    # Max net withdrawal whose gain fits completely inside tax_free_ltcg
    max_free_gross = (tax_free_ltcg / eff_gain_ratio) if eff_gain_ratio > 0 else net_needed
    if net_needed <= max_free_gross:
        return net_needed, 0.0

    # Gross * (1 - eff_tax_slope) + eff_tax_slope * max_free_gross = net_needed
    denom = max(0.5, 1.0 - eff_tax_slope)
    gross = (net_needed - eff_tax_slope * max_free_gross) / denom
    gross = max(net_needed, gross)
    tax = gross - net_needed
    return gross, tax


def _draw_bucket2_priority(
    req: float,
    b2_debt: float,
    b2_gold: float,
    b2_reit: float,
) -> Tuple[float, float, float, float, float, float]:
    """Draw Bucket 2 strictly in Arbitrage/Debt -> Gold -> Overweight REIT order."""
    rem = max(0.0, req)
    take_debt = min(b2_debt, rem)
    b2_debt -= take_debt
    rem -= take_debt

    take_gold = min(b2_gold, rem)
    b2_gold -= take_gold
    rem -= take_gold

    take_reit = min(b2_reit, rem)
    b2_reit -= take_reit
    return take_debt, take_gold, take_reit, b2_debt, b2_gold, b2_reit


def _simulate_single_path(
    pools: Dict[str, Any],
    cfg: Dict[str, Any],
    ms_by_idx: Dict[int, List[Dict[str, Any]]],
    start_year: int,
    shock_series: Optional[List[Tuple[float, float, float, float]]] = None,
    record_timeline: bool = False,
) -> Dict[str, Any]:
    """Run 1 complete year-by-year path across Liquid Buckets 1/2/3, 1x/FY PPF Bridge, and Retiral Vaults."""
    b1_cash = float(pools["bucket1_cash_inr"])
    b2_alts_init = float(pools["bucket2_income_alts_inr"])
    sub_raw = pools.get("bucket2_subpools") or {}
    sub_sum = float(sub_raw.get("debt", 0.0)) + float(sub_raw.get("gold", 0.0)) + float(sub_raw.get("reit", 0.0))
    if sub_sum > 0:
        b2_debt = float(sub_raw.get("debt", 0.0))
        b2_gold = float(sub_raw.get("gold", 0.0))
        b2_reit = float(sub_raw.get("reit", 0.0))
    else:
        b2_debt = b2_alts_init * 0.25
        b2_gold = b2_alts_init * 0.35
        b2_reit = max(0.0, b2_alts_init - b2_debt - b2_gold)

    b3_eq = float(pools["bucket3_growth_eq_inr"])
    locked_ret = float(pools["locked_retiral_inr"])
    ppf_raw = pools.get("ppf_accounts") or {}
    if ppf_raw and sum(float(v) for v in ppf_raw.values()) > 0:
        ppf_owners: Dict[str, float] = {str(k): float(v) for k, v in ppf_raw.items() if float(v) > 0}
    elif float(pools.get("locked_ppf_inr") or 0.0) > 0:
        ppf_owners = {"PPF": float(pools["locked_ppf_inr"])}
    else:
        ppf_owners = {}

    cur_age = int(cfg["current_age"])
    ret_age = int(cfg["retire_age"])
    stop_work_age = int(cfg.get("stop_work_age") or ret_age)
    effective_stop_age = min(ret_age, stop_work_age)
    end_age = int(cfg["life_expectancy"])
    retiral_unlock = int(cfg["retiral_unlock_age"])
    ppf_unlock = int(cfg["ppf_unlock_age"])
    ppf_annual_enabled = bool(cfg.get("ppf_annual_withdrawal_enabled", True))
    ppf_cap_frac = max(0.0, min(1.0, float(cfg.get("ppf_annual_withdrawal_pct", 50.0)) / 100.0))

    base_annual_exp = float(cfg["monthly_expense_inr"]) * 12.0
    infl_base = float(cfg["inflation_pct"]) / 100.0
    stepdown_mult = 1.0 + (float(cfg.get("post_retire_expense_adj_pct", 0.0)) / 100.0)
    monthly_sip = float(cfg.get("monthly_sip_inr") or 0.0)
    sip_step = float(cfg.get("sip_stepup_pct") or 0.0) / 100.0
    ret_contrib = float(cfg.get("retiral_monthly_contribution_inr") or 0.0) * 12.0
    buf_years = max(0.0, float(cfg.get("cash_buffer_years", 2.5)))

    r_eq_mean = float(cfg["equity_return_pct"]) / 100.0
    r_alt_mean = float(cfg["alts_return_pct"]) / 100.0
    r_debt_mean = float(cfg["debt_return_pct"]) / 100.0
    r_cash_mean = float(cfg["cash_return_pct"]) / 100.0

    passive_base = float(cfg.get("passive_income_annual_inr") or 0.0)
    passive_g = float(cfg.get("passive_income_growth_pct", 4.0)) / 100.0
    tax_free_base = float(cfg.get("annual_tax_free_ltcg_inr", 125000.0))
    ltcg_rate = float(cfg.get("ltcg_tax_rate_pct", 12.5))
    gain_frac = float(cfg.get("assumed_gain_fraction_on_withdrawal", 0.55))

    rows: List[Dict[str, Any]] = []
    cum_infl = 1.0
    ruin_age: Optional[int] = None
    liquid_history: List[float] = []
    total_history: List[float] = []

    horizon = end_age - cur_age
    for idx in range(horizon + 1):
        age = cur_age + idx
        cal_year = start_year + idx

        if shock_series and idx < len(shock_series):
            r_eq, r_alt, r_debt, infl_yr = shock_series[idx]
        else:
            r_eq, r_alt, r_debt, infl_yr = r_eq_mean, r_alt_mean, r_debt_mean, infl_base

        if idx > 0:
            cum_infl *= (1.0 + infl_yr)

        # 1. Age-Gated Unlocks at start of target age
        unlocked_events: List[str] = []
        retiral_unlocked_amt = 0.0
        locked_ppf_tot = sum(ppf_owners.values())
        if age == ppf_unlock and locked_ppf_tot > 0:
            b2_debt += locked_ppf_tot
            unlocked_events.append(f"PPF Unlocked (+₹{locked_ppf_tot:,.0f})")
            ppf_owners = {}
        if age == retiral_unlock and locked_ret > 0:
            b2_debt += locked_ret * 0.5
            b3_eq += locked_ret * 0.5
            retiral_unlocked_amt = locked_ret
            unlocked_events.append(f"Retiral Unlocked (+₹{locked_ret:,.0f})")
            locked_ret = 0.0
        unlocked_note = " | ".join(unlocked_events) if unlocked_events else None

        # 2. Earned inflows (strict zero once stop_work_age reached) vs spending & passive cashflow
        is_retired = age >= effective_stop_age
        sip_inflow = 0.0
        ret_inflow = 0.0
        living_spend = 0.0
        passive_inc = passive_base * ((1.0 + passive_g) ** idx)
        tax_paid = 0.0

        milestone_items = ms_by_idx.get(idx, [])
        milestone_out = sum(m["inflated_inr"] for m in milestone_items)

        if not is_retired:
            sip_inflow = monthly_sip * 12.0 * ((1.0 + sip_step) ** idx)
            ret_inflow = ret_contrib
            b3_eq += sip_inflow * 0.80
            b2_debt += sip_inflow * 0.20
            locked_ret += ret_inflow
        else:
            living_spend = base_annual_exp * cum_infl * stepdown_mult

        total_outflow_need = living_spend + milestone_out
        net_need_from_corpus = max(0.0, total_outflow_need - (passive_inc if is_retired else 0.0))

        # 3. 3-Bucket Withdrawal + Per-Owner 1x/FY Tax-Free PPF Bridge
        from_cash = 0.0
        from_ppf = 0.0
        from_ppf_by_owner: Dict[str, float] = {}
        take_debt = 0.0
        take_gold = 0.0
        take_reit = 0.0
        take_b3 = 0.0
        from_market = 0.0
        refill_amt = 0.0

        if net_need_from_corpus > 0:
            if is_retired:
                take_b1 = min(b1_cash, net_need_from_corpus)
            else:
                take_b1 = min(max(0.0, b1_cash - base_annual_exp * 0.5 * cum_infl), net_need_from_corpus)
            b1_cash -= take_b1
            from_cash = take_b1
            rem_need = net_need_from_corpus - take_b1

            sec112a_free_gross = (tax_free_base * (1.0 + 0.03 * min(idx, 20))) / max(0.1, gain_frac)
            if rem_need > 0 and ppf_annual_enabled and sum(ppf_owners.values()) > 0 and (r_eq < 0 or rem_need > sec112a_free_gross):
                ppf_need = rem_need if r_eq < 0 else max(0.0, rem_need - sec112a_free_gross)
                for p_owner, p_bal in list(ppf_owners.items()):
                    if ppf_need <= 0:
                        break
                    max_allowed = p_bal * ppf_cap_frac if age < ppf_unlock else p_bal
                    draw_p = min(max_allowed, ppf_need)
                    if draw_p > 0:
                        ppf_owners[p_owner] = max(0.0, p_bal - draw_p)
                        from_ppf += draw_p
                        from_ppf_by_owner[p_owner] = round(draw_p, 2)
                        ppf_need -= draw_p
                        rem_need -= draw_p

            if rem_need > 0:
                gross_req, tax_paid = _estimate_withdrawal_tax(
                    rem_need,
                    tax_free_base * (1.0 + 0.03 * min(idx, 20)),
                    ltcg_rate,
                    gain_frac,
                )
                b2_alts_now = b2_debt + b2_gold + b2_reit
                if r_eq < 0:
                    take_debt, take_gold, take_reit, b2_debt, b2_gold, b2_reit = _draw_bucket2_priority(
                        gross_req, b2_debt, b2_gold, b2_reit
                    )
                    take_b2 = take_debt + take_gold + take_reit
                    take_b3 = min(b3_eq, gross_req - take_b2)
                    b3_eq -= take_b3
                else:
                    total_mkt = b2_alts_now + b3_eq
                    if total_mkt > 0:
                        share_b3 = b3_eq / total_mkt
                        take_b3 = min(b3_eq, gross_req * share_b3)
                        b3_eq -= take_b3
                        req_b2 = gross_req - take_b3
                        take_debt, take_gold, take_reit, b2_debt, b2_gold, b2_reit = _draw_bucket2_priority(
                            req_b2, b2_debt, b2_gold, b2_reit
                        )
                        take_b2 = take_debt + take_gold + take_reit
                        left = gross_req - take_b3 - take_b2
                        if left > 0 and b3_eq > 0:
                            extra_b3 = min(b3_eq, left)
                            b3_eq -= extra_b3
                            take_b3 += extra_b3
                    else:
                        take_b2 = take_b3 = 0.0
                actual_drawn = take_b2 + take_b3
                from_market = actual_drawn
                if actual_drawn + 1.0 < gross_req and ruin_age is None:
                    ruin_age = age

        # 4. Compound returns at end of year
        b1_cash = max(0.0, b1_cash * (1.0 + r_cash_mean))
        b2_debt = max(0.0, b2_debt * (1.0 + r_debt_mean))
        b2_gold = max(0.0, b2_gold * (1.0 + r_alt))
        b2_reit = max(0.0, b2_reit * (1.0 + r_alt))
        b3_eq = max(0.0, b3_eq * (1.0 + r_eq))
        locked_ret = max(0.0, locked_ret * (1.0 + r_debt))
        for p_owner in list(ppf_owners.keys()):
            ppf_owners[p_owner] = max(0.0, ppf_owners[p_owner] * (1.0 + r_debt))

        # 5. Opportunistic Bucket 1 Cash Refill in positive equity years
        b2_alts = b2_debt + b2_gold + b2_reit
        if is_retired and r_eq >= 0 and buf_years > 0:
            next_spend_est = base_annual_exp * cum_infl * (1.0 + infl_base) * stepdown_mult
            desired_b1 = buf_years * next_spend_est
            refill_gap = max(0.0, desired_b1 - b1_cash)
            if refill_gap > 1000.0 and (b2_alts + b3_eq) > refill_gap * 2.0:
                refill_from_b3 = min(b3_eq * 0.15, refill_gap * 0.65)
                req_b2_ref = min(b2_alts * 0.15, refill_gap - refill_from_b3)
                rd, rg, rr, b2_debt, b2_gold, b2_reit = _draw_bucket2_priority(req_b2_ref, b2_debt, b2_gold, b2_reit)
                refill_from_b2 = rd + rg + rr
                b3_eq -= refill_from_b3
                b2_alts = b2_debt + b2_gold + b2_reit
                refill_amt = refill_from_b3 + refill_from_b2
                b1_cash += refill_amt

        locked_ppf_end = sum(ppf_owners.values())
        liquid_end = b1_cash + b2_alts + b3_eq
        locked_end = locked_ret + locked_ppf_end
        total_end = liquid_end + locked_end

        liquid_history.append(round(liquid_end, 2))
        total_history.append(round(total_end, 2))

        if record_timeline:
            phase = "Accumulation"
            if is_retired:
                if age < ppf_unlock:
                    phase = "Early-FIRE Bridge"
                elif age < retiral_unlock:
                    phase = "Liquid + PPF Bridge"
                else:
                    phase = "Post-Unlock Full Pool"
            actions = []
            if from_cash > 0:
                actions.append("Draw Cash")
            if from_ppf > 0:
                actions.append("PPF 1x/FY EEE")
            if take_b3 > 0:
                actions.append("Sec 112A / Eq")
            if (take_debt + take_gold + take_reit) > 0:
                actions.append("Debt/Gold/REIT")
            if refill_amt > 0:
                actions.append("Refill Cash")
            rows.append({
                "year": cal_year,
                "age": age,
                "is_retired": is_retired,
                "phase": phase,
                "liquid_corpus_inr": round(liquid_end, 2),
                "locked_corpus_inr": round(locked_end, 2),
                "total_corpus_inr": round(total_end, 2),
                "bucket1_cash_inr": round(b1_cash, 2),
                "bucket2_alts_inr": round(b2_alts, 2),
                "bucket3_equity_inr": round(b3_eq, 2),
                "ppf_end_inr": round(locked_ppf_end, 2),
                "ppf_end_by_owner": {k: round(v, 2) for k, v in ppf_owners.items()},
                "sip_inflow_inr": round(sip_inflow + ret_inflow, 2),
                "living_expense_inr": round(living_spend, 2),
                "milestone_outflow_inr": round(milestone_out, 2),
                "passive_income_inr": round(passive_inc if is_retired else 0.0, 2),
                "net_need_inr": round(net_need_from_corpus, 2),
                "from_cash_bucket_inr": round(from_cash, 2),
                "from_ppf_inr": round(from_ppf, 2),
                "from_ppf_by_owner": from_ppf_by_owner,
                "from_b2_debt_inr": round(take_debt, 2),
                "from_b2_gold_inr": round(take_gold, 2),
                "from_b2_reit_inr": round(take_reit, 2),
                "from_bucket2_alts_inr": round(take_debt + take_gold + take_reit, 2),
                "from_bucket3_equity_inr": round(take_b3, 2),
                "from_market_bucket_inr": round(from_market, 2),
                "bucket1_refill_inr": round(refill_amt, 2),
                "retiral_unlocked_inr": round(retiral_unlocked_amt, 2),
                "estimated_tax_inr": round(tax_paid, 2),
                "unlocked_event": unlocked_note,
                "primary_action": " + ".join(actions) if actions else ("Compounding" if not is_retired else "Covered by Passive"),
            })

    return {
        "rows": rows,
        "liquid_history": liquid_history,
        "total_history": total_history,
        "ruin_age": ruin_age,
        "survived": ruin_age is None,
        "ending_total_inr": round(total_history[-1] if total_history else 0.0, 2),
    }


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f))


def _compute_fire_milestones(
    pools: Dict[str, float],
    cfg: Dict[str, Any],
    det_rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute Lean / Regular / Fat FIRE targets, Coast FIRE age, and Years to FIRE."""
    annual_exp = float(cfg["monthly_expense_inr"]) * 12.0 * (1.0 + float(cfg.get("post_retire_expense_adj_pct", 0.0)) / 100.0)
    swr = max(1.0, float(cfg.get("swr_pct", 3.5)))
    infl = float(cfg["inflation_pct"]) / 100.0
    cur_age = int(cfg["current_age"])
    ret_age = int(cfg["retire_age"])

    regular_fire_today = round(annual_exp / (swr / 100.0), 2)
    lean_fire_today = round(annual_exp * 0.75 * 25.0, 2)
    fat_fire_today = round(annual_exp * 40.0, 2)

    cur_total = float(pools["total_corpus_inr"])
    cur_liquid = float(pools["liquid_total_inr"])
    readiness_pct = round((cur_total / regular_fire_today * 100.0) if regular_fire_today > 0 else 0.0, 2)

    # Blended nominal portfolio growth rate for Coast FIRE discounting
    tot = max(1.0, cur_total)
    blended_r = (
        (pools["bucket3_growth_eq_inr"] * float(cfg["equity_return_pct"])
         + pools["bucket2_income_alts_inr"] * float(cfg["alts_return_pct"])
         + (pools["locked_retiral_inr"] + pools["locked_ppf_inr"]) * float(cfg["debt_return_pct"])
         + pools["bucket1_cash_inr"] * float(cfg["cash_return_pct"]))
        / tot
    ) / 100.0

    # Coast FIRE: what corpus today compounds at blended_r to cover inflated Regular FIRE at age 60
    age_60_yrs = max(0, 60 - cur_age)
    target_at_60 = regular_fire_today * ((1.0 + infl) ** age_60_yrs)
    coast_fire_today = round(target_at_60 / ((1.0 + max(0.01, blended_r)) ** age_60_yrs), 2)
    coast_fire_achieved = cur_total >= coast_fire_today

    # Years to Regular FIRE: 0 if achieved today, else end-of-year idx+1 crossing vs inflated target
    fire_age_reached: Optional[int] = None
    if cur_total >= regular_fire_today:
        fire_age_reached = cur_age
    else:
        for idx, row in enumerate(det_rows):
            needed_yr = regular_fire_today * ((1.0 + infl) ** (idx + 1))
            if row["total_corpus_inr"] >= needed_yr:
                fire_age_reached = row["age"] + 1
                break

    years_to_fire = max(0, fire_age_reached - cur_age) if fire_age_reached is not None else None
    years_to_target_retire = max(0, ret_age - cur_age)

    return {
        "annual_expense_today_inr": round(annual_exp, 2),
        "swr_pct": swr,
        "lean_fire_today_inr": lean_fire_today,
        "regular_fire_today_inr": regular_fire_today,
        "fat_fire_today_inr": fat_fire_today,
        "coast_fire_today_inr": coast_fire_today,
        "coast_fire_achieved": coast_fire_achieved,
        "readiness_pct": readiness_pct,
        "fire_age_reached": fire_age_reached,
        "years_to_fire": years_to_fire,
        "years_to_target_retire": years_to_target_retire,
        "blended_nominal_return_pct": round(blended_r * 100.0, 2),
        "liquid_bridge_ratio_pct": round((cur_liquid / tot * 100.0), 2),
    }


def _shift_year_month(base_yr: int, base_mo: int, offset_months: int) -> Tuple[int, int]:
    total_m = (base_yr * 12 + (base_mo - 1)) + offset_months
    return total_m // 12, (total_m % 12) + 1


def _build_monthly_withdrawal_schedule(
    pools: Dict[str, Any],
    cfg: Dict[str, Any],
    baseline: Dict[str, Any],
    det_rows: List[Dict[str, Any]],
    ms_by_idx: Dict[int, List[Dict[str, Any]]],
    months: int = 24,
) -> List[Dict[str, Any]]:
    """
    Build a 24-month calendar withdrawal & Bucket 1 Cash refill schedule starting at stop_work_age.
    Enforces strict 1x/FY per-account PPF withdrawal in early April, Q4 Sec 112A harvest in Feb/Mar,
    and 15-month Cash Buffer floor replenishment using Arbitrage/Debt -> Gold -> REITs priority.
    """
    cur_age = int(cfg["current_age"])
    ret_age = int(cfg["retire_age"])
    stop_work_age = min(ret_age, int(cfg.get("stop_work_age") or ret_age))
    years_wait = max(0, stop_work_age - cur_age)

    today = date.today()
    start_cal_yr = today.year + years_wait
    start_cal_mo = today.month if years_wait == 0 else 4  # Start from current month if today, else Apr FY start

    # Starting balances at the onset of stop_work_age
    if years_wait == 0 or not det_rows:
        b1_cash = float(pools.get("bucket1_cash_inr", 0.0))
        sub = pools.get("bucket2_subpools") or {}
        b2_debt = float(sub.get("debt", 0.0))
        b2_gold = float(sub.get("gold", 0.0))
        b2_reit = float(sub.get("reit", 0.0))
        b3_eq = float(pools.get("bucket3_growth_eq_inr", 0.0))
        ppf_accounts = {str(k): float(v) for k, v in (pools.get("ppf_accounts") or {}).items() if float(v) > 0}
        if not ppf_accounts and float(pools.get("locked_ppf_inr") or 0.0) > 0:
            ppf_accounts = {"PPF": float(pools["locked_ppf_inr"])}
    else:
        prior_row = det_rows[min(years_wait - 1, len(det_rows) - 1)]
        b1_cash = float(prior_row.get("bucket1_cash_inr", pools.get("bucket1_cash_inr", 0.0)))
        b2_tot = float(prior_row.get("bucket2_alts_inr", pools.get("bucket2_income_alts_inr", 0.0)))
        b2_debt, b2_gold, b2_reit = b2_tot * 0.25, b2_tot * 0.35, b2_tot * 0.40
        b3_eq = float(prior_row.get("bucket3_equity_inr", pools.get("bucket3_growth_eq_inr", 0.0)))
        ppf_accounts = {str(k): float(v) for k, v in (prior_row.get("ppf_end_by_owner") or {}).items() if float(v) > 0}

    month_weights = list(baseline.get("passive_month_weights") or [1.0 / 12.0] * 12)
    base_monthly_exp = float(cfg["monthly_expense_inr"])
    infl_m = float(cfg["inflation_pct"]) / 100.0
    stepdown = 1.0 + (float(cfg.get("post_retire_expense_adj_pct", 0.0)) / 100.0)
    passive_base = float(cfg.get("passive_income_annual_inr") or 0.0)
    passive_g = float(cfg.get("passive_income_growth_pct", 4.0)) / 100.0
    tax_free_112a = float(cfg.get("annual_tax_free_ltcg_inr", 125000.0))
    gain_frac = max(0.15, float(cfg.get("assumed_gain_fraction_on_withdrawal", 0.55)))
    ppf_enabled = bool(cfg.get("ppf_annual_withdrawal_enabled", True))
    ppf_cap_frac = max(0.0, min(1.0, float(cfg.get("ppf_annual_withdrawal_pct", 50.0)) / 100.0))
    buf_years = max(1.25, float(cfg.get("cash_buffer_years", 2.5)))

    n_adult_ppf = max(1, len(ppf_accounts)) if ppf_accounts else 2
    sec112a_used_fy: Dict[int, bool] = {}
    ppf_used_fy: Dict[str, Dict[int, bool]] = {k: {} for k in ppf_accounts}
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    schedule: List[Dict[str, Any]] = []
    for m_idx in range(months):
        yr, mo = _shift_year_month(start_cal_yr, start_cal_mo, m_idx)
        age_now = cur_age + (yr - today.year)
        yr_offset = max(0, yr - today.year)
        fy_start_yr = yr if mo >= 4 else yr - 1
        fy_label = f"FY{str(fy_start_yr)[-2:]}-{str(fy_start_yr + 1)[-2:]}"

        monthly_spend = base_monthly_exp * ((1.0 + infl_m) ** yr_offset) * stepdown
        # Attribute any milestone for that year once in October (or first active month)
        ms_out = 0.0
        if mo == 10 or (m_idx == 0 and today.month > 10):
            ms_out = sum(item["inflated_inr"] for item in ms_by_idx.get(yr_offset, []))
        total_outflow = monthly_spend + ms_out

        passive_yr = passive_base * ((1.0 + passive_g) ** yr_offset)
        passive_mo = passive_yr * month_weights[mo - 1]

        opening_cash = b1_cash
        cash_after_living = opening_cash + passive_mo - total_outflow
        direct_draw = min(opening_cash, max(0.0, total_outflow - passive_mo))

        refill_amt = 0.0
        refill_sources: List[str] = []
        ppf_draws: Dict[str, float] = {}
        est_tax = 0.0
        net_mo_need_est = max(1.0, monthly_spend - (passive_yr / 12.0))
        target_buffer = buf_years * (net_mo_need_est * 12.0)
        floor_buffer = 12.0 * net_mo_need_est

        # 1. Feb/Mar Q4: Sec 112A Tax-Free Harvest Sweep into Bucket 1 (once per FY)
        if mo in (2, 3) and not sec112a_used_fy.get(fy_start_yr) and cash_after_living < target_buffer and b3_eq > 0:
            est_proceeds = min(b3_eq, (tax_free_112a * n_adult_ppf) / gain_frac, max(0.0, target_buffer - cash_after_living))
            if est_proceeds >= 25000.0:
                b3_eq -= est_proceeds
                refill_amt += est_proceeds
                cash_after_living += est_proceeds
                sec112a_used_fy[fy_start_yr] = True
                refill_sources.append(f"Q4 Sec 112A Harvest (₹0 Tax)")

        # 2. Early April (post Mar 31 interest credit): strictly 1x/FY per PPF account,
        # capped at 18m net runway and split proportionally across all eligible holders.
        ppf_target_buffer = 18.0 * net_mo_need_est
        if mo == 4 and ppf_enabled and cash_after_living < ppf_target_buffer:
            need_ppf = max(0.0, ppf_target_buffer - cash_after_living)
            eligible_caps: Dict[str, float] = {}
            for p_owner, p_bal in ppf_accounts.items():
                if p_bal > 10000.0 and not ppf_used_fy.setdefault(p_owner, {}).get(fy_start_yr):
                    cap_amt = p_bal * ppf_cap_frac
                    if cap_amt >= 25000.0:
                        eligible_caps[p_owner] = cap_amt
            total_cap = sum(eligible_caps.values())
            if total_cap > 0 and need_ppf > 10000.0:
                actual_need = min(need_ppf, total_cap)
                for p_owner, cap_amt in eligible_caps.items():
                    share = cap_amt / total_cap
                    draw_amt = min(cap_amt, actual_need * share)
                    if draw_amt >= 10000.0:
                        ppf_accounts[p_owner] = max(0.0, ppf_accounts[p_owner] - draw_amt)
                        ppf_used_fy[p_owner][fy_start_yr] = True
                        ppf_draws[p_owner] = round(draw_amt, 2)
                        refill_amt += draw_amt
                        cash_after_living += draw_amt
                        refill_sources.append(f"{p_owner} PPF (1/FY Apr EEE)")

        # 3. Mid-year safety floor (<12m net runway): draw Bucket 2 strictly Arbitrage/Debt -> Gold -> REITs (then Equity)
        if cash_after_living < floor_buffer:
            top_up_req = max(0.0, (18.0 * net_mo_need_est) - cash_after_living)
            td, tg, tr, b2_debt, b2_gold, b2_reit = _draw_bucket2_priority(top_up_req, b2_debt, b2_gold, b2_reit)
            b2_drawn = td + tg + tr
            if b2_drawn > 0:
                parts_lbl = []
                if td > 0:
                    parts_lbl.append("Arbitrage/Debt")
                if tg > 0:
                    parts_lbl.append("Gold")
                if tr > 0:
                    parts_lbl.append("REITs")
                refill_amt += b2_drawn
                cash_after_living += b2_drawn
                refill_sources.append("B2 Shield: " + " -> ".join(parts_lbl))

            still_short = max(0.0, (12.0 * net_mo_need_est) - cash_after_living)
            if still_short > 0 and b3_eq > 0:
                take_eq = min(b3_eq, still_short)
                b3_eq -= take_eq
                est_tax = round(take_eq * gain_frac * (float(cfg.get("ltcg_tax_rate_pct", 12.5)) / 100.0), 2)
                refill_amt += take_eq
                cash_after_living += take_eq
                refill_sources.append("Bucket 3 Equity LTCG")

        closing_cash = max(0.0, cash_after_living)
        b1_cash = closing_cash
        runway_m = round(closing_cash / net_mo_need_est, 1)
        net_gap = max(0.0, total_outflow - passive_mo)

        schedule.append({
            "month_index": m_idx + 1,
            "month_label": f"{month_names[mo - 1]} {yr}",
            "fy": fy_label,
            "age": age_now,
            "opening_cash_inr": round(opening_cash, 2),
            "living_expense_inr": round(monthly_spend, 2),
            "milestone_outflow_inr": round(ms_out, 2),
            "passive_income_inr": round(passive_mo, 2),
            "net_gap_inr": round(net_gap, 2),
            "cash_draw_inr": round(direct_draw, 2),
            "refill_inflow_inr": round(refill_amt, 2),
            "ppf_draws_by_owner": ppf_draws,
            "estimated_tax_inr": est_tax,
            "closing_cash_inr": round(closing_cash, 2),
            "runway_months": runway_m,
            "action_note": " + ".join(refill_sources) if refill_sources else "Draw Cash Cushion",
        })

    return schedule


def _build_sell_ladder(
    portfolio: Any,
    owner_filter: str,
    pools: Dict[str, Any],
    cfg: Dict[str, Any],
    monthly_schedule: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Produce concrete 'What to Sell & When' queue across actual holdings & PANs:
    - Tier 0: Spend Cash Bucket 1 (~18m initial runway)
    - Tier 1: Zero-tax Sec 112A FIFO equity lots (Q4 Feb/Mar) + 1x/FY April PPF draws (per owner)
    - Tier 2: Bear-year Bucket 2 Standby (Arbitrage/Debt -> Gold -> Overweight REITs)
    - Watchlist: <365d STCG lots to defer until LTCG graduation
    """
    holdings = (portfolio.get("holdings") if isinstance(portfolio, dict) else getattr(portfolio, "holdings", [])) or []
    clean_owner = (owner_filter or "ALL").strip()

    try:
        lot_idx = _extract_lot_index(portfolio, owner_filter=owner_filter)
    except Exception:
        lot_idx = {"open_lots": [], "pan_rem_112a": {}, "seen_holding_ids": set()}

    open_lots = list(lot_idx.get("open_lots") or [])
    pan_rem = dict(lot_idx.get("pan_rem_112a") or {})

    tranches: List[Dict[str, Any]] = []
    deferred_watchlist: List[Dict[str, Any]] = []

    # Group Year 1/2/3 equity Sec 112A harvest target from monthly_schedule + policy
    annual_112a_budget = max(125000.0, float(cfg.get("annual_tax_free_ltcg_inr", 125000.0)))
    eq_lots = [
        lot for lot in open_lots
        if map_to_strict_category(lot) in ("India Equity", "Foreign Equity")
    ]
    if eq_lots:
        eq_target = max(annual_112a_budget * 2.0, sum(pan_rem.values()) * 3.0) if pan_rem else annual_112a_budget * 2.5
        sel = _select_tax_minimized_sells(
            category="India Equity",
            sell_target_inr=eq_target,
            lots_for_cat=eq_lots,
            pan_rem_112a=dict(pan_rem),
            allow_stcg=False,
        )
        raw_trades = list(sel.get("trades", []))

        # Only query additional Sec 112A candidates for PANs that got starved by Pass 1 losses
        owners_with_112a = {str(tr.get("owner") or "Primary") for tr in raw_trades if tr.get("tax_tier") == "SEC_112A_FREE"}
        rem_pan = {
            own: cap for own, cap in pan_rem.items()
            if cap > 1000.0 and own not in owners_with_112a
        }
        ltcg_only_lots = [
            l for l in eq_lots
            if l.get("is_sec_112a", True)
            and l.get("is_long_term")
            and float(l.get("unrealized_pnl") or 0.0) > 0
            and str(l.get("owner") or "Primary") in rem_pan
        ]
        if ltcg_only_lots and sum(rem_pan.values()) > 1000.0:
            sel_112a = _select_tax_minimized_sells(
                category="India Equity",
                sell_target_inr=sum(rem_pan.values()) * 2.5,
                lots_for_cat=ltcg_only_lots,
                pan_rem_112a=rem_pan,
                allow_stcg=False,
            )
            for tr in sel_112a.get("trades", []):
                if tr.get("tax_tier") == "SEC_112A_FREE":
                    raw_trades.append(tr)

        # Consolidate fragmented SIP purchase lots by (symbol, owner, tax_tier) for clean execution
        grouped: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
        for tr in raw_trades:
            tier = str(tr.get("tax_tier") or "")
            is_free = tier in ("LOSS_STCL", "LOSS_LTCL", "SEC_112A_FREE")
            if not is_free and len(grouped) >= 8:
                continue
            sym = str(tr.get("symbol") or "")
            own = str(tr.get("owner") or "Primary")
            gkey = (sym, own, tier)
            proc = float(tr.get("gross_proceeds_inr") or tr.get("sell_amount_inr") or 0.0)
            gain = float(tr.get("realized_gain_inr") or tr.get("estimated_gain_inr") or 0.0)
            tax_v = float(tr.get("estimated_tax_inr") or 0.0)
            units = float(tr.get("units_to_sell") or 0.0)
            if gkey not in grouped:
                grouped[gkey] = {
                    "window": "YEAR_1",
                    "target_timing": "Q4 FY (Feb–Mar)",
                    "bucket": "Bucket 3 · Equity",
                    "action": "HARVEST_ZERO_TAX" if is_free else "LTCG_HARVEST",
                    "symbol": sym,
                    "name": tr.get("name") or sym,
                    "owner": own,
                    "units_to_sell": units,
                    "proceeds_inr": proc,
                    "estimated_gain_inr": gain,
                    "tax_tier": tier,
                    "estimated_tax_inr": tax_v,
                    "lot_count": 1,
                }
            else:
                g = grouped[gkey]
                g["units_to_sell"] = round(g["units_to_sell"] + units, 4)
                g["proceeds_inr"] = round(g["proceeds_inr"] + proc, 2)
                g["estimated_gain_inr"] = round(g["estimated_gain_inr"] + gain, 2)
                g["estimated_tax_inr"] = round(g["estimated_tax_inr"] + tax_v, 2)
                g["lot_count"] += 1

        tier_rank = {"SEC_112A_FREE": 0, "LOSS_STCL": 1, "LOSS_LTCL": 2, "LTCG_TAXABLE": 3}
        sorted_grouped = sorted(
            grouped.values(),
            key=lambda g: (tier_rank.get(g["tax_tier"], 9), -g["proceeds_inr"]),
        )
        for g in sorted_grouped:
            if g["tax_tier"] in ("LOSS_STCL", "LOSS_LTCL") and g["proceeds_inr"] < 5000.0:
                continue  # Skip trivial micro-SIP redemptions below ₹5,000
            lc = g.pop("lot_count", 1)
            lot_suffix = f" ({lc} FIFO lots combined)" if lc > 1 else ""
            if g["tax_tier"] == "SEC_112A_FREE":
                g["purpose"] = f"Tax-free ₹1.25L/PAN Sec 112A LTCG harvest → refills Cash without touching PPF{lot_suffix}"
            elif g["tax_tier"] in ("LOSS_STCL", "LOSS_LTCL"):
                g["purpose"] = f"Optional tax-loss offset (saves capital gains tax in {g['owner']} PAN){lot_suffix}"
            else:
                g["purpose"] = f"Lowest-gain LTCG equity trim{lot_suffix}"
            tranches.append(g)
        deferred_watchlist.extend(sel.get("deferred_alerts", [])[:8])
    else:
        # Synthetic/summary fallback when detailed lots unavailable
        for h in holdings:
            owner = str(h.get("owner") if isinstance(h, dict) else getattr(h, "owner", "Primary") or "Primary")
            if clean_owner.upper() != "ALL" and owner.lower() != clean_owner.lower():
                continue
            cat = map_to_strict_category(h)
            if cat in ("India Equity", "Foreign Equity") and classify_liquidity_tier(h) == LIQUIDITY_LIQUID:
                val = get_holding_inr_value(h)
                if val > 10000:
                    tranches.append({
                        "window": "YEAR_1",
                        "target_timing": "Q4 FY (Feb–Mar)",
                        "bucket": "Bucket 3 · Equity",
                        "action": "HARVEST_ZERO_TAX",
                        "symbol": str(h.get("symbol") if isinstance(h, dict) else getattr(h, "symbol", "")),
                        "name": str(h.get("name") if isinstance(h, dict) else getattr(h, "name", "")),
                        "owner": owner,
                        "units_to_sell": None,
                        "proceeds_inr": round(min(val, 250000.0), 2),
                        "estimated_gain_inr": None,
                        "tax_tier": "SEC_112A_EST",
                        "estimated_tax_inr": 0.0,
                        "purpose": "Bucket 1 Refill (Q4 ₹1.25L/PAN tax-free LTCG harvest)",
                    })
                    if len([x for x in tranches if x["bucket"] == "Bucket 3 · Equity"]) >= 3:
                        break

    # Concrete Per-Owner PPF 1x/FY April draws directly from monthly_schedule
    seen_ppf = set()
    for row in monthly_schedule:
        for p_owner, amt in (row.get("ppf_draws_by_owner") or {}).items():
            yr_win = "YEAR_1" if row["month_index"] <= 12 else "YEAR_2"
            key = (row["fy"], p_owner)
            if key in seen_ppf:
                continue
            seen_ppf.add(key)
            tranches.append({
                "window": yr_win,
                "target_timing": f"Early {row['month_label']} (Apr 1–5)",
                "bucket": f"PPF · {p_owner} (1x/FY)",
                "action": "PPF_1X_FY_DRAW",
                "symbol": f"PPF-{p_owner.upper()}",
                "name": f"PPF Account ({p_owner}) — Max 1 Withdrawal/{row['fy']}",
                "owner": p_owner,
                "units_to_sell": None,
                "proceeds_inr": amt,
                "estimated_gain_inr": 0.0,
                "tax_tier": "PPF_EEE_0_TAX",
                "estimated_tax_inr": 0.0,
                "purpose": "Tax-free EEE refill after Mar-31 interest credit; preserves equity compounding",
            })

    # Bear-Market Bucket 2 Standby Queue in Strict Order: Arbitrage/Debt -> Gold -> REITs
    bear_standby: List[Dict[str, Any]] = []
    b2_candidates = {"debt": [], "gold": [], "reit": []}
    for h in holdings:
        owner = str(h.get("owner") if isinstance(h, dict) else getattr(h, "owner", "Primary") or "Primary")
        if clean_owner.upper() != "ALL" and owner.lower() != clean_owner.lower():
            continue
        if classify_liquidity_tier(h) != LIQUIDITY_LIQUID:
            continue
        cat = map_to_strict_category(h)
        if cat in ("India Equity", "Foreign Equity", "Cash & Bank Balance"):
            continue
        val = get_holding_inr_value(h)
        if val <= 5000.0:
            continue
        sub = _classify_bucket2_subpool(cat)
        sym = str(h.get("symbol") if isinstance(h, dict) else getattr(h, "symbol", "") or "")
        b2_candidates[sub].append({
            "priority": 1 if sub == "debt" else (2 if sub == "gold" else 3),
            "sub_bucket": "Arbitrage / Liquid Debt" if sub == "debt" else ("Gold ETF / MF / SGB" if sub == "gold" else "REIT / InvIT (Yield)"),
            "symbol": sym,
            "name": str(h.get("name") if isinstance(h, dict) else getattr(h, "name", "") or sym),
            "owner": owner,
            "value_inr": round(val, 2),
            "note": "Preserve 2.5% coupon SGB until maturity if possible" if "SGB" in sym.upper() else (
                "Sell last in bear market to protect quarterly payout yield" if sub == "reit" else "First Bucket 2 bear-market liquidity tap"
            ),
        })

    for sub_k in ("debt", "gold", "reit"):
        if sub_k == "gold":
            # Prefer liquid Gold ETFs ahead of tax-free 8-yr maturity SGBs
            items = sorted(
                b2_candidates[sub_k],
                key=lambda x: (1 if "SGB" in x["symbol"].upper() else 0, -x["value_inr"]),
            )
        else:
            items = sorted(b2_candidates[sub_k], key=lambda x: x["value_inr"], reverse=True)
        bear_standby.extend(items[:4])

    monthly_spend = float(cfg["monthly_expense_inr"])
    passive_mo = float(cfg.get("passive_income_annual_inr") or 0.0) / 12.0
    net_mo_gap = max(1.0, monthly_spend - passive_mo)
    cash_runway_months = round(float(pools.get("bucket1_cash_inr", 0.0)) / net_mo_gap, 1)
    first_refill = next((r for r in monthly_schedule if r["refill_inflow_inr"] > 0), None)

    return {
        "summary": {
            "bucket1_cash_inr": float(pools.get("bucket1_cash_inr", 0.0)),
            "immediate_cash_runway_months": cash_runway_months,
            "monthly_expense_inr": round(monthly_spend, 2),
            "avg_monthly_passive_inr": round(passive_mo, 2),
            "avg_monthly_net_gap_inr": round(monthly_spend - passive_mo, 2),
            "first_refill_month": first_refill["month_label"] if first_refill else None,
            "first_refill_action": first_refill["action_note"] if first_refill else "Cash covers 24M+",
            "ppf_accounts": pools.get("ppf_accounts") or {},
            "bear_priority_order": ["Arbitrage / Liquid Debt", "Gold", "Overweight REIT / InvIT"],
        },
        "tranches": tranches,
        "bear_standby": bear_standby,
        "deferred_stcg_watchlist": deferred_watchlist,
    }


def simulate_fire_plan(
    portfolio: Any,
    config: Optional[Dict[str, Any]] = None,
    milestones: Optional[List[Dict[str, Any]]] = None,
    owner_filter: str = "ALL",
    include_stress_tests: bool = True,
    include_withdrawal_schedule: bool = True,
    tenant_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Run full India FIRE projection:
    1) Auto-derived starting liquid & age-locked retiral pools (with per-owner PPF & Bucket 2 sub-pools)
    2) Deterministic year-by-year bridge & 3-bucket withdrawal waterfall
    3) Seeded Monte Carlo percentiles (P10/P25/P50/P75/P90) + Survival Probability %
    4) Historical/Macro sequence-of-returns stress tests
    5) Optional 24-month calendar runway, yearly withdrawal roadmap & FIFO sell ladder
    """
    baseline = build_fire_baseline_from_portfolio(portfolio, owner_filter=owner_filter, tenant_id=tenant_id)
    pools = baseline["starting_pools"]
    cfg = _merge_fire_config(config, baseline)
    start_year = date.today().year
    ms_by_idx = _milestone_map(milestones, start_year, float(cfg["inflation_pct"]))

    # 1. Deterministic Trajectory
    det = _simulate_single_path(pools, cfg, ms_by_idx, start_year, record_timeline=True)
    milestones_summary = _compute_fire_milestones(pools, cfg, det["rows"])

    # 2. Seeded Monte Carlo (correlated Eq/Alts/Inflation shocks)
    n_runs = max(50, min(2000, int(cfg.get("monte_carlo_runs", 500))))
    rng = random.Random(int(cfg.get("seed", 42)))
    horizon = cfg["life_expectancy"] - cfg["current_age"]

    r_eq_m = float(cfg["equity_return_pct"]) / 100.0
    v_eq = float(cfg["equity_vol_pct"]) / 100.0
    r_alt_m = float(cfg["alts_return_pct"]) / 100.0
    v_alt = float(cfg["alts_vol_pct"]) / 100.0
    r_debt_m = float(cfg["debt_return_pct"]) / 100.0
    v_debt = float(cfg["debt_vol_pct"]) / 100.0
    infl_m = float(cfg["inflation_pct"]) / 100.0

    # Matrix [year_idx] -> list of values across runs
    mc_total_cols: List[List[float]] = [[] for _ in range(horizon + 1)]
    mc_liquid_cols: List[List[float]] = [[] for _ in range(horizon + 1)]
    survived_count = 0

    for _ in range(n_runs):
        shocks: List[Tuple[float, float, float, float]] = []
        for _y in range(horizon + 1):
            z_mkt = rng.gauss(0.0, 1.0)
            z_alt = 0.55 * z_mkt + math.sqrt(1.0 - 0.55**2) * rng.gauss(0.0, 1.0)
            z_debt = rng.gauss(0.0, 1.0)
            z_infl = rng.gauss(0.0, 1.0)

            s_eq = max(-0.55, r_eq_m + v_eq * z_mkt)
            s_alt = max(-0.35, r_alt_m + v_alt * z_alt)
            s_debt = max(0.02, r_debt_m + v_debt * z_debt)
            s_infl = max(0.025, min(0.14, infl_m + 0.015 * z_infl))
            shocks.append((s_eq, s_alt, s_debt, s_infl))

        sim = _simulate_single_path(pools, cfg, ms_by_idx, start_year, shock_series=shocks, record_timeline=False)
        if sim["survived"]:
            survived_count += 1
        for y_i, val in enumerate(sim["total_history"]):
            mc_total_cols[y_i].append(val)
        for y_i, val in enumerate(sim["liquid_history"]):
            mc_liquid_cols[y_i].append(val)

    fan_chart: List[Dict[str, Any]] = []
    for idx, det_row in enumerate(det["rows"]):
        tot_s = sorted(mc_total_cols[idx])
        liq_s = sorted(mc_liquid_cols[idx])
        fan_chart.append({
            "year": det_row["year"],
            "age": det_row["age"],
            "deterministic_total_inr": det_row["total_corpus_inr"],
            "deterministic_liquid_inr": det_row["liquid_corpus_inr"],
            "p10_inr": round(_percentile(tot_s, 10.0), 2),
            "p25_inr": round(_percentile(tot_s, 25.0), 2),
            "p50_inr": round(_percentile(tot_s, 50.0), 2),
            "p75_inr": round(_percentile(tot_s, 75.0), 2),
            "p90_inr": round(_percentile(tot_s, 90.0), 2),
            "liquid_p10_inr": round(_percentile(liq_s, 10.0), 2),
            "liquid_p50_inr": round(_percentile(liq_s, 50.0), 2),
        })

    success_prob = round((survived_count / n_runs) * 100.0, 1)

    # 3. Sequence-of-Returns & Macro Stress Scenarios
    stress_tests: List[Dict[str, Any]] = []
    if include_stress_tests:
        ret_idx = max(0, cfg["retire_age"] - cfg["current_age"])
        # Scenario A: 2008-Style Early Bear Market (-32% Eq / -12% Alts yr1 of retirement, -12% Eq / -4% Alts yr2)
        bear_shocks: List[Tuple[float, float, float, float]] = [
            (r_eq_m, r_alt_m, r_debt_m, infl_m) for _ in range(horizon + 1)
        ]
        if ret_idx < len(bear_shocks):
            bear_shocks[ret_idx] = (-0.32, -0.12, r_debt_m, infl_m + 0.01)
        if ret_idx + 1 < len(bear_shocks):
            bear_shocks[ret_idx + 1] = (-0.12, -0.04, r_debt_m, infl_m + 0.005)
        bear_sim = _simulate_single_path(pools, cfg, ms_by_idx, start_year, shock_series=bear_shocks)

        # Scenario B: Stagflation (+2.0% inflation throughout)
        stag_cfg = {**cfg, "inflation_pct": float(cfg["inflation_pct"]) + 2.0}
        stag_ms = _milestone_map(milestones, start_year, float(stag_cfg["inflation_pct"]))
        stag_sim = _simulate_single_path(pools, stag_cfg, stag_ms, start_year)

        # Scenario C: Retire 2 Years Earlier
        early_cfg = {**cfg, "retire_age": max(cfg["current_age"], int(cfg["retire_age"]) - 2)}
        early_sim = _simulate_single_path(pools, early_cfg, ms_by_idx, start_year)

        stress_tests = [
            {
                "id": "BASELINE",
                "name": "Baseline Deterministic Plan",
                "retire_age": cfg["retire_age"],
                "inflation_pct": cfg["inflation_pct"],
                "survived": det["survived"],
                "ruin_age": det["ruin_age"],
                "ending_corpus_inr": det["ending_total_inr"],
                "corpus_at_retire_inr": det["rows"][min(ret_idx, len(det["rows"]) - 1)]["total_corpus_inr"],
            },
            {
                "id": "EARLY_BEAR_CRASH",
                "name": "Early Bear Market (-32% / -12% in Retire Yr 1–2)",
                "retire_age": cfg["retire_age"],
                "inflation_pct": cfg["inflation_pct"],
                "survived": bear_sim["survived"],
                "ruin_age": bear_sim["ruin_age"],
                "ending_corpus_inr": bear_sim["ending_total_inr"],
                "corpus_at_retire_inr": bear_sim["total_history"][min(ret_idx, len(bear_sim["total_history"]) - 1)],
            },
            {
                "id": "HIGH_INFLATION",
                "name": f"High Inflation Stress ({stag_cfg['inflation_pct']:.1f}% p.a.)",
                "retire_age": cfg["retire_age"],
                "inflation_pct": stag_cfg["inflation_pct"],
                "survived": stag_sim["survived"],
                "ruin_age": stag_sim["ruin_age"],
                "ending_corpus_inr": stag_sim["ending_total_inr"],
                "corpus_at_retire_inr": stag_sim["total_history"][min(ret_idx, len(stag_sim["total_history"]) - 1)],
            },
            {
                "id": "RETIRE_2Y_EARLIER",
                "name": f"Retire 2 Years Earlier (Age {early_cfg['retire_age']})",
                "retire_age": early_cfg["retire_age"],
                "inflation_pct": early_cfg["inflation_pct"],
                "survived": early_sim["survived"],
                "ruin_age": early_sim["ruin_age"],
                "ending_corpus_inr": early_sim["ending_total_inr"],
                "corpus_at_retire_inr": early_sim["total_history"][min(max(0, early_cfg["retire_age"] - early_cfg["current_age"]), len(early_sim["total_history"]) - 1)],
            },
        ]

    monthly_schedule: List[Dict[str, Any]] = []
    sell_ladder: Dict[str, Any] = {}
    yearly_schedule: List[Dict[str, Any]] = []
    if include_withdrawal_schedule:
        monthly_schedule = _build_monthly_withdrawal_schedule(
            pools=pools,
            cfg=cfg,
            baseline=baseline,
            det_rows=det["rows"],
            ms_by_idx=ms_by_idx,
            months=24,
        )
        sell_ladder = _build_sell_ladder(
            portfolio=portfolio,
            owner_filter=owner_filter,
            pools=pools,
            cfg=cfg,
            monthly_schedule=monthly_schedule,
        )
        stop_age = min(int(cfg["retire_age"]), int(cfg.get("stop_work_age") or cfg["retire_age"]))
        yearly_schedule = [r for r in det["rows"] if r["age"] >= stop_age or r.get("milestone_outflow_inr", 0) > 0]

    return {
        "owner_filter": baseline["owner_filter"],
        "config": cfg,
        "starting_pools": pools,
        "milestones": milestones or [],
        "fire_summary": {
            **milestones_summary,
            "monte_carlo_runs": n_runs,
            "survival_probability_pct": success_prob,
            "deterministic_survived": det["survived"],
            "deterministic_ruin_age": det["ruin_age"],
            "median_ending_corpus_inr": fan_chart[-1]["p50_inr"] if fan_chart else 0.0,
            "p10_ending_corpus_inr": fan_chart[-1]["p10_inr"] if fan_chart else 0.0,
            "p90_ending_corpus_inr": fan_chart[-1]["p90_inr"] if fan_chart else 0.0,
        },
        "timeline": det["rows"],
        "yearly_schedule": yearly_schedule,
        "monthly_schedule": monthly_schedule,
        "sell_ladder": sell_ladder,
        "monte_carlo_fan": fan_chart,
        "stress_tests": stress_tests,
    }
