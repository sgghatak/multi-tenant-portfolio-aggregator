# Multi-Tenant & Open-Source Architecture Blueprint

This blueprint defines how to separate **open-source code** from **personal/tenant data** and run a **multi-tenant, invite-only** portfolio aggregator on a shared server backed by **PostgreSQL 18** and external per-tenant file storage.

---

## 1. Locked Architectural Decisions

| Decision | Chosen Option | Design Implication |
|---|---|---|
| **Deployment Model** | **Multi-tenant on one shared server** | All requests, caches, DB rows, file paths, and background sync jobs are scoped to `tenant_id` from the verified JWT. |
| **Registration Policy** | **Invite-Only** | No open self-signup. Two invite scopes: **Platform Admin** invites a new *Tenant Admin* (new household workspace); **Tenant Admin** invites *Members* into their own household. |
| **Database Engine** | **PostgreSQL 18** | Use `psycopg[binary]>=3.2` + `alembic>=1.14`. Existing hosts can point `DATABASE_URL` to a dedicated Postgres 18 database; `docker-compose.yml` provides an optional `postgres:18-alpine` Compose profile for fresh clones. |
| **Branching Strategy** | **`multi_tenant` cut from `main`** | All Phases 1–4 happen on `multi_tenant`, keeping `main` and `develop` stable. |
| **GenAI Copilot Keys** | **Bring Your Own Key (BYOK)** | Each tenant stores their own encrypted Gemini and/or Groq API keys in Postgres (`tenant_ai_configs`). `/api/copilot/models` moves behind auth so it reflects the caller's configured keys. |
| **Legacy Data Migration** | **One-time migration into Tenant #1** | A dedicated CLI script (`scripts/migrate_legacy_to_tenant.py`) imports existing `.env` credentials, `auth.db`, `portfolio_history.db`, `data/*.json`, and statements into PostgreSQL + `${DATA_DIR}/tenants/<tenant_id>/`. |
| **Open-Source Release** | **Public GitHub repo** | Zero PII, personal names, account numbers, email addresses, or statements in tracked files or Git history (`git filter-repo` or fresh clean repo). |

---

## 2. Two-Level Hierarchy & Invite-Only Onboarding

Currently, `FamilyMember` (`modules/models.py`) and `USER_REGISTRY` (`modules/auth/registry.py`) assume a single hardcoded household. We separate **Authentication Users** from **Portfolio Owners (Members)** inside a **Tenant**:

```mermaid
flowchart TD
    PA["Platform Admin (BOOTSTRAP_ADMIN_EMAIL)"] -- "creates Tenant Invite" --> INV1["invitations (type: new_tenant)"]
    INV1 -- "Google Sign-In + TOTP Setup" --> TA["Tenant Admin (users.role = tenant_admin)"]
    TA -- "creates Member Invite" --> INV2["invitations (type: join_tenant, allowed_member_ids)"]
    INV2 -- "Google Sign-In + TOTP Setup" --> TM["Household Member (users.role = member)"]
    TA --> PM1["portfolio_members (e.g. Primary)"]
    TA --> PM2["portfolio_members (e.g. Spouse, Child)"]
    TM -. "scoped by allowed_member_ids" .-> PM2
```

