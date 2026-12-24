from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import Engine, select

from modules.config import settings
from modules.crypto import decrypt_json, decrypt_secret, encrypt_json, encrypt_secret
from modules.db.engine import session_scope
from modules.db.models import (
    BrokerConnection,
    CostBasisOverride,
    ManualAsset,
    PortfolioMember,
    ReitPayoutEntry,
    SipMandate,
    Tenant,
    TenantAiConfig,
    TradeTransaction,
    UploadedDocument,
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _mask_secret_ref(value: str) -> str:
    clean = (value or "").strip()
    if not clean:
        return ""
    if "@" in clean:
        local, domain = clean.split("@", 1)
        prefix = local[:2] if len(local) >= 2 else local[:1]
        return f"{prefix}•••@{domain}"
    if len(clean) <= 4:
        return "••••"
    return f"••••{clean[-4:]}"


def resolve_tenant_storage_paths(tenant_id: str) -> Dict[str, Path]:
    """Return validated per-tenant storage directories rooted under DATA_DIR."""
    root = settings.get_tenant_dir(tenant_id)
    return {
        "root": root,
        "statements": settings.get_tenant_dir(tenant_id, "statements"),
        "nps_statements": settings.get_tenant_dir(tenant_id, "statements/nps"),
        "contract_notes": settings.get_tenant_dir(tenant_id, "contract_notes"),
        "provident_fund": settings.get_tenant_dir(tenant_id, "provident_fund"),
        "ppf": settings.get_tenant_dir(tenant_id, "ppf"),
        "superannuation": settings.get_tenant_dir(tenant_id, "superannuation"),
        "indmoney": settings.get_tenant_dir(tenant_id, "indmoney"),
        "paasa": settings.get_tenant_dir(tenant_id, "paasa"),
        "cache": settings.get_tenant_dir(tenant_id, "cache"),
        "ai_doc_analysis": settings.get_tenant_dir(tenant_id, "cache/ai_doc_analysis"),
    }


def get_active_tenant_ids(*, engine: Optional[Engine] = None) -> List[str]:
    """Return all active tenant IDs from DB, falling back to DEFAULT_TENANT_ID if DB unavailable."""
    try:
        with session_scope(engine=engine) as session:
            ids = list(
                session.scalars(select(Tenant.id).where(Tenant.status == "active")).all()
            )
            return ids or [settings.DEFAULT_TENANT_ID]
    except Exception:
        return [settings.DEFAULT_TENANT_ID]


# ---------------------------------------------------------------------------
# Portfolio Members (Household Owners)
# ---------------------------------------------------------------------------


def get_tenant_members(tenant_id: str, *, engine: Optional[Engine] = None) -> List[Dict[str, Any]]:
    try:
        with session_scope(engine=engine) as session:
            rows = session.scalars(
                select(PortfolioMember)
                .where(PortfolioMember.tenant_id == tenant_id)
                .order_by(PortfolioMember.sort_order.asc(), PortfolioMember.display_name.asc())
            ).all()
            return [
                {
                    "id": r.id,
                    "tenant_id": r.tenant_id,
                    "display_name": r.display_name,
                    "relationship_tag": r.relationship_tag,
                    "avatar_icon": r.avatar_icon,
                    "match_aliases": json.loads(r.match_aliases_json or "[]"),
                    "is_default": bool(r.is_default),
                    "sort_order": int(r.sort_order or 0),
                }
                for r in rows
            ]
    except Exception:
        return []


def upsert_tenant_member(
    tenant_id: str,
    display_name: str,
    *,
    member_id: Optional[str] = None,
    relationship_tag: str = "member",
    avatar_icon: str = "👤",
    match_aliases: Optional[List[str]] = None,
    is_default: bool = False,
    sort_order: Optional[int] = None,
    engine: Optional[Engine] = None,
) -> Dict[str, Any]:
    clean_name = (display_name or "").strip()
    if not clean_name:
        raise ValueError("display_name is required.")
    aliases = [str(a).strip() for a in (match_aliases or [clean_name.upper()]) if str(a).strip()]
    with session_scope(engine=engine) as session:
        if member_id:
            row = session.get(PortfolioMember, member_id)
            if row is None or row.tenant_id != tenant_id:
                raise ValueError("Member not found in tenant.")
            row.display_name = clean_name
            row.relationship_tag = relationship_tag
            row.avatar_icon = avatar_icon
            row.match_aliases_json = json.dumps(aliases)
            row.is_default = bool(is_default)
            if sort_order is not None:
                row.sort_order = int(sort_order)
        else:
            existing = session.scalar(
                select(PortfolioMember).where(
                    PortfolioMember.tenant_id == tenant_id,
                    PortfolioMember.display_name == clean_name,
                )
            )
            if existing is not None:
                raise ValueError(f"Member '{clean_name}' already exists.")
            count_existing = len(
                session.scalars(select(PortfolioMember.id).where(PortfolioMember.tenant_id == tenant_id)).all()
            )
            row = PortfolioMember(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                display_name=clean_name,
                relationship_tag=relationship_tag,
                avatar_icon=avatar_icon,
                match_aliases_json=json.dumps(aliases),
                is_default=bool(is_default or count_existing == 0),
                sort_order=int(sort_order if sort_order is not None else count_existing),
            )
            session.add(row)
        session.flush()
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "display_name": row.display_name,
            "relationship_tag": row.relationship_tag,
            "avatar_icon": row.avatar_icon,
            "match_aliases": json.loads(row.match_aliases_json or "[]"),
            "is_default": bool(row.is_default),
            "sort_order": int(row.sort_order or 0),
        }


