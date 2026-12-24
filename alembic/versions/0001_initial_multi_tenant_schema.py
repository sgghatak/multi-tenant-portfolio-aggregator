"""Initial multi-tenant schema for PostgreSQL 18.

Revision ID: 0001_initial_multi_tenant
Revises:
Create Date: 2026-12-20
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_multi_tenant"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tenants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False, unique=True),
        sa.Column("base_currency", sa.String(10), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.String(40), nullable=False),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="member"),
        sa.Column("is_platform_admin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("allowed_member_ids_json", sa.Text(), nullable=False, server_default='["*"]'),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    op.create_index("idx_users_tenant_id", "users", ["tenant_id"])

    op.create_table(
        "user_auth",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("totp_secret_enc", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_totp_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("backup_codes_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lockout_until", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Float(), nullable=False, server_default="0"),
        sa.Column("last_login_at", sa.Float(), nullable=False, server_default="0"),
    )

    op.create_table(
        "invitations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("invite_type", sa.String(32), nullable=False),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True),
        sa.Column("proposed_tenant_name", sa.String(120), nullable=True),
        sa.Column("role", sa.String(32), nullable=False, server_default="member"),
        sa.Column("allowed_member_ids_json", sa.Text(), nullable=False, server_default='["*"]'),
        sa.Column("token_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("invited_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("expires_at", sa.String(40), nullable=False),
        sa.Column("accepted_at", sa.String(40), nullable=True),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    op.create_index("idx_invitations_email", "invitations", ["email"])
    op.create_index("idx_invitations_tenant_id", "invitations", ["tenant_id"])

    op.create_table(
        "tenant_ai_configs",
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("gemini_api_key_enc", sa.Text(), nullable=False, server_default=""),
        sa.Column("gemini_model", sa.String(120), nullable=False, server_default="gemini-2.5-flash"),
        sa.Column("groq_api_key_enc", sa.Text(), nullable=False, server_default=""),
        sa.Column("groq_model", sa.String(120), nullable=False, server_default="openai/gpt-oss-120b"),
        sa.Column("preferred_provider", sa.String(32), nullable=False, server_default="auto"),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )

    op.create_table(
        "portfolio_members",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("display_name", sa.String(100), nullable=False),
        sa.Column("relationship_tag", sa.String(40), nullable=False, server_default="member"),
        sa.Column("avatar_icon", sa.String(16), nullable=False, server_default="👤"),
        sa.Column("match_aliases_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.UniqueConstraint("tenant_id", "display_name", name="uq_member_tenant_name"),
    )
    op.create_index("idx_portfolio_members_tenant", "portfolio_members", ["tenant_id"])

    op.create_table(
        "broker_connections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("portfolio_members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("account_label", sa.String(120), nullable=False, server_default="Primary"),
        sa.Column("account_ref_masked", sa.String(64), nullable=False, server_default=""),
        sa.Column("credentials_enc", sa.Text(), nullable=False, server_default=""),
        sa.Column("token_cache_enc", sa.Text(), nullable=False, server_default=""),
        sa.Column("token_expires_at", sa.String(40), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("status", sa.String(32), nullable=False, server_default="disconnected"),
        sa.Column("last_synced_at", sa.String(40), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )
    op.create_index("idx_broker_conn_tenant_source", "broker_connections", ["tenant_id", "source"])

    op.create_table(
        "uploaded_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("portfolio_members.id", ondelete="SET NULL"), nullable=True),
        sa.Column("doc_type", sa.String(40), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_rel_path", sa.String(500), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("statement_date", sa.String(32), nullable=True),
        sa.Column("parse_status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("parse_error", sa.Text(), nullable=True),
        sa.Column("uploaded_at", sa.String(40), nullable=False),
        sa.UniqueConstraint("tenant_id", "storage_rel_path", name="uq_uploaded_doc_tenant_path"),
    )
    op.create_index("idx_uploaded_docs_tenant_type", "uploaded_documents", ["tenant_id", "doc_type"])

    op.create_table(
        "manual_assets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("portfolio_members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_type", sa.String(40), nullable=False),
        sa.Column("label", sa.String(120), nullable=False, server_default="Primary"),
        sa.Column("payload_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("updated_at", sa.String(40), nullable=False),
        sa.UniqueConstraint("tenant_id", "member_id", "source_type", "label", name="uq_manual_asset_key"),
    )
    op.create_index("idx_manual_assets_tenant_type", "manual_assets", ["tenant_id", "source_type"])

    op.create_table(
        "sip_mandates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("portfolio_members.id", ondelete="SET NULL"), nullable=True),
        sa.Column("scheme_name", sa.String(255), nullable=False),
        sa.Column("isin", sa.String(32), nullable=True),
        sa.Column("amount_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("frequency", sa.String(32), nullable=False, server_default="MONTHLY"),
        sa.Column("day_of_month", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("payload_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )
    op.create_index("idx_sip_mandates_tenant", "sip_mandates", ["tenant_id"])

    op.create_table(
        "reit_payout_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("portfolio_members.id", ondelete="SET NULL"), nullable=True),
        sa.Column("symbol", sa.String(64), nullable=False),
        sa.Column("payout_date", sa.String(20), nullable=False),
        sa.Column("amount_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("is_included", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.String(40), nullable=False),
        sa.UniqueConstraint("tenant_id", "member_id", "symbol", "payout_date", "amount_inr", name="uq_reit_payout_dedup"),
    )
    op.create_index("idx_reit_payout_tenant", "reit_payout_entries", ["tenant_id"])

    op.create_table(
        "cost_basis_overrides",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("portfolio_members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("symbol", sa.String(80), nullable=False),
        sa.Column("isin", sa.String(32), nullable=True),
        sa.Column("rule_type", sa.String(40), nullable=False),
        sa.Column("donor_label", sa.String(120), nullable=True),
        sa.Column("lots_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("updated_at", sa.String(40), nullable=False),
        sa.UniqueConstraint("tenant_id", "member_id", "symbol", "rule_type", name="uq_cost_override_tenant_member_sym_rule"),
    )
    op.create_index("idx_cost_basis_tenant_sym", "cost_basis_overrides", ["tenant_id", "symbol"])

    op.create_table(
        "trade_transactions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("portfolio_members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("symbol", sa.String(80), nullable=False),
        sa.Column("isin", sa.String(32), nullable=True),
        sa.Column("trade_date", sa.String(20), nullable=False),
        sa.Column("side", sa.String(16), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("price", sa.Float(), nullable=False, server_default="0"),
        sa.Column("amount_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("broker_label", sa.String(120), nullable=True),
        sa.Column("raw_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("dedup_hash", sa.String(64), nullable=False),
        sa.UniqueConstraint("tenant_id", "dedup_hash", name="uq_trade_tenant_dedup"),
    )
    op.create_index("idx_trade_tenant_member_sym", "trade_transactions", ["tenant_id", "member_id", "symbol"])

    op.create_table(
        "tenant_holdings_cache",
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("holding_id", sa.String(255), primary_key=True),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("portfolio_members.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("holding_json", sa.Text(), nullable=False),
        sa.Column("synced_at", sa.String(40), nullable=False),
    )
    op.create_index("idx_holdings_cache_tenant_src", "tenant_holdings_cache", ["tenant_id", "source"])

    # Tenant-scoped HistoryStore tables
    op.create_table(
        "snapshot_runs",
        sa.Column("run_id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(36), nullable=False),
        sa.Column("snapshot_date", sa.String(20), nullable=False),
        sa.Column("run_type", sa.String(40), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("holdings_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_value_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("total_invested_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("portfolio_xirr_pct", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    op.create_index("idx_snapshot_runs_tenant_date", "snapshot_runs", ["tenant_id", "snapshot_date"])

    op.create_table(
        "daily_category_snapshots",
        sa.Column("tenant_id", sa.String(36), primary_key=True),
        sa.Column("snapshot_date", sa.String(20), primary_key=True),
        sa.Column("owner", sa.String(100), primary_key=True),
        sa.Column("source", sa.String(40), primary_key=True),
        sa.Column("category_8", sa.String(64), primary_key=True),
        sa.Column("invested_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("current_value_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("net_cashflow_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("day_pnl_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("holdings_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("snapshot_type", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )
    op.create_index("idx_daily_cat_tenant_date", "daily_category_snapshots", ["tenant_id", "snapshot_date"])
    op.create_index(
        "idx_daily_cat_tenant_owner_cat",
        "daily_category_snapshots",
        ["tenant_id", "owner", "category_8", "snapshot_date"],
    )

    op.create_table(
        "manual_balance_audit",
        sa.Column("event_id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(36), nullable=False),
        sa.Column("event_date", sa.String(20), nullable=False),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("owner", sa.String(100), nullable=False),
        sa.Column("current_value_inr", sa.Float(), nullable=False),
        sa.Column("invested_inr", sa.Float(), nullable=False),
        sa.Column("annual_rate", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    op.create_index("idx_manual_audit_tenant_date", "manual_balance_audit", ["tenant_id", "event_date"])

    op.create_table(
        "target_allocation_profiles",
        sa.Column("tenant_id", sa.String(36), primary_key=True),
        sa.Column("profile_id", sa.String(64), primary_key=True),
        sa.Column("owner_scope", sa.String(100), nullable=False),
        sa.Column("scope_mode", sa.String(40), nullable=False),
        sa.Column("targets_json", sa.Text(), nullable=False),
        sa.Column("tolerance_band_pct", sa.Float(), nullable=False, server_default="3.0"),
        sa.Column("constraints_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )
    op.create_index(
        "idx_target_profiles_tenant_owner_scope",
        "target_allocation_profiles",
        ["tenant_id", "owner_scope", "scope_mode"],
    )

    op.create_table(
        "fire_scenarios",
        sa.Column("tenant_id", sa.String(36), primary_key=True),
        sa.Column("scenario_id", sa.String(64), primary_key=True),
        sa.Column("owner_scope", sa.String(100), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("config_json", sa.Text(), nullable=False),
        sa.Column("milestones_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )
    op.create_index("idx_fire_scenarios_tenant_owner", "fire_scenarios", ["tenant_id", "owner_scope"])

    # Global shared market reference tables
    op.create_table(
        "benchmark_daily_prices",
        sa.Column("benchmark_id", sa.String(64), primary_key=True),
        sa.Column("price_date", sa.String(20), primary_key=True),
        sa.Column("close_native", sa.Float(), nullable=False),
        sa.Column("adj_close_native", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(10), nullable=False),
        sa.Column("fx_to_inr", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("close_inr", sa.Float(), nullable=False),
        sa.Column("adj_close_inr", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )
    op.create_index("idx_benchmark_prices_date", "benchmark_daily_prices", ["price_date"])

    op.create_table(
        "market_cache_kv",
        sa.Column("cache_key", sa.String(160), primary_key=True),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )


def downgrade() -> None:
    for tbl in (
        "market_cache_kv",
        "benchmark_daily_prices",
        "fire_scenarios",
        "target_allocation_profiles",
        "manual_balance_audit",
        "daily_category_snapshots",
        "snapshot_runs",
        "tenant_holdings_cache",
        "trade_transactions",
        "cost_basis_overrides",
        "reit_payout_entries",
        "sip_mandates",
        "manual_assets",
        "uploaded_documents",
        "broker_connections",
        "portfolio_members",
        "tenant_ai_configs",
        "invitations",
        "user_auth",
        "users",
        "tenants",
    ):
        op.drop_table(tbl)
