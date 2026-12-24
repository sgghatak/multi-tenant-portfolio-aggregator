import json
import hashlib
from datetime import datetime, date, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
try:
    import requests
except ImportError:
    requests = None
try:
    import pyotp
except ImportError:
    pyotp = None
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info

from modules.config import settings
from modules.models import CanonicalHolding, BrokerSource, AssetClass
from modules.connectors.base import BaseBrokerConnector


class KiteConnector(BaseBrokerConnector):
    """
    Official Zerodha Kite Connect Personal API (Free) Connector.
    Uses official API Key and Secret from https://kite.trade.
    """

    def __init__(
        self,
        *,
        credentials: Optional[Dict[str, Any]] = None,
        token_cache: Optional[Dict[str, Any]] = None,
        cache_dir: Optional[Path] = None,
        tenant_id: Optional[str] = None,
        connection_id: Optional[str] = None,
        owner: str = "Primary",
    ):
        super().__init__(source=BrokerSource.ZERODHA)
        self.tenant_id = tenant_id
        self.connection_id = connection_id
        self.owner = owner or "Primary"
        self.cache_dir = cache_dir or (
            settings.get_tenant_dir(tenant_id, "cache")
            if tenant_id
            else (Path(__file__).resolve().parent.parent.parent / "data")
        )
        if credentials is not None or tenant_id is not None:
            creds = credentials or {}
            self.api_key = creds.get("api_key")
            self.api_secret = creds.get("api_secret")
            self.access_token = creds.get("access_token")
            self.user_id = creds.get("user_id")
            self.password = creds.get("password")
            self.totp_seed = creds.get("totp_seed")
            self.token_file = self.cache_dir / "kite_token.json"
            if token_cache and not self.access_token:
                if token_cache.get("date") == date.today().isoformat() and token_cache.get("access_token"):
                    self.access_token = token_cache["access_token"]
        else:
            self.api_key = settings.KITE_API_KEY
            self.api_secret = settings.KITE_API_SECRET
            self.access_token = settings.KITE_ACCESS_TOKEN
            self.user_id = settings.KITE_USER_ID
            self.password = settings.KITE_PASSWORD
            self.totp_seed = settings.KITE_TOTP_SEED
            self.token_file = settings.KITE_TOKEN_FILE

        self._load_cached_token()

    def is_configured(self) -> bool:
        """Check if API Key and Secret are configured."""
        return bool(self.api_key and self.api_secret)

    def _load_cached_token(self) -> None:
        """Load access token from local cache if generated today."""
        if self.access_token:
            return

        if not self.token_file.exists():
            return

        try:
            with open(self.token_file, "r") as f:
                data = json.load(f)

            saved_date = data.get("date")
            token = data.get("access_token")
            today = date.today().isoformat()

            if saved_date == today and token:
                logger.info("[Zerodha] Loaded cached Kite access_token from today.")
                self.access_token = token
        except Exception as e:
            logger.debug(f"[Zerodha] Could not load token cache: {e}")

    def _save_cached_token(self, token: str) -> None:
        """Cache access token with today's date."""
        payload = {"date": date.today().isoformat(), "access_token": token}
        try:
            self.token_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.token_file, "w") as f:
                json.dump(payload, f)
            logger.debug("[Zerodha] Cached access_token for today.")
        except Exception as e:
            logger.warning(f"[Zerodha] Could not save token cache: {e}")

        if self.tenant_id and self.connection_id:
            from modules.tenant_context import update_connection_token

            update_connection_token(self.connection_id, self.tenant_id, payload)

    def get_login_url(self) -> str:
        """Generate official Zerodha login URL."""
        return f"https://kite.zerodha.com/connect/login?v=3&api_key={self.api_key}"

    def exchange_request_token(self, request_token: str) -> Optional[str]:
        """Exchange a request_token for a full session access_token."""
        if not self.api_key or not self.api_secret:
            logger.error("[Zerodha] API Key and Secret are required to exchange request_token.")
            return None

        # Checksum = sha256(api_key + request_token + api_secret)
        checksum_input = f"{self.api_key}{request_token}{self.api_secret}".encode("utf-8")
        checksum = hashlib.sha256(checksum_input).hexdigest()

        url = "https://api.kite.trade/session/token"
        data = {
            "api_key": self.api_key,
            "request_token": request_token,
            "checksum": checksum,
        }

        try:
            resp = requests.post(url, data=data, timeout=10)
            res_data = resp.json()
            if res_data.get("status") == "success":
                access_token = res_data["data"]["access_token"]
                self.access_token = access_token
                self._save_cached_token(access_token)
                logger.success("[Zerodha] Successfully generated and cached session access_token!")
                return access_token
            else:
                logger.error(f"[Zerodha] Token exchange failed: {res_data.get('message')}")
                return None
        except Exception as e:
            logger.error(f"[Zerodha] Exception during session token exchange: {e}")
            return None

    def auto_authenticate(self) -> Optional[str]:
        """Perform automated headless 2FA authentication to obtain request_token and access_token."""
        if not (self.user_id and self.password and self.totp_seed):
            logger.warning("[Zerodha] Auto-login requires KITE_USER_ID, KITE_PASSWORD, and KITE_TOTP_SEED in .env.")
            return None

        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        })

        try:
            logger.info(f"[Zerodha] Performing automated login for {self.user_id}...")
            # Step 1: User ID and Password
            login_resp = session.post(
                "https://kite.zerodha.com/api/login",
                data={"user_id": self.user_id, "password": self.password},
                timeout=10,
            )
            login_data = login_resp.json()
            if login_data.get("status") != "success":
                logger.error(f"[Zerodha] Step 1 login failed: {login_data.get('message')}")
                return None

            request_id = login_data["data"]["request_id"]

            # Step 2: TOTP verification
            totp = pyotp.TOTP(self.totp_seed)
            twofa_resp = session.post(
                "https://kite.zerodha.com/api/twofa",
                data={
                    "user_id": self.user_id,
                    "request_id": request_id,
                    "twofa_value": totp.now(),
                    "twofa_type": "totp",
                },
                timeout=10,
            )

            # Step 3: Authorize connect login app
            connect_url = f"https://kite.zerodha.com/connect/login?v=3&api_key={self.api_key}"
            auth_resp = session.get(connect_url, allow_redirects=False, timeout=10)

            redirect_url = auth_resp.headers.get("Location", "")
            if redirect_url and "request_token=" not in redirect_url:
                finish_resp = session.get(redirect_url, allow_redirects=False, timeout=10)
                redirect_url = finish_resp.headers.get("Location", "") or redirect_url

            if "request_token=" in redirect_url:
                request_token = redirect_url.split("request_token=")[1].split("&")[0]
                logger.info("[Zerodha] Successfully obtained request_token via auto-login.")
                return self.exchange_request_token(request_token)
            else:
                logger.error(f"[Zerodha] Failed to capture redirect request_token. Redirect header: {redirect_url}")
                return None
        except Exception as e:
            logger.error(f"[Zerodha] Exception during auto-authentication: {e}")
            return None

    def _fallback_to_cache(self, reason: str = "Zerodha session expired.") -> List[CanonicalHolding]:
        cache_path = self.cache_dir / "kite_holdings_cache.json"
        if cache_path.exists():
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    raw_cache = json.load(f)
                cached_holdings = [CanonicalHolding(**item) for item in raw_cache]
                self.last_status = "cached"
                self.last_holdings_count = len(cached_holdings)
                self.last_error = f"{reason} Displaying {len(cached_holdings)} cached holdings snapshot."
                logger.warning(f"[Zerodha] Served {len(cached_holdings)} cached holdings from snapshot fallback.")
                return cached_holdings
            except Exception as ce:
                logger.error(f"[Zerodha] Error restoring cached holdings: {ce}")
        self.last_status = "error"
        self.last_holdings_count = 0
        self.last_error = reason
        return []

    def fetch_holdings(self) -> List[CanonicalHolding]:
        """Fetch holdings dynamically using official Kite Connect API."""
        if not self.is_configured():
            self.last_status = "disconnected"
            self.last_error = "KITE_API_KEY or KITE_API_SECRET missing in .env."
            logger.warning("[Zerodha] KITE_API_KEY or KITE_API_SECRET missing in .env.")
            return []

        # If no valid access token, try auto-authenticate
        if not self.access_token:
            self.auto_authenticate()

        # If still no token, prompt user with login URL and fallback to snapshot
        if not self.access_token:
            login_url = self.get_login_url()
            logger.info(f"[Zerodha] Please authenticate once via: {login_url}")
            return self._fallback_to_cache("Zerodha session expired. Click to re-authenticate.")

        # Query official holdings endpoint
        url = "https://api.kite.trade/portfolio/holdings"
        headers = {
            "X-Kite-Version": "3",
            "Authorization": f"token {self.api_key}:{self.access_token}",
        }

        try:
            logger.info("[Zerodha] Querying live holdings from official Kite Connect API...")
            resp = requests.get(url, headers=headers, timeout=15)

            # Check if token expired
            if resp.status_code == 403 or (resp.json().get("status") == "error" and "token" in resp.text.lower()):
                logger.warning("[Zerodha] Access token expired. Attempting re-authentication...")
                new_token = self.auto_authenticate()
                if new_token:
                    headers["Authorization"] = f"token {self.api_key}:{new_token}"
                    resp = requests.get(url, headers=headers, timeout=15)
                else:
                    return self._fallback_to_cache("Zerodha access token expired. Re-login required.")

            resp.raise_for_status()
            data = resp.json()

            raw_holdings = data.get("data", [])
            holdings_list = []

            for item in raw_holdings:
                symbol = item.get("tradingsymbol", "UNKNOWN")
                isin = item.get("isin", "")
                qty = float(item.get("quantity", 0.0) or 0.0) + float(item.get("t1_quantity", 0.0) or 0.0)
                avg_cost = float(item.get("average_price", 0.0) or 0.0)
                ltp = float(item.get("last_price", 0.0) or avg_cost)

                invested = qty * avg_cost
                current_val = qty * ltp
                pnl = current_val - invested
                pnl_pct = (pnl / invested * 100.0) if invested > 0 else 0.0

                close_price = float(item.get("close_price") or 0.0)
                day_change = float(item.get("day_change") or (ltp - close_price if close_price > 0 else 0.0))
                day_change_pct = float(item.get("day_change_percentage") or ((day_change / close_price * 100.0) if close_price > 0 else 0.0))

                # Detect asset class
                asset_class = AssetClass.EQUITY
                if symbol.endswith("BEES") or "ETF" in symbol:
                    asset_class = AssetClass.ETF
                elif symbol.startswith("SGB") or "GOLD" in symbol or "SILVER" in symbol:
                    asset_class = AssetClass.COMMODITIES
                elif symbol in ("RIIT", "NXST", "KRT", "ANANTAM", "CITIUSINVT", "INDUSINVIT", "BHINVIT", "PGINVIT", "INDIGRID", "IRBINVIT") or any(reit in symbol for reit in ("EMBASSY", "MINDSPACE", "BROOKFIELD", "BIRET", "POWERGRID", "PGINVIT", "INDIGRID", "IRBINVIT", "INDUSINVIT", "BHINVIT", "RIIT", "INVIT", "REIT", "RAAJMARG")):
                    asset_class = AssetClass.REIT_INVIT

                from modules.categorizer import KNOWN_INSTRUMENTS
                sec_info = KNOWN_INSTRUMENTS.get(symbol) or KNOWN_INSTRUMENTS.get(isin)
                full_name = sec_info["name"] if sec_info else symbol

                holding = CanonicalHolding(
                    holding_id=f"ZERODHA:{symbol}:{isin}",
                    source=BrokerSource.ZERODHA,
                    source_account=self.user_id or "Zerodha_Kite",
                    owner=self.owner,
                    asset_class=asset_class,
                    symbol=symbol,
                    isin=isin,
                    name=full_name,
                    quantity=qty,
                    average_price=avg_cost,
                    currency="INR",
                    current_price=ltp,
                    previous_close=close_price if close_price > 0 else None,
                    day_change=round(day_change, 2) if day_change else None,
                    day_change_percentage=round(day_change_pct, 2) if day_change_pct else None,
                    invested_value=round(invested, 2),
                    current_value=round(current_val, 2),
                    unrealized_pnl=round(pnl, 2),
                    pnl_percentage=round(pnl_pct, 2),
                    forex_rate=1.0,
                    current_value_inr=round(current_val, 2),
                )
                holdings_list.append(holding)

            # Persist successful snapshot cache
            cache_path = self.cache_dir / "kite_holdings_cache.json"
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                with open(cache_path, "w", encoding="utf-8") as f:
                    json.dump([h.model_dump() for h in holdings_list], f, indent=2, default=str)
            except Exception as ce:
                logger.debug(f"[Zerodha] Could not save holdings cache: {ce}")

            self.last_status = "connected"
            self.last_holdings_count = len(holdings_list)
            self.last_error = None
            self.last_synced_at = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
            logger.success(f"[Zerodha] Successfully fetched {len(holdings_list)} holdings via Kite Connect Personal API.")
            return holdings_list

        except Exception as e:
            logger.error(f"[Zerodha] Error fetching holdings: {e}")
            return self._fallback_to_cache(f"Kite API error: {str(e)}")
