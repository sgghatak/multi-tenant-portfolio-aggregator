import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """Set up an isolated SQLite DB, DATA_DIR, master key, and two tenants."""
    db_file = tmp_path / "phase3_test.db"
    data_dir = tmp_path / "tenant_data"
    data_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    from cryptography.fernet import Fernet as _Fernet
    _test_enc_key = _Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("AUTH_ENCRYPTION_KEY", _test_enc_key)
    monkeypatch.setenv("AUTH_JWT_SECRET", "test-jwt-secret-key-phase3-0001")
    monkeypatch.setenv("APP_SECRET_KEY", "test-master-secret-key-phase3-0001")
    monkeypatch.setenv("AUTH_SECRET_KEY", "test-jwt-secret-key-phase3-0001")
    monkeypatch.setenv("GROQ_API_KEY", "env-global-groq-should-not-leak-to-tenant-b")
    monkeypatch.setenv("GEMINI_API_KEY", "env-global-gemini-should-not-leak-to-tenant-b")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")

    from modules.config import Settings, settings
    monkeypatch.setattr(Settings, "DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setattr(Settings, "DATA_DIR", data_dir)
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setattr(settings, "DATA_DIR", data_dir)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "env-global-groq-should-not-leak-to-tenant-b")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "env-global-gemini-should-not-leak-to-tenant-b")
    monkeypatch.setattr(Settings, "AUTH_ENCRYPTION_KEY", _test_enc_key)
    monkeypatch.setattr(Settings, "AUTH_JWT_SECRET", "test-jwt-secret-key-phase3-0001")
    monkeypatch.setattr(settings, "AUTH_ENCRYPTION_KEY", _test_enc_key)
    monkeypatch.setattr(settings, "AUTH_JWT_SECRET", "test-jwt-secret-key-phase3-0001")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")

    import modules.db.engine as db_engine
    for _eng in db_engine._CACHED_ENGINES.values():
        _eng.dispose()
    db_engine._CACHED_ENGINES.clear()
    engine = db_engine.get_engine(f"sqlite:///{db_file.as_posix()}")

    from modules.db.models import Base, Tenant, User, PortfolioMember
    Base.metadata.create_all(engine)

    with db_engine.session_scope(engine=engine) as session:
        session.add_all([
            Tenant(
                id="tenant-a",
                slug="alpha-family",
                name="Alpha Family",
                status="active",
                created_at="2026-01-01T00:00:00+00:00",
            ),
            Tenant(
                id="tenant-b",
                slug="beta-family",
                name="Beta Family",
                status="active",
                created_at="2026-01-01T00:00:00+00:00",
            ),
        ])
        session.add_all([
            PortfolioMember(
                id="mem-a-1",
                tenant_id="tenant-a",
                display_name="Alice",
                relationship_tag="self",
                match_aliases_json='["ALICE"]',
                is_default=True,
                sort_order=0,
                created_at="2026-01-01T00:00:00+00:00",
            ),
            PortfolioMember(
                id="mem-a-2",
                tenant_id="tenant-a",
                display_name="Bob",
                relationship_tag="spouse",
                match_aliases_json='["BOB"]',
                is_default=False,
                sort_order=1,
                created_at="2026-01-01T00:00:00+00:00",
            ),
            PortfolioMember(
                id="mem-b-1",
                tenant_id="tenant-b",
                display_name="Charlie",
                relationship_tag="self",
                match_aliases_json='["CHARLIE"]',
                is_default=True,
                sort_order=0,
                created_at="2026-01-01T00:00:00+00:00",
            ),
        ])
        session.add_all([
            User(
                id="usr-a-admin",
                tenant_id="tenant-a",
                email="alice@alpha.test",
                display_name="Alice Admin",
                role="tenant_admin",
                is_platform_admin=False,
                allowed_member_ids_json='["*"]',
                created_at="2026-01-01T00:00:00+00:00",
            ),
            User(
                id="usr-a-member",
                tenant_id="tenant-a",
                email="bob@alpha.test",
                display_name="Bob Viewer",
                role="member",
                is_platform_admin=False,
                allowed_member_ids_json='["Bob"]',
                created_at="2026-01-01T00:00:00+00:00",
            ),
            User(
                id="usr-b-admin",
                tenant_id="tenant-b",
                email="charlie@beta.test",
                display_name="Charlie Admin",
                role="tenant_admin",
                is_platform_admin=False,
                allowed_member_ids_json='["*"]',
                created_at="2026-01-01T00:00:00+00:00",
            ),
        ])

    from modules.tenant_context import upsert_tenant_manual_asset, upsert_tenant_ai_config
    upsert_tenant_manual_asset(
        "tenant-a",
        source_type="CASH",
        member_id="mem-a-1",
        label="Cash Reserves",
        payload={"baseline_amount": 500000.0, "invested_amount": 500000.0, "annual_rate": 4.0, "baseline_date": "2026-10-01"},
        engine=engine,
    )
    upsert_tenant_manual_asset(
        "tenant-a",
        source_type="GRATUITY",
        member_id="mem-a-1",
        label="Statutory Gratuity",
        payload={"current_value": 1200000.0, "invested_value": 1200000.0, "organization": "Alpha Corp"},
        engine=engine,
    )
    upsert_tenant_manual_asset(
        "tenant-b",
        source_type="CASH",
        member_id="mem-b-1",
        label="Cash Reserves",
        payload={"baseline_amount": 150000.0, "invested_amount": 150000.0, "annual_rate": 3.5, "baseline_date": "2026-10-01"},
        engine=engine,
    )
    upsert_tenant_ai_config(
        "tenant-a",
        preferred_provider="groq",
        groq_api_key="gsk_tenant_a_secret_key_12345",
        engine=engine,
    )

    from modules.ai.copilot import CopilotFactory
    CopilotFactory.invalidate()

    import api as api_mod
    api_mod.invalidate_tenant_cache(reload_runtime=True)

    yield {
        "engine": engine,
        "data_dir": data_dir,
        "api_mod": api_mod,
    }

    CopilotFactory.invalidate()
    api_mod.invalidate_tenant_cache(reload_runtime=True)
    for _eng in db_engine._CACHED_ENGINES.values():
        _eng.dispose()
    db_engine._CACHED_ENGINES.clear()


