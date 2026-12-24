from __future__ import annotations

import csv
import glob
import json
import math
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from loguru import logger
except ImportError:
    import logging

    logger = logging.getLogger(__name__)
    logger.success = logger.info  # type: ignore[attr-defined]

from modules.benchmark_engine import FX_SERIES_SPECS, sanitize_transient_price_glitches
from modules.categorizer import map_to_strict_category
from modules.config import BASE_DIR
from modules.history_store import HistoryStore, get_history_store, ist_today
from modules.models import AssetClass, BrokerSource, CanonicalHolding
from modules.xirr import SYMBOL_ALIASES, clean_amount_str, parse_sgb_date

# Default start date for daily equity/tradebook backfill
DEFAULT_PART_A_START = date(2018, 9, 14)

# Paasa UCITS Yahoo Finance ticker mapping (matches modules/connectors/paasa.py)
PAASA_YAHOO_TICKERS: Dict[str, str] = {
    "LGQM": "LGQM.DE",
    "XMKA": "XMKA.DE",
    "IART": "IART.L",
    "LGAG": "LGAG.L",
    "XMLA": "XMLA.L",
    "XUSE": "XUSE.L",
    "CNYA": "CNYA.L",
    "DPYA": "DPYA.L",
    "EIMI": "EIMI.L",
    "EMUU": "EMUU.L",
    "HEDK": "HEDK.L",
    "SPYL": "SPYL.L",
    "WSML": "WSML.L",
    "XMTD": "XMTD.L",
    "XSFD": "XSFD.L",
}

# Known corporate renames / canonical equivalences beyond SYMBOL_ALIASES
EXTRA_CANONICAL_MAP: Dict[str, str] = {
    "ICICINIFTY": "NIFTYIETF",
    "ICICINXT50": "NEXT50IETF",
    "RETFMID150": "MID150BEES",
    "NETFMID150": "MID150BEES",
    "N100": "MON100",
    "M100": "MON100",
    "MON200": "MON100",
    "NETFSILVER": "SILVERBEES",
    "ICICISILVE": "SILVERIETF",
    "NETFCONSUM": "CONSUMBEES",
    "NETFIT": "ITBEES",
    "RELCAPAMCNETFIT": "ITBEES",
    "BHINVIT": "INDUSINVIT",
    "INDUS": "INDUSINVIT",
    "INE0NHL23019": "INDUSINVIT",
    "SBI": "SBIN",
    "INFIBEAM": "CCAVENUE",
    "INFIBEAM AVENUES": "CCAVENUE",
    "LEELA PALACES HOTELS": "THELEELA",
    "SCHLOSS BANGALORE": "THELEELA",
    "VEDANTA": "VEDL",
    "PHILIPCARB": "PCBL",
    "NIPPON NIFTY 50 ETF (NIFTYBEES)": "NIFTYBEES",
    "MIRAE ASSET HANG SENG TECH ETF": "MAHKTECH",
    "MIRAE ASSET S&P 500 TOP 50 ETF": "MASPTOP50",
    "SPLG": "SPYM",
    "GOLDBEES": "GOLDBEES",
}

# Explicit Yahoo overrides for symbols with non-standard or BSE-only tickers
YAHOO_TICKER_OVERRIDES: Dict[str, List[str]] = {
    "NSE": ["NSE.BO", "NSE.NS"],
    "BAGMANE": ["BAGMANE.BO", "BAGMANE.NS"],
    "RIIT": ["RIIT.BO", "RIIT.NS"],
    "INDUSINVIT": ["INDUSINVIT.BO", "INDUSINVIT.NS"],
    "CITIUSINVT": ["CITIUSINVT.BO", "CITIUSINVT.NS"],
    "ADROITIND": ["ADROITIND.BO", "ADROITIND.NS"],
    "HORIZONIND": ["HORIZONIND.BO", "HORIZONIND.NS"],
    "CCAVENUE": ["INFIBEAM.NS", "CCAVENUE.NS", "INFIBEAM.BO"],
    "GOLDBEES": ["GOLDBEES.NS"],
}

PART_A_SOURCES = frozenset({"ZERODHA", "DHAN", "INDMONEY", "PAASA"})


def canonicalize_symbol(raw_sym: str) -> str:
    """Normalize ticker symbol across historical tradebooks and current broker holdings."""
    s = (raw_sym or "").strip().upper()
    s = s.replace(".NS", "").replace(".BO", "").replace("-RR", "").replace("-IV", "").replace("-GB", "")
    if s in EXTRA_CANONICAL_MAP:
        return EXTRA_CANONICAL_MAP[s]
    aliases = SYMBOL_ALIASES.get(s)
    if aliases:
        # Prefer any target present in EXTRA_CANONICAL_MAP values or lexicographically canonical
        for a in aliases:
            a_clean = a.replace("-RR", "").replace("-IV", "").replace("-GB", "")
            if a_clean in EXTRA_CANONICAL_MAP:
                return EXTRA_CANONICAL_MAP[a_clean]
    return s


def _parse_date_flex(val: Any) -> Optional[date]:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val or "").strip()
    if not s:
        return None
    if len(s) == 8 and s.isdigit():
        try:
            return datetime.strptime(s, "%Y%m%d").date()
        except Exception:
            pass
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y"):
        try:
            return datetime.strptime(s[:11].strip(), fmt).date()
        except Exception:
            pass
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def fetch_yahoo_prices_and_splits(
    ticker: str,
    start_date: date,
    end_date: date,
    tz_offset_hours: float = 5.5,
    timeout: float = 12.0,
) -> Dict[str, Any]:
    """
    Fetch daily closes (split-adjusted by Yahoo) AND split events from Yahoo Finance v8 chart API.
    Normalizes GBp (pence) prices to GBP automatically.
    """
    period1 = int(datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc).timestamp()) - 86400
    period2 = int(datetime.combine(end_date + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc).timestamp()) + 86400
    encoded = urllib.parse.quote(ticker, safe="")
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}"
        f"?period1={period1}&period2={period2}&interval=1d&events=splits&includeAdjustedClose=true"
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    results = payload.get("chart", {}).get("result") or []
    if not results:
        return {"prices": {}, "splits": {}, "currency": "INR"}

    block = results[0]
    meta = block.get("meta", {})
    raw_curr = str(meta.get("currency") or "INR").strip()
    is_pence = raw_curr == "GBp"
    norm_curr = "GBP" if is_pence else raw_curr.upper()

    gmt_offset = meta.get("gmtoffset")
    tz = timezone(timedelta(seconds=int(gmt_offset))) if gmt_offset is not None else timezone(timedelta(hours=tz_offset_hours))

    timestamps = block.get("timestamp") or []
    quotes = ((block.get("indicators") or {}).get("quote") or [{}])[0]
    closes = quotes.get("close") or []

    prices: Dict[str, float] = {}
    for idx, ts in enumerate(timestamps):
        if ts is None or idx >= len(closes) or closes[idx] is None:
            continue
        px = float(closes[idx])
        if not math.isfinite(px) or px <= 0:
            continue
        if is_pence or (norm_curr == "GBP" and ticker.endswith(".L") and px > 500):
            px /= 100.0
        dt_local = datetime.fromtimestamp(int(ts), tz=timezone.utc).astimezone(tz).date()
        if start_date <= dt_local <= end_date:
            prices[dt_local.isoformat()] = round(px, 6)

    splits: Dict[str, float] = {}
    raw_splits = (block.get("events") or {}).get("splits") or {}
    for _, ev in raw_splits.items():
        try:
            ts = int(ev.get("date"))
            num = float(ev.get("numerator") or 1.0)
            den = float(ev.get("denominator") or 1.0)
            if num > 0 and den > 0:
                ratio = num / den
                s_dt = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(tz).date().isoformat()
                splits[s_dt] = splits.get(s_dt, 1.0) * ratio
        except Exception:
            pass

    return {"prices": sanitize_transient_price_glitches(prices), "splits": splits, "currency": norm_curr}


