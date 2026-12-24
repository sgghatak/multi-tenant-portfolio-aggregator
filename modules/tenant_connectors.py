from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from modules.aggregator import PortfolioAggregator
from modules.connectors.cams_kfintech import CamsKfintechConnector
from modules.connectors.cash import CashConnector
from modules.connectors.dhan import DhanAccountConfig, DhanConnector
from modules.connectors.epf import EPFConnector
from modules.connectors.gratuity import GratuityConnector
from modules.connectors.indmoney import IndmoneyConnector
from modules.connectors.insurance import InsuranceConnector
from modules.connectors.kite import KiteConnector
from modules.connectors.nps import NPSConnector
from modules.connectors.paasa import PaasaConnector
from modules.connectors.ppf import PPFConnector
from modules.connectors.superannuation import SuperannuationConnector
from modules.tenant_context import (
    get_tenant_connections,
    get_tenant_cost_overrides,
    get_tenant_manual_assets,
    get_tenant_members,
    resolve_tenant_storage_paths,
)


@dataclass
class TenantRuntime:
    tenant_id: str
    member_names: List[str]
    default_owner: str
    dhan: DhanConnector
    kite: KiteConnector
    cams: CamsKfintechConnector
    nps: NPSConnector
    epf: EPFConnector
    saf: SuperannuationConnector
    ppf: PPFConnector
    gratuity: GratuityConnector
    insurance: InsuranceConnector
    cash: CashConnector
    indmoney: IndmoneyConnector
    paasa: PaasaConnector
    aggregator: PortfolioAggregator


