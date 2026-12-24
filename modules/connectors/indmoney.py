import os
import json
import time
from datetime import datetime, date
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info
try:
    import httpx
except ImportError:
    httpx = None
import xlrd
import openpyxl

from modules.config import settings
from modules.models import CanonicalHolding, AssetClass, BrokerSource, finite_float
from modules.connectors.base import BaseBrokerConnector

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "indmoney"
SUMMARY_FILE = DATA_DIR / "holdings_summary.json"


class IndmoneyConnector(BaseBrokerConnector):
    """
    Connector for INDmoney US Stocks (Alpaca Broker) and UCITS ETFs (IFSC Broker).
    Ingests live holdings snapshot and historical transaction order books.
    """

    def __init__(
        self,
        *,
        data_dir: Optional[Path] = None,
        tenant_id: Optional[str] = None,
        owner: str = "Primary",
    ):
        super().__init__(source=BrokerSource.INDMONEY)
        self.tenant_id = tenant_id
        self.owner = owner or "Primary"
        self.data_dir: Path = data_dir or (
            settings.get_tenant_dir(tenant_id, "indmoney") if tenant_id else DATA_DIR
        )
        self.summary_file: Path = self.data_dir / "holdings_summary.json"
        self.cached_holdings: List[CanonicalHolding] = []
        self.cached_details: Optional[Dict[str, Any]] = None
        self._cached_forex_rate: Optional[float] = None
        self._forex_cache_time: float = 0
        self._cached_trades: Optional[List[Dict[str, Any]]] = None
        self._cached_live_quotes: Optional[Dict[str, Any]] = None
        self._live_quotes_time: float = 0
        self._holdings_cache_time: float = 0

    def is_configured(self) -> bool:
        """Returns True if the summary JSON file or order book exists."""
        return self.summary_file.exists() or (self.data_dir.exists() and len(list(self.data_dir.glob("*.xls*"))) > 0)

    def get_forex_rate(self, force_reload: bool = False) -> float:
        """Fetch live USD/INR exchange rate with 1-hour in-memory cache and fallbacks."""
        now = time.time()
        if not force_reload and self._cached_forex_rate and (now - self._forex_cache_time < 3600):
            return self._cached_forex_rate

        # 1. Try Yahoo Finance chart API
        try:
            url = "https://query1.finance.yahoo.com/v8/finance/chart/USDINR=X"
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
            resp = httpx.get(url, headers=headers, timeout=4.0)
            if resp.status_code == 200:
                data = resp.json()
                rate = data["chart"]["result"][0]["meta"]["regularMarketPrice"]
                if rate and rate > 50:
                    self._cached_forex_rate = float(rate)
                    self._forex_cache_time = now
                    logger.info(f"[INDmoney] Live USD/INR fetched from Yahoo Finance: ?{rate:.4f}")
                    return self._cached_forex_rate
        except Exception as e:
            logger.debug(f"[INDmoney] Yahoo Finance forex fetch error: {e}")

        # 2. Try open.er-api.com
        try:
            resp = httpx.get("https://open.er-api.com/v6/latest/USD", timeout=4.0)
            if resp.status_code == 200:
                data = resp.json()
                rate = data.get("rates", {}).get("INR")
                if rate and rate > 50:
                    self._cached_forex_rate = float(rate)
                    self._forex_cache_time = now
                    logger.info(f"[INDmoney] Live USD/INR fetched from open.er-api: ?{rate:.4f}")
                    return self._cached_forex_rate
        except Exception as e:
            logger.debug(f"[INDmoney] open.er-api forex fetch error: {e}")

        # 3. Fallback
        fallback_rate = 94.685
        self._cached_forex_rate = fallback_rate
        self._forex_cache_time = now
        logger.warning(f"[INDmoney] Using fallback USD/INR rate: ?{fallback_rate}")
        return fallback_rate

    def get_order_book_trades(self, force_reload: bool = False) -> List[Dict[str, Any]]:
        """Parses all executed trades from Alpaca (.xls) and INDmoney IFSC UCITS (.xlsx) order books."""
        if self._cached_trades is not None and not force_reload:
            return self._cached_trades

        trades: List[Dict[str, Any]] = []

        seen_keys = set()

        # 1. Parse Alpaca Order Reports (.xls) - supports full cumulative tradebooks
        for latest_file in sorted(list(self.data_dir.glob("*.xls")), key=os.path.getmtime, reverse=True):
            if latest_file.name.endswith(".xlsx"):
                continue
            try:
                wb = xlrd.open_workbook(str(latest_file))
                sheet = None
                for s in wb.sheets():
                    if "ORDER" in s.name.upper():
                        sheet = s
                        break
                if not sheet:
                    sheet = wb.sheet_by_index(0)

                file_trades = 0
                for r in range(11, sheet.nrows):
                    sym = str(sheet.cell_value(r, 1)).strip()
                    if not sym:
                        continue

                    ref_id = str(sheet.cell_value(r, 4)).strip()
                    date_str = str(sheet.cell_value(r, 3)).strip()
                    side = str(sheet.cell_value(r, 5)).strip().upper()
                    qty = float(sheet.cell_value(r, 7))
                    price = float(sheet.cell_value(r, 8))

                    # Deduplicate using unique broker ref id or composite key
                    dedup_key = ref_id if ref_id else f"{sym}:{date_str}:{side}:{qty}:{price}"
                    if dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)

                    dt_iso = ""
                    try:
                        dt = datetime.strptime(date_str, "%d %b %Y, %I:%M %p")
                        dt_iso = dt.strftime("%Y-%m-%d %H:%M")
                    except Exception:
                        dt_iso = date_str

                    trades.append({
                        "symbol": sym,
                        "name": str(sheet.cell_value(r, 0)).strip(),
                        "placed_time": str(sheet.cell_value(r, 2)).strip(),
                        "date": date_str,
                        "date_iso": dt_iso,
                        "type": side,
                        "order_type": str(sheet.cell_value(r, 6)).strip(),
                        "quantity": qty,
                        "price": price,
                        "amount": float(sheet.cell_value(r, 9)),
                        "brokerage": float(sheet.cell_value(r, 10)),
                        "ref_id": ref_id,
                        "source_broker": "Alpaca US (Broker 2)",
                    })
                    file_trades += 1
                logger.info(f"[INDmoney] Loaded {file_trades} unique Alpaca trades from {latest_file.name}")
            except Exception as e:
                logger.error(f"[INDmoney] Error reading {latest_file}: {e}")

        # 2. Parse INDmoney IFSC UCITS Trade Reports (.xlsx) - supports full cumulative tradebooks
        for xlsx_file in sorted(list(self.data_dir.glob("*.xlsx")), key=os.path.getmtime, reverse=True):
            try:
                wb = openpyxl.load_workbook(str(xlsx_file), data_only=True)
                sheet = None
                for s in wb.sheetnames:
                    if "TRADE" in s.upper():
                        sheet = wb[s]
                        break
                if not sheet:
                    sheet = wb.active

                file_trades = 0
                for r in range(8, sheet.max_row + 1):
                    status = str(sheet.cell(r, 8).value or "").strip().upper()
                    if status and status != "FILLED":
                        continue
                    ticker = str(sheet.cell(r, 2).value or "").strip()
                    if not ticker:
                        continue
                    dt_val = sheet.cell(r, 1).value
                    side = str(sheet.cell(r, 3).value or "BUY").strip().upper()
                    qty = float(sheet.cell(r, 4).value or 0.0)
                    price = float(sheet.cell(r, 5).value or 0.0)
                    amt = float(sheet.cell(r, 6).value or 0.0)
                    comm = float(sheet.cell(r, 7).value or 0.0)

                    if isinstance(dt_val, datetime):
                        dt_str = dt_val.strftime("%d %b %Y")
                        dt_iso = dt_val.strftime("%Y-%m-%d")
                    else:
                        dt_str = str(dt_val)
                        dt_iso = str(dt_val)

                    dedup_key = f"{ticker}:{dt_iso}:{side}:{qty}:{price}"
                    if dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)

                    trades.append({
                        "symbol": ticker,
                        "name": f"INDmoney IFSC {ticker}",
                        "placed_time": dt_str,
                        "date": dt_str,
                        "date_iso": dt_iso,
                        "type": side,
                        "order_type": "FILLED",
                        "quantity": qty,
                        "price": price,
                        "amount": amt,
                        "brokerage": comm,
                        "ref_id": f"IFSC-{ticker}-{r}",
                        "source_broker": "INDmoney IFSC (Broker 6)",
                    })
                    file_trades += 1
                logger.info(f"[INDmoney] Loaded {file_trades} unique IFSC UCITS trades from {xlsx_file.name}")
            except Exception as e:
                logger.error(f"[INDmoney] Error reading {xlsx_file}: {e}")

        logger.info(f"[INDmoney] Total consolidated executed trades loaded: {len(trades)}")
        self._cached_trades = trades
        return trades

    def fetch_live_quotes(self, symbols: List[str], force_reload: bool = False) -> Dict[str, Any]:
        """
        Fetch real-time market prices for US equities/ETFs and UCITS ETFs (LSE) using yfinance.
        Uses fast_info for intraday prices with daily batch fallback, cached for 60 seconds.
        """
        now = time.time()
        if not force_reload and self._cached_live_quotes and (now - self._live_quotes_time < 60):
            return self._cached_live_quotes

        quotes: Dict[str, Any] = {}
        ticker_map: Dict[str, str] = {}
        for s in symbols:
            clean = s.strip()
            if not clean:
                continue
            yf_ticker = clean.replace("LSE~", "") + ".L" if clean.startswith("LSE~") else clean
            ticker_map[yf_ticker] = clean

        if not ticker_map:
            return {}

        try:
            import yfinance as yf
            from concurrent.futures import ThreadPoolExecutor, as_completed

            def _fetch_single(yf_sym: str, orig_sym: str):
                try:
                    fi = yf.Ticker(yf_sym).fast_info
                    price_val = finite_float(getattr(fi, "last_price", None), positive=True)
                    prev_val = finite_float(getattr(fi, "previous_close", None), positive=True)
                    if prev_val is None:
                        prev_val = finite_float(getattr(fi, "regular_market_previous_close", None), positive=True)
                    yf_curr = (getattr(fi, "currency", "") or "").strip()
                    if price_val is not None:
                        if yf_curr == "GBp":
                            price_val /= 100.0
                            if prev_val is not None:
                                prev_val /= 100.0
                        return orig_sym, {
                            "price": round(price_val, 4),
                            "prev_close": round(prev_val, 4) if prev_val is not None else None,
                        }
                except Exception as ex:
                    logger.debug(f"[INDmoney] fast_info quote error for {yf_sym}: {ex}")
                return orig_sym, None

            with ThreadPoolExecutor(max_workers=8) as executor:
                futures = [executor.submit(_fetch_single, yf_sym, orig_sym) for yf_sym, orig_sym in ticker_map.items()]
                for fut in as_completed(futures):
                    orig_sym, entry = fut.result()
                    if entry:
                        quotes[orig_sym] = entry

            # Fallback to daily batch bars only for any tickers missing from fast_info
            missing_map = {yf_sym: orig_sym for yf_sym, orig_sym in ticker_map.items() if orig_sym not in quotes}
            if missing_map:
                df = yf.download(" ".join(missing_map.keys()), period="5d", interval="1d", progress=False)
                if not df.empty and "Close" in df:
                    close_df = df["Close"]
                    for yf_sym, orig_sym in missing_map.items():
                        series = close_df[yf_sym].dropna() if hasattr(close_df, "columns") and yf_sym in close_df.columns else (close_df.dropna() if len(missing_map) == 1 else None)
                        if series is not None and len(series) >= 2:
                            last_p = finite_float(series.iloc[-1], positive=True)
                            prev_p = finite_float(series.iloc[-2], positive=True)
                            if last_p is not None:
                                quotes[orig_sym] = {
                                    "price": round(last_p, 4),
                                    "prev_close": round(prev_p, 4) if prev_p is not None else None,
                                }
                        elif series is not None and len(series) == 1:
                            last_p = finite_float(series.iloc[-1], positive=True)
                            if last_p is not None:
                                quotes[orig_sym] = {
                                    "price": round(last_p, 4),
                                    "prev_close": None,
                                }
        except Exception as e:
            logger.debug(f"[INDmoney] Batch quote error: {e}")

        if quotes:
            # Preserve prior cached entries for any ticker that transiently failed
            merged = dict(self._cached_live_quotes or {})
            merged.update(quotes)
            logger.info(f"[INDmoney] Fetched live quotes for {len(quotes)}/{len(symbols)} tickers via yfinance (e.g. SOXL={merged.get('SOXL', 'N/A')}).")
            self._cached_live_quotes = merged
            self._live_quotes_time = now
            return merged

        return self._cached_live_quotes or {}

    def fetch_holdings(self, force_reload: bool = False) -> List[CanonicalHolding]:
        """Parse holdings from summary JSON with live market quotes and convert to standardized CanonicalHolding objects."""
        if not force_reload and self.cached_holdings and (time.time() - self._holdings_cache_time < 60):
            return self.cached_holdings

        if not self.summary_file.exists():
            self.last_status = "error"
            self.last_error = "holdings_summary.json not found in data/indmoney/"
            return []

        try:
            with open(self.summary_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            forex_rate = self.get_forex_rate(force_reload=force_reload)
            holdings: List[CanonicalHolding] = []

            # 1. Parse Scrip Holdings
            account_info = data.get("account_info", {})
            demat_summary = data.get("demat_summary", {})
            asset_summary = demat_summary.get("asset_summary", {})
            scrip_details = asset_summary.get("scrip_details", [])

            active_symbols = [
                s.get("metadata", {}).get("symbol", "").strip()
                for s in scrip_details
                if float(s.get("holdings", {}).get("quantity", 0.0)) > 0
                and s.get("metadata", {}).get("symbol", "").strip()
            ]
            live_quotes = self.fetch_live_quotes(active_symbols, force_reload=force_reload)

            for s in scrip_details:
                meta = s.get("metadata", {})
                h = s.get("holdings", {})

                symbol = meta.get("symbol", "").strip()
                if not symbol:
                    continue

                name = meta.get("name", symbol).strip()
                isin = meta.get("isin")
                entity_type = meta.get("entity_type", "ETF").upper()
                sector = meta.get("sector", "ETF")

                qty = float(h.get("quantity", 0.0))
                if qty <= 0:
                    continue

                avg_price_usd = float(h.get("avg_price", 0.0))
                q_entry = live_quotes.get(symbol)
                fallback_price = finite_float(meta.get("live_price"), positive=True) or avg_price_usd
                if isinstance(q_entry, dict):
                    live_price_usd = finite_float(q_entry.get("price"), positive=True) or fallback_price
                    prev_close_usd = finite_float(q_entry.get("prev_close"), positive=True)
                else:
                    live_price_usd = finite_float(q_entry, positive=True) or fallback_price
                    prev_close_usd = None

                day_change_usd = round(live_price_usd - prev_close_usd, 4) if prev_close_usd is not None else None
                day_change_pct = round(((live_price_usd - prev_close_usd) / prev_close_usd * 100.0), 2) if prev_close_usd is not None else None

                invested_usd = float(h.get("invested_amount", round(qty * avg_price_usd, 2)))
                current_val_usd = round(qty * live_price_usd, 2)
                overall_pnl_usd = round(current_val_usd - invested_usd, 2)
                pnl_pct = round((overall_pnl_usd / invested_usd * 100.0) if invested_usd > 0 else 0.0, 2)

                # Converted INR values
                invested_inr = round(invested_usd * forex_rate, 2)
                current_val_inr = round(current_val_usd * forex_rate, 2)
                unrealized_pnl_inr = round(current_val_inr - invested_inr, 2)

                is_ucits = symbol.startswith("LSE~")
                if is_ucits:
                    asset_class = AssetClass.ETF
                    sub_category = "International UCITS ETF (LSE / INDmoney)"
                    source_account = "INDmoney IFSC (Broker 6)"
                else:
                    asset_class = AssetClass.ETF if ("ETF" in entity_type or "ETF" in sector) else AssetClass.EQUITY
                    sub_category = "US Equities & ETFs (Alpaca / INDmoney)"
                    acct_no = str(account_info.get("account_no") or "").strip()
                    source_account = f"Alpaca US ({acct_no})" if acct_no else "Alpaca US (INDmoney)"

                holding = CanonicalHolding(
                    holding_id=f"INDMONEY:{symbol}:{isin or 'US'}",
                    source=BrokerSource.INDMONEY,
                    source_account=source_account,
                    owner=self.owner,
                    asset_class=asset_class,
                    symbol=symbol,
                    isin=isin,
                    name=name,
                    quantity=qty,
                    average_price=avg_price_usd,
                    currency="USD",
                    current_price=live_price_usd,
                    previous_close=prev_close_usd,
                    day_change=day_change_usd,
                    day_change_percentage=day_change_pct,
                    invested_value=invested_inr,
                    current_value=current_val_usd,
                    unrealized_pnl=unrealized_pnl_inr,
                    pnl_percentage=pnl_pct,
                    forex_rate=forex_rate,
                    current_value_inr=current_val_inr,
                    invested_value_usd=invested_usd,
                    current_value_usd=current_val_usd,
                    unrealized_pnl_usd=overall_pnl_usd,
                    amc=meta.get("sector", "US ETF"),
                    sub_category=sub_category,
                    xirr_percentage=None,
                    statement_quantity=qty,
                    is_quantity_overridden=False,
                    nav_date=datetime.now().strftime("%d-%b-%Y"),
                    total_payout_inr=0.0,
                )
                holdings.append(holding)

            # 2. Parse Uninvested USD Wallet Balance
            wallet_info = data.get("user_wallet_balance", {})
            wallet_cash_usd = float(wallet_info.get("available_balance", 0.0))
            if wallet_cash_usd > 0:
                cash_inr = round(wallet_cash_usd * forex_rate, 2)
                cash_holding = CanonicalHolding(
                    holding_id="INDMONEY:USD_WALLET:CASH",
                    source=BrokerSource.INDMONEY,
                    source_account="INDmoney USD Cash Wallet",
                    owner=self.owner,
                    asset_class=AssetClass.DEBT,
                    symbol="INDMONEY_USD_WALLET",
                    isin=None,
                    name="INDmoney USD Wallet Cash",
                    quantity=wallet_cash_usd,
                    average_price=1.0,
                    currency="USD",
                    current_price=1.0,
                    invested_value=cash_inr,
                    current_value=wallet_cash_usd,
                    unrealized_pnl=0.0,
                    pnl_percentage=0.0,
                    forex_rate=forex_rate,
                    current_value_inr=cash_inr,
                    invested_value_usd=wallet_cash_usd,
                    current_value_usd=wallet_cash_usd,
                    unrealized_pnl_usd=0.0,
                    amc="INDmoney Global (IFSC)",
                    sub_category="Cash & Liquid Reserves (USD Wallet)",
                    xirr_percentage=None,
                    statement_quantity=wallet_cash_usd,
                    is_quantity_overridden=False,
                    nav_date=datetime.now().strftime("%d-%b-%Y"),
                    total_payout_inr=0.0,
                )
                holdings.append(cash_holding)

            self.cached_holdings = holdings
            self._holdings_cache_time = time.time()
            self.last_holdings_count = len(holdings)
            self.last_status = "connected"
            self.last_error = None
            self.statement_date = datetime.now().strftime("%Y-%m-%d")
            self.last_synced_at = datetime.utcnow().isoformat()
            return holdings

        except Exception as e:
            logger.error(f"[INDmoney] Failed to fetch holdings: {e}")
            self.last_status = "error"
            self.last_error = str(e)
            return []

    def get_details(self, force_reload: bool = False) -> Dict[str, Any]:
        """Provides high-level metadata, wallet balance, and dual-currency stats."""
        if self.cached_details and not force_reload:
            return self.cached_details

        if not self.summary_file.exists():
            return {}

        try:
            with open(self.summary_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            forex_rate = self.get_forex_rate()
            demat = data.get("demat_summary", {})
            asum = demat.get("asset_summary", {})
            hsum = asum.get("holdings_summary", {})
            account_info = data.get("account_info", {})
            wallet_info = data.get("user_wallet_balance", {})

            current_val_usd = float(hsum.get("current_value", 0.0))
            invested_usd = float(hsum.get("invested_value", 0.0))
            pnl_usd = float(hsum.get("pnl", round(current_val_usd - invested_usd, 2)))
            pnl_pct = float(hsum.get("percentage_return", round((pnl_usd / invested_usd * 100.0) if invested_usd > 0 else 0.0, 2)))
            day_change_usd = float(hsum.get("day_change", 0.0))
            day_change_pct = float(hsum.get("day_change_percentage", 0.0))
            wallet_cash_usd = float(wallet_info.get("available_balance", 0.0))

            total_portfolio_usd = round(current_val_usd + wallet_cash_usd, 2)
            total_invested_usd = round(invested_usd + wallet_cash_usd, 2)

            trades = self.get_order_book_trades()
            scrips = asum.get("scrip_details", [])
            us_scrips = [s for s in scrips if not s.get("metadata", {}).get("symbol", "").startswith("LSE~")]
            ucits_scrips = [s for s in scrips if s.get("metadata", {}).get("symbol", "").startswith("LSE~")]

            holdings = self.fetch_holdings(force_reload=force_reload)
            if holdings:
                scrip_holdings = [h for h in holdings if h.symbol != "INDMONEY_USD_WALLET"]
                if scrip_holdings:
                    current_val_usd = round(sum(h.current_value_usd for h in scrip_holdings if h.current_value_usd), 2)
                    invested_usd = round(sum(h.invested_value_usd for h in scrip_holdings if h.invested_value_usd), 2)
                    pnl_usd = round(current_val_usd - invested_usd, 2)
                    pnl_pct = round((pnl_usd / invested_usd * 100.0) if invested_usd > 0 else 0.0, 2)
                    total_portfolio_usd = round(current_val_usd + wallet_cash_usd, 2)
                    total_invested_usd = round(invested_usd + wallet_cash_usd, 2)

            details = {
                "account_no": account_info.get("account_no", ""),
                "first_name": account_info.get("first_name", self.owner),
                "broker_ids": account_info.get("active_broker_ids", [2, 6]),
                "forex_rate": forex_rate,
                "current_value_usd": current_val_usd,
                "invested_value_usd": invested_usd,
                "pnl_usd": pnl_usd,
                "pnl_percentage": pnl_pct,
                "day_change_usd": day_change_usd,
                "day_change_percentage": day_change_pct,
                "wallet_cash_usd": wallet_cash_usd,
                "total_portfolio_usd": total_portfolio_usd,
                "total_invested_usd": total_invested_usd,
                "current_value_inr": round(total_portfolio_usd * forex_rate, 2),
                "invested_value_inr": round(total_invested_usd * forex_rate, 2),
                "unrealized_pnl_inr": round(pnl_usd * forex_rate, 2),
                "wallet_cash_inr": round(wallet_cash_usd * forex_rate, 2),
                "total_holdings_count": len(scrips),
                "us_holdings_count": len(us_scrips),
                "ucits_holdings_count": len(ucits_scrips),
                "total_trades_count": len(trades),
                "last_synced": datetime.now().strftime("%d-%b-%Y %I:%M %p"),
            }
            self.cached_details = details
            return details
        except Exception as e:
            logger.error(f"[INDmoney] Error generating details: {e}")
            return {}

    def get_transactions_for_holding(self, identifier: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves matching transaction ledger with per-trade FIFO lot evaluation,
        holding days, LTCG/STCG tax calculation (strict 24-month foreign asset rule),
        annualized XIRR, brokerage fees, and holding-specific metrics.
        """
        clean_id = identifier.upper()

        # 1. USD Wallet Cash
        if "WALLET" in clean_id or "CASH" in clean_id:
            details = self.get_details()
            forex = details.get("forex_rate", 94.685)
            wallet_usd = details.get("wallet_cash_usd", 48.33)
            wallet_inr = round(wallet_usd * forex, 2)
            return {
                "holding_id": "INDMONEY:USD_WALLET:CASH",
                "scheme_name": "INDmoney USD Wallet Cash",
                "amc": "INDmoney Global (IFSC Broker 6)",
                "folio": "INDmoney Wallet / Uninvested USD",
                "current_nav": 1.0,
                "total_units": wallet_usd,
                "total_cost": wallet_inr,
                "total_cost_usd": wallet_usd,
                "total_current_value": wallet_inr,
                "total_current_value_usd": wallet_usd,
                "overall_pnl": 0.0,
                "overall_pnl_usd": 0.0,
                "overall_pnl_percentage": 0.0,
                "xirr_percentage": None,
                "total_transactions": 1,
                "total_buys": 1,
                "total_sells": 0,
                "unrealized_ltcg": 0.0,
                "unrealized_ltcg_usd": 0.0,
                "unrealized_stcg": 0.0,
                "unrealized_stcg_usd": 0.0,
                "unrealized_ltcl": 0.0,
                "unrealized_ltcl_usd": 0.0,
                "unrealized_stcl": 0.0,
                "unrealized_stcl_usd": 0.0,
                "unrealized_tax": 0.0,
                "unrealized_tax_usd": 0.0,
                "realized_ltcg": 0.0,
                "realized_ltcg_usd": 0.0,
                "realized_stcg": 0.0,
                "realized_stcg_usd": 0.0,
                "realized_tax": 0.0,
                "realized_tax_usd": 0.0,
                "is_indmoney": True,
                "is_ucits": False,
                "is_us_stock": False,
                "is_international": True,
                "holding_threshold_days": 730,
                "stcg_tax_rate": 30.0,
                "ltcg_tax_rate": 12.5,
                "forex_rate": forex,
                "indmoney_details": details,
                "transactions": [
                    {
                        "date": datetime.now().strftime("%d-%b-%Y"),
                        "date_iso": datetime.now().strftime("%Y-%m-%d"),
                        "type": "USD WALLET BALANCE",
                        "amount": wallet_inr,
                        "amount_usd": wallet_usd,
                        "units": wallet_usd,
                        "units_remaining": wallet_usd,
                        "nav": 1.0,
                        "price_usd": 1.0,
                        "status": "BUY",
                        "current_value": wallet_inr,
                        "current_value_usd": wallet_usd,
                        "pnl": 0.0,
                        "pnl_usd": 0.0,
                        "pnl_percentage": 0.0,
                        "xirr_percentage": None,
                        "balance_units": wallet_usd,
                        "brokerage": 0.0,
                        "brokerage_usd": 0.0,
                        "fee": 0.0,
                        "fee_usd": 0.0,
                        "description": f"Liquid USD Cash in INDmoney Wallet: ${wallet_usd:,.2f} USD @ ₹{forex:.2f} = ₹{wallet_inr:,.2f}. Ready for US / UCITS investments or withdrawal.",
                        "holding_days": 1,
                        "gain_type": "LIQUID CASH",
                        "tax_rate": 0.0,
                        "tax_payable": 0.0,
                        "tax_payable_usd": 0.0,
                        "capital_loss": 0.0,
                        "capital_loss_usd": 0.0,
                    }
                ],
            }

        # 2. Stock / ETF Holding
        sym_match = identifier
        if ":" in identifier:
            parts = identifier.split(":")
            if len(parts) >= 2:
                sym_match = parts[1]

        holdings = self.fetch_holdings()
        target_holding = None
        for h in holdings:
            if h.symbol.upper() == sym_match.upper():
                target_holding = h
                break

        if not target_holding:
            return None

        forex = target_holding.forex_rate or 94.685
        details = self.get_details()
        is_ucits = target_holding.symbol.startswith("LSE~")
        today = date.today()

        def _parse_t_date(d_str: str) -> date:
            if not d_str:
                return today
            for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%d %b %Y, %I:%M %p", "%d %b %Y", "%d-%b-%Y"):
                try:
                    return datetime.strptime(d_str.strip(), fmt).date()
                except Exception:
                    pass
            try:
                return datetime.fromisoformat(d_str[:10]).date()
            except Exception:
                return today

        all_trades = self.get_order_book_trades()
        target_syms = {target_holding.symbol.upper()}
        if target_holding.symbol.upper() == "SPYM":
            target_syms.add("SPLG")

        matching_trades = [t for t in all_trades if t["symbol"].upper() in target_syms]
        matching_trades.sort(key=lambda x: x.get("date_iso", x["date"]))

        txns = []
        if matching_trades:
            buy_lots = []
            running_units = 0.0

            for t in matching_trades:
                t_type = str(t.get("type", "BUY")).upper()
                t_qty = float(t.get("quantity") or 0.0)
                t_price = float(t.get("price") or 0.0)
                t_amt_usd = float(t.get("amount") or (t_qty * t_price) or 0.0)
                t_amt_inr = round(t_amt_usd * forex, 2)
                t_brokerage_usd = float(t.get("brokerage") or 0.0)
                t_brokerage_inr = round(t_brokerage_usd * forex, 2)
                dt_obj = _parse_t_date(t.get("date_iso") or t.get("date") or "")
                dt_iso_str = dt_obj.strftime("%Y-%m-%d")

                if "BUY" in t_type:
                    running_units += t_qty
                    days = max(1, (today - dt_obj).days)
                    years = days / 365.25
                    is_long_term = days > 730  # Strict 24-month rule for foreign assets
                    tax_rate = 12.5 if is_long_term else 30.0

                    cur_val_usd = round(t_qty * target_holding.current_price, 2)
                    cur_val_inr = round(cur_val_usd * forex, 2)
                    pnl_usd = round(cur_val_usd - t_amt_usd, 2)
                    pnl_inr = round(pnl_usd * forex, 2)
                    pnl_pct = round((pnl_usd / t_amt_usd * 100.0), 2) if t_amt_usd > 0 else 0.0

                    if years >= (30.0 / 365.25) and cur_val_usd > 0 and t_amt_usd > 0:
                        xirr = round(((cur_val_usd / t_amt_usd) ** (1.0 / years) - 1.0) * 100.0, 2)
                    else:
                        xirr = pnl_pct

                    if pnl_usd >= 0:
                        gain_type = "LTCG" if is_long_term else "STCG"
                        tax_payable_usd = round(pnl_usd * (tax_rate / 100.0), 2)
                        tax_payable_inr = round(tax_payable_usd * forex, 2)
                        capital_loss_usd = 0.0
                        capital_loss_inr = 0.0
                    else:
                        gain_type = "LTCL" if is_long_term else "STCL"
                        tax_payable_usd = 0.0
                        tax_payable_inr = 0.0
                        capital_loss_usd = round(abs(pnl_usd), 2)
                        capital_loss_inr = round(abs(pnl_inr), 2)

                    rec = {
                        "date": t.get("date"),
                        "date_iso": dt_iso_str,
                        "type": f"{t.get('order_type', 'FILLED').upper()} ORDER",
                        "amount": t_amt_inr,
                        "amount_usd": round(t_amt_usd, 2),
                        "units": round(t_qty, 4),
                        "units_remaining": round(t_qty, 4),
                        "nav": round(t_price, 4),
                        "price_usd": round(t_price, 4),
                        "status": "BUY",
                        "current_value": cur_val_inr,
                        "current_value_usd": cur_val_usd,
                        "pnl": pnl_inr,
                        "pnl_usd": pnl_usd,
                        "pnl_percentage": pnl_pct,
                        "xirr_percentage": xirr,
                        "balance_units": round(running_units, 4),
                        "brokerage": round(t_brokerage_usd, 2),
                        "brokerage_usd": round(t_brokerage_usd, 2),
                        "fee": round(t_brokerage_usd, 2),
                        "fee_usd": round(t_brokerage_usd, 2),
                        "description": f"{t.get('source_broker', 'Alpaca / INDmoney')} | ${t_amt_usd:,.2f} USD ({t_qty} @ ${t_price:,.2f}) | Fee: ${t_brokerage_usd:,.2f}",
                        "holding_days": days,
                        "gain_type": gain_type,
                        "tax_rate": tax_rate,
                        "tax_payable": tax_payable_inr,
                        "tax_payable_usd": tax_payable_usd,
                        "capital_loss": capital_loss_inr,
                        "capital_loss_usd": capital_loss_usd,
                    }
                    txns.append(rec)
                    buy_lots.append({
                        "date": dt_obj,
                        "units": t_qty,
                        "price": t_price,
                        "cost_usd": t_amt_usd,
                        "unit_cost_usd": (t_amt_usd / t_qty) if t_qty > 0 else t_price,
                        "rec": rec,
                    })
                else:
                    # SELL / SALE order
                    running_units = max(0.0, running_units - t_qty)
                    units_to_match = t_qty
                    realized_cost_usd = 0.0
                    weighted_buy_days = 0.0

                    while units_to_match > 1e-4 and buy_lots:
                        lot = buy_lots[0]
                        matched = min(lot["units"], units_to_match)
                        cost_share_usd = matched * lot["unit_cost_usd"]
                        realized_cost_usd += cost_share_usd
                        weighted_buy_days += (dt_obj - lot["date"]).days * matched
                        lot["units"] -= matched
                        lot["cost_usd"] -= cost_share_usd
                        units_to_match -= matched

                        li = lot.get("rec")
                        if li:
                            li["units_remaining"] = round(max(0.0, li.get("units_remaining", li["units"]) - matched), 4)
                            rem_u = li["units_remaining"]
                            rem_cost_usd = rem_u * lot["unit_cost_usd"]
                            rem_val_usd = rem_u * target_holding.current_price
                            li["current_value_usd"] = round(rem_val_usd, 2)
                            li["current_value"] = round(rem_val_usd * forex, 2)
                            li["pnl_usd"] = round(rem_val_usd - rem_cost_usd, 2)
                            li["pnl"] = round(li["pnl_usd"] * forex, 2)
                            if rem_u < 1e-4:
                                li["status"] = "BOUGHT (SOLD)"
                                li["current_value"] = 0.0
                                li["current_value_usd"] = 0.0
                                li["pnl"] = 0.0
                                li["pnl_usd"] = 0.0
                                li["pnl_percentage"] = 0.0
                                li["tax_payable"] = 0.0
                                li["tax_payable_usd"] = 0.0
                                li["capital_loss"] = 0.0
                                li["capital_loss_usd"] = 0.0

                        if lot["units"] <= 1e-4:
                            buy_lots.pop(0)

                    avg_holding_days = int(round(weighted_buy_days / t_qty)) if t_qty > 0 else 0
                    is_long_term = avg_holding_days > 730
                    tax_rate = 12.5 if is_long_term else 30.0
                    realized_pnl_usd = round(t_amt_usd - realized_cost_usd, 2)
                    realized_pnl_inr = round(realized_pnl_usd * forex, 2)
                    realized_pnl_pct = round((realized_pnl_usd / realized_cost_usd * 100.0), 2) if realized_cost_usd > 0 else 0.0

                    if realized_pnl_usd >= 0:
                        gain_type = "LTCG" if is_long_term else "STCG"
                        tax_payable_usd = round(realized_pnl_usd * (tax_rate / 100.0), 2)
                        tax_payable_inr = round(tax_payable_usd * forex, 2)
                        capital_loss_usd = 0.0
                        capital_loss_inr = 0.0
                    else:
                        gain_type = "LTCL" if is_long_term else "STCL"
                        tax_payable_usd = 0.0
                        tax_payable_inr = 0.0
                        capital_loss_usd = round(abs(realized_pnl_usd), 2)
                        capital_loss_inr = round(abs(realized_pnl_inr), 2)

                    years = avg_holding_days / 365.25
                    if years >= (30.0 / 365.25) and realized_cost_usd > 0 and t_amt_usd > 0:
                        xirr = round(((t_amt_usd / realized_cost_usd) ** (1.0 / years) - 1.0) * 100.0, 2)
                    else:
                        xirr = realized_pnl_pct

                    rec = {
                        "date": t.get("date"),
                        "date_iso": dt_iso_str,
                        "type": f"{t.get('order_type', 'FILLED').upper()} ORDER",
                        "amount": t_amt_inr,
                        "amount_usd": round(t_amt_usd, 2),
                        "units": round(t_qty, 4),
                        "units_remaining": 0.0,
                        "nav": round(t_price, 4),
                        "price_usd": round(t_price, 4),
                        "status": "SOLD",
                        "current_value": t_amt_inr,
                        "current_value_usd": round(t_amt_usd, 2),
                        "pnl": realized_pnl_inr,
                        "pnl_usd": realized_pnl_usd,
                        "pnl_percentage": realized_pnl_pct,
                        "xirr_percentage": xirr,
                        "balance_units": round(running_units, 4),
                        "brokerage": round(t_brokerage_usd, 2),
                        "brokerage_usd": round(t_brokerage_usd, 2),
                        "fee": round(t_brokerage_usd, 2),
                        "fee_usd": round(t_brokerage_usd, 2),
                        "description": f"{t.get('source_broker', 'Alpaca / INDmoney')} | ${t_amt_usd:,.2f} USD ({t_qty} @ ${t_price:,.2f}) | Fee: ${t_brokerage_usd:,.2f}",
                        "holding_days": avg_holding_days,
                        "gain_type": gain_type,
                        "tax_rate": tax_rate,
                        "tax_payable": tax_payable_inr,
                        "tax_payable_usd": tax_payable_usd,
                        "capital_loss": capital_loss_inr,
                        "capital_loss_usd": capital_loss_usd,
                    }
                    txns.append(rec)

            txns.sort(key=lambda x: x.get("date_iso", x["date"]), reverse=True)

        else:
            # Fallback snapshot
            days = 100
            is_long_term = False
            tax_rate = 30.0
            pnl_inr = target_holding.unrealized_pnl
            pnl_usd = target_holding.unrealized_pnl_usd
            if pnl_usd >= 0:
                gain_type = "STCG"
                tax_payable_usd = round(pnl_usd * (tax_rate / 100.0), 2)
                tax_payable_inr = round(tax_payable_usd * forex, 2)
                capital_loss_usd = 0.0
                capital_loss_inr = 0.0
            else:
                gain_type = "STCL"
                tax_payable_usd = 0.0
                tax_payable_inr = 0.0
                capital_loss_usd = round(abs(pnl_usd), 2)
                capital_loss_inr = round(abs(pnl_inr), 2)

            txns = [
                {
                    "date": target_holding.nav_date or datetime.now().strftime("%d-%b-%Y"),
                    "date_iso": datetime.now().strftime("%Y-%m-%d"),
                    "type": "PORTFOLIO SNAPSHOT",
                    "amount": target_holding.invested_value,
                    "amount_usd": target_holding.invested_value_usd,
                    "units": target_holding.quantity,
                    "units_remaining": target_holding.quantity,
                    "nav": target_holding.average_price,
                    "price_usd": target_holding.average_price,
                    "status": "BUY",
                    "current_value": target_holding.current_value_inr,
                    "current_value_usd": target_holding.current_value_usd,
                    "pnl": pnl_inr,
                    "pnl_usd": pnl_usd,
                    "pnl_percentage": target_holding.pnl_percentage,
                    "xirr_percentage": target_holding.xirr_percentage,
                    "balance_units": target_holding.quantity,
                    "brokerage": 0.0,
                    "brokerage_usd": 0.0,
                    "fee": 0.0,
                    "fee_usd": 0.0,
                    "description": f"{target_holding.source_account}. Cost Basis: ${target_holding.invested_value_usd:,.2f} USD ({target_holding.quantity} units @ ${target_holding.average_price:,.2f}).",
                    "holding_days": days,
                    "gain_type": gain_type,
                    "tax_rate": tax_rate,
                    "tax_payable": tax_payable_inr,
                    "tax_payable_usd": tax_payable_usd,
                    "capital_loss": capital_loss_inr,
                    "capital_loss_usd": capital_loss_usd,
                }
            ]

        # Aggregate tax stats for this specific holding
        active_buys = [t for t in txns if t["status"] == "BUY" and t.get("units_remaining", 0) > 0]
        unrealized_ltcg_usd = round(sum(t["pnl_usd"] for t in active_buys if t.get("gain_type") == "LTCG" and t.get("pnl_usd", 0) > 0), 2)
        unrealized_ltcl_usd = round(sum(t["pnl_usd"] for t in active_buys if t.get("gain_type") == "LTCL"), 2)
        unrealized_stcg_usd = round(sum(t["pnl_usd"] for t in active_buys if t.get("gain_type") == "STCG" and t.get("pnl_usd", 0) > 0), 2)
        unrealized_stcl_usd = round(sum(t["pnl_usd"] for t in active_buys if t.get("gain_type") == "STCL"), 2)

        net_unrealized_ltcg_usd = round(unrealized_ltcg_usd + unrealized_ltcl_usd, 2)
        net_unrealized_stcg_usd = round(unrealized_stcg_usd + unrealized_stcl_usd, 2)
        unrealized_tax_usd = round(max(0.0, net_unrealized_ltcg_usd * 0.125) + max(0.0, net_unrealized_stcg_usd * 0.30), 2)

        unrealized_ltcg_inr = round(unrealized_ltcg_usd * forex, 2)
        unrealized_stcg_inr = round(unrealized_stcg_usd * forex, 2)
        unrealized_ltcl_inr = round(unrealized_ltcl_usd * forex, 2)
        unrealized_stcl_inr = round(unrealized_stcl_usd * forex, 2)
        unrealized_tax_inr = round(unrealized_tax_usd * forex, 2)

        sold_txns = [t for t in txns if t["status"] == "SOLD"]
        realized_ltcg_usd = round(sum(t["pnl_usd"] for t in sold_txns if t.get("gain_type") == "LTCG" and t.get("pnl_usd", 0) > 0), 2)
        realized_stcg_usd = round(sum(t["pnl_usd"] for t in sold_txns if t.get("gain_type") == "STCG" and t.get("pnl_usd", 0) > 0), 2)
        realized_tax_usd = round(sum(t.get("tax_payable_usd", 0.0) for t in sold_txns), 2)

        realized_ltcg_inr = round(realized_ltcg_usd * forex, 2)
        realized_stcg_inr = round(realized_stcg_usd * forex, 2)
        realized_tax_inr = round(realized_tax_usd * forex, 2)

        return {
            "holding_id": target_holding.holding_id,
            "scheme_name": target_holding.name,
            "amc": "UCITS ETF (London Stock Exchange)" if is_ucits else (target_holding.amc or "US Equities & ETFs"),
            "folio": f"LSE Symbol: {target_holding.symbol} | ISIN: {target_holding.isin or 'N/A'}" if is_ucits else f"Ticker: {target_holding.symbol} | ISIN: {target_holding.isin or 'N/A'}",
            "current_nav": target_holding.current_price,
            "total_units": target_holding.quantity,
            "total_cost": target_holding.invested_value,
            "total_cost_usd": target_holding.invested_value_usd,
            "total_current_value": target_holding.current_value_inr,
            "total_current_value_usd": target_holding.current_value_usd,
            "overall_pnl": target_holding.unrealized_pnl,
            "overall_pnl_usd": target_holding.unrealized_pnl_usd,
            "overall_pnl_percentage": target_holding.pnl_percentage,
            "xirr_percentage": target_holding.xirr_percentage,
            "total_transactions": len(txns),
            "total_buys": sum(1 for t in txns if t["status"] == "BUY"),
            "total_sells": sum(1 for t in txns if t["status"] == "SOLD"),
            "unrealized_ltcg": unrealized_ltcg_inr,
            "unrealized_ltcg_usd": unrealized_ltcg_usd,
            "unrealized_stcg": unrealized_stcg_inr,
            "unrealized_stcg_usd": unrealized_stcg_usd,
            "unrealized_ltcl": unrealized_ltcl_inr,
            "unrealized_ltcl_usd": unrealized_ltcl_usd,
            "unrealized_stcl": unrealized_stcl_inr,
            "unrealized_stcl_usd": unrealized_stcl_usd,
            "unrealized_tax": unrealized_tax_inr,
            "unrealized_tax_usd": unrealized_tax_usd,
            "realized_ltcg": realized_ltcg_inr,
            "realized_ltcg_usd": realized_ltcg_usd,
            "realized_stcg": realized_stcg_inr,
            "realized_stcg_usd": realized_stcg_usd,
            "realized_tax": realized_tax_inr,
            "realized_tax_usd": realized_tax_usd,
            "is_indmoney": True,
            "is_ucits": is_ucits,
            "is_us_stock": not is_ucits,
            "is_international": True,
            "holding_threshold_days": 730,
            "stcg_tax_rate": 30.0,
            "ltcg_tax_rate": 12.5,
            "forex_rate": forex,
            "indmoney_details": details,
            "transactions": txns,
        }

    def update_summary_json(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Saves updated JSON payload to data/indmoney/holdings_summary.json and refreshes state."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with open(self.summary_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

        self.cached_holdings = []
        self._holdings_cache_time = 0
        self.cached_details = None
        holdings = self.fetch_holdings(force_reload=True)
        details = self.get_details(force_reload=True)
        logger.success(f"[INDmoney] Updated summary JSON with {len(holdings)} holdings.")
        return details
