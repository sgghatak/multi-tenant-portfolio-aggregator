from __future__ import annotations

from pathlib import Path
import json
import re
from typing import Any, Dict, Iterable, List, Optional

from modules.benchmark_engine import DEFAULT_BLEND_WEIGHTS
from modules.categorizer import NON_MARKET_SOURCES, STRICT_8_CATEGORIES, categorize_holding, map_to_strict_category
from modules.models import AssetClass, BrokerSource, CanonicalHolding

LIQUIDITY_LIQUID = "LIQUID_TRADEABLE"
LIQUIDITY_NPS_SWITCH = "INTERNAL_SWITCH_ONLY"
LIQUIDITY_LOCKED = "LOCKED_ILLIQUID"

SCOPE_LIQUID = "LIQUID_DEPLOYABLE"
SCOPE_TOTAL = "TOTAL_NET_WORTH"

ALLOCATION_CATEGORY_NAMES: List[str] = [c["name"] for c in STRICT_8_CATEGORIES]
ALLOCATION_CATEGORY_META: Dict[str, Dict[str, str]] = {c["name"]: c for c in STRICT_8_CATEGORIES}

# Sensible household presets summing cleanly to 100.0%
POLICY_PRESETS: Dict[str, Dict[str, Any]] = {
    "ALL_WEATHER_TOTAL": {
        "id": "ALL_WEATHER_TOTAL",
        "name": "All-Weather Household (Total Net Worth)",
        "scope_mode": SCOPE_TOTAL,
        "targets": {
            "India Equity": 40.0,
            "Foreign Equity": 18.0,
            "Debt": 24.0,
            "Commodities": 8.0,
            "India REIT": 4.5,
            "India InvIT": 2.5,
            "Foreign REIT": 1.0,
            "Cash & Bank Balance": 2.0,
        },
    },
    "GROWTH_LIQUID": {
        "id": "GROWTH_LIQUID",
        "name": "Growth Equity & Alts (Liquid Deployable)",
        "scope_mode": SCOPE_LIQUID,
        "targets": {
            "India Equity": 48.0,
            "Foreign Equity": 24.0,
            "Debt": 5.0,
            "Commodities": 10.0,
            "India REIT": 5.5,
            "India InvIT": 3.5,
            "Foreign REIT": 1.5,
            "Cash & Bank Balance": 2.5,
        },
    },
    "FIRE_CONSERVATIVE_TOTAL": {
        "id": "FIRE_CONSERVATIVE_TOTAL",
        "name": "Early-FIRE Income & Preservation",
        "scope_mode": SCOPE_TOTAL,
        "targets": {
            "India Equity": 35.0,
            "Foreign Equity": 15.0,
            "Debt": 28.0,
            "Commodities": 8.0,
            "India REIT": 6.0,
            "India InvIT": 3.5,
            "Foreign REIT": 1.0,
            "Cash & Bank Balance": 3.5,
        },
    },
}

_BENCHMARK_TO_CATEGORY_MAP: Dict[str, Any] = {
    "NIFTY50": "India Equity",
    "NIFTY50_TRI": "India Equity",
    "SENSEX": "India Equity",
    "NIFTYNEXT50": "India Equity",
    "NIFTYNEXT50_TRI": "India Equity",
    "NIFTY500": "India Equity",
    "NIFTYBANK": "India Equity",
    "MIDCAP150": "India Equity",
    "SMALLCAP250": "India Equity",
    "SP500_INR": "Foreign Equity",
    "SP500": "Foreign Equity",
    "NASDAQ_INR": "Foreign Equity",
    "NASDAQ": "Foreign Equity",
    "NASDAQ100_INR": "Foreign Equity",
    "GLOBAL_INR": "Foreign Equity",
    "DEBT_75": "Debt",
    "GOLD": "Commodities",
    "US_REIT_INR": "Foreign REIT",
    # Split domestic REIT & InvIT proxy cleanly across India REIT (62.5%) & India InvIT (37.5%)
    "REIT_INVIT": [("India REIT", 0.625), ("India InvIT", 0.375)],
}


def _holding_field(h: Any, key: str, default: Any = None) -> Any:
    val = h.get(key, default) if isinstance(h, dict) else getattr(h, key, default)
    if hasattr(val, "value"):
        return val.value
    return val if val is not None else default


def get_holding_inr_value(h: Any) -> float:
    """Extract canonical INR market value from a CanonicalHolding or dict."""
    val_inr = _holding_field(h, "current_value_inr", None)
    if val_inr is not None:
        return float(val_inr)
    cur_val = float(_holding_field(h, "current_value", 0.0) or 0.0)
    curr = str(_holding_field(h, "currency", "INR") or "INR").upper()
    if curr != "INR":
        fx = float(_holding_field(h, "forex_rate", 1.0) or 1.0)
        return cur_val * fx
    return cur_val


def get_holding_invested_inr(h: Any) -> float:
    """Extract INR cost basis from a CanonicalHolding or dict."""
    return float(_holding_field(h, "invested_value", 0.0) or 0.0)


def classify_liquidity_tier(h: Any) -> str:
    """
    Classify holding into actionable execution tiers for Indian household rebalancing:
    - LOCKED_ILLIQUID: EPF, PPF, Superannuation, Gratuity, Insurance (never generate sell orders)
    - INTERNAL_SWITCH_ONLY: NPS Tier I (zero-tax internal Scheme E <-> C/G rebalancing inside PRAN)
    - LIQUID_TRADEABLE: Stocks, ETFs, MFs, REITs/InvITs, SGBs, INDmoney/Paasa, NPS Tier II, Cash
    """
    if not h:
        return LIQUIDITY_LIQUID

    source = str(_holding_field(h, "source", "") or "").upper()
    ac = str(_holding_field(h, "asset_class", "") or "").upper()
    sym = str(_holding_field(h, "symbol", "") or "").upper()
    hid = str(_holding_field(h, "holding_id", "") or "").upper()
    sub = str(_holding_field(h, "sub_category", "") or "").upper()
    acct = str(_holding_field(h, "source_account", "") or "").upper()

    if source in NON_MARKET_SOURCES and source != "CASH":
        return LIQUIDITY_LOCKED

    if source == "NPS" or ac == "NPS" or hid.startswith("NPS:"):
        combined = f"{sym} {hid} {sub} {acct}"
        is_tier_2 = bool(
            re.search(r"TIER[\s_-]*(II|2)\b", combined)
            or re.search(r"[:-]T(II|2)\b", combined)
        )
        return LIQUIDITY_LIQUID if is_tier_2 else LIQUIDITY_NPS_SWITCH

    return LIQUIDITY_LIQUID