def delete_tenant_member(tenant_id: str, member_id: str, *, engine: Optional[Engine] = None) -> bool:
    with session_scope(engine=engine) as session:
        row = session.get(PortfolioMember, member_id)
        if row is None or row.tenant_id != tenant_id:
            return False
        session.delete(row)
        return True


# ---------------------------------------------------------------------------
# Broker Connections (Encrypted Credentials & Cached Tokens)
# ---------------------------------------------------------------------------


def get_tenant_connections(
    tenant_id: str,
    *,
    include_secrets: bool = False,
    source: Optional[str] = None,
    engine: Optional[Engine] = None,
) -> List[Dict[str, Any]]:
    try:
        with session_scope(engine=engine) as session:
            members = {
                m.id: m.display_name
                for m in session.scalars(select(PortfolioMember).where(PortfolioMember.tenant_id == tenant_id)).all()
            }
            stmt = select(BrokerConnection).where(BrokerConnection.tenant_id == tenant_id)
            if source:
                stmt = stmt.where(BrokerConnection.source == source.upper().strip())
            rows = session.scalars(stmt.order_by(BrokerConnection.source.asc(), BrokerConnection.account_label.asc())).all()
            out: List[Dict[str, Any]] = []
            for r in rows:
                item: Dict[str, Any] = {
                    "id": r.id,
                    "tenant_id": r.tenant_id,
                    "member_id": r.member_id,
                    "owner": members.get(r.member_id, "Primary"),
                    "source": r.source,
                    "account_label": r.account_label,
                    "account_ref_masked": r.account_ref_masked,
                    "is_enabled": bool(r.is_enabled),
                    "status": r.status,
                    "token_expires_at": r.token_expires_at,
                    "last_synced_at": r.last_synced_at,
                    "last_error": r.last_error,
                    "updated_at": r.updated_at,
                }
                if include_secrets:
                    item["credentials"] = decrypt_json(r.credentials_enc, tenant_id=tenant_id) if r.credentials_enc else {}
                    item["token_cache"] = decrypt_json(r.token_cache_enc, tenant_id=tenant_id) if r.token_cache_enc else {}
                out.append(item)
            return out
    except Exception:
        return []


def upsert_tenant_connection(
    tenant_id: str,
    member_id: str,
    source: str,
    *,
    account_label: str = "Primary",
    account_ref: str = "",
    credentials: Optional[Dict[str, Any]] = None,
    token_cache: Optional[Dict[str, Any]] = None,
    connection_id: Optional[str] = None,
    is_enabled: bool = True,
    engine: Optional[Engine] = None,
) -> Dict[str, Any]:
    clean_source = (source or "").upper().strip()
    if not clean_source:
        raise ValueError("source is required.")

    with session_scope(engine=engine) as session:
        member = session.get(PortfolioMember, member_id)
        if member is None or member.tenant_id != tenant_id:
            raise ValueError("member_id does not belong to tenant.")

        row = session.get(BrokerConnection, connection_id) if connection_id else None
        if row is not None and row.tenant_id != tenant_id:
            raise PermissionError("Connection does not belong to tenant.")

        creds_enc = encrypt_json(credentials or {}, tenant_id=tenant_id) if credentials else ""
        tok_enc = encrypt_json(token_cache or {}, tenant_id=tenant_id) if token_cache else ""
        ref_masked = _mask_secret_ref(account_ref)
        now_iso = _utc_iso()

        if row is None:
            row = BrokerConnection(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                member_id=member_id,
                source=clean_source,
                account_label=account_label.strip() or "Primary",
                account_ref_masked=ref_masked,
                credentials_enc=creds_enc,
                token_cache_enc=tok_enc,
                is_enabled=bool(is_enabled),
                status="connected" if (credentials or token_cache) else "disconnected",
                updated_at=now_iso,
            )
            session.add(row)
        else:
            row.member_id = member_id
            row.source = clean_source
            row.account_label = account_label.strip() or row.account_label
            if ref_masked:
                row.account_ref_masked = ref_masked
            if credentials is not None:
                row.credentials_enc = creds_enc
            if token_cache is not None:
                row.token_cache_enc = tok_enc
            row.is_enabled = bool(is_enabled)
            row.status = "connected" if (row.credentials_enc or row.token_cache_enc) else "disconnected"
            row.updated_at = now_iso
        session.flush()
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "member_id": row.member_id,
            "owner": member.display_name,
            "source": row.source,
            "account_label": row.account_label,
            "account_ref_masked": row.account_ref_masked,
            "is_enabled": bool(row.is_enabled),
            "status": row.status,
            "updated_at": row.updated_at,
        }


