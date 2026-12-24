import os
import time
import json
import xml.etree.ElementTree as ET
from datetime import datetime, date, timezone, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info
import httpx

from modules.config import settings
from modules.models import CanonicalHolding, AssetClass, BrokerSource, finite_float
from modules.connectors.base import BaseBrokerConnector

IST = timezone(timedelta(hours=5, minutes=30))

PAASA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "paasa"
STATEMENT_FILE = PAASA_DIR / "statement.xml"
SYNC_STATE_FILE = PAASA_DIR / "sync_state.json"

KNOWN_UCITS_CURRENCIES = {
    "LGQM": "EUR",
    "XMKA": "EUR",
    "IART": "GBP",
    "LGAG": "GBP",
    "XMLA": "GBP",
    "XUSE": "GBP",
}


def get_next_paasa_sync_delta_seconds(now_ist: Optional[datetime] = None) -> float:
    """
    Computes seconds remaining until the next scheduled IBKR Flex Statement sync milestone (05:32 AM IST).
    Adds a 2-minute buffer past 05:30 AM to allow IBKR overnight batch closure.
    """
    if now_ist is None:
        now_ist = datetime.now(timezone.utc).astimezone(IST)
    targets = [
        now_ist.replace(hour=5, minute=32, second=0, microsecond=0),
        (now_ist + timedelta(days=1)).replace(hour=5, minute=32, second=0, microsecond=0),
    ]
    future_targets = [t for t in targets if t > now_ist]
    next_target = min(future_targets)
    return (next_target - now_ist).total_seconds()


def _trade_dedup_key(trade_el: ET.Element) -> str:
    """Return a stable identifier to deduplicate IBKR <Trade> elements across Flex statements."""
    for attr in ("transactionID", "ibExecID", "tradeID"):
        val = (trade_el.get(attr) or "").strip()
        if val:
            return f"{attr}:{val}"
    return (
        f"fallback:{trade_el.get('symbol', '')}|{trade_el.get('dateTime', '')}|"
        f"{trade_el.get('buySell', '')}|{trade_el.get('quantity', '')}|{trade_el.get('tradePrice', '')}"
    )


def _has_unexpected_empty_positions(xml_text: str, existing_statement: Optional[Path]) -> bool:
    """Return True when incoming Flex XML has zero OpenPositions while existing cached XML has >= 1."""
    try:
        new_root = ET.fromstring(xml_text)
        if new_root.findall(".//OpenPosition"):
            return False
        if existing_statement and existing_statement.exists():
            prev_root = ET.parse(existing_statement).getroot()
            return bool(prev_root.findall(".//OpenPosition"))
    except Exception as exc:
        logger.debug(f"[Paasa/IBKR] Could not inspect OpenPositions count: {exc}")
    return False


def _merge_historical_trades(
    xml_text: str,
    paasa_dir: Path,
    existing_statement: Optional[Path] = None,
) -> str:
    """
    Merge historical <Trade> entries from legacy_trades_*.xml archives and any prior cached
    statement.xml into incoming Flex XML so account migrations or rolling 365-day windows
    never discard FIFO lot dates or XIRR history.
    """
    try:
        new_root = ET.fromstring(xml_text)
    except Exception as exc:
        logger.warning(f"[Paasa/IBKR] Failed parsing Flex XML for trade merge; keeping raw XML: {exc}")
        return xml_text

    fs = new_root.find(".//FlexStatement")
    if fs is None:
        return xml_text

    trades_el = fs.find("Trades")
    if trades_el is None:
        trades_el = ET.SubElement(fs, "Trades")

    seen_keys = {_trade_dedup_key(t) for t in trades_el.findall("Trade")}

    sources: List[Path] = sorted(paasa_dir.glob("legacy_trades_*.xml")) if paasa_dir.exists() else []
    if existing_statement and existing_statement.exists():
        sources.append(existing_statement)

    appended = 0
    for src_path in sources:
        try:
            src_root = ET.parse(src_path).getroot()
        except Exception as exc:
            logger.debug(f"[Paasa/IBKR] Skipping unreadable trade archive {src_path.name}: {exc}")
            continue
        for t in src_root.findall(".//Trade"):
            key = _trade_dedup_key(t)
            if key not in seen_keys:
                seen_keys.add(key)
                trades_el.append(t)
                appended += 1

    if appended > 0:
        all_trades = list(trades_el.findall("Trade"))
        all_trades.sort(key=lambda t: t.get("dateTime", ""))
        for child in list(trades_el):
            trades_el.remove(child)
        for t in all_trades:
            trades_el.append(t)
        logger.info(
            f"[Paasa/IBKR] Preserved {appended} historical trades across migration/rolling window (total trades: {len(all_trades)})."
        )

    return ET.tostring(new_root, encoding="unicode")