class TenantConnectorFactory:
    """Builds strictly isolated, DB-configured connector & aggregator runtimes per tenant."""

    @staticmethod
    def for_tenant(tenant_id: str) -> TenantRuntime:
        members = get_tenant_members(tenant_id)
        member_names = [m["display_name"] for m in members]
        default_member = next((m for m in members if m.get("is_default")), members[0] if members else None)
        default_owner = default_member["display_name"] if default_member else "Primary"
        default_member_id = default_member["id"] if default_member else None
        member_aliases = {m["display_name"]: m.get("match_aliases", []) for m in members}

        paths = resolve_tenant_storage_paths(tenant_id)
        conns = get_tenant_connections(tenant_id, include_secrets=True)
        manual_rows = get_tenant_manual_assets(tenant_id)
        cost_overrides = get_tenant_cost_overrides(tenant_id)

        conns_by_src: Dict[str, List[Dict[str, Any]]] = {}
        for c in conns:
            if c.get("is_enabled", True):
                conns_by_src.setdefault(str(c["source"]).upper(), []).append(c)

        manual_by_type: Dict[str, Dict[str, Any]] = {}
        for m in manual_rows:
            if m.get("is_enabled", True):
                manual_by_type.setdefault(str(m["source_type"]).upper(), m)

        # 1. Dhan multi-account
        dhan_accounts: List[DhanAccountConfig] = []
        for c in conns_by_src.get("DHAN", []):
            creds = c.get("credentials") or {}
            tok_cache = c.get("token_cache") or {}
            owner = c.get("owner") or default_owner
            dhan_accounts.append(
                DhanAccountConfig(
                    owner=owner,
                    client_id=creds.get("client_id") or tok_cache.get("client_id"),
                    access_token=tok_cache.get("access_token") or creds.get("access_token"),
                    token_cache_name=f"dhan_token_{owner.lower()}_{c['id'][:8]}.json",
                    pin=creds.get("pin"),
                    totp_secret=creds.get("totp_secret"),
                    cache_dir=paths["cache"],
                    tenant_id=tenant_id,
                    connection_id=c["id"],
                    token_cache=tok_cache,
                )
            )
        dhan = DhanConnector(
            accounts=dhan_accounts,
            tenant_id=tenant_id,
            cache_dir=paths["cache"],
            cost_overrides=cost_overrides,
        )

        # 2. Zerodha Kite
        kite_conns = conns_by_src.get("ZERODHA", [])
        kite_c = kite_conns[0] if kite_conns else None
        kite = KiteConnector(
            credentials=(kite_c.get("credentials") if kite_c else {}),
            token_cache=(kite_c.get("token_cache") if kite_c else {}),
            cache_dir=paths["cache"],
            tenant_id=tenant_id,
            connection_id=(kite_c["id"] if kite_c else None),
            owner=(kite_c.get("owner") if kite_c else default_owner),
        )

        # 3. CAMS / KFintech (collect CAS PDF passwords across CAMS_IMAP connections)
        cas_passwords: List[str] = []
        for c in conns_by_src.get("CAMS_IMAP", []):
            pwd = (c.get("credentials") or {}).get("cas_pdf_password")
            if pwd and pwd not in cas_passwords:
                cas_passwords.append(pwd)
        cams = CamsKfintechConnector(
            statement_dir=paths["statements"],
            cache_dir=paths["cache"],
            password=",".join(cas_passwords),
            member_aliases=member_aliases,
            default_owner=default_owner,
            tenant_id=tenant_id,
        )

        # 4. NPS, EPF, SAF, PPF
        nps = NPSConnector(
            statement_dir=paths["nps_statements"],
            cache_dir=paths["cache"],
            tenant_id=tenant_id,
            owner=default_owner,
            password=",".join(cas_passwords),
        )
        epf = EPFConnector(pf_dir=paths["provident_fund"], tenant_id=tenant_id, owner=default_owner)
        saf = SuperannuationConnector(saf_dir=paths["superannuation"], tenant_id=tenant_id, owner=default_owner)
        ppf_meta = manual_by_type.get("PPF_META", {})
        ppf = PPFConnector(
            ppf_dir=paths["ppf"],
            tenant_id=tenant_id,
            password=(ppf_meta.get("payload") or {}).get("pdf_password", ""),
            member_aliases=member_aliases,
            default_owner=default_owner,
        )

        # 5. Manual assets (Gratuity, Insurance, Cash)
        grat_row = manual_by_type.get("GRATUITY")
        gratuity = GratuityConnector(
            tenant_id=tenant_id,
            member_id=(grat_row["member_id"] if grat_row else default_member_id),
            owner=(grat_row["owner"] if grat_row else default_owner),
            initial_payload=(grat_row["payload"] if grat_row else {}),
        )
        ins_row = manual_by_type.get("INSURANCE")
        insurance = InsuranceConnector(
            tenant_id=tenant_id,
            member_id=(ins_row["member_id"] if ins_row else default_member_id),
            owner=(ins_row["owner"] if ins_row else default_owner),
            initial_payload=(ins_row["payload"] if ins_row else {}),
        )
        cash_row = manual_by_type.get("CASH")
        cash = CashConnector(
            tenant_id=tenant_id,
            member_id=(cash_row["member_id"] if cash_row else default_member_id),
            owner=(cash_row["owner"] if cash_row else default_owner),
            initial_payload=(cash_row["payload"] if cash_row else {}),
        )

        # 6. Overseas (INDmoney & Paasa/IBKR)
        indmoney = IndmoneyConnector(data_dir=paths["indmoney"], tenant_id=tenant_id, owner=default_owner)
        paasa_conns = conns_by_src.get("PAASA", [])
        paasa_c = paasa_conns[0] if paasa_conns else None
        paasa = PaasaConnector(
            paasa_dir=paths["paasa"],
            credentials=(paasa_c.get("credentials") if paasa_c else {}),
            tenant_id=tenant_id,
            owner=(paasa_c.get("owner") if paasa_c else default_owner),
        )

        connectors = [
            dhan,
            kite,
            cams,
            nps,
            epf,
            saf,
            ppf,
            gratuity,
            insurance,
            cash,
            indmoney,
            paasa,
        ]
        aggregator = PortfolioAggregator(connectors=connectors, member_names=member_names, tenant_id=tenant_id)
        return TenantRuntime(
            tenant_id=tenant_id,
            member_names=member_names,
            default_owner=default_owner,
            dhan=dhan,
            kite=kite,
            cams=cams,
            nps=nps,
            epf=epf,
            saf=saf,
            ppf=ppf,
            gratuity=gratuity,
            insurance=insurance,
            cash=cash,
            indmoney=indmoney,
            paasa=paasa,
            aggregator=aggregator,
        )