def targets_from_benchmark_blend(
    blend_weights: Optional[Dict[str, float]] = None,
    cash_target_pct: float = 2.0,
) -> Dict[str, float]:
    """Convert a PerformanceView custom benchmark blend into 8 canonical allocation targets summing to 100%."""
    src = dict(blend_weights or DEFAULT_BLEND_WEIGHTS)
    raw: Dict[str, float] = {name: 0.0 for name in ALLOCATION_CATEGORY_NAMES}
    total_in = sum(max(0.0, float(v or 0.0)) for v in src.values())
    if total_in <= 0:
        return dict(POLICY_PRESETS["ALL_WEATHER_TOTAL"]["targets"])

    cash_pct = max(0.0, min(50.0, float(cash_target_pct or 0.0)))
    investable_scale = (100.0 - cash_pct) / total_in

    for bm_id, w in src.items():
        w_val = max(0.0, float(w or 0.0)) * investable_scale
        if w_val <= 0:
            continue
        target = _BENCHMARK_TO_CATEGORY_MAP.get(bm_id.upper(), "India Equity")
        if isinstance(target, list):
            for cat_name, share in target:
                raw[cat_name] += w_val * share
        else:
            raw[str(target)] += w_val

    raw["Cash & Bank Balance"] = cash_pct
    return normalize_targets_pct(raw)


def normalize_targets_pct(targets: Dict[str, float]) -> Dict[str, float]:
    """Normalize target weights across the 8 canonical categories so total == 100.00%."""
    cleaned: Dict[str, float] = {
        name: max(0.0, float(targets.get(name, 0.0) or 0.0))
        for name in ALLOCATION_CATEGORY_NAMES
    }
    total = sum(cleaned.values())
    if total <= 0:
        return dict(POLICY_PRESETS["ALL_WEATHER_TOTAL"]["targets"])

    normalized = {k: round((v / total) * 100.0, 2) for k, v in cleaned.items()}
    # Absorb 0.01 rounding residual on largest bucket so exact sum is 100.0
    residual = round(100.0 - sum(normalized.values()), 2)
    if abs(residual) > 0:
        max_k = max(normalized.keys(), key=lambda k: normalized[k])
        normalized[max_k] = round(max(0.0, normalized[max_k] + residual), 2)
    return normalized


POLICY_PRESETS["SYNC_POLICY_BLEND"] = {
    "id": "SYNC_POLICY_BLEND",
    "name": "Sync Policy Blend (Performance)",
    "scope_mode": SCOPE_TOTAL,
    "targets": targets_from_benchmark_blend(cash_target_pct=2.0),
}


def build_default_target_weights(scope_mode: str = SCOPE_LIQUID) -> Dict[str, float]:
    """Return default 8-bucket allocation targets for a scope mode."""
    if str(scope_mode or "").upper() == SCOPE_TOTAL:
        return dict(POLICY_PRESETS["ALL_WEATHER_TOTAL"]["targets"])
    return dict(POLICY_PRESETS["GROWTH_LIQUID"]["targets"])


