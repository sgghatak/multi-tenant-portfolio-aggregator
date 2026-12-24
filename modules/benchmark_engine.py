from __future__ import annotations

import json
import math
import threading
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from loguru import logger
except ImportError:
    import logging

    logger = logging.getLogger(__name__)
    logger.success = logger.info  # type: ignore[attr-defined]

from modules.history_store import HistoryStore, IST, get_history_store, ist_today
from modules.xirr import calculate_xirr

DEFAULT_RISK_FREE_RATE_PCT = 6.5

DEFAULT_BLEND_WEIGHTS: Dict[str, float] = {
    "NIFTY50_TRI": 40.0,
    "DEBT_75": 25.0,
    "SP500_INR": 15.0,
    "REIT_INVIT": 10.0,
    "GOLD": 10.0,
}

# Curated institutional benchmark catalog
BENCHMARK_CATALOG: Dict[str, Dict[str, Any]] = {
    "NIFTY50": {
        "id": "NIFTY50",
        "name": "Nifty 50",
        "short_name": "Nifty 50",
        "symbol": "^NSEI",
        "currency": "INR",
        "kind": "INDEX",
        "tz_offset_hours": 5.5,
        "color": "#f59e0b",
        "description": "NSE Nifty 50 large-cap price index",
    },
    "NIFTY50_TRI": {
        "id": "NIFTY50_TRI",
        "name": "Nifty 50 TRI (BeES)",
        "short_name": "Nifty 50 TRI",
        "symbol": "NIFTYBEES.NS",
        "currency": "INR",
        "kind": "ETF_TRI",
        "tz_offset_hours": 5.5,
        "color": "#fbbf24",
        "description": "Nippon Nifty 50 BeES ETF proxy (reflects dividend accumulation)",
    },
    "SENSEX": {
        "id": "SENSEX",
        "name": "BSE Sensex",
        "short_name": "Sensex",
        "symbol": "^BSESN",
        "currency": "INR",
        "kind": "INDEX",
        "tz_offset_hours": 5.5,
        "color": "#fb7185",
        "description": "S&P BSE Sensex 30 index",
    },
    "NIFTYNEXT50": {
        "id": "NIFTYNEXT50",
        "name": "Nifty Next 50",
        "short_name": "Nifty Next 50",
        "symbol": "^NSMIDCP",
        "currency": "INR",
        "kind": "INDEX",
        "tz_offset_hours": 5.5,
        "color": "#14b8a6",
        "description": "NSE Nifty Next 50 price index (stocks ranked 51-100)",
    },
    "NIFTYNEXT50_TRI": {
        "id": "NIFTYNEXT50_TRI",
        "name": "Nifty Next 50 (Junior BeES)",
        "short_name": "Next 50 TRI",
        "symbol": "JUNIORBEES.NS",
        "currency": "INR",
        "kind": "ETF_TRI",
        "tz_offset_hours": 5.5,
        "color": "#2dd4bf",
        "description": "Nippon Nifty Next 50 Junior BeES ETF proxy (reflects dividends)",
    },
    "NIFTY500": {
        "id": "NIFTY500",
        "name": "Nifty 500",
        "short_name": "Nifty 500",
        "symbol": "^CRSLDX",
        "currency": "INR",
        "kind": "INDEX",
        "tz_offset_hours": 5.5,
        "color": "#f97316",
        "description": "NSE Nifty 500 broad multi-cap Indian equity benchmark",
    },
    "NIFTYBANK": {
        "id": "NIFTYBANK",
        "name": "Nifty Bank",
        "short_name": "Nifty Bank",
        "symbol": "^NSEBANK",
        "currency": "INR",
        "kind": "INDEX",
        "tz_offset_hours": 5.5,
        "color": "#8b5cf6",
        "description": "NSE Nifty Bank sectoral index",
    },
    "MIDCAP150": {
        "id": "MIDCAP150",
        "name": "Nifty Midcap 150",
        "short_name": "Midcap 150",
        "symbol": "NIFTYMIDCAP150.NS",
        "fallback_symbol": "MID150BEES.NS",
        "currency": "INR",
        "kind": "INDEX",
        "tz_offset_hours": 5.5,
        "color": "#a855f7",
        "description": "NSE Nifty Midcap 150 index",
    },
    "SMALLCAP250": {
        "id": "SMALLCAP250",
        "name": "Nifty Smallcap 250",
        "short_name": "Smallcap 250",
        "symbol": "NIFTYSMLCAP250.NS",
        "currency": "INR",
        "kind": "INDEX",
        "tz_offset_hours": 5.5,
        "color": "#ec4899",
        "description": "NSE Nifty Smallcap 250 index",
    },
    "SP500": {
        "id": "SP500",
        "name": "S&P 500 (USD)",
        "short_name": "S&P 500 USD",
        "symbol": "^GSPC",
        "currency": "USD",
        "kind": "INDEX",
        "tz_offset_hours": -5.0,
        "color": "#38bdf8",
        "description": "S&P 500 in native USD",
    },
    "SP500_INR": {
        "id": "SP500_INR",
        "name": "S&P 500 (INR)",
        "short_name": "S&P 500 INR",
        "base_id": "SP500",
        "symbol": "^GSPC",
        "currency": "INR",
        "kind": "INDEX_INR",
        "tz_offset_hours": -5.0,
        "color": "#0ea5e9",
        "description": "S&P 500 adjusted for USD/INR exchange rate",
    },
    "NASDAQ": {
        "id": "NASDAQ",
        "name": "Nasdaq Composite (USD)",
        "short_name": "Nasdaq USD",
        "symbol": "^IXIC",
        "currency": "USD",
        "kind": "INDEX",
        "tz_offset_hours": -5.0,
        "color": "#818cf8",
        "description": "Nasdaq Composite in native USD",
    },
    "NASDAQ_INR": {
        "id": "NASDAQ_INR",
        "name": "Nasdaq Composite (INR)",
        "short_name": "Nasdaq INR",
        "base_id": "NASDAQ",
        "symbol": "^IXIC",
        "currency": "INR",
        "kind": "INDEX_INR",
        "tz_offset_hours": -5.0,
        "color": "#6366f1",
        "description": "Nasdaq Composite adjusted for USD/INR exchange rate",
    },
    "NASDAQ100_INR": {
        "id": "NASDAQ100_INR",
        "name": "Nasdaq 100 (INR)",
        "short_name": "Nasdaq 100 INR",
        "symbol": "^NDX",
        "currency": "INR",
        "source_currency": "USD",
        "kind": "INDEX_INR",
        "tz_offset_hours": -5.0,
        "color": "#4f46e5",
        "description": "Nasdaq 100 large-cap US index adjusted for USD/INR exchange rate",
    },
    "GLOBAL_INR": {
        "id": "GLOBAL_INR",
        "name": "Global All-Cap (VT INR)",
        "short_name": "Global VT INR",
        "symbol": "VT",
        "currency": "INR",
        "source_currency": "USD",
        "kind": "ETF_INR",
        "tz_offset_hours": -5.0,
        "color": "#0284c7",
        "description": "Vanguard Total World Stock ETF (US + International + EM) in INR",
    },
    "GOLD": {
        "id": "GOLD",
        "name": "Gold (INR BeES)",
        "short_name": "Gold INR",
        "symbol": "GOLDBEES.NS",
        "currency": "INR",
        "kind": "COMMODITY",
        "tz_offset_hours": 5.5,
        "color": "#eab308",
        "description": "Nippon India ETF Gold BeES (INR gold benchmark)",
    },
    "REIT_INVIT": {
        "id": "REIT_INVIT",
        "name": "India REITs & InvITs TRI",
        "short_name": "REIT / InvIT",
        "symbol": "COMPOSITE_REIT_INVIT",
        "constituents": (
            "INDIGRID.NS",
            "IRBINVIT.NS",
            "EMBASSY.NS",
            "MINDSPACE.NS",
            "BIRET.NS",
            "PGINVIT.NS",
        ),
        "currency": "INR",
        "kind": "COMPOSITE",
        "tz_offset_hours": 5.5,
        "color": "#10b981",
        "description": "Distribution-adjusted basket of India REITs & InvITs (Embassy, Mindspace, Brookfield, IndiGrid, PowerGrid, IRB)",
    },
    "US_REIT_INR": {
        "id": "US_REIT_INR",
        "name": "US / Global REIT (VNQ INR)",
        "short_name": "US REIT INR",
        "symbol": "VNQ",
        "currency": "INR",
        "source_currency": "USD",
        "kind": "ETF_INR",
        "tz_offset_hours": -5.0,
        "color": "#f472b6",
        "description": "Vanguard Real Estate ETF (VNQ) total return in INR",
    },
    "DEBT_75": {
        "id": "DEBT_75",
        "name": "Debt 7.5% Fixed Yield",
        "short_name": "Debt 7.5%",
        "symbol": "SYNTHETIC_DEBT_75",
        "currency": "INR",
        "kind": "SYNTHETIC",
        "annual_rate_pct": 7.5,
        "color": "#64748b",
        "description": "Steady 7.5% p.a. compounded Indian fixed-income benchmark",
    },
    "BLENDED": {
        "id": "BLENDED",
        "name": "Policy Blended Benchmark",
        "short_name": "Policy Blend",
        "symbol": "BLENDED_POLICY",
        "currency": "INR",
        "kind": "BLENDED",
        "color": "#22c55e",
        "description": "Weighted multi-asset benchmark matching target Equity/US/Debt/REIT-InvIT/Gold mix",
    },
}