def update_connection_token(
    connection_id: str,
    tenant_id: str,
    token_payload: Dict[str, Any],
    *,
    expires_at: Optional[str] = None,
    engine: Optional[Engine] = None,
) -> None:
    """Persist refreshed broker OAuth/session token encrypted under tenant HKDF key."""
    if not connection_id or not tenant_id:
        return
    try:
        with session_scope(engine=engine) as session:
            row = session.get(BrokerConnection, connection_id)
            if row is None or row.tenant_id != tenant_id:
                return
            row.token_cache_enc = encrypt_json(token_payload, tenant_id=tenant_id)
            if expires_at:
                row.token_expires_at = expires_at
            row.status = "connected"
            row.last_synced_at = _utc_iso()
            row.last_error = None
            row.updated_at = _utc_iso()
    except Exception:
        pass


def delete_tenant_connection(tenant_id: str, connection_id: str, *, engine: Optional[Engine] = None) -> bool:
    with session_scope(engine=engine) as session:
        row = session.get(BrokerConnection, connection_id)
        if row is None or row.tenant_id != tenant_id:
            return False
        session.delete(row)
        return True


# ---------------------------------------------------------------------------
# BYOK AI Configuration
# ---------------------------------------------------------------------------


def get_tenant_ai_config(
    tenant_id: str,
    *,
    include_secrets: bool = False,
    engine: Optional[Engine] = None,
) -> Dict[str, Any]:
    default_cfg: Dict[str, Any] = {
        "tenant_id": tenant_id,
        "gemini_model": settings.GEMINI_MODEL,
        "groq_model": settings.GROQ_MODEL,
        "preferred_provider": "auto",
        "has_gemini_key": False,
        "has_groq_key": False,
    }
    if include_secrets:
        default_cfg["gemini_api_key"] = ""
        default_cfg["groq_api_key"] = ""

    try:
        with session_scope(engine=engine) as session:
            row = session.get(TenantAiConfig, tenant_id)
            if row is None:
                return default_cfg
            gem = decrypt_secret(row.gemini_api_key_enc, tenant_id=tenant_id) if row.gemini_api_key_enc else ""
            groq = decrypt_secret(row.groq_api_key_enc, tenant_id=tenant_id) if row.groq_api_key_enc else ""
            cfg: Dict[str, Any] = {
                "tenant_id": tenant_id,
                "gemini_model": row.gemini_model or settings.GEMINI_MODEL,
                "groq_model": row.groq_model or settings.GROQ_MODEL,
                "preferred_provider": row.preferred_provider or "auto",
                "has_gemini_key": bool(gem),
                "has_groq_key": bool(groq),
                "updated_at": row.updated_at,
            }
            if include_secrets:
                cfg["gemini_api_key"] = gem
                cfg["groq_api_key"] = groq
            return cfg
    except Exception:
        return default_cfg


