from __future__ import annotations

import json
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import Engine, select

from modules.auth.registry import UserProfile, build_user_profile
from modules.config import settings
from modules.crypto import hash_token
from modules.db.engine import session_scope
from modules.db.models import Invitation, PortfolioMember, Tenant, User


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return slug or f"household-{uuid.uuid4().hex[:6]}"


def create_invitation(
    *,
    invited_by_user: Dict[str, Any],
    email: str,
    invite_type: str = "join_tenant",
    proposed_tenant_name: Optional[str] = None,
    allowed_member_ids: Optional[List[str]] = None,
    role: str = "member",
    expires_hours: int = 72,
    engine: Optional[Engine] = None,
) -> Dict[str, Any]:
    """Create an invite-only onboarding token for a new tenant or existing household member."""
    clean_email = (email or "").lower().strip()
    if not clean_email or "@" not in clean_email:
        raise ValueError("A valid invitee email address is required.")

    clean_type = (invite_type or "join_tenant").strip().lower()
    if clean_type not in ("new_tenant", "join_tenant"):
        raise ValueError("invite_type must be 'new_tenant' or 'join_tenant'.")

    is_platform_admin = bool(invited_by_user.get("is_platform_admin"))
    caller_role = (invited_by_user.get("role") or "").lower()
    caller_tenant_id = invited_by_user.get("tenant_id")
    caller_user_id = invited_by_user.get("user_id")

    if clean_type == "new_tenant":
        if not is_platform_admin:
            raise PermissionError("Platform admin access is required to invite a new tenant.")
        target_tenant_id = None
        eff_role = "tenant_admin"
        eff_allowed = ["*"]
        tenant_label = (proposed_tenant_name or f"{clean_email.split('@')[0].title()} Household").strip()
    else:
        if not is_platform_admin and caller_role not in ("tenant_admin", "super_admin"):
            raise PermissionError("Tenant admin access is required to invite household members.")
        if not caller_tenant_id:
            raise ValueError("Caller tenant_id is missing.")
        target_tenant_id = str(caller_tenant_id)
        eff_role = "tenant_admin" if role == "tenant_admin" else "member"
        eff_allowed = list(allowed_member_ids) if allowed_member_ids else ["*"]
        tenant_label = None

    raw_token = secrets.token_urlsafe(24)
    token_digest = hash_token(raw_token)
    expires_at = (_utc_now() + timedelta(hours=max(1, int(expires_hours)))).isoformat()

    with session_scope(engine=engine) as session:
        existing_user = session.scalar(select(User).where(User.email == clean_email))
        if existing_user is not None:
            raise ValueError(f"{clean_email} already belongs to an active user account.")

        inv = Invitation(
            id=str(uuid.uuid4()),
            email=clean_email,
            invite_type=clean_type,
            tenant_id=target_tenant_id,
            proposed_tenant_name=tenant_label,
            role=eff_role,
            allowed_member_ids_json=json.dumps(eff_allowed),
            token_hash=token_digest,
            invited_by_user_id=caller_user_id if caller_user_id else None,
            expires_at=expires_at,
            accepted_at=None,
            created_at=_utc_now().isoformat(),
        )
        session.add(inv)
        session.flush()
        inv_id = inv.id

    return {
        "id": inv_id,
        "email": clean_email,
        "invite_type": clean_type,
        "tenant_id": target_tenant_id,
        "proposed_tenant_name": tenant_label,
        "role": eff_role,
        "allowed_member_ids": eff_allowed,
        "invite_token": raw_token,
        "expires_at": expires_at,
    }