class DiskPriceCache:
    """Disk-backed Yahoo price & split cache under data/cache/history/."""

    def __init__(
        self,
        cache_dir: Optional[Path] = None,
        fetcher: Optional[Callable[[str, date, date, float], Dict[str, Any]]] = None,
        ttl_hours: float = 12.0,
    ):
        self.cache_dir = cache_dir or (BASE_DIR / "data" / "cache" / "history")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.fetcher = fetcher or fetch_yahoo_prices_and_splits
        self.ttl_hours = ttl_hours
        self._mem: Dict[str, Dict[str, Any]] = {}

    def _safe_filename(self, ticker: str) -> Path:
        clean = re.sub(r"[^A-Za-z0-9._-]", "_", ticker)
        return self.cache_dir / f"yh_{clean}.json"

    def get_series(
        self,
        candidates: Sequence[str],
        start_date: date,
        end_date: date,
        tz_offset_hours: float = 5.5,
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        """Try candidate Yahoo tickers in order and return {'ticker', 'prices', 'splits', 'currency'}."""
        start_iso = start_date.isoformat()
        end_iso = end_date.isoformat()
        now = time.time()

        for ticker in candidates:
            if not ticker:
                continue
            mem = self._mem.get(ticker)
            if not force_refresh and mem:
                if mem.get("start_date", "9999-99-99") <= start_iso and (now - mem.get("fetched_at", 0.0)) < self.ttl_hours * 3600:
                    return mem

            cpath = self._safe_filename(ticker)
            if not force_refresh and cpath.exists():
                try:
                    cached = json.loads(cpath.read_text(encoding="utf-8"))
                    if (
                        cached.get("prices")
                        and cached.get("start_date", "9999-99-99") <= start_iso
                        and (now - float(cached.get("fetched_at", 0.0))) < self.ttl_hours * 3600
                    ):
                        cached["prices"] = sanitize_transient_price_glitches(cached["prices"])
                        self._mem[ticker] = cached
                        return cached
                except Exception:
                    pass

            try:
                data = self.fetcher(ticker, start_date, end_date, tz_offset_hours)
                if data.get("prices"):
                    entry = {
                        "ticker": ticker,
                        "start_date": start_iso,
                        "end_date": end_iso,
                        "fetched_at": now,
                        "currency": data.get("currency", "INR"),
                        "prices": data["prices"],
                        "splits": data.get("splits", {}),
                    }
                    self._mem[ticker] = entry
                    try:
                        cpath.write_text(json.dumps(entry), encoding="utf-8")
                    except Exception:
                        pass
                    return entry
            except Exception as exc:
                logger.debug(f"[HistoryReconstructor] Yahoo fetch failed for {ticker}: {exc}")

        return {"ticker": candidates[0] if candidates else "", "prices": {}, "splits": {}, "currency": "INR"}


def _build_split_adjusted_qty_series(
    dates: Sequence[str],
    raw_trades: Sequence[Dict[str, Any]],
    splits: Dict[str, float],
) -> Tuple[List[float], List[float], List[float]]:
    """
    Replay raw buy/sell trades across ordered ISO dates, producing:
      - split_adjusted_qty[i] (in today's post-split share units, matching Yahoo split-adjusted closes)
      - invested_cost_inr[i] (weighted-average cost reduction on sells)
      - external_net_cf_inr[i] (+inflow on buy, -outflow on sell)
    Each pre-split trade quantity is scaled forward to today's share basis by multiplying
    by every split ratio strictly after its trade date (unless marked is_post_split=True).
    """
    sorted_splits = sorted((s_dt, float(r)) for s_dt, r in (splits or {}).items() if float(r) > 0)

    def _split_factor_after(dt_str: str) -> float:
        factor = 1.0
        for s_dt, ratio in sorted_splits:
            if s_dt > dt_str:
                factor *= ratio
        return factor

    trades_by_dt: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for t in raw_trades:
        dt_str = t["date"]
        t_copy = dict(t)
        if not t_copy.get("is_post_split"):
            t_copy["adj_qty"] = float(t_copy["qty"]) * _split_factor_after(dt_str)
        else:
            t_copy["adj_qty"] = float(t_copy["qty"])
        trades_by_dt[dt_str].append(t_copy)

    adj_qty_bal = 0.0
    cost_basis = 0.0
    adj_qtys: List[float] = []
    costs: List[float] = []
    cfs: List[float] = []

    for dt_str in dates:
        day_cf = 0.0
        for t in trades_by_dt.get(dt_str, []):
            q = float(t["adj_qty"])
            amt_inr = float(t["amount_inr"])
            if t["side"] == "BUY":
                adj_qty_bal += q
                cost_basis += amt_inr
                day_cf += amt_inr
            else:
                if adj_qty_bal > 1e-8:
                    sell_ratio = min(1.0, q / adj_qty_bal)
                    cost_basis = max(0.0, cost_basis * (1.0 - sell_ratio))
                    adj_qty_bal = max(0.0, adj_qty_bal - q)
                day_cf -= amt_inr

        adj_qtys.append(max(0.0, adj_qty_bal))
        costs.append(round(cost_basis, 2))
        cfs.append(round(day_cf, 2))

    return adj_qtys, costs, cfs


def _resolve_default_owner(
    live_holdings: Sequence[CanonicalHolding] = (),
    tenant_id: Optional[str] = None,
) -> str:
    """Resolve primary/default member display name dynamically from live holdings or DB."""
    for h in live_holdings or ():
        src = (h.source.value if hasattr(h.source, "value") else str(h.source)).upper()
        if src == "ZERODHA" and getattr(h, "owner", None):
            return str(h.owner).strip()
    if tenant_id:
        try:
            from modules.tenant_context import get_tenant_members
            members = get_tenant_members(tenant_id)
            default_m = next((m for m in members if m.get("is_default")), None)
            if default_m and default_m.get("display_name"):
                return str(default_m["display_name"]).strip()
        except Exception:
            pass
    return "Primary"


def _load_offline_live_holdings(data_dir: Path) -> List[CanonicalHolding]:
    """Load cached Dhan & Kite holdings + INDmoney/Paasa as offline fallback for live holdings."""
    holdings: List[CanonicalHolding] = []
    candidate_paths: List[Path] = []
    if data_dir.exists():
        candidate_paths.extend(sorted(data_dir.glob("dhan_holdings_*.json")))
        candidate_paths.append(data_dir / "kite_holdings_cache.json")
    for fpath in candidate_paths:
        if not fpath.exists():
            continue
        try:
            items = json.loads(fpath.read_text(encoding="utf-8"))
            if not isinstance(items, list):
                continue
            for raw in items:
                try:
                    holdings.append(CanonicalHolding(**raw))
                except Exception:
                    pass
        except Exception:
            pass

    # If both Kite cache and a secondary member's Dhan cache hold gifted items,
    # deduplicate stale Kite cache copies already transferred to another member's Dhan demat.
    default_owner = _resolve_default_owner(holdings)
    transferred_dhan_syms = {
        canonicalize_symbol(h.symbol)
        for h in holdings
        if (h.source == BrokerSource.DHAN)
        and (h.owner or "").strip().lower() != default_owner.lower()
    }
    if transferred_dhan_syms:
        holdings = [
            h for h in holdings
            if not (
                h.source == BrokerSource.ZERODHA
                and (h.owner or default_owner).strip().lower() == default_owner.lower()
                and canonicalize_symbol(h.symbol) in transferred_dhan_syms
                and canonicalize_symbol(h.symbol) in {"PGINVIT", "SGBMAY28", "SGBN28VIII", "MAFANG"}
            )
        ]

    try:
        from modules.connectors.paasa import PaasaConnector
        paasa_h = PaasaConnector().fetch_holdings()
        holdings.extend(paasa_h)
    except Exception:
        pass

    try:
        from modules.connectors.indmoney import IndmoneyConnector
        ind_conn = IndmoneyConnector()
        if ind_conn.is_configured():
            holdings.extend(ind_conn.fetch_holdings())
    except Exception:
        pass

    return holdings


def _build_isin_symbol_map(data_dir: Path, live_holdings: Sequence[CanonicalHolding]) -> Dict[str, str]:
    """Build ISIN -> canonical symbol lookup from live holdings and tradebook CSV/TSVs."""
    isin_map: Dict[str, str] = {}
    for h in live_holdings:
        if h.isin and h.symbol:
            isin_map[h.isin.strip().upper()] = canonicalize_symbol(h.symbol)

    tb_dir = data_dir / "tradebooks"
    if tb_dir.exists():
        for csv_p in sorted(tb_dir.glob("20*.csv")):
            try:
                with csv_p.open("r", encoding="utf-8") as f:
                    for r in csv.DictReader(f):
                        isin = (r.get("isin") or "").strip().upper()
                        sym = (r.get("symbol") or "").strip().upper()
                        if isin and sym and isin not in isin_map:
                            isin_map[isin] = canonicalize_symbol(sym)
            except Exception:
                pass
        for tsv_p in sorted(tb_dir.glob("*_trades_master.tsv")):
            if tsv_p.name in ("consolidated_trades_master.tsv", "upstox_trades_master.tsv"):
                continue
            if tsv_p.exists():
                try:
                    with tsv_p.open("r", encoding="utf-8") as f:
                        for r in csv.DictReader(f, delimiter="\t"):
                            isin = (r.get("isin") or "").strip().upper()
                            sym = (r.get("symbol") or "").strip().upper()
                            if isin and sym and isin not in isin_map:
                                isin_map[isin] = canonicalize_symbol(sym)
                except Exception:
                    pass
    return isin_map


def _load_indian_trades_by_owner(
    data_dir: Path,
    isin_map: Dict[str, str],
    default_owner: str = "Primary",
) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    """
    Load deduplicated Indian equity/ETF/REIT/InvIT trades (excluding SGBs)
    grouped by (owner, canonical_symbol).
    """
    tb_dir = data_dir / "tradebooks"
    trades_out: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)

    # --- 1. Primary owner: consolidated_trades_master.tsv is master for covered symbols up to max_cons_date ---
    cons_path = tb_dir / "consolidated_trades_master.tsv"
    cons_max_date: Dict[str, date] = {}
    cons_brokers: Dict[str, str] = {}

    if cons_path.exists():
        with cons_path.open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                raw_sym = (r.get("symbol") or "").strip().upper()
                if raw_sym.startswith("SGB"):
                    continue
                dt = _parse_date_flex(r.get("date"))
                if not dt:
                    continue
                csym = canonicalize_symbol(raw_sym)
                qty = float(r.get("quantity") or 0.0)
                price = float(r.get("price") or 0.0)
                amt = float(r.get("amount") or (qty * price))
                side = "BUY" if "BUY" in str(r.get("type") or "BUY").upper() else "SELL"
                src_broker = str(r.get("source_broker") or "ZERODHA").upper()
                source_norm = "DHAN" if "DHAN" in src_broker else "ZERODHA"
                if qty <= 0:
                    continue

                trades_out[(default_owner, csym)].append({
                    "date": dt.isoformat(),
                    "date_obj": dt,
                    "side": side,
                    "qty": qty,
                    "price": price,
                    "amount_inr": amt,
                    "currency": "INR",
                    "source": source_norm,
                })
                if csym not in cons_max_date or dt > cons_max_date[csym]:
                    cons_max_date[csym] = dt
                cons_brokers[csym] = source_norm

    # Supplement primary owner with 20*.csv (closed symbols OR trades strictly after cons_max_date)
    seen_primary_supp = set()
    for csv_p in sorted(tb_dir.glob("20*.csv")):
        try:
            with csv_p.open("r", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    raw_sym = (r.get("symbol") or "").strip().upper()
                    if not raw_sym or raw_sym.startswith("SGB"):
                        continue
                    dt = _parse_date_flex(r.get("trade_date"))
                    if not dt:
                        continue
                    csym = canonicalize_symbol(raw_sym)
                    if csym in cons_max_date and dt <= cons_max_date[csym]:
                        continue
                    qty = float(r.get("quantity") or 0.0)
                    price = float(r.get("price") or 0.0)
                    if qty <= 0:
                        continue
                    side = "BUY" if "BUY" in str(r.get("trade_type") or "buy").upper() else "SELL"
                    tid = str(r.get("trade_id") or "").strip()
                    sig = ("Z", tid) if tid else ("Z", dt.isoformat(), csym, side, round(qty, 4), round(price, 2))
                    if sig in seen_primary_supp:
                        continue
                    seen_primary_supp.add(sig)
                    trades_out[(default_owner, csym)].append({
                        "date": dt.isoformat(),
                        "date_obj": dt,
                        "side": side,
                        "qty": qty,
                        "price": price,
                        "amount_inr": qty * price,
                        "currency": "INR",
                        "source": "ZERODHA",
                    })
        except Exception:
            pass

    # Supplement primary owner with *_dhan_trades_master.tsv if present
    for dhan_primary_tsv in sorted(tb_dir.glob("*_dhan_trades_master.tsv")):
        try:
            with dhan_primary_tsv.open("r", encoding="utf-8") as f:
                for r in csv.DictReader(f, delimiter="\t"):
                    raw_sym = (r.get("symbol") or "").strip().upper()
                    isin = (r.get("isin") or "").strip().upper()
                    csym = isin_map.get(isin) or canonicalize_symbol(raw_sym)
                    if not csym or csym.startswith("SGB"):
                        continue
                    dt = _parse_date_flex(r.get("date"))
                    if not dt:
                        continue
                    if csym in cons_max_date and dt <= cons_max_date[csym]:
                        continue
                    qty = float(r.get("quantity") or 0.0)
                    price = float(r.get("price") or 0.0)
                    amt = float(r.get("amount") or (qty * price))
                    if qty <= 0:
                        continue
                    side = "BUY" if "BUY" in str(r.get("type") or "BUY").upper() else "SELL"
                    sig = ("D", dt.isoformat(), csym, side, round(qty, 4), round(price, 2))
                    if sig in seen_primary_supp:
                        continue
                    seen_primary_supp.add(sig)
                    trades_out[(default_owner, csym)].append({
                        "date": dt.isoformat(),
                        "date_obj": dt,
                        "side": side,
                        "qty": qty,
                        "price": price,
                        "amount_inr": amt,
                        "currency": "INR",
                        "source": "DHAN",
                    })
        except Exception:
            pass

    # --- 2. Dynamic Dhan JSON / TSV loaders per member discovered on disk ---
    owner_tsv_map: Dict[str, Path] = {}
    if tb_dir.exists():
        for tsv_p in sorted(tb_dir.glob("*_trades_master.tsv")):
            if tsv_p.name in ("consolidated_trades_master.tsv", "upstox_trades_master.tsv") or tsv_p.name.endswith("_dhan_trades_master.tsv"):
                continue
            slug = tsv_p.stem.replace("_trades_master", "").strip().lower()
            if slug:
                owner_tsv_map[slug] = tsv_p

    owner_json_map: Dict[str, Path] = {}
    if data_dir.exists():
        for jp in sorted(data_dir.glob("dhan_trades_*.json")):
            slug = jp.stem[len("dhan_trades_"):].strip().lower()
            if slug and slug != "cache":
                owner_json_map[slug] = jp

    known_case = {default_owner.lower(): default_owner}
    for k in list(owner_tsv_map.keys()) + list(owner_json_map.keys()):
        known_case.setdefault(k, k.title())

    owner_files = [
        (known_case[slug], owner_tsv_map.get(slug), owner_json_map.get(slug))
        for slug in sorted(known_case.keys())
    ]

    for owner_name, tsv_path, json_path in owner_files:
        max_tsv_dt: Optional[date] = None
        seen_owner = set()
        is_primary = owner_name.lower() == default_owner.lower()

        if tsv_path and tsv_path.exists():
            try:
                with tsv_path.open("r", encoding="utf-8") as f:
                    for r in csv.DictReader(f, delimiter="\t"):
                        isin = (r.get("isin") or "").strip().upper()
                        raw_sym = (r.get("symbol") or "").strip().upper()
                        csym = isin_map.get(isin) or canonicalize_symbol(raw_sym)
                        if not csym or csym.startswith("SGB"):
                            continue
                        dt = _parse_date_flex(r.get("date"))
                        if not dt:
                            continue
                        qty = float(r.get("quantity") or 0.0)
                        price = float(r.get("price") or 0.0)
                        amt = float(r.get("amount") or (qty * price))
                        if qty <= 0:
                            continue
                        side = "BUY" if "BUY" in str(r.get("type") or "BUY").upper() else "SELL"
                        sig = (dt.isoformat(), csym, side, round(qty, 4), round(price, 2))
                        if sig in seen_owner:
                            continue
                        seen_owner.add(sig)
                        if max_tsv_dt is None or dt > max_tsv_dt:
                            max_tsv_dt = dt
                        trades_out[(owner_name, csym)].append({
                            "date": dt.isoformat(),
                            "date_obj": dt,
                            "side": side,
                            "qty": qty,
                            "price": price,
                            "amount_inr": amt,
                            "currency": "INR",
                            "source": "DHAN",
                        })
            except Exception:
                pass

        if json_path and json_path.exists():
            try:
                rows = json.loads(json_path.read_text(encoding="utf-8"))
                if isinstance(rows, list):
                    for r in rows:
                        isin = str(r.get("isin") or "").strip().upper()
                        raw_sym = str(r.get("customSymbol") or "").strip().upper()
                        csym = isin_map.get(isin) or canonicalize_symbol(raw_sym)
                        if not csym or csym.startswith("SGB"):
                            continue
                        dt = _parse_date_flex(r.get("exchangeTime") or r.get("createTime"))
                        if not dt:
                            continue
                        if is_primary:
                            if csym in cons_max_date and dt <= cons_max_date[csym]:
                                continue
                        elif max_tsv_dt and dt <= max_tsv_dt:
                            continue
                        qty = float(r.get("tradedQuantity") or 0.0)
                        price = float(r.get("tradedPrice") or 0.0)
                        if qty <= 0:
                            continue
                        side = "BUY" if "BUY" in str(r.get("transactionType") or "BUY").upper() else "SELL"
                        sig = (dt.isoformat(), csym, side, round(qty, 4), round(price, 2))
                        if sig in seen_owner:
                            continue
                        seen_owner.add(sig)
                        if is_primary and ("D", *sig) in seen_primary_supp:
                            continue
                        trades_out[(owner_name, csym)].append({
                            "date": dt.isoformat(),
                            "date_obj": dt,
                            "side": side,
                            "qty": qty,
                            "price": price,
                            "amount_inr": qty * price,
                            "currency": "INR",
                            "source": "DHAN",
                        })
            except Exception:
                pass

    for k in trades_out:
        trades_out[k].sort(key=lambda x: x["date"])

    return dict(trades_out)


def _load_sgb_trades_by_owner(
    data_dir: Path,
    live_holdings: Sequence[CanonicalHolding],
    default_owner: str = "Primary",
) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    """Load Sovereign Gold Bond purchases and attribute each tranche to its live owner."""
    sgb_tsv = data_dir / "sgb_transactions_master.tsv"
    if not sgb_tsv.exists():
        return {}

    # Identify live owner for each SGB tranche (including gifted tranches transferred across members)
    live_sgb_owner: Dict[str, str] = {}
    for h in live_holdings:
        csym = canonicalize_symbol(h.symbol)
        if csym.startswith("SGB"):
            live_sgb_owner[csym] = (h.owner or default_owner).strip()

    grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    with sgb_tsv.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            csym = canonicalize_symbol(r.get("SYMBOL", ""))
            if not csym:
                continue
            dt = parse_sgb_date(r["Date"])
            amt = clean_amount_str(r["Amount"])
            qty = float(r.get("Unit", "1").strip() or 1.0)
            price = clean_amount_str(r.get("Price", str(amt / qty if qty else 0.0)))
            owner = live_sgb_owner.get(csym, default_owner)
            grouped[(owner, csym)].append({
                "date": dt.isoformat(),
                "date_obj": dt,
                "side": "BUY",
                "qty": qty,
                "price": price,
                "amount_inr": amt,
                "currency": "INR",
                "source": "DHAN" if owner.lower() != default_owner.lower() else "ZERODHA",
            })

    for k in grouped:
        grouped[k].sort(key=lambda x: x["date"])
    return dict(grouped)


def _load_indmoney_trades_and_cash(
    data_dir: Path,
    fx_by_date: Dict[str, float],
    fallback_fx: float = 94.5,
    default_owner: str = "Primary",
) -> Tuple[Dict[Tuple[str, str], List[Dict[str, Any]]], float]:
    """Load INDmoney US & IFSC UCITS trades plus USD wallet cash."""
    trades_out: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    wallet_cash_usd = 0.0

    summary_file = data_dir / "indmoney" / "holdings_summary.json"
    if summary_file.exists():
        try:
            sdata = json.loads(summary_file.read_text(encoding="utf-8"))
            wallet_cash_usd = float((sdata.get("user_wallet_balance") or {}).get("available_balance", 0.0))
        except Exception:
            pass

    try:
        from modules.connectors.indmoney import IndmoneyConnector
        conn = IndmoneyConnector()
        if conn.is_configured():
            raw_trades = conn.get_order_book_trades()
            for t in raw_trades:
                sym = canonicalize_symbol(t.get("symbol", ""))
                if not sym:
                    continue
                dt = _parse_date_flex(t.get("date_iso") or t.get("date"))
                if not dt:
                    continue
                dt_iso = dt.isoformat()
                qty = float(t.get("quantity") or 0.0)
                price = float(t.get("price") or 0.0)
                amt_usd = float(t.get("amount") or (qty * price))
                fx = float(fx_by_date.get(dt_iso) or fallback_fx)
                side = "BUY" if "BUY" in str(t.get("type") or "BUY").upper() else "SELL"
                trades_out[(default_owner, sym)].append({
                    "date": dt_iso,
                    "date_obj": dt,
                    "side": side,
                    "qty": qty,
                    "price": price,
                    "amount_inr": round(amt_usd * fx, 2),
                    "currency": "USD",
                    "source": "INDMONEY",
                })
    except Exception as exc:
        logger.warning(f"[HistoryReconstructor] INDmoney order book load skipped ({exc}); using live holdings anchor if present.")

    for k in trades_out:
        trades_out[k].sort(key=lambda x: x["date"])
    return dict(trades_out), wallet_cash_usd


def _load_paasa_trades_and_cash(
    data_dir: Path,
    fx_maps: Dict[str, Dict[str, float]],
    default_owner: str = "Primary",
) -> Tuple[Dict[Tuple[str, str], List[Dict[str, Any]]], float]:
    """Load Paasa/IBKR STK/ETF trades (filtering out CASH FX trades) and ending USD cash."""
    stmt_file = data_dir / "paasa" / "statement.xml"
    if not stmt_file.exists():
        return {}, 0.0

    trades_out: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    usd_cash = 0.0

    try:
        tree = ET.parse(stmt_file)
        root = tree.getroot()

        for t in root.findall(".//Trade"):
            asset_cat = str(t.get("assetCategory") or "").upper()
            if asset_cat == "CASH":
                continue
            sym = str(t.get("symbol") or "").strip().upper()
            if not sym or "." in sym:
                continue
            dt = _parse_date_flex(t.get("tradeDate"))
            if not dt:
                continue
            dt_iso = dt.isoformat()
            curr = str(t.get("currency") or "USD").upper()
            qty = abs(float(t.get("quantity") or 0.0))
            if qty <= 0:
                continue
            side = "BUY" if "BUY" in str(t.get("buySell") or "BUY").upper() else "SELL"
            price = float(t.get("tradePrice") or 0.0)
            comm = abs(float(t.get("ibCommission") or 0.0))
            amt_native = (qty * price) + comm if side == "BUY" else max(0.0, (qty * price) - comm)

            fx_map = fx_maps.get(curr, {})
            fx = float(fx_map.get(dt_iso) or (1.0 if curr == "INR" else 94.5))
            trades_out[(default_owner, sym)].append({
                "date": dt_iso,
                "date_obj": dt,
                "side": side,
                "qty": qty,
                "price": price,
                "amount_inr": round(amt_native * fx, 2),
                "currency": curr,
                "source": "PAASA",
            })

        base_cash = None
        for c in root.findall(".//CashReportCurrency"):
            ccy = str(c.get("currency") or "").strip().upper()
            try:
                val = float(c.get("endingCash") or 0.0)
            except Exception:
                continue
            if ccy == "BASE_SUMMARY":
                base_cash = val
            elif ccy == "USD" and base_cash is None:
                usd_cash = val
        if base_cash is not None:
            usd_cash = base_cash
    except Exception as exc:
        logger.warning(f"[HistoryReconstructor] Error parsing Paasa XML: {exc}")

    for k in trades_out:
        trades_out[k].sort(key=lambda x: x["date"])
    return dict(trades_out), usd_cash


def _forward_fill_dates(dates: Sequence[str], sparse_prices: Dict[str, float], fallback_price: float = 0.0) -> Dict[str, float]:
    """Forward-fill prices across calendar dates cleanly."""
    if not dates:
        return {}
    sorted_keys = sorted(sparse_prices.keys())
    if not sorted_keys:
        return {d: fallback_price for d in dates} if fallback_price > 0 else {}

    out: Dict[str, float] = {}
    ptr = 0
    last_px = sparse_prices[sorted_keys[0]]
    for dt_str in dates:
        while ptr < len(sorted_keys) and sorted_keys[ptr] <= dt_str:
            last_px = sparse_prices[sorted_keys[ptr]]
            ptr += 1
        out[dt_str] = last_px
    return out


def _get_yahoo_candidates(symbol: str, source: str) -> Tuple[List[str], float]:
    """Return ordered Yahoo Finance ticker candidates and exchange timezone offset."""
    sym_u = symbol.upper().strip()
    if source == "PAASA":
        t = PAASA_YAHOO_TICKERS.get(sym_u, f"{sym_u}.L")
        return [t, f"{sym_u}.L", f"{sym_u}.DE"], 0.0
    if source == "INDMONEY":
        if sym_u.startswith("LSE~"):
            clean = sym_u.replace("LSE~", "")
            return [f"{clean}.L"], 0.0
        return [sym_u], -5.0
    if sym_u in YAHOO_TICKER_OVERRIDES:
        return YAHOO_TICKER_OVERRIDES[sym_u], 5.5
    return [f"{sym_u}.NS", f"{sym_u}.BO"], 5.5


def reconstruct_part_a_series(
    start_date: date = DEFAULT_PART_A_START,
    end_date: Optional[date] = None,
    live_holdings: Optional[Sequence[CanonicalHolding]] = None,
    data_dir: Optional[Path] = None,
    price_cache: Optional[DiskPriceCache] = None,
    force_refresh_prices: bool = False,
) -> Dict[str, Any]:
    """
    Reconstruct historical daily valuations, invested capital, and external cash flows
    for Part A market-traded holdings:
      - Indian Equities, ETFs, REITs, InvITs (ZERODHA, DHAN)
      - Sovereign Gold Bonds (SGB via GOLDBEES proxy scaled to live price)
      - US Equities & IFSC UCITS (INDMONEY)
      - Global IBKR UCITS ETFs & USD wallet (PAASA)
    Returns {'rows': [...], 'reconciliation': {...}}.
    """
    d_dir = data_dir or (BASE_DIR / "data")
    end_dt = end_date or ist_today()
    if start_date > end_dt:
        start_date = end_dt

    cache = price_cache or DiskPriceCache()
    holdings = list(live_holdings) if live_holdings is not None else _load_offline_live_holdings(d_dir)

    # Filter live holdings down to Part A sources
    part_a_live = [
        h for h in holdings
        if (h.source.value if hasattr(h.source, "value") else str(h.source)).upper() in PART_A_SOURCES
    ]

    # Build full calendar date grid
    all_dates: List[str] = []
    cur = start_date
    while cur <= end_dt:
        all_dates.append(cur.isoformat())
        cur += timedelta(days=1)

    # 1. Fetch FX histories for USD, EUR, GBP -> INR
    fx_maps: Dict[str, Dict[str, float]] = {"INR": {d: 1.0 for d in all_dates}}
    for curr_code, fx_id in (("USD", "USDINR"), ("EUR", "EURINR"), ("GBP", "GBPINR")):
        spec = FX_SERIES_SPECS[fx_id]
        cands = [c for c in (spec["symbol"], spec.get("fallback_symbol")) if c]
        fx_res = cache.get_series(cands, start_date - timedelta(days=7), end_dt, tz_offset_hours=0.0, force_refresh=force_refresh_prices)
        fx_maps[curr_code] = _forward_fill_dates(all_dates, fx_res.get("prices", {}), fallback_price=94.5 if curr_code == "USD" else 100.0)

    # 2. Load trade ledgers
    default_owner = _resolve_default_owner(part_a_live)
    isin_map = _build_isin_symbol_map(d_dir, part_a_live)
    ind_trades = _load_indian_trades_by_owner(d_dir, isin_map, default_owner=default_owner)
    sgb_trades = _load_sgb_trades_by_owner(d_dir, part_a_live, default_owner=default_owner)
    indmoney_trades, ind_wallet_usd = _load_indmoney_trades_and_cash(d_dir, fx_maps["USD"], default_owner=default_owner)
    paasa_trades, paasa_wallet_usd = _load_paasa_trades_and_cash(d_dir, fx_maps, default_owner=default_owner)

    # 3. Map live holdings by (owner, source_group, canonical_sym)
    live_by_key: Dict[Tuple[str, str], CanonicalHolding] = {}
    live_by_owner_sym: Dict[Tuple[str, str], List[CanonicalHolding]] = defaultdict(list)
    for h in part_a_live:
        owner = (h.owner or default_owner).strip() or default_owner
        src = (h.source.value if hasattr(h.source, "value") else str(h.source)).upper()
        if "WALLET" in h.symbol.upper() or "CASH" in h.symbol.upper():
            continue
        csym = canonicalize_symbol(h.symbol)
        live_by_key[(owner, f"{src}:{csym}")] = h
        live_by_owner_sym[(owner, csym)].append(h)

    # Index unified trade streams per (owner, source, csym, is_sgb)
    position_specs: Dict[Tuple[str, str, str], Dict[str, Any]] = {}

    def _add_trades(trade_dict: Dict[Tuple[str, str], List[Dict[str, Any]]], default_source: str, is_sgb: bool = False) -> None:
        for (owner, csym), tlist in trade_dict.items():
            # Pick source from live holding if owned by same member, else trade source
            live_matches = live_by_owner_sym.get((owner, csym), [])
            if live_matches:
                src = (live_matches[0].source.value if hasattr(live_matches[0].source, "value") else str(live_matches[0].source)).upper()
            else:
                src = tlist[-1].get("source", default_source) if tlist else default_source
            key = (owner, src, csym)
            if key not in position_specs:
                position_specs[key] = {"trades": [], "is_sgb": is_sgb, "live": live_matches[0] if live_matches else None}
            position_specs[key]["trades"].extend(tlist)

    _add_trades(ind_trades, "ZERODHA", is_sgb=False)
    _add_trades(sgb_trades, "ZERODHA", is_sgb=True)
    _add_trades(indmoney_trades, "INDMONEY", is_sgb=False)
    _add_trades(paasa_trades, "PAASA", is_sgb=False)

    # Inter-family gift/transfer reconciliation:
    # If primary owner has excess reconstructed qty on a symbol held today by another member (with 0 trades),
    # transfer those gifted units onto recipient cleanly on gift date (or 2026-11-05) to avoid double counting.
    for (owner, csym), h_list in live_by_owner_sym.items():
        if owner.lower() == default_owner.lower():
            continue
        live_q = sum(float(h.quantity or 0.0) for h in h_list)
        owner_has_spec = any(k[0] == owner and k[2] == csym for k in position_specs)
        if live_q > 0 and not owner_has_spec:
            donor_keys = [k for k in list(position_specs.keys()) if k[0].lower() == default_owner.lower() and k[2] == csym]
            donor_live_q = sum(float(h.quantity or 0.0) for h in live_by_owner_sym.get((default_owner, csym), []))
            if donor_keys and donor_live_q <= 0.01:
                sk = donor_keys[0]
                transferred_trades = list(position_specs[sk]["trades"])
                total_bought = sum(t["qty"] if t["side"] == "BUY" else -t["qty"] for t in transferred_trades)
                if total_bought > 0:
                    avg_cost = sum(t["amount_inr"] if t["side"] == "BUY" else -t["amount_inr"] for t in transferred_trades) / total_bought
                    gift_dt = date(2026, 11, 5)
                    # Close donor's position as internal transfer (CF=0 in ALL via internal transfer pair)
                    position_specs[sk]["trades"].append({
                        "date": gift_dt.isoformat(),
                        "date_obj": gift_dt,
                        "side": "SELL",
                        "qty": total_bought,
                        "price": avg_cost,
                        "amount_inr": total_bought * avg_cost,
                        "currency": "INR",
                        "source": sk[1],
                        "is_internal_transfer": True,
                    })
                    new_src = (h_list[0].source.value if hasattr(h_list[0].source, "value") else str(h_list[0].source)).upper()
                    position_specs[(owner, new_src, csym)] = {
                        "trades": [{
                            "date": gift_dt.isoformat(),
                            "date_obj": gift_dt,
                            "side": "BUY",
                            "qty": live_q,
                            "price": avg_cost,
                            "amount_inr": live_q * avg_cost,
                            "currency": "INR",
                            "source": new_src,
                            "is_internal_transfer": True,
                        }],
                        "is_sgb": csym.startswith("SGB"),
                        "live": h_list[0],
                    }

    # Ensure every remaining live Part-A holding without tradebook history gets an anchor entry
    for h in part_a_live:
        if "WALLET" in h.symbol.upper() or "CASH" in h.symbol.upper():
            continue
        owner = (h.owner or default_owner).strip() or default_owner
        src = (h.source.value if hasattr(h.source, "value") else str(h.source)).upper()
        csym = canonicalize_symbol(h.symbol)
        if not any(k[0] == owner and k[2] == csym for k in position_specs):
            position_specs[(owner, src, csym)] = {
                "trades": [],
                "is_sgb": csym.startswith("SGB"),
                "live": h,
            }

    # 4. Pre-fetch GoldBeES once for SGB valuation proxy
    goldbees_data = cache.get_series(["GOLDBEES.NS"], start_date - timedelta(days=7), end_dt, tz_offset_hours=5.5, force_refresh=force_refresh_prices)
    goldbees_ff = _forward_fill_dates(all_dates, goldbees_data.get("prices", {}), fallback_price=60.0)
    latest_goldbees = goldbees_ff.get(all_dates[-1], 60.0) if all_dates else 60.0

    # Aggregate daily buckets (date, owner, source, category_8)
    buckets: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}

    def _add_to_bucket(dt_str: str, owner: str, source: str, cat8: str, inv: float, val: float, cf: float, count_inc: int) -> None:
        bkey = (dt_str, owner, source, cat8)
        b = buckets.get(bkey)
        if b is None:
            buckets[bkey] = {
                "snapshot_date": dt_str,
                "owner": owner,
                "source": source,
                "category_8": cat8,
                "invested_inr": inv,
                "current_value_inr": val,
                "net_cashflow_inr": cf,
                "day_pnl_inr": 0.0,
                "holdings_count": count_inc,
            }
        else:
            b["invested_inr"] += inv
            b["current_value_inr"] += val
            b["net_cashflow_inr"] += cf
            b["holdings_count"] += count_inc

    reconciled_count = 0
    unpriced_symbols: List[str] = []

    for (owner, src, csym), spec in sorted(position_specs.items()):
        raw_trades = sorted(spec["trades"], key=lambda x: x["date"])
        live_h: Optional[CanonicalHolding] = spec.get("live")
        is_sgb: bool = bool(spec.get("is_sgb"))

        # Classify strictly into one of the 8 canonical categories
        if live_h is not None:
            cat8 = map_to_strict_category(live_h)
        else:
            cat8 = map_to_strict_category({
                "source": src,
                "symbol": csym,
                "name": csym,
                "asset_class": "COMMODITIES" if is_sgb else ("INTERNATIONAL_MF" if src in ("INDMONEY", "PAASA") else "EQUITY"),
            })

        # Fetch price & split history
        if is_sgb:
            live_px = float(live_h.current_price) if (live_h and live_h.current_price > 0) else 0.0
            ratio = (live_px / latest_goldbees) if (live_px > 0 and latest_goldbees > 0) else 100.0
            px_by_date = {d: round(goldbees_ff.get(d, 60.0) * ratio, 4) for d in all_dates}
            splits: Dict[str, float] = {}
            px_curr = "INR"
        else:
            cands, tz_off = _get_yahoo_candidates(live_h.symbol if live_h else csym, src)
            first_trade_dt = _parse_date_flex(raw_trades[0]["date"]) if raw_trades else start_date
            fetch_from = max(start_date, first_trade_dt - timedelta(days=7))
            yh = cache.get_series(cands, fetch_from, end_dt, tz_offset_hours=tz_off, force_refresh=force_refresh_prices)
            raw_prices = yh.get("prices", {})
            splits = yh.get("splits", {})
            px_curr = yh.get("currency") or (live_h.currency if live_h else "INR") or "INR"
            fallback_native = float(live_h.current_price) if (live_h and live_h.current_price > 0) else 0.0
            if not raw_prices and live_h and fallback_native > 0:
                unpriced_symbols.append(csym)
            px_by_date = _forward_fill_dates(all_dates, raw_prices, fallback_price=fallback_native)

        # Anchor residual live quantity if live holding exists and reconstructed end qty differs
        adj_qtys, costs, cfs = _build_split_adjusted_qty_series(all_dates, raw_trades, splits)
        if live_h is not None and live_h.quantity > 0:
            rec_end_q = adj_qtys[-1] if adj_qtys else 0.0
            delta_q = float(live_h.quantity) - rec_end_q
            if abs(delta_q) > 0.01:
                if delta_q > 0:
                    # Anchor missing opening balance (pre-2018 / IPO / missing trade) at earliest trade or listing price date
                    anchor_dt_str = raw_trades[0]["date"] if raw_trades else all_dates[0]
                    if not raw_trades and not is_sgb:
                        # Prefer first available price date if newer than start_date (e.g. recent IPO)
                        yh_dates = sorted((px_by_date or {}).keys())
                        if yh_dates and yh_dates[0] > anchor_dt_str:
                            anchor_dt_str = yh_dates[0]
                    anchor_fx = fx_maps.get(px_curr, fx_maps["INR"]).get(anchor_dt_str, 1.0)
                    avg_px_inr = float(live_h.average_price or 0.0) * (float(live_h.forex_rate or anchor_fx) if (live_h.currency or "INR").upper() != "INR" else 1.0)
                    if avg_px_inr <= 0:
                        avg_px_inr = float(px_by_date.get(anchor_dt_str, 0.0)) * anchor_fx
                    raw_trades = [{
                        "date": anchor_dt_str,
                        "date_obj": _parse_date_flex(anchor_dt_str) or start_date,
                        "side": "BUY",
                        "qty": delta_q,
                        "price": avg_px_inr,
                        "amount_inr": delta_q * avg_px_inr,
                        "currency": "INR",
                        "source": src,
                        "is_post_split": True,
                    }] + raw_trades
                    # Re-run replay keeping split adjustment on historical trades while anchor is post-split
                    adj_qtys, costs, cfs = _build_split_adjusted_qty_series(all_dates, raw_trades, splits)
                else:
                    # Scale final day proportionally if minor sell/rounding discrepancy exists
                    if rec_end_q > 0:
                        scale_f = float(live_h.quantity) / rec_end_q
                        adj_qtys = [q * scale_f for q in adj_qtys]
            reconciled_count += 1

        # Exact live price convergence on final day if live holding exists
        final_live_val_inr = float(live_h.current_value_inr or 0.0) if live_h else None
        final_live_inv_inr = float(live_h.invested_value or 0.0) if live_h else None
        fx_series = fx_maps.get(px_curr, fx_maps["INR"])

        for idx, dt_str in enumerate(all_dates):
            q = adj_qtys[idx]
            inv_i = costs[idx]
            cf_i = cfs[idx]
            if q <= 1e-6 and abs(cf_i) <= 1e-4:
                continue

            if idx == len(all_dates) - 1 and final_live_val_inr is not None:
                val_i = final_live_val_inr
                if final_live_inv_inr is not None and final_live_inv_inr > 0:
                    inv_i = final_live_inv_inr
            else:
                px_native = float(px_by_date.get(dt_str) or 0.0)
                if px_native <= 0 and q > 0:
                    val_i = inv_i
                else:
                    val_i = q * px_native * float(fx_series.get(dt_str, 1.0))

            _add_to_bucket(dt_str, owner, src, cat8, inv_i, val_i, cf_i, 1 if q > 1e-6 else 0)

    # 5. Add INDmoney & Paasa USD wallet cash balances cleanly for active span
    for src_tag, wallet_usd in (("INDMONEY", ind_wallet_usd), ("PAASA", paasa_wallet_usd)):
        if wallet_usd > 0.01:
            # Determine earliest trade date for that source
            src_dates = [
                t["date"]
                for (o, s, _), sp in position_specs.items()
                if s == src_tag
                for t in sp["trades"]
            ]
            w_start = min(src_dates) if src_dates else all_dates[-1]
            cat8 = "Cash & Bank Balance" if src_tag == "INDMONEY" else "Debt"
            for dt_str in all_dates:
                if dt_str >= w_start:
                    fx = float(fx_maps["USD"].get(dt_str, 94.5))
                    val_inr = wallet_usd * fx
                    _add_to_bucket(dt_str, default_owner, src_tag, cat8, val_inr, val_inr, 0.0, 1)

    rows = []
    for bkey in sorted(buckets.keys()):
        b = buckets[bkey]
        b["invested_inr"] = round(b["invested_inr"], 2)
        b["current_value_inr"] = round(b["current_value_inr"], 2)
        b["net_cashflow_inr"] = round(b["net_cashflow_inr"], 2)
        rows.append(b)

    today_str = all_dates[-1] if all_dates else end_dt.isoformat()
    reconstructed_today_inr = round(sum(r["current_value_inr"] for r in rows if r["snapshot_date"] == today_str), 2)
    live_today_inr = round(sum(float(h.current_value_inr or 0.0) for h in part_a_live), 2)

    return {
        "rows": rows,
        "reconciliation": {
            "start_date": all_dates[0] if all_dates else None,
            "end_date": today_str,
            "days_count": len(all_dates),
            "positions_processed": len(position_specs),
            "live_holdings_matched": reconciled_count,
            "reconstructed_today_inr": reconstructed_today_inr,
            "live_today_inr": live_today_inr,
            "delta_inr": round(reconstructed_today_inr - live_today_inr, 2),
            "unpriced_symbols": sorted(set(unpriced_symbols)),
        },
    }


