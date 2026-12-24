from __future__ import annotations

import json
import re
import uuid
from typing import Any, Dict, List, Optional

from pydantic import BaseModel
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from modules.config import settings
from modules.db.engine import session_scope
from modules.db.models import PortfolioMember, Tenant, User


class UserProfile(BaseModel):
    user_id: str = ""
    tenant_id: str = settings.DEFAULT_TENANT_ID
    email: str
    name: str
    role: str  # "tenant_admin" | "member" | "super_admin"
    is_platform_admin: bool = False
    allowed_member_ids: List[str] = ["*"]
    allowed_owners: List[str] = ["*"]


# Optional in-memory registry overrides (primarily for isolated unit tests)
USER_REGISTRY: Dict[str, Dict[str, Any]] = {}


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return slug or f"tenant-{uuid.uuid4().hex[:8]}"


def _decode_json_list(raw: Optional[str], default: Optional[List[str]] = None) -> List[str]:
    if not raw:
        return list(default or [])
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except json.JSONDecodeError:
        pass
    return list(default or [])


def resolve_allowed_owners_for_user(
    session: Session,
    tenant_id: str,
    allowed_member_ids: List[str],
) -> List[str]:
    """Map stored member UUIDs (or '*') into display names for RBAC portfolio filtering."""
    if not allowed_member_ids or "*" in allowed_member_ids:
        return ["*"]

    members = session.scalars(
        select(PortfolioMember).where(PortfolioMember.tenant_id == tenant_id)
    ).all()
    id_to_name = {m.id: m.display_name for m in members}
    name_lower_to_name = {m.display_name.lower(): m.display_name for m in members}

    resolved: List[str] = []
    for token in allowed_member_ids:
        if token in id_to_name:
            resolved.append(id_to_name[token])
        elif token.lower() in name_lower_to_name:
            resolved.append(name_lower_to_name[token.lower()])
        else:
            resolved.append(token)
    return resolved


def build_user_profile(session: Session, user: User) -> UserProfile:
    """Convert an ORM User row into a resolved UserProfile."""
    allowed_ids = _decode_json_list(user.allowed_member_ids_json, default=["*"])
    allowed_owners = resolve_allowed_owners_for_user(session, user.tenant_id, allowed_ids)
    return UserProfile(
        user_id=user.id,
        tenant_id=user.tenant_id,
        email=user.email,
        name=user.display_name,
        role=user.role,
        is_platform_admin=bool(user.is_platform_admin),
        allowed_member_ids=allowed_ids,
        allowed_owners=allowed_owners,
    )


def _bootstrap_initial_admin_if_empty(
    session: Session,
    email: str,
) -> Optional[User]:
    """
    On a completely empty installation (zero tenants), auto-provision Tenant #1
    when BOOTSTRAP_ADMIN_EMAIL signs in for the first time.
    """
    bootstrap_email = (settings.BOOTSTRAP_ADMIN_EMAIL or "").lower().strip()
    if not bootstrap_email or email != bootstrap_email:
        return None

    existing_tenant = session.scalar(select(Tenant.id).limit(1))
    if existing_tenant is not None:
        return None

    display = email.split("@")[0].split(".")[0].title() or "Admin"
    tenant_id = settings.DEFAULT_TENANT_ID
    tenant = Tenant(
        id=tenant_id,
        name="Primary Household",
        slug=_slugify(f"primary-{tenant_id[:8]}"),
        base_currency=settings.BASE_CURRENCY,
        status="active",
    )
    session.add(tenant)
    session.flush()

    member = PortfolioMember(
        id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        display_name=display,
        relationship_tag="primary",
        avatar_icon="👤",
        match_aliases_json=json.dumps([display.upper()]),
        is_default=True,
        sort_order=0,
    )
    session.add(member)

    user = User(
        id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        email=email,
        display_name=display,
        role="tenant_admin",
        is_platform_admin=True,
        allowed_member_ids_json='["*"]',
        status="active",
    )
    session.add(user)
    session.flush()
    return user


