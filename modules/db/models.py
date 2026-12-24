from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _new_uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    """Declarative base for multi-tenant portfolio aggregator schema."""


# ---------------------------------------------------------------------------
# Identity, Invite-Only Onboarding & BYOK AI Configuration
# ---------------------------------------------------------------------------


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    base_currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (Index("idx_users_tenant_id", "tenant_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="member")
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allowed_member_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default='["*"]')
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


class UserAuth(Base):
    __tablename__ = "user_auth"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    totp_secret_enc: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_totp_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    backup_codes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lockout_until: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    last_login_at: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (
        Index("idx_invitations_email", "email"),
        Index("idx_invitations_tenant_id", "tenant_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    invite_type: Mapped[str] = mapped_column(String(32), nullable=False)  # new_tenant | join_tenant
    tenant_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True
    )
    proposed_tenant_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="member")
    allowed_member_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default='["*"]')
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    invited_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    expires_at: Mapped[str] = mapped_column(String(40), nullable=False)
    accepted_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


class TenantAiConfig(Base):
    __tablename__ = "tenant_ai_configs"

    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    gemini_api_key_enc: Mapped[str] = mapped_column(Text, nullable=False, default="")
    gemini_model: Mapped[str] = mapped_column(String(120), nullable=False, default="gemini-2.5-flash")
    groq_api_key_enc: Mapped[str] = mapped_column(Text, nullable=False, default="")
    groq_model: Mapped[str] = mapped_column(String(120), nullable=False, default="openai/gpt-oss-120b")
    preferred_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="auto")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


# ---------------------------------------------------------------------------
# Portfolio Members, Broker Connections & Document Index
# ---------------------------------------------------------------------------