def upsert_tenant_ai_config(
    tenant_id: str,
    *,
    gemini_api_key: Optional[str] = None,
    groq_api_key: Optional[str] = None,
    gemini_model: Optional[str] = None,
    groq_model: Optional[str] = None,
    preferred_provider: Optional[str] = None,
    engine: Optional[Engine] = None,
) -> Dict[str, Any]:
    with session_scope(engine=engine) as session:
        row = session.get(TenantAiConfig, tenant_id)
        now_iso = _utc_iso()
        if row is None:
            row = TenantAiConfig(
                tenant_id=tenant_id,
                gemini_api_key_enc=encrypt_secret(gemini_api_key.strip(), tenant_id=tenant_id) if gemini_api_key else "",
                gemini_model=(gemini_model or settings.GEMINI_MODEL).strip(),
                groq_api_key_enc=encrypt_secret(groq_api_key.strip(), tenant_id=tenant_id) if groq_api_key else "",
                groq_model=(groq_model or settings.GROQ_MODEL).strip(),
                preferred_provider=(preferred_provider or "auto").strip().lower(),
                updated_at=now_iso,
            )
            session.add(row)
        else:
            if gemini_api_key is not None:
                row.gemini_api_key_enc = (
                    encrypt_secret(gemini_api_key.strip(), tenant_id=tenant_id) if gemini_api_key.strip() else ""
                )
            if groq_api_key is not None:
                row.groq_api_key_enc = (
                    encrypt_secret(groq_api_key.strip(), tenant_id=tenant_id) if groq_api_key.strip() else ""
                )
            if gemini_model:
                row.gemini_model = gemini_model.strip()
            if groq_model:
                row.groq_model = groq_model.strip()
            if preferred_provider:
                row.preferred_provider = preferred_provider.strip().lower()
            row.updated_at = now_iso
    return get_tenant_ai_config(tenant_id, include_secrets=False, engine=engine)


# ---------------------------------------------------------------------------
# Manual Assets, SIP Mandates, REIT Payouts, Cost Overrides & Trades
# ---------------------------------------------------------------------------


def get_tenant_manual_assets(
    tenant_id: str,
    *,
    source_type: Optional[str] = None,
    engine: Optional[Engine] = None,
) -> List[Dict[str, Any]]:
    try:
        with session_scope(engine=engine) as session:
            members = {
                m.id: m.display_name
                for m in session.scalars(select(PortfolioMember).where(PortfolioMember.tenant_id == tenant_id)).all()
            }
            stmt = select(ManualAsset).where(ManualAsset.tenant_id == tenant_id)
            if source_type:
                stmt = stmt.where(ManualAsset.source_type == source_type.upper().strip())
            stmt = stmt.order_by(ManualAsset.updated_at.desc())
            rows = session.scalars(stmt).all()
            return [
                {
                    "id": r.id,
                    "tenant_id": r.tenant_id,
                    "member_id": r.member_id,
                    "owner": members.get(r.member_id, "Primary"),
                    "source_type": r.source_type,
                    "label": r.label,
                    "payload": json.loads(r.payload_json or "{}"),
                    "is_enabled": bool(r.is_enabled),
                    "updated_at": r.updated_at,
                }
                for r in rows
            ]
    except Exception:
        return []


def upsert_tenant_manual_asset(
    tenant_id: str,
    member_id: str,
    source_type: str,
    payload: Dict[str, Any],
    *,
    label: str = "Primary",
    is_enabled: bool = True,
    engine: Optional[Engine] = None,
) -> Dict[str, Any]:
    clean_src = (source_type or "").upper().strip()
    clean_lbl = (label or "Primary").strip()
    now_iso = _utc_iso()
    with session_scope(engine=engine) as session:
        member = session.get(PortfolioMember, member_id)
        if member is None or member.tenant_id != tenant_id:
            raise ValueError("member_id does not belong to tenant.")
        row = session.scalar(
            select(ManualAsset).where(
                ManualAsset.tenant_id == tenant_id,
                ManualAsset.member_id == member_id,
                ManualAsset.source_type == clean_src,
                ManualAsset.label == clean_lbl,
            )
        )
        if row is None:
            row = ManualAsset(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                member_id=member_id,
                source_type=clean_src,
                label=clean_lbl,
                payload_json=json.dumps(payload),
                is_enabled=bool(is_enabled),
                updated_at=now_iso,
            )
            session.add(row)
        else:
            row.payload_json = json.dumps(payload)
            row.is_enabled = bool(is_enabled)
            row.updated_at = now_iso
        session.flush()
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "member_id": row.member_id,
            "owner": member.display_name,
            "source_type": row.source_type,
            "label": row.label,
            "payload": payload,
            "is_enabled": bool(row.is_enabled),
            "updated_at": row.updated_at,
        }


def get_tenant_sip_mandates(tenant_id: str, *, engine: Optional[Engine] = None) -> List[Dict[str, Any]]:
    try:
        with session_scope(engine=engine) as session:
            rows = session.scalars(
                select(SipMandate).where(SipMandate.tenant_id == tenant_id, SipMandate.is_active.is_(True))
            ).all()
            out: List[Dict[str, Any]] = []
            for r in rows:
                item = json.loads(r.payload_json or "{}")
                item.setdefault("scheme_name", r.scheme_name)
                item.setdefault("amount", r.amount_inr)
                if r.day_of_month is not None:
                    item.setdefault("day", r.day_of_month)
                out.append(item)
            return out
    except Exception:
        return []