def _make_token(email: str, name: str, tenant_id: str, role: str, allowed_owners):
    from modules.auth.service import create_token
    return create_token({
        "type": "session",
        "email": email,
        "name": name,
        "tenant_id": tenant_id,
        "role": role,
        "is_platform_admin": False,
        "allowed_owners": allowed_owners,
    })


def test_connector_factory_and_aggregator_isolation(isolated_env):
    from modules.tenant_connectors import TenantConnectorFactory
    from modules.tenant_context import resolve_tenant_storage_paths

    paths_a = resolve_tenant_storage_paths("tenant-a")
    paths_b = resolve_tenant_storage_paths("tenant-b")
    assert paths_a["root"] != paths_b["root"]
    assert "tenant-a" in str(paths_a["root"])
    assert "tenant-b" in str(paths_b["root"])

    rt_a = TenantConnectorFactory.for_tenant("tenant-a")
    rt_b = TenantConnectorFactory.for_tenant("tenant-b")

    port_a = rt_a.aggregator.sync_all()
    port_b = rt_b.aggregator.sync_all()

    assert set(port_a.family_summary.keys()) == {"Alice", "Bob"}
    assert set(port_b.family_summary.keys()) == {"Charlie"}

    assert any("Alpha Corp" in (h.name or "") or h.current_value_inr >= 1200000.0 for h in port_a.holdings)
    assert all(h.owner == "Charlie" for h in port_b.holdings)
    assert len(port_b.holdings) == 1
    assert port_b.holdings[0].current_value_inr >= 150000.0
    assert port_b.total_current_value_inr < 200000.0


def test_byok_copilot_factory_isolation(isolated_env):
    from modules.ai.copilot import CopilotFactory
    from modules.tenant_context import upsert_tenant_ai_config

    cop_a = CopilotFactory.for_tenant("tenant-a")
    cop_b = CopilotFactory.for_tenant("tenant-b")

    assert cop_a.is_configured is True
    assert (cop_a.active_provider or "").lower() == "groq"
    assert len(cop_a.get_available_models()) > 0

    # Even with env keys present, tenant-b must NOT inherit them
    assert cop_b.is_configured is False
    assert not cop_b.active_provider or str(cop_b.active_provider).lower() == "none"
    assert cop_b.get_available_models() == []

    # Setting tenant-b BYOK key enables tenant-b without affecting tenant-a
    upsert_tenant_ai_config("tenant-b", preferred_provider="gemini", gemini_api_key="AIza_tenant_b_test_999")
    CopilotFactory.invalidate("tenant-b")
    cop_b2 = CopilotFactory.for_tenant("tenant-b")
    assert cop_b2.is_configured is True
    assert (cop_b2.active_provider or "").lower() == "gemini"
    assert (CopilotFactory.for_tenant("tenant-a").active_provider or "").lower() == "groq"


def test_xirr_reit_calendar_non_default_isolation(isolated_env):
    from modules.reit_payouts import get_all_reit_payouts
    from modules.calendar_engine import get_active_sip_mandates
    from modules.xirr import get_cams_raw_data, get_zerodha_tradebooks

    assert get_cams_raw_data(tenant_id="tenant-b") == {"folios": []}
    assert get_zerodha_tradebooks(tenant_id="tenant-b") == {}
    assert get_active_sip_mandates(tenant_id="tenant-b") == []
    # Empty tenant should produce empty payouts rather than reading legacy data/reit_payouts.json
    payouts_b = get_all_reit_payouts(tenant_id="tenant-b")
    assert all(len(v) == 0 for v in payouts_b.values())