FX_SERIES_SPECS: Dict[str, Dict[str, Any]] = {
    "USDINR": {"symbol": "USDINR=X", "fallback_symbol": "INR=X", "tz_offset_hours": 0.0},
    "EURINR": {"symbol": "EURINR=X", "fallback_symbol": None, "tz_offset_hours": 0.0},
    "GBPINR": {"symbol": "GBPINR=X", "fallback_symbol": None, "tz_offset_hours": 0.0},
}


def _parse_iso_date(d: str | date) -> date:
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    return datetime.strptime(str(d)[:10], "%Y-%m-%d").date()


def sanitize_transient_price_glitches(
    price_map: Dict[str, float],
    max_run_days: int = 5,
) -> Dict[str, float]:
    """
    Heal brief Yahoo Finance split-adjustment glitches (e.g., Dec 2019 NSE ETF
    10:1/100:1 inversions where price collapses >65% or spikes >180% for 1-5 trading
    sessions before snapping back into the pre-glitch band).
    Real drawdowns persist and are left untouched.
    """
    if not price_map or len(price_map) < 3:
        return dict(price_map)
    ordered = sorted((dt, float(px)) for dt, px in price_map.items() if float(px) > 0)
    n = len(ordered)
    if n < 3:
        return dict(price_map)

    dates = [dt for dt, _ in ordered]
    healed = [px for _, px in ordered]
    i = 1
    while i < n - 1:
        anchor = healed[i - 1]
        cur = healed[i]
        ratio = (cur / anchor) if anchor > 0 else 1.0
        if ratio < 0.35 or ratio > 2.8:
            snap_idx = None
            limit = min(n, i + max_run_days + 1)
            for j in range(i + 1, limit):
                r_back = healed[j] / anchor
                if 0.65 <= r_back <= 1.50:
                    snap_idx = j
                    break
            if snap_idx is not None:
                end_val = healed[snap_idx]
                span = snap_idx - (i - 1)
                for k in range(i, snap_idx):
                    frac = (k - (i - 1)) / float(span)
                    healed[k] = round(anchor + frac * (end_val - anchor), 6)
                i = snap_idx + 1
                continue
        i += 1
    return {dt: px for dt, px in zip(dates, healed)}


def fetch_yahoo_daily_candles(
    symbol: str,
    start_date: date,
    end_date: date,
    tz_offset_hours: float = 5.5,
    timeout: float = 12.0,
) -> List[Dict[str, Any]]:
    """
    Fetch daily OHLC closes from Yahoo Finance v8 chart API without third-party dataframe deps.
    Returns chronological list of {'price_date', 'close', 'adj_close'}.
    """
    period1 = int(datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc).timestamp()) - 86400
    period2 = int(datetime.combine(end_date + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc).timestamp()) + 86400
    encoded_sym = urllib.parse.quote(symbol, safe="")
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded_sym}"
        f"?period1={period1}&period2={period2}&interval=1d&includeAdjustedClose=true"
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    results = payload.get("chart", {}).get("result") or []
    if not results:
        return []

    block = results[0]
    meta = block.get("meta", {})
    gmt_offset = meta.get("gmtoffset")
    if gmt_offset is not None:
        tz = timezone(timedelta(seconds=int(gmt_offset)))
    else:
        tz = timezone(timedelta(hours=tz_offset_hours))

    timestamps = block.get("timestamp") or []
    indicators = block.get("indicators") or {}
    quotes = (indicators.get("quote") or [{}])[0]
    closes = quotes.get("close") or []
    adj_blocks = indicators.get("adjclose") or []
    adj_closes = adj_blocks[0].get("adjclose") if adj_blocks else []

    by_date: Dict[str, Dict[str, Any]] = {}
    for idx, ts in enumerate(timestamps):
        if ts is None or idx >= len(closes):
            continue
        close_val = closes[idx]
        if close_val is None:
            continue
        c_float = float(close_val)
        if not math.isfinite(c_float) or c_float <= 0:
            continue

        adj_val = c_float
        if idx < len(adj_closes) and adj_closes[idx] is not None:
            a_float = float(adj_closes[idx])
            if math.isfinite(a_float) and a_float > 0:
                adj_val = a_float

        local_dt = datetime.fromtimestamp(int(ts), tz=timezone.utc).astimezone(tz).date()
        if local_dt < start_date or local_dt > end_date:
            continue

        dt_str = local_dt.isoformat()
        by_date[dt_str] = {
            "price_date": dt_str,
            "close": round(c_float, 6),
            "adj_close": round(adj_val, 6),
        }

    ordered_dates = sorted(by_date.keys())
    clean_close = sanitize_transient_price_glitches(
        {dt: by_date[dt]["close"] for dt in ordered_dates}
    )
    clean_adj = sanitize_transient_price_glitches(
        {dt: by_date[dt]["adj_close"] for dt in ordered_dates}
    )
    return [
        {
            "price_date": dt,
            "close": clean_close[dt],
            "adj_close": clean_adj[dt],
        }
        for dt in ordered_dates
    ]