def compute_bucket_liquidity_breakdown(
    holdings: Iterable[Any],
    owner_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Aggregate holdings across the 8 canonical categories and 3 liquidity tiers:
    LIQUID_TRADEABLE, INTERNAL_SWITCH_ONLY (NPS Tier I), LOCKED_ILLIQUID (EPF/PPF/SAF/Gratuity/Insurance).
    """
    clean_owner = (owner_filter or "ALL").strip()
    buckets: Dict[str, Dict[str, Any]] = {
        name: {
            "category": name,
            "key": ALLOCATION_CATEGORY_META[name]["key"],
            "color": ALLOCATION_CATEGORY_META[name]["color"],
            "total_inr": 0.0,
            "invested_inr": 0.0,
            "liquid_inr": 0.0,
            "nps_switch_inr": 0.0,
            "locked_inr": 0.0,
            "holdings_count": 0,
        }
        for name in ALLOCATION_CATEGORY_NAMES
    }

    owner_totals: Dict[str, float] = {}
    totals = {
        "total_net_worth_inr": 0.0,
        "liquid_deployable_inr": 0.0,
        "nps_switchable_inr": 0.0,
        "locked_illiquid_inr": 0.0,
        "holdings_count": 0,
    }

    for h in holdings or []:
        owner = str(_holding_field(h, "owner", "Primary") or "Primary").strip()
        if clean_owner.upper() != "ALL" and owner.lower() != clean_owner.lower():
            continue

        val = get_holding_inr_value(h)
        if val <= 0:
            continue
        inv = get_holding_invested_inr(h)
        cat = map_to_strict_category(h)
        tier = classify_liquidity_tier(h)

        row = buckets[cat]
        row["total_inr"] += val
        row["invested_inr"] += inv
        row["holdings_count"] += 1

        if tier == LIQUIDITY_LIQUID:
            row["liquid_inr"] += val
            totals["liquid_deployable_inr"] += val
        elif tier == LIQUIDITY_NPS_SWITCH:
            row["nps_switch_inr"] += val
            totals["nps_switchable_inr"] += val
        else:
            row["locked_inr"] += val
            totals["locked_illiquid_inr"] += val

        totals["total_net_worth_inr"] += val
        totals["holdings_count"] += 1
        owner_totals[owner] = owner_totals.get(owner, 0.0) + val

    tot_nw = totals["total_net_worth_inr"]
    tot_liq = totals["liquid_deployable_inr"]

    category_rows: List[Dict[str, Any]] = []
    for name in ALLOCATION_CATEGORY_NAMES:
        row = buckets[name]
        category_rows.append({
            **row,
            "total_inr": round(row["total_inr"], 2),
            "invested_inr": round(row["invested_inr"], 2),
            "liquid_inr": round(row["liquid_inr"], 2),
            "nps_switch_inr": round(row["nps_switch_inr"], 2),
            "locked_inr": round(row["locked_inr"], 2),
            "pct_total": round((row["total_inr"] / tot_nw * 100.0) if tot_nw > 0 else 0.0, 2),
            "pct_liquid": round((row["liquid_inr"] / tot_liq * 100.0) if tot_liq > 0 else 0.0, 2),
        })

    return {
        "owner_filter": clean_owner,
        "summary": {k: round(v, 2) if isinstance(v, float) else v for k, v in totals.items()},
        "owners": {k: round(v, 2) for k, v in sorted(owner_totals.items(), key=lambda x: x[1], reverse=True)},
        "categories": category_rows,
    }


def compute_allocation_drift(
    holdings: Iterable[Any],
    targets: Optional[Dict[str, float]] = None,
    scope_mode: str = SCOPE_LIQUID,
    tolerance_band_pct: float = 3.0,
    owner_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Compute 8-category actual vs target weights, drift in percentage points,
    tolerance band breaches, and executable buy/sell amounts honoring lock-ins.
    """
    clean_scope = SCOPE_TOTAL if str(scope_mode or "").upper() == SCOPE_TOTAL else SCOPE_LIQUID
    norm_targets = normalize_targets_pct(targets or build_default_target_weights(clean_scope))
    band = max(0.0, float(tolerance_band_pct or 0.0))
    breakdown = compute_bucket_liquidity_breakdown(holdings, owner_filter=owner_filter)

    base_val = (
        breakdown["summary"]["total_net_worth_inr"]
        if clean_scope == SCOPE_TOTAL
        else breakdown["summary"]["liquid_deployable_inr"]
    )

    drift_rows: List[Dict[str, Any]] = []
    abs_drift_sum = 0.0
    out_of_band_count = 0
    total_buy_needed = 0.0
    total_sell_desired = 0.0
    total_sell_executable = 0.0
    locked_overweight_total = 0.0

    for row in breakdown["categories"]:
        cat = row["category"]
        actual_inr = row["total_inr"] if clean_scope == SCOPE_TOTAL else row["liquid_inr"]
        actual_pct = (actual_inr / base_val * 100.0) if base_val > 0 else 0.0
        target_pct = norm_targets.get(cat, 0.0)
        target_inr = base_val * (target_pct / 100.0)
        drift_pp = actual_pct - target_pct
        delta_inr = target_inr - actual_inr  # +ve: Buy / Underweight, -ve: Trim / Overweight
        in_band = abs(drift_pp) <= band

        if not in_band:
            out_of_band_count += 1
        abs_drift_sum += abs(drift_pp)

        desired_trim = max(0.0, -delta_inr)
        exec_trim = min(desired_trim, row["liquid_inr"])
        locked_overweight = max(0.0, desired_trim - row["liquid_inr"] - row["nps_switch_inr"]) if clean_scope == SCOPE_TOTAL else 0.0

        if delta_inr > 0:
            total_buy_needed += delta_inr
        elif desired_trim > 0:
            total_sell_desired += desired_trim
            total_sell_executable += exec_trim
            locked_overweight_total += locked_overweight

        action = "HOLD"
        if not in_band:
            if delta_inr > 0:
                action = "BUY"
            elif exec_trim > 0:
                action = "TRIM"
            elif clean_scope == SCOPE_TOTAL and row["nps_switch_inr"] > 0:
                action = "NPS_SWITCH"
            else:
                action = "LOCKED_OVERWEIGHT"

        drift_rows.append({
            "category": cat,
            "key": row["key"],
            "color": row["color"],
            "actual_inr": round(actual_inr, 2),
            "actual_pct": round(actual_pct, 2),
            "target_pct": round(target_pct, 2),
            "target_inr": round(target_inr, 2),
            "drift_pp": round(drift_pp, 2),
            "delta_inr": round(delta_inr, 2),
            "in_band": in_band,
            "action": action,
            "liquid_inr": row["liquid_inr"],
            "nps_switch_inr": row["nps_switch_inr"],
            "locked_inr": row["locked_inr"],
            "executable_trim_inr": round(exec_trim, 2),
            "locked_overweight_inr": round(locked_overweight, 2),
        })

    return {
        "owner_filter": breakdown["owner_filter"],
        "scope_mode": clean_scope,
        "tolerance_band_pct": round(band, 2),
        "base_portfolio_inr": round(base_val, 2),
        "summary": breakdown["summary"],
        "owners": breakdown["owners"],
        "drift_score_pp": round(abs_drift_sum / 2.0, 2),
        "out_of_band_count": out_of_band_count,
        "total_buy_needed_inr": round(total_buy_needed, 2),
        "total_sell_desired_inr": round(total_sell_desired, 2),
        "total_sell_executable_inr": round(total_sell_executable, 2),
        "locked_overweight_inr": round(locked_overweight_total, 2),
        "targets_normalized": norm_targets,
        "rows": drift_rows,
    }


def plan_fresh_cash_deployment(
    drift_report: Dict[str, Any],
    fresh_cash_inr: float,
) -> Dict[str, Any]:
    """
    Zero-tax Cash-Flow Cure: allocate fresh incoming cash across underweight buckets
    against the post-deposit total base so zero units need to be sold.
    """
    cash = max(0.0, float(fresh_cash_inr or 0.0))
    base_val = float(drift_report.get("base_portfolio_inr", 0.0) or 0.0)
    post_base = base_val + cash
    rows = drift_report.get("rows", [])

    if cash <= 0 or post_base <= 0:
        return {
            "fresh_cash_inr": round(cash, 2),
            "post_deposit_base_inr": round(post_base, 2),
            "pre_drift_score_pp": drift_report.get("drift_score_pp", 0.0),
            "post_drift_score_pp": drift_report.get("drift_score_pp", 0.0),
            "allocations": [],
        }

    # Deficit against new post-deposit target weights ensures we do not overshoot any bucket
    deficits: Dict[str, float] = {}
    for r in rows:
        target_post_inr = post_base * (r["target_pct"] / 100.0)
        deficits[r["category"]] = max(0.0, target_post_inr - r["actual_inr"])

    total_deficit = sum(deficits.values())
    alloc_by_cat: Dict[str, float] = {r["category"]: 0.0 for r in rows}

    if total_deficit > 0:
        scale = min(1.0, cash / total_deficit)
        for cat, d_amt in deficits.items():
            alloc_by_cat[cat] = d_amt * scale
        remaining = cash - sum(alloc_by_cat.values())
        if remaining > 1.0:
            # Excess above exact deficits distributes proportionally by target weights
            for r in rows:
                alloc_by_cat[r["category"]] += remaining * (r["target_pct"] / 100.0)
    else:
        for r in rows:
            alloc_by_cat[r["category"]] = cash * (r["target_pct"] / 100.0)

    allocations: List[Dict[str, Any]] = []
    post_abs_drift_sum = 0.0
    for r in rows:
        cat = r["category"]
        buy_amt = round(alloc_by_cat[cat], 2)
        new_val = r["actual_inr"] + buy_amt
        new_pct = (new_val / post_base * 100.0) if post_base > 0 else 0.0
        post_drift = new_pct - r["target_pct"]
        post_abs_drift_sum += abs(post_drift)
        if buy_amt >= 100.0:
            allocations.append({
                "category": cat,
                "color": r["color"],
                "allocate_inr": buy_amt,
                "share_of_cash_pct": round((buy_amt / cash) * 100.0, 2),
                "pre_pct": r["actual_pct"],
                "post_pct": round(new_pct, 2),
                "target_pct": r["target_pct"],
                "post_drift_pp": round(post_drift, 2),
            })

    allocations.sort(key=lambda x: x["allocate_inr"], reverse=True)
    return {
        "fresh_cash_inr": round(cash, 2),
        "post_deposit_base_inr": round(post_base, 2),
        "pre_drift_score_pp": drift_report.get("drift_score_pp", 0.0),
        "post_drift_score_pp": round(post_abs_drift_sum / 2.0, 2),
        "allocations": allocations,
    }


def _classify_sip_mandate_category(mandate: Dict[str, Any]) -> str:
    """Map an active SIP mandate dict cleanly to one of the 8 canonical categories."""
    sname = str(mandate.get("scheme_name") or mandate.get("name") or "").strip()
    synthetic = CanonicalHolding(
        holding_id=f"SIP:{sname[:32]}",
        source=BrokerSource.CAMS,
        asset_class=AssetClass.DOMESTIC_MF,
        symbol=sname[:24],
        name=sname,
        quantity=1.0,
        average_price=1.0,
        current_price=1.0,
        invested_value=float(mandate.get("monthly_amount") or 0.0),
        current_value=float(mandate.get("monthly_amount") or 0.0),
        current_value_inr=float(mandate.get("monthly_amount") or 0.0),
    )
    categorized = categorize_holding(synthetic)
    return map_to_strict_category(categorized)


def _load_sip_mandates_safe(tenant_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Load active SIP mandates from tenant DB, calendar_engine, or master JSON."""
    if tenant_id:
        try:
            from modules.tenant_context import get_tenant_sip_mandates
            rows = get_tenant_sip_mandates(tenant_id)
            return [
                {
                    "debit_day": int(item.get("day", 1)),
                    "name": item.get("name") or item.get("scheme_name"),
                    "scheme_name": item.get("scheme_name") or item.get("name"),
                    "monthly_amount": float(item.get("amount", 0.0)),
                }
                for item in rows
            ]
        except Exception:
            return []
    try:
        from modules.calendar_engine import get_active_sip_mandates
        return get_active_sip_mandates()
    except Exception:
        sip_path = Path(__file__).resolve().parent.parent / "data" / "active_sip_mandates.json"
        if not sip_path.exists():
            return []
        try:
            raw = json.loads(sip_path.read_text(encoding="utf-8"))
            return [
                {
                    "debit_day": int(item.get("day", 1)),
                    "name": item.get("name") or item.get("scheme_name"),
                    "scheme_name": item.get("scheme_name") or item.get("name"),
                    "monthly_amount": float(item.get("amount", 0.0)),
                }
                for item in (raw if isinstance(raw, list) else [])
            ]
        except Exception:
            return []


def plan_sip_redirects(
    drift_report: Dict[str, Any],
    mandates: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Zero-Tax SIP Cure: group active monthly SIPs by canonical bucket and recommend
    pausing/redirecting overweight SIP flows toward underweight target buckets.
    """
    raw_mandates = mandates if mandates is not None else _load_sip_mandates_safe()
    by_cat_sip: Dict[str, Dict[str, Any]] = {
        name: {"monthly_inr": 0.0, "mandate_count": 0, "schemes": {}}
        for name in ALLOCATION_CATEGORY_NAMES
    }

    total_monthly_sip = 0.0
    for m in raw_mandates or []:
        amt = float(m.get("monthly_amount") or m.get("amount") or 0.0)
        if amt <= 0:
            continue
        cat = _classify_sip_mandate_category(m)
        sname = str(m.get("name") or m.get("scheme_name") or "SIP Mandate")
        by_cat_sip[cat]["monthly_inr"] += amt
        by_cat_sip[cat]["mandate_count"] += 1
        by_cat_sip[cat]["schemes"][sname] = by_cat_sip[cat]["schemes"].get(sname, 0.0) + amt
        total_monthly_sip += amt

    rows_by_cat = {r["category"]: r for r in drift_report.get("rows", [])}
    underweight_rows = [r for r in drift_report.get("rows", []) if r["delta_inr"] > 0]
    total_deficit = sum(r["delta_inr"] for r in underweight_rows)

    sip_category_rows: List[Dict[str, Any]] = []
    redirect_pool = 0.0

    for name in ALLOCATION_CATEGORY_NAMES:
        sip_info = by_cat_sip[name]
        cur_sip = sip_info["monthly_inr"]
        dr = rows_by_cat.get(name, {})
        drift_pp = float(dr.get("drift_pp", 0.0))
        delta_inr = float(dr.get("delta_inr", 0.0))

        # Suggest scaling down/pausing SIPs in categories already meaningfully overweight
        if cur_sip > 0 and drift_pp > 0.5:
            suggested_sip = 0.0 if drift_pp >= float(drift_report.get("tolerance_band_pct", 3.0)) else round(cur_sip * 0.5, -2)
            freed = max(0.0, cur_sip - suggested_sip)
            redirect_pool += freed
        else:
            suggested_sip = cur_sip
            freed = 0.0

        top_schemes = [
            {"name": k, "monthly_inr": round(v, 2)}
            for k, v in sorted(sip_info["schemes"].items(), key=lambda x: x[1], reverse=True)
        ]

        if cur_sip > 0 or delta_inr > 0:
            sip_category_rows.append({
                "category": name,
                "current_monthly_inr": round(cur_sip, 2),
                "current_sip_share_pct": round((cur_sip / total_monthly_sip * 100.0) if total_monthly_sip > 0 else 0.0, 2),
                "target_weight_pct": float(dr.get("target_pct", 0.0)),
                "drift_pp": round(drift_pp, 2),
                "delta_inr": round(delta_inr, 2),
                "freed_monthly_inr": round(freed, 2),
                "suggested_monthly_inr": round(suggested_sip, 2),
                "mandate_count": sip_info["mandate_count"],
                "schemes": top_schemes,
            })

    # Distribute redirected + baseline underweight flow in summary targets
    recommended_inflows: List[Dict[str, Any]] = []
    if redirect_pool > 0 and total_deficit > 0:
        for r in sorted(underweight_rows, key=lambda x: x["delta_inr"], reverse=True):
            add_sip = round(redirect_pool * (r["delta_inr"] / total_deficit), 0)
            if add_sip >= 500:
                recommended_inflows.append({
                    "category": r["category"],
                    "add_monthly_inr": add_sip,
                    "target_deficit_inr": r["delta_inr"],
                })

    months_to_cure = round(total_deficit / total_monthly_sip, 1) if (total_monthly_sip > 0 and total_deficit > 0) else None
    return {
        "total_monthly_sip_inr": round(total_monthly_sip, 2),
        "redirectable_monthly_inr": round(redirect_pool, 2),
        "total_underweight_deficit_inr": round(total_deficit, 2),
        "estimated_months_to_cure_via_sips": months_to_cure,
        "category_flows": sip_category_rows,
        "recommended_redirects": recommended_inflows,
    }


def plan_nps_internal_switch(
    holdings: Iterable[Any],
    drift_report: Dict[str, Any],
    owner_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Compute zero-tax internal scheme switch advice inside NPS Tier I accounts
    when Equity/Debt targets diverge and Tier I balances exist.
    """
    clean_owner = (owner_filter or "ALL").strip()
    nps_by_owner: Dict[str, Dict[str, float]] = {}

    for h in holdings or []:
        if classify_liquidity_tier(h) != LIQUIDITY_NPS_SWITCH:
            continue
        owner = str(_holding_field(h, "owner", "Primary") or "Primary").strip()
        if clean_owner.upper() != "ALL" and owner.lower() != clean_owner.lower():
            continue
        cat = map_to_strict_category(h)
        val = get_holding_inr_value(h)
        if val <= 0:
            continue
        bucket = nps_by_owner.setdefault(owner, {"India Equity": 0.0, "Debt": 0.0})
        if cat in bucket:
            bucket[cat] += val

    rows_by_cat = {r["category"]: r for r in drift_report.get("rows", [])}
    eq_delta = float(rows_by_cat.get("India Equity", {}).get("delta_inr", 0.0))
    debt_delta = float(rows_by_cat.get("Debt", {}).get("delta_inr", 0.0))

    switches: List[Dict[str, Any]] = []
    # Case A: Debt overweight (delta < 0) and India Equity underweight (delta > 0) -> Switch C/G -> E
    if debt_delta < -5000 and eq_delta > 5000:
        needed = min(abs(debt_delta), eq_delta)
        for owner, bal in nps_by_owner.items():
            if bal["Debt"] <= 1000 or needed <= 0:
                continue
            amt = min(bal["Debt"], needed)
            needed -= amt
            switches.append({
                "owner": owner,
                "from_category": "Debt",
                "from_schemes": "NPS Tier I Schemes C & G",
                "to_category": "India Equity",
                "to_schemes": "NPS Tier I Scheme E",
                "amount_inr": round(amt, 2),
                "tax_impact_inr": 0.0,
                "note": "Zero-tax internal PRAN scheme rebalance without withdrawing locked retirement funds.",
            })
    # Case B: India Equity overweight (delta < 0) and Debt underweight (delta > 0) -> Switch E -> C/G
    elif eq_delta < -5000 and debt_delta > 5000:
        needed = min(abs(eq_delta), debt_delta)
        for owner, bal in nps_by_owner.items():
            if bal["India Equity"] <= 1000 or needed <= 0:
                continue
            amt = min(bal["India Equity"], needed)
            needed -= amt
            switches.append({
                "owner": owner,
                "from_category": "India Equity",
                "from_schemes": "NPS Tier I Scheme E",
                "to_category": "Debt",
                "to_schemes": "NPS Tier I Schemes C & G",
                "amount_inr": round(amt, 2),
                "tax_impact_inr": 0.0,
                "note": "Zero-tax internal PRAN de-risking switch from Scheme E into Corporate/G-Sec bonds.",
            })

    return switches


def _lot_gain_ratio(lot: Dict[str, Any]) -> float:
    val = float(lot.get("current_value") or 0.0)
    if val <= 0:
        return 0.0
    return float(lot.get("unrealized_pnl") or 0.0) / val


def _extract_lot_index(
    portfolio: Any,
    owner_filter: str,
    tax_plan: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Load FIFO open lots & per-PAN Section 112A remaining exemptions from tax_planner."""
    if tax_plan is None:
        from modules.tax_planner import compute_tax_harvesting_plan
        tax_plan = compute_tax_harvesting_plan(
            portfolio,
            owner_filter=owner_filter,
            include_open_lots=True,
        )

    pan_rem_112a: Dict[str, float] = {}
    for o_name, o_data in (tax_plan.get("owner_summaries") or {}).items():
        rs = o_data.get("realized_summary") or {}
        pan_rem_112a[o_name] = float(rs.get("ltcg_exemption_remaining", 125000.0) or 0.0)

    holdings_list = _holding_field(portfolio, "holdings", []) or []
    liquid_ids = {
        str(_holding_field(h, "holding_id", ""))
        for h in holdings_list
        if classify_liquidity_tier(h) == LIQUIDITY_LIQUID and map_to_strict_category(h) != "Cash & Bank Balance"
    }

    open_lots: List[Dict[str, Any]] = []
    seen_holding_ids = set()
    for lot in tax_plan.get("open_lots") or []:
        hid = str(lot.get("holding_id") or "")
        if hid and hid not in liquid_ids:
            continue
        lot_val = float(lot.get("current_value") or 0.0)
        if lot_val <= 1.0:
            continue
        lot_owner = str(lot.get("owner") or "Primary")
        if owner_filter.upper() != "ALL" and lot_owner.lower() != owner_filter.lower():
            continue
        pan_rem_112a.setdefault(lot_owner, 125000.0)
        seen_holding_ids.add(hid)
        open_lots.append(dict(lot))

    return {
        "open_lots": open_lots,
        "pan_rem_112a": pan_rem_112a,
        "seen_holding_ids": seen_holding_ids,
    }


def _select_tax_minimized_sells(
    category: str,
    sell_target_inr: float,
    lots_for_cat: List[Dict[str, Any]],
    pan_rem_112a: Dict[str, float],
    allow_stcg: bool = False,
    min_domestic_trade_inr: float = 10000.0,
    min_overseas_trade_inr: float = 45000.0,
) -> Dict[str, Any]:
    """
    Select FIFO lots inside an overweight category strictly minimizing rupee tax:
    STCL Losses (-20% benefit) -> LTCL Losses (-12.5%) -> Sec 112A Tax-Free LTCG (0%)
    -> Low-Gain LTCG (12.5%) -> STCG (20%, only when allow_stcg=True).
    """
    rem_to_sell = float(sell_target_inr)
    trades: List[Dict[str, Any]] = []
    deferred_alerts: List[Dict[str, Any]] = []
    commission_warnings: List[Dict[str, Any]] = []

    if rem_to_sell <= 0 or not lots_for_cat:
        return {
            "trades": trades,
            "deferred_alerts": deferred_alerts,
            "commission_warnings": commission_warnings,
            "remaining_unfilled_inr": round(rem_to_sell, 2),
        }

    # Remaining available slice per lot (so a Sec 112A lot partially tax-free can split cleanly)
    lot_rem = [float(l.get("current_value") or 0.0) for l in lots_for_cat]

    def _emit_sell(idx: int, gross_sell: float, tier: str, eff_tax_rate_on_gain: float, gain_exempt: float = 0.0) -> None:
        nonlocal rem_to_sell
        lot = lots_for_cat[idx]
        lot_val = float(lot.get("current_value") or 0.0)
        lot_units = float(lot.get("units") or 0.0)
        lot_pnl = float(lot.get("unrealized_pnl") or 0.0)
        if lot_val <= 0 or gross_sell <= 0:
            return
        src = str(lot.get("source") or "").upper()
        is_overseas_broker = src in ("PAASA", "PAISA", "INDMONEY")
        min_ticket = min_overseas_trade_inr if is_overseas_broker else min_domestic_trade_inr
        selling_full_lot = abs(gross_sell - lot_val) <= 1.0
        if gross_sell < min_ticket and not (selling_full_lot and not is_overseas_broker and gross_sell >= 2000.0):
            if is_overseas_broker:
                commission_warnings.append({
                    "symbol": lot.get("symbol"),
                    "source": src,
                    "category_8": category,
                    "skipped_inr": round(gross_sell, 2),
                    "min_ticket_inr": min_overseas_trade_inr,
                    "reason": f"Skipped sub-₹{min_overseas_trade_inr:,.0f} overseas {src} trim on {lot.get('symbol')} to avoid IBKR/IFSC fixed-commission drag.",
                })
            return

        frac = min(1.0, gross_sell / lot_val)
        units_to_sell = round(lot_units * frac, 4)
        realized_gain = lot_pnl * frac
        taxable_gain = max(0.0, realized_gain - gain_exempt)
        if realized_gain < 0:
            est_tax = -abs(realized_gain) * eff_tax_rate_on_gain
        else:
            est_tax = taxable_gain * eff_tax_rate_on_gain

        trades.append({
            "holding_id": lot.get("holding_id"),
            "symbol": lot.get("symbol"),
            "name": lot.get("name"),
            "owner": lot.get("owner", "Primary"),
            "source": src,
            "category_8": category,
            "buy_date": lot.get("buy_date"),
            "days_held": int(lot.get("days_held") or 0),
            "days_to_ltcg": int(lot.get("days_to_ltcg") or 0),
            "tax_tier": tier,
            "is_sec_112a": bool(lot.get("is_sec_112a", True)),
            "units_to_sell": units_to_sell,
            "gross_proceeds_inr": round(gross_sell, 2),
            "realized_gain_inr": round(realized_gain, 2),
            "sec_112a_exempt_used_inr": round(gain_exempt, 2),
            "estimated_tax_inr": round(est_tax, 2),
            "effective_tax_pct": round((est_tax / gross_sell * 100.0) if gross_sell > 0 else 0.0, 2),
        })
        lot_rem[idx] = max(0.0, lot_rem[idx] - gross_sell)
        rem_to_sell = max(0.0, rem_to_sell - gross_sell)

    # Pass 1: Loss lots (STCL then LTCL)
    loss_indices = [i for i, l in enumerate(lots_for_cat) if float(l.get("unrealized_pnl") or 0.0) < -10.0]
    loss_indices.sort(key=lambda i: (0 if not lots_for_cat[i].get("is_long_term") else 1, _lot_gain_ratio(lots_for_cat[i])))
    for i in loss_indices:
        if rem_to_sell <= 1.0:
            break
        take = min(rem_to_sell, lot_rem[i])
        is_lt = bool(lots_for_cat[i].get("is_long_term"))
        _emit_sell(i, take, "LOSS_LTCL" if is_lt else "LOSS_STCL", 0.125 if is_lt else 0.20)

    # Pass 2: Domestic Sec 112A Long-Term Winners inside remaining per-PAN Rs 1.25L tax-free cap
    free_indices = [
        i for i, l in enumerate(lots_for_cat)
        if lot_rem[i] > 1.0 and l.get("is_sec_112a", True) and l.get("is_long_term") and float(l.get("unrealized_pnl") or 0.0) > 0
    ]
    free_indices.sort(key=lambda i: _lot_gain_ratio(lots_for_cat[i]), reverse=True)
    for i in free_indices:
        if rem_to_sell <= 1.0:
            break
        l = lots_for_cat[i]
        owner = str(l.get("owner") or "Primary")
        rem_cap = pan_rem_112a.get(owner, 0.0)
        if rem_cap <= 1.0:
            continue
        lot_val = float(l.get("current_value") or 0.0)
        lot_gain = float(l.get("unrealized_pnl") or 0.0)
        gain_ratio = lot_gain / lot_val if lot_val > 0 else 0.0
        max_tax_free_proceeds = (rem_cap / gain_ratio) if gain_ratio > 0 else lot_rem[i]
        take = min(rem_to_sell, lot_rem[i], max_tax_free_proceeds)
        if take > 1.0:
            exempt_gain = min(rem_cap, take * gain_ratio)
            before_rem = rem_to_sell
            _emit_sell(i, take, "SEC_112A_FREE", 0.125, gain_exempt=exempt_gain)
            if rem_to_sell < before_rem:
                pan_rem_112a[owner] = max(0.0, rem_cap - exempt_gain)

    # Pass 3: Remaining LTCG lots sorted by lowest gain-to-value ratio (highest cost basis first)
    ltcg_indices = [
        i for i, l in enumerate(lots_for_cat)
        if lot_rem[i] > 1.0 and l.get("is_long_term") and float(l.get("unrealized_pnl") or 0.0) >= 0
    ]
    ltcg_indices.sort(key=lambda i: _lot_gain_ratio(lots_for_cat[i]))
    for i in ltcg_indices:
        if rem_to_sell <= 1.0:
            break
        take = min(rem_to_sell, lot_rem[i])
        _emit_sell(i, take, "LTCG_TAXABLE", 0.125)

    # Collect STCG aging alerts & optionally execute Pass 4 STCG sells
    stcg_indices = [
        i for i, l in enumerate(lots_for_cat)
        if lot_rem[i] > 1.0 and not l.get("is_long_term") and float(l.get("unrealized_pnl") or 0.0) >= 0
    ]
    stcg_indices.sort(key=lambda i: _lot_gain_ratio(lots_for_cat[i]))

    for i in stcg_indices:
        l = lots_for_cat[i]
        days_left = int(l.get("days_to_ltcg") or 0)
        lot_gain = float(l.get("unrealized_pnl") or 0.0)
        if lot_gain > 500.0 and days_left <= 65:
            deferred_alerts.append({
                "symbol": l.get("symbol"),
                "owner": l.get("owner", "Primary"),
                "category_8": category,
                "days_to_ltcg": days_left,
                "lot_value_inr": round(lot_rem[i], 2),
                "unrealized_gain_inr": round(lot_gain, 2),
                "wait_tax_savings_inr": round(lot_gain * (0.20 - 0.125), 2),
                "message": f"Hold {l.get('symbol')} ({days_left}d to LTCG) to drop tax from 20% STCG to 12.5% LTCG.",
            })

    if allow_stcg and rem_to_sell > 1.0:
        for i in stcg_indices:
            if rem_to_sell <= 1.0:
                break
            take = min(rem_to_sell, lot_rem[i])
            _emit_sell(i, take, "STCG_TAXABLE", 0.20)
    elif rem_to_sell > 1.0 and stcg_indices and not deferred_alerts:
        deferred_alerts.append({
            "symbol": lots_for_cat[stcg_indices[0]].get("symbol"),
            "owner": lots_for_cat[stcg_indices[0]].get("owner", "Primary"),
            "category_8": category,
            "days_to_ltcg": int(lots_for_cat[stcg_indices[0]].get("days_to_ltcg") or 0),
            "lot_value_inr": round(sum(lot_rem[idx] for idx in stcg_indices), 2),
            "unrealized_gain_inr": round(sum(float(lots_for_cat[idx].get("unrealized_pnl") or 0.0) for idx in stcg_indices), 2),
            "wait_tax_savings_inr": 0.0,
            "message": f"Remaining ₹{rem_to_sell:,.0f} trim in {category} requires 20% STCG sells (blocked by STCG guard; cure via SIP redirect or toggle Allow STCG).",
        })

    return {
        "trades": trades,
        "deferred_alerts": deferred_alerts,
        "commission_warnings": commission_warnings,
        "remaining_unfilled_inr": round(rem_to_sell, 2),
    }


def plan_tax_aware_rebalance(
    portfolio: Any,
    targets: Optional[Dict[str, float]] = None,
    scope_mode: str = SCOPE_LIQUID,
    tolerance_band_pct: float = 3.0,
    owner_filter: str = "ALL",
    fresh_cash_inr: float = 0.0,
    allow_stcg: bool = False,
    min_domestic_trade_inr: float = 10000.0,
    min_overseas_trade_inr: float = 45000.0,
    tax_plan: Optional[Dict[str, Any]] = None,
    mandates: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    End-to-end Constraint & Tax-Aware Rebalancing Engine:
    Computes drift, zero-tax cures (fresh cash + active SIP redirect + NPS Tier I internal switch),
    and tax-minimized FIFO sell lots across multiple PANs.
    """
    holdings = _holding_field(portfolio, "holdings", []) or []
    drift_report = compute_allocation_drift(
        holdings,
        targets=targets,
        scope_mode=scope_mode,
        tolerance_band_pct=tolerance_band_pct,
        owner_filter=owner_filter,
    )

    fresh_cash_plan = plan_fresh_cash_deployment(drift_report, fresh_cash_inr)
    sip_redirect_plan = plan_sip_redirects(drift_report, mandates=mandates)
    nps_switches = plan_nps_internal_switch(holdings, drift_report, owner_filter=owner_filter)

    lot_ctx = _extract_lot_index(portfolio, owner_filter=owner_filter, tax_plan=tax_plan)
    lots_by_cat: Dict[str, List[Dict[str, Any]]] = {name: [] for name in ALLOCATION_CATEGORY_NAMES}
    for lot in lot_ctx["open_lots"]:
        cat8 = lot.get("category_8") or "India Equity"
        if cat8 in lots_by_cat:
            lots_by_cat[cat8].append(lot)

    pan_rem = dict(lot_ctx["pan_rem_112a"])
    sell_trades: List[Dict[str, Any]] = []
    deferred_alerts: List[Dict[str, Any]] = []
    commission_warnings: List[Dict[str, Any]] = []

    for row in drift_report["rows"]:
        if row["in_band"] or row["executable_trim_inr"] <= 0:
            continue
        cat_res = _select_tax_minimized_sells(
            category=row["category"],
            sell_target_inr=row["executable_trim_inr"],
            lots_for_cat=lots_by_cat.get(row["category"], []),
            pan_rem_112a=pan_rem,
            allow_stcg=allow_stcg,
            min_domestic_trade_inr=min_domestic_trade_inr,
            min_overseas_trade_inr=min_overseas_trade_inr,
        )
        sell_trades.extend(cat_res["trades"])
        deferred_alerts.extend(cat_res["deferred_alerts"])
        commission_warnings.extend(cat_res["commission_warnings"])

    gross_proceeds = sum(t["gross_proceeds_inr"] for t in sell_trades)
    sec_112a_used = sum(t["sec_112a_exempt_used_inr"] for t in sell_trades)
    total_realized_gain = sum(t["realized_gain_inr"] for t in sell_trades)
    gross_tax = sum(max(0.0, t["estimated_tax_inr"]) for t in sell_trades)
    loss_offset_saved = sum(abs(t["estimated_tax_inr"]) for t in sell_trades if t["estimated_tax_inr"] < 0)
    net_tax = max(0.0, gross_tax - loss_offset_saved)

    deployable_buy_pool = max(0.0, gross_proceeds - net_tax) + max(0.0, float(fresh_cash_inr or 0.0))
    buy_allocations: List[Dict[str, Any]] = []
    underweight_rows = [r for r in drift_report["rows"] if r["delta_inr"] > 0]
    total_buy_gap = sum(r["delta_inr"] for r in underweight_rows)
    if deployable_buy_pool > 0 and total_buy_gap > 0:
        for r in sorted(underweight_rows, key=lambda x: x["delta_inr"], reverse=True):
            share = r["delta_inr"] / total_buy_gap
            amt = round(deployable_buy_pool * share, 2)
            if amt >= 500.0:
                buy_allocations.append({
                    "category": r["category"],
                    "color": r["color"],
                    "buy_inr": amt,
                    "target_gap_inr": r["delta_inr"],
                    "share_pct": round(share * 100.0, 2),
                })

    return {
        "drift_report": drift_report,
        "zero_tax_options": {
            "fresh_cash_plan": fresh_cash_plan,
            "sip_redirect_plan": sip_redirect_plan,
            "nps_switches": nps_switches,
        },
        "sell_trades": sell_trades,
        "buy_allocations": buy_allocations,
        "deferred_stcg_alerts": deferred_alerts,
        "commission_warnings": commission_warnings,
        "tax_summary": {
            "gross_sell_inr": round(gross_proceeds, 2),
            "deployable_buy_pool_inr": round(deployable_buy_pool, 2),
            "total_realized_gain_inr": round(total_realized_gain, 2),
            "sec_112a_exemption_used_inr": round(sec_112a_used, 2),
            "gross_tax_before_offsets_inr": round(gross_tax, 2),
            "loss_offset_tax_saved_inr": round(loss_offset_saved, 2),
            "net_estimated_tax_inr": round(net_tax, 2),
            "effective_tax_rate_on_proceeds_pct": round((net_tax / gross_proceeds * 100.0) if gross_proceeds > 0 else 0.0, 2),
            "per_pan_112a_remaining_after": {k: round(v, 2) for k, v in pan_rem.items()},
        },
    }

