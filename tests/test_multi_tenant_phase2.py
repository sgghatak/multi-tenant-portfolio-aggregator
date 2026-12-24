import json
import sys
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.auth.invites import (
    accept_invitation_on_login,
    create_invitation,
    list_invitations,
    revoke_invitation,
)
from modules.auth.registry import get_tenant_member_names, get_user_access, register_member
from modules.auth.service import complete_totp_verification, create_token, process_google_login
from modules.auth.totp import get_current_totp
from modules.config import settings
from modules.db.engine import create_db_engine, session_scope
from modules.db.models import Base, PortfolioMember


def test_bootstrap_admin_on_empty_db():
    with tempfile.TemporaryDirectory() as tmpdir:
        engine = create_db_engine(f"sqlite:///{(Path(tmpdir) / 'bootstrap.db').as_posix()}")
        Base.metadata.create_all(engine)

        prev_admin = settings.BOOTSTRAP_ADMIN_EMAIL
        settings.BOOTSTRAP_ADMIN_EMAIL = "owner@example.com"
        try:
            # Non-bootstrap email must NOT auto-provision
            assert get_user_access("stranger@example.com", engine=engine) is None

            # Bootstrap email auto-provisions Tenant #1 on empty DB
            profile = get_user_access("owner@example.com", engine=engine)
            assert profile is not None
            assert profile.is_platform_admin is True
            assert profile.role == "tenant_admin"
            assert profile.tenant_id == settings.DEFAULT_TENANT_ID
            assert get_tenant_member_names(profile.tenant_id, engine=engine) == ["Owner"]
        finally:
            settings.BOOTSTRAP_ADMIN_EMAIL = prev_admin


def test_invite_only_new_tenant_and_member_rbac():
    with tempfile.TemporaryDirectory() as tmpdir:
        engine = create_db_engine(f"sqlite:///{(Path(tmpdir) / 'invites.db').as_posix()}")
        Base.metadata.create_all(engine)

        p_admin = register_member(
            "platform@example.com",
            "Platform Admin",
            ["*"],
            role="tenant_admin",
            tenant_id="tenant-1",
            is_platform_admin=True,
            engine=engine,
        )
        caller_p_admin = p_admin.model_dump()

        # Non-platform-admin cannot create new_tenant invite
        t2_non_admin = {"user_id": "u-x", "tenant_id": "tenant-x", "role": "tenant_admin", "is_platform_admin": False}
        with pytest.raises(PermissionError):
            create_invitation(
                invited_by_user=t2_non_admin,
                email="bob@example.com",
                invite_type="new_tenant",
                engine=engine,
            )

        # Platform admin invites Bob as a new tenant admin
        inv = create_invitation(
            invited_by_user=caller_p_admin,
            email="bob@example.com",
            invite_type="new_tenant",
            proposed_tenant_name="Bob Household",
            engine=engine,
        )
        assert inv["invite_token"]

        # Wrong email cannot redeem Bob's invite token
        assert (
            accept_invitation_on_login(
                email="eve@example.com",
                display_name="Eve",
                invite_token=inv["invite_token"],
                engine=engine,
            )
            is None
        )

        # Bob redeems invite and gets an isolated tenant
        bob_profile = accept_invitation_on_login(
            email="bob@example.com",
            display_name="Bob",
            invite_token=inv["invite_token"],
            engine=engine,
        )
        assert bob_profile is not None
        assert bob_profile.tenant_id != "tenant-1"
        assert bob_profile.role == "tenant_admin"
        assert bob_profile.is_platform_admin is False

        # Re-using the same invite token must fail
        assert (
            accept_invitation_on_login(
                email="bob@example.com",
                display_name="Bob",
                invite_token=inv["invite_token"],
                engine=engine,
            )
            is None
        )

        # Add a second portfolio_member ("Spouse") in Bob's tenant, then invite Spouse restricted to her member UUID
        with session_scope(engine=engine) as session:
            spouse_member_id = str(uuid.uuid4())
            session.add(
                PortfolioMember(
                    id=spouse_member_id,
                    tenant_id=bob_profile.tenant_id,
                    display_name="BobSpouse",
                    relationship_tag="spouse",
                    match_aliases_json='["BOBSPOUSE"]',
                    is_default=False,
                    sort_order=1,
                )
            )

        inv_member = create_invitation(
            invited_by_user=bob_profile.model_dump(),
            email="spouse@example.com",
            invite_type="join_tenant",
            allowed_member_ids=[spouse_member_id],
            role="member",
            engine=engine,
        )
        spouse_profile = accept_invitation_on_login(
            email="spouse@example.com",
            display_name="BobSpouse",
            engine=engine,  # Also works via email match without passing token explicitly
        )
        assert spouse_profile is not None
        assert spouse_profile.tenant_id == bob_profile.tenant_id
        assert spouse_profile.role == "member"
        assert spouse_profile.allowed_member_ids == [spouse_member_id]
        assert spouse_profile.allowed_owners == ["BobSpouse"]

        # Cross-tenant revoke protection
        inv_pending = create_invitation(
            invited_by_user=bob_profile.model_dump(),
            email="child@example.com",
            invite_type="join_tenant",
            engine=engine,
        )
        with pytest.raises(PermissionError):
            revoke_invitation(inv_pending["id"], caller_tenant_id="tenant-1", is_platform_admin=False, engine=engine)
        assert revoke_invitation(inv_pending["id"], caller_tenant_id=bob_profile.tenant_id, engine=engine) is True
        assert len(list_invitations(tenant_id=bob_profile.tenant_id, engine=engine)) == 2


