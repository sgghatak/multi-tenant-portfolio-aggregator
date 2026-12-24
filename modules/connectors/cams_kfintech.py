import json
import os
from datetime import datetime, date, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info

from modules.amfi import get_latest_nav, get_scheme_day_change
from modules.config import settings
from modules.models import CanonicalHolding, BrokerSource, AssetClass
from modules.connectors.base import BaseBrokerConnector



def detect_family_member(
    investor_name: str,
    member_aliases: Optional[Dict[str, List[str]]] = None,
    default_owner: str = "Primary",
) -> str:
    inv = (investor_name or "").upper()
    if member_aliases:
        for owner_name, aliases in member_aliases.items():
            tokens = [str(a).strip().upper() for a in (aliases or []) if str(a).strip()]
            if owner_name.strip().upper() not in tokens:
                tokens.append(owner_name.strip().upper())
            if any(tok in inv for tok in tokens):
                return owner_name
    return default_owner or "Primary"


class CamsKfintechConnector(BaseBrokerConnector):
    """
    Mutual Funds Ingestion Engine via CAMS & KFintech CAS Statements.
    Parses detailed or summary eCAS PDFs and maps holdings to canonical schema.
    """

    def __init__(
        self,
        *,
        statement_dir: Optional[Path] = None,
        cache_dir: Optional[Path] = None,
        password: Optional[str] = None,
        member_aliases: Optional[Dict[str, List[str]]] = None,
        default_owner: str = "Primary",
        tenant_id: Optional[str] = None,
    ):
        super().__init__(source=BrokerSource.CAMS)
        self.tenant_id = tenant_id
        self.statement_dir: Path = statement_dir or (
            settings.get_tenant_dir(tenant_id, "statements") if tenant_id else settings.CAS_PDF_DIR
        )
        self.cache_dir: Path = cache_dir or (
            settings.get_tenant_dir(tenant_id, "cache") if tenant_id else self.statement_dir.parent
        )
        self.password: Optional[str] = password if password is not None else ("" if tenant_id else settings.CAS_PDF_PASSWORD)
        self.member_aliases: Optional[Dict[str, List[str]]] = member_aliases
        self.default_owner: str = default_owner or "Primary"

    def is_configured(self) -> bool:
        """Configured if statements directory exists and has at least one PDF."""
        if not self.statement_dir.exists():
            return False
        pdfs = list(self.statement_dir.glob("*.pdf"))
        return len(pdfs) > 0

    def _resolve_live_amfi_valuation(
        self,
        *,
        isin: Optional[str],
        amfi_code: Optional[str],
        scheme_name: str,
        units: float,
        cost: float,
        fallback_nav: float,
        fallback_val: float,
        fallback_nav_date: Optional[str],
        fallback_prev_close: Optional[float] = None,
        fallback_day_change: Optional[float] = None,
        fallback_day_change_pct: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Resolve live AMFI NAV and 1-day movement cleanly for both fresh PDFs and disk-cached holdings."""
        amfi_res = get_latest_nav(isin=isin, amfi_code=amfi_code, scheme_name=scheme_name)
        if amfi_res and amfi_res[0] > 0:
            nav = float(amfi_res[0])
            nav_date = amfi_res[1] or fallback_nav_date
            current_val = float(units * nav)
            nav_updated = round(nav, 4) != round(float(fallback_nav or 0.0), 4)
        else:
            nav = float(fallback_nav or 0.0)
            current_val = float(fallback_val or (units * nav))
            nav_date = fallback_nav_date
            nav_updated = False

        amfi_chg = get_scheme_day_change(isin=isin, amfi_code=amfi_code, scheme_name=scheme_name)
        if amfi_chg:
            prev_close, day_change, day_change_pct, h_date = amfi_chg
            # Only adopt history date when NAVAll did not already supply a newer NAV date.
            if h_date and not (amfi_res and amfi_res[1]):
                nav_date = h_date
        elif nav_updated:
            prev_close = None
            day_change = None
            day_change_pct = None
        else:
            prev_close = fallback_prev_close
            day_change = fallback_day_change
            day_change_pct = fallback_day_change_pct

        avg_price = (cost / units) if units > 0 else nav
        pnl = current_val - cost
        pnl_pct = (pnl / cost * 100.0) if cost > 0 else 0.0
        return {
            "current_price": round(nav, 4),
            "previous_close": round(prev_close, 4) if prev_close else None,
            "day_change": round(day_change, 4) if day_change is not None else None,
            "day_change_percentage": round(day_change_pct, 2) if day_change_pct is not None else None,
            "nav_date": nav_date,
            "average_price": round(avg_price, 2),
            "current_value": round(current_val, 2),
            "current_value_inr": round(current_val, 2),
            "unrealized_pnl": round(pnl, 2),
            "pnl_percentage": round(pnl_pct, 2),
        }

    def _refresh_cached_holdings_with_amfi(
        self, cached_holdings: List[CanonicalHolding]
    ) -> Tuple[List[CanonicalHolding], bool]:
        """Re-apply latest AMFI NAV and 1D change to disk-cached CAMS holdings without re-parsing PDFs."""
        refreshed: List[CanonicalHolding] = []
        changed = False
        for h in cached_holdings:
            id_parts = h.holding_id.split(":")
            amfi_code = id_parts[2] if len(id_parts) >= 3 and id_parts[2].isdigit() else ""
            scheme_name = h.name.rsplit(" [", 1)[0] if " [" in h.name else h.name
            updates = self._resolve_live_amfi_valuation(
                isin=h.isin,
                amfi_code=amfi_code,
                scheme_name=scheme_name,
                units=h.quantity,
                cost=h.invested_value,
                fallback_nav=h.current_price,
                fallback_val=h.current_value,
                fallback_nav_date=h.nav_date,
                fallback_prev_close=h.previous_close,
                fallback_day_change=h.day_change,
                fallback_day_change_pct=h.day_change_percentage,
            )
            if (
                updates["current_price"] != h.current_price
                or updates["nav_date"] != h.nav_date
                or updates["day_change_percentage"] != h.day_change_percentage
                or updates["previous_close"] != h.previous_close
            ):
                changed = True
                h = h.model_copy(update=updates)
            refreshed.append(h)
        return refreshed, changed

    def _apply_statement_status(self, holdings_count: int, latest_stmt_date: Optional[date]) -> None:
        """Update connector status metadata from latest parsed/cached statement date."""
        self.last_holdings_count = holdings_count
        self.last_synced_at = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
        if latest_stmt_date:
            self.statement_date = latest_stmt_date.strftime("%d %b %Y")
            self.age_days = max(0, (date.today() - latest_stmt_date).days)
        else:
            self.statement_date = None
            self.age_days = None

        if holdings_count == 0:
            self.last_status = "error"
            self.last_error = "Could not parse or decrypt any CAS statement PDF"
        elif self.age_days is not None and self.age_days > 3:
            self.last_status = "error"  # Red per user requirement: more than 3 days old
            self.last_error = f"CAMS data is {self.age_days} days old (> 3 days). Please upload a fresh statement."
        else:
            self.last_status = "connected"
            self.last_error = None

    def _write_holdings_cache(self, cache_file: Path, holdings_list: List[CanonicalHolding]) -> None:
        """Persist enriched CAMS holdings and status metadata to disk cache."""
        if not holdings_list:
            return
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump({
                    "holdings": [h.model_dump() for h in holdings_list],
                    "last_status": self.last_status,
                    "last_error": self.last_error,
                    "statement_date": self.statement_date,
                    "age_days": self.age_days,
                    "last_synced_at": self.last_synced_at,
                }, f, indent=2, default=str)
        except Exception as ce:
            logger.debug(f"[CAMS/KFintech] Cache write error: {ce}")

    def fetch_holdings(self, force_reload: bool = False) -> List[CanonicalHolding]:
        """Parse all CAS PDFs in statements directory with disk caching + live daily AMFI NAV refresh."""
        if not self.is_configured():
            self.last_status = "disconnected"
            self.last_holdings_count = 0
            self.last_error = "No CAS PDF statement found in data/statements/"
            logger.info("[CAMS/KFintech] No CAS PDF found in data/statements/ directory.")
            return []

        # Sort PDFs ascending by mtime so newer statements update balances over older ones
        pdf_files = sorted(list(self.statement_dir.glob("*.pdf")), key=lambda p: os.path.getmtime(p) if p.exists() else 0)

        # Check disk cache (skips slow PDF decryption, still refreshes live daily AMFI NAVs)
        cache_file = self.cache_dir / "cams_holdings_cache.json"
        if not force_reload and cache_file.exists() and pdf_files:
            try:
                newest_pdf_mtime = max((os.path.getmtime(p) for p in pdf_files if p.exists()), default=0)
                cache_mtime = os.path.getmtime(cache_file)
                if cache_mtime > newest_pdf_mtime:
                    with open(cache_file, "r", encoding="utf-8") as f:
                        cached_raw = json.load(f)
                    cached_holdings = [CanonicalHolding(**item) for item in cached_raw.get("holdings", [])]
                    if cached_holdings:
                        cached_holdings, nav_updated = self._refresh_cached_holdings_with_amfi(cached_holdings)
                        cached_stmt_str = cached_raw.get("statement_date")
                        parsed_stmt_date = None
                        if cached_stmt_str:
                            try:
                                parsed_stmt_date = datetime.strptime(cached_stmt_str, "%d %b %Y").date()
                            except Exception:
                                parsed_stmt_date = None
                        if parsed_stmt_date:
                            self._apply_statement_status(len(cached_holdings), parsed_stmt_date)
                        else:
                            self.last_holdings_count = len(cached_holdings)
                            self.last_status = cached_raw.get("last_status", "connected")
                            self.last_error = cached_raw.get("last_error")
                            self.statement_date = cached_stmt_str
                            self.age_days = cached_raw.get("age_days")
                            self.last_synced_at = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
                        if nav_updated:
                            self._write_holdings_cache(cache_file, cached_holdings)
                            logger.info(f"[CAMS/KFintech] Loaded {len(cached_holdings)} cached holdings ({self.statement_date}) and refreshed live AMFI NAVs.")
                        else:
                            logger.info(f"[CAMS/KFintech] Loaded {len(cached_holdings)} holdings from disk cache ({self.statement_date}).")
                        return cached_holdings
            except Exception as ce:
                logger.debug(f"[CAMS/KFintech] Cache read error: {ce}")

        try:
            import casparser
        except ImportError:
            self.last_status = "error"
            self.last_error = "'casparser' package missing"
            logger.error("[CAMS/KFintech] 'casparser' package missing. Run: pip install casparser")
            return []

        logger.info(f"[CAMS/KFintech] Found {len(pdf_files)} statement PDF(s) to process.")

        holdings_list: List[CanonicalHolding] = []
        passwords = [p.strip() for p in (self.password or "").split(",") if p.strip()]
        latest_stmt_date = None

        for pdf_path in pdf_files:
            logger.info(f"[CAMS/KFintech] Parsing {pdf_path.name}...")
            parsed_data = None

            # Attempt parsing with configured passwords or empty
            for pwd in passwords or [None]:
                try:
                    parsed_raw = casparser.read_cas_pdf(str(pdf_path), pwd, output="json")
                    if isinstance(parsed_raw, str):
                        parsed_data = json.loads(parsed_raw)
                    else:
                        parsed_data = parsed_raw
                    break
                except Exception as e:
                    logger.debug(f"[CAMS/KFintech] Password attempt failed on {pdf_path.name}: {e}")

            if not parsed_data:
                logger.error(
                    f"[CAMS/KFintech] Could not decrypt {pdf_path.name}. "
                    f"Ensure CAS_PDF_PASSWORD in .env is correct."
                )
                continue

            if hasattr(parsed_data, "model_dump"):
                parsed_data = parsed_data.model_dump()
            elif hasattr(parsed_data, "dict"):
                parsed_data = parsed_data.dict()
            elif not isinstance(parsed_data, dict):
                import dataclasses
                if dataclasses.is_dataclass(parsed_data):
                    parsed_data = dataclasses.asdict(parsed_data)
                elif hasattr(parsed_data, "__dict__"):
                    parsed_data = parsed_data.__dict__

            # Extract statement date from statement_period
            stmt_period = parsed_data.get("statement_period", {})
            to_date_str = stmt_period.get("to")
            stmt_date = None
            if to_date_str:
                for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d %b %Y"):
                    try:
                        stmt_date = datetime.strptime(to_date_str.strip(), fmt).date()
                        break
                    except Exception:
                        pass
            if not stmt_date:
                try:
                    mtime = os.path.getmtime(pdf_path)
                    stmt_date = date.fromtimestamp(mtime)
                except Exception:
                    pass

            if stmt_date and (latest_stmt_date is None or stmt_date > latest_stmt_date):
                latest_stmt_date = stmt_date

            investor = parsed_data.get("investor_info", {}).get("name", "Unknown Investor")
            owner = detect_family_member(investor, self.member_aliases, self.default_owner)
            cas_type = parsed_data.get("cas_type", "DETAILED")
            file_type = parsed_data.get("file_type", "CAMS")
            logger.success(f"[CAMS/KFintech] Successfully parsed {pdf_path.name} ({cas_type} for {investor})")

            default_source = BrokerSource.KFINTECH if "KARVY" in str(file_type).upper() or "KFIN" in str(file_type).upper() else BrokerSource.CAMS

            for folio in parsed_data.get("folios", []):
                folio_no = str(folio.get("folio", "")).strip()
                amc_name = str(folio.get("amc", "")).strip()

                for scheme in folio.get("schemes", []):
                    scheme_name = scheme.get("scheme", "Unknown Scheme")
                    isin = scheme.get("isin", "")
                    amfi_code = scheme.get("amfi", "")
                    units = float(scheme.get("close", 0.0) or 0.0)

                    # Skip fully redeemed schemes with 0 units
                    if units <= 0.0001:
                        continue

                    valuation_info = scheme.get("valuation", {})
                    fallback_nav = float(valuation_info.get("nav", 0.0) or 0.0)
                    fallback_val = float(valuation_info.get("value", 0.0) or (units * fallback_nav))
                    cost = float(valuation_info.get("cost", 0.0) or 0.0)

                    # If cost is 0 in detailed statement, calculate from transactions
                    if cost <= 0.0:
                        txns = scheme.get("transactions", [])
                        buy_amounts = [
                            float(t.get("amount", 0.0) or 0.0)
                            for t in txns
                            if float(t.get("units", 0.0) or 0.0) > 0 and float(t.get("amount", 0.0) or 0.0) > 0
                        ]
                        cost = sum(buy_amounts) if buy_amounts else fallback_val

                    val_fields = self._resolve_live_amfi_valuation(
                        isin=isin,
                        amfi_code=amfi_code,
                        scheme_name=scheme_name,
                        units=units,
                        cost=cost,
                        fallback_nav=fallback_nav,
                        fallback_val=fallback_val,
                        fallback_nav_date=valuation_info.get("date"),
                    )

                    rta = str(scheme.get("rta") or "").upper()
                    if "KARVY" in rta or "KFIN" in rta:
                        source = BrokerSource.KFINTECH
                    elif "CAMS" in rta:
                        source = BrokerSource.CAMS
                    else:
                        source = default_source

                    holding = CanonicalHolding(
                        holding_id=f"MF:{owner}:{amfi_code or isin or scheme_name}:{folio_no}",
                        source=source,
                        source_account=f"{amc_name} (Folio: {folio_no})",
                        owner=owner,
                        asset_class=AssetClass.DOMESTIC_MF,
                        symbol=scheme_name[:25] + "..." if len(scheme_name) > 25 else scheme_name,
                        isin=isin,
                        name=f"{scheme_name} [{amc_name}]",
                        quantity=round(units, 4),
                        currency="INR",
                        invested_value=round(cost, 2),
                        forex_rate=1.0,
                        **val_fields,
                    )
                    holdings_list.append(holding)

        # Deduplicate holdings across multiple statements by holding_id (keep latest)
        unique_holdings = {}
        for h in holdings_list:
            unique_holdings[h.holding_id] = h
        holdings_list = list(unique_holdings.values())

        self._apply_statement_status(len(holdings_list), latest_stmt_date)

        logger.success(f"[CAMS/KFintech] Total mutual fund schemes loaded: {len(holdings_list)} (Statement: {self.statement_date}, Age: {self.age_days}d)")
        self._write_holdings_cache(cache_file, holdings_list)
        return holdings_list