### Invite-Only Auth Sequence (`modules/auth/service.py`)
1. **Bootstrap**: On first boot with an empty `tenants` table, `BOOTSTRAP_ADMIN_EMAIL` (from `.env`) is flagged as `is_platform_admin = true` (and seeded into Tenant #1 during migration or first login).
2. **Google Sign-In (`POST /api/auth/google`)**:
   - Verify Google ID token (`aud == GOOGLE_CLIENT_ID`, `email_verified == true`).
   - Look up `email` in `users`:
     - **Exists & active**: Proceed to TOTP 2FA verification/enrollment (`process_google_login`).
     - **Does not exist**: Check `invitations` for an unexpired, unused invite matching `email` (or matching an invite token passed during login):
       - `new_tenant` invite → atomically create `tenants` row, default `portfolio_members` row, `users` row (`role="tenant_admin"`), mark invite accepted, then proceed to TOTP setup.
       - `join_tenant` invite → create `users` row under the inviter's `tenant_id` with `role="member"` and `allowed_member_ids`, mark invite accepted, then proceed to TOTP setup.
       - **No valid invite** → return `403 Access Denied: Invite required`.
3. **JWT Claims**: Include `sub` (email), `user_id`, `tenant_id`, `role` (`tenant_admin` | `member`), `is_platform_admin`, and `allowed_member_ids` (`["*"]` or list of member UUIDs).

---

## 3. PostgreSQL Schema Blueprint (Alembic-Managed)

`HistoryStore` (`modules/history_store.py`) already translates `?` to `%s` for `psycopg`. We extend Postgres to cover **all structured tenant state** and **shared market caches**, leaving raw binary files on disk.

### A. Identity, Invites & AI Keys
- **`tenants`**: `id (UUID PK)`, `name`, `slug (UNIQUE)`, `base_currency (DEFAULT 'INR')`, `status`, `created_at`
- **`users`**: `id (UUID PK)`, `tenant_id (FK -> tenants)`, `email (UNIQUE)`, `display_name`, `role ('tenant_admin'|'member')`, `is_platform_admin (BOOL)`, `allowed_member_ids_json (JSONB)`, `status`, `created_at`
- **`user_auth`** *(migrated from `data/auth.db`)*: `user_id (PK FK -> users)`, `totp_secret_enc`, `is_totp_enabled`, `backup_codes_json`, `failed_attempts`, `lockout_until`, `created_at`, `last_login_at`
- **`invitations`**: `id (UUID PK)`, `email`, `invite_type ('new_tenant'|'join_tenant')`, `tenant_id (NULLABLE FK)`, `proposed_tenant_name`, `role`, `allowed_member_ids_json`, `token_hash (UNIQUE)`, `invited_by_user_id`, `expires_at`, `accepted_at`
- **`tenant_ai_configs`** *(BYOK)*: `tenant_id (PK FK -> tenants)`, `gemini_api_key_enc`, `gemini_model`, `groq_api_key_enc`, `groq_model`, `preferred_provider`, `updated_at`

### B. Portfolio Members, Connectors & Raw Document Index
- **`portfolio_members`** *(replaces `FamilyMember` enum)*: `id (UUID PK)`, `tenant_id (FK)`, `display_name`, `relationship_tag`, `avatar_icon`, `match_aliases_json (JSONB)` *(used by CAMS/PPF parsers to match investor names on PDFs)*, `is_default (BOOL)`, `sort_order`, `created_at`
- **`broker_connections`** *(replaces per-member `.env` vars & `*_token*.json`)*: `id (UUID PK)`, `tenant_id (FK)`, `member_id (FK -> portfolio_members)`, `source` (`DHAN`, `ZERODHA`, `IBKR_PAASA`, `INDMONEY`, `CAMS_IMAP`, etc.), `account_label`, `account_ref_masked`, `credentials_enc` *(encrypted JSON)*, `token_cache_enc`, `token_expires_at`, `is_enabled (BOOL)`, `status`, `last_synced_at`, `last_error`
- **`uploaded_documents`**: `id (UUID PK)`, `tenant_id (FK)`, `member_id (FK)`, `doc_type` (`CAS_PDF`, `CONTRACT_NOTE`, `EPF`, `PPF`, `SAF`, `NPS`, `INDMONEY`, `PAASA`), `original_filename`, `storage_rel_path` *(relative to `${DATA_DIR}/tenants/{tenant_id}/`)*, `sha256`, `statement_date`, `parse_status`, `parse_error`, `uploaded_at`

### C. Manual Assets, Cost Overrides & Normalized Cache
- **`manual_assets`** *(replaces `cash_reserves.json`, `gratuity.json`, `insurance.json`, `nps_baseline.json`, `nps_overrides.json`)*: `id (UUID PK)`, `tenant_id (FK)`, `member_id (FK)`, `source_type` (`CASH`, `GRATUITY`, `INSURANCE`, `NPS`, `EPF_META`, `PPF_META`, `SAF_META`), `label`, `payload_json (JSONB)`, `is_enabled (BOOL)`, `updated_at`
- **`sip_mandates`** *(replaces `active_sip_mandates.json`)*: `id (UUID PK)`, `tenant_id (FK)`, `member_id (FK)`, `scheme_name`, `isin`, `amount_inr`, `frequency`, `day_of_month`, `is_active`, `payload_json (JSONB)`
- **`reit_payout_entries`** *(replaces `reit_payouts.json`)*: `id (UUID PK)`, `tenant_id (FK)`, `member_id (FK)`, `symbol`, `payout_date`, `amount_inr`, `is_included`, `notes`
- **`cost_basis_overrides`** *(replaces hardcoded gift/SGB/transfer cost-basis rules in `dhan.py` & `xirr.py`)*: `id (UUID PK)`, `tenant_id (FK)`, `member_id (FK)`, `symbol`, `isin`, `rule_type` (`SGB_LEDGER`, `GIFT_SEC_49_1`, `MANUAL_AVG_COST`), `donor_label`, `lots_json (JSONB)`, `updated_at`
- **`trade_transactions`** *(replaces `tradebooks/*.tsv`, `dhan_trades_*.json`, `nps_transactions.json`)*: `id (UUID PK)`, `tenant_id (FK)`, `member_id (FK)`, `source`, `symbol`, `isin`, `trade_date`, `side`, `quantity`, `price`, `amount_inr`, `broker_label`, `raw_json (JSONB)`, `dedup_hash`
- **`tenant_holdings_cache`**: `tenant_id (FK)`, `member_id (FK)`, `source`, `holding_id`, `holding_json (JSONB)`, `synced_at`, `PRIMARY KEY (tenant_id, holding_id)`

### D. HistoryStore Tables (`modules/history_store.py` — Tenant-Scoped)
Add `tenant_id (UUID NOT NULL)` to:
- `snapshot_runs` (index on `(tenant_id, snapshot_date)`)
- `daily_category_snapshots` (PK `(tenant_id, snapshot_date, owner, source, category_8)`)
- `manual_balance_audit` (index on `(tenant_id, event_date)`)
- `target_allocation_profiles` (index on `(tenant_id, owner_scope, scope_mode)`)
- `fire_scenarios` (index on `(tenant_id, owner_scope)`)

### E. Global Shared Reference Tables (No `tenant_id`, Non-PII)
- `benchmark_daily_prices` (already global)
- `market_cache_kv` (`cache_key PK`, `payload_json (JSONB)`, `updated_at`) for AMFI NAVs/history, NPS scheme NAVs, MF lookthrough disclosures, REIT disclosures, and BSE/US earnings calendars.

---

## 4. Encryption & Secrets Isolation

1. **Per-Tenant Encrypted Secrets**:
   - Upgrade `modules/auth/storage.py` Fernet derivation to **HKDF-SHA256** (`master_key = AUTH_ENCRYPTION_KEY`, `salt = tenant_id`, `info = b"portfolio-secret"`) so every tenant's broker credentials, TOTP secrets, and BYOK AI keys are encrypted under a tenant-specific derived key.
   - Fail fast at FastAPI startup if `AUTH_JWT_SECRET` or `AUTH_ENCRYPTION_KEY` is missing or weak.
2. **External Binary Storage (`DATA_DIR`)**:
   - Introduce `DATA_DIR` env var (mounted outside the repo, e.g., `/app/tenant_data` in Docker mapped to a host volume outside Git).
   - Helper `get_tenant_dir(tenant_id, subdir)` resolves `${DATA_DIR}/tenants/{tenant_id}/{subdir}` and validates path canonicalization (`resolve().is_relative_to(...)`) to prevent path traversal on uploads/downloads.

---

## 5. Refactoring Map (Backend & Frontend)

### Backend Refactors
| Component | Current Bottleneck | Multi-Tenant Target |
|---|---|---|
| `modules/config.py` | Member-specific env vars and fixed `data/` paths | System-only config: `DATABASE_URL`, `DATA_DIR`, `GOOGLE_CLIENT_ID`, `AUTH_JWT_SECRET`, `AUTH_ENCRYPTION_KEY`, `BOOTSTRAP_ADMIN_EMAIL`, `ALLOWED_ORIGINS`, `ENABLE_API_DOCS`. |
| `modules/models.py` & `modules/aggregator.py` | `FamilyMember` enum, hardcoded default owner, fixed member loop in `sync_all()` | `owner: str`, `member_id: Optional[str]`; `family_summary` built dynamically from `portfolio_members` + holdings. |
| `modules/connectors/*` | Global `data/` paths, hardcoded employer/account/policy IDs, hardcoded owner gift rules | `TenantConnectorFactory(tenant_id)` instantiates connectors per request/sync using DB `broker_connections`, `manual_assets`, `cost_basis_overrides`, and `get_tenant_dir()`. Zero personal defaults; missing config returns unconfigured/empty. |
| `modules/xirr.py` | Per-member global trade caches, hardcoded TSV paths & gift rules | Query `trade_transactions` & `cost_basis_overrides` scoped by `(tenant_id, member_id)` with per-tenant in-memory cache invalidated on upload/sync. |
| `modules/ai/copilot.py` | Global Gemini/Groq clients, hardcoded `data/active_sip_mandates.json` & default greeting/owner | `CopilotFactory.for_tenant(tenant_id)` decrypts tenant's BYOK keys; reads `sip_mandates` from Postgres; stores AI PDF analysis cache under `${DATA_DIR}/tenants/{tenant_id}/cache/ai_doc_analysis`. |
| `api.py` | Global `_cached_portfolio`, singletons, `PUBLIC_PATHS` exposing `/api/copilot/models`, `allow_origins=["*"]` | Per-tenant cache dict + per-tenant `asyncio.Lock`; move `/api/copilot/models` behind JWT auth; restrict CORS via `ALLOWED_ORIGINS`; schedulers (`dhan_auto_renewal_loop`, `paasa_auto_refresh_loop`, `eod_snapshot_loop`) iterate active tenants in Postgres with staggered execution. |

### Frontend Refactors (`frontend/src/`)
1. **TenantContext**: Load `/api/auth/me` + `/api/tenant/context` after login → provides `tenant`, `user`, `members[]`, `aiConfigured`, and `connectedSources[]`.
2. **Dynamic Member Rendering**: Replace hardcoded member arrays and default owner strings in `HoldingsTable.jsx`, `Navbar.jsx`, `TaxHarvestingView.jsx`, `StatementUploadModal.jsx`, and `PlannerFireView.jsx`.
3. **Remove Hardcoded PII & Masking**:
   - `CopilotChat.jsx`: Use `user.name` in greeting; show a friendly BYOK setup CTA if `aiConfigured === false`.
   - `HoldingsTable.jsx` & `ChartsSection.jsx`: Build privacy-mask regex dynamically from `members.map(m => m.display_name)` and remove all fallback account numbers.
4. **New Settings & Admin UI**:
   - **Members & Connections Modal/Page**: Add/edit household members (with statement match aliases), connect brokers (Dhan/Kite/IBKR/IMAP), enter manual assets (Cash, Gratuity, Insurance, NPS), and enter BYOK Gemini/Groq keys.
   - **Invite Management**: Tenant Admin invites household members; Platform Admin panel creates new-tenant invites.
   - **Empty-State Onboarding**: First-time tenants see a guided checklist instead of empty errors.

---

## 6. Legacy Migration Script Spec (`scripts/migrate_legacy_to_tenant.py`)

A one-time, idempotent CLI tool run on DevVM to import an existing single-household setup as **Tenant #1**:
1. **Create Tenant #1 & Members**: Creates the primary tenant and `portfolio_members` rows with `match_aliases_json`.
2. **Import Users & 2FA**: Reads `AUTH_SUPER_ADMIN_EMAIL` + `data/auth.db` (`user_auth`) → inserts `users` (`is_platform_admin=true, role="tenant_admin"`) and re-encrypts TOTP secrets into Postgres `user_auth` using the tenant-derived HKDF key.
3. **Import Broker Credentials & Tokens**: Reads legacy `.env` broker/IMAP credentials + `data/*token*.json` → encrypts and inserts into `broker_connections`.
4. **Import AI Keys**: Reads `GEMINI_API_KEY` / `GROQ_API_KEY` from `.env` → encrypts and inserts into `tenant_ai_configs` for Tenant #1.
5. **Import Manual Assets, Overrides & Trades**: Imports legacy JSON/TSV assets (`cash_reserves.json`, `gratuity.json`, `insurance.json`, `nps_*.json`, `reit_payouts.json`, `active_sip_mandates.json`, `quarterly_results_overrides.json`, SGB/transfer ledgers, and `data/tradebooks/*.tsv`) into `manual_assets`, `reit_payout_entries`, `sip_mandates`, `cost_basis_overrides`, and `trade_transactions`.
6. **Import History**: Copies all rows from `data/portfolio_history.db` (`snapshot_runs`, `daily_category_snapshots`, `manual_balance_audit`, `target_allocation_profiles`, `fire_scenarios`) into Postgres stamped with `tenant_id`, and copies `benchmark_daily_prices` into the global table.
7. **Copy Raw Documents**: Copies statement/contract-note folders into `${DATA_DIR}/tenants/{tenant_id}/...` and indexes them in `uploaded_documents`.
8. **Dry-Run & Verify**: Supports `--dry-run` and prints row/file counts to verify Tenant #1 matches the legacy SQLite/JSON portfolio totals before cutover.

---

## 7. Open-Source Sanitization Checklist (Before Public Push)

- [ ] Scrub `.env.example` / `.env.sample` (remove any real emails, default passwords, or keys).
- [ ] Update `.gitignore` to remove all `!data/**` whitelists; ignore `data/` and external `DATA_DIR`.
- [ ] Delete personal scratch/check scripts and member-named utilities; provide synthetic `fixtures/demo/` data for testing/demos.
- [ ] Remove personal URLs/IPs/domains from `Caddyfile` and deployment scripts or template them via env vars.
- [ ] Stop tracking `frontend/dist` in Git (`Dockerfile` builds it in Stage 1) so compiled JS bundles are never committed with stale config.
- [ ] Run an automated PII/secret regex audit across all tracked files (`git ls-files`).
- [ ] **Scrub Git history** (`git filter-repo` or initialize a clean public repository) so historical commits containing `data/` files, `.env.example` PII, and hardcoded names are never published.

---

## 8. Phased Execution Roadmap

1. **Phase 1 — Branch Setup, Postgres 18 & Core Schema**:
   - Work on `multi_tenant` branch cut from `main`.
   - Connect via `DATABASE_URL` to Postgres 18 (dedicated DB, e.g. `portfolio_aggregator`), and add an optional `postgres:18-alpine` Compose profile for open-source users; add `psycopg[binary]>=3.2` + `alembic>=1.14` to `requirements.txt`.
   - Implement core schema + HKDF crypto helpers, and build `scripts/migrate_legacy_to_tenant.py` (tested on DevVM).
   - **Safety check**: Do not push `multi_tenant`, `develop`, or `main` to `origin` (`github.com`) until Phase 5 sanitization & history scrubbing are complete; sync via `devvm` only during development.
2. **Phase 2 — Invite-Only Auth & Tenant Context**: Replace `USER_REGISTRY` and `auth.db` with Postgres tables, implement invite-only Google+TOTP flow, add `tenant_id` to JWT & `get_current_user`, and scope `HistoryStore` queries by `tenant_id`.
3. **Phase 3 — Decouple Connectors, BYOK AI, Cache & Schedulers**: Implement `DATA_DIR`, `TenantConnectorFactory`, DB-driven `cost_basis_overrides` & `trade_transactions`, per-tenant `_cached_portfolios`, BYOK `CopilotFactory`, and multi-tenant background schedulers.
4. **Phase 4 — Frontend Dynamic Context, Settings & Empty-State Onboarding**: Build `TenantContext`, dynamic member/masking rendering, Connections/Members/BYOK/Invite UI, and clean onboarding for invited tenants.
5. **Phase 5 — Open-Source Scrub, Synthetic Demo Fixtures & Public Repo Release**: Sanitize `.env.example`, `.gitignore`, `scripts/`, `README.md`, add synthetic `fixtures/demo/`, run automated PII checks, and publish a clean Git history.