def accept_invitation_on_login(
    *,
    email: str,
    display_name: str,
    invite_token: Optional[str] = None,
    engine: Optional[Engine] = None,
) -> Optional[UserProfile]:
    """
    Validate and redeem a pending invitation during Google Sign-In.
    Matches by invite_token (if provided) or by email, enforcing email match and expiry.
    """
    clean_email = (email or "").lower().strip()
    if not clean_email:
        return None

    now_iso = _utc_now().isoformat()
    clean_name = (display_name or clean_email.split("@")[0].title()).strip()

    with session_scope(engine=engine) as session:
        inv: Optional[Invitation] = None
        if invite_token:
            inv = session.scalar(
                select(Invitation).where(
                    Invitation.token_hash == hash_token(invite_token.strip()),
                    Invitation.accepted_at.is_(None),
                )
            )
            if inv is not None and inv.email.lower().strip() != clean_email:
                return None
        else:
            inv = session.scalar(
                select(Invitation)
                .where(
                    Invitation.email == clean_email,
                    Invitation.accepted_at.is_(None),
                )
                .order_by(Invitation.created_at.desc())
            )

        if inv is None or inv.expires_at < now_iso:
            return None

        if inv.invite_type == "new_tenant":
            tenant_id = str(uuid.uuid4())
            t_name = (inv.proposed_tenant_name or f"{clean_name} Household").strip()
            slug = _slugify(f"{t_name}-{tenant_id[:6]}")
            tenant = Tenant(
                id=tenant_id,
                name=t_name,
                slug=slug,
                base_currency=settings.BASE_CURRENCY,
                status="active",
            )
            session.add(tenant)
            session.flush()

            session.add(
                PortfolioMember(
                    id=str(uuid.uuid4()),
                    tenant_id=tenant_id,
                    display_name=clean_name,
                    relationship_tag="primary",
                    avatar_icon="👤",
                    match_aliases_json=json.dumps([clean_name.upper()]),
                    is_default=True,
                    sort_order=0,
                )
            )
            user = User(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                email=clean_email,
                display_name=clean_name,
                role="tenant_admin",
                is_platform_admin=False,
                allowed_member_ids_json='["*"]',
                status="active",
            )
            inv.tenant_id = tenant_id
        else:
            if not inv.tenant_id:
                return None
            user = User(
                id=str(uuid.uuid4()),
                tenant_id=inv.tenant_id,
                email=clean_email,
                display_name=clean_name,
                role=inv.role,
                is_platform_admin=False,
                allowed_member_ids_json=inv.allowed_member_ids_json,
                status="active",
            )

        session.add(user)
        inv.accepted_at = now_iso
        session.flush()
        return build_user_profile(session, user)


def list_invitations(
    *,
    tenant_id: Optional[str] = None,
    invite_type: Optional[str] = None,
    engine: Optional[Engine] = None,
) -> List[Dict[str, Any]]:
    """List invitations filtered by tenant_id and/or invite_type."""
    with session_scope(engine=engine) as session:
        stmt = select(Invitation).order_by(Invitation.created_at.desc())
        if tenant_id:
            stmt = stmt.where(Invitation.tenant_id == tenant_id)
        if invite_type:
            stmt = stmt.where(Invitation.invite_type == invite_type)
        rows = session.scalars(stmt).all()
        return [
            {
                "id": r.id,
                "email": r.email,
                "invite_type": r.invite_type,
                "tenant_id": r.tenant_id,
                "proposed_tenant_name": r.proposed_tenant_name,
                "role": r.role,
                "allowed_member_ids": json.loads(r.allowed_member_ids_json or '["*"]'),
                "expires_at": r.expires_at,
                "accepted_at": r.accepted_at,
                "created_at": r.created_at,
            }
            for r in rows
        ]


def revoke_invitation(
    invite_id: str,
    *,
    caller_tenant_id: Optional[str] = None,
    is_platform_admin: bool = False,
    engine: Optional[Engine] = None,
) -> bool:
    """Delete an unaccepted invitation, enforcing tenant boundary unless platform admin."""
    with session_scope(engine=engine) as session:
        inv = session.get(Invitation, invite_id)
        if inv is None or inv.accepted_at is not None:
            return False
        if not is_platform_admin and inv.tenant_id != caller_tenant_id:
            raise PermissionError("Cannot revoke an invitation belonging to another tenant.")
        session.delete(inv)
        return True