class PortfolioMember(Base):
    __tablename__ = "portfolio_members"
    __table_args__ = (
        UniqueConstraint("tenant_id", "display_name", name="uq_member_tenant_name"),
        Index("idx_portfolio_members_tenant", "tenant_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    relationship_tag: Mapped[str] = mapped_column(String(40), nullable=False, default="member")
    avatar_icon: Mapped[str] = mapped_column(String(16), nullable=False, default="👤")
    match_aliases_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


class BrokerConnection(Base):
    __tablename__ = "broker_connections"
    __table_args__ = (
        Index("idx_broker_conn_tenant_source", "tenant_id", "source"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    member_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("portfolio_members.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    account_label: Mapped[str] = mapped_column(String(120), nullable=False, default="Primary")
    account_ref_masked: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    credentials_enc: Mapped[str] = mapped_column(Text, nullable=False, default="")
    token_cache_enc: Mapped[str] = mapped_column(Text, nullable=False, default="")
    token_expires_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="disconnected")
    last_synced_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


class UploadedDocument(Base):
    __tablename__ = "uploaded_documents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "storage_rel_path", name="uq_uploaded_doc_tenant_path"),
        Index("idx_uploaded_docs_tenant_type", "tenant_id", "doc_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    member_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("portfolio_members.id", ondelete="SET NULL"), nullable=True
    )
    doc_type: Mapped[str] = mapped_column(String(40), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_rel_path: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    statement_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    parse_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    parse_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


# ---------------------------------------------------------------------------
# Manual Assets, Cost Overrides, Trades & Holdings Cache
# ---------------------------------------------------------------------------


class ManualAsset(Base):
    __tablename__ = "manual_assets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "member_id", "source_type", "label", name="uq_manual_asset_key"),
        Index("idx_manual_assets_tenant_type", "tenant_id", "source_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    member_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("portfolio_members.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False, default="Primary")
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


class SipMandate(Base):
    __tablename__ = "sip_mandates"
    __table_args__ = (Index("idx_sip_mandates_tenant", "tenant_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    member_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("portfolio_members.id", ondelete="SET NULL"), nullable=True
    )
    scheme_name: Mapped[str] = mapped_column(String(255), nullable=False)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    amount_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    frequency: Mapped[str] = mapped_column(String(32), nullable=False, default="MONTHLY")
    day_of_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


class ReitPayoutEntry(Base):
    __tablename__ = "reit_payout_entries"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "member_id", "symbol", "payout_date", "amount_inr",
            name="uq_reit_payout_dedup",
        ),
        Index("idx_reit_payout_tenant", "tenant_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    member_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("portfolio_members.id", ondelete="SET NULL"), nullable=True
    )
    symbol: Mapped[str] = mapped_column(String(64), nullable=False)
    payout_date: Mapped[str] = mapped_column(String(20), nullable=False)
    amount_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_included: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


class CostBasisOverride(Base):
    __tablename__ = "cost_basis_overrides"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "member_id", "symbol", "rule_type",
            name="uq_cost_override_tenant_member_sym_rule",
        ),
        Index("idx_cost_basis_tenant_sym", "tenant_id", "symbol"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    member_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("portfolio_members.id", ondelete="CASCADE"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String(80), nullable=False)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    rule_type: Mapped[str] = mapped_column(String(40), nullable=False)
    donor_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    lots_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


class TradeTransaction(Base):
    __tablename__ = "trade_transactions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "dedup_hash", name="uq_trade_tenant_dedup"),
        Index("idx_trade_tenant_member_sym", "tenant_id", "member_id", "symbol"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    member_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("portfolio_members.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    symbol: Mapped[str] = mapped_column(String(80), nullable=False)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    trade_date: Mapped[str] = mapped_column(String(20), nullable=False)
    side: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    amount_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    broker_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    raw_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    dedup_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class TenantHoldingsCache(Base):
    __tablename__ = "tenant_holdings_cache"
    __table_args__ = (Index("idx_holdings_cache_tenant_src", "tenant_id", "source"),)

    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    holding_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    member_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("portfolio_members.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    holding_json: Mapped[str] = mapped_column(Text, nullable=False)
    synced_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)


# ---------------------------------------------------------------------------
# HistoryStore Tables (Tenant-Scoped) & Global Shared Market Reference Tables
# ---------------------------------------------------------------------------


class SnapshotRun(Base):
    __tablename__ = "snapshot_runs"
    __table_args__ = (Index("idx_snapshot_runs_tenant_date", "tenant_id", "snapshot_date"),)

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False)
    snapshot_date: Mapped[str] = mapped_column(String(20), nullable=False)
    run_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    holdings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_value_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_invested_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    portfolio_xirr_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class DailyCategorySnapshot(Base):
    __tablename__ = "daily_category_snapshots"
    __table_args__ = (
        Index("idx_daily_cat_tenant_date", "tenant_id", "snapshot_date"),
        Index("idx_daily_cat_tenant_owner_cat", "tenant_id", "owner", "category_8", "snapshot_date"),
    )

    tenant_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    snapshot_date: Mapped[str] = mapped_column(String(20), primary_key=True)
    owner: Mapped[str] = mapped_column(String(100), primary_key=True)
    source: Mapped[str] = mapped_column(String(40), primary_key=True)
    category_8: Mapped[str] = mapped_column(String(64), primary_key=True)
    invested_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    current_value_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    net_cashflow_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    day_pnl_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    holdings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    snapshot_type: Mapped[str] = mapped_column(String(40), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class ManualBalanceAudit(Base):
    __tablename__ = "manual_balance_audit"
    __table_args__ = (Index("idx_manual_audit_tenant_date", "tenant_id", "event_date"),)

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False)
    event_date: Mapped[str] = mapped_column(String(20), nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    owner: Mapped[str] = mapped_column(String(100), nullable=False)
    current_value_inr: Mapped[float] = mapped_column(Float, nullable=False)
    invested_inr: Mapped[float] = mapped_column(Float, nullable=False)
    annual_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class TargetAllocationProfile(Base):
    __tablename__ = "target_allocation_profiles"
    __table_args__ = (
        Index("idx_target_profiles_tenant_owner_scope", "tenant_id", "owner_scope", "scope_mode"),
    )

    tenant_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_scope: Mapped[str] = mapped_column(String(100), nullable=False)
    scope_mode: Mapped[str] = mapped_column(String(40), nullable=False)
    targets_json: Mapped[str] = mapped_column(Text, nullable=False)
    tolerance_band_pct: Mapped[float] = mapped_column(Float, nullable=False, default=3.0)
    constraints_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class FireScenario(Base):
    __tablename__ = "fire_scenarios"
    __table_args__ = (Index("idx_fire_scenarios_tenant_owner", "tenant_id", "owner_scope"),)

    tenant_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scenario_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_scope: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    config_json: Mapped[str] = mapped_column(Text, nullable=False)
    milestones_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class BenchmarkDailyPrice(Base):
    __tablename__ = "benchmark_daily_prices"
    __table_args__ = (Index("idx_benchmark_prices_date", "price_date"),)

    benchmark_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    price_date: Mapped[str] = mapped_column(String(20), primary_key=True)
    close_native: Mapped[float] = mapped_column(Float, nullable=False)
    adj_close_native: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False)
    fx_to_inr: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    close_inr: Mapped[float] = mapped_column(Float, nullable=False)
    adj_close_inr: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class MarketCacheKV(Base):
    __tablename__ = "market_cache_kv"

    cache_key: Mapped[str] = mapped_column(String(160), primary_key=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_iso)
