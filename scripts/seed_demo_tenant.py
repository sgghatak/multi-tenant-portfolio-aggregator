"""Idempotent seeder for a synthetic Demo Tenant using fixtures/demo/."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.engine import Engine

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from modules.config import settings
from modules.db.engine import create_db_engine, session_scope
from modules.db.models import Base, Tenant, User
from modules.tenant_context import (
    get_tenant_members,
    resolve_tenant_storage_paths,
    upsert_tenant_manual_asset,
    upsert_tenant_member,
)

DEMO_FIXTURES_DIR = BASE_DIR / "fixtures" / "demo"


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _copy_fixture_tree(fixtures_dir: Path, tenant_id: str, overwrite: bool = False) -> Dict[str, int]:
    """Copy synthetic CSV, JSON, and XML fixture files into the tenant DATA_DIR."""
    paths = resolve_tenant_storage_paths(tenant_id)
    copied = {"tradebooks": 0, "indmoney": 0, "paasa": 0}

    tb_src = fixtures_dir / "tradebooks"
    if tb_src.exists():
        tb_dest_dir = settings.get_tenant_dir(tenant_id, "tradebooks")
        tb_dest_dir.mkdir(parents=True, exist_ok=True)
        for csv_file in sorted(tb_src.glob("*.csv")):
            dest = tb_dest_dir / csv_file.name
            if overwrite or not dest.exists():
                shutil.copy2(csv_file, dest)
                copied["tradebooks"] += 1

    ind_src = fixtures_dir / "indmoney" / "holdings_summary.json"
    if ind_src.exists():
        dest = paths["indmoney"] / "holdings_summary.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if overwrite or not dest.exists():
            shutil.copy2(ind_src, dest)
            copied["indmoney"] += 1

    paasa_src = fixtures_dir / "paasa" / "statement.xml"
    if paasa_src.exists():
        dest = paths["paasa"] / "statement.xml"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if overwrite or not dest.exists():
            shutil.copy2(paasa_src, dest)
            copied["paasa"] += 1

    return copied


def seed_demo_tenant(
    *,
    tenant_id: str = "demo-household",
    tenant_name: str = "Demo Family Portfolio",
    tenant_slug: str = "demo-household",
    admin_email: str = "demo@example.com",
    admin_name: str = "Alex Demo",
    fixtures_dir: Path = DEMO_FIXTURES_DIR,
    overwrite_files: bool = True,
    engine: Optional[Engine] = None,
) -> Dict[str, Any]:
    """Create/update a synthetic demo household, admin user, members, manual assets, and files."""
    active_engine = engine or create_db_engine()
    Base.metadata.create_all(active_engine)

    clean_email = (admin_email or "demo@example.com").strip().lower()
    now_iso = _utc_iso()

    with session_scope(engine=active_engine) as session:
        tenant = session.get(Tenant, tenant_id)
        if tenant is None:
            tenant = Tenant(
                id=tenant_id,
                name=tenant_name,
                slug=tenant_slug,
                base_currency="INR",
                status="active",
                created_at=now_iso,
            )
            session.add(tenant)
        else:
            tenant.name = tenant_name
            tenant.status = "active"

        user = session.execute(select(User).where(User.email == clean_email)).scalar_one_or_none()
        if user is None:
            user = User(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                email=clean_email,
                display_name=admin_name,
                role="tenant_admin",
                is_platform_admin=False,
                allowed_member_ids_json='["*"]',
                status="active",
                created_at=now_iso,
            )
            session.add(user)

    existing_by_name = {
        m["display_name"]: m["id"]
        for m in get_tenant_members(tenant_id, engine=active_engine)
    }

    alex = upsert_tenant_member(
        tenant_id,
        display_name="Alex",
        member_id=existing_by_name.get("Alex"),
        relationship_tag="self",
        avatar_icon="👤",
        match_aliases=["Alex", "ALEX DEMO"],
        is_default=True,
        sort_order=1,
        engine=active_engine,
    )
    sam = upsert_tenant_member(
        tenant_id,
        display_name="Sam",
        member_id=existing_by_name.get("Sam"),
        relationship_tag="spouse",
        avatar_icon="👤",
        match_aliases=["Sam", "SAM DEMO"],
        is_default=False,
        sort_order=2,
        engine=active_engine,
    )
    member_map = {"Alex": alex["id"], "Sam": sam["id"]}

    manual_file = fixtures_dir / "manual_assets.json"
    manual_count = 0
    if manual_file.exists():
        entries = json.loads(manual_file.read_text(encoding="utf-8"))
        for item in entries:
            m_id = member_map.get(item.get("member", "Alex"), alex["id"])
            upsert_tenant_manual_asset(
                tenant_id,
                m_id,
                item["source_type"],
                item["payload"],
                label=item.get("label", "Demo"),
                is_enabled=True,
                engine=active_engine,
            )
            manual_count += 1

    copied = _copy_fixture_tree(fixtures_dir, tenant_id, overwrite=overwrite_files)
    return {
        "tenant_id": tenant_id,
        "admin_email": clean_email,
        "members": list(member_map.keys()),
        "manual_assets": manual_count,
        "files_copied": copied,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed an isolated synthetic demo tenant from fixtures/demo/.")
    parser.add_argument("--tenant-id", default="demo-household", help="Target tenant ID (default: demo-household)")
    parser.add_argument("--tenant-name", default="Demo Family Portfolio", help="Tenant display name")
    parser.add_argument("--tenant-slug", default="demo-household", help="Unique tenant slug")
    parser.add_argument("--admin-email", default="demo@example.com", help="Demo tenant admin email")
    parser.add_argument("--admin-name", default="Alex Demo", help="Demo tenant admin display name")
    parser.add_argument("--no-overwrite", action="store_true", help="Do not overwrite existing demo fixture files")
    args = parser.parse_args()

    summary = seed_demo_tenant(
        tenant_id=args.tenant_id,
        tenant_name=args.tenant_name,
        tenant_slug=args.tenant_slug,
        admin_email=args.admin_email,
        admin_name=args.admin_name,
        overwrite_files=not args.no_overwrite,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