def test_api_tenant_isolation_and_admin_endpoints(isolated_env):
    api_mod = isolated_env["api_mod"]
    client = TestClient(api_mod.app)

    tok_a_admin = _make_token("alice@alpha.test", "Alice Admin", "tenant-a", "tenant_admin", ["*"])
    tok_a_member = _make_token("bob@alpha.test", "Bob Viewer", "tenant-a", "member", ["Bob"])
    tok_b_admin = _make_token("charlie@beta.test", "Charlie Admin", "tenant-b", "tenant_admin", ["*"])

    # 1. Public health must not leak AI provider/keys
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json() == {"status": "ok", "multi_tenant": True}

    # 2. /api/copilot/models requires auth & enforces BYOK per tenant
    assert client.get("/api/copilot/models").status_code == 401
    m_a = client.get("/api/copilot/models", headers={"Authorization": f"Bearer {tok_a_admin}"})
    assert m_a.status_code == 200
    assert m_a.json()["is_configured"] is True
    assert (m_a.json()["active_provider"] or "").lower() == "groq"

    m_b = client.get("/api/copilot/models", headers={"Authorization": f"Bearer {tok_b_admin}"})
    assert m_b.status_code == 200
    assert m_b.json()["is_configured"] is False
    assert m_b.json()["models"] == []

    # 3. Portfolio isolation across tenants + mutation isolation
    p_a = client.get("/api/portfolio", headers={"Authorization": f"Bearer {tok_a_admin}"}).json()
    p_b = client.get("/api/portfolio", headers={"Authorization": f"Bearer {tok_b_admin}"}).json()
    assert set(p_a["family_summary"].keys()) == {"Alice", "Bob"}
    assert set(p_b["family_summary"].keys()) == {"Charlie"}
    assert p_b["total_current_value_inr"] < 200000.0

    # Mutate Tenant A cash -> Tenant B must remain untouched
    upd = client.post(
        "/api/cash/update",
        headers={"Authorization": f"Bearer {tok_a_admin}"},
        json={"amount": 700000.0, "annual_rate": 4.0},
    )
    assert upd.status_code == 200
    p_a_after = client.get("/api/portfolio", headers={"Authorization": f"Bearer {tok_a_admin}"}).json()
    p_b_after = client.get("/api/portfolio", headers={"Authorization": f"Bearer {tok_b_admin}"}).json()
    assert p_a_after["total_current_value_inr"] > p_a["total_current_value_inr"]
    assert p_b_after["total_current_value_inr"] == pytest.approx(p_b["total_current_value_inr"], abs=1e-2)

    # 4. Tenant admin endpoints + RBAC enforcement
    ctx_b = client.get("/api/tenant/context", headers={"Authorization": f"Bearer {tok_b_admin}"})
    assert ctx_b.status_code == 200
    assert ctx_b.json()["tenant"]["tenant_id"] == "tenant-b"
    assert len(ctx_b.json()["members"]) == 1

    # Non-admin cannot modify members or AI config
    forbidden_mem = client.post(
        "/api/tenant/members",
        headers={"Authorization": f"Bearer {tok_a_member}"},
        json={"display_name": "Unauthorized"},
    )
    assert forbidden_mem.status_code == 403

    forbidden_ai = client.put(
        "/api/tenant/ai-config",
        headers={"Authorization": f"Bearer {tok_a_member}"},
        json={"groq_api_key": "gsk_bad"},
    )
    assert forbidden_ai.status_code == 403

    # Tenant B admin sets BYOK Groq key & adds member
    ok_ai = client.put(
        "/api/tenant/ai-config",
        headers={"Authorization": f"Bearer {tok_b_admin}"},
        json={"preferred_provider": "groq", "groq_api_key": "gsk_beta_valid_key"},
    )
    assert ok_ai.status_code == 200
    assert ok_ai.json()["ai_config"]["has_groq_key"] is True
    assert "gsk_beta_valid_key" not in str(ok_ai.json())

    m_b_after = client.get("/api/copilot/models", headers={"Authorization": f"Bearer {tok_b_admin}"})
    assert m_b_after.status_code == 200
    assert m_b_after.json()["is_configured"] is True
    assert (m_b_after.json()["active_provider"] or "").lower() == "groq"

    add_mem = client.post(
        "/api/tenant/members",
        headers={"Authorization": f"Bearer {tok_b_admin}"},
        json={"display_name": "Dana", "relationship_tag": "spouse"},
    )
    assert add_mem.status_code == 200

    # 5. Per-tenant tradebook CSV upload lands only inside tenant-b DATA_DIR
    csv_bytes = (
        "symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time\n"
        "INFY,INE009A01021,2026-01-15,NSE,EQ,EQ,buy,false,10,1500.0,T1,O1,2026-01-15T10:00:00\n"
    ).encode("utf-8")
    up_res = client.post(
        "/api/upload-statement",
        headers={"Authorization": f"Bearer {tok_b_admin}"},
        files={"file": ("zerodha_2026.csv", csv_bytes, "text/csv")},
        data={"category": "ZERODHA", "owner": "Charlie"},
    )
    assert up_res.status_code == 200
    tenant_b_tb = isolated_env["data_dir"] / "tenants" / "tenant-b" / "tradebooks" / "2026.csv"
    tenant_a_tb = isolated_env["data_dir"] / "tenants" / "tenant-a" / "tradebooks" / "2026.csv"
    assert tenant_b_tb.exists()
    assert not tenant_a_tb.exists()