def fetch_composite_daily_candles(
    constituents: Sequence[str],
    start_date: date,
    end_date: date,
    tz_offset_hours: float = 5.5,
    fetcher: Optional[Callable[[str, date, date, float], List[Dict[str, Any]]]] = None,
) -> List[Dict[str, Any]]:
    """
    Build an equal-weighted Total-Return composite candle series (Base = 100.0) from
    constituent Yahoo Finance tickers without survivorship jump on later listings.
    """
    fn = fetcher or fetch_yahoo_daily_candles
    maps: Dict[str, Dict[str, float]] = {}
    for sym in constituents:
        try:
            rows = fn(sym, start_date, end_date, tz_offset_hours)
            if rows:
                maps[sym] = {
                    r["price_date"]: float(r.get("adj_close") or r.get("close") or 0.0)
                    for r in rows
                    if float(r.get("adj_close") or r.get("close") or 0.0) > 0
                }
        except Exception as exc:
            logger.debug(f"[BenchmarkEngine] Composite constituent {sym} fetch error: {exc}")

    all_dates = sorted({dt for mp in maps.values() for dt in mp})
    if not all_dates:
        return []

    idx_val = 100.0
    candles: List[Dict[str, Any]] = [
        {"price_date": all_dates[0], "close": 100.0, "adj_close": 100.0}
    ]
    for i in range(1, len(all_dates)):
        d0 = all_dates[i - 1]
        d1 = all_dates[i]
        rets: List[float] = []
        for mp in maps.values():
            p0 = mp.get(d0)
            p1 = mp.get(d1)
            if p0 and p1 and p0 > 0:
                rets.append((p1 / p0) - 1.0)
        if rets:
            idx_val *= 1.0 + (sum(rets) / len(rets))
        v = round(idx_val, 6)
        candles.append({"price_date": d1, "close": v, "adj_close": v})

    return candles


