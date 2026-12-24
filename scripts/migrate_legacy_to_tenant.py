"""One-time, idempotent migration CLI: import legacy .env / SQLite / JSON / PDFs into Tenant #1."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from modules.config import settings
from modules.crypto import decrypt_legacy_auth_secret, encrypt_json, encrypt_secret
from modules.db.engine import create_db_engine, normalize_database_url, session_scope
from modules.db.models import (
    Base,
    BenchmarkDailyPrice,
    BrokerConnection,
    CostBasisOverride,
    DailyCategorySnapshot,
    FireScenario,
    ManualAsset,
    ManualBalanceAudit,
    PortfolioMember,
    ReitPayoutEntry,
    SipMandate,
    SnapshotRun,
    TargetAllocationProfile,
    Tenant,
    TenantAiConfig,
    TradeTransaction,
    UploadedDocument,
    User,
    UserAuth,
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_env_file(env_path: Path) -> Dict[str, str]:
    values: Dict[str, str] = {}
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        val = v.strip()
        if len(val) >= 2 and ((val[0] == val[-1] == '"') or (val[0] == val[-1] == "'")):
            val = val[1:-1]
        values[k.strip()] = val
    return values


def _infer_primary_name(
    legacy_data_dir: Path,
    history_db_path: Path,
    admin_email: str,
) -> str:
    dhan_tok = legacy_data_dir / "dhan_token.json"
    if dhan_tok.exists():
        try:
            owner = str(json.loads(dhan_tok.read_text(encoding="utf-8")).get("owner") or "").strip()
            if owner:
                return owner
        except Exception:
            pass

    if history_db_path.exists():
        try:
            with sqlite3.connect(str(history_db_path)) as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT owner, COUNT(*) AS cnt FROM daily_category_snapshots "
                    "GROUP BY owner ORDER BY cnt DESC LIMIT 1"
                )
                row = cur.fetchone()
                if row and row[0]:
                    return str(row[0]).strip()
        except Exception:
            pass

    return admin_email.split("@")[0].split(".")[0].title()


def _discover_member_names(
    env_map: Dict[str, str],
    legacy_data_dir: Path,
    history_db_path: Path,
    primary_name: str,
) -> List[str]:
    names: List[str] = [primary_name]
    seen = {primary_name.lower()}

    def _add(candidate: str) -> None:
        clean = (candidate or "").strip()
        if not clean or clean.upper() in ("ALL", "PRIMARY"):
            return
        if clean.lower() not in seen:
            seen.add(clean.lower())
            names.append(clean)

    for key in env_map:
        m_dhan = re.match(r"^DHAN_([A-Z0-9]+)_CLIENT_ID$", key)
        if m_dhan:
            _add(m_dhan.group(1).title())
        m_cams = re.match(r"^CAMS_([A-Z0-9]+)_EMAIL$", key)
        if m_cams:
            _add(m_cams.group(1).title())

    for pattern in ("dhan_holdings_*.json", "dhan_trades_*.json", "dhan_token_*.json"):
        for p in legacy_data_dir.glob(pattern):
            stem_part = p.stem.split("_")[-1]
            if stem_part.lower() not in ("cache", "token"):
                _add(stem_part.title())

    if history_db_path.exists():
        try:
            with sqlite3.connect(str(history_db_path)) as conn:
                cur = conn.cursor()
                cur.execute("SELECT DISTINCT owner FROM daily_category_snapshots")
                for (owner,) in cur.fetchall():
                    if owner:
                        _add(str(owner))
        except Exception:
            pass

    return names


def _ensure_tenant_and_members(
    session: Session,
    tenant_id: str,
    tenant_name: str,
    tenant_slug: str,
    member_names: List[str],
    primary_name: str,
) -> Dict[str, str]:
    tenant = session.get(Tenant, tenant_id)
    if tenant is None:
        tenant = Tenant(
            id=tenant_id,
            name=tenant_name,
            slug=tenant_slug,
            base_currency=settings.BASE_CURRENCY,
            status="active",
        )
        session.add(tenant)
        session.flush()

    member_map: Dict[str, str] = {}
    existing = session.scalars(
        select(PortfolioMember).where(PortfolioMember.tenant_id == tenant_id)
    ).all()
    by_lower = {m.display_name.lower(): m for m in existing}

    for idx, name in enumerate(member_names):
        existing_m = by_lower.get(name.lower())
        if existing_m is None:
            existing_m = PortfolioMember(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                display_name=name,
                relationship_tag="primary" if name.lower() == primary_name.lower() else "member",
                avatar_icon="👤",
                match_aliases_json=json.dumps([name.upper()]),
                is_default=(name.lower() == primary_name.lower()),
                sort_order=idx,
            )
            session.add(existing_m)
            session.flush()
        member_map[name.lower()] = existing_m.id
    return member_map


def _migrate_users_and_auth(
    session: Session,
    tenant_id: str,
    admin_email: str,
    primary_name: str,
    auth_db_path: Path,
    master_key: str,
) -> Dict[str, int]:
    counts = {"users": 0, "user_auth": 0}
    norm_admin = (admin_email or "").strip().lower()
    legacy_rows: Dict[str, Dict[str, Any]] = {}

    if auth_db_path.exists():
        with sqlite3.connect(str(auth_db_path)) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("SELECT * FROM user_auth")
            for r in cur.fetchall():
                em = str(r["email"]).strip().lower()
                if em.endswith("@portfolio.local"):
                    continue
                legacy_rows[em] = dict(r)

    emails = set(legacy_rows.keys())
    if norm_admin:
        emails.add(norm_admin)

    for em in sorted(emails):
        is_admin = em == norm_admin
        user = session.scalar(select(User).where(User.email == em))
        if user is None:
            user = User(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                email=em,
                display_name=primary_name if is_admin else em.split("@")[0].title(),
                role="tenant_admin" if is_admin else "member",
                is_platform_admin=is_admin,
                allowed_member_ids_json='["*"]',
                status="active",
            )
            session.add(user)
            session.flush()
            counts["users"] += 1

        if em in legacy_rows and session.get(UserAuth, user.id) is None:
            row = legacy_rows[em]
            raw_secret = decrypt_legacy_auth_secret(row.get("totp_secret_enc") or "", master_key=master_key)
            re_encrypted = encrypt_secret(raw_secret, tenant_id=tenant_id, master_key=master_key) if raw_secret else ""
            session.add(
                UserAuth(
                    user_id=user.id,
                    totp_secret_enc=re_encrypted,
                    is_totp_enabled=bool(row.get("is_totp_enabled")),
                    backup_codes_json=row.get("backup_codes") or "[]",
                    failed_attempts=int(row.get("failed_attempts") or 0),
                    lockout_until=float(row.get("lockout_until") or 0.0),
                    created_at=float(row.get("created_at") or 0.0),
                    last_login_at=float(row.get("last_login_at") or 0.0),
                )
            )
            counts["user_auth"] += 1
    return counts


def _upsert_broker_connection(
    session: Session,
    tenant_id: str,
    member_id: str,
    source: str,
    account_label: str,
    account_ref_masked: str,
    creds: Dict[str, Any],
    token_payload: Dict[str, Any],
    master_key: str,
) -> bool:
    if not creds and not token_payload:
        return False
    existing = session.scalar(
        select(BrokerConnection).where(
            BrokerConnection.tenant_id == tenant_id,
            BrokerConnection.member_id == member_id,
            BrokerConnection.source == source,
            BrokerConnection.account_label == account_label,
        )
    )
    creds_enc = encrypt_json(creds, tenant_id=tenant_id, master_key=master_key) if creds else ""
    tok_enc = encrypt_json(token_payload, tenant_id=tenant_id, master_key=master_key) if token_payload else ""
    if existing is None:
        session.add(
            BrokerConnection(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                member_id=member_id,
                source=source,
                account_label=account_label,
                account_ref_masked=account_ref_masked,
                credentials_enc=creds_enc,
                token_cache_enc=tok_enc,
                is_enabled=True,
                status="connected" if (creds or token_payload) else "disconnected",
            )
        )
        return True
    return False


def _mask_ref(value: str) -> str:
    clean = (value or "").strip()
    if len(clean) <= 4:
        return "••••" if clean else ""
    return f"••••{clean[-4:]}"


def _migrate_connections_and_ai(
    session: Session,
    tenant_id: str,
    member_map: Dict[str, str],
    primary_name: str,
    env_map: Dict[str, str],
    legacy_data_dir: Path,
    master_key: str,
) -> Dict[str, int]:
    counts = {"broker_connections": 0, "ai_configs": 0}
    primary_id = member_map[primary_name.lower()]

    # AI BYOK config
    gem_key = env_map.get("GEMINI_API_KEY", "").strip()
    groq_key = env_map.get("GROQ_API_KEY", "").strip()
    if (gem_key or groq_key) and session.get(TenantAiConfig, tenant_id) is None:
        session.add(
            TenantAiConfig(
                tenant_id=tenant_id,
                gemini_api_key_enc=encrypt_secret(gem_key, tenant_id=tenant_id, master_key=master_key) if gem_key else "",
                gemini_model=env_map.get("GEMINI_MODEL", "gemini-2.5-flash"),
                groq_api_key_enc=encrypt_secret(groq_key, tenant_id=tenant_id, master_key=master_key) if groq_key else "",
                groq_model=env_map.get("GROQ_MODEL", "openai/gpt-oss-120b"),
                preferred_provider="auto",
            )
        )
        counts["ai_configs"] += 1

    # Dhan accounts (primary unprefixed + named DHAN_<NAME>_*)
    dhan_prefixes = [("", primary_name)]
    for key in env_map:
        m = re.match(r"^DHAN_([A-Z0-9]+)_CLIENT_ID$", key)
        if m:
            dhan_prefixes.append((f"{m.group(1)}_", m.group(1).title()))

    for prefix, owner_name in dhan_prefixes:
        cid = env_map.get(f"DHAN_{prefix}CLIENT_ID", "").strip()
        tok = env_map.get(f"DHAN_{prefix}ACCESS_TOKEN", "").strip()
        pin = env_map.get(f"DHAN_{prefix}PIN", "").strip()
        totp = env_map.get(f"DHAN_{prefix}TOTP_SECRET", "").strip()
        tok_file = legacy_data_dir / (
            "dhan_token.json" if not prefix else f"dhan_token_{owner_name.lower()}.json"
        )
        tok_cache = {}
        if tok_file.exists():
            try:
                tok_cache = json.loads(tok_file.read_text(encoding="utf-8"))
            except Exception:
                tok_cache = {}
        creds = {k: v for k, v in {"client_id": cid, "access_token": tok, "pin": pin, "totp_secret": totp}.items() if v}
        mid = member_map.get(owner_name.lower(), primary_id)
        if _upsert_broker_connection(
            session, tenant_id, mid, "DHAN", f"Dhan ({owner_name})", _mask_ref(cid), creds, tok_cache, master_key
        ):
            counts["broker_connections"] += 1

    # Kite Connect
    kite_creds = {
        k: env_map.get(env_k, "").strip()
        for k, env_k in (
            ("api_key", "KITE_API_KEY"),
            ("api_secret", "KITE_API_SECRET"),
            ("access_token", "KITE_ACCESS_TOKEN"),
            ("user_id", "KITE_USER_ID"),
            ("password", "KITE_PASSWORD"),
            ("totp_seed", "KITE_TOTP_SEED"),
        )
        if env_map.get(env_k, "").strip()
    }
    kite_tok_file = legacy_data_dir / "kite_token.json"
    kite_tok = json.loads(kite_tok_file.read_text(encoding="utf-8")) if kite_tok_file.exists() else {}
    if _upsert_broker_connection(
        session, tenant_id, primary_id, "ZERODHA", "Zerodha Kite", _mask_ref(kite_creds.get("user_id", "")), kite_creds, kite_tok, master_key
    ):
        counts["broker_connections"] += 1

    # IBKR / Paasa
    ibkr_creds = {
        k: env_map.get(env_k, "").strip()
        for k, env_k in (
            ("flex_token", "IBKR_FLEX_TOKEN"),
            ("flex_query_id", "IBKR_FLEX_QUERY_ID"),
            ("flex_base_url", "IBKR_FLEX_BASE_URL"),
        )
        if env_map.get(env_k, "").strip()
    }
    if ibkr_creds.get("flex_token") or ibkr_creds.get("flex_query_id"):
        if _upsert_broker_connection(
            session, tenant_id, primary_id, "PAASA", "IBKR Flex (Paasa)", _mask_ref(ibkr_creds.get("flex_query_id", "")), ibkr_creds, {}, master_key
        ):
            counts["broker_connections"] += 1

    # CAMS / Gmail IMAP
    for key in env_map:
        m = re.match(r"^CAMS_([A-Z0-9]+)_EMAIL$", key)
        if not m:
            continue
        tag = m.group(1)
        owner_name = tag.title()
        creds = {
            k: env_map.get(env_k, "").strip()
            for k, env_k in (
                ("cams_email", f"CAMS_{tag}_EMAIL"),
                ("cams_password", f"CAMS_{tag}_PASSWORD"),
                ("gmail_user", f"GMAIL_{tag}_USER"),
                ("gmail_app_password", f"GMAIL_{tag}_APP_PASSWORD"),
                ("cas_pdf_password", "CAS_PDF_PASSWORD"),
            )
            if env_map.get(env_k, "").strip()
        }
        mid = member_map.get(owner_name.lower(), primary_id)
        if _upsert_broker_connection(
            session, tenant_id, mid, "CAMS_IMAP", f"CAMS / Gmail ({owner_name})", _mask_ref(creds.get("cams_email", "")), creds, {}, master_key
        ):
            counts["broker_connections"] += 1

    return counts


def _migrate_manual_assets_and_trades(
    session: Session,
    tenant_id: str,
    member_map: Dict[str, str],
    primary_name: str,
    legacy_data_dir: Path,
) -> Dict[str, int]:
    counts = {"manual_assets": 0, "sip_mandates": 0, "reit_payouts": 0, "cost_overrides": 0, "trades": 0}
    primary_id = member_map[primary_name.lower()]

    manual_files = (
        ("CASH", "cash_reserves.json", "Cash Reserves"),
        ("GRATUITY", "gratuity.json", "Statutory Gratuity"),
        ("INSURANCE", "insurance.json", "Insurance Policies"),
        ("NPS_BASELINE", "nps_baseline.json", "NPS Baseline"),
        ("NPS_OVERRIDES", "nps_overrides.json", "NPS Overrides"),
        ("QUARTERLY_OVERRIDES", "quarterly_results_overrides.json", "Quarterly Results Overrides"),
    )
    for src_type, fname, label in manual_files:
        fpath = legacy_data_dir / fname
        if not fpath.exists():
            continue
        existing = session.scalar(
            select(ManualAsset).where(
                ManualAsset.tenant_id == tenant_id,
                ManualAsset.member_id == primary_id,
                ManualAsset.source_type == src_type,
                ManualAsset.label == label,
            )
        )
        if existing is None:
            session.add(
                ManualAsset(
                    id=str(uuid.uuid4()),
                    tenant_id=tenant_id,
                    member_id=primary_id,
                    source_type=src_type,
                    label=label,
                    payload_json=fpath.read_text(encoding="utf-8"),
                    is_enabled=True,
                )
            )
            counts["manual_assets"] += 1

    # Active SIP mandates
    sip_file = legacy_data_dir / "active_sip_mandates.json"
    if sip_file.exists():
        existing_count = session.scalars(select(SipMandate.id).where(SipMandate.tenant_id == tenant_id)).all()
        if not existing_count:
            sips = json.loads(sip_file.read_text(encoding="utf-8"))
            for item in sips if isinstance(sips, list) else []:
                session.add(
                    SipMandate(
                        id=str(uuid.uuid4()),
                        tenant_id=tenant_id,
                        member_id=primary_id,
                        scheme_name=str(item.get("scheme_name") or item.get("name") or "Unknown Scheme"),
                        isin=item.get("isin"),
                        amount_inr=float(item.get("amount") or 0.0),
                        frequency="MONTHLY",
                        day_of_month=int(item["day"]) if item.get("day") is not None else None,
                        is_active=bool(item.get("is_active", True)),
                        payload_json=json.dumps(item),
                    )
                )
                counts["sip_mandates"] += 1

    # REIT payouts
    reit_file = legacy_data_dir / "reit_payouts.json"
    if reit_file.exists():
        existing_reit = session.scalars(select(ReitPayoutEntry.id).where(ReitPayoutEntry.tenant_id == tenant_id)).all()
        if not existing_reit:
            raw = json.loads(reit_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                seen_keys = set()
                for sym, entries in raw.items():
                    for item in entries or []:
                        dt_str = str(item.get("date") or "")[:20]
                        amt = float(item.get("amount") or 0.0)
                        dedup = (sym, dt_str, amt)
                        if dedup in seen_keys:
                            continue
                        seen_keys.add(dedup)
                        session.add(
                            ReitPayoutEntry(
                                id=str(uuid.uuid4()),
                                tenant_id=tenant_id,
                                member_id=primary_id,
                                symbol=str(sym),
                                payout_date=dt_str,
                                amount_inr=amt,
                                is_included=bool(item.get("is_included", True)),
                                notes=item.get("description"),
                            )
                        )
                        counts["reit_payouts"] += 1

    # SGB Master Ledger -> CostBasisOverride
    sgb_file = legacy_data_dir / "sgb_transactions_master.tsv"
    if sgb_file.exists():
        lots_by_sym: Dict[str, List[Dict[str, Any]]] = {}
        with open(sgb_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                sym = str(row.get("SYMBOL") or "").strip().upper()
                if not sym:
                    continue
                lots_by_sym.setdefault(sym, []).append(dict(row))
        for sym, lots in lots_by_sym.items():
            existing_cb = session.scalar(
                select(CostBasisOverride).where(
                    CostBasisOverride.tenant_id == tenant_id,
                    CostBasisOverride.member_id == primary_id,
                    CostBasisOverride.symbol == sym,
                    CostBasisOverride.rule_type == "SGB_LEDGER",
                )
            )
            if existing_cb is None:
                session.add(
                    CostBasisOverride(
                        id=str(uuid.uuid4()),
                        tenant_id=tenant_id,
                        member_id=primary_id,
                        symbol=sym,
                        rule_type="SGB_LEDGER",
                        donor_label=primary_name,
                        lots_json=json.dumps(lots),
                    )
                )
                counts["cost_overrides"] += 1

    # Tradebooks (*_trades_master.tsv) -> TradeTransaction
    tb_dir = legacy_data_dir / "tradebooks"
    if tb_dir.exists():
        seen_hashes = set(
            session.scalars(select(TradeTransaction.dedup_hash).where(TradeTransaction.tenant_id == tenant_id)).all()
        )
        for tsv in sorted(tb_dir.glob("*_trades_master.tsv")):
            prefix = tsv.stem.split("_")[0].lower()
            mid = member_map.get(prefix, primary_id)
            with open(tsv, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f, delimiter="\t")
                for idx, row in enumerate(reader):
                    raw_str = json.dumps(row, sort_keys=True)
                    dhash = hashlib.sha256(f"{tsv.name}:{idx}:{raw_str}".encode("utf-8")).hexdigest()
                    if dhash in seen_hashes:
                        continue
                    seen_hashes.add(dhash)
                    sym = str(row.get("symbol") or row.get("SYMBOL") or row.get("scrip") or "").strip()
                    tdate = str(row.get("date") or row.get("trade_date") or row.get("Date") or "")[:20]
                    side = str(row.get("side") or row.get("type") or row.get("Type") or "BUY").upper()[:16]
                    qty = float(str(row.get("quantity") or row.get("qty") or 0).replace(",", "") or 0)
                    price = float(str(row.get("price") or row.get("rate") or 0).replace(",", "") or 0)
                    amt = float(str(row.get("amount") or (qty * price)).replace(",", "") or 0)
                    session.add(
                        TradeTransaction(
                            id=str(uuid.uuid4()),
                            tenant_id=tenant_id,
                            member_id=mid,
                            source="TRADEBOOK",
                            symbol=sym or "UNKNOWN",
                            isin=row.get("isin"),
                            trade_date=tdate,
                            side=side,
                            quantity=qty,
                            price=price,
                            amount_inr=amt,
                            broker_label=row.get("broker"),
                            raw_json=raw_str,
                            dedup_hash=dhash,
                        )
                    )
                    counts["trades"] += 1

    return counts


def _migrate_history_db(
    session: Session,
    tenant_id: str,
    history_db_path: Path,
) -> Dict[str, int]:
    counts = {
        "snapshot_runs": 0,
        "daily_category_snapshots": 0,
        "manual_balance_audit": 0,
        "target_allocation_profiles": 0,
        "fire_scenarios": 0,
        "benchmark_daily_prices": 0,
    }
    if not history_db_path.exists():
        return counts

    with sqlite3.connect(str(history_db_path)) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        def _fetch(tbl: str) -> List[Dict[str, Any]]:
            try:
                cur.execute(f"SELECT * FROM {tbl}")
                return [dict(r) for r in cur.fetchall()]
            except sqlite3.Error:
                return []

        for r in _fetch("snapshot_runs"):
            if session.get(SnapshotRun, r["run_id"]) is None:
                session.add(
                    SnapshotRun(
                        run_id=r["run_id"],
                        tenant_id=tenant_id,
                        snapshot_date=r["snapshot_date"],
                        run_type=r["run_type"],
                        status=r["status"],
                        holdings_count=int(r.get("holdings_count") or 0),
                        total_value_inr=float(r.get("total_value_inr") or 0.0),
                        total_invested_inr=float(r.get("total_invested_inr") or 0.0),
                        portfolio_xirr_pct=r.get("portfolio_xirr_pct"),
                        notes=r.get("notes"),
                        created_at=r["created_at"],
                    )
                )
                counts["snapshot_runs"] += 1

        snap_rows = _fetch("daily_category_snapshots")
        existing_snaps = {
            (r[0], r[1], r[2], r[3])
            for r in session.execute(
                select(
                    DailyCategorySnapshot.snapshot_date,
                    DailyCategorySnapshot.owner,
                    DailyCategorySnapshot.source,
                    DailyCategorySnapshot.category_8,
                ).where(DailyCategorySnapshot.tenant_id == tenant_id)
            ).all()
        }
        for r in snap_rows:
            k = (r["snapshot_date"], r["owner"], r["source"], r["category_8"])
            if k not in existing_snaps:
                existing_snaps.add(k)
                session.add(
                    DailyCategorySnapshot(
                        tenant_id=tenant_id,
                        snapshot_date=r["snapshot_date"],
                        owner=r["owner"],
                        source=r["source"],
                        category_8=r["category_8"],
                        invested_inr=float(r.get("invested_inr") or 0.0),
                        current_value_inr=float(r.get("current_value_inr") or 0.0),
                        net_cashflow_inr=float(r.get("net_cashflow_inr") or 0.0),
                        day_pnl_inr=float(r.get("day_pnl_inr") or 0.0),
                        holdings_count=int(r.get("holdings_count") or 0),
                        snapshot_type=r["snapshot_type"],
                        updated_at=r["updated_at"],
                    )
                )
                counts["daily_category_snapshots"] += 1

        for r in _fetch("manual_balance_audit"):
            if session.get(ManualBalanceAudit, r["event_id"]) is None:
                session.add(
                    ManualBalanceAudit(
                        event_id=r["event_id"],
                        tenant_id=tenant_id,
                        event_date=r["event_date"],
                        source=r["source"],
                        owner=r["owner"],
                        current_value_inr=float(r["current_value_inr"]),
                        invested_inr=float(r["invested_inr"]),
                        annual_rate=r.get("annual_rate"),
                        notes=r.get("notes"),
                        created_at=r["created_at"],
                    )
                )
                counts["manual_balance_audit"] += 1

        for r in _fetch("target_allocation_profiles"):
            if session.get(TargetAllocationProfile, (tenant_id, r["profile_id"])) is None:
                session.add(
                    TargetAllocationProfile(
                        tenant_id=tenant_id,
                        profile_id=r["profile_id"],
                        owner_scope=r["owner_scope"],
                        scope_mode=r["scope_mode"],
                        targets_json=r["targets_json"],
                        tolerance_band_pct=float(r.get("tolerance_band_pct") or 3.0),
                        constraints_json=r.get("constraints_json") or "{}",
                        updated_at=r["updated_at"],
                    )
                )
                counts["target_allocation_profiles"] += 1

        for r in _fetch("fire_scenarios"):
            if session.get(FireScenario, (tenant_id, r["scenario_id"])) is None:
                session.add(
                    FireScenario(
                        tenant_id=tenant_id,
                        scenario_id=r["scenario_id"],
                        owner_scope=r["owner_scope"],
                        name=r["name"],
                        config_json=r["config_json"],
                        milestones_json=r.get("milestones_json") or "[]",
                        updated_at=r["updated_at"],
                    )
                )
                counts["fire_scenarios"] += 1

        bm_rows = _fetch("benchmark_daily_prices")
        existing_bm = set(
            session.execute(
                select(BenchmarkDailyPrice.benchmark_id, BenchmarkDailyPrice.price_date)
            ).all()
        )
        for r in bm_rows:
            bk = (r["benchmark_id"], r["price_date"])
            if bk not in existing_bm:
                existing_bm.add(bk)
                session.add(
                    BenchmarkDailyPrice(
                        benchmark_id=r["benchmark_id"],
                        price_date=r["price_date"],
                        close_native=float(r["close_native"]),
                        adj_close_native=float(r["adj_close_native"]),
                        currency=r["currency"],
                        fx_to_inr=float(r.get("fx_to_inr") or 1.0),
                        close_inr=float(r["close_inr"]),
                        adj_close_inr=float(r["adj_close_inr"]),
                        updated_at=r["updated_at"],
                    )
                )
                counts["benchmark_daily_prices"] += 1

    return counts


def _copy_and_index_documents(
    session: Session,
    tenant_id: str,
    primary_member_id: str,
    legacy_data_dir: Path,
    target_tenant_dir: Path,
    copy_files: bool,
) -> int:
    doc_subdirs = (
        ("CAS_PDF", "statements"),
        ("CONTRACT_NOTE", "contract_notes"),
        ("EPF", "provident_fund"),
        ("PPF", "ppf"),
        ("SAF", "superannuation"),
        ("INDMONEY", "indmoney"),
        ("PAASA", "paasa"),
    )
    existing_paths = set(
        session.scalars(
            select(UploadedDocument.storage_rel_path).where(UploadedDocument.tenant_id == tenant_id)
        ).all()
    )
    indexed = 0
    for doc_type, subdir in doc_subdirs:
        src_root = legacy_data_dir / subdir
        if not src_root.exists():
            continue
        for src_file in sorted(src_root.rglob("*")):
            if not src_file.is_file() or src_file.name.startswith("."):
                continue
            rel = (Path(subdir) / src_file.relative_to(src_root)).as_posix()
            if copy_files:
                dest = (target_tenant_dir / rel).resolve()
                if not dest.is_relative_to(target_tenant_dir.resolve()):
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    shutil.copy2(src_file, dest)
            if rel not in existing_paths:
                existing_paths.add(rel)
                sha = hashlib.sha256(src_file.read_bytes()).hexdigest()
                session.add(
                    UploadedDocument(
                        id=str(uuid.uuid4()),
                        tenant_id=tenant_id,
                        member_id=primary_member_id,
                        doc_type=doc_type,
                        original_filename=src_file.name,
                        storage_rel_path=rel,
                        sha256=sha,
                        parse_status="migrated",
                    )
                )
                indexed += 1
    return indexed


def run_migration(
    *,
    database_url: Optional[str] = None,
    legacy_data_dir: Path,
    target_data_dir: Path,
    env_path: Path,
    tenant_id: str,
    tenant_name: str,
    tenant_slug: str,
    admin_email: Optional[str] = None,
    primary_name: Optional[str] = None,
    copy_files: bool = True,
    init_schema: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    env_map = _parse_env_file(env_path)
    resolved_admin = (
        admin_email
        or env_map.get("BOOTSTRAP_ADMIN_EMAIL")
        or env_map.get("AUTH_SUPER_ADMIN_EMAIL")
        or settings.BOOTSTRAP_ADMIN_EMAIL
        or ""
    ).strip().lower()
    if not resolved_admin:
        raise ValueError("Admin email is required (--admin-email or BOOTSTRAP_ADMIN_EMAIL / AUTH_SUPER_ADMIN_EMAIL in .env).")

    master_key = (env_map.get("AUTH_ENCRYPTION_KEY") or settings.AUTH_ENCRYPTION_KEY or "").strip()
    if not master_key:
        raise ValueError("AUTH_ENCRYPTION_KEY is required in .env or environment to re-encrypt credentials.")

    history_db_path = legacy_data_dir / "portfolio_history.db"
    auth_db_path = legacy_data_dir / "auth.db"
    resolved_primary = (
        primary_name or _infer_primary_name(legacy_data_dir, history_db_path, resolved_admin)
    ).strip()
    members = _discover_member_names(env_map, legacy_data_dir, history_db_path, resolved_primary)

    if dry_run:
        raw_doc_count = 0
        for sub in ("statements", "contract_notes", "provident_fund", "ppf", "superannuation", "indmoney", "paasa"):
            p = legacy_data_dir / sub
            if p.exists():
                raw_doc_count += sum(1 for f in p.rglob("*") if f.is_file() and not f.name.startswith("."))
        return {
            "dry_run": True,
            "tenant_id": tenant_id,
            "tenant_name": tenant_name,
            "admin_email": resolved_admin,
            "discovered_members": members,
            "legacy_data_dir": str(legacy_data_dir),
            "target_tenant_dir": str((target_data_dir / "tenants" / tenant_id).resolve()),
            "auth_db_exists": auth_db_path.exists(),
            "history_db_exists": history_db_path.exists(),
            "raw_documents_found": raw_doc_count,
        }

    engine = create_db_engine(database_url)
    if init_schema:
        Base.metadata.create_all(engine)

    target_tenant_dir = (target_data_dir / "tenants" / tenant_id).resolve()
    target_tenant_dir.mkdir(parents=True, exist_ok=True)

    with session_scope(engine=engine) as session:
        member_map = _ensure_tenant_and_members(
            session, tenant_id, tenant_name, tenant_slug, members, resolved_primary
        )
        user_counts = _migrate_users_and_auth(
            session, tenant_id, resolved_admin, resolved_primary, auth_db_path, master_key
        )
        conn_counts = _migrate_connections_and_ai(
            session, tenant_id, member_map, resolved_primary, env_map, legacy_data_dir, master_key
        )
        asset_counts = _migrate_manual_assets_and_trades(
            session, tenant_id, member_map, resolved_primary, legacy_data_dir
        )
        hist_counts = _migrate_history_db(session, tenant_id, history_db_path)
        docs_count = _copy_and_index_documents(
            session, tenant_id, member_map[resolved_primary.lower()], legacy_data_dir, target_tenant_dir, copy_files
        )

    return {
        "dry_run": False,
        "database_url": normalize_database_url(database_url).split("@")[-1],
        "tenant_id": tenant_id,
        "members": members,
        **user_counts,
        **conn_counts,
        **asset_counts,
        **hist_counts,
        "uploaded_documents": docs_count,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate legacy portfolio aggregator data into Tenant #1.")
    parser.add_argument("--database-url", default=None, help="Target PostgreSQL DATABASE_URL (defaults to env).")
    parser.add_argument("--legacy-data-dir", default=str(BASE_DIR / "data"), help="Legacy data/ directory path.")
    parser.add_argument("--target-data-dir", default=str(settings.DATA_DIR), help="External DATA_DIR root.")
    parser.add_argument("--env-file", default=str(BASE_DIR / ".env"), help="Path to legacy .env file.")
    parser.add_argument("--tenant-id", default=settings.DEFAULT_TENANT_ID, help="UUID for Tenant #1.")
    parser.add_argument("--tenant-name", default="Default Household", help="Display name for Tenant #1.")
    parser.add_argument("--tenant-slug", default="default-household", help="Unique slug for Tenant #1.")
    parser.add_argument("--admin-email", default=None, help="Override Platform/Tenant Admin email.")
    parser.add_argument("--primary-name", default=None, help="Override primary portfolio owner name.")
    parser.add_argument("--no-copy-files", action="store_true", help="Index raw docs without copying files.")
    parser.add_argument("--init-schema", action="store_true", help="Create schema if Alembic wasn't run first.")
    parser.add_argument("--dry-run", action="store_true", help="Inspect legacy sources without writing.")
    args = parser.parse_args()

    summary = run_migration(
        database_url=args.database_url,
        legacy_data_dir=Path(args.legacy_data_dir).resolve(),
        target_data_dir=Path(args.target_data_dir).resolve(),
        env_path=Path(args.env_file).resolve(),
        tenant_id=args.tenant_id,
        tenant_name=args.tenant_name,
        tenant_slug=args.tenant_slug,
        admin_email=args.admin_email,
        primary_name=args.primary_name,
        copy_files=not args.no_copy_files,
        init_schema=args.init_schema,
        dry_run=args.dry_run,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
