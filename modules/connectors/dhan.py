from typing import List, Optional, Dict, Any
from collections import defaultdict
from pathlib import Path
import csv
import re
import json
import base64
import time
from datetime import datetime, timezone
try:
    import requests
except ImportError:
    requests = None
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info
from modules.config import settings
from modules.models import CanonicalHolding, BrokerSource, AssetClass
from modules.connectors.base import BaseBrokerConnector


class DhanAccountConfig:
    """Manages credentials, cache, and token auto-renewal for an individual Dhan account."""

    def __init__(
        self,
        owner: str,
        client_id: Optional[str],
        access_token: Optional[str],
        token_cache_name: str,
        env_token_var: str = "",
        pin: Optional[str] = None,
        totp_secret: Optional[str] = None,
        cache_dir: Optional[Path] = None,
        tenant_id: Optional[str] = None,
        connection_id: Optional[str] = None,
        token_cache: Optional[Dict[str, Any]] = None,
    ):
        self.owner = owner
        self.client_id = client_id
        self.access_token = access_token
        self.token_cache_name = token_cache_name
        self.env_token_var = env_token_var
        self.pin = pin
        self.totp_secret = totp_secret
        self.tenant_id = tenant_id
        self.connection_id = connection_id
        self.cache_dir = cache_dir or (Path(__file__).resolve().parent.parent.parent / "data")
        if token_cache and isinstance(token_cache, dict):
            self._merge_token_dict(token_cache)
        self._load_cached_token_if_newer()

    def _merge_token_dict(self, data: Dict[str, Any]) -> None:
        if not self.client_id and data.get("client_id"):
            self.client_id = str(data.get("client_id"))
        cached_tok = data.get("access_token")
        if cached_tok:
            if not self.access_token:
                self.access_token = cached_tok
            elif cached_tok != self.access_token:
                c_info = DhanConnector.get_token_expiry_info(cached_tok)
                cur_info = DhanConnector.get_token_expiry_info(self.access_token)
                if (c_info.get("exp_timestamp") or 0) > (cur_info.get("exp_timestamp") or 0):
                    self.access_token = cached_tok

    def _load_cached_token_if_newer(self):
        cache_file = self.cache_dir / self.token_cache_name
        if cache_file.exists():
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._merge_token_dict(data)
            except Exception as e:
                logger.debug(f"[Dhan - {self.owner}] Error reading cached token: {e}")

    def is_configured(self) -> bool:
        cache_file = self.cache_dir / f"dhan_holdings_{self.owner.lower()}.json"
        has_cached_holdings = cache_file.exists()
        return bool((self.client_id and (self.access_token or (self.pin and self.totp_secret))) or has_cached_holdings)

    def generate_token_via_totp(self) -> bool:
        if not self.client_id or not self.pin or not self.totp_secret:
            return False

        url = "https://auth.dhan.co/app/generateAccessToken"
        try:
            try:
                import pyotp
            except ImportError:
                pyotp = None
            if not pyotp:
                return False
            totp = pyotp.TOTP(self.totp_secret)
            curr_code = totp.now()

            payload = {
                "dhanClientId": self.client_id,
                "pin": self.pin,
                "totp": curr_code,
            }
            logger.info(f"[Dhan - {self.owner}] Generating fresh access token via TOTP headless auth...")
            res = requests.post(url, data=payload, timeout=12)
            if res.status_code == 200:
                data = res.json()
                new_tok = data.get("accessToken")
                if new_tok:
                    self.save_token(new_tok, data.get("expiryTime"))
                    logger.success(f"[Dhan - {self.owner}] Headless token generated via TOTP successfully!")
                    return True
                else:
                    logger.error(f"[Dhan - {self.owner}] generateAccessToken missing accessToken: {data}")
                    return False
            else:
                logger.warning(f"[Dhan - {self.owner}] generateAccessToken failed ({res.status_code}): {res.text}")
                return False
        except Exception as e:
            logger.error(f"[Dhan - {self.owner}] Error in generate_token_via_totp: {e}")
            return False

    def ensure_valid_token(self, base_url: str) -> bool:
        """Ensures a valid token exists via rolling renewal or TOTP headless login."""
        info = DhanConnector.get_token_expiry_info(self.access_token)
        if info.get("is_expired") or not self.access_token:
            if self.pin and self.totp_secret:
                logger.info(f"[Dhan - {self.owner}] Token expired or missing. Auto-generating via TOTP...")
                return self.generate_token_via_totp()
            return False

        if info.get("should_renew"):
            mins = int(info.get("seconds_remaining", 0) / 60)
            logger.info(f"[Dhan - {self.owner}] Token expires in {mins} minutes. Auto-triggering rolling renewal...")
            if self.renew_token(base_url):
                return True
            if self.pin and self.totp_secret:
                logger.info(f"[Dhan - {self.owner}] RenewToken failed; generating fresh token via TOTP...")
                return self.generate_token_via_totp()

        return True

    def save_token(self, new_token: str, expiry_time: Optional[str] = None):
        clean_tok = new_token.strip()
        self.access_token = clean_tok
        token_payload = {
            "owner": self.owner,
            "client_id": self.client_id,
            "access_token": clean_tok,
            "expiry_time": expiry_time,
            "updated_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        }

        cache_file = self.cache_dir / self.token_cache_name
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(token_payload, f, indent=2)
        except Exception as e:
            logger.warning(f"[Dhan - {self.owner}] Could not write token cache file: {e}")

        if self.tenant_id and self.connection_id:
            from modules.tenant_context import update_connection_token

            update_connection_token(self.connection_id, self.tenant_id, token_payload, expires_at=expiry_time)
            return

        # Legacy single-tenant .env persistence
        env_file = Path(__file__).resolve().parent.parent.parent / ".env"
        if self.env_token_var and env_file.exists():
            try:
                content = env_file.read_text(encoding="utf-8")
                pattern = rf"^{self.env_token_var}=.*"
                new_line = f"{self.env_token_var}={clean_tok}"
                if re.search(pattern, content, flags=re.MULTILINE):
                    content = re.sub(pattern, new_line, content, flags=re.MULTILINE)
                else:
                    content += f"\n{new_line}\n"
                env_file.write_text(content, encoding="utf-8")
                logger.info(f"[Dhan - {self.owner}] Persisted updated {self.env_token_var} in .env")
            except Exception as e:
                logger.warning(f"[Dhan - {self.owner}] Could not update .env: {e}")

    def renew_token(self, base_url: str) -> bool:
        if not self.is_configured():
            return False

        url = f"{base_url}/RenewToken"
        headers = {
            "access-token": self.access_token,
            "dhanClientId": self.client_id,
            "Accept": "application/json",
        }

        try:
            logger.info(f"[Dhan - {self.owner}] Calling RenewToken for client {self.client_id}...")
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code == 200:
                data = res.json()
                new_tok = data.get("accessToken")
                if new_tok:
                    self.save_token(new_tok, data.get("expiryTime"))
                    logger.success(f"[Dhan - {self.owner}] Token successfully renewed! Expiry: {data.get('expiryTime')}")
                    return True
                else:
                    logger.error(f"[Dhan - {self.owner}] RenewToken missing accessToken: {data}")
                    return False
            else:
                logger.warning(f"[Dhan - {self.owner}] RenewToken failed ({res.status_code}): {res.text}")
                return False
        except Exception as e:
            logger.error(f"[Dhan - {self.owner}] Exception during RenewToken: {e}")
            return False

    def check_and_renew_token(self, base_url: str) -> bool:
        info = DhanConnector.get_token_expiry_info(self.access_token)
        if info.get("should_renew") or info.get("is_expired") or not self.access_token:
            if self.pin and self.totp_secret:
                logger.info(f"[Dhan - {self.owner}] Proactively auto-renewing token via headless TOTP in background loop...")
                return self.generate_token_via_totp()
            if info.get("should_renew"):
                mins = int(info.get("seconds_remaining", 0) / 60)
                logger.info(f"[Dhan - {self.owner}] Token expires in {mins} minutes. Auto-triggering rolling renewal...")
                return self.renew_token(base_url)
        return False


class DhanConnector(BaseBrokerConnector):
    """
    Multi-Account Connector for DhanHQ Open API v2 with rolling auto-renewal.
    """

    BASE_URL = "https://api.dhan.co/v2"

    def __init__(
        self,
        *,
        accounts: Optional[List[DhanAccountConfig]] = None,
        tenant_id: Optional[str] = None,
        cache_dir: Optional[Path] = None,
        cost_overrides: Optional[List[Dict[str, Any]]] = None,
    ):
        super().__init__(source=BrokerSource.DHAN)
        self.tenant_id = tenant_id
        self.cache_dir = cache_dir or (
            settings.get_tenant_dir(tenant_id, "cache")
            if tenant_id
            else (Path(__file__).resolve().parent.parent.parent / "data")
        )
        self.cost_overrides = list(cost_overrides) if cost_overrides is not None else None

        if accounts is not None:
            self.accounts = list(accounts)
        elif tenant_id:
            self.accounts = self._load_accounts_for_tenant(tenant_id, self.cache_dir)
        else:
            env_accounts: List[DhanAccountConfig] = []
            raw_json = getattr(settings, "DHAN_ACCOUNTS_JSON", "") or ""
            if raw_json.strip():
                try:
                    parsed = json.loads(raw_json)
                    if isinstance(parsed, list):
                        for idx, entry in enumerate(parsed):
                            if not isinstance(entry, dict):
                                continue
                            own = str(entry.get("owner") or f"Member{idx + 1}").strip()
                            env_accounts.append(
                                DhanAccountConfig(
                                    owner=own,
                                    client_id=entry.get("client_id"),
                                    access_token=entry.get("access_token"),
                                    token_cache_name=f"dhan_token_{own.lower()}.json",
                                    pin=entry.get("pin"),
                                    totp_secret=entry.get("totp_secret"),
                                    cache_dir=self.cache_dir,
                                )
                            )
                except Exception as exc:
                    logger.warning(f"[Dhan] Failed parsing DHAN_ACCOUNTS_JSON: {exc}")
            if not env_accounts:
                env_accounts = [
                    DhanAccountConfig(
                        owner="Primary",
                        client_id=settings.DHAN_CLIENT_ID,
                        access_token=settings.DHAN_ACCESS_TOKEN,
                        token_cache_name="dhan_token.json",
                        env_token_var="DHAN_ACCESS_TOKEN",
                        pin=getattr(settings, "DHAN_PIN", None),
                        totp_secret=getattr(settings, "DHAN_TOTP_SECRET", None),
                        cache_dir=self.cache_dir,
                    )
                ]
            self.accounts = env_accounts

    @staticmethod
    def _load_accounts_for_tenant(tenant_id: str, cache_dir: Path) -> List[DhanAccountConfig]:
        from modules.tenant_context import get_tenant_connections

        conns = get_tenant_connections(tenant_id, include_secrets=True, source="DHAN")
        loaded: List[DhanAccountConfig] = []
        for c in conns:
            if not c.get("is_enabled", True):
                continue
            creds = c.get("credentials") or {}
            tok_cache = c.get("token_cache") or {}
            owner = c.get("owner") or "Primary"
            loaded.append(
                DhanAccountConfig(
                    owner=owner,
                    client_id=creds.get("client_id") or tok_cache.get("client_id"),
                    access_token=tok_cache.get("access_token") or creds.get("access_token"),
                    token_cache_name=f"dhan_token_{owner.lower()}_{c['id'][:8]}.json",
                    pin=creds.get("pin"),
                    totp_secret=creds.get("totp_secret"),
                    cache_dir=cache_dir,
                    tenant_id=tenant_id,
                    connection_id=c["id"],
                    token_cache=tok_cache,
                )
            )
        return loaded

    @property
    def client_id(self) -> Optional[str]:
        return self.accounts[0].client_id if self.accounts else None

    @property
    def access_token(self) -> Optional[str]:
        return self.accounts[0].access_token if self.accounts else None

    def is_configured(self) -> bool:
        """Returns True if at least one Dhan account is configured."""
        return any(acc.is_configured() for acc in self.accounts)

    @staticmethod
    def get_token_expiry_info(token: Optional[str] = None) -> Dict[str, Any]:
        """Parses JWT payload to check expiry timestamp and remaining validity."""
        tok = (token or "").strip()
        if not tok or "." not in tok:
            return {"is_expired": True, "seconds_remaining": 0, "exp_datetime": None, "should_renew": False}

        try:
            parts = tok.split(".")
            if len(parts) < 2:
                return {"is_expired": True, "seconds_remaining": 0, "exp_datetime": None, "should_renew": False}

            padded = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
            payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))

            exp = payload.get("exp")
            now = int(time.time())
            rem = exp - now
            return {
                "exp_timestamp": exp,
                "exp_datetime": datetime.fromtimestamp(exp).isoformat() if exp else None,
                "seconds_remaining": max(0, int(rem)),
                "is_expired": rem <= 0,
                "should_renew": 0 < rem <= 14400,  # Auto-renew when under 4 hours remaining
            }
        except Exception as e:
            return {"is_expired": True, "seconds_remaining": 0, "exp_datetime": None, "should_renew": False, "error": str(e)}

    def set_access_token(self, new_token: str, owner: str = "Primary") -> bool:
        """Sets and persists token for a specific account owner."""
        clean_tok = new_token.strip()
        if not clean_tok:
            return False
        acc = next((a for a in self.accounts if a.owner.lower() == owner.lower()), self.accounts[0])
        acc.save_token(clean_tok)
        holdings = self.fetch_holdings()
        return bool(holdings or self.last_status == "connected")

    def renew_token(self, owner: str = "Primary") -> bool:
        """Renews or regenerates token via TOTP for the specified account."""
        acc = next((a for a in self.accounts if a.owner.lower() == owner.lower()), self.accounts[0])
        if acc.pin and acc.totp_secret:
            logger.info(f"[Dhan - {acc.owner}] Regenerating fresh token via TOTP on user request...")
            return acc.generate_token_via_totp()
        return acc.renew_token(self.BASE_URL)

    def check_and_renew_token(self) -> bool:
        """Checks and renews tokens across all configured accounts."""
        renewed_any = False
        for acc in self.accounts:
            if acc.is_configured():
                try:
                    if acc.check_and_renew_token(self.BASE_URL):
                        renewed_any = True
                except Exception as e:
                    logger.debug(f"[Dhan - {acc.owner}] check_and_renew_token error: {e}")
        return renewed_any

    def fetch_holdings(self) -> List[CanonicalHolding]:
        """Fetch holdings across all configured Dhan accounts with rolling auto-renewal and cache fallback."""
        active_accounts = [a for a in self.accounts if a.is_configured()]
        if not active_accounts:
            logger.warning("[Dhan] No Dhan accounts configured. Set DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN in .env.")
            return []

        sgb_summary: Dict[str, Dict[str, Any]] = {}
        transfer_costs: Dict[str, Dict[str, Any]] = {}
        db_overrides_by_owner_sym: Dict[tuple[str, str], Dict[str, Any]] = {}

        overrides_list = self.cost_overrides
        if overrides_list is None and self.tenant_id:
            from modules.tenant_context import get_tenant_cost_overrides

            overrides_list = get_tenant_cost_overrides(self.tenant_id)

        if overrides_list:
            for ov in overrides_list:
                sym_k = str(ov.get("symbol") or "").replace(".NS", "").strip().upper()
                rule = str(ov.get("rule_type") or "").upper()
                lots = ov.get("lots") or []
                total_u = 0.0
                total_c = 0.0
                for lot in lots:
                    q_val = float(str(lot.get("Unit") or lot.get("quantity") or 0.0).strip() or 0.0)
                    a_raw = str(lot.get("Amount") or lot.get("amount") or 0.0).replace("₹", "").replace(",", "").strip()
                    a_val = float(a_raw or 0.0)
                    total_u += q_val
                    total_c += a_val
                if total_u > 0 and total_c > 0:
                    entry = {
                        "total_units": total_u,
                        "total_cost": total_c,
                        "avg_price": total_c / total_u,
                        "donor_label": ov.get("donor_label"),
                        "rule_type": rule,
                    }
                    if rule == "SGB_LEDGER":
                        sgb_summary[sym_k] = entry
                    else:
                        db_overrides_by_owner_sym[(str(ov.get("owner") or "").lower(), sym_k)] = entry

        if not self.tenant_id:
            tsv_path = Path(__file__).resolve().parent.parent.parent / "data" / "tradebooks" / "consolidated_trades_master.tsv"
            if tsv_path.exists():
                acc_tc = defaultdict(lambda: {"qty": 0.0, "cost": 0.0})
                with open(tsv_path, "r", encoding="utf-8") as f:
                    for r in csv.DictReader(f, delimiter="\t"):
                        sym_k = r.get("symbol", "").strip().upper()
                        if sym_k in ('BHINVIT', 'BHINVIT-IV', 'INDUSINVIT', 'INDUS', 'INE0NHL23019'):
                            sym_k = 'INDUSINVIT'
                        q = float(r.get("quantity") or 0.0)
                        amt = float(r.get("amount") or 0.0)
                        tt = r.get("type", "BUY").upper()
                        if tt == "BUY":
                            acc_tc[sym_k]["qty"] += q
                            acc_tc[sym_k]["cost"] += amt
                        elif tt == "SELL":
                            acc_tc[sym_k]["qty"] -= q
                            acc_tc[sym_k]["cost"] -= amt
                for sym_k, d in acc_tc.items():
                    if d["qty"] > 0 and d["cost"] > 0:
                        transfer_costs[sym_k] = {
                            "net_qty": d["qty"],
                            "total_cost": d["cost"],
                            "avg_price": d["cost"] / d["qty"],
                        }

            sgb_tsv = Path(__file__).resolve().parent.parent.parent / "data" / "sgb_transactions_master.tsv"
            if sgb_tsv.exists() and not sgb_summary:
                try:
                    with open(sgb_tsv, "r", encoding="utf-8") as sf:
                        for r in csv.DictReader(sf, delimiter="\t"):
                            s_key = r.get("SYMBOL", "").replace(".NS", "").strip().upper()
                            q_val = float(r.get("Unit", "1").strip() or 1.0)
                            a_str = r.get("Amount", "0").replace("₹", "").replace(",", "").strip()
                            a_val = float(a_str or 0.0)
                            if s_key not in sgb_summary:
                                sgb_summary[s_key] = {"total_units": 0.0, "total_cost": 0.0}
                            sgb_summary[s_key]["total_units"] += q_val
                            sgb_summary[s_key]["total_cost"] += a_val
                    for k, v in sgb_summary.items():
                        v["avg_price"] = (v["total_cost"] / v["total_units"]) if v["total_units"] > 0 else 0.0
                except Exception as se:
                    logger.warning(f"[Dhan] Error reading SGB master TSV: {se}")

        def _adjust_holding_costs(h: CanonicalHolding) -> CanonicalHolding:
            clean_s = h.symbol.replace("-GB", "").replace(".NS", "").strip().upper()
            if h.symbol.upper().startswith("SGB") or clean_s in sgb_summary or (h.name and h.name.upper().startswith("SGB")):
                sgb_info = sgb_summary.get(clean_s) or sgb_summary.get(h.symbol.upper())
                if sgb_info and sgb_info.get("avg_price", 0) > 0:
                    if h.average_price <= 0.01 or h.average_price > 10000 or abs(h.quantity - sgb_info["total_units"]) < 0.01 or (sgb_info.get("donor_label") and h.owner != sgb_info.get("donor_label")):
                        avg_cost = sgb_info["avg_price"]
                        invested = sgb_info["total_cost"] if abs(h.quantity - sgb_info["total_units"]) < 0.01 else (h.quantity * avg_cost)
                        invested = round(invested, 2)
                        avg_cost = round(avg_cost, 2)
                        cur_val = round(h.quantity * h.current_price, 2)
                        pnl = round(cur_val - invested, 2)
                        pnl_pct = round((pnl / invested * 100.0) if invested > 0 else 0.0, 2)
                        h.average_price = avg_cost
                        h.invested_value = invested
                        h.current_value = cur_val
                        h.current_value_inr = cur_val
                        h.unrealized_pnl = pnl
                        h.pnl_percentage = pnl_pct
                        donor_lbl = sgb_info.get("donor_label")
                        if donor_lbl and h.owner and h.owner.lower() != str(donor_lbl).lower():
                            h.amc = f"SGB Master Ledger (Gift from {donor_lbl})"
                return h

            sym_upper = h.symbol.upper()
            db_ov = db_overrides_by_owner_sym.get(((h.owner or "").lower(), sym_upper))
            if db_ov and db_ov.get("avg_price", 0) > 0:
                avg_cost = db_ov["avg_price"]
                invested = round(db_ov["total_cost"] if abs(h.quantity - db_ov["total_units"]) < 0.01 else h.quantity * avg_cost, 2)
                avg_cost = round(avg_cost, 2)
                cur_val = round(h.quantity * h.current_price, 2)
                pnl = round(cur_val - invested, 2)
                h.average_price = avg_cost
                h.invested_value = invested
                h.current_value = cur_val
                h.current_value_inr = cur_val
                h.unrealized_pnl = pnl
                h.pnl_percentage = round((pnl / invested * 100.0) if invested > 0 else 0.0, 2)
                return h

            matched_tc = transfer_costs.get(sym_upper)
            if not matched_tc and sym_upper in ("BHINVIT", "BHINVIT-IV", "INDUSINVIT", "INDUS") and "INDUSINVIT" in transfer_costs:
                matched_tc = transfer_costs["INDUSINVIT"]

            if matched_tc:
                tc = matched_tc
                should_adjust = (
                    h.average_price <= 0.01
                    or abs(h.quantity - tc["net_qty"]) < 0.01
                    or (tc["avg_price"] > 0 and (h.average_price / tc["avg_price"] < 0.85 or h.average_price / tc["avg_price"] > 1.15))
                )
                if should_adjust:
                    avg_cost = tc["avg_price"]
                    invested = tc["total_cost"] if abs(h.quantity - tc["net_qty"]) < 0.01 else (h.quantity * avg_cost)
                    invested = round(invested, 2)
                    avg_cost = round(avg_cost, 2)
                    cur_val = round(h.quantity * h.current_price, 2)
                    pnl = round(cur_val - invested, 2)
                    pnl_pct = round((pnl / invested * 100.0) if invested > 0 else 0.0, 2)
                    h.average_price = avg_cost
                    h.invested_value = invested
                    h.current_value = cur_val
                    h.current_value_inr = cur_val
                    h.unrealized_pnl = pnl
                    h.pnl_percentage = pnl_pct

            return h

        _adjust_sgb_holding = _adjust_holding_costs

        all_holdings: List[CanonicalHolding] = []
        cache_dir = self.cache_dir

        for acc in active_accounts:
            acc_cache_path = cache_dir / f"dhan_holdings_{acc.owner.lower()}.json"

            # If account lacks client_id or token credentials, load directly from snapshot cache
            if not acc.client_id or not (acc.access_token or (acc.pin and acc.totp_secret)):
                if acc_cache_path.exists():
                    try:
                        with open(acc_cache_path, "r", encoding="utf-8") as f:
                            raw_c = json.load(f)
                        cached_h = [_adjust_sgb_holding(CanonicalHolding(**item)) for item in raw_c]
                        all_holdings.extend(cached_h)
                        logger.info(f"[Dhan - {acc.owner}] Restored {len(cached_h)} cached holdings from snapshot fallback.")
                    except Exception as c_err:
                        logger.error(f"[Dhan - {acc.owner}] Failed reading snapshot cache: {c_err}")
                continue

            # Ensure valid token (auto-renewal or TOTP auto-generation)
            acc.ensure_valid_token(self.BASE_URL)

            url = f"{self.BASE_URL}/holdings"
            headers = {
                "access-token": acc.access_token,
                "client-id": acc.client_id,
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
            acc_cache_path = cache_dir / f"dhan_holdings_{acc.owner.lower()}.json"

            try:
                logger.info(f"[Dhan - {acc.owner}] Fetching portfolio holdings (#{acc.client_id})...")
                response = requests.get(url, headers=headers, timeout=15)
                if response.status_code == 401 and acc.pin and acc.totp_secret:
                    logger.warning(f"[Dhan - {acc.owner}] Received 401 Unauthorized. Auto-regenerating token via TOTP...")
                    if acc.generate_token_via_totp():
                        headers["access-token"] = acc.access_token
                        response = requests.get(url, headers=headers, timeout=15)
                response.raise_for_status()
                data = response.json()
                raw_holdings = data if isinstance(data, list) else data.get("data", [])

                acc_holdings = []
                for item in raw_holdings:
                    symbol = item.get("tradingSymbol") or item.get("symbolName", "UNKNOWN")
                    isin = item.get("isin", "")
                    qty = float(item.get("totalQty", 0.0) or item.get("availableQty", 0.0))
                    avg_cost = float(item.get("avgCostPrice", 0.0))
                    ltp = float(item.get("lastTradedPrice", 0.0) or avg_cost)

                    invested = qty * avg_cost

                    # Historical transfer cost adjustments (Sec 49(1) gift/demat transfers)
                    sym_upper = symbol.upper()
                    matched_tc = None
                    if sym_upper in transfer_costs:
                        matched_tc = transfer_costs[sym_upper]
                    elif sym_upper in ("BHINVIT", "BHINVIT-IV", "INDUSINVIT", "INDUS") and "INDUSINVIT" in transfer_costs:
                        matched_tc = transfer_costs["INDUSINVIT"]

                    if matched_tc:
                        tc = matched_tc
                        if abs(qty - tc["net_qty"]) < 0.01:
                            avg_cost = tc["avg_price"]
                            invested = tc["total_cost"]
                        elif avg_cost <= 0.01 or (tc["avg_price"] > 0 and (avg_cost / tc["avg_price"] < 0.85 or avg_cost / tc["avg_price"] > 1.15)):
                            if qty > tc["net_qty"] and avg_cost > 10:
                                rem_qty = qty - tc["net_qty"]
                                invested = tc["total_cost"] + (rem_qty * avg_cost)
                                avg_cost = invested / qty
                            else:
                                avg_cost = tc["avg_price"]
                                invested = qty * avg_cost

                    # SGB Historical Acquisition Cost Adjustment (Gifted SGBs under Sec 49(1))
                    clean_s = symbol.replace('-GB', '').replace('.NS', '').strip().upper()
                    if symbol.upper().startswith("SGB") or clean_s in sgb_summary:
                        sgb_info = sgb_summary.get(clean_s) or sgb_summary.get(symbol.upper())
                        if sgb_info and sgb_info.get("avg_price", 0) > 0:
                            if avg_cost <= 0.01 or avg_cost > 10000 or abs(qty - sgb_info["total_units"]) < 0.01:
                                if abs(qty - sgb_info["total_units"]) < 0.01:
                                    avg_cost = sgb_info["avg_price"]
                                    invested = sgb_info["total_cost"]
                                else:
                                    avg_cost = sgb_info["avg_price"]
                                    invested = qty * avg_cost

                    invested = round(invested, 2)
                    avg_cost = round(avg_cost, 2)
                    current_val = round(qty * ltp, 2)
                    pnl = round(current_val - invested, 2)
                    pnl_pct = round((pnl / invested * 100.0) if invested > 0 else 0.0, 2)

                    close_price = float(item.get("closePrice") or 0.0)
                    day_change = round(ltp - close_price, 2) if close_price > 0 else None
                    day_change_pct = round(((ltp - close_price) / close_price * 100.0), 2) if close_price > 0 else None

                    # Detect asset class
                    from modules.categorizer import KNOWN_INSTRUMENTS
                    known_info = KNOWN_INSTRUMENTS.get(symbol.upper()) or KNOWN_INSTRUMENTS.get(isin)
                    if known_info and "asset_class" in known_info:
                        asset_class = known_info["asset_class"]
                    elif symbol.endswith("BEES") or "ETF" in symbol:
                        asset_class = AssetClass.ETF
                    elif symbol.startswith("SGB") or "GOLD" in symbol or "SILVER" in symbol:
                        asset_class = AssetClass.COMMODITIES
                    elif symbol in ("RIIT", "NXST", "KRT", "ANANTAM", "CITIUSINVT", "INDUSINVIT", "BHINVIT", "PGINVIT", "INDIGRID", "IRBINVIT") or any(reit in symbol or reit in (item.get("securityName") or "").upper() for reit in ("EMBASSY", "MINDSPACE", "BROOKFIELD", "BIRET", "POWERGRID", "PGINVIT", "INDIGRID", "IRBINVIT", "INDUSINVIT", "BHINVIT", "RIIT", "INVIT", "REIT", "RAAJMARG")):
                        asset_class = AssetClass.REIT_INVIT

                    holding = CanonicalHolding(
                        holding_id=f"DHAN:{acc.owner}:{symbol}:{isin}",
                        source=BrokerSource.DHAN,
                        source_account=f"Dhan ({acc.owner} #{acc.client_id})",
                        owner=acc.owner,
                        asset_class=asset_class,
                        symbol=symbol,
                        isin=isin,
                        name=(
                            "Raajmarg Infra Investment Trust" if (symbol == "RIIT" or isin == "INE2PB023011")
                            else (
                                __import__("modules.categorizer", fromlist=["KNOWN_INSTRUMENTS"]).KNOWN_INSTRUMENTS.get(symbol, {}).get("name")
                                or __import__("modules.categorizer", fromlist=["KNOWN_INSTRUMENTS"]).KNOWN_INSTRUMENTS.get(isin, {}).get("name")
                                or item.get("securityName")
                                or symbol
                            )
                        ),
                        quantity=qty,
                        average_price=avg_cost,
                        currency="INR",
                        current_price=ltp,
                        previous_close=close_price if close_price > 0 else None,
                        day_change=day_change,
                        day_change_percentage=day_change_pct,
                        invested_value=round(invested, 2),
                        current_value=round(current_val, 2),
                        unrealized_pnl=round(pnl, 2),
                        pnl_percentage=round(pnl_pct, 2),
                        forex_rate=1.0,
                        current_value_inr=round(current_val, 2),
                    )
                    acc_holdings.append(_adjust_sgb_holding(holding))

                # Persist snapshot cache for this account
                try:
                    acc_cache_path.parent.mkdir(parents=True, exist_ok=True)
                    with open(acc_cache_path, "w", encoding="utf-8") as f:
                        json.dump([h.model_dump() for h in acc_holdings], f, indent=2, default=str)
                except Exception as ce:
                    logger.debug(f"[Dhan - {acc.owner}] Could not save cache: {ce}")

                all_holdings.extend(acc_holdings)
                logger.success(f"[Dhan - {acc.owner}] Ingested {len(acc_holdings)} holdings.")

            except Exception as e:
                logger.error(f"[Dhan - {acc.owner}] Error fetching holdings: {e}")
                # Try fallback cache for this account
                if acc_cache_path.exists():
                    try:
                        with open(acc_cache_path, "r", encoding="utf-8") as f:
                            raw_c = json.load(f)
                        cached_h = [_adjust_sgb_holding(CanonicalHolding(**item)) for item in raw_c]
                        all_holdings.extend(cached_h)
                        logger.warning(f"[Dhan - {acc.owner}] Restored {len(cached_h)} cached holdings from snapshot fallback.")
                    except Exception as c_err:
                        logger.error(f"[Dhan - {acc.owner}] Failed reading snapshot cache: {c_err}")

        # Fallback to legacy single cache if all_holdings empty and legacy cache exists
        legacy_cache = cache_dir / "dhan_holdings_cache.json"
        if not all_holdings and legacy_cache.exists():
            try:
                with open(legacy_cache, "r", encoding="utf-8") as f:
                    raw_c = json.load(f)
                all_holdings = [CanonicalHolding(**item) for item in raw_c]
                logger.warning(f"[Dhan] Restored {len(all_holdings)} holdings from legacy cache.")
            except Exception:
                pass

        # Enrich holdings with previous close and 1-day change via Yahoo Finance if missing
        # Downloads both .NS (NSE) and .BO (BSE) to support scrips like National Stock Exchange (NSE) & BSE-only InvITs/REITs
        try:
            symbols_needing_close = list({
                h.symbol for h in all_holdings
                if (h.previous_close is None or h.previous_close <= 0)
                and h.symbol and not h.symbol.startswith("SGB")
            })
            if symbols_needing_close:
                import yfinance as yf
                all_tickers = [f"{s}.NS" for s in symbols_needing_close] + [f"{s}.BO" for s in symbols_needing_close]
                df = yf.download(" ".join(all_tickers), period="5d", interval="1d", progress=False)
                if not df.empty and "Close" in df:
                    close_df = df["Close"]
                    prev_close_map = {}
                    for s in symbols_needing_close:
                        chosen_col = None
                        if f"{s}.NS" in close_df.columns and not close_df[f"{s}.NS"].dropna().empty:
                            chosen_col = f"{s}.NS"
                        elif f"{s}.BO" in close_df.columns and not close_df[f"{s}.BO"].dropna().empty:
                            chosen_col = f"{s}.BO"

                        if chosen_col:
                            series = close_df[chosen_col].dropna()
                            if len(series) >= 2:
                                prev_close_map[s] = float(series.iloc[-2])
                            elif len(series) == 1:
                                prev_close_map[s] = float(series.iloc[-1])

                    for h in all_holdings:
                        if h.previous_close is None or h.previous_close <= 0:
                            prev = prev_close_map.get(h.symbol)
                            if prev and prev > 0:
                                h.previous_close = round(prev, 2)
                                h.day_change = round(h.current_price - prev, 2)
                                h.day_change_percentage = round((h.current_price - prev) / prev * 100.0, 2)
        except Exception as e:
            logger.debug(f"[Dhan] Error enriching previous close: {e}")

        self.last_status = "connected" if all_holdings else "error"
        self.last_holdings_count = len(all_holdings)
        self.last_error = None
        self.last_synced_at = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
        return all_holdings

    def fetch_trade_history(self, owner: Optional[str] = None, force_reload: bool = False) -> Dict[str, List[Dict[str, Any]]]:
        """
        Fetches full historical tradebook executions from Dhan API for all configured accounts (or specific owner).
        """
        cache_dir = self.cache_dir
        results = {}

        targets = [a for a in self.accounts if a.is_configured()]
        if owner:
            targets = [a for a in targets if a.owner.lower() == owner.lower()]

        for acc in targets:
            cache_path = cache_dir / f"dhan_trades_{acc.owner.lower()}.json"
            if not force_reload and cache_path.exists():
                try:
                    mtime = datetime.fromtimestamp(cache_path.stat().st_mtime)
                    if (datetime.now() - mtime).total_seconds() < 86400:
                        with open(cache_path, "r", encoding="utf-8") as f:
                            cached = json.load(f)
                        if cached:
                            results[acc.owner] = cached
                            continue
                except Exception as ce:
                    logger.debug(f"[Dhan - {acc.owner}] Error reading trades cache: {ce}")

            # Ensure valid token
            acc.ensure_valid_token(self.BASE_URL)
            headers = {
                "access-token": acc.access_token,
                "client-id": acc.client_id,
                "Content-Type": "application/json",
                "Accept": "application/json"
            }

            all_trades = []
            page = 0
            while True:
                url = f"{self.BASE_URL}/trades/2020-01-01/{datetime.now().strftime('%Y-%m-%d')}/{page}"
                try:
                    res = requests.get(url, headers=headers, timeout=12)
                    if res.status_code != 200:
                        break
                    data = res.json()
                    if not isinstance(data, list) or len(data) == 0:
                        break
                    all_trades.extend(data)
                    page += 1
                except Exception as e:
                    logger.error(f"[Dhan - {acc.owner}] Error fetching trades page {page}: {e}")
                    break

            if all_trades:
                try:
                    cache_dir.mkdir(parents=True, exist_ok=True)
                    with open(cache_path, "w", encoding="utf-8") as f:
                        json.dump(all_trades, f, indent=2)
                    logger.success(f"[Dhan - {acc.owner}] Cached {len(all_trades)} historical trades from Dhan API.")
                except Exception as ce:
                    logger.warning(f"[Dhan - {acc.owner}] Error saving trades cache: {ce}")

            results[acc.owner] = all_trades

        return results