def get_user_access(email: str, *, engine: Optional[Engine] = None) -> Optional[UserProfile]:
    """
    Look up user access by email in USER_REGISTRY overrides or PostgreSQL/SQLite DB.
    Returns None if email is not authorized.
    """
    if not email:
        return None
    normalized_email = email.lower().strip()

    override = USER_REGISTRY.get(normalized_email)
    if override:
        allowed_owners = list(override.get("allowed_owners", ["*"]))
        return UserProfile(
            user_id=override.get("user_id", f"mem-{normalized_email}"),
            tenant_id=override.get("tenant_id", settings.DEFAULT_TENANT_ID),
            email=normalized_email,
            name=override.get("name", normalized_email.split("@")[0].title()),
            role=override.get("role", "member"),
            is_platform_admin=bool(override.get("is_platform_admin", False)),
            allowed_member_ids=list(override.get("allowed_member_ids", allowed_owners)),
            allowed_owners=allowed_owners,
        )

    try:
        with session_scope(engine=engine) as session:
            user = session.scalar(
                select(User).where(User.email == normalized_email, User.status == "active")
            )
            if user is None:
                user = _bootstrap_initial_admin_if_empty(session, normalized_email)
            if user is None:
                return None
            return build_user_profile(session, user)
    except Exception:
        return None


def get_tenant_member_names(
    tenant_id: str,
    *,
    engine: Optional[Engine] = None,
) -> List[str]:
    """Return ordered portfolio member display names for the given tenant."""
    if not tenant_id:
        return []
    try:
        with session_scope(engine=engine) as session:
            rows = session.scalars(
                select(PortfolioMember)
                .where(PortfolioMember.tenant_id == tenant_id)
                .order_by(PortfolioMember.sort_order.asc(), PortfolioMember.display_name.asc())
            ).all()
            return [r.display_name for r in rows]
    except Exception:
        return []


def get_tenant_summary(
    tenant_id: str,
    *,
    engine: Optional[Engine] = None,
) -> Optional[Dict[str, Any]]:
    """Return basic metadata for a tenant and its configured members."""
    if not tenant_id:
        return None
    try:
        with session_scope(engine=engine) as session:
            tenant = session.get(Tenant, tenant_id)
            if tenant is None:
                return None
            members = session.scalars(
                select(PortfolioMember)
                .where(PortfolioMember.tenant_id == tenant_id)
                .order_by(PortfolioMember.sort_order.asc(), PortfolioMember.display_name.asc())
            ).all()
            return {
                "tenant_id": tenant.id,
                "name": tenant.name,
                "slug": tenant.slug,
                "base_currency": tenant.base_currency,
                "members": [
                    {
                        "id": m.id,
                        "display_name": m.display_name,
                        "relationship_tag": m.relationship_tag,
                        "avatar_icon": m.avatar_icon,
                        "is_default": bool(m.is_default),
                    }
                    for m in members
                ],
            }
    except Exception:
        return None


def register_member(
    email: str,
    name: str,
    allowed_owners: List[str],
    role: str = "member",
    tenant_id: Optional[str] = None,
    is_platform_admin: bool = False,
    *,
    engine: Optional[Engine] = None,
) -> UserProfile:
    """Register or update a user in DB (or in-memory override when no engine is active)."""
    normalized_email = email.lower().strip()
    tid = (tenant_id or settings.DEFAULT_TENANT_ID).strip()

    if engine is None and not settings.DATABASE_URL:
        USER_REGISTRY[normalized_email] = {
            "user_id": f"mem-{normalized_email}",
            "tenant_id": tid,
            "name": name,
            "role": role,
            "is_platform_admin": is_platform_admin,
            "allowed_owners": allowed_owners,
            "allowed_member_ids": allowed_owners,
        }
        return get_user_access(normalized_email)  # type: ignore[return-value]

    with session_scope(engine=engine) as session:
        if session.get(Tenant, tid) is None:
            session.add(
                Tenant(
                    id=tid,
                    name="Household",
                    slug=_slugify(f"household-{tid[:8]}"),
                    base_currency=settings.BASE_CURRENCY,
                    status="active",
                )
            )
            session.flush()

        user = session.scalar(select(User).where(User.email == normalized_email))
        if user is None:
            user = User(
                id=str(uuid.uuid4()),
                tenant_id=tid,
                email=normalized_email,
                display_name=name,
                role=role,
                is_platform_admin=is_platform_admin,
                allowed_member_ids_json=json.dumps(allowed_owners),
                status="active",
            )
            session.add(user)
        else:
            user.tenant_id = tid
            user.display_name = name
            user.role = role
            user.is_platform_admin = is_platform_admin
            user.allowed_member_ids_json = json.dumps(allowed_owners)
            user.status = "active"
        session.flush()
        return build_user_profile(session, user)
