from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

IST = timezone(timedelta(hours=5, minutes=30))


def ist_today() -> date:
    """Return current calendar date in IST (Asia/Kolkata)."""
    return datetime.now(timezone.utc).astimezone(IST).date()


def get_next_eod_snapshot_delta_seconds(
    now_ist: Optional[datetime] = None,
    hour: int = 15,
    minute: int = 45,
) -> float:
    """Seconds until the next daily Indian market EOD snapshot target (default 15:45 IST)."""
    if now_ist is None:
        now_ist = datetime.now(timezone.utc).astimezone(IST)
    target = now_ist.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now_ist:
        target = target + timedelta(days=1)
    return max(1.0, (target - now_ist).total_seconds())

try:
    from loguru import logger
except ImportError:
    import logging

    logger = logging.getLogger(__name__)
    logger.success = logger.info  # type: ignore[attr-defined]

from modules.categorizer import NON_MARKET_SOURCES, STRICT_8_CATEGORIES, map_to_strict_category
from modules.config import settings
from modules.models import AggregatedPortfolio, CanonicalHolding

SCOPE_TO_CATEGORY_MAP: Dict[str, str] = {
    c["key"]: c["name"] for c in STRICT_8_CATEGORIES
}
VALID_CATEGORIES = frozenset(c["name"] for c in STRICT_8_CATEGORIES)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _to_iso_date(d: Optional[date | str]) -> str:
    if d is None:
        return ist_today().isoformat()
    if isinstance(d, datetime):
        return d.date().isoformat()
    if isinstance(d, date):
        return d.isoformat()
    return str(d).strip()[:10]


def _holding_day_pnl_inr(h: CanonicalHolding) -> float:
    """Compute 1-day INR movement for a holding in native or INR currency."""
    import math
    if h.day_change is not None and math.isfinite(float(h.day_change)) and h.quantity:
        curr = (h.currency or "INR").upper()
        fx = float(h.forex_rate or 1.0) if curr != "INR" else 1.0
        pnl = float(h.day_change) * float(h.quantity) * fx
        if math.isfinite(pnl):
            return pnl
    if h.day_change_percentage is not None and math.isfinite(float(h.day_change_percentage)) and h.current_value_inr:
        denom = 1.0 + (float(h.day_change_percentage) / 100.0)
        if denom > 0 and math.isfinite(denom):
            prev_val = float(h.current_value_inr) / denom
            pnl = float(h.current_value_inr) - prev_val
            if math.isfinite(pnl):
                return pnl
    return 0.0


def _resolve_db_config(db_path: Optional[Path] = None, database_url: Optional[str] = None) -> Tuple[str, str]:
    """Return (dialect, target) where dialect is 'sqlite' or 'postgres'."""
    if db_path is not None:
        return "sqlite", str(db_path)

    raw_url = (database_url if database_url is not None else settings.DATABASE_URL or "").strip()
    if not raw_url:
        return "sqlite", str(settings.HISTORY_DB_PATH)

    lower = raw_url.lower()
    if lower.startswith("postgresql://") or lower.startswith("postgres://") or lower.startswith("postgresql+"):
        # Normalize SQLAlchemy-style scheme like postgresql+psycopg:// -> postgresql://
        if "+" in raw_url.split("://", 1)[0]:
            scheme_base, rest = raw_url.split("://", 1)
            raw_url = f"{scheme_base.split('+', 1)[0]}://{rest}"
        return "postgres", raw_url

    if lower.startswith("sqlite:///"):
        return "sqlite", raw_url[len("sqlite:///"):]

    return "sqlite", raw_url