def resolve_date_range(
    range_key: str,
    available_dates: Sequence[str],
    custom_start: Optional[str] = None,
    custom_end: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Convert range token (1M, 3M, 6M, YTD, FYTD, 1Y, 3Y, 5Y, MAX, CUSTOM) to ISO start/end."""
    if not available_dates:
        return None, None

    latest_str = custom_end[:10] if custom_end else available_dates[-1]
    earliest_str = available_dates[0]
    end_dt = _parse_iso_date(latest_str)
    key = (range_key or "1Y").upper().strip()

    if key == "CUSTOM" and custom_start:
        start_dt = _parse_iso_date(custom_start)
    elif key == "1M":
        start_dt = end_dt - timedelta(days=30)
    elif key == "3M":
        start_dt = end_dt - timedelta(days=91)
    elif key == "6M":
        start_dt = end_dt - timedelta(days=182)
    elif key == "YTD":
        start_dt = date(end_dt.year, 1, 1)
    elif key == "FYTD":
        fy_year = end_dt.year if end_dt.month >= 4 else end_dt.year - 1
        start_dt = date(fy_year, 4, 1)
    elif key == "1Y":
        start_dt = end_dt - timedelta(days=365)
    elif key == "3Y":
        start_dt = end_dt - timedelta(days=365 * 3)
    elif key == "5Y":
        start_dt = end_dt - timedelta(days=365 * 5)
    else:  # MAX
        start_dt = _parse_iso_date(earliest_str)

    start_str = max(start_dt.isoformat(), earliest_str)
    return start_str, latest_str


def _build_price_lookup_on_dates(
    target_dates: Sequence[str],
    price_rows: Sequence[Dict[str, Any]],
    price_field: str = "adj_close_inr",
) -> Dict[str, float]:
    """
    Align sparse trading-day benchmark prices onto target_dates via causal forward-fill
    (with initial earliest-known backfill only prior to the first available quote).
    """
    if not target_dates or not price_rows:
        return {}

    sorted_rows = sorted(price_rows, key=lambda r: r["price_date"])
    raw_map: Dict[str, float] = {}
    for r in sorted_rows:
        val = float(r.get(price_field) or r.get("close_inr") or 0.0)
        if val > 0:
            raw_map[r["price_date"]] = val
    if not raw_map:
        return {}

    clean_map = sanitize_transient_price_glitches(raw_map)
    clean_points = sorted(clean_map.items(), key=lambda x: x[0])

    aligned: Dict[str, float] = {}
    ptr = 0
    last_price: Optional[float] = None
    first_price = clean_points[0][1]

    for dt in target_dates:
        while ptr < len(clean_points) and clean_points[ptr][0] <= dt:
            last_price = clean_points[ptr][1]
            ptr += 1
        if last_price is not None and last_price > 0:
            aligned[dt] = last_price
        elif first_price > 0:
            aligned[dt] = first_price

    return aligned


def _build_synthetic_debt_series(
    target_dates: Sequence[str],
    annual_rate_pct: float = 7.5,
) -> Dict[str, float]:
    """Generate steady compounded synthetic debt index on target_dates."""
    if not target_dates:
        return {}
    d0 = _parse_iso_date(target_dates[0])
    out: Dict[str, float] = {}
    rate = annual_rate_pct / 100.0
    for dt in target_dates:
        days = (_parse_iso_date(dt) - d0).days
        out[dt] = 100.0 * ((1.0 + rate) ** (days / 365.25))
    return out


def compute_twr_series(portfolio_rows: Sequence[Dict[str, Any]]) -> List[float]:
    """
    Compute daily Time-Weighted Return (Base = 100.0) using Modified Dietz sub-period returns.
    Immune to deposits, SIP inflows, and withdrawals.
    """
    if not portfolio_rows:
        return []

    twr: List[float] = [100.0]
    for idx in range(1, len(portfolio_rows)):
        prev_val = float(portfolio_rows[idx - 1]["portfolio_value_inr"] or 0.0)
        cur_val = float(portfolio_rows[idx]["portfolio_value_inr"] or 0.0)
        cf = float(portfolio_rows[idx].get("net_cashflow_inr") or 0.0)

        if prev_val <= 1.0:
            if cf > 1.0 and cur_val > 0:
                sub_ret = (cur_val - cf) / cf
            else:
                sub_ret = 0.0
        else:
            denom = prev_val + (0.5 * cf)
            if denom <= 1.0:
                denom = prev_val
            sub_ret = (cur_val - prev_val - cf) / denom

        # Guard against pathological single-day distortion
        if not math.isfinite(sub_ret) or sub_ret <= -0.99:
            sub_ret = max(-0.99, sub_ret) if math.isfinite(sub_ret) else 0.0
        twr.append(twr[-1] * (1.0 + sub_ret))

    return twr


def compute_pme_series(
    portfolio_rows: Sequence[Dict[str, Any]],
    benchmark_prices_by_date: Dict[str, float],
) -> Tuple[List[float], Optional[float]]:
    """
    Simulate Public Market Equivalent ("What-If Benchmark SIP" in INR):
    Starts at exact initial corpus V_0 and executes exact same external cashflows CF_t
    into the benchmark at P_{B,t}.
    Returns (pme_values_inr, pme_xirr_pct).
    """
    if not portfolio_rows or not benchmark_prices_by_date:
        return [], None

    p0 = float(benchmark_prices_by_date.get(portfolio_rows[0]["date"]) or 0.0)
    if p0 <= 0:
        return [], None

    v0 = float(portfolio_rows[0]["portfolio_value_inr"] or 0.0)
    units = v0 / p0 if v0 > 0 else 0.0
    pme_values: List[float] = [round(units * p0, 2)]

    cashflows: List[Tuple[date, float]] = []
    if v0 > 0:
        cashflows.append((_parse_iso_date(portfolio_rows[0]["date"]), -v0))

    for idx in range(1, len(portfolio_rows)):
        dt_str = portfolio_rows[idx]["date"]
        pt = float(benchmark_prices_by_date.get(dt_str) or p0)
        cf = float(portfolio_rows[idx].get("net_cashflow_inr") or 0.0)
        if pt > 0 and abs(cf) > 1e-4:
            units = max(0.0, units + (cf / pt))
            cashflows.append((_parse_iso_date(dt_str), -cf))
        pme_values.append(round(units * pt, 2))

    last_dt = _parse_iso_date(portfolio_rows[-1]["date"])
    final_pme_val = pme_values[-1]
    if final_pme_val > 0:
        cashflows.append((last_dt, final_pme_val))

    pme_xirr = calculate_xirr(cashflows) if len(cashflows) >= 2 else None
    return pme_values, pme_xirr


def compute_period_portfolio_xirr(portfolio_rows: Sequence[Dict[str, Any]]) -> Optional[float]:
    """Compute money-weighted XIRR over the selected series window."""
    if len(portfolio_rows) < 2:
        return None

    v0 = float(portfolio_rows[0]["portfolio_value_inr"] or 0.0)
    vn = float(portfolio_rows[-1]["portfolio_value_inr"] or 0.0)
    cfs: List[Tuple[date, float]] = []
    if v0 > 0:
        cfs.append((_parse_iso_date(portfolio_rows[0]["date"]), -v0))

    for row in portfolio_rows[1:]:
        cf = float(row.get("net_cashflow_inr") or 0.0)
        if abs(cf) > 1e-4:
            cfs.append((_parse_iso_date(row["date"]), -cf))

    if vn > 0:
        cfs.append((_parse_iso_date(portfolio_rows[-1]["date"]), vn))

    return calculate_xirr(cfs) if len(cfs) >= 2 else None


def compute_drawdown_series(index_values: Sequence[float]) -> Tuple[List[float], Dict[str, Any]]:
    """Compute underwater drawdown % curve and peak/trough summary."""
    if not index_values:
        return [], {"max_drawdown_pct": 0.0, "peak_idx": 0, "trough_idx": 0}

    peak = float(index_values[0])
    peak_idx = 0
    best_peak_idx = 0
    best_trough_idx = 0
    max_dd = 0.0
    drawdowns: List[float] = []

    for idx, raw_val in enumerate(index_values):
        val = float(raw_val)
        if val >= peak:
            peak = val
            peak_idx = idx
        dd = ((val / peak) - 1.0) * 100.0 if peak > 0 else 0.0
        drawdowns.append(round(dd, 2))
        if dd < max_dd:
            max_dd = dd
            best_peak_idx = peak_idx
            best_trough_idx = idx

    return drawdowns, {
        "max_drawdown_pct": round(max_dd, 2),
        "peak_idx": best_peak_idx,
        "trough_idx": best_trough_idx,
    }


def compute_risk_metrics(
    dates: Sequence[str],
    portfolio_twr: Sequence[float],
    benchmark_twr: Optional[Sequence[float]] = None,
    risk_free_rate_pct: float = DEFAULT_RISK_FREE_RATE_PCT,
) -> Dict[str, Any]:
    """Compute annualized return, volatility, Sharpe ratio, max drawdown, and beta."""
    dd_series, dd_info = compute_drawdown_series(portfolio_twr)
    if len(dates) < 2 or len(portfolio_twr) < 2:
        return {
            "drawdown_series": dd_series,
            "max_drawdown_pct": dd_info["max_drawdown_pct"],
            "volatility_ann_pct": 0.0,
            "sharpe_ratio": None,
            "beta": None,
            "cagr_pct": 0.0,
        }

    d0 = _parse_iso_date(dates[0])
    dn = _parse_iso_date(dates[-1])
    total_days = max(1, (dn - d0).days)
    years = total_days / 365.25
    total_ret_factor = (portfolio_twr[-1] / portfolio_twr[0]) if portfolio_twr[0] > 0 else 1.0
    if years >= (7.0 / 365.25) and total_ret_factor > 0:
        cagr_pct = ((total_ret_factor ** (1.0 / years)) - 1.0) * 100.0
    else:
        cagr_pct = (total_ret_factor - 1.0) * 100.0

    # Filter to weekday observations to avoid weekend zero-return bias
    p_rets: List[float] = []
    b_rets: List[float] = []
    prev_p = float(portfolio_twr[0])
    prev_b = float(benchmark_twr[0]) if benchmark_twr else None

    for idx in range(1, len(dates)):
        dt = _parse_iso_date(dates[idx])
        if dt.weekday() >= 5:
            continue
        cur_p = float(portfolio_twr[idx])
        if prev_p > 0:
            p_rets.append((cur_p / prev_p) - 1.0)
        prev_p = cur_p

        if benchmark_twr and prev_b is not None and prev_b > 0:
            cur_b = float(benchmark_twr[idx])
            b_rets.append((cur_b / prev_b) - 1.0)
            prev_b = cur_b

    vol_ann_pct = 0.0
    sharpe = None
    beta = None

    if len(p_rets) >= 5:
        mean_p = sum(p_rets) / len(p_rets)
        var_p = sum((r - mean_p) ** 2 for r in p_rets) / (len(p_rets) - 1)
        obs_per_year = min(252.0, len(p_rets) / max(years, 1.0 / 52.0))
        vol_ann_pct = math.sqrt(max(0.0, var_p)) * math.sqrt(obs_per_year) * 100.0
        if vol_ann_pct > 0.01:
            sharpe = round((cagr_pct - risk_free_rate_pct) / vol_ann_pct, 2)

    if len(b_rets) >= 10 and len(b_rets) == len(p_rets):
        mean_p = sum(p_rets) / len(p_rets)
        mean_b = sum(b_rets) / len(b_rets)
        var_b = sum((rb - mean_b) ** 2 for rb in b_rets)
        if var_b > 1e-12:
            cov_pb = sum((rp - mean_p) * (rb - mean_b) for rp, rb in zip(p_rets, b_rets))
            beta = round(cov_pb / var_b, 2)

    return {
        "drawdown_series": dd_series,
        "max_drawdown_pct": dd_info["max_drawdown_pct"],
        "peak_date": dates[dd_info["peak_idx"]],
        "trough_date": dates[dd_info["trough_idx"]],
        "volatility_ann_pct": round(vol_ann_pct, 2),
        "sharpe_ratio": sharpe,
        "beta": beta,
        "cagr_pct": round(cagr_pct, 2),
    }


def compute_blended_twr_series(
    target_dates: Sequence[str],
    component_prices: Dict[str, Dict[str, float]],
    weights: Dict[str, float],
) -> List[float]:
    """
    Build a rebalanced multi-asset Policy Benchmark TWR curve (Base = 100.0)
    by compounding weighted daily sub-period returns across components.
    """
    if not target_dates:
        return []

    active_weights = {
        k.upper(): float(v)
        for k, v in (weights or {}).items()
        if float(v) > 0 and k.upper() in component_prices and component_prices[k.upper()]
    }
    tot_w = sum(active_weights.values())
    if tot_w <= 0:
        return [100.0] * len(target_dates)

    norm_w = {k: v / tot_w for k, v in active_weights.items()}
    series = [100.0]

    for idx in range(1, len(target_dates)):
        dt_prev = target_dates[idx - 1]
        dt_cur = target_dates[idx]
        day_ret = 0.0
        for bid, w in norm_w.items():
            pmap = component_prices[bid]
            p_prev = pmap.get(dt_prev, 0.0)
            p_cur = pmap.get(dt_cur, p_prev)
            if p_prev > 0 and p_cur > 0:
                day_ret += w * ((p_cur / p_prev) - 1.0)
        series.append(series[-1] * (1.0 + day_ret))

    return series


def compute_fy_monthly_heatmap(
    dates: Sequence[str],
    portfolio_twr: Sequence[float],
    benchmark_twr: Optional[Sequence[float]] = None,
) -> List[Dict[str, Any]]:
    """
    Compute Indian Financial Year (Apr-Mar) x Month compounded return matrix
    for both Portfolio TWR and Primary Benchmark TWR.
    """
    if not dates or not portfolio_twr:
        return []

    # Track last TWR index in each (calendar_year, month)
    month_end_p: Dict[Tuple[int, int], float] = {}
    month_end_b: Dict[Tuple[int, int], float] = {}
    first_p = float(portfolio_twr[0])
    first_b = float(benchmark_twr[0]) if benchmark_twr else None

    for idx, dt_str in enumerate(dates):
        dt = _parse_iso_date(dt_str)
        ym = (dt.year, dt.month)
        month_end_p[ym] = float(portfolio_twr[idx])
        if benchmark_twr:
            month_end_b[ym] = float(benchmark_twr[idx])

    ordered_yms = sorted(month_end_p.keys())
    month_rets_p: Dict[Tuple[int, int], float] = {}
    month_rets_b: Dict[Tuple[int, int], float] = {}

    prev_p = first_p
    prev_b = first_b
    for ym in ordered_yms:
        cur_p = month_end_p[ym]
        month_rets_p[ym] = round(((cur_p / prev_p) - 1.0) * 100.0, 2) if prev_p > 0 else 0.0
        prev_p = cur_p

        if benchmark_twr and ym in month_end_b and prev_b and prev_b > 0:
            cur_b = month_end_b[ym]
            month_rets_b[ym] = round(((cur_b / prev_b) - 1.0) * 100.0, 2)
            prev_b = cur_b

    # Group into Indian FYs: Apr..Dec of year Y + Jan..Mar of year Y+1 => FY (Y)-(Y+1)
    fy_map: Dict[int, Dict[str, Any]] = {}
    fy_months = [
        (4, "Apr"), (5, "May"), (6, "Jun"), (7, "Jul"), (8, "Aug"), (9, "Sep"),
        (10, "Oct"), (11, "Nov"), (12, "Dec"), (1, "Jan"), (2, "Feb"), (3, "Mar"),
    ]

    for (yr, mo) in ordered_yms:
        fy_start_yr = yr if mo >= 4 else yr - 1
        if fy_start_yr not in fy_map:
            fy_map[fy_start_yr] = {
                "fy_label": f"FY {str(fy_start_yr)[-2:]}-{str(fy_start_yr + 1)[-2:]}",
                "fy_start_year": fy_start_yr,
                "months": {},
            }

    results: List[Dict[str, Any]] = []
    for fy_yr in sorted(fy_map.keys()):
        row = fy_map[fy_yr]
        p_factor = 1.0
        b_factor = 1.0
        has_p = False
        has_b = False

        for mo, label in fy_months:
            cal_yr = fy_yr if mo >= 4 else fy_yr + 1
            ym = (cal_yr, mo)
            if ym in month_rets_p:
                p_r = month_rets_p[ym]
                b_r = month_rets_b.get(ym)
                p_factor *= (1.0 + p_r / 100.0)
                has_p = True
                if b_r is not None:
                    b_factor *= (1.0 + b_r / 100.0)
                    has_b = True
                row["months"][label] = {
                    "portfolio_pct": p_r,
                    "benchmark_pct": b_r,
                    "alpha_pct": round(p_r - b_r, 2) if b_r is not None else None,
                }
            else:
                row["months"][label] = None

        fy_p = round((p_factor - 1.0) * 100.0, 2) if has_p else None
        fy_b = round((b_factor - 1.0) * 100.0, 2) if has_b else None
        row["fy_portfolio_pct"] = fy_p
        row["fy_benchmark_pct"] = fy_b
        row["fy_alpha_pct"] = round(fy_p - fy_b, 2) if (fy_p is not None and fy_b is not None) else None
        results.append(row)

    return results


def downsample_series(
    rows: List[Dict[str, Any]],
    granularity: str = "auto",
) -> List[Dict[str, Any]]:
    """
    Downsample long daily curves to weekly/monthly chart points while summing external
    net cashflows inside each bucket and preserving the first and last dates cleanly.
    """
    if not rows:
        return []
    g = (granularity or "auto").lower().strip()
    if g == "daily" or (g == "auto" and len(rows) <= 370):
        return rows
    if g == "auto":
        g = "weekly" if len(rows) <= 1850 else "monthly"

    out: List[Dict[str, Any]] = []
    acc_cf = 0.0
    acc_day_pnl = 0.0
    prev_bucket: Optional[Tuple[int, int]] = None

    for idx, r in enumerate(rows):
        dt = _parse_iso_date(r["date"])
        if g == "weekly":
            iso = dt.isocalendar()
            bucket = (iso[0], iso[1])
        else:  # monthly
            bucket = (dt.year, dt.month)

        acc_cf += float(r.get("net_cashflow_inr") or 0.0)
        acc_day_pnl += float(r.get("day_pnl_inr") or 0.0)

        is_last = idx == len(rows) - 1
        next_bucket = None
        if not is_last:
            ndt = _parse_iso_date(rows[idx + 1]["date"])
            if g == "weekly":
                niso = ndt.isocalendar()
                next_bucket = (niso[0], niso[1])
            else:
                next_bucket = (ndt.year, ndt.month)

        if idx == 0 or is_last or bucket != next_bucket:
            cloned = dict(r)
            cloned["net_cashflow_inr"] = round(acc_cf, 2)
            cloned["day_pnl_inr"] = round(acc_day_pnl, 2)
            out.append(cloned)
            acc_cf = 0.0
            acc_day_pnl = 0.0

        prev_bucket = bucket

    return out


class BenchmarkEngine:
    """
    Coordinates benchmark candle caching (SQLite/PostgreSQL) and computes institutional
    performance analytics (TWR Base-100, PME What-If SIP, Blended Benchmarks, Drawdown & Risk).
    """

    def __init__(
        self,
        store: Optional[HistoryStore] = None,
        candle_fetcher: Optional[Callable[[str, date, date, float], List[Dict[str, Any]]]] = None,
    ):
        self.store = store or get_history_store()
        self.candle_fetcher = candle_fetcher or fetch_yahoo_daily_candles
        self._last_refresh_ts: Dict[str, float] = {}

    def _resolve_fetch_ids(self, benchmark_ids: Sequence[str], blend_weights: Optional[Dict[str, float]] = None) -> List[str]:
        needed: List[str] = []
        seen = set()

        def _add(bid: str) -> None:
            b = bid.upper().strip()
            if b == "BLENDED":
                for comp in (blend_weights or DEFAULT_BLEND_WEIGHTS).keys():
                    _add(comp)
                return
            meta = BENCHMARK_CATALOG.get(b)
            if not meta or meta.get("kind") == "SYNTHETIC":
                return
            base_id = meta.get("base_id", b)
            if base_id not in seen:
                seen.add(base_id)
                needed.append(base_id)

        for bid in benchmark_ids:
            _add(bid)
        return needed

    def ensure_benchmarks_cached(
        self,
        benchmark_ids: Sequence[str],
        start_date: date,
        end_date: Optional[date] = None,
        blend_weights: Optional[Dict[str, float]] = None,
        force_refresh: bool = False,
        staleness_hours: float = 12.0,
    ) -> None:
        """Incrementally fetch missing date spans for requested benchmarks & FX pairs."""
        end_dt = end_date or ist_today()
        base_ids = self._resolve_fetch_ids(benchmark_ids, blend_weights=blend_weights)
        if not base_ids:
            return

        # Determine required FX currencies
        fx_needed = set()
        for bid in base_ids:
            meta = BENCHMARK_CATALOG[bid]
            curr = meta.get("source_currency") or meta["currency"]
            if curr == "USD":
                fx_needed.add("USDINR")
            elif curr == "EUR":
                fx_needed.add("EURINR")
            elif curr == "GBP":
                fx_needed.add("GBPINR")

        existing = self.store.query_benchmark_prices(base_ids + sorted(fx_needed))
        now = time.time()

        # 1. Fetch FX pairs first so INR conversion uses latest spot rates
        fx_maps: Dict[str, Dict[str, float]] = {}
        for fx_id in sorted(fx_needed):
            spec = FX_SERIES_SPECS[fx_id]
            self._sync_single_symbol_series(
                series_id=fx_id,
                symbol=spec["symbol"],
                fallback_symbol=spec.get("fallback_symbol"),
                currency="INR",
                tz_offset_hours=spec.get("tz_offset_hours", 0.0),
                existing_rows=existing.get(fx_id, []),
                start_date=start_date,
                end_date=end_dt,
                force_refresh=force_refresh,
                staleness_hours=staleness_hours,
                now_ts=now,
            )
            refreshed_fx = self.store.query_benchmark_prices([fx_id]).get(fx_id, [])
            fx_maps[fx_id] = {r["price_date"]: float(r["close_native"]) for r in refreshed_fx}

        # 2. Fetch requested benchmarks and attach fx_to_inr
        for bid in base_ids:
            meta = BENCHMARK_CATALOG[bid]
            curr = meta.get("source_currency") or meta["currency"]
            fx_id = f"{curr}INR" if curr != "INR" else None
            fx_lookup = fx_maps.get(fx_id, {}) if fx_id else {}
            self._sync_single_symbol_series(
                series_id=bid,
                symbol=meta["symbol"],
                fallback_symbol=meta.get("fallback_symbol"),
                currency=curr,
                tz_offset_hours=meta.get("tz_offset_hours", 5.5),
                existing_rows=existing.get(bid, []),
                start_date=start_date,
                end_date=end_dt,
                force_refresh=force_refresh,
                staleness_hours=staleness_hours,
                now_ts=now,
                fx_lookup=fx_lookup,
            )

    def _sync_single_symbol_series(
        self,
        series_id: str,
        symbol: str,
        fallback_symbol: Optional[str],
        currency: str,
        tz_offset_hours: float,
        existing_rows: List[Dict[str, Any]],
        start_date: date,
        end_date: date,
        force_refresh: bool,
        staleness_hours: float,
        now_ts: float,
        fx_lookup: Optional[Dict[str, float]] = None,
    ) -> None:
        fetch_start = start_date
        if not force_refresh and existing_rows:
            earliest_cached = _parse_iso_date(existing_rows[0]["price_date"])
            latest_cached = _parse_iso_date(existing_rows[-1]["price_date"])
            last_checked = self._last_refresh_ts.get(series_id, 0.0)
            covers_start = earliest_cached <= (start_date + timedelta(days=7))
            covers_end = (end_date - latest_cached).days <= 2 or ((now_ts - last_checked) < staleness_hours * 3600)
            if covers_start and covers_end:
                return
            if covers_start:
                # Incremental tail fetch with 5-day overlap for late close/split updates
                fetch_start = max(start_date, latest_cached - timedelta(days=5))

        candles: List[Dict[str, Any]] = []
        meta = BENCHMARK_CATALOG.get(series_id) or {}
        if meta.get("kind") == "COMPOSITE" and meta.get("constituents"):
            # If caller provided a custom mock fetcher that handles the symbol directly, honor it first
            if self.candle_fetcher is not fetch_yahoo_daily_candles:
                try:
                    candles = self.candle_fetcher(symbol, fetch_start, end_date, tz_offset_hours)
                except Exception:
                    candles = []
            if not candles:
                # For composite indices, expand window to cover existing earliest date or chain cleanly on overlap
                candles = fetch_composite_daily_candles(
                    meta["constituents"],
                    fetch_start,
                    end_date,
                    tz_offset_hours,
                    fetcher=self.candle_fetcher,
                )
            if candles and existing_rows and fetch_start > _parse_iso_date(existing_rows[0]["price_date"]):
                ex_map = {r["price_date"]: float(r["adj_close_native"]) for r in existing_rows if float(r.get("adj_close_native") or 0) > 0}
                for c in candles:
                    dt_c = c["price_date"]
                    if dt_c in ex_map and float(c["adj_close"]) > 0:
                        scale = ex_map[dt_c] / float(c["adj_close"])
                        if abs(scale - 1.0) > 1e-6:
                            candles = [
                                {
                                    "price_date": r["price_date"],
                                    "close": round(float(r["close"]) * scale, 6),
                                    "adj_close": round(float(r["adj_close"]) * scale, 6),
                                }
                                for r in candles
                            ]
                        break
        else:
            for sym_try in [s for s in (symbol, fallback_symbol) if s]:
                try:
                    candles = self.candle_fetcher(sym_try, fetch_start, end_date, tz_offset_hours)
                    if candles:
                        break
                except Exception as exc:
                    logger.debug(f"[BenchmarkEngine] Fetch error for {sym_try}: {exc}")

        self._last_refresh_ts[series_id] = now_ts
        if not candles:
            return

        sorted_fx_dates = sorted(fx_lookup.keys()) if fx_lookup else []
        last_fx = 1.0
        if sorted_fx_dates and fx_lookup:
            last_fx = fx_lookup[sorted_fx_dates[0]]
        fx_ptr = 0

        to_upsert: List[Dict[str, Any]] = []
        for c in candles:
            dt_str = c["price_date"]
            fx_rate = 1.0
            if currency != "INR" and fx_lookup:
                while fx_ptr < len(sorted_fx_dates) and sorted_fx_dates[fx_ptr] <= dt_str:
                    last_fx = fx_lookup[sorted_fx_dates[fx_ptr]]
                    fx_ptr += 1
                fx_rate = last_fx if last_fx > 0 else 1.0

            close_nat = float(c["close"])
            adj_nat = float(c["adj_close"])
            to_upsert.append({
                "benchmark_id": series_id,
                "price_date": dt_str,
                "close_native": close_nat,
                "adj_close_native": adj_nat,
                "currency": currency,
                "fx_to_inr": round(fx_rate, 6),
                "close_inr": round(close_nat * fx_rate, 6),
                "adj_close_inr": round(adj_nat * fx_rate, 6),
            })

        self.store.upsert_benchmark_prices(to_upsert)

    def compute_performance_analytics(
        self,
        range_key: str = "1Y",
        owners: Optional[Sequence[str]] = None,
        scope: str = "ALL",
        benchmarks: Sequence[str] = ("NIFTY50", "SP500_INR", "GOLD"),
        blend_weights: Optional[Dict[str, float]] = None,
        granularity: str = "auto",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        include_breakdown: bool = True,
        force_refresh_benchmarks: bool = False,
    ) -> Dict[str, Any]:
        """
        Compute complete historical Net Worth, TWR, PME, Drawdown, Risk, and
        Monthly/FY Returns analytics for the requested filter slice.
        """
        full_series = self.store.query_daily_series(
            owners=owners,
            scope=scope,
            include_breakdown=include_breakdown,
        )
        coverage = self.store.get_coverage_stats()

        if not full_series:
            return {
                "has_data": False,
                "range": range_key,
                "scope": scope,
                "kpis": {},
                "series": [],
                "benchmarks_meta": [],
                "monthly_returns": [],
                "coverage": coverage,
            }

        all_dates = [r["date"] for r in full_series]
        win_start, win_end = resolve_date_range(
            range_key=range_key,
            available_dates=all_dates,
            custom_start=start_date,
            custom_end=end_date,
        )
        window_rows = [r for r in full_series if win_start <= r["date"] <= win_end]
        if not window_rows:
            window_rows = full_series

        win_dates = [r["date"] for r in window_rows]
        norm_benchmarks = [b.upper().strip() for b in benchmarks if b and b.strip()]
        if not norm_benchmarks:
            norm_benchmarks = ["NIFTY50"]
        primary_bm = norm_benchmarks[0]
        active_blend = blend_weights or DEFAULT_BLEND_WEIGHTS

        # Ensure benchmark cache is warm for the selected window
        self.ensure_benchmarks_cached(
            norm_benchmarks,
            start_date=_parse_iso_date(win_dates[0]) - timedelta(days=7),
            end_date=_parse_iso_date(win_dates[-1]),
            blend_weights=active_blend,
            force_refresh=force_refresh_benchmarks,
        )

        # Load required base price series from store
        base_fetch_ids = self._resolve_fetch_ids(norm_benchmarks, blend_weights=active_blend)
        cached_bm = self.store.query_benchmark_prices(
            base_fetch_ids,
            start_date=_parse_iso_date(win_dates[0]) - timedelta(days=10),
            end_date=win_dates[-1],
        )

        # Portfolio TWR + Period XIRR
        port_twr = compute_twr_series(window_rows)
        port_xirr = compute_period_portfolio_xirr(window_rows)

        # Resolve per-benchmark price maps on win_dates
        bm_price_maps: Dict[str, Dict[str, float]] = {}
        for bid in norm_benchmarks:
            meta = BENCHMARK_CATALOG.get(bid)
            if not meta:
                continue
            if meta["kind"] == "SYNTHETIC":
                bm_price_maps[bid] = _build_synthetic_debt_series(
                    win_dates, annual_rate_pct=float(meta.get("annual_rate_pct", 7.5))
                )
            elif meta["kind"] == "BLENDED":
                comp_maps: Dict[str, Dict[str, float]] = {}
                for comp_id in active_blend.keys():
                    cid = comp_id.upper()
                    c_meta = BENCHMARK_CATALOG.get(cid)
                    if not c_meta:
                        continue
                    if c_meta["kind"] == "SYNTHETIC":
                        comp_maps[cid] = _build_synthetic_debt_series(
                            win_dates, annual_rate_pct=float(c_meta.get("annual_rate_pct", 7.5))
                        )
                    else:
                        base_id = c_meta.get("base_id", cid)
                        field = "adj_close_native" if c_meta["currency"] != "INR" and not cid.endswith("_INR") else "adj_close_inr"
                        comp_maps[cid] = _build_price_lookup_on_dates(win_dates, cached_bm.get(base_id, []), price_field=field)
                blend_twr = compute_blended_twr_series(win_dates, comp_maps, active_blend)
                bm_price_maps[bid] = {dt: val for dt, val in zip(win_dates, blend_twr)}
            else:
                base_id = meta.get("base_id", bid)
                # Native USD benchmark vs INR-adjusted benchmark
                use_native = meta["currency"] != "INR" and not bid.endswith("_INR")
                field = "adj_close_native" if use_native else "adj_close_inr"
                pmap = _build_price_lookup_on_dates(win_dates, cached_bm.get(base_id, []), price_field=field)
                if pmap:
                    bm_price_maps[bid] = pmap

        # Compute TWR, PME, and Drawdown for every active benchmark
        bm_analytics: Dict[str, Dict[str, Any]] = {}
        benchmarks_meta: List[Dict[str, Any]] = []
        for bid in norm_benchmarks:
            pmap = bm_price_maps.get(bid)
            if not pmap:
                continue
            p0 = float(pmap.get(win_dates[0]) or 0.0)
            if p0 <= 0:
                continue
            twr_list = [100.0 * (float(pmap[dt]) / p0) for dt in win_dates]
            pme_vals, pme_xirr = compute_pme_series(window_rows, pmap)
            dd_list, dd_info = compute_drawdown_series(twr_list)
            total_bm_ret = round(((twr_list[-1] / 100.0) - 1.0) * 100.0, 2)
            bm_analytics[bid] = {
                "twr": twr_list,
                "pme": pme_vals,
                "pme_xirr": pme_xirr,
                "drawdown": dd_list,
                "max_drawdown_pct": dd_info["max_drawdown_pct"],
                "total_return_pct": total_bm_ret,
            }
            meta = BENCHMARK_CATALOG[bid]
            benchmarks_meta.append({
                "id": bid,
                "name": meta["name"],
                "short_name": meta["short_name"],
                "color": meta["color"],
                "currency": meta["currency"],
                "total_return_pct": total_bm_ret,
                "max_drawdown_pct": dd_info["max_drawdown_pct"],
                "pme_xirr_pct": pme_xirr,
                "pme_end_value_inr": pme_vals[-1] if pme_vals else None,
            })

        primary_bm_data = bm_analytics.get(primary_bm)
        risk = compute_risk_metrics(
            win_dates,
            port_twr,
            benchmark_twr=primary_bm_data["twr"] if primary_bm_data else None,
        )

        # Attach analytics fields onto daily rows before optional granularity downsampling
        enriched_rows: List[Dict[str, Any]] = []
        for idx, r in enumerate(window_rows):
            row_copy = dict(r)
            row_copy["twr_index"] = round(port_twr[idx], 2)
            row_copy["drawdown_pct"] = risk["drawdown_series"][idx]
            bm_point: Dict[str, Dict[str, Any]] = {}
            for bid, bdata in bm_analytics.items():
                bm_point[bid] = {
                    "twr_index": round(bdata["twr"][idx], 2),
                    "pme_value_inr": bdata["pme"][idx] if idx < len(bdata["pme"]) else None,
                    "drawdown_pct": bdata["drawdown"][idx],
                }
            row_copy["benchmarks"] = bm_point
            enriched_rows.append(row_copy)

        chart_series = downsample_series(enriched_rows, granularity=granularity)

        # Monthly / FY Heatmap on full-resolution daily window
        monthly_returns = compute_fy_monthly_heatmap(
            win_dates,
            port_twr,
            benchmark_twr=primary_bm_data["twr"] if primary_bm_data else None,
        )

        # Period & All-Time-High KPIs
        start_val = float(window_rows[0]["portfolio_value_inr"] or 0.0)
        end_val = float(window_rows[-1]["portfolio_value_inr"] or 0.0)
        start_inv = float(window_rows[0]["invested_inr"] or 0.0)
        end_inv = float(window_rows[-1]["invested_inr"] or 0.0)
        net_inflows = sum(float(r.get("net_cashflow_inr") or 0.0) for r in window_rows[1:])
        period_gain = end_val - start_val - net_inflows
        port_twr_pct = round(((port_twr[-1] / 100.0) - 1.0) * 100.0, 2)

        ath_row = max(full_series, key=lambda r: float(r["portfolio_value_inr"] or 0.0))
        ath_val = float(ath_row["portfolio_value_inr"] or 0.0)
        pct_from_ath = round(((end_val / ath_val) - 1.0) * 100.0, 2) if ath_val > 0 else 0.0

        prim_twr_pct = primary_bm_data["total_return_pct"] if primary_bm_data else None
        prim_pme_end = primary_bm_data["pme"][-1] if (primary_bm_data and primary_bm_data["pme"]) else None
        pme_rupee_alpha = round(end_val - prim_pme_end, 2) if prim_pme_end is not None else None

        kpis = {
            "start_date": win_dates[0],
            "end_date": win_dates[-1],
            "start_value_inr": round(start_val, 2),
            "end_value_inr": round(end_val, 2),
            "start_invested_inr": round(start_inv, 2),
            "end_invested_inr": round(end_inv, 2),
            "wealth_gain_inr": round(end_val - end_inv, 2),
            "period_net_inflows_inr": round(net_inflows, 2),
            "period_market_gain_inr": round(period_gain, 2),
            "period_twr_pct": port_twr_pct,
            "cagr_pct": risk["cagr_pct"],
            "primary_benchmark": primary_bm,
            "benchmark_twr_pct": prim_twr_pct,
            "alpha_pct": round(port_twr_pct - prim_twr_pct, 2) if prim_twr_pct is not None else None,
            "period_xirr_pct": port_xirr,
            "pme_benchmark_xirr_pct": primary_bm_data["pme_xirr"] if primary_bm_data else None,
            "pme_end_value_inr": prim_pme_end,
            "pme_rupee_alpha_inr": pme_rupee_alpha,
            "max_drawdown_pct": risk["max_drawdown_pct"],
            "benchmark_max_drawdown_pct": primary_bm_data["max_drawdown_pct"] if primary_bm_data else None,
            "volatility_ann_pct": risk["volatility_ann_pct"],
            "sharpe_ratio": risk["sharpe_ratio"],
            "beta_vs_benchmark": risk["beta"],
            "ath_net_worth_inr": round(ath_val, 2),
            "ath_date": ath_row["date"],
            "pct_below_ath": pct_from_ath,
        }

        return {
            "has_data": True,
            "range": range_key,
            "scope": scope,
            "granularity": granularity,
            "blend_weights": active_blend,
            "kpis": kpis,
            "series": chart_series,
            "benchmarks_meta": benchmarks_meta,
            "monthly_returns": monthly_returns,
            "coverage": coverage,
        }


ALL_FAMILY_OWNERS: List[str] = ["Primary"]
_backfill_lock = threading.Lock()


def resolve_allowed_owners(
    requested_owner: Optional[str],
    user_allowed_owners: Optional[Sequence[str]],
    tenant_owners: Optional[Sequence[str]] = None,
) -> Tuple[Optional[List[str]], List[str]]:
    """
    Resolve effective RBAC owner filter and dropdown options for /api/history/performance.
    Raises PermissionError if a member-restricted user requests another member's data.
    """
    req = (requested_owner or "ALL").strip()
    available_pool = list(tenant_owners) if tenant_owners else list(ALL_FAMILY_OWNERS)
    if not user_allowed_owners or "*" in user_allowed_owners:
        options = ["ALL"] + available_pool
        if req.upper() == "ALL":
            return None, options
        matched = next((o for o in available_pool if o.lower() == req.lower()), req)
        return [matched], options

    allowed = [str(o).strip() for o in user_allowed_owners if str(o).strip()]
    allowed_lower = {o.lower(): o for o in allowed}
    options = (["ALL"] + allowed) if len(allowed) > 1 else list(allowed)

    if req.upper() == "ALL":
        return allowed, options
    if req.lower() in allowed_lower:
        return [allowed_lower[req.lower()]], options
    raise PermissionError(f"Access denied for family member '{requested_owner}'")


def parse_blend_weights(raw_blend: Optional[str]) -> Dict[str, float]:
    """
    Parse custom Policy Benchmark weights from JSON ('{"NIFTY50":50,"DEBT_75":50}')
    or compact pairs ('NIFTY50:50,SP500_INR:15,DEBT_75:25,GOLD:10').
    """
    if not raw_blend or not raw_blend.strip():
        return dict(DEFAULT_BLEND_WEIGHTS)

    txt = raw_blend.strip()
    parsed: Dict[str, float] = {}
    if txt.startswith("{"):
        try:
            obj = json.loads(txt)
        except Exception as exc:
            raise ValueError(f"Invalid blend JSON: {exc}") from exc
        if not isinstance(obj, dict):
            raise ValueError("Blend JSON must be an object mapping benchmark_id -> weight.")
        for k, v in obj.items():
            bid = str(k).upper().strip()
            if bid not in BENCHMARK_CATALOG or bid == "BLENDED":
                raise ValueError(f"Unsupported blend benchmark component: {bid}")
            w = float(v)
            if w > 0:
                parsed[bid] = w
    else:
        for part in txt.split(","):
            if ":" not in part:
                continue
            k, v = part.split(":", 1)
            bid = k.upper().strip()
            if bid not in BENCHMARK_CATALOG or bid == "BLENDED":
                raise ValueError(f"Unsupported blend benchmark component: {bid}")
            w = float(v.strip())
            if w > 0:
                parsed[bid] = w

    if not parsed:
        raise ValueError("Blend weights must contain at least one positive component.")
    return parsed


def get_benchmark_catalog_list() -> List[Dict[str, Any]]:
    """Return UI-ready ordered catalog of selectable benchmarks."""
    return [
        {
            "id": meta["id"],
            "name": meta["name"],
            "short_name": meta["short_name"],
            "currency": meta["currency"],
            "kind": meta["kind"],
            "color": meta["color"],
            "description": meta["description"],
        }
        for meta in BENCHMARK_CATALOG.values()
    ]


def get_performance_report(
    range_key: str = "1Y",
    requested_owner: Optional[str] = "ALL",
    user_allowed_owners: Optional[Sequence[str]] = None,
    scope: str = "ALL",
    benchmarks: Sequence[str] = ("NIFTY50", "SP500_INR", "GOLD", "BLENDED"),
    blend_str: Optional[str] = None,
    granularity: str = "auto",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    force_refresh_benchmarks: bool = False,
    auto_backfill: bool = True,
    store: Optional[HistoryStore] = None,
    engine: Optional[BenchmarkEngine] = None,
    backfill_runner: Optional[Callable[[], Dict[str, Any]]] = None,
    tenant_owners: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """
    High-level RBAC-enforced orchestration helper serving GET /api/history/performance.
    Triggers a lazy initial backfill once if history store has < 2 days.
    """
    target_store = store or get_history_store()
    resolved_owners = list(tenant_owners) if tenant_owners else None
    if resolved_owners is None and getattr(target_store, "tenant_id", None):
        try:
            from modules.tenant_context import get_tenant_members
            m_rows = get_tenant_members(target_store.tenant_id)
            if m_rows:
                resolved_owners = [m["display_name"] for m in m_rows if m.get("display_name")]
        except Exception:
            pass
    effective_owners, available_owners = resolve_allowed_owners(
        requested_owner,
        user_allowed_owners,
        tenant_owners=resolved_owners,
    )
    blend_weights = parse_blend_weights(blend_str)

    if auto_backfill:
        cov = target_store.get_coverage_stats()
        if int(cov.get("reconstructed_days") or 0) == 0 and int(cov.get("live_days") or 0) < 2:
            with _backfill_lock:
                cov2 = target_store.get_coverage_stats()
                if int(cov2.get("reconstructed_days") or 0) == 0 and int(cov2.get("live_days") or 0) < 2:
                    if backfill_runner is not None:
                        backfill_runner()
                    else:
                        from modules.history_reconstructor import run_full_backfill
                        run_full_backfill(store=target_store)

    bm_engine = engine or BenchmarkEngine(store=target_store)
    report = bm_engine.compute_performance_analytics(
        range_key=range_key,
        owners=effective_owners,
        scope=scope,
        benchmarks=benchmarks,
        blend_weights=blend_weights,
        granularity=granularity,
        start_date=start_date,
        end_date=end_date,
        include_breakdown=True,
        force_refresh_benchmarks=force_refresh_benchmarks,
    )
    report["available_owners"] = available_owners
    report["effective_owners"] = effective_owners if effective_owners is not None else ["ALL"]
    report["benchmark_catalog"] = get_benchmark_catalog_list()
    return report