def test_full_totp_session_includes_tenant_id():
    with tempfile.TemporaryDirectory() as tmpdir:
        engine = create_db_engine(f"sqlite:///{(Path(tmpdir) / 'flow.db').as_posix()}")
        Base.metadata.create_all(engine)

        prev_key = settings.AUTH_ENCRYPTION_KEY
        prev_jwt = settings.AUTH_JWT_SECRET
        settings.AUTH_ENCRYPTION_KEY = "phase2-test-enc-key-32-bytes-ok"
        settings.AUTH_JWT_SECRET = "phase2-test-jwt-secret-key"
        try:
            register_member(
                "alice@example.com",
                "Alice",
                ["*"],
                role="tenant_admin",
                tenant_id="tenant-alice",
                is_platform_admin=True,
                engine=engine,
            )

            fake_google_resp = {
                "email": "alice@example.com",
                "email_verified": "true",
                "name": "Alice",
                "aud": settings.GOOGLE_CLIENT_ID or "",
            }
            with patch("modules.auth.service.verify_google_id_token", return_value=(True, {
                "user_id": "u-alice",
                "tenant_id": "tenant-alice",
                "email": "alice@example.com",
                "name": "Alice",
                "picture": "",
                "role": "tenant_admin",
                "is_platform_admin": True,
                "allowed_member_ids": ["*"],
                "allowed_owners": ["*"],
            }, "")):
                step1 = process_google_login("fake-id-tok", engine=engine)
                assert step1["success"] is True
                assert step1["status"] == "SETUP_REQUIRED"

                code = get_current_totp(step1["secret"])
                step2 = complete_totp_verification(step1["pre_auth_token"], code, engine=engine)
                assert step2["success"] is True
                assert step2["user"]["tenant_id"] == "tenant-alice"
                assert step2["user"]["is_platform_admin"] is True
        finally:
            settings.AUTH_ENCRYPTION_KEY = prev_key
            settings.AUTH_JWT_SECRET = prev_jwt


def test_api_invite_endpoints_and_me():
    from fastapi.testclient import TestClient
    import api as api_mod

    with tempfile.TemporaryDirectory() as tmpdir:
        db_url = f"sqlite:///{(Path(tmpdir) / 'api_phase2.db').as_posix()}"
        engine = create_db_engine(db_url)
        Base.metadata.create_all(engine)

        prev_url = settings.DATABASE_URL
        prev_jwt = settings.AUTH_JWT_SECRET
        settings.DATABASE_URL = db_url
        settings.AUTH_JWT_SECRET = "api-test-jwt-secret"

        try:
            with patch("modules.db.engine.get_engine", return_value=engine), \
                 patch("modules.auth.registry.session_scope", wraps=lambda **kw: __import__("modules.db.engine", fromlist=["session_scope"]).session_scope(engine=engine)), \
                 patch("modules.auth.invites.session_scope", wraps=lambda **kw: __import__("modules.db.engine", fromlist=["session_scope"]).session_scope(engine=engine)):
                p_admin = register_member(
                    "padmin@example.com",
                    "PAdmin",
                    ["*"],
                    role="tenant_admin",
                    tenant_id="t-main",
                    is_platform_admin=True,
                    engine=engine,
                )
                tok_admin = create_token({
                    "sub": p_admin.email,
                    "user_id": p_admin.user_id,
                    "tenant_id": p_admin.tenant_id,
                    "name": p_admin.name,
                    "role": p_admin.role,
                    "is_platform_admin": True,
                    "allowed_member_ids": ["*"],
                    "allowed_owners": ["*"],
                    "type": "session",
                })

                client = TestClient(api_mod.app)
                me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok_admin}"})
                assert me_res.status_code == 200
                assert me_res.json()["tenant_id"] == "t-main"
                assert me_res.json()["is_platform_admin"] is True

                inv_res = client.post(
                    "/api/admin/invitations",
                    headers={"Authorization": f"Bearer {tok_admin}"},
                    json={"email": "newtenant@example.com", "proposed_tenant_name": "New Household"},
                )
                assert inv_res.status_code == 200
                assert inv_res.json()["invitation"]["invite_type"] == "new_tenant"

                member_tok = create_token({
                    "sub": "mem@example.com",
                    "user_id": "u-mem",
                    "tenant_id": "t-main",
                    "name": "Mem",
                    "role": "member",
                    "is_platform_admin": False,
                    "allowed_member_ids": ["m1"],
                    "allowed_owners": ["Mem"],
                    "type": "session",
                })
                forbidden = client.post(
                    "/api/admin/invitations",
                    headers={"Authorization": f"Bearer {member_tok}"},
                    json={"email": "x@example.com"},
                )
                assert forbidden.status_code == 403
        finally:
            settings.DATABASE_URL = prev_url
            settings.AUTH_JWT_SECRET = prev_jwt
