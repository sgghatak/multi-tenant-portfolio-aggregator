import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.config import Settings
from modules.crypto import (
    decrypt_json,
    decrypt_legacy_auth_secret,
    decrypt_secret,
    encrypt_json,
    encrypt_secret,
    hash_token,
)
from modules.db.engine import create_db_engine, normalize_database_url
from modules.db.models import Base
from modules.history_store import HistoryStore
from modules.models import AggregatedPortfolio, AssetClass, BrokerSource, CanonicalHolding


def test_hkdf_per_tenant_crypto_isolation():
    master = "super-secret-master-key-for-tests-32b"
    tok_a = encrypt_secret("secret-value-A", tenant_id="tenant-a", master_key=master)
    tok_b = encrypt_secret("secret-value-A", tenant_id="tenant-b", master_key=master)
    assert tok_a != tok_b
    assert decrypt_secret(tok_a, tenant_id="tenant-a", master_key=master) == "secret-value-A"
    assert decrypt_secret(tok_a, tenant_id="tenant-b", master_key=master) == ""

    payload = {"client_id": "12345", "pin": "9999"}
    enc_json = encrypt_json(payload, tenant_id="tenant-a", master_key=master)
    assert decrypt_json(enc_json, tenant_id="tenant-a", master_key=master) == payload
    assert decrypt_json(enc_json, tenant_id="tenant-b", master_key=master) == {}
    assert len(hash_token("invite-abc")) == 64

    with pytest.raises(ValueError):
        encrypt_secret("x", tenant_id="tenant-a", master_key="")


def test_get_tenant_dir_blocks_path_traversal():
    p = Settings.get_tenant_dir("tenant-123", "statements")
    assert p.name == "statements"
    assert "tenant-123" in p.parts

    with pytest.raises(ValueError):
        Settings.get_tenant_dir("../escape")
    with pytest.raises(ValueError):
        Settings.get_tenant_dir("tenant-123", "../../etc/passwd")


def test_database_url_normalization():
    assert normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql+psycopg://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"


def test_history_store_multi_tenant_isolation():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "shared_multi_tenant.db"
        store_a = HistoryStore(db_path=db_file, tenant_id="tenant-a")
        store_b = HistoryStore(db_path=db_file, tenant_id="tenant-b")

        h_a = CanonicalHolding(
            holding_id="DHAN:INFY",
            source=BrokerSource.DHAN,
            owner="Alice",
            asset_class=AssetClass.EQUITY,
            symbol="INFY",
            name="Infosys Ltd",
            quantity=10.0,
            average_price=1500.0,
            current_price=1800.0,
            invested_value=15000.0,
            current_value=18000.0,
            current_value_inr=18000.0,
        )
        h_b = CanonicalHolding(
            holding_id="DHAN:TCS",
            source=BrokerSource.DHAN,
            owner="Bob",
            asset_class=AssetClass.EQUITY,
            symbol="TCS",
            name="TCS Ltd",
            quantity=5.0,
            average_price=3000.0,
            current_price=4000.0,
            invested_value=15000.0,
            current_value=20000.0,
            current_value_inr=20000.0,
        )

        store_a.record_portfolio_snapshot(
            AggregatedPortfolio(holdings=[h_a]), snapshot_date="2026-12-01"
        )
        store_b.record_portfolio_snapshot(
            AggregatedPortfolio(holdings=[h_b]), snapshot_date="2026-12-01"
        )

        series_a = store_a.query_daily_series()
        series_b = store_b.query_daily_series()
        assert len(series_a) == 1 and series_a[0]["portfolio_value_inr"] == 18000.0
        assert len(series_b) == 1 and series_b[0]["portfolio_value_inr"] == 20000.0

        # Same profile_id & scenario_id across tenants do not collide
        store_a.upsert_target_profile("ALL", "LIQUID_DEPLOYABLE", {"India Equity": 60.0})
        store_b.upsert_target_profile("ALL", "LIQUID_DEPLOYABLE", {"India Equity": 40.0})
        assert store_a.get_target_profile("ALL", "LIQUID_DEPLOYABLE")["targets"]["India Equity"] == 60.0
        assert store_b.get_target_profile("ALL", "LIQUID_DEPLOYABLE")["targets"]["India Equity"] == 40.0

        store_a.upsert_fire_scenario("ALL", "Plan A", {"retire_age": 50})
        store_b.upsert_fire_scenario("ALL", "Plan B", {"retire_age": 55})
        assert store_a.get_fire_scenario("ALL:default")["config"]["retire_age"] == 50
        assert store_b.get_fire_scenario("ALL:default")["config"]["retire_age"] == 55