class PaasaConnector(BaseBrokerConnector):
    """
    Connector for Paasa International Holdings (underlying Interactive Brokers - IBKR).
    Ingests live positions and historical trade executions via the IBKR Flex Web Service.
    Supports multi-currency holdings: GBP (£), EUR (€), and USD ($), with live Forex rates.
    """

    def __init__(
        self,
        *,
        paasa_dir: Optional[Path] = None,
        credentials: Optional[Dict[str, Any]] = None,
        tenant_id: Optional[str] = None,
        owner: str = "Primary",
    ):
        super().__init__(source=BrokerSource.PAASA)
        self.tenant_id = tenant_id
        self.owner = owner or "Primary"
        self.paasa_dir: Path = paasa_dir or (
            settings.get_tenant_dir(tenant_id, "paasa") if tenant_id else PAASA_DIR
        )
        self.statement_file: Path = self.paasa_dir / "statement.xml"
        self.sync_state_file: Path = self.paasa_dir / "sync_state.json"
        if credentials is not None or tenant_id is not None:
            creds = credentials or {}
            self.base_url = str(
                creds.get("flex_base_url") or "https://ndcdyn.interactivebrokers.com/Universal/servlet"
            ).rstrip("/")
            self.token = str(creds.get("flex_token") or "")
            self.query_id = str(creds.get("flex_query_id") or "")
        else:
            self.base_url = os.getenv("IBKR_FLEX_BASE_URL", "https://ndcdyn.interactivebrokers.com/Universal/servlet").rstrip("/")
            self.token = os.getenv("IBKR_FLEX_TOKEN", "")
            self.query_id = os.getenv("IBKR_FLEX_QUERY_ID", "")
        self.cached_holdings: List[CanonicalHolding] = []
        self.cached_details: Optional[Dict[str, Any]] = None
        self._cached_forex_rates: Optional[Dict[str, float]] = None
        self._forex_cache_time: float = 0
        self._cached_live_quotes: Optional[Dict[str, Any]] = None
        self._live_quotes_time: float = 0
        self._holdings_cache_time: float = 0
        self._last_flex_sync_time: float = 0
        self.last_sync_status: str = "idle"
        self.last_sync_message: str = ""

    def is_configured(self) -> bool:
        """Returns True if IBKR Flex credentials or a local statement.xml exist."""
        return (bool(self.token) and bool(self.query_id)) or self.statement_file.exists()

    def get_forex_rates(self, force_reload: bool = False) -> Dict[str, float]:
        """
        Fetch live exchange rates for USD, GBP, and EUR against INR and USD.
        Cached for 1 hour with resilient fallbacks.
        """
        now = time.time()
        if not force_reload and self._cached_forex_rates and (now - self._forex_cache_time < 3600):
            return self._cached_forex_rates

        rates = {
            "USD_INR": 94.95,
            "GBP_INR": 126.90,
            "EUR_INR": 106.65,
            "GBP_USD": 1.3408,
            "EUR_USD": 1.1780,
            "USD_USD": 1.0,
        }
        try:
            url = "https://open.er-api.com/v6/latest/USD"
            resp = httpx.get(url, timeout=4.0)
            if resp.status_code == 200:
                data = resp.json().get("rates", {})
                usd_inr = float(data.get("INR", 94.95))
                usd_gbp = float(data.get("GBP", 0.748))
                usd_eur = float(data.get("EUR", 0.890))
                rates["USD_INR"] = usd_inr
                rates["GBP_INR"] = usd_inr / usd_gbp if usd_gbp > 0 else 126.90
                rates["EUR_INR"] = usd_inr / usd_eur if usd_eur > 0 else 106.65
                rates["GBP_USD"] = 1.0 / usd_gbp if usd_gbp > 0 else 1.3408
                rates["EUR_USD"] = 1.0 / usd_eur if usd_eur > 0 else 1.1780
                self._cached_forex_rates = rates
                self._forex_cache_time = now
                return rates
        except Exception as e:
            logger.warning(f"[Paasa/IBKR] Failed to fetch live forex rates: {e}")

        self._cached_forex_rates = rates
        self._forex_cache_time = now
        return rates

    def get_forex_rate(self, currency: str = "USD") -> float:
        """Rate converting given currency to INR."""
        rates = self.get_forex_rates()
        curr_u = (currency or "USD").upper()
        if curr_u == "GBP":
            return rates.get("GBP_INR", 126.90)
        elif curr_u == "EUR":
            return rates.get("EUR_INR", 106.65)
        return rates.get("USD_INR", 94.95)

    def get_fx_to_usd(self, currency: str = "USD") -> float:
        """Rate converting given currency to USD."""
        rates = self.get_forex_rates()
        curr_u = (currency or "USD").upper()
        if curr_u == "GBP":
            return rates.get("GBP_USD", 1.3408)
        elif curr_u == "EUR":
            return rates.get("EUR_USD", 1.1780)
        return 1.0

    def _load_sync_state(self) -> Dict[str, Any]:
        if self.sync_state_file.exists():
            try:
                with open(self.sync_state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_sync_state(self, state: Dict[str, Any]):
        try:
            self.paasa_dir.mkdir(parents=True, exist_ok=True)
            with open(self.sync_state_file, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            logger.debug(f"[Paasa/IBKR] Failed to save sync state: {e}")

    def sync_flex_statement(self, force: bool = False) -> bool:
        """
        Polls the IBKR Flex Web Service and updates data/paasa/statement.xml.
        Enforces persistent throttling and cooldown safeguards to permanently prevent
        IBKR token lockout (ErrorCode 1018 / 1001 / 'Too many requests').
        """
        now = time.time()
        state = self._load_sync_state()

        cooldown_until = state.get("cooldown_until", 0)
        last_attempt = state.get("last_attempt_timestamp", 0)

        # 1. If active cooldown/lockout is in effect, avoid sending network requests to IBKR
        if now < cooldown_until:
            wait_mins = max(1, int((cooldown_until - now) / 60))
            self.last_sync_status = "rate_limited"
            self.last_sync_message = f"IBKR token cooldown active ({wait_mins}m remaining). Using latest cached statement."
            logger.info(f"[Paasa/IBKR] {self.last_sync_message}")
            return STATEMENT_FILE.exists()

        # 2. If statement.xml already exists, throttle requests (minimum 30m for force, 4h normally)
        min_gap = 1800 if force else 14400
        if STATEMENT_FILE.exists() and (now - last_attempt < min_gap):
            mins_ago = int((now - last_attempt) / 60)
            self.last_sync_status = state.get("last_status", "cached")
            self.last_sync_message = state.get("last_message", f"Cached statement active (synced {mins_ago}m ago). Live quotes active.")
            logger.debug(f"[Paasa/IBKR] {self.last_sync_message}")
            return True

        if not self.token or not self.query_id:
            logger.warning("[Paasa/IBKR] Missing IBKR_FLEX_TOKEN or IBKR_FLEX_QUERY_ID in .env")
            return STATEMENT_FILE.exists()

        try:
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
            send_url = f"{self.base_url}/FlexStatementService.SendRequest?t={self.token}&q={self.query_id}&v=3"
            logger.info(f"[Paasa/IBKR] Requesting fresh statement for Query {self.query_id}...")

            # Mark attempt immediately to prevent concurrent rapid requests
            state["last_attempt_timestamp"] = now
            self._save_sync_state(state)

            r1 = httpx.get(send_url, headers=headers, timeout=15.0)

            if r1.status_code != 200 or "<ReferenceCode>" not in r1.text:
                err_code = None
                err_msg = ""
                try:
                    root_err = ET.fromstring(r1.text)
                    err_code = root_err.findtext(".//ErrorCode")
                    err_msg = root_err.findtext(".//ErrorMessage") or ""
                except Exception:
                    pass

                # If rate-limited or statement not ready, enforce 45-minute lockout cooldown
                if err_code in ("1018", "1001", "1012") or "Too many" in err_msg or "could not be generated" in err_msg:
                    state["last_status"] = "rate_limited"
                    state["last_message"] = err_msg or f"IBKR rate limit / cooldown active (Code {err_code})."
                    state["cooldown_until"] = now + 2700  # 45 minutes lockout
                    self._save_sync_state(state)
                    self.last_sync_status = "rate_limited"
                    self.last_sync_message = state["last_message"]
                    logger.warning(f"[Paasa/IBKR] {self.last_sync_message} Entering 45-min cooldown; proceeding with latest cached statement.")
                else:
                    state["last_status"] = "error"
                    state["last_message"] = err_msg or f"HTTP {r1.status_code}"
                    state["cooldown_until"] = now + 900  # 15 minutes backoff on error
                    self._save_sync_state(state)
                    self.last_sync_status = "error"
                    self.last_sync_message = state["last_message"]
                    logger.error(f"[Paasa/IBKR] SendRequest failed (HTTP {r1.status_code}): {r1.text[:200]}")
                return STATEMENT_FILE.exists()

            root1 = ET.fromstring(r1.text)
            ref_code = root1.findtext(".//ReferenceCode")
            if not ref_code:
                return STATEMENT_FILE.exists()

            get_url = f"{self.base_url}/FlexStatementService.GetStatement?q={ref_code}&t={self.token}&v=3"

            # Poll for statement generation (up to 5 attempts with 2s backoff)
            for attempt in range(5):
                time.sleep(2)
                r2 = httpx.get(get_url, headers=headers, timeout=30.0)
                if r2.status_code == 200:
                    if "<ErrorCode>1019</ErrorCode>" in r2.text:
                        continue
                    if "<FlexStatement" in r2.text:
                        if _has_unexpected_empty_positions(r2.text, self.statement_file):
                            msg = "Downloaded Flex statement contained 0 OpenPositions; preserved existing cached statement.xml."
                            logger.warning(f"[Paasa/IBKR] {msg}")
                            state["last_status"] = "empty_statement"
                            state["last_message"] = msg
                            state["cooldown_until"] = now + 900
                            self._save_sync_state(state)
                            self.last_sync_status = "empty_statement"
                            self.last_sync_message = msg
                            return self.statement_file.exists()

                        merged_xml = _merge_historical_trades(r2.text, self.paasa_dir, self.statement_file)
                        self.paasa_dir.mkdir(parents=True, exist_ok=True)
                        with open(self.statement_file, "w", encoding="utf-8") as f:
                            f.write(merged_xml)
                        state["last_status"] = "success"
                        state["last_message"] = "Fresh statement downloaded from IBKR."
                        state["last_success_timestamp"] = now
                        state["cooldown_until"] = 0
                        self._save_sync_state(state)
                        self._last_flex_sync_time = now
                        self.last_sync_status = "success"
                        self.last_sync_message = state["last_message"]
                        logger.success(f"[Paasa/IBKR] Saved live IBKR statement ({len(merged_xml)} bytes) to {STATEMENT_FILE.name}")
                        return True

            logger.warning("[Paasa/IBKR] Timeout waiting for IBKR statement generation.")
            state["last_status"] = "timeout"
            state["last_message"] = "IBKR statement generation timed out. Proceeding with latest local statement."
            state["cooldown_until"] = now + 1800  # 30 mins backoff on timeout
            self._save_sync_state(state)
            self.last_sync_status = "timeout"
            self.last_sync_message = state["last_message"]
            return STATEMENT_FILE.exists()

        except Exception as e:
            logger.error(f"[Paasa/IBKR] Error fetching Flex Statement: {e}")
            state["last_status"] = "error"
            state["last_message"] = str(e)
            state["cooldown_until"] = now + 900
            self._save_sync_state(state)
            self.last_sync_status = "error"
            self.last_sync_message = str(e)
            return STATEMENT_FILE.exists()

    def fetch_live_quotes(self, symbols: List[str], force_reload: bool = False) -> Dict[str, Any]:
        """
        Fetches live market quotes for London & European UCITS ETFs.
        Normalizes pence (GBp) to Pounds (GBP) by dividing by 100.
        Cached for 2 minutes to keep UI snappy.
        """
        now = time.time()
        if not force_reload and self._cached_live_quotes and (now - self._live_quotes_time < 120):
            return self._cached_live_quotes

        quotes: Dict[str, float] = {}
        try:
            import yfinance as yf
            from concurrent.futures import ThreadPoolExecutor, as_completed

            # Map symbols to their Yahoo Finance tickers
            sym_to_ticker = {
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

            def _fetch_single(sym: str):
                ticker = sym_to_ticker.get(sym, f"{sym}.L")
                try:
                    t = yf.Ticker(ticker)
                    fi = t.fast_info
                    live_price = finite_float(getattr(fi, "last_price", None), positive=True)
                    prev_close = finite_float(getattr(fi, "previous_close", None), positive=True)
                    if prev_close is None:
                        prev_close = finite_float(getattr(fi, "regular_market_previous_close", None), positive=True)
                    yf_curr = (getattr(fi, "currency", "") or "").strip()
                    if live_price is not None:
                        # Normalize GBp (pence) to GBP
                        if yf_curr == "GBp" or (yf_curr == "GBP" and live_price > 500):
                            live_price = live_price / 100.0
                            if prev_close is not None:
                                prev_close = prev_close / 100.0
                        return sym, {
                            "price": round(live_price, 4),
                            "prev_close": round(prev_close, 4) if prev_close is not None else None
                        }
                except Exception as ex:
                    logger.debug(f"[Paasa] Failed quote for {ticker}: {ex}")
                return sym, None

            with ThreadPoolExecutor(max_workers=8) as executor:
                futures = [executor.submit(_fetch_single, sym) for sym in symbols]
                for fut in as_completed(futures):
                    sym, res = fut.result()
                    if res:
                        quotes[sym] = res

            self._cached_live_quotes = quotes
            self._live_quotes_time = now
            return quotes

        except Exception as e:
            logger.error(f"[Paasa/IBKR] Live quote fetch failed: {e}")
            return quotes

    def fetch_holdings(self, force_reload: bool = False) -> List[CanonicalHolding]:
        """
        Parses OpenPositions from IBKR statement.xml and enriches with multi-currency
        handling (GBP, EUR, USD), live quotes, and INR conversions.
        """
        if self.cached_holdings and not force_reload and (time.time() - self._holdings_cache_time < 120):
            return self.cached_holdings

        # Only query IBKR Flex Web Service if local statement.xml does not exist at all
        if not self.statement_file.exists():
            self.sync_flex_statement(force=True)

        if not self.statement_file.exists():
            self.last_status = "disconnected"
            return []

        try:
            tree = ET.parse(self.statement_file)
            root = tree.getroot()

            stmt_elem = root.find(".//FlexStatement")
            account_id = stmt_elem.get("accountId", "") if stmt_elem is not None else ""
            stmt_date_raw = stmt_elem.get("toDate") if stmt_elem is not None else ""
            try:
                stmt_dt = datetime.strptime(stmt_date_raw, "%Y%m%d").strftime("%d-%b-%Y")
            except Exception:
                stmt_dt = datetime.now().strftime("%d-%b-%Y")

            # Build map of symbol -> currency from trades in statement
            sym_curr_map: Dict[str, str] = {}
            for t in root.findall(".//Trade"):
                s = (t.get("symbol") or "").strip().upper()
                c = (t.get("currency") or "").strip().upper()
                if s and c and s not in sym_curr_map:
                    sym_curr_map[s] = c

            holdings: List[CanonicalHolding] = []

            # 1. Open UCITS Positions
            pos_elems = root.findall(".//OpenPosition")
            symbols = [p.get("symbol", "").strip() for p in pos_elems if p.get("symbol")]

            # Fetch live quotes and refresh forex if forced
            if force_reload:
                self.get_forex_rates(force_reload=True)
            live_quotes = self.fetch_live_quotes(symbols, force_reload=force_reload)

            for p in pos_elems:
                sym = p.get("symbol", "").strip()
                if not sym:
                    continue
                desc = p.get("description", sym)
                isin = p.get("isin", "")
                qty = float(p.get("position", 0.0))
                mark_price = float(p.get("markPrice", 0.0))
                cost_basis_price = float(p.get("costBasisPrice", 0.0))

                # Determine native currency
                curr = sym_curr_map.get(sym.upper()) or KNOWN_UCITS_CURRENCIES.get(sym.upper(), "USD")
                forex_to_inr = self.get_forex_rate(curr)
                fx_to_usd = self.get_fx_to_usd(curr)

                # Use live quote if it matches mark_price reasonably
                effective_price = mark_price
                prev_close = None
                if sym in live_quotes:
                    q_entry = live_quotes[sym]
                    if isinstance(q_entry, dict):
                        lp = finite_float(q_entry.get("price"), positive=True)
                        pc = finite_float(q_entry.get("prev_close"), positive=True)
                        if lp is not None and mark_price > 0 and abs(lp - mark_price) / mark_price < 0.25:
                            effective_price = lp
                            prev_close = pc
                    else:
                        lp = finite_float(q_entry, positive=True)
                        if lp is not None and mark_price > 0 and abs(lp - mark_price) / mark_price < 0.25:
                            effective_price = lp

                day_change = round(effective_price - prev_close, 4) if prev_close is not None else None
                day_change_pct = round(((effective_price - prev_close) / prev_close * 100.0), 2) if prev_close is not None else None

                # Native amounts
                invested_native = round(qty * cost_basis_price, 2)
                current_val_native = round(qty * effective_price, 2)
                overall_pnl_native = round(current_val_native - invested_native, 2)
                pnl_pct = round((overall_pnl_native / invested_native * 100.0) if invested_native > 0 else 0.0, 2)

                # INR conversion using native currency rate
                invested_inr = round(invested_native * forex_to_inr, 2)
                current_val_inr = round(current_val_native * forex_to_inr, 2)
                unrealized_pnl_inr = round(current_val_inr - invested_inr, 2)

                # USD equivalent for global cross-currency aggregation
                invested_usd = round(invested_native * fx_to_usd, 2)
                current_val_usd = round(current_val_native * fx_to_usd, 2)
                overall_pnl_usd = round(overall_pnl_native * fx_to_usd, 2)

                holding = CanonicalHolding(
                    holding_id=f"PAASA:{sym}:{isin or 'UCITS'}",
                    source=BrokerSource.PAASA,
                    source_account=f"Paasa UCITS (IBKR #{account_id})" if account_id else "Paasa UCITS (IBKR)",
                    owner=self.owner,
                    asset_class=AssetClass.ETF,
                    symbol=sym,
                    isin=isin,
                    name=desc,
                    quantity=qty,
                    average_price=cost_basis_price,
                    currency=curr,
                    current_price=effective_price,
                    previous_close=prev_close,
                    day_change=day_change,
                    day_change_percentage=day_change_pct,
                    invested_value=invested_inr,
                    current_value=current_val_native,
                    unrealized_pnl=unrealized_pnl_inr,
                    pnl_percentage=pnl_pct,
                    forex_rate=forex_to_inr,
                    current_value_inr=current_val_inr,
                    invested_value_usd=invested_usd,
                    current_value_usd=current_val_usd,
                    unrealized_pnl_usd=overall_pnl_usd,
                    amc="Interactive Brokers (Paasa)",
                    sub_category="International UCITS ETF (Paasa / IBKR)",
                    xirr_percentage=None,
                    statement_quantity=qty,
                    is_quantity_overridden=False,
                    nav_date=stmt_dt,
                    total_payout_inr=0.0,
                )
                holdings.append(holding)

            # 2. Cash Report (Multi-currency wallet: USD, GBP, EUR, with BASE_SUMMARY fallback)
            cash_elems = root.findall(".//CashReportCurrency")
            cash_by_curr: Dict[str, float] = {}
            base_summary_usd = 0.0
            for c in cash_elems:
                ccy = str(c.get("currency") or "").strip().upper()
                try:
                    amt = float(c.get("endingCash", 0.0))
                except Exception:
                    continue
                if ccy == "BASE_SUMMARY":
                    base_summary_usd = amt
                elif ccy:
                    cash_by_curr[ccy] = amt

            usd_forex = self.get_forex_rate("USD")
            positive_ccy = {k: v for k, v in cash_by_curr.items() if v > 0.005}
            if positive_ccy:
                usd_cash = sum(v * self.get_fx_to_usd(k) for k, v in cash_by_curr.items() if v > 0)
                cash_inr = round(sum(v * self.get_forex_rate(k) for k, v in cash_by_curr.items() if v > 0), 2)
                fmt_parts = []
                sym_map = {"USD": "$", "GBP": "£", "EUR": "€"}
                for k, v in sorted(positive_ccy.items()):
                    fmt_parts.append(f"{sym_map.get(k, '')}{v:.2f} {k}")
                cash_breakdown_label = " + ".join(fmt_parts)
            elif base_summary_usd > 0.005:
                usd_cash = base_summary_usd
                cash_inr = round(usd_cash * usd_forex, 2)
                cash_breakdown_label = "Liquid USD"
            else:
                usd_cash = sum(v * self.get_fx_to_usd(k) for k, v in cash_by_curr.items() if v > 0)
                cash_inr = round(usd_cash * usd_forex, 2)
                cash_breakdown_label = "Liquid USD"

            if round(usd_cash, 2) > 0:
                cash_holding = CanonicalHolding(
                    holding_id=f"PAASA:USD_WALLET:CASH",
                    source=BrokerSource.PAASA,
                    source_account=f"Paasa USD Cash (IBKR #{account_id})" if account_id else "Paasa USD Cash",
                    owner=self.owner,
                    asset_class=AssetClass.DEBT,
                    symbol="PAASA_USD_WALLET",
                    isin=None,
                    name="Paasa IBKR Cash Wallet",
                    quantity=round(usd_cash, 2),
                    average_price=1.0,
                    currency="USD",
                    current_price=1.0,
                    invested_value=cash_inr,
                    current_value=round(usd_cash, 2),
                    unrealized_pnl=0.0,
                    pnl_percentage=0.0,
                    forex_rate=usd_forex,
                    current_value_inr=cash_inr,
                    invested_value_usd=round(usd_cash, 2),
                    current_value_usd=round(usd_cash, 2),
                    unrealized_pnl_usd=0.0,
                    amc="Interactive Brokers (Paasa)",
                    sub_category=f"Cash & Liquid Reserves ({cash_breakdown_label})",
                    xirr_percentage=None,
                    statement_quantity=round(usd_cash, 2),
                    is_quantity_overridden=False,
                    nav_date=stmt_dt,
                    total_payout_inr=0.0,
                )
                holdings.append(cash_holding)

            self.cached_holdings = holdings
            self._holdings_cache_time = time.time()
            self.cached_details = None  # Ensure get_details regenerates fresh summary
            self.last_holdings_count = len(holdings)
            self.last_status = "connected"
            self.last_error = None
            self.statement_date = stmt_date_raw or datetime.now().strftime("%Y-%m-%d")
            self.last_synced_at = datetime.utcnow().isoformat()
            return holdings

        except Exception as e:
            logger.error(f"[Paasa/IBKR] Failed to parse holdings: {e}")
            self.last_status = "error"
            self.last_error = str(e)
            return []

    def get_details(self, force_reload: bool = False) -> Dict[str, Any]:
        """Provides high-level portfolio overview, cash, multi-currency stats, and IBKR account info."""
        if force_reload:
            self.cached_details = None
            self.cached_holdings = []
            self._holdings_cache_time = 0

        if self.cached_details and not force_reload:
            return self.cached_details

        holdings = self.fetch_holdings(force_reload=force_reload)
        if not holdings:
            return {}

        try:
            tree = ET.parse(self.statement_file)
            root = tree.getroot()
            stmt_elem = root.find(".//FlexStatement")
            account_id = stmt_elem.get("accountId", "") if stmt_elem is not None else ""
            trades = root.findall(".//Trade")
            rates = self.get_forex_rates()

            scrip_holdings = [h for h in holdings if h.symbol != "PAASA_USD_WALLET"]
            cash_holding = next((h for h in holdings if h.symbol == "PAASA_USD_WALLET"), None)

            total_val_inr = sum(h.current_value_inr for h in holdings)
            total_invested_inr = sum(h.invested_value for h in holdings)
            total_val_usd = sum(h.current_value_usd for h in holdings)
            total_invested_usd = sum(h.invested_value_usd for h in holdings)
            total_pnl_inr = total_val_inr - total_invested_inr

            # Format statement date cleanly (e.g. 20261104 -> 2026-11-04)
            raw_dt = self.statement_date or ""
            formatted_dt = (
                f"{raw_dt[:4]}-{raw_dt[4:6]}-{raw_dt[6:]}"
                if len(raw_dt) == 8 and raw_dt.isdigit()
                else raw_dt
            )

            cash_label = "Liquid USD"
            if cash_holding and "(" in (cash_holding.sub_category or ""):
                cash_label = cash_holding.sub_category.split("(", 1)[1].rstrip(")")

            details = {
                "account_no": account_id,
                "first_name": self.owner,
                "broker": "Interactive Brokers (Paasa)",
                "base_currency": "USD",
                "total_holdings_count": len(holdings),
                "ucits_count": len(scrip_holdings),
                "trades_count": len(trades),
                "wallet_cash_usd": cash_holding.current_value if cash_holding else 0.0,
                "wallet_cash_inr": cash_holding.current_value_inr if cash_holding else 0.0,
                "wallet_cash_label": cash_label,
                "total_valuation_inr": round(total_val_inr, 2),
                "total_invested_inr": round(total_invested_inr, 2),
                "total_pnl_inr": round(total_pnl_inr, 2),
                "total_valuation_usd": round(total_val_usd, 2),
                "total_invested_usd": round(total_invested_usd, 2),
                "statement_date": self.statement_date,
                "statement_date_formatted": formatted_dt,
                "last_synced": self.last_synced_at,
                "forex_rate": rates.get("USD_INR", 94.95),
                "forex_rates": rates,
                "sync_status": self.last_sync_status,
                "sync_message": self.last_sync_message,
            }
            self.cached_details = details
            return details

        except Exception as e:
            logger.error(f"[Paasa/IBKR] Failed to build details: {e}")
            return {}

    def get_transactions_for_holding(self, identifier: str) -> Optional[Dict[str, Any]]:
        """
        Parses all historical executed trades from IBKR statement.xml for the holding.
        Maintains native trade currency (GBP, EUR, USD), native commissions, FIFO matching,
        and strict 24-month Indian tax threshold.
        """
        clean_sym = identifier.replace("PAASA:", "").replace("PAISA:", "").split(":")[0]
        clean_sym = clean_sym.replace(".L", "").strip().upper()

        holdings = self.fetch_holdings()
        target_holding = next((h for h in holdings if h.symbol.upper() == clean_sym.upper()), None)
        if not target_holding:
            return None

        if not STATEMENT_FILE.exists():
            return None

        try:
            tree = ET.parse(STATEMENT_FILE)
            root = tree.getroot()
            all_trades = root.findall(".//Trade")

            # Filter trades matching this symbol
            sym_trades = [t for t in all_trades if t.get("symbol", "").strip().upper() == clean_sym.upper()]

            # Sort chronologically by dateTime
            sym_trades.sort(key=lambda x: x.get("dateTime", ""))

            txns = []
            buy_lots = []
            running_units = 0.0

            holding_curr = target_holding.currency or "USD"
            holding_curr_sym = "£" if holding_curr == "GBP" else ("€" if holding_curr == "EUR" else "$")

            for t in sym_trades:
                dt_raw = t.get("dateTime", "")
                dt_obj = None
                dt_str = dt_raw
                dt_iso_str = ""
                try:
                    if ";" in dt_raw:
                        d_p, t_p = dt_raw.split(";")
                        dt_obj = datetime.strptime(d_p + t_p, "%Y%m%d%H%M%S")
                    else:
                        dt_obj = datetime.strptime(dt_raw[:8], "%Y%m%d")
                    dt_str = dt_obj.strftime("%d-%b-%Y %H:%M")
                    dt_iso_str = dt_obj.strftime("%Y-%m-%d %H:%M")
                except Exception:
                    dt_obj = datetime.now()
                    dt_str = dt_raw

                side = (t.get("buySell") or "BUY").upper()
                t_curr = (t.get("currency") or holding_curr).upper()
                comm_curr = (t.get("ibCommissionCurrency") or t_curr).upper()
                t_forex_to_inr = self.get_forex_rate(t_curr)
                t_fx_to_usd = self.get_fx_to_usd(t_curr)

                curr_sym = "£" if t_curr == "GBP" else ("€" if t_curr == "EUR" else "$")
                comm_sym = "£" if comm_curr == "GBP" else ("€" if comm_curr == "EUR" else "$")

                t_qty = abs(float(t.get("quantity", 0.0)))
                t_price = float(t.get("tradePrice", 0.0))
                t_comm = abs(float(t.get("ibCommission", 0.0)))
                t_amt_native = abs(float(t.get("proceeds", 0.0))) or (t_qty * t_price)
                t_amt_inr = round(t_amt_native * t_forex_to_inr, 2)
                t_amt_usd = round(t_amt_native * t_fx_to_usd, 2)

                if side == "BUY":
                    running_units += t_qty
                    days = max(1, (datetime.now() - dt_obj).days) if dt_obj else 30
                    years = days / 365.25
                    is_long_term = days > 730  # Strict 24-month rule
                    tax_rate = 12.5 if is_long_term else 30.0

                    cur_val_native = round(t_qty * target_holding.current_price, 2)
                    cur_val_inr = round(cur_val_native * t_forex_to_inr, 2)
                    cur_val_usd = round(cur_val_native * t_fx_to_usd, 2)

                    pnl_native = round(cur_val_native - t_amt_native, 2)
                    pnl_inr = round(cur_val_inr - t_amt_inr, 2)
                    pnl_usd = round(cur_val_usd - t_amt_usd, 2)
                    pnl_pct = round((pnl_native / t_amt_native * 100.0) if t_amt_native > 0 else 0.0, 2)

                    if years >= (30.0 / 365.25) and cur_val_native > 0 and t_amt_native > 0:
                        xirr = round(((cur_val_native / t_amt_native) ** (1.0 / years) - 1.0) * 100.0, 2)
                    else:
                        xirr = pnl_pct

                    gain_type = "LTCG" if is_long_term else "STCG"
                    if pnl_native >= 0:
                        tax_payable_native = round(pnl_native * (tax_rate / 100.0), 2)
                        tax_payable_inr = round(tax_payable_native * t_forex_to_inr, 2)
                        tax_payable_usd = round(tax_payable_native * t_fx_to_usd, 2)
                        capital_loss_native = 0.0
                        capital_loss_inr = 0.0
                        capital_loss_usd = 0.0
                    else:
                        gain_type = "LTCL" if is_long_term else "STCL"
                        tax_payable_native = 0.0
                        tax_payable_inr = 0.0
                        tax_payable_usd = 0.0
                        capital_loss_native = round(abs(pnl_native), 2)
                        capital_loss_inr = round(abs(pnl_inr), 2)
                        capital_loss_usd = round(abs(pnl_usd), 2)

                    rec = {
                        "date": dt_str,
                        "date_iso": dt_iso_str,
                        "type": "BUY ORDER",
                        "currency": t_curr,
                        "currency_symbol": curr_sym,
                        "amount": t_amt_inr,
                        "amount_native": round(t_amt_native, 2),
                        "amount_usd": t_amt_usd,
                        "units": round(t_qty, 4),
                        "units_remaining": round(t_qty, 4),
                        "nav": round(t_price, 4),
                        "price_native": round(t_price, 4),
                        "price_usd": round(t_price * t_fx_to_usd, 4),
                        "status": "BUY",
                        "current_value": cur_val_inr,
                        "current_value_native": cur_val_native,
                        "current_value_usd": cur_val_usd,
                        "pnl": pnl_inr,
                        "pnl_native": pnl_native,
                        "pnl_usd": pnl_usd,
                        "pnl_percentage": pnl_pct,
                        "xirr_percentage": xirr,
                        "balance_units": round(running_units, 4),
                        "brokerage": round(t_comm, 2),
                        "brokerage_native": round(t_comm, 2),
                        "brokerage_usd": round(t_comm * self.get_fx_to_usd(comm_curr), 2),
                        "brokerage_currency": comm_curr,
                        "fee": round(t_comm, 2),
                        "fee_usd": round(t_comm * self.get_fx_to_usd(comm_curr), 2),
                        "description": f"IBKR Executed Trade | {curr_sym}{t_amt_native:,.2f} {t_curr} ({t_qty} @ {curr_sym}{t_price:,.2f}) | Fee: {comm_sym}{t_comm:,.2f} {comm_curr}",
                        "holding_days": days,
                        "gain_type": gain_type,
                        "tax_rate": tax_rate,
                        "tax_payable": tax_payable_inr,
                        "tax_payable_native": tax_payable_native,
                        "tax_payable_usd": tax_payable_usd,
                        "capital_loss": capital_loss_inr,
                        "capital_loss_native": capital_loss_native,
                        "capital_loss_usd": capital_loss_usd,
                    }
                    txns.append(rec)
                    buy_lots.append({
                        "date": dt_obj,
                        "units": t_qty,
                        "price": t_price,
                        "cost_native": t_amt_native,
                        "unit_cost_native": (t_amt_native / t_qty) if t_qty > 0 else t_price,
                        "rec": rec,
                    })

                elif side == "SELL":
                    running_units = max(0.0, running_units - t_qty)
                    units_to_match = t_qty
                    realized_cost_native = 0.0
                    weighted_days = 0.0

                    while units_to_match > 1e-4 and buy_lots:
                        lot = buy_lots[0]
                        matched = min(lot["units"], units_to_match)
                        cost_share = matched * lot["unit_cost_native"]
                        realized_cost_native += cost_share
                        weighted_days += (dt_obj - lot["date"]).days * matched if dt_obj and lot["date"] else 30 * matched
                        lot["units"] -= matched
                        units_to_match -= matched

                        li = lot.get("rec")
                        if li:
                            li["units_remaining"] = round(lot["units"], 4)

                        if lot["units"] <= 1e-4:
                            buy_lots.pop(0)

                    avg_days = int(round(weighted_days / t_qty)) if t_qty > 0 else 0
                    is_long_term = avg_days > 730
                    tax_rate = 12.5 if is_long_term else 30.0
                    realized_pnl_native = round(t_amt_native - realized_cost_native, 2)
                    realized_pnl_inr = round(realized_pnl_native * t_forex_to_inr, 2)
                    realized_pnl_usd = round(realized_pnl_native * t_fx_to_usd, 2)
                    realized_pnl_pct = round((realized_pnl_native / realized_cost_native * 100.0) if realized_cost_native > 0 else 0.0, 2)

                    gain_type = "LTCG" if is_long_term else "STCG"
                    if realized_pnl_native >= 0:
                        tax_payable_native = round(realized_pnl_native * (tax_rate / 100.0), 2)
                        tax_payable_inr = round(tax_payable_native * t_forex_to_inr, 2)
                        tax_payable_usd = round(tax_payable_native * t_fx_to_usd, 2)
                        capital_loss_native = 0.0
                        capital_loss_inr = 0.0
                        capital_loss_usd = 0.0
                    else:
                        gain_type = "LTCL" if is_long_term else "STCL"
                        tax_payable_native = 0.0
                        tax_payable_inr = 0.0
                        tax_payable_usd = 0.0
                        capital_loss_native = round(abs(realized_pnl_native), 2)
                        capital_loss_inr = round(abs(realized_pnl_inr), 2)
                        capital_loss_usd = round(abs(realized_pnl_usd), 2)

                    rec = {
                        "date": dt_str,
                        "date_iso": dt_iso_str,
                        "type": "SELL ORDER",
                        "currency": t_curr,
                        "currency_symbol": curr_sym,
                        "amount": t_amt_inr,
                        "amount_native": round(t_amt_native, 2),
                        "amount_usd": t_amt_usd,
                        "units": round(t_qty, 4),
                        "units_remaining": 0.0,
                        "nav": round(t_price, 4),
                        "price_native": round(t_price, 4),
                        "price_usd": round(t_price * t_fx_to_usd, 4),
                        "status": "SOLD",
                        "current_value": t_amt_inr,
                        "current_value_native": t_amt_native,
                        "current_value_usd": t_amt_usd,
                        "pnl": realized_pnl_inr,
                        "pnl_native": realized_pnl_native,
                        "pnl_usd": realized_pnl_usd,
                        "pnl_percentage": realized_pnl_pct,
                        "xirr_percentage": realized_pnl_pct,
                        "balance_units": round(running_units, 4),
                        "brokerage": round(t_comm, 2),
                        "brokerage_native": round(t_comm, 2),
                        "brokerage_usd": round(t_comm * self.get_fx_to_usd(comm_curr), 2),
                        "brokerage_currency": comm_curr,
                        "fee": round(t_comm, 2),
                        "fee_usd": round(t_comm * self.get_fx_to_usd(comm_curr), 2),
                        "description": f"IBKR Sale Execution | {curr_sym}{t_amt_native:,.2f} {t_curr} ({t_qty} @ {curr_sym}{t_price:,.2f}) | Fee: {comm_sym}{t_comm:,.2f} {comm_curr}",
                        "holding_days": avg_days,
                        "gain_type": gain_type,
                        "tax_rate": tax_rate,
                        "tax_payable": tax_payable_inr,
                        "tax_payable_native": tax_payable_native,
                        "tax_payable_usd": tax_payable_usd,
                        "capital_loss": capital_loss_inr,
                        "capital_loss_native": capital_loss_native,
                        "capital_loss_usd": capital_loss_usd,
                    }
                    txns.append(rec)

            txns.sort(key=lambda x: x.get("date_iso", x["date"]), reverse=True)

            active_buys = [t for t in txns if t["status"] == "BUY" and t.get("units_remaining", 0) > 0]
            unrealized_ltcg_native = round(sum(t["pnl_native"] for t in active_buys if t.get("gain_type") == "LTCG" and t.get("pnl_native", 0) > 0), 2)
            unrealized_ltcl_native = round(sum(t["pnl_native"] for t in active_buys if t.get("gain_type") == "LTCL"), 2)
            unrealized_stcg_native = round(sum(t["pnl_native"] for t in active_buys if t.get("gain_type") == "STCG" and t.get("pnl_native", 0) > 0), 2)
            unrealized_stcl_native = round(sum(t["pnl_native"] for t in active_buys if t.get("gain_type") == "STCL"), 2)

            net_unrealized_ltcg_native = round(unrealized_ltcg_native + unrealized_ltcl_native, 2)
            net_unrealized_stcg_native = round(unrealized_stcg_native + unrealized_stcl_native, 2)
            unrealized_tax_native = round(max(0.0, net_unrealized_ltcg_native * 0.125) + max(0.0, net_unrealized_stcg_native * 0.30), 2)

            h_forex = target_holding.forex_rate or self.get_forex_rate(holding_curr)
            h_fx_usd = self.get_fx_to_usd(holding_curr)

            sold_txns = [t for t in txns if t["status"] == "SOLD"]
            realized_ltcg_native = round(sum(t["pnl_native"] for t in sold_txns if t.get("gain_type") == "LTCG" and t.get("pnl_native", 0) > 0), 2)
            realized_stcg_native = round(sum(t["pnl_native"] for t in sold_txns if t.get("gain_type") == "STCG" and t.get("pnl_native", 0) > 0), 2)
            realized_tax_native = round(sum(t.get("tax_payable_native", 0.0) for t in sold_txns), 2)

            cost_native = round(target_holding.quantity * target_holding.average_price, 2)
            cur_val_native = round(target_holding.quantity * target_holding.current_price, 2)
            pnl_native = round(cur_val_native - cost_native, 2)

            return {
                "holding_id": target_holding.holding_id,
                "scheme_name": target_holding.name,
                "amc": "Interactive Brokers (Paasa)",
                "folio": f"Ticker: {target_holding.symbol} | ISIN: {target_holding.isin or 'N/A'}",
                "currency": holding_curr,
                "currency_symbol": holding_curr_sym,
                "current_nav": target_holding.current_price,
                "total_units": target_holding.quantity,
                "total_cost": target_holding.invested_value,
                "total_cost_native": cost_native,
                "total_cost_usd": target_holding.invested_value_usd,
                "total_current_value": target_holding.current_value_inr,
                "total_current_value_native": cur_val_native,
                "total_current_value_usd": target_holding.current_value_usd,
                "overall_pnl": target_holding.unrealized_pnl,
                "overall_pnl_native": pnl_native,
                "overall_pnl_usd": target_holding.unrealized_pnl_usd,
                "overall_pnl_percentage": target_holding.pnl_percentage,
                "xirr_percentage": target_holding.xirr_percentage,
                "total_transactions": len(txns),
                "total_buys": sum(1 for t in txns if t["status"] == "BUY"),
                "total_sells": sum(1 for t in txns if t["status"] == "SOLD"),
                "unrealized_ltcg": round(unrealized_ltcg_native * h_forex, 2),
                "unrealized_ltcg_native": unrealized_ltcg_native,
                "unrealized_ltcg_usd": round(unrealized_ltcg_native * h_fx_usd, 2),
                "unrealized_stcg": round(unrealized_stcg_native * h_forex, 2),
                "unrealized_stcg_native": unrealized_stcg_native,
                "unrealized_stcg_usd": round(unrealized_stcg_native * h_fx_usd, 2),
                "unrealized_ltcl": round(unrealized_ltcl_native * h_forex, 2),
                "unrealized_ltcl_native": unrealized_ltcl_native,
                "unrealized_ltcl_usd": round(unrealized_ltcl_native * h_fx_usd, 2),
                "unrealized_stcl": round(unrealized_stcl_native * h_forex, 2),
                "unrealized_stcl_native": unrealized_stcl_native,
                "unrealized_stcl_usd": round(unrealized_stcl_native * h_fx_usd, 2),
                "unrealized_tax": round(unrealized_tax_native * h_forex, 2),
                "unrealized_tax_native": unrealized_tax_native,
                "unrealized_tax_usd": round(unrealized_tax_native * h_fx_usd, 2),
                "realized_ltcg": round(realized_ltcg_native * h_forex, 2),
                "realized_ltcg_native": realized_ltcg_native,
                "realized_ltcg_usd": round(realized_ltcg_native * h_fx_usd, 2),
                "realized_stcg": round(realized_stcg_native * h_forex, 2),
                "realized_stcg_native": realized_stcg_native,
                "realized_stcg_usd": round(realized_stcg_native * h_fx_usd, 2),
                "realized_tax": round(realized_tax_native * h_forex, 2),
                "realized_tax_native": realized_tax_native,
                "realized_tax_usd": round(realized_tax_native * h_fx_usd, 2),
                "is_indmoney": False,
                "is_paasa": True,
                "is_ucits": True,
                "is_us_stock": False,
                "is_international": True,
                "holding_threshold_days": 730,
                "stcg_tax_rate": 30.0,
                "ltcg_tax_rate": 12.5,
                "forex_rate": h_forex,
                "paasa_details": self.get_details(),
                "transactions": txns,
            }

        except Exception as e:
            logger.error(f"[Paasa/IBKR] Error parsing transactions for {clean_sym}: {e}")
            return None