def get_tenant_reit_payouts(tenant_id: str, *, engine: Optional[Engine] = None) -> Dict[str, List[Dict[str, Any]]]:
    try:
        with session_scope(engine=engine) as session:
            rows = session.scalars(
                select(ReitPayoutEntry)
                .where(ReitPayoutEntry.tenant_id == tenant_id)
                .order_by(ReitPayoutEntry.payout_date.asc())
            ).all()
            grouped: Dict[str, List[Dict[str, Any]]] = {}
            for r in rows:
                grouped.setdefault(r.symbol, []).append({
                    "id": r.id,
                    "symbol": r.symbol,
                    "date": r.payout_date,
                    "amount": float(r.amount_inr),
                    "is_included": bool(r.is_included),
                    "description": r.notes or "",
                })
            return grouped
    except Exception:
        return {}


def get_tenant_cost_overrides(tenant_id: str, *, engine: Optional[Engine] = None) -> List[Dict[str, Any]]:
    try:
        with session_scope(engine=engine) as session:
            members = {
                m.id: m.display_name
                for m in session.scalars(select(PortfolioMember).where(PortfolioMember.tenant_id == tenant_id)).all()
            }
            rows = session.scalars(
                select(CostBasisOverride).where(CostBasisOverride.tenant_id == tenant_id)
            ).all()
            return [
                {
                    "id": r.id,
                    "member_id": r.member_id,
                    "owner": members.get(r.member_id, "Primary"),
                    "symbol": r.symbol,
                    "isin": r.isin,
                    "rule_type": r.rule_type,
                    "donor_label": r.donor_label,
                    "lots": json.loads(r.lots_json or "[]"),
                }
                for r in rows
            ]
    except Exception:
        return []


def get_tenant_trades(
    tenant_id: str,
    *,
    owner_name: Optional[str] = None,
    engine: Optional[Engine] = None,
) -> List[Dict[str, Any]]:
    try:
        with session_scope(engine=engine) as session:
            members = {
                m.id: m.display_name
                for m in session.scalars(select(PortfolioMember).where(PortfolioMember.tenant_id == tenant_id)).all()
            }
            stmt = select(TradeTransaction).where(TradeTransaction.tenant_id == tenant_id)
            if owner_name:
                matching_ids = [mid for mid, dname in members.items() if dname.lower() == owner_name.lower().strip()]
                if not matching_ids:
                    return []
                stmt = stmt.where(TradeTransaction.member_id.in_(matching_ids))
            rows = session.scalars(stmt.order_by(TradeTransaction.trade_date.asc())).all()
            return [
                {
                    "id": r.id,
                    "owner": members.get(r.member_id, "Primary"),
                    "source": r.source,
                    "symbol": r.symbol,
                    "isin": r.isin,
                    "trade_date": r.trade_date,
                    "side": r.side,
                    "quantity": float(r.quantity),
                    "price": float(r.price),
                    "amount_inr": float(r.amount_inr),
                    "broker_label": r.broker_label,
                    "raw": json.loads(r.raw_json or "{}"),
                }
                for r in rows
            ]
    except Exception:
        return []


def record_uploaded_document(
    tenant_id: str,
    *,
    doc_type: str,
    original_filename: str,
    storage_rel_path: str,
    file_bytes: bytes,
    member_id: Optional[str] = None,
    parse_status: str = "parsed",
    engine: Optional[Engine] = None,
) -> str:
    """Index an uploaded binary statement/note in Postgres uploaded_documents."""
    sha = hashlib.sha256(file_bytes).hexdigest()
    now_iso = _utc_iso()
    with session_scope(engine=engine) as session:
        existing = session.scalar(
            select(UploadedDocument).where(
                UploadedDocument.tenant_id == tenant_id,
                UploadedDocument.storage_rel_path == storage_rel_path,
            )
        )
        if existing is not None:
            existing.sha256 = sha
            existing.parse_status = parse_status
            existing.uploaded_at = now_iso
            return existing.id
        doc = UploadedDocument(
            id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            member_id=member_id,
            doc_type=doc_type.upper().strip(),
            original_filename=original_filename,
            storage_rel_path=storage_rel_path,
            sha256=sha,
            parse_status=parse_status,
            uploaded_at=now_iso,
        )
        session.add(doc)
        session.flush()
        return doc.id