def test_legacy_migration_end_to_end_sqlite():
    from scripts.migrate_legacy_to_tenant import run_migration

    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        legacy_dir = root / "legacy_data"
        target_dir = root / "external_data"
        (legacy_dir / "statements").mkdir(parents=True)
        (legacy_dir / "statements" / "cas_sample.pdf").write_bytes(b"%PDF-1.4 demo")
        (legacy_dir / "cash_reserves.json").write_text(json.dumps({"baseline_amount": 50000}), encoding="utf-8")
        (legacy_dir / "active_sip_mandates.json").write_text(
            json.dumps([{"day": 5, "scheme_name": "Demo Nifty 50 Index", "amount": 5000}]),
            encoding="utf-8",
        )

        env_file = root / ".env"
        env_file.write_text(
            "AUTH_ENCRYPTION_KEY=unit-test-master-key-123456\n"
            "AUTH_SUPER_ADMIN_EMAIL=admin@example.com\n"
            "GEMINI_API_KEY=demo-gemini-key\n"
            "DHAN_CLIENT_ID=11002233\n"
            "DHAN_ACCESS_TOKEN=demo-dhan-tok\n",
            encoding="utf-8",
        )

        # Create minimal legacy auth.db using legacy SHA-256 Fernet encryption
        import base64
        import hashlib
        from cryptography.fernet import Fernet

        raw = hashlib.sha256(b"unit-test-master-key-123456").digest()
        legacy_enc = Fernet(base64.urlsafe_b64encode(raw)).encrypt(b"JBSWY3DPEHPK3PXP").decode("utf-8")
        with sqlite3.connect(str(legacy_dir / "auth.db")) as conn:
            conn.execute(
                "CREATE TABLE user_auth (email TEXT PRIMARY KEY, totp_secret_enc TEXT, is_totp_enabled INTEGER, backup_codes TEXT, failed_attempts INTEGER, lockout_until REAL, created_at REAL, last_login_at REAL)"
            )
            conn.execute(
                "INSERT INTO user_auth VALUES (?, ?, 1, '[]', 0, 0, 100.0, 200.0)",
                ("admin@example.com", legacy_enc),
            )
            conn.commit()

        assert decrypt_legacy_auth_secret(legacy_enc, master_key="unit-test-master-key-123456") == "JBSWY3DPEHPK3PXP"

        db_url = f"sqlite:///{(root / 'migrated.db').as_posix()}"
        dry = run_migration(
            database_url=db_url,
            legacy_data_dir=legacy_dir,
            target_data_dir=target_dir,
            env_path=env_file,
            tenant_id="tenant-1",
            tenant_name="Demo Household",
            tenant_slug="demo-household",
            dry_run=True,
        )
        assert dry["dry_run"] is True
        assert dry["raw_documents_found"] == 1

        res = run_migration(
            database_url=db_url,
            legacy_data_dir=legacy_dir,
            target_data_dir=target_dir,
            env_path=env_file,
            tenant_id="tenant-1",
            tenant_name="Demo Household",
            tenant_slug="demo-household",
            init_schema=True,
            dry_run=False,
        )
        assert res["users"] == 1
        assert res["user_auth"] == 1
        assert res["broker_connections"] == 1
        assert res["ai_configs"] == 1
        assert res["manual_assets"] == 1
        assert res["sip_mandates"] == 1
        assert res["uploaded_documents"] == 1
        assert (target_dir / "tenants" / "tenant-1" / "statements" / "cas_sample.pdf").exists()

        # Idempotent second run inserts zero duplicates
        res2 = run_migration(
            database_url=db_url,
            legacy_data_dir=legacy_dir,
            target_data_dir=target_dir,
            env_path=env_file,
            tenant_id="tenant-1",
            tenant_name="Demo Household",
            tenant_slug="demo-household",
            dry_run=False,
        )
        assert res2["users"] == 0
        assert res2["broker_connections"] == 0
        assert res2["uploaded_documents"] == 0

        # Verify Base.metadata creates cleanly on empty engine
        engine = create_db_engine(f"sqlite:///{(root / 'fresh.db').as_posix()}")
        Base.metadata.create_all(engine)