# ============================================================================
# Step 5: Part B Reconstruction (Mutual Funds, NPS, EPF, PPF, SAF, Fixed)
# ============================================================================

PART_B_SOURCES = frozenset({
    "CAMS", "KFINTECH", "NPS", "EPF", "SUPERANNUATION", "PPF", "GRATUITY", "INSURANCE", "CASH",
})


class _BucketAccumulator:
    """Thread-local accumulator merging daily rows sharing (date, owner, source, category_8)."""

    def __init__(self) -> None:
        self._buckets: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}

    def add(
        self,
        snapshot_date: str,
        owner: str,
        source: str,
        category_8: str,
        invested_inr: float,
        current_value_inr: float,
        net_cashflow_inr: float = 0.0,
        holdings_count: int = 0,
    ) -> None:
        bkey = (snapshot_date, owner, source, category_8)
        b = self._buckets.get(bkey)
        if b is None:
            self._buckets[bkey] = {
                "snapshot_date": snapshot_date,
                "owner": owner,
                "source": source,
                "category_8": category_8,
                "invested_inr": float(invested_inr),
                "current_value_inr": float(current_value_inr),
                "net_cashflow_inr": float(net_cashflow_inr),
                "day_pnl_inr": 0.0,
                "holdings_count": int(holdings_count),
            }
        else:
            b["invested_inr"] += float(invested_inr)
            b["current_value_inr"] += float(current_value_inr)
            b["net_cashflow_inr"] += float(net_cashflow_inr)
            b["holdings_count"] += int(holdings_count)

    def extend_rows(self, rows: Iterable[Dict[str, Any]]) -> None:
        for r in rows:
            self.add(
                snapshot_date=r["snapshot_date"],
                owner=r["owner"],
                source=r["source"],
                category_8=r["category_8"],
                invested_inr=float(r.get("invested_inr") or 0.0),
                current_value_inr=float(r.get("current_value_inr") or 0.0),
                net_cashflow_inr=float(r.get("net_cashflow_inr") or 0.0),
                holdings_count=int(r.get("holdings_count") or 0),
            )

    def to_sorted_rows(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for bkey in sorted(self._buckets.keys()):
            b = dict(self._buckets[bkey])
            b["invested_inr"] = round(b["invested_inr"], 2)
            b["current_value_inr"] = round(b["current_value_inr"], 2)
            b["net_cashflow_inr"] = round(b["net_cashflow_inr"], 2)
            out.append(b)
        return out


def _interpolate_sparse_navs(dates: Sequence[str], sparse_navs: Dict[str, float]) -> Dict[str, float]:
    """
    Build a daily NAV lookup across dates by linearly interpolating between observed
    dated NAV points (and holding flat outside known endpoints).
    """
    if not dates or not sparse_navs:
        return {}
    clean_pts = sorted((dt, float(nav)) for dt, nav in sparse_navs.items() if float(nav) > 0)
    if not clean_pts:
        return {}
    if len(clean_pts) == 1:
        val = clean_pts[0][1]
        return {d: val for d in dates}

    pt_ordinals = [(_parse_date_flex(dt).toordinal(), nav) for dt, nav in clean_pts if _parse_date_flex(dt)]
    if not pt_ordinals:
        return {}

    out: Dict[str, float] = {}
    ptr = 0
    for d_str in dates:
        ord_d = _parse_date_flex(d_str).toordinal()
        if ord_d <= pt_ordinals[0][0]:
            out[d_str] = pt_ordinals[0][1]
            continue
        if ord_d >= pt_ordinals[-1][0]:
            out[d_str] = pt_ordinals[-1][1]
            continue
        while ptr + 1 < len(pt_ordinals) and pt_ordinals[ptr + 1][0] < ord_d:
            ptr += 1
        d0, n0 = pt_ordinals[ptr]
        d1, n1 = pt_ordinals[ptr + 1]
        if d1 == d0:
            out[d_str] = n1
        else:
            frac = (ord_d - d0) / float(d1 - d0)
            out[d_str] = n0 + frac * (n1 - n0)
    return out


def fetch_mfapi_nav_history(
    amfi_code: str,
    cache_dir: Optional[Path] = None,
    ttl_hours: float = 12.0,
    timeout: float = 12.0,
    force_refresh: bool = False,
) -> Dict[str, float]:
    """
    Fetch complete historical daily NAV series for an Indian Mutual Fund via api.mfapi.in
    with disk caching under data/cache/history/mf_{amfi_code}.json.
    """
    code = str(amfi_code or "").strip()
    if not code or not code.isdigit():
        return {}

    c_dir = cache_dir or (BASE_DIR / "data" / "cache" / "history")
    c_dir.mkdir(parents=True, exist_ok=True)
    c_path = c_dir / f"mf_{code}.json"
    now = time.time()

    if not force_refresh and c_path.exists():
        try:
            cached = json.loads(c_path.read_text(encoding="utf-8"))
            if cached.get("navs") and (now - float(cached.get("fetched_at", 0.0))) < ttl_hours * 3600:
                return {k: float(v) for k, v in cached["navs"].items()}
        except Exception:
            pass

    url = f"https://api.mfapi.in/mf/{urllib.parse.quote(code)}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioAggregator/1.0)"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        navs: Dict[str, float] = {}
        for item in payload.get("data", []) or []:
            dt_obj = _parse_date_flex(item.get("date"))
            try:
                nav_val = float(item.get("nav") or 0.0)
            except Exception:
                nav_val = 0.0
            if dt_obj and nav_val > 0:
                navs[dt_obj.isoformat()] = nav_val
        if navs:
            try:
                c_path.write_text(json.dumps({"amfi": code, "fetched_at": now, "navs": navs}), encoding="utf-8")
            except Exception:
                pass
            return navs
    except Exception as exc:
        logger.debug(f"[HistoryReconstructor] MFAPI fetch failed for AMFI {code}: {exc}")

    if c_path.exists():
        try:
            cached = json.loads(c_path.read_text(encoding="utf-8"))
            return {k: float(v) for k, v in (cached.get("navs") or {}).items()}
        except Exception:
            pass
    return {}


def _detect_owner_from_text(
    text: str,
    default: str = "Primary",
    member_aliases: Optional[Dict[str, List[str]]] = None,
) -> str:
    from modules.connectors.cams_kfintech import detect_family_member
    return detect_family_member(text, member_aliases=member_aliases, default_owner=default)


def _reconstruct_mutual_funds(
    all_dates: Sequence[str],
    live_holdings: Sequence[CanonicalHolding],
    acc: _BucketAccumulator,
    cams_raw_data: Optional[Dict[str, Any]] = None,
    mf_nav_fetcher: Optional[Callable[[str], Dict[str, float]]] = None,
    cache_dir: Optional[Path] = None,
    force_refresh_navs: bool = False,
) -> Dict[str, Any]:
    """
    Reconstruct daily MF holdings across BOTH active and closed/exited CAMS & KFintech schemes.
    Falls back cleanly to live_holdings anchoring if casparser raw data is unavailable.
    """
    mf_live = [
        h for h in live_holdings
        if (h.source.value if hasattr(h.source, "value") else str(h.source)).upper() in ("CAMS", "KFINTECH")
    ]
    if cams_raw_data is None:
        try:
            from modules.xirr import get_cams_raw_data
            cams_raw_data = get_cams_raw_data()
        except Exception as exc:
            logger.debug(f"[HistoryReconstructor] get_cams_raw_data skipped: {exc}")
            cams_raw_data = {}

    fetcher = mf_nav_fetcher or (lambda code: fetch_mfapi_nav_history(code, cache_dir=cache_dir, force_refresh=force_refresh_navs))

    # Build lookup from (folio_no, isin/amfi/scheme) -> live holding for owner & end-date reconciliation
    live_by_key: Dict[Tuple[str, str], CanonicalHolding] = {}
    folio_owner_map: Dict[str, str] = {}
    pan_owner_map: Dict[str, str] = {}
    member_aliases: Dict[str, List[str]] = {}
    for h in mf_live:
        owner = (h.owner or "Primary").strip()
        if owner:
            member_aliases.setdefault(owner, [owner.upper()])
        folio_raw = (h.source_account or "").split("Folio: ")[-1].rstrip(")") if "Folio: " in (h.source_account or "") else ""
        folio_no = folio_raw.split(" - ")[0].strip()
        if folio_no:
            folio_owner_map[folio_no] = owner
        if h.isin:
            live_by_key[(folio_no, h.isin.strip().upper())] = h
        if h.holding_id:
            parts = h.holding_id.split(":")
            if len(parts) >= 4:
                live_by_key[(folio_no, parts[2].strip().upper())] = h
        live_by_key[(folio_no, (h.name or "").split(" [")[0].strip().upper())] = h

    folios = (cams_raw_data or {}).get("folios") or []
    # Infer PAN -> owner mapping from active folios matched against live_holdings
    for folio in folios:
        f_no = str(folio.get("folio") or "").strip()
        pan = str(folio.get("PAN") or "").strip().upper()
        if f_no in folio_owner_map and pan:
            pan_owner_map[pan] = folio_owner_map[f_no]

    investor_fallback = _detect_owner_from_text(
        ((cams_raw_data or {}).get("investor_info") or {}).get("name", ""),
        default="Primary",
        member_aliases=member_aliases,
    )
    if not folios:
        # Fallback: anchor live MF holdings flat/gently back if raw CAS PDFs/casparser absent locally
        today_str = all_dates[-1]
        for h in mf_live:
            owner = (h.owner or "Primary").strip()
            src = (h.source.value if hasattr(h.source, "value") else str(h.source)).upper()
            cat8 = map_to_strict_category(h)
            val = float(h.current_value_inr or 0.0)
            inv = float(h.invested_value or 0.0)
            for dt_str in all_dates:
                acc.add(dt_str, owner, src, cat8, inv, val, 0.0, 1)
        return {"schemes_processed": len(mf_live), "mode": "live_anchor_only", "today_date": today_str}

    schemes_processed = 0
    matched_live_ids = set()

    for folio in folios:
        f_no = str(folio.get("folio") or "").strip()
        amc = str(folio.get("amc") or "").strip()
        pan = str(folio.get("PAN") or "").strip().upper()
        owner = folio_owner_map.get(f_no) or pan_owner_map.get(pan) or investor_fallback

        for scheme in folio.get("schemes", []):
            txns = scheme.get("transactions") or []
            if not txns and float(scheme.get("close") or 0.0) <= 0.0001:
                continue

            schemes_processed += 1
            scheme_name = str(scheme.get("scheme") or "Unknown Scheme").strip()
            isin = str(scheme.get("isin") or "").strip().upper()
            amfi_code = str(scheme.get("amfi") or "").strip()
            rta = str(scheme.get("rta") or "").upper()
            src = "KFINTECH" if ("KARVY" in rta or "KFIN" in rta) else "CAMS"

            live_h = (
                live_by_key.get((f_no, isin))
                or live_by_key.get((f_no, amfi_code.upper()))
                or live_by_key.get((f_no, scheme_name.upper()))
            )
            if live_h is not None:
                matched_live_ids.add(live_h.holding_id)
                owner = (live_h.owner or owner).strip()
                cat8 = map_to_strict_category(live_h)
            else:
                cat8 = map_to_strict_category({
                    "source": src,
                    "symbol": scheme_name,
                    "name": f"{scheme_name} [{amc}]",
                    "asset_class": "DOMESTIC_MF",
                })

            # Parse & sort chronological MF cashflows and unit deltas
            parsed_txns: List[Dict[str, Any]] = []
            txn_nav_points: Dict[str, float] = {}
            for t in txns:
                dt_obj = _parse_date_flex(t.get("date"))
                if not dt_obj:
                    continue
                dt_iso = dt_obj.isoformat()
                ttype = str(t.get("type") or "").upper()
                desc = str(t.get("description") or "").upper()
                amt = abs(float(t.get("amount") or 0.0))
                raw_u = float(t.get("units") or 0.0)
                t_nav = float(t.get("nav") or 0.0)
                if t_nav > 0:
                    txn_nav_points[dt_iso] = t_nav

                is_stamp = "STAMP" in ttype or "STAMP" in desc or "STT" in ttype
                is_sell = (
                    raw_u < 0
                    or any(k in ttype for k in ("REDEMPTION", "SWITCH_OUT"))
                    or "REDEMPTION" in desc
                    or "SWITCH OUT" in desc
                ) and not is_stamp

                if is_stamp:
                    parsed_txns.append({"date": dt_iso, "kind": "COST", "units": 0.0, "amount": amt})
                elif is_sell:
                    parsed_txns.append({"date": dt_iso, "kind": "SELL", "units": abs(raw_u), "amount": amt})
                elif raw_u > 0 or amt > 0:
                    parsed_txns.append({"date": dt_iso, "kind": "BUY", "units": abs(raw_u), "amount": amt})

            parsed_txns.sort(key=lambda x: x["date"])

            # Load historical NAVs from MFAPI + merge CAS txn NAVs + live NAV
            nav_hist = fetcher(amfi_code) if amfi_code else {}
            merged_sparse = dict(txn_nav_points)
            merged_sparse.update(nav_hist)
            if live_h and live_h.current_price > 0:
                merged_sparse[all_dates[-1]] = float(live_h.current_price)
            else:
                val_info = scheme.get("valuation") or {}
                if float(val_info.get("nav") or 0.0) > 0:
                    v_dt = _parse_date_flex(val_info.get("date"))
                    merged_sparse[(v_dt or _parse_date_flex(all_dates[-1])).isoformat()] = float(val_info["nav"])

            daily_navs = _interpolate_sparse_navs(all_dates, merged_sparse)
            fallback_nav = float(live_h.current_price) if (live_h and live_h.current_price > 0) else 0.0

            txns_by_dt: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
            pre_start_units = 0.0
            pre_start_cost = 0.0
            first_window_dt = all_dates[0]

            for pt in parsed_txns:
                if pt["date"] < first_window_dt:
                    if pt["kind"] == "BUY":
                        pre_start_units += pt["units"]
                        pre_start_cost += pt["amount"]
                    elif pt["kind"] == "COST":
                        pre_start_cost += pt["amount"]
                    elif pt["kind"] == "SELL" and pre_start_units > 1e-8:
                        ratio = min(1.0, pt["units"] / pre_start_units)
                        pre_start_cost = max(0.0, pre_start_cost * (1.0 - ratio))
                        pre_start_units = max(0.0, pre_start_units - pt["units"])
                else:
                    txns_by_dt[pt["date"]].append(pt)

            units_bal = pre_start_units
            cost_bal = pre_start_cost

            # If active holding has units missing from pre-parsed txns, seed delta cleanly
            expected_end_units = float(live_h.quantity) if live_h else float(scheme.get("close") or 0.0)
            all_tx_net_units = pre_start_units + sum(
                (t["units"] if t["kind"] == "BUY" else (-t["units"] if t["kind"] == "SELL" else 0.0))
                for lst in txns_by_dt.values()
                for t in lst
            )
            unit_delta = expected_end_units - all_tx_net_units
            if unit_delta > 0.01:
                units_bal += unit_delta
                if live_h and live_h.average_price > 0:
                    cost_bal += unit_delta * float(live_h.average_price)

            for idx, dt_str in enumerate(all_dates):
                day_cf = 0.0
                for pt in txns_by_dt.get(dt_str, []):
                    if pt["kind"] == "BUY":
                        units_bal += pt["units"]
                        cost_bal += pt["amount"]
                        day_cf += pt["amount"]
                    elif pt["kind"] == "COST":
                        cost_bal += pt["amount"]
                        day_cf += pt["amount"]
                    elif pt["kind"] == "SELL":
                        if units_bal > 1e-8:
                            ratio = min(1.0, pt["units"] / units_bal)
                            cost_bal = max(0.0, cost_bal * (1.0 - ratio))
                            units_bal = max(0.0, units_bal - pt["units"])
                        day_cf -= pt["amount"]

                if units_bal <= 1e-4:
                    units_bal = 0.0
                    cost_bal = 0.0

                if units_bal <= 0.0 and abs(day_cf) <= 1e-4:
                    continue

                if idx == len(all_dates) - 1 and live_h is not None:
                    val_i = float(live_h.current_value_inr or 0.0)
                    inv_i = float(live_h.invested_value or cost_bal)
                else:
                    nav_i = float(daily_navs.get(dt_str) or fallback_nav)
                    val_i = (units_bal * nav_i) if nav_i > 0 else cost_bal
                    inv_i = cost_bal

                acc.add(dt_str, owner, src, cat8, inv_i, val_i, day_cf, 1 if units_bal > 0 else 0)

    # Anchor any live MF holdings not represented in CAS raw data
    for h in mf_live:
        if h.holding_id in matched_live_ids:
            continue
        owner = (h.owner or "Primary").strip()
        src = (h.source.value if hasattr(h.source, "value") else str(h.source)).upper()
        cat8 = map_to_strict_category(h)
        val = float(h.current_value_inr or 0.0)
        inv = float(h.invested_value or 0.0)
        for dt_str in all_dates:
            acc.add(dt_str, owner, src, cat8, inv, val, 0.0, 1)

    return {"schemes_processed": schemes_processed, "mode": "cas_plus_nav", "live_matched": len(matched_live_ids)}


def _reconstruct_nps(
    all_dates: Sequence[str],
    data_dir: Path,
    live_holdings: Sequence[CanonicalHolding],
    acc: _BucketAccumulator,
) -> Dict[str, Any]:
    """
    Reconstruct NPS Tier I & Tier II schemes across all_dates using nps_transactions.json,
    nps_baseline.json, and live NPS holdings, properly handling AMC cessations & scheme switches.
    """
    baseline_file = data_dir / "nps_baseline.json"
    tx_file = data_dir / "nps_transactions.json"
    if not baseline_file.exists() or not tx_file.exists():
        return {"schemes_processed": 0}

    baseline = json.loads(baseline_file.read_text(encoding="utf-8"))
    tx_store = json.loads(tx_file.read_text(encoding="utf-8"))
    nps_live = {
        h.holding_id: h
        for h in live_holdings
        if (h.source.value if hasattr(h.source, "value") else str(h.source)).upper() == "NPS"
    }

    all_dates_set = set(all_dates)
    switch_events: Dict[Tuple[str, str], Dict[str, Dict[str, Any]]] = defaultdict(
        lambda: defaultdict(lambda: {"out_by_cat": defaultdict(float), "in_total": 0.0, "seen": set()})
    )

    schemes = baseline.get("schemes") or []
    for s in schemes:
        code = str(s.get("scheme_code") or "").strip()
        tier = str(s.get("tier") or "I").strip()
        ac = str(s.get("asset_class") or "E").strip().upper()
        hid = f"NPS:{code}:T{tier}"
        live_h = nps_live.get(hid)
        owner = (live_h.owner if live_h else "Primary") or "Primary"
        cat8 = "India Equity" if ac == "E" else "Debt"

        raw_txns = list(tx_store.get(hid) or tx_store.get(code) or [])
        parsed: List[Dict[str, Any]] = []
        nav_by_scheme: Dict[str, Dict[str, float]] = defaultdict(dict)

        for t in raw_txns:
            dt_obj = _parse_date_flex(t.get("date"))
            if not dt_obj:
                continue
            dt_iso = dt_obj.isoformat()
            sc = str(t.get("scheme_code") or code).strip()
            desc = str(t.get("desc") or "").strip()
            desc_l = desc.lower()
            amt = float(t.get("amount") or 0.0)
            u = float(t.get("units") or 0.0)
            nav = float(t.get("nav") or 0.0)
            if nav > 0:
                nav_by_scheme[sc][dt_iso] = nav

            is_cessation = "transfer of funds from" in desc_l or "cessation" in desc_l
            is_pref_switch = ("preference change" in desc_l or "scheme change" in desc_l) and not is_cessation
            is_switch_or_internal = any(
                kw in desc_l
                for kw in ("preference change", "scheme change", "dormancy", "credit of units", "billing", "charge")
            ) or is_cessation

            if is_pref_switch:
                ev_bucket = switch_events[(owner, tier)][dt_iso]
                dedup_sig = (sc, round(u, 4), round(amt, 2), desc_l[:40])
                if dedup_sig not in ev_bucket["seen"]:
                    ev_bucket["seen"].add(dedup_sig)
                    if amt < -1e-2 and u < -1e-4:
                        ev_bucket["out_by_cat"][cat8] += abs(amt)
                    elif amt > 1e-2 and u > 1e-4:
                        ev_bucket["in_total"] += amt

            if is_switch_or_internal:
                cf_amt = 0.0
                inv_delta = 0.0
            else:
                # External contribution (>0) or external withdrawal (<0)
                cf_amt = amt
                inv_delta = amt

            parsed.append({
                "date": dt_iso,
                "scheme_code": sc,
                "units": u,
                "nav": nav,
                "amt": amt,
                "cf_amt": cf_amt,
                "inv_delta": inv_delta,
                "is_cessation": is_cessation,
                "is_pref_switch": is_pref_switch,
            })

        parsed.sort(key=lambda x: x["date"])

        # Add live / baseline terminal NAV point for the active scheme_code
        stmt_dt = _parse_date_flex(baseline.get("statement_date"))
        if stmt_dt and float(s.get("statement_nav") or 0.0) > 0:
            nav_by_scheme[code][stmt_dt.isoformat()] = float(s["statement_nav"])
        if live_h and live_h.current_price > 0:
            nav_by_scheme[code][all_dates[-1]] = float(live_h.current_price)

        interp_navs: Dict[str, Dict[str, float]] = {
            sc: _interpolate_sparse_navs(all_dates, pts)
            for sc, pts in nav_by_scheme.items()
        }

        # Replay pre-window & in-window transactions per active sub-scheme
        sub_units: Dict[str, float] = defaultdict(float)
        cost_bal = 0.0
        txns_by_dt: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        first_dt = all_dates[0]

        def _apply_nps_tx(pt: Dict[str, Any]) -> Tuple[float, float]:
            nonlocal cost_bal
            sc = pt["scheme_code"]
            if pt["is_cessation"]:
                # Clear legacy manager units on regulatory fund transfer (e.g. MAX -> UTI)
                for old_sc in list(sub_units.keys()):
                    if old_sc != sc:
                        sub_units[old_sc] = 0.0
            sub_units[sc] = max(0.0, sub_units[sc] + pt["units"])
            if pt["inv_delta"] >= 0:
                cost_bal += pt["inv_delta"]
            else:
                tot_u = sum(sub_units.values()) + abs(pt["units"])
                if tot_u > 1e-8:
                    ratio = min(1.0, abs(pt["units"]) / tot_u)
                    cost_bal = max(0.0, cost_bal * (1.0 - ratio))
            return pt["cf_amt"], 0.0

        for pt in parsed:
            if pt["date"] < first_dt:
                _apply_nps_tx(pt)
            else:
                txns_by_dt[pt["date"]].append(pt)

        # Compute post-window end units to anchor any baseline/override discrepancy
        sim_units = dict(sub_units)
        for lst in txns_by_dt.values():
            for pt in lst:
                if pt["is_cessation"]:
                    for old_sc in list(sim_units.keys()):
                        if old_sc != pt["scheme_code"]:
                            sim_units[old_sc] = 0.0
                sim_units[pt["scheme_code"]] = max(0.0, sim_units.get(pt["scheme_code"], 0.0) + pt["units"])

        target_end_units = float(live_h.quantity) if live_h else float(s.get("units") or 0.0)
        sim_total_units = sum(sim_units.values())
        unit_scale = (target_end_units / sim_total_units) if (sim_total_units > 0.01 and abs(target_end_units - sim_total_units) > 0.01) else 1.0

        transit_cost_days = 0
        for idx, dt_str in enumerate(all_dates):
            day_cf = 0.0
            day_had_switch_out = False
            day_had_inflow_units = False
            for pt in txns_by_dt.get(dt_str, []):
                cf_i, _ = _apply_nps_tx(pt)
                day_cf += cf_i
                if pt.get("is_pref_switch") and pt.get("units", 0.0) < 0:
                    day_had_switch_out = True
                if pt.get("units", 0.0) > 1e-4:
                    day_had_inflow_units = True

            active_val = 0.0
            active_u_tot = 0.0
            for sc, u_val in sub_units.items():
                if u_val > 1e-6:
                    active_u_tot += u_val * unit_scale
                    nav_map = interp_navs.get(sc) or interp_navs.get(code) or {}
                    nav_px = float(nav_map.get(dt_str) or s.get("statement_nav") or 0.0)
                    active_val += (u_val * unit_scale) * nav_px

            if day_had_inflow_units or active_u_tot > 1e-4:
                transit_cost_days = 0
            elif day_had_switch_out and cost_bal > 1.0:
                transit_cost_days = 21

            if active_u_tot <= 1e-4 and abs(day_cf) <= 1e-4:
                if transit_cost_days > 0 and cost_bal > 1.0:
                    acc.add(dt_str, owner, "NPS", cat8, cost_bal, 0.0, 0.0, 0)
                    transit_cost_days -= 1
                continue

            if idx == len(all_dates) - 1 and live_h is not None:
                active_val = float(live_h.current_value_inr or active_val)
                inv_out = float(live_h.invested_value or cost_bal)
            else:
                inv_out = float(s.get("allocated_cost") or cost_bal) if idx == len(all_dates) - 1 else cost_bal

            acc.add(dt_str, owner, "NPS", cat8, inv_out, active_val, day_cf, 1 if active_u_tot > 0 else 0)

    # Carry PFM/Scheme-Preference switch funds smoothly while in transit between redemption and allotment
    for (owner, tier), ev_by_dt in switch_events.items():
        all_ev_dates = sorted(set(all_dates) | set(ev_by_dt.keys()))
        transit_val_by_cat: Dict[str, float] = defaultdict(float)
        last_out_ord: Optional[int] = None

        for dt_str in all_ev_dates:
            dt_obj = _parse_date_flex(dt_str)
            cur_ord = dt_obj.toordinal() if dt_obj else 0
            ev = ev_by_dt.get(dt_str)
            if ev:
                for c8, out_amt in ev["out_by_cat"].items():
                    if out_amt > 0:
                        transit_val_by_cat[c8] += float(out_amt)
                        last_out_ord = cur_ord
                in_tot = float(ev.get("in_total") or 0.0)
                if in_tot > 0:
                    tot_tr = sum(transit_val_by_cat.values())
                    if tot_tr > 0:
                        rem = max(0.0, tot_tr - in_tot)
                        ratio = rem / tot_tr
                        for c8 in list(transit_val_by_cat.keys()):
                            transit_val_by_cat[c8] *= ratio
                        if rem < 100.0:
                            transit_val_by_cat.clear()

            # Expire stale transit residue after 21 days so partial historical statements never leak
            if last_out_ord is not None and (cur_ord - last_out_ord) > 21 and sum(transit_val_by_cat.values()) > 0:
                transit_val_by_cat.clear()

            if dt_str in all_dates_set:
                for c8, t_val in transit_val_by_cat.items():
                    if t_val > 1.0:
                        acc.add(dt_str, owner, "NPS", c8, 0.0, t_val, 0.0, 0)

    return {"schemes_processed": len(schemes)}


def _reconstruct_annual_retiral(
    all_dates: Sequence[str],
    source_name: str,
    details: Dict[str, Any],
    live_h: Optional[CanonicalHolding],
    contrib_field: str,
    acc: _BucketAccumulator,
    contrib_day: int = 28,
) -> None:
    """
    Shared daily reconstructor for annual+monthly retiral trusts (EPF & Superannuation)
    anchoring exact FY closing balances and monthly current-FY contributions.
    """
    if not details or not all_dates:
        return

    yearly = sorted(details.get("yearly_records") or [], key=lambda r: int(r.get("year_end") or 0))
    monthly_27 = details.get("current_fy_monthly") or []
    final_val = float(live_h.current_value_inr if live_h else (details.get("closing_balance") or 0.0))
    final_inv = float(live_h.invested_value if live_h else (details.get("total_invested") or 0.0))
    owner = (live_h.owner if live_h else "Primary") or "Primary"

    # Build sparse anchor balance points at each FY closing (31-Mar-YYYY)
    balance_anchors: Dict[str, float] = {}
    cf_by_date: Dict[str, float] = defaultdict(float)

    prev_cb = 0.0
    for rec in yearly:
        y1 = int(rec.get("year_start") or 2003)
        y2 = int(rec.get("year_end") or (y1 + 1))
        cb = float(rec.get("closing_balance") or 0.0)
        ob = float(rec.get("opening_balance") or prev_cb)
        if y1 > 0 and ob > 0:
            balance_anchors.setdefault(date(y1, 4, 1).isoformat(), ob)
        if cb > 0:
            balance_anchors[date(y2, 3, 31).isoformat()] = cb
            prev_cb = cb

        yr_contrib = float(rec.get(contrib_field) or 0.0)
        if yr_contrib > 0:
            # Spread FY contribution across 12 months inside the FY when in window
            m_amt = yr_contrib / 12.0
            for m_offset in range(12):
                mo = ((3 + m_offset) % 12) + 1
                yr = y1 if mo >= 4 else y2
                cf_by_date[date(yr, mo, contrib_day).isoformat()] += m_amt

    # Add current FY monthly contributions & terminal closing balance
    for mr in monthly_27:
        dt_obj = _parse_date_flex(mr.get("date"))
        amt = float(mr.get("contribution") if "contribution" in mr else mr.get("total_contribution") or 0.0)
        if dt_obj and amt > 0:
            cf_by_date[dt_obj.isoformat()] += amt

    balance_anchors[all_dates[-1]] = final_val

    daily_bal = _interpolate_sparse_navs(all_dates, balance_anchors)

    # Compute cumulative invested capital walking backwards from final_inv along cf_by_date
    total_window_cf = sum(cf for dt_s, cf in cf_by_date.items() if all_dates[0] < dt_s <= all_dates[-1])
    running_inv = max(0.0, final_inv - total_window_cf)

    for idx, dt_str in enumerate(all_dates):
        day_cf = cf_by_date.get(dt_str, 0.0) if idx > 0 else 0.0
        running_inv += day_cf
        val_i = final_val if idx == len(all_dates) - 1 else float(daily_bal.get(dt_str) or final_val)
        inv_i = final_inv if idx == len(all_dates) - 1 else running_inv
        acc.add(dt_str, owner, source_name, "Debt", inv_i, val_i, day_cf, 1)


def _reconstruct_ppf(
    all_dates: Sequence[str],
    data_dir: Path,
    live_holdings: Sequence[CanonicalHolding],
    acc: _BucketAccumulator,
) -> int:
    """Reconstruct daily SBI PPF balances per family member from passbook transactions."""
    ppf_live = {
        h.holding_id: h
        for h in live_holdings
        if (h.source.value if hasattr(h.source, "value") else str(h.source)).upper() == "PPF"
    }
    is_default_dir = data_dir.resolve() == (BASE_DIR / "data").resolve()
    if not (data_dir / "ppf").exists() and not ppf_live and not is_default_dir:
        return 0
    if not is_default_dir and not (data_dir / "ppf").exists():
        for h in ppf_live.values():
            owner = (h.owner or "Primary").strip()
            val = float(h.current_value_inr or 0.0)
            inv = float(h.invested_value or 0.0)
            for dt_str in all_dates:
                acc.add(dt_str, owner, "PPF", "Debt", inv, val, 0.0, 1)
        return len(ppf_live)

    try:
        from modules.connectors.ppf import PPFConnector
        conn = PPFConnector()
        if not conn.is_configured():
            return 0
        accounts_map = conn._load_all_accounts()
    except Exception as exc:
        logger.debug(f"[HistoryReconstructor] PPF reconstruction skipped: {exc}")
        return 0

    unique_accts = {k: v for k, v in accounts_map.items() if k.isdigit()}
    for acc_no, details in unique_accts.items():
        owner = details.get("owner") or "Primary"
        live_h = ppf_live.get(f"PPF:SBI:{acc_no}")
        final_val = float(live_h.current_value_inr if live_h else (details.get("closing_balance") or 0.0))
        final_inv = float(live_h.invested_value if live_h else (details.get("total_invested") or 0.0))

        parsed_ppf: List[Tuple[date, Dict[str, Any]]] = []
        for t in (details.get("transactions") or []):
            dt_obj = _parse_date_flex(t.get("date"))
            if dt_obj:
                parsed_ppf.append((dt_obj, t))
        parsed_ppf.sort(key=lambda pair: pair[0])

        bal_anchors: Dict[str, float] = {}
        cf_by_dt: Dict[str, float] = defaultdict(float)
        pre_inv = 0.0
        first_dt = all_dates[0]

        for dt_obj, t in parsed_ppf:
            dt_iso = dt_obj.isoformat()
            ttype = str(t.get("type") or "").upper()
            amt = float(t.get("amount") or 0.0)
            bal = float(t.get("balance") or 0.0)
            if bal > 0:
                bal_anchors[dt_iso] = bal
            if ttype == "DEPOSIT":
                if dt_iso < first_dt:
                    pre_inv += amt
                else:
                    cf_by_dt[dt_iso] += amt
            elif ttype == "WITHDRAWAL":
                if dt_iso < first_dt:
                    pre_inv = max(0.0, pre_inv - amt)
                else:
                    cf_by_dt[dt_iso] -= amt

        bal_anchors[all_dates[-1]] = final_val
        daily_bal = _interpolate_sparse_navs(all_dates, bal_anchors)

        tot_win_cf = sum(cf for d, cf in cf_by_dt.items() if first_dt < d <= all_dates[-1])
        running_inv = max(pre_inv, final_inv - tot_win_cf)

        for idx, dt_str in enumerate(all_dates):
            day_cf = cf_by_dt.get(dt_str, 0.0) if idx > 0 else 0.0
            running_inv += day_cf
            val_i = final_val if idx == len(all_dates) - 1 else float(daily_bal.get(dt_str) or final_val)
            inv_i = final_inv if idx == len(all_dates) - 1 else running_inv
            acc.add(dt_str, owner, "PPF", "Debt", inv_i, val_i, day_cf, 1)

    return len(unique_accts)


def _reconstruct_single_baseline_sources(
    all_dates: Sequence[str],
    data_dir: Path,
    live_holdings: Sequence[CanonicalHolding],
    store: HistoryStore,
    acc: _BucketAccumulator,
) -> int:
    """
    Smoothly reconstruct CASH, INSURANCE, and GRATUITY using manual_balance_audit checkpoints
    (when recorded) and connector baseline configurations without introducing artificial jumps.
    """
    is_default_dir = data_dir.resolve() == (BASE_DIR / "data").resolve()
    processed = 0
    specs = []
    for src_name, json_name, cls_path in (
        ("CASH", "cash_reserves.json", "modules.connectors.cash.CashConnector"),
        ("INSURANCE", "insurance.json", "modules.connectors.insurance.InsuranceConnector"),
        ("GRATUITY", "gratuity.json", "modules.connectors.gratuity.GratuityConnector"),
    ):
        live_h = next(
            (h for h in live_holdings if (h.source.value if hasattr(h.source, "value") else str(h.source)).upper() == src_name),
            None,
        )
        details: Dict[str, Any] = {}
        local_json = data_dir / json_name
        if local_json.exists():
            try:
                details = json.loads(local_json.read_text(encoding="utf-8"))
            except Exception:
                pass
        elif is_default_dir:
            try:
                mod_name, cls_name = cls_path.rsplit(".", 1)
                mod = __import__(mod_name, fromlist=[cls_name])
                conn = getattr(mod, cls_name)()
                if conn.is_configured():
                    details = conn.get_details()
            except Exception:
                pass
        if not live_h and not details:
            continue
        specs.append((src_name, details, live_h))

    for src_name, details, live_h in specs:
        processed += 1
        owner = (live_h.owner if live_h else "Primary") or "Primary"
        cat8 = map_to_strict_category(live_h) if live_h else ("Cash & Bank Balance" if src_name == "CASH" else "Debt")
        end_val = float(live_h.current_value_inr if live_h else (details.get("computed_current_value") or details.get("current_value") or details.get("baseline_amount") or 0.0))
        end_inv = float(live_h.invested_value if live_h else (details.get("computed_invested_value") or details.get("invested_amount") or details.get("invested_value") or end_val))

        audit_events = store.query_manual_balance_events(source=src_name)
        anchors: Dict[str, float] = {}
        inv_anchors: Dict[str, float] = {}

        base_dt = _parse_date_flex(details.get("baseline_date"))
        base_amt = float(details.get("baseline_amount") or end_val)
        rate = float(details.get("annual_rate") or 0.0)

        if base_dt and base_amt > 0:
            anchors[base_dt.isoformat()] = base_amt
            inv_anchors[base_dt.isoformat()] = float(details.get("invested_amount") or base_amt)
        for ev in audit_events:
            anchors[ev["event_date"]] = float(ev["current_value_inr"])
            inv_anchors[ev["event_date"]] = float(ev["invested_inr"])

        anchors[all_dates[-1]] = end_val
        inv_anchors[all_dates[-1]] = end_inv

        daily_val = _interpolate_sparse_navs(all_dates, anchors)
        daily_inv = _interpolate_sparse_navs(all_dates, inv_anchors)

        for idx, dt_str in enumerate(all_dates):
            if base_dt and dt_str > base_dt.isoformat() and rate > 0 and not audit_events:
                days = max(0, (_parse_date_flex(dt_str) - base_dt).days)
                val_i = base_amt * ((1.0 + (rate / 100.0) / 365.0) ** days)
            else:
                val_i = float(daily_val.get(dt_str) or end_val)
            inv_i = float(daily_inv.get(dt_str) or end_inv)
            if idx == len(all_dates) - 1:
                val_i = end_val
                inv_i = end_inv
            acc.add(dt_str, owner, src_name, cat8, inv_i, val_i, 0.0, 1)

    return processed


def _load_offline_part_b_holdings(data_dir: Path) -> List[CanonicalHolding]:
    """Load Part B holdings cleanly when a live portfolio isn't supplied."""
    holdings: List[CanonicalHolding] = []
    cams_cache = data_dir / "cams_holdings_cache.json"
    if cams_cache.exists():
        try:
            raw = json.loads(cams_cache.read_text(encoding="utf-8"))
            for item in raw.get("holdings", []):
                try:
                    holdings.append(CanonicalHolding(**item))
                except Exception:
                    pass
        except Exception:
            pass
    if not any((h.source.value if hasattr(h.source, "value") else str(h.source)) in ("CAMS", "KFINTECH") for h in holdings):
        try:
            from modules.connectors.cams_kfintech import CamsKfintechConnector
            c_conn = CamsKfintechConnector()
            if c_conn.is_configured():
                holdings.extend(c_conn.fetch_holdings())
        except Exception:
            pass

    for mod_path, cls_name in (
        ("modules.connectors.nps", "NPSConnector"),
        ("modules.connectors.epf", "EPFConnector"),
        ("modules.connectors.superannuation", "SuperannuationConnector"),
        ("modules.connectors.ppf", "PPFConnector"),
        ("modules.connectors.gratuity", "GratuityConnector"),
        ("modules.connectors.insurance", "InsuranceConnector"),
        ("modules.connectors.cash", "CashConnector"),
    ):
        try:
            mod = __import__(mod_path, fromlist=[cls_name])
            conn = getattr(mod, cls_name)()
            if conn.is_configured():
                holdings.extend(conn.fetch_holdings())
        except Exception as exc:
            logger.debug(f"[HistoryReconstructor] Offline load skipped for {cls_name}: {exc}")

    return holdings


def reconstruct_part_b_series(
    start_date: date = DEFAULT_PART_A_START,
    end_date: Optional[date] = None,
    live_holdings: Optional[Sequence[CanonicalHolding]] = None,
    data_dir: Optional[Path] = None,
    store: Optional[HistoryStore] = None,
    cams_raw_data: Optional[Dict[str, Any]] = None,
    mf_nav_fetcher: Optional[Callable[[str], Dict[str, float]]] = None,
    force_refresh_navs: bool = False,
) -> Dict[str, Any]:
    """
    Reconstruct historical daily valuations, invested cost, and external cash flows
    for Part B sources: Mutual Funds (active + closed), NPS, EPF, PPF, Superannuation,
    Cash, Insurance, and Gratuity.
    """
    d_dir = data_dir or (BASE_DIR / "data")
    end_dt = end_date or ist_today()
    if start_date > end_dt:
        start_date = end_dt

    all_dates: List[str] = []
    cur = start_date
    while cur <= end_dt:
        all_dates.append(cur.isoformat())
        cur += timedelta(days=1)

    target_store = store or get_history_store()
    holdings = list(live_holdings) if live_holdings is not None else _load_offline_part_b_holdings(d_dir)
    part_b_live = [
        h for h in holdings
        if (h.source.value if hasattr(h.source, "value") else str(h.source)).upper() in PART_B_SOURCES
    ]

    acc = _BucketAccumulator()

    is_default_dir = d_dir.resolve() == (BASE_DIR / "data").resolve()

    mf_info = _reconstruct_mutual_funds(
        all_dates=all_dates,
        live_holdings=part_b_live,
        acc=acc,
        cams_raw_data=cams_raw_data if cams_raw_data is not None else ({} if not is_default_dir else None),
        mf_nav_fetcher=mf_nav_fetcher,
        cache_dir=d_dir / "cache" / "history",
        force_refresh_navs=force_refresh_navs,
    )
    nps_info = _reconstruct_nps(all_dates, d_dir, part_b_live, acc)

    # EPF & Superannuation
    epf_live = next((h for h in part_b_live if h.source == BrokerSource.EPF), None)
    if is_default_dir or (d_dir / "provident_fund").exists():
        try:
            from modules.connectors.epf import EPFConnector
            epf_conn = EPFConnector()
            if epf_conn.is_configured():
                _reconstruct_annual_retiral(
                    all_dates, "EPF", epf_conn.get_details(), epf_live, "total_year_contribution", acc, contrib_day=28
                )
        except Exception as exc:
            logger.debug(f"[HistoryReconstructor] EPF reconstruction skipped: {exc}")
    elif epf_live is not None:
        for dt_str in all_dates:
            acc.add(dt_str, epf_live.owner or "Primary", "EPF", "Debt", float(epf_live.invested_value or 0.0), float(epf_live.current_value_inr or 0.0), 0.0, 1)

    saf_live = next((h for h in part_b_live if h.source == BrokerSource.SUPERANNUATION), None)
    if is_default_dir or (d_dir / "superannuation").exists():
        try:
            from modules.connectors.superannuation import SuperannuationConnector
            saf_conn = SuperannuationConnector()
            if saf_conn.is_configured():
                _reconstruct_annual_retiral(
                    all_dates, "SUPERANNUATION", saf_conn.get_details(), saf_live, "contribution", acc, contrib_day=25
                )
        except Exception as exc:
            logger.debug(f"[HistoryReconstructor] SAF reconstruction skipped: {exc}")
    elif saf_live is not None:
        for dt_str in all_dates:
            acc.add(dt_str, saf_live.owner or "Primary", "SUPERANNUATION", "Debt", float(saf_live.invested_value or 0.0), float(saf_live.current_value_inr or 0.0), 0.0, 1)

    ppf_count = _reconstruct_ppf(all_dates, d_dir, part_b_live, acc)
    fixed_count = _reconstruct_single_baseline_sources(all_dates, d_dir, part_b_live, target_store, acc)

    rows = acc.to_sorted_rows()
    today_str = all_dates[-1] if all_dates else end_dt.isoformat()
    reconstructed_today_inr = round(sum(r["current_value_inr"] for r in rows if r["snapshot_date"] == today_str), 2)
    live_today_inr = round(sum(float(h.current_value_inr or 0.0) for h in part_b_live), 2)

    return {
        "rows": rows,
        "reconciliation": {
            "start_date": all_dates[0] if all_dates else None,
            "end_date": today_str,
            "days_count": len(all_dates),
            "mf": mf_info,
            "nps": nps_info,
            "ppf_accounts": ppf_count,
            "single_baseline_sources": fixed_count,
            "reconstructed_today_inr": reconstructed_today_inr,
            "live_today_inr": live_today_inr,
            "delta_inr": round(reconstructed_today_inr - live_today_inr, 2),
        },
    }


def run_full_backfill(
    store: Optional[HistoryStore] = None,
    portfolio: Optional[Any] = None,
    start_date: date = DEFAULT_PART_A_START,
    end_date: Optional[date] = None,
    data_dir: Optional[Path] = None,
    force_refresh_prices: bool = False,
) -> Dict[str, Any]:
    """
    Execute end-to-end Part A + Part B historical reconstruction and persist
    RECONSTRUCTED rows into HistoryStore (without overwriting LIVE_SNAPSHOT dates).
    """
    target_store = store or get_history_store()
    d_dir = data_dir or (BASE_DIR / "data")
    end_dt = end_date or ist_today()

    live_holdings = list(portfolio.holdings) if (portfolio is not None and getattr(portfolio, "holdings", None)) else None
    part_a_holdings = live_holdings if live_holdings is not None else _load_offline_live_holdings(d_dir)
    part_b_holdings = live_holdings if live_holdings is not None else _load_offline_part_b_holdings(d_dir)

    part_a_res = reconstruct_part_a_series(
        start_date=start_date,
        end_date=end_dt,
        live_holdings=part_a_holdings,
        data_dir=d_dir,
        force_refresh_prices=force_refresh_prices,
    )
    part_b_res = reconstruct_part_b_series(
        start_date=start_date,
        end_date=end_dt,
        live_holdings=part_b_holdings,
        data_dir=d_dir,
        store=target_store,
        force_refresh_navs=force_refresh_prices,
    )

    acc = _BucketAccumulator()
    acc.extend_rows(part_a_res["rows"])
    acc.extend_rows(part_b_res["rows"])
    merged_rows = acc.to_sorted_rows()

    write_stats = target_store.upsert_reconstructed_rows(
        merged_rows,
        notes=f"Full Part A+B backfill ({start_date.isoformat()}..{end_dt.isoformat()})",
    )

    today_str = end_dt.isoformat()
    rec_today = round(sum(r["current_value_inr"] for r in merged_rows if r["snapshot_date"] == today_str), 2)
    live_today = round(
        part_a_res["reconciliation"]["live_today_inr"] + part_b_res["reconciliation"]["live_today_inr"],
        2,
    )

    return {
        "status": "success",
        "start_date": start_date.isoformat(),
        "end_date": end_dt.isoformat(),
        "rows_written": write_stats["rows_written"],
        "live_dates_skipped": write_stats["live_dates_skipped"],
        "total_reconstructed_today_inr": rec_today,
        "total_live_today_inr": live_today,
        "total_delta_inr": round(rec_today - live_today, 2),
        "part_a": part_a_res["reconciliation"],
        "part_b": part_b_res["reconciliation"],
    }