class HistoryStore:
    """
    Postgres-portable repository for daily portfolio snapshots, reconstructed history,
    benchmark market prices, and manual balance checkpoints.

    Uses ANSI-portable SQL types and standard ON CONFLICT upserts so moving from local
    SQLite (data/portfolio_history.db) to a dedicated PostgreSQL container only requires
    setting DATABASE_URL and installing psycopg.
    """

    def __init__(
        self,
        db_path: Optional[Path] = None,
        database_url: Optional[str] = None,
        tenant_id: Optional[str] = None,
    ):
        self.dialect, self.target = _resolve_db_config(db_path=db_path, database_url=database_url)
        self.tenant_id: str = (tenant_id or settings.DEFAULT_TENANT_ID).strip()
        self._lock = threading.RLock()
        self._snapshot_pk_has_tenant: bool = True
        self._target_pk_has_tenant: bool = True
        self._fire_pk_has_tenant: bool = True
        self.init_db()

    def _sql(self, query: str) -> str:
        if self.dialect == "postgres":
            return query.replace("?", "%s")
        return query

    @contextmanager
    def _connect(self, write: bool = False) -> Iterator[Any]:
        if self.dialect == "postgres":
            try:
                import psycopg  # type: ignore
                from psycopg.rows import dict_row  # type: ignore
            except ImportError as exc:
                raise RuntimeError(
                    "DATABASE_URL is configured for PostgreSQL, but 'psycopg' is not installed. "
                    "Add 'psycopg[binary]' to requirements.txt to enable PostgreSQL."
                ) from exc

            conn = psycopg.connect(self.target, row_factory=dict_row)
            try:
                yield conn
                if write:
                    conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            return

        target_path = Path(self.target)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            conn = sqlite3.connect(str(target_path), timeout=30.0)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA synchronous=NORMAL")
                conn.execute("PRAGMA busy_timeout=5000")
                yield conn
                if write:
                    conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _table_columns(self, cur: Any, table_name: str) -> List[str]:
        if self.dialect == "postgres":
            cur.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = %s",
                (table_name,),
            )
            return [r["column_name"] for r in cur.fetchall()]
        cur.execute(f"PRAGMA table_info({table_name})")
        return [r["name"] for r in cur.fetchall()]

    def _pk_columns(self, cur: Any, table_name: str) -> List[str]:
        if self.dialect == "postgres":
            cur.execute(
                """
                SELECT a.attname AS col_name
                FROM pg_index i
                JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
                WHERE i.indrelid = %s::regclass AND i.indisprimary
                """,
                (table_name,),
            )
            return [r["col_name"] for r in cur.fetchall()]
        cur.execute(f"PRAGMA table_info({table_name})")
        return [r["name"] for r in cur.fetchall() if int(r["pk"] or 0) > 0]

    def init_db(self) -> None:
        """Create portable tables and indexes if they do not exist, and backfill tenant_id on legacy DBs."""
        default_tid = settings.DEFAULT_TENANT_ID
        ddl_statements = [
            f"""
            CREATE TABLE IF NOT EXISTS snapshot_runs (
                run_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL DEFAULT '{default_tid}',
                snapshot_date TEXT NOT NULL,
                run_type TEXT NOT NULL,
                status TEXT NOT NULL,
                holdings_count INTEGER NOT NULL DEFAULT 0,
                total_value_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                total_invested_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                portfolio_xirr_pct DOUBLE PRECISION,
                notes TEXT,
                created_at TEXT NOT NULL
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS daily_category_snapshots (
                tenant_id TEXT NOT NULL DEFAULT '{default_tid}',
                snapshot_date TEXT NOT NULL,
                owner TEXT NOT NULL,
                source TEXT NOT NULL,
                category_8 TEXT NOT NULL,
                invested_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                current_value_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                net_cashflow_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                day_pnl_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                holdings_count INTEGER NOT NULL DEFAULT 0,
                snapshot_type TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, snapshot_date, owner, source, category_8)
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_daily_snap_date_owner
            ON daily_category_snapshots (snapshot_date, owner)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_daily_snap_owner_cat_date
            ON daily_category_snapshots (owner, category_8, snapshot_date)
            """,
            """
            CREATE TABLE IF NOT EXISTS benchmark_daily_prices (
                benchmark_id TEXT NOT NULL,
                price_date TEXT NOT NULL,
                close_native DOUBLE PRECISION NOT NULL,
                adj_close_native DOUBLE PRECISION NOT NULL,
                currency TEXT NOT NULL,
                fx_to_inr DOUBLE PRECISION NOT NULL DEFAULT 1.0,
                close_inr DOUBLE PRECISION NOT NULL,
                adj_close_inr DOUBLE PRECISION NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (benchmark_id, price_date)
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_benchmark_date
            ON benchmark_daily_prices (benchmark_id, price_date)
            """,
            f"""
            CREATE TABLE IF NOT EXISTS manual_balance_audit (
                event_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL DEFAULT '{default_tid}',
                event_date TEXT NOT NULL,
                source TEXT NOT NULL,
                owner TEXT NOT NULL,
                current_value_inr DOUBLE PRECISION NOT NULL,
                invested_inr DOUBLE PRECISION NOT NULL,
                annual_rate DOUBLE PRECISION,
                notes TEXT,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_manual_audit_source_date
            ON manual_balance_audit (source, event_date)
            """,
            f"""
            CREATE TABLE IF NOT EXISTS target_allocation_profiles (
                tenant_id TEXT NOT NULL DEFAULT '{default_tid}',
                profile_id TEXT NOT NULL,
                owner_scope TEXT NOT NULL,
                scope_mode TEXT NOT NULL,
                targets_json TEXT NOT NULL,
                tolerance_band_pct DOUBLE PRECISION NOT NULL DEFAULT 3.0,
                constraints_json TEXT NOT NULL DEFAULT '{{}}',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, profile_id)
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_target_profiles_owner_scope
            ON target_allocation_profiles (owner_scope, scope_mode)
            """,
            f"""
            CREATE TABLE IF NOT EXISTS fire_scenarios (
                tenant_id TEXT NOT NULL DEFAULT '{default_tid}',
                scenario_id TEXT NOT NULL,
                owner_scope TEXT NOT NULL,
                name TEXT NOT NULL,
                config_json TEXT NOT NULL,
                milestones_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, scenario_id)
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_fire_scenarios_owner
            ON fire_scenarios (owner_scope)
            """,
        ]

        tenant_tables = (
            "snapshot_runs",
            "daily_category_snapshots",
            "manual_balance_audit",
            "target_allocation_profiles",
            "fire_scenarios",
        )

        with self._connect(write=True) as conn:
            cur = conn.cursor()
            for stmt in ddl_statements:
                cur.execute(stmt)
            for tbl in tenant_tables:
                cols = self._table_columns(cur, tbl)
                if "tenant_id" not in cols:
                    cur.execute(
                        f"ALTER TABLE {tbl} ADD COLUMN tenant_id TEXT NOT NULL DEFAULT '{default_tid}'"
                    )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_daily_cat_tenant_date ON daily_category_snapshots (tenant_id, snapshot_date)"
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_snapshot_runs_tenant_date ON snapshot_runs (tenant_id, snapshot_date)"
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_manual_audit_tenant_date ON manual_balance_audit (tenant_id, event_date)"
            )
            self._snapshot_pk_has_tenant = "tenant_id" in self._pk_columns(cur, "daily_category_snapshots")
            self._target_pk_has_tenant = "tenant_id" in self._pk_columns(cur, "target_allocation_profiles")
            self._fire_pk_has_tenant = "tenant_id" in self._pk_columns(cur, "fire_scenarios")

    def record_portfolio_snapshot(
        self,
        portfolio: AggregatedPortfolio,
        snapshot_date: Optional[date | str] = None,
        snapshot_type: str = "LIVE_SNAPSHOT",
        net_cashflows_by_bucket: Optional[Dict[Tuple[str, str, str], float]] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Persist an aggregated portfolio snapshot grouped by (owner, source, category_8).

        For LIVE_SNAPSHOT runs on a given date, replaces all existing rows on that date
        atomically so deleted/sold positions do not leave stale buckets behind and live
        ground truth strictly supersedes any reconstructed point on that date.
        """
        snap_dt = _to_iso_date(snapshot_date)
        now_iso = _utc_now_iso()
        cf_map = net_cashflows_by_bucket or {}

        buckets: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
        for h in portfolio.holdings or []:
            owner = (h.owner or "Primary").strip() or "Primary"
            source = h.source.value if hasattr(h.source, "value") else str(h.source)
            source = source.upper().strip()
            cat8 = map_to_strict_category(h)
            key = (owner, source, cat8)
            if key not in buckets:
                buckets[key] = {
                    "invested_inr": 0.0,
                    "current_value_inr": 0.0,
                    "day_pnl_inr": 0.0,
                    "holdings_count": 0,
                }
            b = buckets[key]
            b["invested_inr"] += float(h.invested_value or 0.0)
            b["current_value_inr"] += float(h.current_value_inr if h.current_value_inr is not None else (h.current_value or 0.0))
            b["day_pnl_inr"] += _holding_day_pnl_inr(h)
            b["holdings_count"] += 1

        rows_to_write: List[Tuple[Any, ...]] = []
        total_val = 0.0
        total_inv = 0.0
        for (owner, source, cat8), b in sorted(buckets.items()):
            val_r = round(b["current_value_inr"], 2)
            inv_r = round(b["invested_inr"], 2)
            pnl_r = round(b["day_pnl_inr"], 2)
            cf_r = round(float(cf_map.get((owner, source, cat8), 0.0)), 2)
            total_val += val_r
            total_inv += inv_r
            rows_to_write.append((
                self.tenant_id,
                snap_dt,
                owner,
                source,
                cat8,
                inv_r,
                val_r,
                cf_r,
                pnl_r,
                int(b["holdings_count"]),
                snapshot_type,
                now_iso,
            ))

        run_id = f"{snapshot_type.lower()}_{snap_dt}_{uuid.uuid4().hex[:8]}"
        conflict_cols = (
            "tenant_id, snapshot_date, owner, source, category_8"
            if self._snapshot_pk_has_tenant
            else "snapshot_date, owner, source, category_8"
        )
        upsert_sql = self._sql(f"""
            INSERT INTO daily_category_snapshots (
                tenant_id, snapshot_date, owner, source, category_8,
                invested_inr, current_value_inr, net_cashflow_inr, day_pnl_inr,
                holdings_count, snapshot_type, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT ({conflict_cols}) DO UPDATE SET
                tenant_id = excluded.tenant_id,
                invested_inr = excluded.invested_inr,
                current_value_inr = excluded.current_value_inr,
                net_cashflow_inr = excluded.net_cashflow_inr,
                day_pnl_inr = excluded.day_pnl_inr,
                holdings_count = excluded.holdings_count,
                snapshot_type = excluded.snapshot_type,
                updated_at = excluded.updated_at
        """)
        run_sql = self._sql("""
            INSERT INTO snapshot_runs (
                run_id, tenant_id, snapshot_date, run_type, status,
                holdings_count, total_value_inr, total_invested_inr,
                portfolio_xirr_pct, notes, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """)

        with self._connect(write=True) as conn:
            cur = conn.cursor()
            if snapshot_type == "LIVE_SNAPSHOT":
                cur.execute(
                    self._sql("DELETE FROM daily_category_snapshots WHERE tenant_id = ? AND snapshot_date = ?"),
                    (self.tenant_id, snap_dt),
                )
            if rows_to_write:
                cur.executemany(upsert_sql, rows_to_write)
            cur.execute(
                run_sql,
                (
                    run_id,
                    self.tenant_id,
                    snap_dt,
                    snapshot_type,
                    "SUCCESS",
                    len(portfolio.holdings or []),
                    round(total_val, 2),
                    round(total_inv, 2),
                    portfolio.portfolio_xirr_percentage,
                    notes,
                    now_iso,
                ),
            )

        return {
            "run_id": run_id,
            "snapshot_date": snap_dt,
            "snapshot_type": snapshot_type,
            "buckets_written": len(rows_to_write),
            "holdings_count": len(portfolio.holdings or []),
            "total_value_inr": round(total_val, 2),
            "total_invested_inr": round(total_inv, 2),
        }

    def upsert_reconstructed_rows(
        self,
        rows: Sequence[Dict[str, Any]],
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Persist reconstructed historical rows without ever overwriting existing LIVE_SNAPSHOT rows.
        Each item must provide: snapshot_date, owner, source, category_8, invested_inr, current_value_inr.
        Optional fields: net_cashflow_inr, day_pnl_inr, holdings_count.
        """
        now_iso = _utc_now_iso()
        if not rows:
            return {"rows_attempted": 0, "rows_written": 0, "live_dates_skipped": 0}

        with self._connect(write=False) as conn:
            cur = conn.cursor()
            cur.execute(
                self._sql(
                    "SELECT DISTINCT snapshot_date FROM daily_category_snapshots "
                    "WHERE tenant_id = ? AND snapshot_type = 'LIVE_SNAPSHOT'"
                ),
                (self.tenant_id,),
            )
            live_dates = {r["snapshot_date"] for r in cur.fetchall()}

        params: List[Tuple[Any, ...]] = []
        skipped_dates = set()
        for r in rows:
            s_dt = _to_iso_date(r["snapshot_date"])
            if s_dt in live_dates:
                skipped_dates.add(s_dt)
                continue
            params.append((
                self.tenant_id,
                s_dt,
                str(r.get("owner") or "Primary").strip(),
                str(r["source"]).upper().strip(),
                str(r["category_8"]).strip(),
                round(float(r.get("invested_inr") or 0.0), 2),
                round(float(r.get("current_value_inr") or 0.0), 2),
                round(float(r.get("net_cashflow_inr") or 0.0), 2),
                round(float(r.get("day_pnl_inr") or 0.0), 2),
                int(r.get("holdings_count") or 0),
                "RECONSTRUCTED",
                now_iso,
            ))

        conflict_cols = (
            "tenant_id, snapshot_date, owner, source, category_8"
            if self._snapshot_pk_has_tenant
            else "snapshot_date, owner, source, category_8"
        )
        upsert_sql = self._sql(f"""
            INSERT INTO daily_category_snapshots (
                tenant_id, snapshot_date, owner, source, category_8,
                invested_inr, current_value_inr, net_cashflow_inr, day_pnl_inr,
                holdings_count, snapshot_type, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT ({conflict_cols}) DO UPDATE SET
                tenant_id = excluded.tenant_id,
                invested_inr = excluded.invested_inr,
                current_value_inr = excluded.current_value_inr,
                net_cashflow_inr = excluded.net_cashflow_inr,
                day_pnl_inr = excluded.day_pnl_inr,
                holdings_count = excluded.holdings_count,
                snapshot_type = excluded.snapshot_type,
                updated_at = excluded.updated_at
            WHERE daily_category_snapshots.snapshot_type != 'LIVE_SNAPSHOT'
        """)

        with self._connect(write=True) as conn:
            cur = conn.cursor()
            if params:
                cur.executemany(upsert_sql, params)
            cur.execute(
                self._sql("""
                    INSERT INTO snapshot_runs (
                        run_id, tenant_id, snapshot_date, run_type, status,
                        holdings_count, total_value_inr, total_invested_inr,
                        portfolio_xirr_pct, notes, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """),
                (
                    f"backfill_{_to_iso_date(None)}_{uuid.uuid4().hex[:8]}",
                    self.tenant_id,
                    _to_iso_date(None),
                    "BACKFILL",
                    "SUCCESS",
                    len(params),
                    0.0,
                    0.0,
                    None,
                    notes or f"Reconstructed {len(params)} rows (skipped {len(skipped_dates)} live dates)",
                    now_iso,
                ),
            )

        return {
            "rows_attempted": len(rows),
            "rows_written": len(params),
            "live_dates_skipped": len(skipped_dates),
        }

    def query_daily_series(
        self,
        start_date: Optional[date | str] = None,
        end_date: Optional[date | str] = None,
        owners: Optional[Sequence[str]] = None,
        scope: str = "ALL",
        include_breakdown: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Aggregate daily time series over daily_category_snapshots.

        - owners: None or ['*'] includes all owners; otherwise case-insensitive filter
          matching RBAC allowed_owners or single-member selection.
        - scope: 'ALL' (total net worth), 'MARKET_ONLY' (excludes non-market retiral/cash
          baselines), or any 8-category key/name (e.g. 'INDIA_EQUITY', 'India Equity').
        """
        clauses: List[str] = ["tenant_id = ?"]
        args: List[Any] = [self.tenant_id]

        if start_date:
            clauses.append("snapshot_date >= ?")
            args.append(_to_iso_date(start_date))
        if end_date:
            clauses.append("snapshot_date <= ?")
            args.append(_to_iso_date(end_date))

        if owners and "*" not in owners:
            norm_owners = [str(o).strip().lower() for o in owners if str(o).strip()]
            if not norm_owners:
                return []
            placeholders = ", ".join(["?"] * len(norm_owners))
            clauses.append(f"LOWER(owner) IN ({placeholders})")
            args.extend(norm_owners)

        norm_scope = (scope or "ALL").strip()
        scope_upper = norm_scope.upper()
        if scope_upper == "MARKET_ONLY":
            excl = sorted(NON_MARKET_SOURCES)
            placeholders = ", ".join(["?"] * len(excl))
            clauses.append(f"UPPER(source) NOT IN ({placeholders})")
            args.extend(excl)
        elif scope_upper != "ALL":
            cat_name = SCOPE_TO_CATEGORY_MAP.get(scope_upper)
            if not cat_name and norm_scope in VALID_CATEGORIES:
                cat_name = norm_scope
            if not cat_name:
                raise ValueError(f"Unsupported portfolio history scope: {scope}")
            clauses.append("category_8 = ?")
            args.append(cat_name)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = self._sql(f"""
            SELECT
                snapshot_date,
                category_8,
                SUM(invested_inr) AS invested_inr,
                SUM(current_value_inr) AS current_value_inr,
                SUM(net_cashflow_inr) AS net_cashflow_inr,
                SUM(day_pnl_inr) AS day_pnl_inr,
                SUM(holdings_count) AS holdings_count,
                MAX(CASE WHEN snapshot_type = 'LIVE_SNAPSHOT' THEN 1 ELSE 0 END) AS has_live
            FROM daily_category_snapshots
            {where_sql}
            GROUP BY snapshot_date, category_8
            ORDER BY snapshot_date ASC, category_8 ASC
        """)

        with self._connect(write=False) as conn:
            cur = conn.cursor()
            cur.execute(sql, tuple(args))
            rows = cur.fetchall()

        by_date: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            dt = r["snapshot_date"]
            if dt not in by_date:
                by_date[dt] = {
                    "date": dt,
                    "portfolio_value_inr": 0.0,
                    "invested_inr": 0.0,
                    "wealth_gain_inr": 0.0,
                    "net_cashflow_inr": 0.0,
                    "day_pnl_inr": 0.0,
                    "holdings_count": 0,
                    "data_quality": "RECONSTRUCTED",
                }
                if include_breakdown:
                    by_date[dt]["categories"] = {}

            entry = by_date[dt]
            val = float(r["current_value_inr"] or 0.0)
            inv = float(r["invested_inr"] or 0.0)
            entry["portfolio_value_inr"] += val
            entry["invested_inr"] += inv
            entry["net_cashflow_inr"] += float(r["net_cashflow_inr"] or 0.0)
            entry["day_pnl_inr"] += float(r["day_pnl_inr"] or 0.0)
            entry["holdings_count"] += int(r["holdings_count"] or 0)
            if int(r["has_live"] or 0) == 1:
                entry["data_quality"] = "LIVE_SNAPSHOT"
            if include_breakdown:
                entry["categories"][r["category_8"]] = round(val, 2)

        result: List[Dict[str, Any]] = []
        for dt in sorted(by_date.keys()):
            item = by_date[dt]
            item["portfolio_value_inr"] = round(item["portfolio_value_inr"], 2)
            item["invested_inr"] = round(item["invested_inr"], 2)
            item["wealth_gain_inr"] = round(item["portfolio_value_inr"] - item["invested_inr"], 2)
            item["net_cashflow_inr"] = round(item["net_cashflow_inr"], 2)
            item["day_pnl_inr"] = round(item["day_pnl_inr"], 2)
            result.append(item)
        return result

    def upsert_benchmark_prices(self, rows: Sequence[Dict[str, Any]]) -> int:
        """Persist or refresh historical daily benchmark candles."""
        if not rows:
            return 0
        now_iso = _utc_now_iso()
        params = [
            (
                str(r["benchmark_id"]).upper().strip(),
                _to_iso_date(r["price_date"]),
                float(r["close_native"]),
                float(r.get("adj_close_native", r["close_native"])),
                str(r.get("currency") or "INR").upper().strip(),
                float(r.get("fx_to_inr") or 1.0),
                float(r.get("close_inr", r["close_native"])),
                float(r.get("adj_close_inr", r.get("close_inr", r["close_native"]))),
                now_iso,
            )
            for r in rows
        ]

        sql = self._sql("""
            INSERT INTO benchmark_daily_prices (
                benchmark_id, price_date, close_native, adj_close_native,
                currency, fx_to_inr, close_inr, adj_close_inr, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (benchmark_id, price_date) DO UPDATE SET
                close_native = excluded.close_native,
                adj_close_native = excluded.adj_close_native,
                currency = excluded.currency,
                fx_to_inr = excluded.fx_to_inr,
                close_inr = excluded.close_inr,
                adj_close_inr = excluded.adj_close_inr,
                updated_at = excluded.updated_at
        """)
        with self._connect(write=True) as conn:
            cur = conn.cursor()
            cur.executemany(sql, params)
        return len(params)

    def query_benchmark_prices(
        self,
        benchmark_ids: Sequence[str],
        start_date: Optional[date | str] = None,
        end_date: Optional[date | str] = None,
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Retrieve cached daily benchmark prices grouped by benchmark_id."""
        norm_ids = [str(b).upper().strip() for b in benchmark_ids if str(b).strip()]
        if not norm_ids:
            return {}

        placeholders = ", ".join(["?"] * len(norm_ids))
        clauses = [f"benchmark_id IN ({placeholders})"]
        args: List[Any] = list(norm_ids)

        if start_date:
            clauses.append("price_date >= ?")
            args.append(_to_iso_date(start_date))
        if end_date:
            clauses.append("price_date <= ?")
            args.append(_to_iso_date(end_date))

        sql = self._sql(f"""
            SELECT benchmark_id, price_date, close_native, adj_close_native,
                   currency, fx_to_inr, close_inr, adj_close_inr
            FROM benchmark_daily_prices
            WHERE {' AND '.join(clauses)}
            ORDER BY benchmark_id ASC, price_date ASC
        """)

        grouped: Dict[str, List[Dict[str, Any]]] = {bid: [] for bid in norm_ids}
        with self._connect(write=False) as conn:
            cur = conn.cursor()
            cur.execute(sql, tuple(args))
            for r in cur.fetchall():
                grouped.setdefault(r["benchmark_id"], []).append({
                    "price_date": r["price_date"],
                    "close_native": float(r["close_native"]),
                    "adj_close_native": float(r["adj_close_native"]),
                    "currency": r["currency"],
                    "fx_to_inr": float(r["fx_to_inr"]),
                    "close_inr": float(r["close_inr"]),
                    "adj_close_inr": float(r["adj_close_inr"]),
                })
        return grouped

    def record_manual_balance_event(
        self,
        source: str,
        current_value_inr: float,
        invested_inr: float,
        event_date: Optional[date | str] = None,
        owner: str = "Primary",
        annual_rate: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> str:
        """Append a manual balance checkpoint (Cash, Gratuity, Insurance) for accurate forward curves."""
        event_id = f"{source.lower()}_{_to_iso_date(event_date)}_{uuid.uuid4().hex[:8]}"
        sql = self._sql("""
            INSERT INTO manual_balance_audit (
                event_id, tenant_id, event_date, source, owner,
                current_value_inr, invested_inr, annual_rate, notes, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """)
        with self._connect(write=True) as conn:
            cur = conn.cursor()
            cur.execute(
                sql,
                (
                    event_id,
                    self.tenant_id,
                    _to_iso_date(event_date),
                    source.upper().strip(),
                    (owner or "Primary").strip(),
                    round(float(current_value_inr), 2),
                    round(float(invested_inr), 2),
                    float(annual_rate) if annual_rate is not None else None,
                    notes,
                    _utc_now_iso(),
                ),
            )
        return event_id

    def query_manual_balance_events(self, source: Optional[str] = None) -> List[Dict[str, Any]]:
        """List recorded manual balance checkpoints ordered chronologically."""
        clauses = ["tenant_id = ?"]
        args: List[Any] = [self.tenant_id]
        if source:
            clauses.append("UPPER(source) = ?")
            args.append(source.upper().strip())
        where_sql = f"WHERE {' AND '.join(clauses)}"
        sql = self._sql(f"""
            SELECT event_id, event_date, source, owner, current_value_inr, invested_inr, annual_rate, notes, created_at
            FROM manual_balance_audit
            {where_sql}
            ORDER BY event_date ASC, created_at ASC
        """)
        with self._connect(write=False) as conn:
            cur = conn.cursor()
            cur.execute(sql, tuple(args))
            return [dict(r) for r in cur.fetchall()]

    def get_coverage_stats(self) -> Dict[str, Any]:
        """Return summary coverage metadata across live snapshots, reconstructed rows, and benchmarks."""
        with self._connect(write=False) as conn:
            cur = conn.cursor()
            cur.execute(
                self._sql("""
                    SELECT
                        COUNT(DISTINCT CASE WHEN snapshot_type = 'LIVE_SNAPSHOT' THEN snapshot_date END) AS live_days,
                        MIN(CASE WHEN snapshot_type = 'LIVE_SNAPSHOT' THEN snapshot_date END) AS earliest_live_snapshot,
                        MAX(CASE WHEN snapshot_type = 'LIVE_SNAPSHOT' THEN snapshot_date END) AS latest_live_snapshot,
                        COUNT(DISTINCT CASE WHEN snapshot_type = 'RECONSTRUCTED' THEN snapshot_date END) AS reconstructed_days,
                        MIN(CASE WHEN snapshot_type = 'RECONSTRUCTED' THEN snapshot_date END) AS earliest_reconstructed,
                        MAX(CASE WHEN snapshot_type = 'RECONSTRUCTED' THEN snapshot_date END) AS latest_reconstructed,
                        COUNT(*) AS total_rows
                    FROM daily_category_snapshots
                    WHERE tenant_id = ?
                """),
                (self.tenant_id,),
            )
            snap_row = dict(cur.fetchone() or {})
            cur.execute("""
                SELECT COUNT(DISTINCT benchmark_id) AS benchmark_count,
                       MIN(price_date) AS earliest_benchmark_date,
                       MAX(price_date) AS latest_benchmark_date
                FROM benchmark_daily_prices
            """)
            bm_row = dict(cur.fetchone() or {})
        return {
            "dialect": self.dialect,
            "tenant_id": self.tenant_id,
            **snap_row,
            **bm_row,
        }

    def upsert_target_profile(
        self,
        owner_scope: str,
        scope_mode: str,
        targets: Dict[str, float],
        tolerance_band_pct: float = 3.0,
        constraints: Optional[Dict[str, Any]] = None,
        profile_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Persist or update a target asset-allocation policy profile."""
        clean_owner = (owner_scope or "ALL").strip() or "ALL"
        clean_scope = (scope_mode or "LIQUID_DEPLOYABLE").strip().upper()
        pid = (profile_id or f"{clean_owner}:{clean_scope}").strip()
        now_iso = _utc_now_iso()
        targets_str = json.dumps(targets or {}, sort_keys=True)
        constraints_str = json.dumps(constraints or {}, sort_keys=True)
        band = float(tolerance_band_pct)

        conflict_cols = "tenant_id, profile_id" if self._target_pk_has_tenant else "profile_id"
        sql = self._sql(f"""
            INSERT INTO target_allocation_profiles (
                tenant_id, profile_id, owner_scope, scope_mode, targets_json,
                tolerance_band_pct, constraints_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT ({conflict_cols}) DO UPDATE SET
                owner_scope = excluded.owner_scope,
                scope_mode = excluded.scope_mode,
                targets_json = excluded.targets_json,
                tolerance_band_pct = excluded.tolerance_band_pct,
                constraints_json = excluded.constraints_json,
                updated_at = excluded.updated_at
        """)
        with self._connect(write=True) as conn:
            conn.cursor().execute(
                sql,
                (self.tenant_id, pid, clean_owner, clean_scope, targets_str, band, constraints_str, now_iso),
            )
        return {
            "profile_id": pid,
            "owner_scope": clean_owner,
            "scope_mode": clean_scope,
            "targets": dict(targets or {}),
            "tolerance_band_pct": band,
            "constraints": dict(constraints or {}),
            "updated_at": now_iso,
        }

    def get_target_profile(
        self,
        owner_scope: str = "ALL",
        scope_mode: str = "LIQUID_DEPLOYABLE",
        profile_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Retrieve saved target allocation policy profile if present."""
        clean_owner = (owner_scope or "ALL").strip() or "ALL"
        clean_scope = (scope_mode or "LIQUID_DEPLOYABLE").strip().upper()
        pid = (profile_id or f"{clean_owner}:{clean_scope}").strip()
        sql = self._sql("""
            SELECT profile_id, owner_scope, scope_mode, targets_json,
                   tolerance_band_pct, constraints_json, updated_at
            FROM target_allocation_profiles
            WHERE tenant_id = ? AND profile_id = ?
        """)
        with self._connect(write=False) as conn:
            cur = conn.cursor()
            cur.execute(sql, (self.tenant_id, pid))
            row = cur.fetchone()
        if not row:
            return None
        d = dict(row)
        return {
            "profile_id": d["profile_id"],
            "owner_scope": d["owner_scope"],
            "scope_mode": d["scope_mode"],
            "targets": json.loads(d.get("targets_json") or "{}"),
            "tolerance_band_pct": float(d.get("tolerance_band_pct") or 3.0),
            "constraints": json.loads(d.get("constraints_json") or "{}"),
            "updated_at": d["updated_at"],
        }

    def upsert_fire_scenario(
        self,
        owner_scope: str,
        name: str,
        config: Dict[str, Any],
        milestones: Optional[List[Dict[str, Any]]] = None,
        scenario_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Persist or update a FIRE planner configuration & milestone list."""
        clean_owner = (owner_scope or "ALL").strip() or "ALL"
        clean_name = (name or "Default FIRE Plan").strip()
        sid = (scenario_id or f"{clean_owner}:default").strip()
        now_iso = _utc_now_iso()
        cfg_str = json.dumps(config or {}, sort_keys=True)
        ms_str = json.dumps(milestones or [], sort_keys=True)

        conflict_cols = "tenant_id, scenario_id" if self._fire_pk_has_tenant else "scenario_id"
        sql = self._sql(f"""
            INSERT INTO fire_scenarios (
                tenant_id, scenario_id, owner_scope, name, config_json, milestones_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT ({conflict_cols}) DO UPDATE SET
                owner_scope = excluded.owner_scope,
                name = excluded.name,
                config_json = excluded.config_json,
                milestones_json = excluded.milestones_json,
                updated_at = excluded.updated_at
        """)
        with self._connect(write=True) as conn:
            conn.cursor().execute(sql, (self.tenant_id, sid, clean_owner, clean_name, cfg_str, ms_str, now_iso))
        return {
            "scenario_id": sid,
            "owner_scope": clean_owner,
            "name": clean_name,
            "config": dict(config or {}),
            "milestones": list(milestones or []),
            "updated_at": now_iso,
        }

    @staticmethod
    def _decode_fire_row(row: Any) -> Dict[str, Any]:
        d = dict(row)
        return {
            "scenario_id": d["scenario_id"],
            "owner_scope": d["owner_scope"],
            "name": d["name"],
            "config": json.loads(d.get("config_json") or "{}"),
            "milestones": json.loads(d.get("milestones_json") or "[]"),
            "updated_at": d["updated_at"],
        }

    def get_fire_scenario(self, scenario_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single FIRE scenario by ID."""
        sql = self._sql("""
            SELECT scenario_id, owner_scope, name, config_json, milestones_json, updated_at
            FROM fire_scenarios
            WHERE tenant_id = ? AND scenario_id = ?
        """)
        with self._connect(write=False) as conn:
            cur = conn.cursor()
            cur.execute(sql, (self.tenant_id, scenario_id))
            row = cur.fetchone()
        return self._decode_fire_row(row) if row else None

    def list_fire_scenarios(self, owner_scope: Optional[str] = None) -> List[Dict[str, Any]]:
        """List saved FIRE scenarios, optionally filtered by owner scope."""
        clauses = ["tenant_id = ?"]
        args: List[Any] = [self.tenant_id]
        if owner_scope:
            clauses.append("owner_scope = ?")
            args.append(owner_scope)
        where_sql = f"WHERE {' AND '.join(clauses)}"
        sql = self._sql(f"""
            SELECT scenario_id, owner_scope, name, config_json, milestones_json, updated_at
            FROM fire_scenarios
            {where_sql}
            ORDER BY updated_at DESC, scenario_id ASC
        """)
        with self._connect(write=False) as conn:
            cur = conn.cursor()
            cur.execute(sql, tuple(args))
            return [self._decode_fire_row(r) for r in cur.fetchall()]

    def delete_fire_scenario(self, scenario_id: str) -> bool:
        """Delete a saved FIRE scenario; returns True if a row was removed."""
        sql = self._sql("DELETE FROM fire_scenarios WHERE tenant_id = ? AND scenario_id = ?")
        with self._connect(write=True) as conn:
            cur = conn.cursor()
            cur.execute(sql, (self.tenant_id, scenario_id))
            return bool(getattr(cur, "rowcount", 0))

    def export_all_tables(self) -> Dict[str, List[Dict[str, Any]]]:
        """Export all 6 tables in portable dict lists for backup or SQLite -> PostgreSQL migration."""
        tenant_tables = (
            "snapshot_runs",
            "daily_category_snapshots",
            "manual_balance_audit",
            "target_allocation_profiles",
            "fire_scenarios",
        )
        dump: Dict[str, List[Dict[str, Any]]] = {}
        with self._connect(write=False) as conn:
            cur = conn.cursor()
            for tbl in tenant_tables:
                cur.execute(self._sql(f"SELECT * FROM {tbl} WHERE tenant_id = ?"), (self.tenant_id,))
                dump[tbl] = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT * FROM benchmark_daily_prices")
            dump["benchmark_daily_prices"] = [dict(r) for r in cur.fetchall()]
        return dump


_store_lock = threading.Lock()
_stores_by_tenant: Dict[str, HistoryStore] = {}


def get_history_store(tenant_id: Optional[str] = None) -> HistoryStore:
    """Return process-wide HistoryStore instance scoped to tenant_id."""
    resolved_tid = (tenant_id or settings.DEFAULT_TENANT_ID).strip()
    store = _stores_by_tenant.get(resolved_tid)
    if store is None:
        with _store_lock:
            store = _stores_by_tenant.get(resolved_tid)
            if store is None:
                store = HistoryStore(tenant_id=resolved_tid)
                _stores_by_tenant[resolved_tid] = store
    return store


def record_snapshot_safe(
    portfolio: AggregatedPortfolio,
    notes: Optional[str] = None,
    store: Optional[HistoryStore] = None,
    tenant_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Safely record today's IST LIVE_SNAPSHOT without breaking caller flows on failure."""
    if not portfolio or not portfolio.holdings:
        return None
    try:
        target_store = store or get_history_store(tenant_id=tenant_id)
        return target_store.record_portfolio_snapshot(
            portfolio,
            snapshot_date=ist_today(),
            snapshot_type="LIVE_SNAPSHOT",
            notes=notes,
        )
    except Exception as exc:
        logger.warning(f"[HistoryStore] Snapshot capture skipped due to error: {exc}")
        return None


def record_manual_audit_safe(
    source: str,
    current_value_inr: float,
    invested_inr: float,
    owner: str = "Primary",
    annual_rate: Optional[float] = None,
    notes: Optional[str] = None,
    store: Optional[HistoryStore] = None,
    tenant_id: Optional[str] = None,
) -> Optional[str]:
    """Safely append a manual balance checkpoint (Cash/Gratuity/Insurance)."""
    try:
        target_store = store or get_history_store(tenant_id=tenant_id)
        return target_store.record_manual_balance_event(
            source=source,
            current_value_inr=current_value_inr,
            invested_inr=invested_inr,
            event_date=ist_today(),
            owner=owner,
            annual_rate=annual_rate,
            notes=notes,
        )
    except Exception as exc:
        logger.warning(f"[HistoryStore] Manual balance audit failed for {source}: {exc}")
        return None
