# 🚀 GenAI Dynamic Portfolio Aggregator

An autonomous, **multi-tenant, invite-only** portfolio aggregation, analytics, and GenAI copilot platform backed by **PostgreSQL 18** and isolated per-tenant storage (`DATA_DIR`). Designed to dynamically normalize, track, and compute True Compounded XIRR, FIFO capital gains, and historical growth across Indian and global asset classes. Run `python scripts/seed_demo_tenant.py` to spin up an interactive synthetic household (`Demo Family Portfolio` with members `Alex` & `Sam`) in seconds.

* **Demat Equities & ETFs:** Multi-account live holdings via **Dhan** (Official DhanHQ API v2 across multiple configured family client accounts) and **Zerodha Kite** (Kite Connect Personal API).
* **Mutual Funds (CAMS & KFintech eCAS):** Consolidated Account Statements spanning 60+ schemes across family members. Features automated statement requests, date-filtered Gmail IMAP auto-ingestion, chronological statement period merging, composite transaction deduplication, and live AMFI NAV sync.
* **Global & US Investments:** INDmoney US direct stocks (Alpaca Brokerage with live Yahoo Finance forex rates), IFSC UCITS ETFs, and Paasa / Interactive Brokers (IBKR) Flex Query statements.
* **REITs & InvITs:** Distinct classification between Indian REITs (Embassy, Mindspace, Brookfield, Nexus), Indian InvITs (IndiGrid, IRB InvIT, Indus Infra, Bharat Highways, PowerGrid), and Foreign REITs (`DPYA` Developed Markets Property Yield UCITS ETF on IBKR/Paasa, `PGIM Global Select Real Estate`, `Kotak International REIT`). Features corporate action yield-on-cost and True Total Return XIRR.
* **National Pension System (NPS):** Multi-scheme tracking across Tier I and Tier II (HDFC, UTI, Tata Pension Funds) with automated daily NAV fetching from Protean CRA and user-editable units.
* **Fixed Income & Retiral Suite:**
  * **Employee Provident Fund (EPF):** Provident Fund Trust integration with post-2021 Finance Act taxable/non-taxable contribution column isolation.
  * **Public Provident Fund (PPF):** SBI PPF Accounts (20-year history) with 7.1% daily interest forward accrual across family members.
  * **Superannuation Fund (SAF):** Superannuation Trust PDF parser & IRR engine with multi-year gap reconstruction.
  * **Statutory Gratuity Benefit:** Employer Gratuity calculation & statutory cap tracking with in-app editability.
  * **Life Insurance Policies:** LIC, Tata, and Max Life policies with configurable bonus accrual (~6.0% p.a.).
  * **Liquid Bank Cash:** Dynamic liquid savings reserves with in-app balance editing and automated daily forward interest projection.
* **Sovereign Gold Bonds (SGB) & Commodities:** Physical gold/silver ETF tracking and RBI SGB tranche ledgers with semi-annual coupon tracking.
* **Global Markets Continuous Broadcast TV Ticker Tape & 0% GPU Mode:** Real-time financial ticker streaming 25 global benchmark indices across India, US, Europe, Asia/Middle East, MCX Commodities, and Sovereign Yields. Features a toggle between GPU-accelerated continuous scrolling (`1x`, `0.6x`, `0.3x` broadcast speeds, RTL/LTR, play/pause) and **0.0% GPU Static Carousel** mode, plus an embedded real-time FPS & GPU adapter detector.
* **Historical Performance, TWR, PME & Policy Blend (`PerformanceView.jsx`):** Reconstructs daily portfolio Net Worth & Invested Cost Basis in SQLite (`data/portfolio_history.db`), computing True **Time-Weighted Return (TWR)**, **PME What-If SIP Rupee Alpha & XIRR**, **Max Drawdown / Sharpe / Beta**, FY monthly alpha heatmaps, and an auto-normalized custom **Policy Blend (`40% Nifty 50 TRI / 25% Debt 7.5% / 15% S&P 500 INR / 10% REIT-InvIT / 10% Gold INR`)**.
* **Target Allocation, Drift & Tax-Aware Rebalance (`PlannerFireView.jsx`):** Liquidity-aware rebalancing across `LIQUID_TRADEABLE`, `NPS_SWITCH` (zero-tax Tier I internal reweighting), and `LOCKED_ILLIQUID` (EPF/PPF/SAF/Gratuity) pools. Prioritizes ₹0-tax SIP redirects before ranking FIFO lots (`STCL/LTCL` loss offsets → per-PAN `₹1.25L` Sec 112A exempt LTCG → lowest-gain LTCG) with `<365d` STCG deferral guards and `₹45,000` overseas ticket commission thresholds.
* **FIRE Simulator & Firing/Retirement Withdrawal Scheduler (`modules/fire_engine.py`):** 500-run correlated Monte Carlo fan (`P10–P90`), stress tests, Lean/Regular/Fat/Coast FIRE targets, and an interactive **`What If Fired Today?`** zero-income scheduler generating a **24-month calendar runway**, **`Age X → 90` yearly roadmap**, **early-April `1x/FY` per-owner PPF EEE bridge**, **`Feb–Mar` Q4 Sec 112A harvest refills**, bear-market **`Arbitrage/Debt → Gold → Overweight REITs`** draw priority, concrete **"What to Sell & When"** queue, and CSV export.
* **Quarterly Results & Financial Earnings Tracker:** Automated multi-quarter financial tracker spanning direct Indian stocks, REITs, InvITs, and Pre/Post-IPO holdings with YoY/QoQ growth, 8-quarter trend drawers, dual-source ingestion, and an **In-App Pop-Up PDF Viewer** for Investor Presentations and Exchange Outcome filings.
* **Cash Flow & Catalysts with REIT/InvIT Distribution Breakup:** Predictive 30-day liquidity engine, scheduled SIP commitments, and an itemized **4-way distribution breakup table** (Dividend, Interest, Return of Capital, Other) with exact **10% TDS withholding accounting**.
* **Autonomous REIT Board Meeting Auto-Resolver:** Continuous Groq LPU pipeline parsing exchange filings, auto-promoting scheduled board meetings to confirmed distributions upon meeting date arrival.
* **End-User Display Scaling Engine:** Dynamic 3-level text scaling (`Normal 100%`, `Medium 112%`, `Large 120%`) using harmonic root-level `rem` scaling and persistent local browser storage.
* **GenAI Portfolio Copilot:** Natural language assistant grounded in your real-time multi-broker holdings, asset drift, tax harvesting, and risk concentrations.

---

## 🏛️ Strict 8-Category Asset Allocation

The portfolio dashboard normalizes positions across all configured brokers, CAS statements, retirement trusts, and manual ledgers for every household member within a tenant into exactly **8 canonical asset categories** with dynamic side-by-side donut visualization and real-time hover synchronization:

| # | Asset Category | Coverage & Instruments | Theme Color |
|---|---|---|:---:|
| 1 | **India Equity** | Direct Indian stocks (Zerodha / Dhan), Domestic MFs, Domestic Equity ETFs, NPS Scheme E | `Indigo (#6366f1)` |
| 2 | **Debt** | EPF, Superannuation (SAF), PPF, Gratuity, Life Insurance, NPS Schemes C & G | `Blue (#3b82f6)` |
| 3 | **Foreign Equity** | US direct equities (Alpaca / INDmoney), UCITS ETFs (LSE / IBKR), Global MFs & ETFs (MON100, MAFANG) | `Pink (#ec4899)` |
| 4 | **Commodities** | Gold ETFs (GOLDBEES), Silver ETFs (SILVERBEES, SILVERIETF), Sovereign Gold Bonds (SGB) | `Amber (#f59e0b)` |
| 5 | **India REIT** | Indian Commercial Real Estate Investment Trusts (Embassy, Mindspace, Brookfield, Nexus, Bagmane) | `Emerald (#10b981)` |
| 6 | **Cash & Bank Balance** | Liquid Bank Savings reserve + INDmoney USD Wallet Cash | `Teal (#14b8a6)` |
| 7 | **India InvIT** | Indian Infrastructure Investment Trusts (IndiGrid, IRB InvIT, Indus Infra, Bharat Highways, PowerGrid) | `Purple (#8b5cf6)` |
| 8 | **Foreign REIT** | Global Real Estate Funds of Funds (PGIM Global Real Estate, Kotak International REIT) | `Orange (#f97316)` |

---

## 🏗️ Project Architecture

```
multi-tenant-portfolio-aggregator/
├── api.py                   <- FastAPI server, tenant-scoped REST API & background schedulers
├── main.py                  <- CLI aggregation engine & quick terminal summary
├── alembic.ini              <- Alembic database migration configuration
├── alembic/
│   ├── env.py               <- Async/sync SQLAlchemy migration runner (PostgreSQL 18 / SQLite)
│   └── versions/
│       └── 0001_initial_multi_tenant_schema.py <- Initial 21-table schema migration
├── Dockerfile               <- Multi-stage container build (Node.js 20 + Python 3.12)
├── docker-compose.yml       <- Production orchestration (FastAPI App + PostgreSQL 18 + Caddy)
├── Caddyfile                <- Templated Caddy reverse proxy config (${APP_DOMAIN})
├── requirements.txt         <- Python dependencies (FastAPI, SQLAlchemy, psycopg, alembic, pypdf, playwright, etc.)
├── .env.example             <- Multi-tenant template (DATABASE_URL, DATA_DIR, JWT/Fernet keys, Google OAuth)
├── .gitignore               <- Excludes runtime data/*, tenant_data/, .env, and build artifacts; tracks fixtures/demo/**
├── fixtures/
│   └── demo/                <- 100% synthetic demo tradebooks, INDmoney JSON, IBKR XML & manual assets
├── data/                    <- Only .gitkeep tracked; runtime shared/legacy caches stay untracked
├── $DATA_DIR/tenants/<tid>/ <- External per-tenant binary/statement isolation outside Git
│   ├── statements/          <- Encrypted CAMS/KFintech CAS PDFs & statements/nps/
│   ├── contract_notes/      <- Uploaded broker contract notes
│   ├── provident_fund/      <- EPF PDF statements
│   ├── ppf/                 <- SBI PPF passbooks
│   ├── superannuation/      <- Superannuation PDF statements
│   ├── indmoney/            <- holdings_summary.json & Alpaca/IFSC Excel order books
│   ├── paasa/               <- IBKR statement.xml & sync_state.json
│   ├── tradebooks/          <- CSV tradebooks & member *_trades_master.tsv ledgers
│   └── cache/               <- Per-tenant connector caches & ai_doc_analysis/
├── modules/
│   ├── config.py            <- Global environment settings & path traversal-safe get_tenant_dir()
│   ├── crypto.py            <- Fernet encryption/decryption & HKDF per-tenant secret derivation
│   ├── tenant_context.py    <- DB CRUD helpers for members, connections, BYOK AI keys, manual assets & documents
│   ├── tenant_connectors.py <- TenantConnectorFactory & TenantRuntime per-tenant runtime wiring
│   ├── db/
│   │   ├── engine.py        <- SQLAlchemy engine factory (PostgreSQL 18 psycopg + SQLite fallback) & session_scope
│   │   └── models.py        <- 21 declarative ORM models (19 tenant-scoped + 2 global market tables)
│   ├── auth/
│   │   ├── invites.py       <- Invite-only token minting, SHA-256 verification & redemption
│   │   ├── registry.py      <- Bootstrap Platform Admin & tenant-aware user registration
│   │   ├── service.py       <- Google OAuth 2.0 validation, TOTP/backup 2FA & tenant-scoped session JWTs
│   │   ├── storage.py       <- DB-backed UserAuth TOTP secret, backup code & lockout persistence
│   │   ├── dependencies.py  <- FastAPI request auth & RBAC dependencies
│   │   ├── filter.py        <- Portfolio & holdings RBAC filtering by allowed_owners
│   │   └── totp.py          <- RFC 6238 6-digit TOTP authenticator verification
│   ├── models.py            <- Standardized CanonicalHolding & AggregatedPortfolio data models
│   ├── aggregator.py        <- Multi-asset portfolio consolidation & categorization engine
│   ├── categorizer.py       <- Automated asset class & sub-category classification
│   ├── market_indices.py    <- Real-time global market indices aggregator (25 benchmarks across India, US, Europe, Asia, MCX)
│   ├── quarterly_results_engine.py <- Multi-quarter earnings tracker (Screener + BSE + Pre/Post-IPO)
│   ├── calendar_engine.py   <- 45-day liquidity cash flow & corporate catalyst calendar
│   ├── lookthrough_engine.py<- Consolidated look-through economic exposure engine
│   ├── mf_analytics.py      <- Min-weight pairwise mutual fund overlap & fee drag engine
│   ├── benchmark_engine.py  <- Historical TWR, PME What-If SIP, Sharpe/Beta/DD & Policy Blend engine
│   ├── history_store.py     <- Tenant-scoped PostgreSQL/SQLite snapshot store, targets & FIRE scenarios
│   ├── history_reconstructor.py <- Chronological daily portfolio replay across active & exited positions
│   ├── rebalance_engine.py  <- 3-tier liquidity classification, drift analysis & FIFO tax-minimized sell ranker
│   ├── fire_engine.py       <- 3-bucket + retiral Monte Carlo FIRE simulator, 24M monthly/yearly scheduler & sell ladder
│   ├── tax_planner.py       <- Per-PAN FY capital gains, FIFO open lots & Sec 112A tax-harvesting engine
│   ├── xirr.py              <- Consolidated XIRR, FIFO capital gains, statement period sorting & cache invalidation
│   ├── amfi.py              <- Daily AMFI live NAV & 7-day history scraper with IST milestone guard (`02:00`/`14:00`/`22:30`)
│   ├── connectors/          <- Per-tenant isolated broker & retiral ingestion connectors (dhan, kite, cams_kfintech, etc.)
│   └── ai/
│       └── copilot.py       <- Multi-LLM BYOK portfolio copilot factory (`for_tenant()` using Groq / Gemini)
├── scripts/                 <- Operational, seeding & migration utilities
│   ├── seed_demo_tenant.py       <- Idempotent synthetic demo household seeder (`fixtures/demo/`)
│   ├── migrate_legacy_to_tenant.py <- Optional legacy single-tenant SQLite/env/data importer into Tenant #1
│   ├── trigger_cams_statement.py <- Headless Playwright CAMS eCAS requester
│   ├── weekly_portfolio_sync.py  <- Multi-member pipeline, XIRR calculator & HTML email dispatcher
│   └── restart_server.sh / start_server.sh / build_frontend.sh
├── tests/                   <- Automated pytest suites (69 checks across 15 modules)
│   ├── test_multi_tenant_phase2.py, test_multi_tenant_phase3.py, test_multi_tenant_phase5.py
│   ├── test_auth.py, test_cams_amfi_refresh.py, test_indmoney_refresh.py, test_snapshot_automation.py
│   ├── test_history_store.py, test_history_reconstructor_part_a.py, test_history_reconstructor_part_b.py
│   └── test_benchmark_engine.py, test_rebalance_engine.py, test_fire_engine.py, test_history_api_rbac.py, test_paasa.py
└── frontend/                <- Modern React 19 + Vite + Tailwind CSS web dashboard
    ├── src/
    │   ├── App.jsx          <- Core layout, summary cards, Auth & Tenant providers
    │   ├── context/
    │   │   ├── AuthContext.jsx   <- Session JWT, Google OAuth, TOTP & `?invite=` token state
    │   │   └── TenantContext.jsx <- Active tenant metadata, household members, connections & BYOK AI config
    │   └── components/
    │       ├── AuthModal.jsx             <- Invite-gated Google Sign-In, TOTP enrollment/verify & backup codes
    │       ├── TenantSettingsModal.jsx   <- Household Members, Encrypted Broker Vault, BYOK AI Keys & Invite Manager
    │       ├── StatementUploadModal.jsx  <- Continuous CAS/NPS/PPF/EPF/Contract Note uploader
    │       ├── MarketIndicesCard.jsx     <- Global Markets continuous TV ticker & static carousel
    │       ├── OverviewTrajectoryStrip.jsx <- Compact net worth vs cost sparkline strip on Holdings Overview
    │       ├── HoldingsTable.jsx         <- Dynamic table, category filter pills, inline savings editor
    │       ├── PerformanceView.jsx       <- TWR Alpha, PME What-If SIP, Drawdown, FY Heatmap & Policy Blend UI
    │       ├── PlannerFireView.jsx       <- Target Allocation & Tax Rebalance + FIRE Withdrawal Scheduler
    │       ├── QuarterlyResultsView.jsx  <- Multi-quarter earnings tracker & 8Q drawers
    │       ├── CalendarView.jsx          <- 45-day cash flow timeline, month grid & catalyst tracking
    │       ├── LookthroughView.jsx       <- Consolidated single-stock corporate exposure matrix
    │       ├── OverlapView.jsx           <- Pairwise fund overlap heatmap & redundant fee calculator
    │       ├── FundAdvisoryView.jsx      <- Deep AI fund due diligence & ratings
    │       ├── ChartsSection.jsx         <- Enlarged Donut Chart & 8-category breakdown
    │       ├── CopilotChat.jsx           <- Conversational AI chat panel (tenant BYOK powered)
    │       └── Navbar.jsx                <- Navigation bar with connector statuses, Settings button & upload trigger
    └── dist/                <- Compiled production bundle served directly by FastAPI
```

---

## 🏢 Multi-Tenant Design, Invite-Only Security & PostgreSQL 18 Schema

The platform separates **stateless open-source application code** from **stateful personal portfolio data** using strict PostgreSQL tenant scoping (`tenant_id`), Fernet envelope encryption for secrets at rest, and filesystem isolation under `$DATA_DIR/tenants/<tenant_id>/`.

### 1. Core Multi-Tenant Functionalities

* **Invite-Only Registration & Two-Tier Invitations (`modules/auth/invites.py`):**
  * When `INVITE_ONLY=true`, uninvited emails cannot self-register.
  * **Platform Admin Bootstrap:** The first login matching `BOOTSTRAP_ADMIN_EMAIL` (set in `.env`) initializes the bootstrap platform administrator (`is_platform_admin=true`).
  * **Platform Invites (`invite_type="new_tenant"`):** Platform Admins invite new household founders (optionally specifying `proposed_tenant_name`), which provisions an isolated `Tenant` row, sets the invitee as `tenant_admin`, and generates a unique invite URL (`?invite=<token>`).
  * **Household Invites (`invite_type="join_tenant"`):** Tenant Admins invite family members or advisors with role (`tenant_admin` or `member`) and explicit `allowed_member_ids_json` scoping (`["*"]` for full household visibility or specific `PortfolioMember` IDs).
  * Tokens are single-use, time-bounded (`expires_at`), and stored strictly as SHA-256 hashes (`token_hash`).
* **Tenant Runtime Isolation (`modules/tenant_connectors.py`):**
  * Every API request decodes `(user_id, tenant_id, role, allowed_owners)` from the verified session JWT.
  * `TenantConnectorFactory.for_tenant(tenant_id)` builds a tenant-local `TenantRuntime` containing its own `DhanConnector`, `KiteConnector`, `CamsKfintechConnector`, `NPSConnector`, `EPFConnector`, `SuperannuationConnector`, `PPFConnector`, `GratuityConnector`, `InsuranceConnector`, `CashConnector`, `IndmoneyConnector`, `PaasaConnector`, and `PortfolioAggregator` instance.
  * In-memory portfolio caches in `api.py` (`_tenant_entries[tid]`) and tradebook/XIRR caches in `modules/xirr.py` (`_tenant_caches[tid]`) are keyed and locked per `tenant_id`.
* **Encrypted Broker Vault & Dynamic Multi-Member Credentials (`modules/crypto.py`):**
  * Rather than storing per-member keys in `.env`, households manage members and broker credentials in **Settings → Members** and **Settings → Broker Vault** (`TenantSettingsModal.jsx`).
  * Secrets inside `broker_connections` (`credentials_enc`, `token_cache_enc`), `user_auth` (`totp_secret_enc`), and `tenant_ai_configs` (`gemini_api_key_enc`, `groq_api_key_enc`) are encrypted with **Fernet** (`AUTH_ENCRYPTION_KEY`) using tenant-scoped HKDF key derivation (`modules/crypto.py`), and API responses return only masked references (`account_ref_masked`, `has_gemini_key`).
* **Bring-Your-Own-Key (BYOK) GenAI Copilot (`modules/ai/copilot.py`):**
  * `GenAIPortfolioCopilot.for_tenant(tenant_id)` reads the tenant's encrypted Gemini (`gemini_api_key_enc`) and Groq (`groq_api_key_enc`) keys, selected models, and provider preference (`auto` / `gemini` / `groq`) from `tenant_ai_configs`, falling back to server defaults only if unconfigured.
* **Per-Tenant Filesystem Storage & Path-Traversal Guard (`modules/config.py`):**
  * `Settings.get_tenant_dir(tenant_id, subdir)` resolves every upload, statement PDF, IBKR XML, and tradebook strictly inside `$DATA_DIR/tenants/<tenant_id>/`, validating `target.is_relative_to(base)` and rejecting `..`, `/`, or `\` in `tenant_id`.
  * All uploaded PDFs/CSVs/XLSXs are SHA-256 hashed and indexed per tenant in `uploaded_documents`.
* **RBAC Filtering (`modules/auth/filter.py` & `modules/benchmark_engine.py`):**
  * Users restricted via `allowed_member_ids_json` see strictly holdings, tax lots, FIRE plans, Copilot prompts, and historical performance curves matching their allowed `PortfolioMember` names (`filter_portfolio_for_user()` and `resolve_allowed_owners()`).

### 2. PostgreSQL 18 Entity-Relationship Overview

```mermaid
erDiagram
    tenants ||--o{ users : "contains"
    tenants ||--o{ invitations : "targets"
    tenants ||--|| tenant_ai_configs : "configures BYOK AI"
    tenants ||--o{ portfolio_members : "owns members"
    tenants ||--o{ broker_connections : "owns encrypted vault"
    tenants ||--o{ uploaded_documents : "indexes files"
    tenants ||--o{ manual_assets : "stores Cash/Gratuity/Insurance"
    tenants ||--o{ sip_mandates : "tracks SIPs"
    tenants ||--o{ reit_payout_entries : "tracks payouts"
    tenants ||--o{ cost_basis_overrides : "stores Sec 49(1) overrides"
    tenants ||--o{ trade_transactions : "stores normalized trades"
    tenants ||--o{ tenant_holdings_cache : "caches holdings"

    users ||--|| user_auth : "2FA TOTP & lockout"
    portfolio_members ||--o{ broker_connections : "attributed to"
    portfolio_members ||--o{ manual_assets : "attributed to"
    portfolio_members ||--o{ trade_transactions : "attributed to"
    portfolio_members ||--o{ cost_basis_overrides : "attributed to"
```

### 3. Complete PostgreSQL 18 Table Reference (21 Tables in `modules/db/models.py`)

Managed via Alembic migrations (`alembic/versions/0001_initial_multi_tenant_schema.py`), all `19` tenant/user operational tables are strictly isolated by `tenant_id` (or `user_id`), while `2` shared market reference tables (`benchmark_daily_prices`, `market_cache_kv`) serve cached market indices/benchmarks across all tenants.

#### A. Identity, Invite-Only Onboarding & BYOK AI (5 Tables)

| Table Name | Primary Key | Foreign Keys / Unique Constraints | Key Columns & Purpose |
|---|---|---|---|
| `tenants` | `id` (`String(36)` UUID) | `UNIQUE(slug)` | Top-level household/organization boundary: `name`, `slug`, `base_currency` (`INR`), `status` (`active`), `created_at`. |
| `users` | `id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE)`, `UNIQUE(email)`, `IDX(tenant_id)` | Authenticated user accounts: `tenant_id`, `email`, `display_name`, `role` (`tenant_admin` \| `member`), `is_platform_admin`, `allowed_member_ids_json` (`["*"]` or member ID list), `status`, `created_at`. |
| `user_auth` | `user_id` (`String(36)` UUID) | `FK(user_id -> users.id CASCADE)` | Per-user 2FA & brute-force state: encrypted `totp_secret_enc`, `is_totp_enabled`, hashed `backup_codes_json`, `failed_attempts`, `lockout_until`, `created_at`, `last_login_at`. |
| `invitations` | `id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE, nullable)`, `FK(invited_by_user_id -> users.id SET NULL)`, `UNIQUE(token_hash)`, `IDX(email, tenant_id)` | Invite-only onboarding records: `email`, `invite_type` (`new_tenant` \| `join_tenant`), `proposed_tenant_name`, `role`, `allowed_member_ids_json`, `token_hash`, `expires_at`, `accepted_at`, `created_at`. |
| `tenant_ai_configs` | `tenant_id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE)` | Per-tenant BYOK LLM settings: Fernet-encrypted `gemini_api_key_enc` & `groq_api_key_enc`, `gemini_model`, `groq_model`, `preferred_provider` (`auto` \| `gemini` \| `groq`), `updated_at`. |

#### B. Portfolio Members, Encrypted Broker Vault & Document Index (3 Tables)

| Table Name | Primary Key | Foreign Keys / Unique Constraints | Key Columns & Purpose |
|---|---|---|---|
| `portfolio_members` | `id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE)`, `UNIQUE(tenant_id, display_name)` | Household investor profiles for holdings & statements: `display_name`, `relationship_tag`, `avatar_icon`, `match_aliases_json` (CAMS/PPF investor detection tokens), `is_default`, `sort_order`, `created_at`. |
| `broker_connections` | `id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE)`, `FK(member_id -> portfolio_members.id CASCADE)`, `IDX(tenant_id, source)` | Per-member broker/IMAP secrets & session tokens: `source` (`DHAN`, `ZERODHA`, `CAMS_IMAP`, `PAASA`, etc.), `account_label`, `account_ref_masked`, Fernet-encrypted `credentials_enc` & `token_cache_enc`, `token_expires_at`, `is_enabled`, `status`, `last_synced_at`, `last_error`, `updated_at`. |
| `uploaded_documents` | `id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE)`, `FK(member_id -> portfolio_members.id SET NULL)`, `UNIQUE(tenant_id, storage_rel_path)` | Audit index of statement PDFs/CSVs/XLSXs saved inside `$DATA_DIR/tenants/<tenant_id>/`: `doc_type`, `original_filename`, `storage_rel_path`, `sha256`, `statement_date`, `parse_status`, `parse_error`, `uploaded_at`. |

#### C. Manual Assets, Cost Overrides, Trades & Holdings Cache (6 Tables)

| Table Name | Primary Key | Foreign Keys / Unique Constraints | Key Columns & Purpose |
|---|---|---|---|
| `manual_assets` | `id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE)`, `FK(member_id -> portfolio_members.id CASCADE)`, `UNIQUE(tenant_id, member_id, source_type, label)` | In-app editable asset baselines: `source_type` (`CASH`, `GRATUITY`, `INSURANCE`, `PPF_META`, etc.), `label`, `payload_json` (baseline amount, invested amount, rate, baseline date), `is_enabled`, `updated_at`. |
| `sip_mandates` | `id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE)`, `FK(member_id -> portfolio_members.id SET NULL)`, `IDX(tenant_id)` | Active recurring investment schedules powering Calendar & Planner views: `scheme_name`, `isin`, `amount_inr`, `frequency`, `day_of_month`, `is_active`, `payload_json`, `updated_at`. |
| `reit_payout_entries` | `id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE)`, `FK(member_id -> portfolio_members.id SET NULL)`, `UNIQUE(tenant_id, member_id, symbol, payout_date, amount_inr)` | Custom/historical REIT & InvIT distribution rows: `symbol`, `payout_date`, `amount_inr`, `is_included`, `notes`, `updated_at`. |
| `cost_basis_overrides` | `id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE)`, `FK(member_id -> portfolio_members.id CASCADE)`, `UNIQUE(tenant_id, member_id, symbol, rule_type)` | Historical transfer / gift tax-cost rules (e.g. Sec 49(1) inherited cost lots): `symbol`, `isin`, `rule_type`, `donor_label`, `lots_json`, `updated_at`. |
| `trade_transactions` | `id` (`String(36)` UUID) | `FK(tenant_id -> tenants.id CASCADE)`, `FK(member_id -> portfolio_members.id CASCADE)`, `UNIQUE(tenant_id, dedup_hash)` | Normalized buy/sell trade executions across brokers: `source`, `symbol`, `isin`, `trade_date`, `side`, `quantity`, `price`, `amount_inr`, `broker_label`, `raw_json`, `dedup_hash`. |
| `tenant_holdings_cache` | `(tenant_id, holding_id)` Composite PK | `FK(tenant_id -> tenants.id CASCADE)`, `FK(member_id -> portfolio_members.id SET NULL)` | Serialized `CanonicalHolding` DB backup cache per tenant: `source`, `holding_json`, `synced_at`. |

#### D. Tenant-Scoped Historical Time Series, Rebalance Targets & FIRE Scenarios (5 Tables)

| Table Name | Primary Key | Indexes | Key Columns & Purpose |
|---|---|---|---|
| `snapshot_runs` | `run_id` (`String(64)`) | `IDX(tenant_id, snapshot_date)` | Audit log of EOD/forced/reconstructed snapshots: `tenant_id`, `snapshot_date`, `run_type`, `status`, `holdings_count`, `total_value_inr`, `total_invested_inr`, `portfolio_xirr_pct`, `notes`, `created_at`. |
| `daily_category_snapshots` | `(tenant_id, snapshot_date, owner, source, category_8)` Composite PK | `IDX(tenant_id, snapshot_date)`, `IDX(tenant_id, owner, category_8, snapshot_date)` | Daily valuation, cost, net cashflow & 1D P&L matrix powering TWR/PME curves: `invested_inr`, `current_value_inr`, `net_cashflow_inr`, `day_pnl_inr`, `holdings_count`, `snapshot_type` (`LIVE_SNAPSHOT` supersedes `RECONSTRUCTED`), `updated_at`. |
| `manual_balance_audit` | `event_id` (`String(64)`) | `IDX(tenant_id, event_date)` | Immutable checkpoint trail whenever Cash, Gratuity, or Insurance baselines are edited: `tenant_id`, `event_date`, `source`, `owner`, `current_value_inr`, `invested_inr`, `annual_rate`, `notes`, `created_at`. |
| `target_allocation_profiles` | `(tenant_id, profile_id)` Composite PK | `IDX(tenant_id, owner_scope, scope_mode)` | Saved 8-category asset allocation targets & drift tolerances per tenant/owner scope: `owner_scope`, `scope_mode`, `targets_json`, `tolerance_band_pct`, `constraints_json`, `updated_at`. |
| `fire_scenarios` | `(tenant_id, scenario_id)` Composite PK | `IDX(tenant_id, owner_scope)` | Saved Monte Carlo FIRE & layoff/retirement scenarios with lump-sum milestones: `owner_scope`, `name`, `config_json`, `milestones_json`, `updated_at`. |

#### E. Global Shared Market Reference Tables (2 Tables)

| Table Name | Primary Key | Indexes | Key Columns & Purpose |
|---|---|---|---|
| `benchmark_daily_prices` | `(benchmark_id, price_date)` Composite PK | `IDX(price_date)` | Shared daily benchmark & FX series (`NIFTY50`, `SP500_INR`, `GOLD`, `USDINR`, etc.): `close_native`, `adj_close_native`, `currency`, `fx_to_inr`, `close_inr`, `adj_close_inr`, `updated_at`. |
| `market_cache_kv` | `cache_key` (`String(160)`) | — | Shared key-value cache for market metadata (AMFI master/history, global indices, ETF disclosures) with `payload_json` and `updated_at`. |

---

## ⚙️ Detailed Ingestion Engines & Connector Workings

The platform ingests heterogeneous financial data across live broker APIs, regulatory eCAS statements, foreign broker queries, government provident fund trusts, and physical asset ledgers into a singular canonical representation:

```mermaid
flowchart TD
    subgraph Sources ["1️⃣ Multi-Broker & Statement Ingestion"]
        Dhan["DhanHQ API v2 (Multi-Account Family Connector)"]
        Kite["Zerodha Kite Connect Personal API"]
        CAMS["CAMS & KFintech Consolidated eCAS PDFs (60+ Schemes)"]
        IND["INDmoney US Equities (Alpaca Brokerage) & UCITS Reports"]
        Paasa["Interactive Brokers (IBKR) Flex Query XML"]
        NPS["Protean CRA National Pension System (Tier I & II)"]
        Fixed["Retiral Suite: EPF (24 Yrs), PPF (20 Yrs), SAF, Gratuity, Bank Cash"]
        SGB["RBI Sovereign Gold Bonds & Physical Commodity Ledgers"]
    end

    subgraph Normalization ["2️⃣ Normalization & Processing Pipeline"]
        Parsers["Format Parsers: JSON / PDF / XML / TSV / Excel"]
        Dedup["Composite Key Transaction Deduplication"]
        AMFI_Sync["Live AMFI NAV & 7-Day History Scraper (02:00 / 14:00 / 22:30 IST)"]
        Forex["Live Yahoo Finance USD/INR Forex Conversion"]
        Schema["CanonicalHolding Data Model"]
    end

    subgraph Analytical ["3️⃣ Analytical & Mathematical Engines"]
        XIRR_Eng["Newton-Raphson True Compounded XIRR Engine"]
        FIFO_Eng["FIFO Capital Gains & Tax-Loss Harvesting Analyzer"]
        Perf_Eng["History Reconstructor, TWR, PME SIP & 40/25/15/10/10 Policy Blend"]
        Plan_Eng["Liquidity Rebalance + Monte Carlo FIRE & Layoff Withdrawal Scheduler"]
        DayChange["1-Day Price & NAV Movement Aggregate Engine"]
        REIT_Eng["Quarterly Distribution & Yield-on-Cost Model"]
        Allocation["Strict 8-Category Asset Allocation Normalizer"]
    end

    subgraph Presentation ["4️⃣ Presentation & Intelligence Layer"]
        Dashboard["FastAPI REST API + Vite React Dashboard"]
        Copilot["GenAI Portfolio Copilot (Google Gemini 3.5 Flash + Groq 120B)"]
        Digest["Executive Weekly HTML Dispatch & Daily Morning Digest"]
    end

    Sources --> Normalization
    Normalization --> Analytical
    Analytical --> Presentation
```

### 1. 🇮🇳 Demat Equities & ETFs: DhanHQ API v2 (`modules/connectors/dhan.py`)
* **Multi-Account Orchestration:** Concurrently connects to multiple per-member Dhan accounts configured in the tenant Vault using OAuth/TOTP credentials encrypted at rest (`Fernet`) in PostgreSQL.
* **Automatic Daily Token Caching:** Access tokens are verified and cached per calendar day, avoiding redundant login prompts and broker API rate-limiting.
* **Live Holdings Fetching:** Calls `/v2/holdings` to extract trading symbol, ISIN, exchange (NSE/BSE), total quantity, available quantity, DP quantity, average purchase price, last traded price (LTP), and previous close.
* **Dual NSE/BSE Quote Enrichment (`.NS` / `.BO`):** Certain securities trade exclusively or primarily on BSE (e.g., National Stock Exchange of India stock `NSE.BO`, Bagmane REIT `BAGMANE.BO`, `RIIT.BO`, `INDUSINVIT.BO`, `CITIUSINVT.BO`). The connector performs parallel dual-suffix lookups on Yahoo Finance (`<symbol>.NS` and `<symbol>.BO`), ensuring reliable 1-day percentage movement and previous close data across all exchange listings.
* **Tradebook Synchronization:** Queries `/v2/trades` to reconstruct historical buy/sell executions for accurate capital gains tax computation and holding period attribution.

### 2. 🪁 Zerodha Kite Connect Personal API (`modules/connectors/kite.py`)
* **Personal API Integration:** Interfaces with Kite Connect v3 via API key and user access token (`data/kite_token.json`).
* **Positions & Holdings:** Calls `kite.holdings()` to retrieve equity shares, equity ETFs, and gold/silver ETFs.
* **Real-Time Price & Movement:** Extracts `last_price`, `close_price`, and per-holding `pnl`, calculating daily price changes and percentage returns on every sync.

### 3. 📑 Consolidated Mutual Funds: CAMS & KFintech eCAS (`modules/connectors/cams_kfintech.py`)
* **Encrypted PDF Ingestion:** Directly ingests password-protected Consolidated Account Statements stored in each tenant's external `statements/` folder using investor passwords configured per connection.
* **Text Extraction & Folio Parsing:** Employs `pypdfium2` and `pdfminer.six` with regular expressions to parse folios, scheme names, ISINs, transaction dates, descriptions, purchase amounts, units allotted, and transaction types.
* **Investor Attribution:** Matches investor folio names dynamically against each household's `PortfolioMember` aliases (`match_aliases`), falling back to the tenant's default member (`Primary` / `Alex`).
* **Multi-Statement Chronological Date Merging (`_parse_stmt_period_date`):** Automatically extracts and converts statement period date ranges into true Python `datetime.date` objects. This guarantees that multi-statement imports correctly order statements chronologically regardless of download timestamps or file naming quirks, ensuring that the latest closing unit balance is strictly preserved while extracting all historical cash flow transactions across statements.
* **Composite Key Deduplication:** In `modules/xirr.py`, overlapping cash flow transactions from multiple quarterly statements are deduplicated using composite cryptographic signatures:
  $$\text{Key} = \text{hash}(\text{Folio} + \text{Scheme} + \text{Date} + \text{Amount} + \text{Units} + \text{Type})$$
  This guarantees that overlapping statements never inflate invested capital or distort the True Compounded XIRR.
* **Self-Healing Filesystem Cache Invalidation (`modules/xirr.py`):** Before loading cached XIRR calculations from disk (`data/cache/xirr_cache.json`), the engine compares the cache's modification time against the newest modification timestamp of all PDF statements in `data/statements/`. If a new statement has arrived or a file has been modified, the cache is automatically invalidated and recalculated without requiring manual intervention.
* **AMFI NAV Enrichment:** Links each holding to live NAVs and 1-day movements via official AMFI master feeds (`modules/amfi.py`).

### 4. 🇺🇸 US Stocks & UCITS ETFs: INDmoney & Alpaca (`modules/connectors/indmoney.py`)
* **Direct US Equities (Alpaca Securities LLC):** Ingests US direct equity tradebooks (e.g., Apple, Microsoft, Nvidia, Amazon, Alphabet, Meta, Berkshire Hathaway) held in custody with Alpaca Securities.
* **Multi-Format Ingestion:** Supports automated upload of Alpaca Order Reports (`.xls`), UCITS Trades Reports (`.xlsx`), or raw JSON trade summaries.
* **Live USD/INR Forex Conversion:** Interrogates Yahoo Finance (`USDINR=X`) for the live exchange rate (with local ledger fallback), converting native USD quantities and share prices into canonical INR valuations.
* **Dual-Currency Tracking:** Stores both native USD values (`current_value_usd`, `invested_value_usd`, `unrealized_pnl_usd`) and canonical INR values (`current_value_inr`, `invested_value`), enabling native USD portfolio inspection.

### 5. 🌐 Global Brokerage: Interactive Brokers / Paasa (`modules/connectors/paasa.py`)
* **IBKR Flex Web Service Ingestion:** Ingests XML Flex Queries generated by Interactive Brokers (`data/paasa/statement.xml`) via automated HTTP requests to the IBKR Flex Web Service (`/FlexStatementService.SendRequest` and `/FlexStatementService.GetStatement`).
* **Multi-Currency Base Report:** Parses `OpenPositions` across STK, ETF, and UCITS securities in EUR (e.g. `LGQM`, `XMKA`), USD (`CNYA`, `DPYA`, `EIMI`), and GBP (e.g. `IART`, `LGAG`, `XMLA`, `XUSE`).
* **Mark Prices & FX Normalization:** Reads `markPrice`, `costBasisPrice`, `fifoPnlUnrealized`, and native trade proceeds, scaling by `fxRateToBase` and live forex rates to canonical INR.
* **Brokerage USD Liquid Wallet Cash:** Extracts ending cash balances from `<CashReportCurrency currency="USD" endingCash="..." />` and surfaces it as a canonical liquid debt holding (`PAASA:USD_WALLET:CASH`), converted to INR at live forex.
* **Automated Daily 05:32 AM IST Flex Statement Scheduler:** Features a background polling loop in `api.py` scheduled specifically for 05:32 AM IST daily. This timing coincides with the overnight closure of IBKR's batch report servers following US and European market settlement. Employs a 3-tier backoff retry (`Attempt 1/3, 2/3, 3/3` at 15-minute intervals) to navigate transient queue delays (`ErrorCode 1001/1018`), automatically updating the XML statement, invalidating connector state, and re-warming the global portfolio cache.
* **Instant Cache Bypassing on Manual Sync:** Invoking `/api/paasa/sync` triggers `sync_flex_statement(force=True)`, reloads connector details (`force_reload=True`), and busts the global aggregator cache (`get_or_sync_portfolio(force=True)`).
* **Stateless Tenant Persistence:** Tenant statement files (`statement.xml`, eCAS PDFs, tradebooks) live under `$DATA_DIR/tenants/<tenant_id>/` completely outside the Git repository.

### 6. 🏛️ National Pension System: Protean CRA (`modules/connectors/nps.py`)
* **Tier I & Tier II Schemes:** Normalizes multi-scheme pension portfolios across HDFC Pension Management, UTI Retirement Solutions, and Tata Pension Fund.
* **Scheme Type Categorization:**
  * **Scheme E (Equity):** Direct equity exposure $\rightarrow$ Canonical **India Equity**.
  * **Scheme C (Corporate Debt):** Corporate bonds $\rightarrow$ Canonical **Debt**.
  * **Scheme G (Government Securities):** Sovereign debt $\rightarrow$ Canonical **Debt**.
* **Lifetime Annual Statements Ingestion:** Ingests 38+ annual and period eCAS PDF statements from `data/statements/nps/` covering FY 2013–14 through FY 2026–27.
* **True Compounded XIRR Calculation:**
  * Computes genuine compounded XIRR for every individual scheme and across the combined NPS portfolio.
  * **Subscriber Rebalancing Switches:** Correctly handles subscriber-initiated asset allocation switches (e.g., between Scheme E, Scheme C, and Scheme G) by treating redemption proceeds as cash outflows from the source scheme and reinvestment inflows into the destination scheme.
  * **Internal Non-Cash Conversion Filtering:** Excludes 1:1 internal conversions (such as regulatory dormancy unfreezing and AMC transfers) that previously distorted scheme-level XIRR calculations across Tier I and Tier II accounts.
* **Dynamic Monthly Statement Ingestion & Auto-Routing:**
  * Dynamic PDF text parsing extracts statement period dates (`Statement for the Period ... to ...`) automatically.
  * Full transaction deduplication against historical transactions in `data/nps_transactions.json` and units baseline in `data/nps_baseline.json`.
  * Uploading newly downloaded monthly/annual NPS PDFs via the UI (`/api/upload-statement`) automatically detects the statement type, routes it to `data/statements/nps/`, extracts fresh contributions, and updates running units in real time without requiring server restarts.
* **In-App Transaction Drawer:** Complete audit trail of 2,100+ transactions accessible via the UI, displaying historical NAVs, contribution types, switch transactions, and ledger balances.

### 7. 🏦 Fixed Income & Retiral Suite
* **Employee Provident Fund (EPF — `modules/connectors/epf.py`):**
  * Parses 24 years of TCS Employees' Provident Fund Trust annual PDFs (FY 2003–04 through FY 2026–27) plus monthly contribution receipts.
  * Separates Employee Contribution, Employer Contribution, and Pension Fund (EPS) components.
  * Adheres to the post-April 2021 Indian Finance Act tax reforms by isolating **Non-Taxable EPF** (annual employee contribution $\le$ ₹2.5 Lakh) and **Taxable EPF** interest accounts.
* **Public Provident Fund (PPF — `modules/connectors/ppf.py`):**
  * Parses 20 years of historical passbook statements from State Bank of India (SBI).
  * Implements daily interest forward accrual compounding at the government-notified rate of **7.10% p.a.**, crediting annually on March 31.
* **TCS Superannuation Fund (SAF — `modules/connectors/superannuation.py`):**
  * Ingests annual Superannuation Trust statements with gap reconstruction algorithms to interpolate unissued statement years and compound annual interest credits.
* **Statutory Gratuity Benefit (`modules/connectors/gratuity.py`):**
  * Calculates statutory gratuity based on continuous service (>24 years):
    $$\text{Gratuity} = \frac{15 \times \text{Last Drawn Basic Salary} \times \text{Years of Service}}{26}$$
  * Applies the statutory cap of ₹20,00,000 with in-app editability for policy updates.
* **Life Insurance Policies (`modules/connectors/insurance.py`):**
  * Tracks endowment, money-back, and whole-life policies across LIC, Tata AIA, and Max Life.
  * Reconciles cumulative premiums paid, vested reversionary bonuses, and guaranteed additions compounding at ~6.0% p.a.
* **Liquid Bank Cash Reserves (`modules/connectors/cash.py`):**
  * Ingests dynamic liquid savings reserves stored in `data/cash_reserves.json`.
  * Features in-app inline balance editing (<kbd>✏️</kbd>) on the dashboard with daily forward interest projection at 3.0% p.a.

### 8. 🪙 Sovereign Gold Bonds & Physical Commodities
* **RBI Sovereign Gold Bonds (SGB):** Ingests `data/sgb_transactions_master.tsv` containing RBI SGB tranches, purchase prices, nominal units (grams of 999 gold), and semi-annual coupon dates (2.50% p.a. on nominal issue value).
* **Live Commodity ETFs:** Live gold and silver ETFs (Nippon India ETF Gold BeES, Silver BeES, ICICI Prudential Silver ETF) priced in real time via Dhan and Kite feeds.

---

## 📐 Canonical Normalization & Unified Schema Pipeline

Every position across all 8 broker connectors is transformed into an RFC-compliant `CanonicalHolding` schema defined in `modules/models.py`:

```mermaid
classDiagram
    class CanonicalHolding {
        +String holding_id
        +BrokerSource source
        +String source_account
        +String owner
        +AssetClass asset_class
        +String symbol
        +String isin
        +String name
        +Float quantity
        +Float average_price
        +String currency
        +Float current_price
        +Float previous_close
        +Float day_change
        +Float day_change_percentage
        +Float invested_value
        +Float current_value
        +Float unrealized_pnl
        +Float pnl_percentage
        +Float forex_rate
        +Float current_value_inr
        +String sub_category
        +Float xirr_percentage
        +String nav_date
        +Float total_payout_inr
    }

    class AggregatedPortfolio {
        +String timestamp
        +Float total_invested_inr
        +Float total_current_value_inr
        +Float total_unrealized_pnl_inr
        +Float total_pnl_percentage
        +Float portfolio_xirr_percentage
        +List active_sources
        +List source_statuses
        +List holdings
        +Dict family_summary
    }

    AggregatedPortfolio "1" *-- "many" CanonicalHolding : aggregates
```

### Schema Attribute Reference:
| Field | Type | Description |
|:---|:---|:---|
| `holding_id` | `str` | Unique composite identifier: `{source}:{symbol}:{isin}`. |
| `source` | `BrokerSource` | Origin connector: `DHAN`, `ZERODHA`, `CAMS`, `KFINTECH`, `INDMONEY`, `PAASA`, `NPS`, `EPF`, `PPF`, `SUPERANNUATION`, `GRATUITY`, `INSURANCE`, `CASH`. |
| `source_account` | `str` | Account identifier: e.g. broker client ID, account mask, or `Primary`. |
| `owner` | `str` | Family member attribution configured per tenant (e.g. `Alex`, `Sam`). |
| `asset_class` | `AssetClass` | Primary category: `EQUITY`, `ETF`, `DOMESTIC_MF`, `INTERNATIONAL_MF`, `REIT_INVIT`, `COMMODITIES`, `DEBT`, `NPS`, `OTHER`. |
| `symbol` | `str` | NSE/BSE ticker, ISIN, or scheme identifier. |
| `quantity` | `float` | Number of shares, mutual fund units, or SGB grams. |
| `average_price` | `float` | Weighted cost basis per unit in native currency. |
| `current_price` | `float` | Live price, market quote, or AMFI closing NAV in native currency. |
| `previous_close` | `float` | Official prior trading day close price or AMFI previous NAV. |
| `day_change` | `float` | Rupee / USD price change per unit: `current_price - previous_close`. |
| `day_change_percentage` | `float` | 1-Day movement percentage: `(day_change / previous_close) * 100`. |
| `current_value_inr` | `float` | Normalized total market value in Indian Rupees (INR). |
| `xirr_percentage` | `float` | Annualized True Compounded XIRR computed from historical cash flows. |
| `total_payout_inr` | `float` | Cumulative historical cash distributions received (dividends / REIT payouts). |

---

## 🧮 Financial Mathematics & Analytical Engines

### 1. True Compounded XIRR (Newton-Raphson Method — `modules/xirr.py`)
Standard CAGR (Compound Annual Growth Rate) or simple absolute return is invalid for multi-broker portfolios where cash inflows and withdrawals occur irregularly across 20+ years. The platform solves the exact **Internal Rate of Return for Non-Periodic Cash Flows** via the continuous Newton-Raphson numerical algorithm:

$$f(\text{XIRR}) = \sum_{i=1}^{n} \frac{C_i}{(1 + \text{XIRR})^{\frac{d_i - d_0}{365}}} + \frac{V_{\text{current}}}{(1 + \text{XIRR})^{\frac{d_{\text{today}} - d_0}{365}}} = 0$$

Where:
* $C_i$: Cash flow on date $d_i$ (negative for purchases/investments, positive for sales/dividends).
* $d_0$: Inception date of the first cash flow.
* $V_{\text{current}}$: Current live portfolio valuation treated as a terminal positive cash flow on $d_{\text{today}}$.

The engine iteratively computes the first derivative $f'(\text{XIRR})$:

$$f'(\text{XIRR}) = -\sum_{i=1}^{n} \left(\frac{d_i - d_0}{365}\right) \frac{C_i}{(1 + \text{XIRR})^{\frac{d_i - d_0}{365} + 1}} - \left(\frac{d_{\text{today}} - d_0}{365}\right) \frac{V_{\text{current}}}{(1 + \text{XIRR})^{\frac{d_{\text{today}} - d_0}{365} + 1}}$$

And applies the quadratic convergence step:

$$\text{XIRR}_{k+1} = \text{XIRR}_k - \frac{f(\text{XIRR}_k)}{f'(\text{XIRR}_k)}$$

The algorithm converges in **< 10 iterations** to a precision tolerance of $10^{-6}$.

### 2. FIFO Capital Gains & Tax-Loss Harvesting (`modules/xirr.py`)
* **First-In First-Out (FIFO) Lot Matching:** Historical sell orders are matched chronologically against the earliest unliquidated purchase lots.
* **Indian Income Tax Compliance (Budget 2024 Alignment):**
  * **Short-Term Capital Gains (STCG):** Holding period $< 12$ months $\rightarrow$ taxed at **20.0%**.
  * **Long-Term Capital Gains (LTCG):** Holding period $\ge 12$ months $\rightarrow$ taxed at **12.5%** on gains exceeding the statutory ₹1.25 Lakh exemption limit.
* **Tax-Loss Harvesting Opportunities:** Automatically detects loss-making positions with negative unrealized P&L, enabling strategic offsetting against realized capital gains before financial year close.

### 3. Aggregate 1-Day Price & NAV Movement Mathematics
The platform computes aggregate 1-Day rupee and percentage changes across any filtered view (family member, asset category, or global route):

$$\text{Holding 1D Change INR} = \Delta P_{\text{native}} \times \text{Quantity} \times (\text{Forex Rate if USD else } 1.0)$$

$$\text{Total 1D Change INR} = \sum_{h \in \text{Filtered View}} \text{Holding 1D Change INR}_h$$

$$\text{Previous Day Valuation} = \text{Current Valuation} - \text{Total 1D Change INR}$$

$$\text{Aggregate 1D Change \%} = \frac{\text{Total 1D Change INR}}{\text{Previous Day Valuation}} \times 100$$

Assets without daily price volatility (such as EPF, PPF, Gratuity, or Bank Cash) have $\Delta P = 0$. Their valuation remains constant from yesterday to today, correctly stabilizing the net worth percentage volatility just like standard institutional wealth management platforms.

### 4. REIT & InvIT Cash Flow & Yield-on-Cost Engine (`modules/reit_payouts.py`)
Indian Real Estate Investment Trusts (Embassy, Mindspace, Brookfield, Nexus) and Infrastructure Investment Trusts (IndiGrid, IRB InvIT, PowerGrid) distribute quarterly cash flows categorized into four distinct tax components:
1. **Dividend:** Tax-exempt or taxable at investor slab rate depending on SPV tax regime.
2. **Interest:** Taxable at investor slab rate.
3. **Return of Capital / Capital Reduction:** Tax-free return of capital until total distributions equal acquisition cost; subsequently taxed as capital gains.
4. **Other Income:** Taxed at investor slab rate.

The engine computes both **Yield-on-Cost (YoC)** and **True Total Return XIRR**:

$$\text{Yield on Cost (YoC)} = \frac{\text{Annual Distribution per Unit}}{\text{Average Purchase Price}} \times 100$$

### 5. Historical TWR, PME What-If SIP & Policy Benchmark Attribution (`modules/benchmark_engine.py`, `modules/history_reconstructor.py`)
* **Cashflow-Immune Time-Weighted Return (TWR):** Sub-period chaining across daily snapshot boundaries strips out deposits and withdrawals (`net_cashflow_inr`) so strategy return is isolated cleanly from capital additions.
* **Public Market Equivalent (PME What-If SIP):** Replays your exact historical rupee cashflows into candidate benchmarks (`Nifty 50`, `Nifty 50 TRI`, `Nifty Next 50`, `S&P 500 INR`, `Gold INR`, `Debt 7.5%`, `REIT / InvIT`, or custom **Policy Blend** defaulting to **`40% Nifty 50 TRI / 25% Debt 7.5% / 15% S&P 500 INR / 10% REIT-InvIT / 10% Gold INR`**) to compute Rupee Alpha and XIRR differential.
* **Risk Attribution:** Computes peak-to-trough Max Drawdown, annualized return volatility, Sharpe Ratio (vs `6.5%` risk-free hurdle), Beta vs selected benchmark, and FY monthly returns heatmaps.

### 6. Tax-Aware Rebalance & FIRE / Layoff Withdrawal Engine (`modules/rebalance_engine.py`, `modules/fire_engine.py`)
* **3-Tier Liquidity Classification:** Segregates `LIQUID_TRADEABLE`, `NPS_SWITCH` (zero-tax Tier I internal reweighting), and `LOCKED_ILLIQUID` (EPF/PPF/SAF/Gratuity) before proposing sells or redirects.
* **Zero-Tax First Rebalance Queue:** Routes active SIP redirects (`₹1.25L/mo`) and NPS switches prior to ranking FIFO capital-gain lots (`STCL → LTCL → per-PAN ₹1.25L Sec 112A Free LTCG → Lowest-Gain LTCG`, deferring `<365d` STCG and guarding overseas tickets `< ₹45,000`).
* **FIRE & Firing-Age Monthly/Yearly Withdrawal Scheduler:** Simulates `500` seeded Monte Carlo paths (`P10–P90`), configurable monthly living expenses, strict zero-income layoff transitions (`stop_work_age`), calendar-aware REIT/SGB passive inflows, **`1x/FY` April PPF EEE draws per owner**, Q4 `Sec 112A` cash-buffer refills, and strict down-market Bucket 2 draws (**`Arbitrage/Liquid Debt → Gold → Overweight REITs`**).

---

## 🖥️ Intelligent Frontend & Dynamic Layout Decisioning

The user interface ([`frontend/src/`](frontend/src/)) is built using **React 19**, **Vite 8**, **Tailwind CSS 4**, and **Recharts**:

### 1. Active Category Statistics Engine (`useMemo`)
Whenever you switch family members (`ALL` or individual household members), asset category tabs, or global routes, the quick statistics bar computes valuation, cost, P&L, and 1-Day movements in a single $O(N)$ pass:

```javascript
// Single-pass O(N) aggregate statistics computation
const activeCategoryStats = useMemo(() => {
  const currentVal = activeCategoryHoldings.reduce((s, h) => s + (h.current_value_inr || 0), 0);
  const investedVal = activeCategoryHoldings.reduce((s, h) => s + (h.invested_value || 0), 0);
  const pnl = currentVal - investedVal;
  const pnlPct = investedVal > 0 ? (pnl / investedVal) * 100 : 0;
  
  // 1-Day Aggregate Change
  let dayChangeVal = 0;
  activeCategoryHoldings.forEach((h) => {
    const forex = (h.currency === 'USD') ? (h.forex_rate || 95.2) : 1.0;
    if (h.day_change != null && h.quantity) {
      dayChangeVal += (h.day_change * h.quantity * forex);
    }
  });
  const prevVal = currentVal - dayChangeVal;
  const dayChangePct = prevVal > 0 ? (dayChangeVal / prevVal) * 100 : 0;

  return { count: activeCategoryHoldings.length, currentVal, investedVal, pnl, pnlPct, dayChangeVal, dayChangePct };
}, [activeCategoryHoldings]);
```

### 2. Adaptive Route Layout Decision Rule
The dashboard intelligently adapts its banner layout based on the number of populated routes:

$$\text{isMultiLineBanner} = (\text{isGlobalTab}) \land (\text{visibleGlobalRoutesCount} > 3)$$

* **Wide Global Route View (> 3 routes, e.g., All Family with 7 routes):**
  * **Line 1 (Full Width):** `🌐 ROUTE:` $\rightarrow$ `All Global` $\rightarrow$ `International MF` $\rightarrow$ `International ETF` $\rightarrow$ `International REIT` $\rightarrow$ `INDmoney US Stocks` $\rightarrow$ `INDmoney UCITS` $\rightarrow$ `Paasa UCITS`.
  * **Line 2 (Metrics Bar):** `VALUATION: ₹... ($...)  COST: ₹...  P&L: +₹...  1D: ▲ +₹...`.
* **Compact Global Route View ($\le 3$ routes, e.g., an individual member with 2 routes):**
  * Automatically condenses into a **single row side-by-side**:
    * **Left:** `Route: All Global (3)  International MF (3)`
    * **Right:** `VALUATION: ₹1,47,779.64  COST: ₹1,47,500.00  P&L: +₹279.64  1D: ▲ +₹676.88`.
* **All Other Categories (Indian Equity, Domestic MF, REITs, Debt, NPS):**
  * Stays in the compact single row side-by-side layout with zero wasted vertical space.

### 3. Client-Side Privacy Masking
* **1-Click Masking:** Toggling the privacy eye icon instantly masks all sensitive monetary values (`₹ ••••••••`) across metric cards, donut legends, table rows, and banner summaries.
* **Return Visibility:** Preserves percentage returns (`+78.5%`, `+12.85% XIRR`) and directional green/red trend badges so you can review portfolio health in public without exposing absolute wealth figures.

### 4. Global Markets Continuous Broadcast TV Ticker Tape (`frontend/src/components/MarketIndicesCard.jsx`, `modules/market_indices.py`)
To monitor macroeconomic liquidity, global interest rate sentiment, and international market trends alongside your holdings, the dashboard features a **Continuous Broadcast TV Ticker Tape**:

```mermaid
flowchart LR
    subgraph Harvester ["1. Multi-Source Financial Harvester (modules/market_indices.py)"]
        YF["Yahoo Finance API (^BSESN, ^NSEI, ^GSPC, ^DJI, BZ=F, INR=X)"]
        TVC["TradingView / Sovereign Feeds (IN10Y, IN30Y, US10Y)"]
        MCX["MCX Bullion Proxies (GOLDBEES, SILVERBEES)"]
    end

    subgraph Service ["2. Background Service & Caching (/api/market/indices)"]
        Pool["ThreadPoolExecutor (Parallel Async Fetching)"]
        DiskCache["60s Live TTL Cache & Fallback Ledgers"]
    end

    subgraph UI ["3. GPU Hardware Compositing & Ticker Controls (MarketIndicesCard.jsx)"]
        Filter["6 Regional Filter Pills (All 25, India, Macro, US, EU, Asia)"]
        Controls["Speed (1x / 0.6x / 0.3x) | Direction (RTL / LTR) | Play / Pause"]
        GPU["GPU Compositor: translate3d(0, 0, 0) Marquee Scroll"]
        Mask["CSS mask-image Edge Alpha Transparency Fades"]
    end

    Harvester --> Service
    Service --> UI
```

* **25 Institutional Benchmark Assets Across 5 Regional Spheres:**
  1. 🇮🇳 **India Equities (5):** BSE Sensex (`^BSESN`), Nifty 50 (`^NSEI`), Nifty Next 50 (`^NSMIDCP`), Nifty Midcap 150 (`NIFTYMIDCAP150.NS`), and Nifty Smallcap 250 (`NIFTYSMLCAP250.NS`).
  2. 🟡 **India Macro & MCX Bullion (5):** India 10Y Sovereign Bond Yield (`TVC:IN10Y`), India 30Y Sovereign Yield (`TVC:IN30Y`), Gold MCX per 10g (`GOLDBEES.NS`), Silver MCX per 1kg (`SILVERBEES.NS`), and USD / INR Spot Rate (`INR=X`).
  3. 🇺🇸 **US Equities & Global Macro (5):** S&P 500 (`^GSPC`), Nasdaq Composite (`^IXIC`), Dow Jones Industrial Average (`^DJI`), US 10Y Treasury Yield (`^TNX`), and Brent Crude Oil Futures (`BZ=F`).
  4. 🇪🇺 **European Benchmarks (5):** Germany DAX 40 (`^GDAXI`), UK FTSE 100 (`^FTSE`), France CAC 40 (`^FCHI`), Italy FTSE MIB (`FTSEMIB.MI`), and Switzerland SMI (`^SSMI`).
  5. 🌏 **Asia-Pacific & Middle East (5):** Japan Nikkei 225 (`^N225`), Taiwan TAIEX (`^TWII`), South Korea KOSPI (`^KS11`), China Shanghai Composite (`000001.SS`), and Saudi Arabia Tadawul All Share (`^TASI.SR`).

* **Interactive Ticker Controls & User Personalization:**
  * **6 Instant Regional Filter Pills:** Toggle between `🌐 All 25`, `🇮🇳 India`, `🟡 Macro/MCX`, `🇺🇸 US/Oil`, `🇪🇺 Europe`, and `🌏 Asia/ME`. Switching tabs smoothly recalculates track width and loops without visual stutter.
  * **3 Speed Presets:**
    * **`1x` (Fast Scan):** Completes a 25-asset sweep in **~52 seconds**.
    * **`0.6x` (Default Balanced):** Smooth scanning velocity taking **~88 seconds**.
    * **`0.3x` (Ultra-Slow Broadcast Glide):** Takes **~175 seconds** (~3 minutes), faithfully recreating the relaxing, ambient cadence of professional TV news tickers (e.g., CNBC, Bloomberg TV) for non-distracting continuous desktop monitoring.
  * **Bidirectional Motion (RTL $\leftrightarrow$ LTR):** Instantly switch scroll flow between standard Right-to-Left (`RTL`) and Left-to-Right (`LTR`).
  * **Play / Pause & Hover-to-Pause:** Click the header Play/Pause button (`▶` / `⏸`) or simply hover your mouse over any ticker card to temporarily freeze the scroll (`group-hover:[animation-play-state:paused]`), allowing effortless inspection of asset prices, net changes, and percentage deltas.
  * **1-Click Manual Refresh:** Click the `↻ Synced HH:MM:SS` indicator to trigger an immediate live quote pull from `/api/market/indices`.

* **GPU Hardware Compositing & Zero CPU Consumption:**
  * Standard JavaScript-based ticker loops (`setInterval` or `requestAnimationFrame` translating DOM nodes via `element.style.left`) trigger repetitive browser layout reflows and paint cycles, causing micro-stutter and consuming significant CPU power.
  * The platform's ticker tape uses **pure CSS hardware compositing**:
    ```css
    @keyframes tv-ticker-rtl {
      0% { transform: translate3d(0, 0, 0); }
      100% { transform: translate3d(-50%, 0, 0); }
    }
    .animate-tv-ticker-rtl {
      display: flex;
      width: max-content;
      animation: tv-ticker-rtl var(--anim-duration) linear infinite;
    }
    ```
  * Utilizing `translate3d(..., 0, 0)` forces modern browser rendering engines (Chromium, WebKit, Gecko) to promote the marquee track to an independent GPU texture compositor layer. The CPU main thread stays **100% idle (0% CPU usage)** during steady-state scroll.

* **Theme-Adaptive Visual Integration:**
  * **Natural Alpha Edge Fading (`mask-image`):** Instead of using hardcoded opaque overlay divs (which look like dark black boxes when switching to light themes), the ticker container applies dynamic CSS alpha gradient masking:
    ```css
    mask-image: linear-gradient(to right, transparent, black 16px, black calc(100% - 16px), transparent);
    -webkit-mask-image: linear-gradient(to right, transparent, black 16px, black calc(100% - 16px), transparent);
    ```
  * **Seamless Theme Harmony:** Ticker card chips employ transparent backdrop styling (`bg-slate-950/40`), ensuring flawless visual integration across **Slate Dark**, **Solarized Sepia**, and **Light Blue-White** themes with no hardcoded color clashes.

---
## ⚡ Quick Start: Setup & Run

### 🐳 Option A: 1-Click Production Run via Docker Compose (Recommended)

The entire application (FastAPI backend + Vite React frontend + Playwright Chromium + Caddy reverse proxy) can be spun up in 3 simple commands from a clean git clone:

```bash
# 1. Clone the project
git clone https://github.com/<your-org>/multi-tenant-portfolio-aggregator.git
cd multi-tenant-portfolio-aggregator

# 2. Copy the multi-tenant configuration template and fill in your credentials
cp .env.example .env
# Set DATABASE_URL, DATA_DIR, AUTH_JWT_SECRET, AUTH_ENCRYPTION_KEY, GOOGLE_CLIENT_ID, BOOTSTRAP_ADMIN_EMAIL
nano .env

# 3. Run database migrations and optionally seed the synthetic demo household
alembic upgrade head
python scripts/seed_demo_tenant.py

# 4. Spin up the full platform
docker compose up -d --build
```

#### What Happens Automatically:
* **Stage 1 (Frontend Build):** Node.js 20 compiles the React dashboard (`npm ci && npm run build`) into production static assets.
* **Stage 2 (Backend Build):** Python 3.12 debian-slim installs dependencies from `requirements.txt` and bakes in Playwright Chromium and ARM64/AMD64 system libraries.
* **Zero Personal Data Bundled:** Personal statements, broker tokens, and credentials never live in Git. All runtime tenant data resides in PostgreSQL (`DATABASE_URL`) and `$DATA_DIR/tenants/<tenant_id>/`, while `scripts/seed_demo_tenant.py` seeds fictional `fixtures/demo/` holdings out of the box.
* **Access Dashboard:** Open `http://localhost:8000` (or your configured Caddy domain with automated HTTPS).

---

### 💻 Option B: Local Bare-Metal Development Setup

If developing directly without Docker:

#### 1. Prerequisites
* **Python 3.11+** (Python 3.12 recommended)
* **Node.js 20+** & **npm**

#### 2. Backend Setup
```bash
python -m venv .venv

# On Linux / macOS:
source .venv/bin/activate
# On Windows:
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
playwright install --with-deps chromium
```

#### 3. Configure Credentials
```bash
cp .env.example .env
# Fill in DATABASE_URL, DATA_DIR, GOOGLE_CLIENT_ID, BOOTSTRAP_ADMIN_EMAIL, and encryption keys in .env
alembic upgrade head
python scripts/seed_demo_tenant.py
```

#### 4. Build Frontend & Launch
```bash
cd frontend
npm install
npm run build
cd ..

# Run backend server
uvicorn api:app --host 0.0.0.0 --port 8000
```
Visit `http://localhost:8000` in your browser.

---

## 🚢 Production Hosting & Reverse Proxy

The application supports self-hosted cloud deployments using Docker Compose + PostgreSQL 18 + Caddy:
* **Domain / Reverse Proxy (`Caddyfile`):** Configure `APP_DOMAIN` in `.env` (defaults to `localhost`) for automated HTTPS via Caddy / Let's Encrypt.
* **BYOK AI & Broker Vault:** Each household tenant brings their own Gemini/Groq API keys and broker credentials via the encrypted **Settings → Vault** modal; no broker or AI keys need to be shared across tenants.

### 🏗️ Architecture & Services:
* **Docker Compose Services:**
  * `portfolio-aggregator-app`: Multi-stage Docker container running FastAPI with Python 3.12, serving both backend REST APIs and the pre-compiled Vite React dashboard on port `8000`.
  * `portfolio-aggregator-caddy`: Caddy reverse proxy serving ports `80` (HTTP) and `443` (HTTPS) with automated Let's Encrypt certificate renewal for `${APP_DOMAIN}`.
* **Persistent Storage:**
  * `DATABASE_URL` (PostgreSQL 18): Tenants, users, invites, encrypted broker connections, manual assets, BYOK AI keys, targets, FIRE configs, and historical daily category snapshots.
  * `${DATA_DIR}/tenants/<tenant_id>/`: Statement PDFs, EPF/PPF ledgers, IBKR XML statements, and tradebooks outside the Git repository.
  * `caddy_data` & `caddy_config`: Persistent TLS certificates and reverse-proxy caches.

### 🛠️ Common Server Operations:
```bash
# 1. Connect to your host server
ssh <user>@<your-server-ip>

# 2. Navigate to project root
cd /path/to/multi-tenant-portfolio-aggregator

# 3. View running services & health
docker compose ps

# 4. Stream real-time logs
docker compose logs -f app

# 5. Rebuild and restart container after code updates
docker compose build app
docker compose up -d

# 6. View automated weekly sync logs
cat data/weekly_sync.log
```

### 🛡️ Architectural Principle: Stateless Code vs. Stateful Data Persistence

The project strictly decouples **stateless application code** from **stateful portfolio data**:

| Environment | Role & Single Source of Truth | What Lives Here |
|:---|:---|:---|
| 💻 **Development Host** | **Application Code & Releases** | Source code, React components, CSS styling, API route handlers, connector logic, Alembic migrations, git commits. |
| ☁️ **Production Host** | **Stateful Tenant Database & Filesystem Storage** | PostgreSQL 18 (`DATABASE_URL`) storing tenant credentials, BYOK keys, manual assets, and daily snapshots; `${DATA_DIR}/tenants/<tenant_id>/` storing per-household statements and tradebooks. |

#### Why Code Deployments Never Overwrite Tenant Data:
1. **Isolated Code Scope**: Only stateless application code (`modules/`, `api.py`, `alembic/`, `frontend/`) lives in Git; `tenant_data/` and `data/*` are ignored via `.gitignore`.
2. **External Data Directory (`DATA_DIR`) & PostgreSQL 18**: Rebuilding Docker containers or pulling new application releases never touches PostgreSQL data volumes or `$DATA_DIR`.
3. **Backup & Restore**: Back up PostgreSQL via `pg_dump` and archive `$DATA_DIR` on your host schedule:
   ```bash
   pg_dump "$DATABASE_URL" > portfolio_backup.sql
   ```

---

## 🔄 Autonomous Multi-Member Scheduling Suite (Daily 8:00 AM & Sunday 8:00 PM)

To eliminate manual portfolio maintenance, the platform includes a **dual-schedule autonomous engine**:

| Schedule | Frequency | Trigger Mode | CAMS Playwright Trigger? | Execution Time | Purpose & Deliverable |
|:---|:---|:---:|:---:|:---:|:---|
| ☀️ **Daily Morning Summary** | **Every morning at 8:00 AM IST** | Fast Valuation Sweep | ❌ **No** (Skipped) | **~15 seconds** | Refreshes live broker prices (Kite + Dhan), latest AMFI mutual fund NAVs, US closing quotes (Yahoo Finance), and daily interest accruals (PPF 7.1%, EPF, Cash). Delivers daily summary email. |
| 📊 **Weekly In-Depth Sync** | **Every Sunday at 8:00 PM IST** | Deep Family Statement Sync | ✅ **Yes** (Playwright CAMS) | **~5–10 mins** | Submits eCAS requests per configured household member on `camsonline.com`, polls configured Gmail inboxes with date-filtered IMAP, ingests new SIP investments, deduplicates overlapping transactions, delivers consolidated weekly digest, and gracefully restarts the web container. |

---

Mutual fund holdings across Indian Asset Management Companies (AMCs) are registered under each individual investor's PAN and registered email address. To maintain continuous, hands-free tracking for weekly SIPs across all family members, an autonomous multi-member pipeline can be scheduled per host.

### 🔄 End-to-End System Pipeline Flowchart:

```mermaid
flowchart TD
    subgraph Trigger ["⏰ Scheduled Execution (Sunday 8:00 PM IST)"]
        Cron["Host Crontab: 0 20 * * 0"] --> Runner["scripts/run_weekly_sync.sh"]
        Runner --> SyncScript["scripts/weekly_portfolio_sync.py"]
    end

    subgraph Phase1 ["1️⃣ Headless CAMS Request (Playwright)"]
        SyncScript --> Browser["Headless Playwright Chromium"]
        Browser --> CAMS["camsonline.com eCAS Portal"]
        CAMS --> S1["Request Member 1 Statement"]
        CAMS --> S2["Request Member 2 Statement"]
        CAMS --> S3["Request Member 3 Statement"]
    end

    subgraph Phase2 ["2️⃣ Date-Filtered Multi-Inbox Ingest (IMAP SSL Port 993)"]
        S1 -. Emailed .-> Inbox1["member1@example.com"]
        S2 -. Emailed .-> Inbox2["member2@example.com"]
        S3 -. Emailed .-> Inbox3["member3@example.com"]
        Inbox1 --> IMAP["modules/connectors/email_ingest.py (SINCE today)"]
        Inbox2 --> IMAP
        Inbox3 --> IMAP
        IMAP --> PDFDir["$DATA_DIR/tenants/<tenant_id>/statements/CAS_*.pdf"]
    end

    subgraph Phase3 ["3️⃣ Deduplication, Period Sorting & Analytics Engine"]
        PDFDir --> Parser["modules/connectors/cams_kfintech.py"]
        Parser --> Attrib["Investor Attribution (PortfolioMember aliases)"]
        Attrib --> PeriodSort["True datetime.date Chronological Merge"]
        PeriodSort --> Dedup["modules/xirr.py (Composite Signature Deduplication)"]
        Dedup --> CacheGuard["Self-Healing st_mtime Cache Invalidation"]
        CacheGuard --> AMFI["Live AMFI NAV Scraper"]
        AMFI --> CatEngine["Strict 8 Asset Categories Normalizer"]
        CatEngine --> ValEngine["Consolidated Net Worth & True Compounded XIRR"]
    end

    subgraph Phase4 ["4️⃣ Executive HTML Dispatch"]
        ValEngine --> SMTP["Gmail SMTP (smtp.gmail.com:587 TLS)"]
        SMTP --> Email["Executive HTML Digest to admin@example.com"]
    end

    subgraph Phase5 ["5️⃣ Web Container Graceful Refresh"]
        Runner --> Restart["docker restart portfolio-aggregator-app"]
        Restart --> LiveApp["Instant Memory Cache Flush on live dashboard"]
    end
```

### ⏱️ Chronological Execution Sequence Diagram:

```mermaid
sequenceDiagram
    autonumber
    participant Cron as "Host Crontab (Sun 8:00 PM IST)"
    participant Runner as "scripts/run_weekly_sync.sh"
    participant Script as "weekly_portfolio_sync.py"
    participant CAMS as "camsonline.com (Playwright)"
    participant Inboxes as "IMAP Pollers (Family Inboxes)"
    participant Engine as "Aggregator, Dedup and XIRR"
    participant SMTP as "Gmail SMTP Dispatcher"
    participant User as "admin@example.com"
    participant Docker as "Docker Daemon (App Container)"

    Cron->>Runner: Triggers weekly execution
    Runner->>Script: docker exec -i portfolio-aggregator-app python -u ...
    
    rect rgb(240, 248, 255)
    Note over Script,CAMS: Stage 1: Trigger CAMS Statements (Playwright)
    Script->>CAMS: Request Detailed eCAS for Member 1 (member1@example.com)
    CAMS-->>Script: Returns Reference ID 1
    Script->>CAMS: Request Detailed eCAS for Member 2 (member2@example.com)
    CAMS-->>Script: Returns Reference ID 2
    Script->>CAMS: Request Detailed eCAS for Member 3 (member3@example.com)
    CAMS-->>Script: Returns Reference ID 3
    end

    rect rgb(255, 250, 240)
    Note over Script,Inboxes: Stage 2: Date-Filtered Multi-Inbox IMAP Polling (every 90s, up to 20 mins)
    Script->>Inboxes: Poll Member 1 inbox (SINCE today)
    Inboxes-->>Script: Downloads Member 1 CAS PDF into tenant statements/
    Script->>Inboxes: Poll Member 2 inbox (SINCE today)
    Inboxes-->>Script: Downloads Member 2 CAS PDF into tenant statements/
    Script->>Inboxes: Poll Member 3 inbox (SINCE today)
    Inboxes-->>Script: Downloads Member 3 CAS PDF into tenant statements/
    end

    rect rgb(255, 240, 240)
    Note over Script,Engine: Stage 3: Ingest, Period Sort, Deduplicate & Recalculate
    Script->>Engine: Ingest all statements with true datetime.date period sorting
    Engine->>Engine: Deduplicate overlapping cash flows, check disk mtime cache guard
    Engine->>Engine: Fetch live AMFI NAVs, compute consolidated & per-member XIRR
    Engine-->>Script: Return fresh valuation and Strict 8 Asset Categories
    end

    rect rgb(255, 245, 245)
    Note over Script,SMTP: Stage 4: Executive HTML Notification
    Script->>SMTP: Connect via smtp.gmail.com:587 (TLS)
    SMTP->>User: Deliver weekly update email with family and category tables
    end

    rect rgb(240, 255, 240)
    Note over Runner,Docker: Stage 5: Web Container Auto-Restart
    Runner->>Docker: docker restart portfolio-aggregator-app
    Docker-->>Runner: Flushes memory cache, serves fresh portfolio instantly
    end
```

### 👥 Multi-Member Account Registry (Example Household):
Mutual fund folios decrypt using the per-connection PDF password configured in the encrypted **Settings → Vault**:

| Family Member | Registered Email | Statement Password | Google App Password | Ingestion Role & Accounts |
|:---|:---|:---:|:---:|:---|
| **Alex (Primary Admin)** | `alex@example.com` | `<cas_pdf_password>` | `<16_char_app_password>` | Primary Investor & Notification Recipient (Dhan, Kite, CAMS, EPF, SAF, PPF, NPS, INDmoney, Paasa) |
| **Sam (Family Member)** | `sam@example.com` | `<cas_pdf_password>` | `<16_char_app_password>` | Family Investor (Dhan, CAMS, PPF, Insurance) |

> [!NOTE]
> **Google Account App Passwords Requirement:**  
> Google requires **2-Step Verification (2FA)** to be enabled under *Google Account -> Security* before creating App Passwords. If 2FA is off, Google returns *"The setting you are looking for is not available for your account."* Once 2FA is active, search for "App passwords" to generate the 16-character application token.

---

### 🗓️ Dual Crontab Schedule (Optional Host Automation):
Configure host `crontab` entries for automated daily and weekly sweeps:

```crontab
# 1. Daily Morning Portfolio Summary: Every day at 8:00 AM IST (Fast 15s valuation sweep, zero CAMS wait)
0 8 * * * /path/to/multi-tenant-portfolio-aggregator/scripts/run_daily_summary.sh >> /path/to/logs/daily_summary.log 2>&1

# 2. Weekly Multi-Member CAMS Statement Sync: Every Sunday at 8:00 PM IST (Deep eCAS sweep)
0 20 * * 0 /path/to/multi-tenant-portfolio-aggregator/scripts/run_weekly_sync.sh >> /path/to/logs/weekly_sync.log 2>&1
```

* **Daily Morning Job (`0 8 * * *`)**: Executes `scripts/run_daily_summary.sh`. Bypasses Playwright and IMAP polling (`--skip-trigger --skip-poll`), recalculates fresh valuations across holdings in ~15 seconds, and delivers `☀️ Daily Morning Portfolio Summary` to your inbox.
* **Weekly Sync Job (`0 20 * * 0`)**: Executes `scripts/run_weekly_sync.sh`. Runs the complete 5-stage pipeline (Playwright CAMS request -> date-filtered multi-inbox IMAP download -> transaction deduplication -> `📊 Weekly Family Portfolio Update` email -> container restart).

---

### 📋 Multi-Stage Pipeline Execution Breakdown:

1. **Stage 1 — Multi-Member Statement Trigger (`scripts/trigger_cams_statement.py`):**
   - Launches headless browser using Playwright.
   - Cleans up promotional overlay modals (`Carnelian_MF.png`, `.cdk-overlay-container`).
   - Iterates through configured household members:
     - Selects **Detailed Statement** and date range **Since Inception**.
     - Populates registered email and encryption password from environment / Vault config.
     - Simulates human typing cadence (`press_sequentially(..., delay=35)`) to submit the CAMS request form and record reference IDs.

2. **Stage 2 — Date-Filtered Multi-Inbox IMAP Polling (`modules/connectors/email_ingest.py`):**
   - Connects securely to `imap.gmail.com:993` via SSL for each configured inbox using a 16-character App Password.
   - **Date-Filtered IMAP Query (`SINCE <today>`):** Generates an RFC 2822 date string for today's date (`DD-Mon-YYYY`) and queries IMAP with `SINCE <date>` alongside `FROM "donotreply@camsonline.com"` and `SUBJECT "Consolidated Account Statement"`. This guarantees that older statements residing in the inbox are never mistakenly re-downloaded and prevents premature loop termination before fresh statements arrive.
   - Runs a polling loop (checks every 90 seconds, up to 20 minutes) until statements arrive.
   - Downloads each attached `.pdf` directly into the tenant's `statements/` directory.

3. **Stage 3 — Incremental Parsing, Chronological Period Merging & Deduplication:**
   - **True `datetime.date` Statement Period Sorting (`_parse_stmt_period_date`):** Regex parses the statement period dates (`Statement for the period ... to ...`) and converts them to genuine `datetime.date` objects. This ensures statements are processed in exact historical sequence regardless of download timestamp or file naming, allowing the latest statement's unit balance to represent the current holding while preserving all historical transaction cash flows.
   - **Member Attribution:** Automatically tags holdings to each household member using `PortfolioMember.match_aliases` in `modules/connectors/cams_kfintech.py`.
   - **Transaction Deduplication:** Merges inception cash flows across overlapping statements using composite signatures `(Folio, Scheme, Date, Amount, Units, Type)` in `modules/xirr.py` to maintain multi-year compound XIRR accuracy.
   - **Self-Healing Filesystem Cache Invalidation:** Compares `cache/xirr_cache.json` modification time against the newest modification timestamp of all PDF statements in `statements/`. If any new statement is placed in the folder, the cache automatically busts and recalculates.
   - **Live Valuation:** Scrapes daily AMFI India NAVs to price all active domestic mutual fund units.

4. **Stage 4 — Executive Family HTML Digest (`scripts/weekly_portfolio_sync.py`):**
   - Connects to `smtp.gmail.com:587` with STARTTLS.
   - Dispatches a formatted HTML summary to the configured recipient (`NOTIFICATION_RECIPIENT_EMAIL`) with:
     - **Consolidated Net Worth Card:** Total household portfolio valuation and 1-week delta.
     - **True Compounded XIRR:** Consolidated portfolio return percentage.
     - **Family Member Breakdown Table:** Dynamically grouped net worth, active folios, and allocation share per member.
     - **Strict 8 Asset Categories Table:** India Equity, Debt, Foreign Equity, Commodities, India REIT, Cash & Bank, India InvIT, and Foreign REIT.
     - **Audit Trail:** CAMS reference IDs, statement generation dates, and ingestion timestamps.

5. **Stage 5 — Web Application Container Graceful Restart (`scripts/run_weekly_sync.sh`):**
   - Immediately following successful execution of `weekly_portfolio_sync.py`, the runner script issues:
     ```bash
     docker restart portfolio-aggregator-app
     ```
   - This restarts the FastAPI backend container within 3 seconds, flushing in-memory caches and re-warming the consolidated portfolio with fresh CAMS statement holdings and AMFI NAVs. The live web dashboard reflects updated valuations without requiring manual intervention.

---

### 🧪 Manual Pipeline Trigger & Verification:
To manually run or test the complete multi-member sync anytime:
```bash
# On Oracle Cloud VM:
cd /home/ubuntu/multi-tenant-portfolio-aggregator
python3 scripts/weekly_portfolio_sync.py
```

---

## ⏱️ Intelligent Mutual Fund NAV Synchronization & Background Scheduling

Indian Mutual Fund NAVs follow distinct publication timelines set by market closing hours and SEBI regulatory reporting windows:
* **Domestic Indian Mutual Funds (Equity, Debt, Hybrid, Arbitrage):** Closing NAVs are uploaded by asset management companies (AMCs) and consolidated in the official AMFI master feed by **02:00 AM IST**.
* **International & Global Feeder Funds (US, Europe, Greater China FoFs):** Due to overnight settlement of foreign stock exchanges, AMCs upload updated NAVs by **02:00 PM IST (14:00 IST)** the following day.

To eliminate redundant network calls while guaranteeing zero-lag dashboard loads with updated data, the platform employs a **Dual-Layer Boundary-Aware Architecture**:

```mermaid
flowchart TD
    subgraph Layer1["Layer 1: Proactive Background Worker (api.py)"]
        W1["Sleeps until next 02:00 AM or 02:00 PM IST milestone"] --> W2["Clock triggers at Milestone"]
        W2 --> W3["Download official AMFI 7-day NAV historical report"]
        W3 --> W4["Compute previous close and 1-day percentage movement"]
        W4 --> W5["Warm in-memory and disk portfolio cache"]
    end

    subgraph Layer2["Layer 2: Boundary-Aware Cache Guard (modules/amfi.py)"]
        R1["User loads dashboard or triggers API request"] --> R2{"Was cache created before last 02:00 AM or 02:00 PM IST?"}
        R2 -- "Yes (Stale across milestone)" --> R3["Trigger immediate bulk AMFI fetch"]
        R2 -- "No (Fresh within milestone)" --> R4["Instant 0ms response from local disk cache"]
    end
```

---

### 📅 Operational Milestones (IST)

| Checkpoint | Target Time (IST) | Asset Class Scope | Operational Details |
| :--- | :--- | :--- | :--- |
| **Milestone 1** | **02:00 AM IST** (`02:01` job) | **Domestic Indian MFs (Catch-up)** | Overnight AMFI master NAV & 7-day history sync catching late-reporting AMCs. |
| **Milestone 2** | **02:00 PM IST (`14:01` job)** | **International / Feeder MFs** | AMCs finalize and publish overnight overseas NAVs for funds like *DSP Global Innovation*, *Edelweiss Europe Dynamic*, *Edelweiss Greater China*. |
| **Milestone 3** | **10:30 PM IST (`22:31` job)** | **Same-Evening Domestic MFs** | Picks up daily EOD equity/debt/hybrid closing NAVs the same evening after AMFI publication (~21:00–22:30 IST). |

---

### 🛡️ Dual-Layer Architecture Breakdown

#### 1. Layer 1 — Proactive Background Worker & Startup Catch-Up (`api.py`)
* Registered as an asynchronous background task (`amfi_auto_refresh_loop`) under FastAPI's `@app.on_event("startup")` / lifespan.
* **Startup Catch-Up Guard:** 20 seconds after boot, checks `is_amfi_cache_fresh()` against the latest missed checkpoint (`02:00`, `14:00`, or `22:30 IST`) and immediately refreshes AMFI caches + portfolio if a milestone was missed while offline.
* Computes the exact sleep delta remaining until **02:01**, **14:01**, and **22:31 IST** daily, then refreshes `NAVAll.txt` + `DownloadNAVHistoryReport_Po.aspx` and warms `get_or_sync_portfolio(force=True)`.
* Manual **`POST /api/portfolio/refresh`** and **`POST /api/portfolio/refresh-quotes`** also trigger a best-effort live AMFI refresh on demand.
* **Companion Background Loops (`api.py` lifespan):** Alongside AMFI refresh, the FastAPI worker also orchestrates:
  * `dhan_auto_renewal_loop`: Proactive headless TOTP access-token rollover for family Dhan accounts.
  * `paasa_auto_refresh_loop` (**`05:32 AM IST`**): Daily IBKR Flex XML statement sync + multi-currency (`USD`/`GBP`/`EUR`) cash wallet conversion.
  * `eod_snapshot_loop` (**`15:45 IST`**): Captures daily post-market EOD `LIVE_SNAPSHOT` rows into `data/portfolio_history.db`.

#### 2. Layer 2 — Boundary-Aware Cache Guard (`modules/amfi.py`) & CAMS Live Re-Enrichment (`modules/connectors/cams_kfintech.py`)
* Evaluates whether the cached AMFI file on disk was created prior to the most recent milestone checkpoint (`get_latest_milestone_ist`).
* **`CamsKfintechConnector` Live-NAV Overlay:** Even when `data/cams_holdings_cache.json` hits disk cache to skip slow weekly CAS PDF decryption (`cache_mtime > newest_pdf_mtime`), `_refresh_cached_holdings_with_amfi()` **always** re-applies `get_latest_nav()` and `get_scheme_day_change()` onto all 60+ mutual fund holdings, recomputing `current_price`, `current_value_inr`, `unrealized_pnl`, `pnl_percentage`, and `day_change_percentage` (preserving a fresher `NAVAll.txt` date if history lags) and persisting updated valuations back to disk.

---

## 🤖 GenAI Portfolio Copilot & LLM Grounding Architecture

The application includes an embedded AI financial analyst ([`frontend/src/components/CopilotChat.jsx`](frontend/src/components/CopilotChat.jsx)) powered by a dual-engine architecture:

```mermaid
sequenceDiagram
    autonumber
    participant User as "User (React Chat Panel)"
    participant API as "FastAPI (/api/copilot/chat)"
    participant Engine as "modules/aggregator.py"
    participant LLM as "Multi-LLM Engine (Gemini / Groq)"

    User->>API: Submits analytical prompt (e.g. "Analyze risk concentration")
    API->>Engine: Load normalized 201-holding portfolio schema
    Engine-->>API: Returns asset allocation, top gainers, laggards & cash reserves
    API->>API: Construct system prompt with real-time portfolio grounding
    API->>LLM: Dispatch context-grounded request to selected model
    LLM-->>API: Stream structured Markdown response with tables
    API-->>User: Render formatted analysis with markdown components
```

### 1. Dual-Provider AI Engine with Automatic Failover
* **Google Gemini:** `gemini-3.5-flash` and `gemini-3-flash-preview` with 1,000,000 TPM context windows for deep, complex multi-year portfolio retrospectives.
* **Groq LPUs (Language Processing Units):** `openai/gpt-oss-120b`, `qwen/qwen-2.5-32b`, and `llama-3.3-70b-versatile` delivering ultra-low latency response streaming (~300 tokens/sec).
* **Interactive Model Selector:** Dropdown menu in the Copilot header allowing on-the-fly switching between Auto (smart failover), Gemini, and Groq models.

### 2. Context-Grounded System Prompt
The Copilot does not hallucinate generic advice. Every query is grounded with a real-time JSON payload containing:
* **Consolidated Net Worth:** Live portfolio value, total invested cost, unrealized P&L, and 1-Day movement.
* **Asset Allocation:** Current percentage distribution across the Strict 8 Asset Categories vs recommended targets.
* **Concentration Metrics:** Top 5 holdings by weight, single-stock exposure risks, and sector concentration.
* **Tax Harvesting Candidates:** Specific lots with unrealized losses available to offset capital gains before financial year close.
* **Yield & Income:** Projected annual dividends, REIT distributions, SGB coupons, and PPF/EPF interest accruals.
* **Historical TWR & Policy Alpha (`_build_history_context_block`):** Owner-scoped 1Y Total Net Worth & Market-Linked TWR, Alpha vs benchmark, Max Drawdown, and FY returns from `HistoryStore`.
* **Target Rebalance & FIRE Readiness (`_build_planner_fire_context_block`):** Owner-scoped 8-category allocation drift, ₹0-tax SIP redirects, saved FIRE assumptions, Regular FIRE target, and Monte Carlo survival probability.

### 3. Fullscreen Workspace & Keyboard Shortcuts
* **Expand Overlay:** Clicking the **Expand** button (<kbd>Maximize2</kbd>) enlarges the Copilot into an expansive modal overlay, ideal for reviewing detailed multi-column portfolio balance sheets and tabular suggestions.
* **ESC Key Handling:** Pressing <kbd>Esc</kbd> or clicking the background backdrop seamlessly collapses the Copilot back to its standard sidebar position.

---

## 🏗️ Technical Implementation: The 6 Core Platform Tiers

The portfolio aggregation and intelligence engine is structured across **6 interconnected architectural tiers**, combining real-time multi-broker synchronization, automated multi-quarter earnings analytics, predictive corporate cash flow timelines, transparent look-through decomposition, pairwise fund overlap intelligence, and dual-LLM institutional advisory.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        DATA INGESTION & HARVESTING LAYER                               │
├──────────────────────────┬─────────────────────────────┬───────────────────────────────┤
│ 🇮🇳 Kite & Dhan Connectors │ Live Holdings & Positions   │ Real-time quotes, CMP, P&L    │
│ 📑 Screener & BSE Quarters│ Multi-Quarter P&L Tables    │ Revenue, OPM, PAT, EPS, DPU   │
│ 🏛️ BSE Public Endpoints   │ ResultCalendar & Notices    │ Board meetings, DPU & tax split│
│ 🇺🇸 yfinance & SEC Feeds  │ US Direct Stocks & UCITS    │ Ex-dates, earnings, top 20    │
│ 📑 CAMS & KFintech eCAS  │ Mutual Fund CAS PDFs        │ Folio balances, NAV, SIPs     │
│ 🟡 SGB Master Registry   │ data/sgb_transactions_master│ 22 Tranches, 2.50% coupons    │
│ 💳 Cash Reserves DB      │ data/cash_reserves.json     │ Liquid balances & yield drag  │
└──────────────────────────┴─────────────────────────────┴───────────────────────────────┘
                                       │
                                       ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        CORE BACKEND PROCESSING ENGINES                                 │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 1. modules/aggregator.py: Canonical normalization across 201 multi-broker positions     │
│ 2. modules/quarterly_results_engine.py: Multi-quarter earnings, YoY/QoQ growth & P&L   │
│ 3. modules/calendar_engine.py: 45-day liquidity cash flow & corporate catalyst engine  │
│ 4. modules/connectors/reit_auto_resolver.py: Autonomous Groq LPU board meeting tracker │
│ 5. modules/lookthrough_engine.py: True economic consolidated single-company exposure   │
│ 6. modules/mf_analytics.py: Pairwise Min-Weight fund overlap & active fee drag metrics │
│ 7. modules/ai/copilot.py: Dual-LLM (Gemini 3.5 Flash + Groq LPU) due diligence engine  │
└────────────────────────────────────────────────────────────────────────────────────────┘
                                       │
                                       ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        FRONTEND PRESENTATION TIERS (React + Vite)                      │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ [📊 Holdings Overview] ─── Canonical multi-member asset classes, XIRR, tradebooks      │
│ [📑 Quarterly Results] ─── Multi-quarter financial performance, YoY/QoQ growth & 8Q    │
│ [📅 Cash Flow & Catalysts] 45-day inflow/outflow liquidity, month grid, tax tags      │
│ [🧬 Global Look-Through] ─ Consolidated corporate exposure, sector breakdown, sentinels│
│ [🛡️ Fund Overlap Matrix] ─ Pairwise fund similarity heatmap, redundant fee calculator  │
│ [🤖 AI Fund Advisory] ──── 11-category deep due diligence, top 20 holdings, buy/sell    │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

### Tier 1: Holdings Overview & Real-Time Normalization

The **Holdings Overview** (`frontend/src/components/HoldingsTable.jsx`) unifies positions across Zerodha Kite, DhanHQ (multi-account), CAMS/KFintech eCAS statements, and international brokers into a standardized financial ledger.

#### 1. Multi-Member Attribution Switcher
* **Family Partitioning:** Instantly toggle between `All Family` or any individual `PortfolioMember` configured for the tenant (e.g., `Alex`, `Sam` in demo mode).
* **Dynamic Metric Re-calculation:** Filtering by family member dynamically recomputes total invested capital, current valuation, unrealized P&L, 1-day change, and weighted portfolio XIRR across all underlying assets.

#### 2. Canonical Asset Allocation & Sub-Routing
* **8 Core Asset Classes:** Indian Equity, US Equity & Direct Stocks, Sovereign Gold Bonds (SGB), REITs & InvITs, Mutual Funds, Indian ETFs, Commodity ETFs, Fixed Income & Cash Reserves.
* **Global Sub-Routing:** Dedicated sub-filters for international holdings: `All Global`, `International MF`, `International ETF`, `International REIT`, `INDmoney US Stocks`, `INDmoney UCITS`, and `Paasa UCITS`.

#### 3. 4-Column Financial Metric Strip & Real-Time Math
* **Newton-Raphson XIRR Engine (`modules/analytics/xirr.py`):** Calculates exact annualized internal rate of return by solving for discount rate $r$:
  $$\sum_{i=1}^{N} \frac{C_i}{(1 + r)^{\frac{t_i - t_0}{365}}} + \frac{V_{\text{current}}}{(1 + r)^{\frac{t_N - t_0}{365}}} = 0$$
* **Multi-Forex Conversion:** US and UCITS assets maintain dual values (native USD and converted INR) using real-time forex rates with resilient static fallback buffers.
* **1-Day P&L Weighted Tracking:** Real-time computation of intraday movement:
  $$\Delta_{\text{1-Day}} = \sum \left( \text{Quantity}_i \times (\text{CMP}_i - \text{PrevClose}_i) \right)$$

#### 4. Interactive Tradebook Lots & REIT DPU Ledger
* **Tax Lot Inspector Modal:** Clicking any stock or fund reveals individual purchase lots with execution dates, quantities, purchase NAV/CMP, holding duration (STCG vs LTCG eligibility), and broker attribution.
* **REIT 3-Way DPU Split:** Inspects distribution line items for REITs/InvITs categorized into *Dividend* (exempt/taxable), *Interest* (slab rate), and *Capital Reduction / Debt Repayment* (Sec 56(2)(xii)).

#### 5. Cash Reserves & Privacy Eye Masking
* **Inline Cash Reserve Editor:** Live balance adjustments for domestic savings/liquid funds and USD cash balances persisted to `data/cash_reserves.json`.
* **Privacy Mode:** One-click eye toggle (`₹ ••••••••`) masks all monetary figures across the DOM during public demonstrations or screen sharing.

---

### Tier 2: Quarterly Results & Financial Earnings Tracker

The **Quarterly Results** view (`frontend/src/components/QuarterlyResultsView.jsx`, powered by `modules/quarterly_results_engine.py`) provides an institutional multi-quarter earnings surveillance dashboard across all direct Indian Equities, REITs, InvITs, and Pre/Post-IPO corporate holdings.

#### 1. Hybrid Harvesting Architecture (Screener.in + BSE India)
* **Screener.in Chrome 120 Ingestion:** Bypasses unstructured, non-standardized exchange PDF tables by leveraging automated Chrome 120 browser fingerprinting (`curl_cffi`) against normalized `#quarters` financial statements.
* **Dual-Table Fallback (Consolidated vs. Standalone):**
  * Automatically evaluates whether consolidated filings provide complete quarterly reporting.
  * If a company publishes quarterly results primarily on standalone statements (e.g. `ICICIAMC`, `BONFIG`, `KANOHAR`), the engine seamlessly cascades to standalone `/company/{slug}/` ensuring 100% quarter column availability.
* **BSE Real-Time Outcome Synchronization:** Harmonizes exchange board meeting outcome notices and results release dates with multi-quarter time series.

#### 2. Comprehensive Pre / Post-IPO & Unlisted Asset Tracking
Extends professional earnings analysis to private equity and unlisted assets originating from unlisted demat holdings, accurately mapping official exchange scrips:
* **National Stock Exchange of India (`NSE`):** Ingests official BSE quarterly filings under Scrip **`544937`**.
* **Adroit Infotech (`ADROITIND`):** Normalizes broker ticker to primary listed ticker **`ADROITINFO`**.
* **Pre/Post-IPO Leaders Ingested:** Pulls live multi-quarter financial metrics for **ICICI Prudential AMC (`ICICIAMC`)**, **SBI Funds Management (`SBIFUNDS`)**, **Fractal Analytics (`FRACTAL`)**, **Jio Platforms (`JPL`)**, **Bonfiglioli Transmissions (`BONFIG`)**, **Kanohar Electricals (`KANOHAR`)**, **Horizon Industrial Parks (`HORIZONIND`)**, **Rentomojo (`RENTOMOJO`)**, **TruAlt Bioenergy (`TRUALT`)**, and **Seshaasai Technologies (`STYL`)**.

#### 3. Mathematical Growth Formulations & KPI Metrics
* **Quarter-over-Quarter (QoQ) Growth:**
  $$\text{QoQ Growth \%} = \frac{\text{Metric}_{\text{Latest Q}} - \text{Metric}_{\text{Preceding Q}}}{|\text{Metric}_{\text{Preceding Q}}|} \times 100$$
* **Year-over-Year (YoY) Growth (Seasonality-Adjusted):**
  $$\text{YoY Growth \%} = \frac{\text{Metric}_{\text{Latest Q}} - \text{Metric}_{\text{Same Q Last Year}}}{|\text{Metric}_{\text{Same Q Last Year}}|} \times 100$$
  *Computes growth against the identical seasonal period 4 quarters prior (e.g., Q2 FY26 vs Q2 FY25).*
* **Weighted Portfolio Earnings Expansion:**
  $$\text{Weighted YoY Growth} = \frac{\sum_{i \in \text{Declared}} \left( \text{YoY Growth}_i \times \text{Current Value}_i \right)}{\sum_{i \in \text{Declared}} \text{Current Value}_i}$$
  *Calculates true capital-weighted revenue and profit growth across all declared portfolio holdings.*

#### 4. Interactive UI Features & 8-Quarter Historical Drawers
* **Top KPI Ribbon:** Displays *Total Tracked Companies (Count & ₹ Value)*, *Current Quarter Declared vs Scheduled Counts*, *Weighted YoY Sales Growth*, and *Weighted YoY PAT Growth*.
* **Filter Taxonomy:**
  - `All (31)`: Consolidated overview across all corporate holdings.
  - `Listed Stocks`: Pure secondary market direct equity holdings.
  - `Pre / Post-IPO`: Dedicated filter for private market, pre-IPO, and recently listed corporate entities.
  - `REITs & InvITs`: Real estate and infrastructure trusts with DPU metrics.
  - `Declared`: Holdings whose latest quarterly results are approved.
  - `Scheduled / Pending`: Upcoming board meetings with countdown dates.
* **Expandable 8-Quarter Slide-Down Drawer:** Clicking any company row unfolds an 8-quarter horizontal financial ledger comparing Sales (₹ Cr), Operating Profit Margin (OPM %), Net Profit / PAT (₹ Cr), and EPS/DPU across 2 full financial years, complete with a direct outbound link to the verified Screener profile.
* **High-Speed 12-Hour Cache Guard:** Serializes normalized results to `data/cache/quarterly_results_cache.json` for sub-50ms dashboard delivery, with on-demand manual refresh capability.

#### 5. In-App Pop-Up PDF Viewer & Document Streaming Proxy (`frontend/src/components/PdfViewerModal.jsx`, `GET /api/proxy/pdf`)
To provide an institutional reading experience without forcing users to navigate away or download files manually, the platform features a fully embedded, pop-up document viewer:

```mermaid
flowchart TD
    subgraph Ingestion ["1. Data Extraction & Ingestion Sources"]
        A["Quarterly Engine Scraper (curl_cffi)"] --> B["Screener.in #documents Section"]
        A --> C["BSE / NSE Primary Feeds"]
        A --> D["data/quarterly_results_overrides.json"]
    end

    subgraph Extraction ["2. Document Classification & Normalization"]
        B --> E["Parsed Documents Catalog"]
        C --> E
        D --> E
        E --> F["📊 Investor Presentation (PPT / PDF)"]
        E --> G["📑 Board Outcome & Financial Results (PDF)"]
        E --> H["🎙️ Earnings Call Transcript (PDF)"]
    end

    subgraph Viewer ["3. Frontend Modal & Secure Streaming Proxy"]
        F & G & H --> I["QuarterlyResultsView.jsx (Row Badges & Drawer)"]
        I --> J["In-App Pop-Up PDF Viewer Modal"]
        J --> K["FastAPI Streaming Proxy (/api/proxy/pdf)"]
        K <--> L[("data/pdf_cache/ (SHA-256 Disk Cache)")]
        K <--> M["Upstream Exchange / Corporate IR Server"]
    end
```

* **Normalized Document Schema per Company:**
  Each tracked company in `/api/results/tracker` is systematically enriched with a categorized `documents` collection, alongside direct convenience pointers `presentation_url` and `filing_url`:
  ```json
  {
    "symbol": "MINDSPACE",
    "name": "Mindspace Business Parks REIT",
    "latest_quarter": "Q2 FY27",
    "presentation_url": "https://www.mindspacereit.com/wp-content/uploads/2026/08/Corporate-Presentation_Q1-FY27.pdf",
    "filing_url": "https://www.bseindia.com/stockinfo/AnnPdfOpen.aspx?Pname=77643294-5b0a-4a9e-9db7-3542344cd1ed.pdf",
    "documents": [
      {
        "title": "Corporate Presentation — Q2 FY27",
        "url": "https://www.mindspacereit.com/wp-content/uploads/2026/08/Corporate-Presentation_Q1-FY27.pdf",
        "type": "PRESENTATION"
      },
      {
        "title": "Board Outcome & Unaudited Financial Results",
        "url": "https://www.bseindia.com/stockinfo/AnnPdfOpen.aspx?Pname=77643294-5b0a-4a9e-9db7-3542344cd1ed.pdf",
        "type": "OUTCOME"
      },
      {
        "title": "Earnings Call Transcript",
        "url": "https://www.mindspacereit.com/wp-content/uploads/2026/08/Transcript-Mindspace-REIT.pdf",
        "type": "TRANSCRIPT"
      }
    ]
  }
  ```

* **The Browser Security Challenge (`X-Frame-Options` & CSP):** Primary stock exchange portals (BSE India, NSE India) and corporate investor relations servers enforce strict HTTP headers:
  ```http
  X-Frame-Options: SAMEORIGIN
  Content-Security-Policy: frame-ancestors 'self'
  ```
  Standard browser security blocks any third-party web application from loading these PDFs directly within an HTML `<iframe>`.
* **FastAPI Streaming Proxy Engine:** A dedicated endpoint (`/api/proxy/pdf?url=<encoded_url>`) impersonates Chrome 120 client TLS fingerprints via `curl_cffi`, safely strips blocking `X-Frame-Options` headers, and streams the document inline with `Content-Type: application/pdf`.
* **Sub-5ms SHA-256 Local Disk Cache:** Every fetched PDF is automatically hashed (`hashlib.sha256(url).hexdigest()`) and persisted to `data/pdf_cache/`. Subsequent viewings of identical filings bypass upstream exchange networks completely, loading in under 5 milliseconds.
* **Multi-Document Tab Switcher:** Dynamically parses and catalogs up to 8 corporate disclosures per company directly from primary exchange feeds:
  - 📊 **Investor Presentation:** High-level corporate presentations and quarterly earnings slide decks.
  - 📑 **Financial Results & Board Outcome:** Audited/unaudited balance sheets, P&L tables, and limited review reports.
  - 🎙️ **Earnings Call Transcript:** Full verbatim transcripts of management analyst conferences.
  - 📋 **Annual Reports & Disclosures:** Regulatory SEBI compliances and asset cover certificates.
* **Modal Controls:** Built with centered frosted backdrop blur, responsive viewport scaling (92vw / 88vh), **Fullscreen Mode Toggle**, **Direct Source Link**, **1-Click Download**, and seamless keyboard dismissal via the `Escape` key.
* **1-Click Table Badges:** Displays interactive `[ PPT ]` and `[ PDF ]` badges directly in the company's status column, enabling instantaneous document previews without even expanding the table row.

#### 6. Real-Time Exchange Overrides (`data/quarterly_results_overrides.json`)
Stock exchange announcements often release several hours or days before third-party financial aggregators update their feeds. The platform provides a declarative override schema allowing immediate injection of fresh quarterly numbers and primary PDF links:
```json
{
  "FRACTAL": {
    "latest_quarter": "Sep 2026",
    "declaration_date": "2026-11-03",
    "bse_scrip": "544700",
    "nse_symbol": "FRACTAL",
    "filing_url": "https://fractal.ai/docs/.../Fractal-Unaudited-Financial-Results-September-30-2026.pdf",
    "quarterly_data": {
      "quarter": "Sep 2026",
      "sales_cr": 956.5,
      "pat_cr": 79.2,
      "opm_pct": 15.7,
      "eps": 4.71
    }
  }
}
```
* **Seamless Time-Series Splicing:** Automatically updates KPI summaries, status tags to `Declared (Sep 2026)`, and prepends the official PDF into the Pop-up Viewer modal.

---

#### 7. In-Modal AI Document Intelligence & Copilot Analysis (`POST /api/copilot/analyze-document`)
The pop-up document viewer (`PdfViewerModal.jsx`) integrates directly with the platform's multi-LLM Copilot engine, allowing users to perform deep institutional due diligence and natural language Q&A on any active filing:

```mermaid
flowchart TD
    Viewer["PdfViewerModal.jsx"] -->|"User selects Model & clicks ✨ Analyze Doc"| API["FastAPI (/api/copilot/analyze-document)"]
    API --> CacheCheck{"Cached in data/cache/ai_doc_analysis/?"}
    CacheCheck -->|"Cache Hit (<50ms)"| ReturnCached["Return Parsed Markdown Report"]
    
    CacheCheck -->|"Cache Miss"| LoadPDF["Load cached PDF from data/pdf_cache/"]
    LoadPDF --> ModelRouter{"Selected Model Provider?"}
    
    ModelRouter -->|"Google Gemini"| GeminiEngine["Gemini Multimodal: Native PDF Part Ingestion (1M Context)"]
    ModelRouter -->|"Groq LPU"| GroqEngine["Groq LPU: Compact Financial Pages Extraction (pypdf)"]
    ModelRouter -->|"Auto Mode"| AutoEngine["Gemini Candidates (3.5 -> Preview -> 3.8) -> Groq LPU Fallback"]
    
    GeminiEngine --> AnalysisOutput["Standardized Institutional Markdown Report"]
    GroqEngine --> AnalysisOutput
    AutoEngine --> AnalysisOutput
    
    AnalysisOutput --> SaveCache["Write to data/cache/ai_doc_analysis/<sha256>_<model>.json"]
    SaveCache --> ReturnCached
    ReturnCached --> SplitUI["Side-by-Side Split View (60% PDF | 40% AI Report)"]
```

* **Interactive Model Selector:** Header dropdown allowing users to switch models on the fly (`⚡ Auto`, `Google Gemini 3.5 Flash`, `Google Gemini 3 Flash Preview`, `Groq: GPT-OSS 120B`, `Groq: Qwen 27B`).
* **Side-by-Side Workspace (`viewMode`):**
  - **Split View (`SPLIT`):** 58% PDF reader on the left, 42% AI Insights report on the right.
  - **PDF Only (`PDF`):** 100% maximized PDF reading canvas.
  - **AI Only (`AI`):** 100% maximized institutional intelligence report.
* **Standardized Institutional Financial Schema:**
  1. **Executive Summary:** Exactly 3 crisp bullet points with the most material financial, operational, or strategic developments.
  2. **Distribution & DPU Breakdown:** Itemized table detailing Dividend, Interest, Return of Capital, and other income components, per-unit amounts, percentage shares, and statutory tax treatment under Indian Income Tax Act **Sec 10(23FD)** and SPV taxation under **Sec 115BAA**.
  3. **Financial Statement Highlights:** GFM table comparing Revenue from Operations, Operating Profit / OPM (%), Net Profit / PAT, and EPS across reported periods (QoQ and YoY).
  4. **Operational & Asset Metrics:** Occupancy (committed vs physical), WALE, re-leasing spreads, toll revenue/traffic growth, and collection efficiency.
  5. **Balance Sheet & Debt Health:** Net Debt, LTV ratio, weighted average cost of debt, and debt maturity schedule.
  6. **Guidance & Management Outlook:** Capex pipeline, acquisition plans, and sector headwinds.
* **Interactive Document Q&A Bar:** Users can type natural language questions directly about the open document (e.g. *"What is the debt maturity schedule?"* or *"Explain the taxability of the ₹2.43 DPU under Sec 10(23FD)"*). The Copilot answers with context grounded specifically in the filing.
* **Sub-50ms Persistent Caching:** Analyses are keyed by `SHA256(pdf_bytes) + model_id` and cached in `data/cache/ai_doc_analysis/`. Subsequent tab visits render instantaneously with zero token overhead.


### Tier 3: Cash Flow & Catalysts Engine

The **Cash Flow & Catalysts** view (`frontend/src/components/CalendarView.jsx`, powered by `modules/calendar_engine.py`) provides a predictive 30-day liquidity and corporate event forecast.

#### 1. Predictive Cash Inflow Sourcing
* **Indian Equities & REITs (`modules/connectors/bse_calendar.py`):** Scrapes BSE ResultCalendar and corporate announcement feeds to capture upcoming dividend ex-dates, board meetings, and declared Dividend Per Unit (DPU).
* **US Equities & UCITS (`modules/connectors/us_calendar.py`):** Leverages `yfinance.Ticker.calendar` and company investor relations disclosures for upcoming earnings dates, ex-dividend dates, and projected dividend per share (DPS).
* **Sovereign Gold Bonds (SGB Ledger):** Tracks 22 SGB tranches, automatically matching maturity calendars and projecting the guaranteed 2.50% p.a. semi-annual coupon payouts to exact bank credit dates.

#### 2. Liquidity Outflow & Net Cash Flow Formulation
* **Active SIP Mandate Harvester:** Parses CAMS/KFintech eCAS statements to isolate monthly scheduled mutual fund SIP debits and dates.
* **Net 30-Day Liquidity Formula:**
  $$\text{Net 30-Day Liquidity} = \sum (\text{Dividends} + \text{REIT DPU} + \text{SGB Coupons} + \text{Cash Inflows}) - \sum \text{Scheduled SIP Mandates}$$

#### 3. Interactive UI Visualizations
* **Top Metric Ribbon:** Live badges displaying *Expected 30-Day Inflows*, *Monthly SIP Commitments*, *Net Cash Delta*, and *Companies Declaring Results*.
* **Interactive 30-Day Month Grid:** Calendar day tiles populated with color-coded catalyst badges:
  - 🟢 **Green Badge:** Dividend / REIT DPU / SGB Coupon Inflow.
  - 🔴 **Red Badge:** Mutual Fund Systematic Investment Plan (SIP) Outflow.
  - 🔵 **Blue Badge:** Corporate Quarterly Earnings Release / Board Meeting.
  - 🟣 **Purple Badge:** AGM, Special Dividend, or Regulatory Disclosure.
* **Chronological Action Stream:** Day-by-day feed tagged with actionable tax hints (*Sec 10(38) Tax-Exempt*, *Slab Rate Withholding*, *Sec 56(2)(xii) Cost-Basis Reduction*).

#### 4. Autonomous REIT Board Meeting Outcome Auto-Resolver (`modules/connectors/reit_auto_resolver.py`)
To eliminate manual tracking of board meeting declarations, an autonomous AI pipeline monitors Indian REIT and InvIT disclosures across two distinct lifecycle tracks:
* **Track 1: Outcome Resolution (`BOARD_MEETING_SCHEDULED` $\rightarrow$ `CONFIRMED_ANNOUNCED`):**
  * When `board_meeting_date <= today`, the resolver queries official exchange disclosures via Chrome 120 client impersonation.
  * Dispatches raw announcement filings to Groq LPU (`openai/gpt-oss-120b`) to extract declared DPU (₹/unit), record date, payout date, and regulatory note.
  * Promotes the entry to `CONFIRMED_ANNOUNCED` and persists it directly to `data/reit_disclosures.json`.
* **Track 2: Meeting Intimation Detection (`PROJECTED_RUNRATE` $\rightarrow$ `BOARD_MEETING_SCHEDULED`):**
  * Actively monitors run-rate projected assets beyond current week milestones (e.g. `PGINVIT`, `RIIT`, `BAGMANE`, `CITIUSINVT`).
  * Once a board meeting intimation is lodged with BSE/NSE, the AI parser extracts the newly scheduled meeting date and automatically transitions Table C to Table B.
* **Dual Execution Modes:** Triggers on demand via the dashboard **"↻ Refresh Disclosures"** button and runs in the background on a 2-hour periodic sync loop.

#### 5. REIT & InvIT Distribution Breakup Ledger & Accurate TDS Accounting
Located strategically in the **Cash Flow & Catalysts** view between *Upcoming Cash Inflows* and *Scheduled SIP Outflows*, this module delivers an itemized financial accounting of quarterly REIT and InvIT distributions:
* **The 4-Component Distribution Anatomy:** In Indian taxation, REIT/InvIT distributions (DPU) are hybrid cash flows composed of four distinct statutory streams:
  1. **Dividend Component (Green `text-emerald-400`):** Exempt from tax in the unitholder's hands under Section 10(23FD) if the underlying SPV did not elect for concessional corporate tax under Section 115BAA.
  2. **Interest Component (Green `text-emerald-400`):** Taxable at the unitholder's normal income tax slab rate.
  3. **Return of Capital / Debt Repayment (Royal Blue `text-cyan-400`):** Non-taxable reduction in acquisition cost basis until cumulative repayments exceed the initial unit issue price, after which it is taxed under Section 56(2)(xii). Rendered in high-contrast cyan/royal blue for clear optical distinction from ordinary income.
  4. **Other Income / Treasury (Muted `text-slate-400`):** Miscellaneous treasury or rental income taxed at slab rates.
* **Precise Multi-Stream TDS Accounting:**
  Indian brokers and trusts deduct Tax Deducted at Source (TDS) at flat statutory rates. The platform computes accurate net bank credit figures by applying stream-specific rules:
  $$\text{TDS on Interest} = \text{Interest Amount} \times 10\%$$
  $$\text{TDS on Dividend} = \begin{cases} \text{Dividend Amount} \times 10\%, & \text{if entity is flagged taxable (e.g., Anantam Highways InvIT)} \\ 0, & \text{if exempt under Sec 10(23FD)} \end{cases}$$
  $$\text{Net Liquid Payout} = \text{Gross Distribution} - \text{TDS on Interest} - \text{TDS on Dividend}$$
* **Entity-Level Tax Rule Isolation (`data/reit_disclosures.json`):** While dividends from standard commercial REITs (Embassy, Mindspace, Brookfield India) are non-taxable, infrastructure trusts like **Anantam Highways InvIT (`ANANTAM`)** distribute taxable dividends due to underlying SPV corporate tax elections. The engine evaluates entity-level flags (`"dividend_taxable": true`) to selectively deduct dividend TDS while preserving tax-exempt status for all other trusts.
* **Verified Q2 FY27 Distribution Breakup Matrix:**
  | REIT / InvIT Symbol | Instrument Name | Declared DPU | Dividend (₹) | TDS on Div (10%) | Interest (₹) | TDS on Int (10%) | Return of Capital (₹) | Net Payout / Unit |
  |---|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
  | **EMBASSY** | Embassy Office Parks REIT | **₹7.070** | ₹0.860 *(Exempt)* | ₹0.000 | ₹0.140 | **₹0.014** | ₹6.070 | **₹7.056** |
  | **MINDSPACE** | Mindspace Business Parks REIT | **₹6.670** | ₹4.170 *(Exempt)* | ₹0.000 | ₹0.000 | ₹0.000 | ₹2.500 | **₹6.670** |
  | **BIRET** | Brookfield India Real Estate Trust | **₹5.700** | ₹1.720 *(Exempt)* | ₹0.000 | ₹1.540 | **₹0.154** | ₹2.240 *(+₹0.20 Other)* | **₹5.546** |
  | **INDUSINVIT** | Bharat Highways / Indus Infra Trust | **₹3.550** | ₹0.000 | ₹0.000 | ₹2.380 | **₹0.238** | ₹1.170 | **₹3.312** |
  | **ANANTAM** | Anantam Highways InvIT | **₹2.750** | ₹0.350 *(Taxable)* | **₹0.035** | ₹0.610 | **₹0.061** | ₹1.790 | **₹2.654** |
  | **NXST** | Nexus Select Trust REIT | **₹2.367** | ₹1.574 *(Exempt)* | ₹0.000 | ₹0.611 | **₹0.061** | ₹0.168 *(+₹0.014 Other)* | **₹2.306** |
  | **KRT** | Knowledge Realty Trust | **₹1.723** | ₹0.919 *(Exempt)* | ₹0.000 | ₹0.318 | **₹0.032** | ₹0.484 *(+₹0.002 Other)* | **₹1.691** |
  | **IRBINVIT** | IRB InvIT Fund | **₹1.625** | ₹0.000 | ₹0.000 | ₹1.475 | **₹0.148** | ₹0.150 | **₹1.477** |
  | **BAGMANE** | Bagmane Commercial REIT | **₹1.550** | ₹1.220 *(Exempt)* | ₹0.000 | ₹0.330 | **₹0.033** | ₹0.000 | **₹1.517** |
  | **INDIGRID** | India Grid Trust | *₹3.550 (BM Nov 05)* | ₹0.350 *(Exempt)* | ₹0.000 | ₹2.900 | **₹0.290** | ₹0.300 | **₹3.260** |
  | **PGINVIT** | PowerGrid Infrastructure InvIT | *₹3.000 (BM Nov 12)* | ₹0.200 *(Exempt)* | ₹0.000 | ₹2.800 | **₹0.280** | ₹0.000 | **₹2.720** |
  | **RIIT** | Raajmarg Infra Investment Trust | **₹2.430** | ₹0.000 | ₹0.000 | ₹2.420 | **₹0.242** | ₹0.000 *(+₹0.010 Other)* | **₹2.188** |
  | **CITIUSINVT** | Citius Real Estate InvIT | *₹2.000 (BM Nov 06)* | ₹0.000 | ₹0.000 | ₹1.500 | **₹0.150** | ₹0.500 | **₹1.850** |

* **Statutory Indian Taxation Framework:**
  - **Section 10(23FD) of Income Tax Act, 1961:** Provides blanket income tax exemption in the unitholder's hands for distributions received from a business trust, specifically excluding interest and specified dividend streams.
  - **Section 194LBA:** Mandates 10% withholding tax (TDS) on the interest component distributed by business trusts to resident individual unitholders.
  - **Section 115BAA Proviso (The Anantam Exception):** When an underlying Special Purpose Vehicle (SPV) elects to pay corporate income tax at the concessional rate of 22% under Section 115BAA, the dividend exemption under Section 10(23FD) ceases to apply. The dividend becomes fully taxable in the hands of unitholders, and the trust is legally obligated to deduct 10% TDS under Section 194LBA. This rule is applied strictly to **Anantam Highways InvIT (`ANANTAM`)**.
  - **Section 56(2)(xii) (Finance Act, 2023):** Governs "Return of Capital" (repayment of debt). Sums received are deemed income under *Other Sources* only if cumulative capital distributions received exceed the unitholder's original issue price / cost of acquisition:
    $$\text{Taxable ROC} = \max\left(0, \sum \text{Capital Distributions Received} - \text{Unit Cost Basis}\right)$$
    Standard quarterly ROC payments remain tax-free cost-basis reductions during initial holding years.

---

### Tier 4: Global Look-Through 360° Exposure

The **Global Look-Through** engine (`frontend/src/components/LookthroughView.jsx`, `modules/lookthrough_engine.py`) cuts through pooled investment structures to reveal true consolidated enterprise concentration across all geographies.

#### 1. Transparent Decomposition of Pooled Vehicles
* **30 Domestic Mutual Funds:** Scrapes and parses mandatory monthly SEBI portfolio disclosures across Indian Asset Management Companies (AMCs) to extract all underlying equity holdings and weights.
* **10 Domestic ETFs & 39 US/UCITS ETFs (`modules/etf_profiles.py`):** Ingests constituent breakdowns for index funds and international UCITS (e.g., S&P 500, MSCI World, Nasdaq 100, MSCI India).

#### 2. Consolidated Economic Exposure Mathematical Model
For any individual enterprise $S$ (e.g., *HDFC Bank, Reliance Industries, Microsoft, Nvidia*):
$$\text{Total Consolidated Exposure}(S) = \text{Direct Equity Value}(S) + \sum_{k=1}^{M} \left( \text{Current Value}(\text{Fund}_k) \times w_{k, S} \right)$$
Where:
* $\text{Direct Equity Value}(S)$ is direct shareholding in Zerodha, Dhan, or INDmoney.
* $\text{Current Value}(\text{Fund}_k)$ is the portfolio's current rupee valuation in Mutual Fund or ETF $k$.
* $w_{k, S}$ is the weight of security $S$ within Fund $k$ ($0 \le w_{k, S} \le 1$).

#### 3. Intelligence Features & Risk Sentinels
* **Top 25 Consolidated Holdings Matrix:** Displays total rupee value, effective portfolio percentage, and a 4-segment stacked attribution bar:
  - `% Direct Stock`
  - `% Domestic Active Mutual Funds`
  - `% Domestic ETFs`
  - `% US & UCITS ETFs`
* **Single-Stock Concentration Sentinel:** Flags any underlying corporate entity whose combined weight exceeds **5.0%** of total liquid net worth, preventing accidental concentration risk.
* **Contributing Schemes Popover:** Clicking any company row reveals an interactive popover detailing every fund holding that stock along with its specific weight contribution.

---

### Tier 5: Fund Overlap Matrix & Redundancy Scanner

The **Fund Overlap Matrix** (`frontend/src/components/OverlapView.jsx`, `modules/mf_analytics.py`) prevents "closet indexing" and eliminates portfolio bloat across active mutual funds and index trackers.

#### 1. Pairwise Min-Weight Overlap Algorithm
For any two investment funds $A$ and $B$, the portfolio overlap score is computed using the industry-standard minimum weight intersection formula:
$$\text{Overlap Score}(A, B) = \sum_{s \in A \cap B} \min\left(w_{A, s},\; w_{B, s}\right) \times 100\%$$
Where:
* $s$ represents each unique underlying security common to both funds.
* $w_{A, s}$ is the percentage allocation of stock $s$ in Fund $A$.
* $w_{B, s}$ is the percentage allocation of stock $s$ in Fund $B$.

#### 2. Heatmap & Overlap Alerts
* **Matrix Heatmap:** Interactive $N \times N$ pairwise grid color-coded by similarity intensity:
  - 🟢 **< 20%:** Complementary strategies / Low overlap.
  - 🟡 **20% – 34%:** Moderate overlap.
  - 🔴 **$\ge$ 35%:** High Overlap Alert (Triggers duplicate fee flag).
* **Shared Securities Explorer:** Detailed side-by-side inspection table displaying common holdings, fund $A$ weight vs fund $B$ weight, and absolute weight variance $|w_{A,s} - w_{B,s}|$.

#### 3. Redundancy Fee Drag Estimator
Quantifies the annual capital drag of holding overlapping active funds versus switching to low-cost passive index funds:
$$\text{Annual Fee Drag} = \sum_{\text{Pairs} \ge 35\%} \left( \text{Duplicated Capital} \times \left( \text{TER}_{\text{Active}} - \text{TER}_{\text{Nifty 50 Index}} \right) \right)$$

---

### Tier 6: AI Fund Advisory & Deep Due Diligence

The **AI Fund Advisory** system (`frontend/src/components/FundAdvisoryView.jsx`, `modules/ai/copilot.py`) delivers institutional-grade due diligence and tactical recommendations across **11 canonical asset categories**.

#### 1. Dual-Engine LLM Orchestration
* **Google Gemini 3.5 Flash (1M Token Context):** Processes complex cross-portfolio queries, multi-statement synthesis, and macro-economic correlations.
* **Groq GPT-OSS 120B (Ultra-low latency LPU):** Instantaneous streaming responses for single-fund due diligence, interactive financial queries, and quick sanity checks.

#### 2. 11 Canonical Asset Categories
The advisory suite is systematically segregated into 11 dedicated, mutually exclusive asset categories:
1. `All Global` (Comprehensive international holdings)
2. `Indian Mutual Funds` (Active domestic equity schemes)
3. `Indian ETFs` (Domestic passive equity index trackers)
4. `Commodity ETFs` (Dedicated Gold & Silver physical bullion trackers: `GOLDBEES`, `SILVERBEES`, `TATAGOLD`, `SILVERIETF`, `TATSILV`)
5. `International MF` (Domestic feeder funds investing abroad)
6. `International ETF` (Offshore equity and thematic ETFs)
7. `International REIT` (Foreign commercial real estate trusts)
8. `INDmoney US Stocks` (Direct US equities via DriveWealth/INDmoney)
9. `INDmoney UCITS` (European-domiciled UCITS ETFs via INDmoney)
10. `Paasa UCITS` (Interactive Brokers / Paasa UCITS portfolio)
11. `US Direct Stocks & UCITS` (Consolidated global dollar assets)

#### 3. Strict Virtual DOM Isolation & Categorization Guards
* **Category-Scoped React Keys:** To eliminate Virtual DOM key collisions and recycled card states across tab switches, every advisory card is assigned a strictly scoped key:
  ```jsx
  key={`fund-card-${fund.category_type}-${fundKey}-${idx}`}
  ```
* **Negative Exclusion Filters:** Rigorous category isolation prevents foreign UCITS (e.g., `Xtrackers MSCI Africa Top 50 Swap UCITS ETF` / `LSE~XMAF`) and Commodity ETFs from polluting domestic Indian equity or mutual fund tabs:
  ```python
  # modules/analytics/etf_profiles.py & frontend filtering
  if is_commodity_etf(symbol) and current_tab != "Commodity ETFs":
      exclude()
  if is_ucits_or_foreign(symbol) and current_tab in ["Indian Mutual Funds", "Indian ETFs"]:
      exclude()
  ```

#### 4. Authentic Top 20 Underlying Securities & Fact Sheet TER Badges
* **Top 20 Underlying Holdings Table:** Sourced directly from monthly AMC disclosures and ETF index portfolios, displaying ticker, company name, and exact portfolio weighting percentage.
* **Live Verified Expense Ratio (TER):** Displays active vs direct Total Expense Ratio badges to monitor distributor commission drag and index tracking efficiency.

#### 5. Actionable Investment Verdicts & Rationale Structure
Every fund undergoes an algorithmic and AI-driven assessment resulting in one of four unambiguous investment verdicts:
* 🟢 **BUY MORE / ACCUMULATE:** High conviction, superior alpha, favorable valuation, low expense ratio.
* 🔵 **HOLD & CONTINUE SIP:** Stable performance, thesis intact, aligned with long-term asset allocation.
* 🟡 **TRIM / PARTIAL EXIT:** Stretched valuation, rising tracking error, manager departure, or excessive category overlap.
* 🔴 **SELL / REALLOCATE:** Consistent underperformance against benchmark, fundamental thesis broken, or redundant fee drag.

Each verdict is structured with four standardized due diligence pillars:
1. **Core Investment Thesis:** Why this vehicle was selected and its role in the portfolio.
2. **Key Tailwinds & Catalysts:** Structural growth drivers, earnings momentum, and macroeconomic support.
3. **Primary Risks & Headwinds:** Downside factors, interest rate sensitivity, currency exposure, or valuation risk.
4. **Actionable Recommendation:** Specific instructions on SIP sizing, allocation caps, or reallocation alternatives.

#### 6. Asset-Class Tailored Prompt Engineering
The Copilot adjusts its evaluation framework dynamically based on asset classification:
* **Equities & Stocks:** Economic moats, Return on Equity (ROE), Return on Capital Employed (ROCE), debt-to-equity leverage, and operating margins.
* **REITs & InvITs:** Weighted Average Lease Expiry (WALE), Net Distributable Cash Flow (NDCF) payout yield, tenant credit ratings, and debt refinancing profiles.
* **Sovereign Gold Bonds:** RBI sovereign guarantee, coupon accrual schedules, and capital gains tax exemption upon maturity.
* **UCITS & US ETFs:** Tax treaty efficiency (15% US withholding tax for Irish-domiciled UCITS vs 25-30% direct US withholding), currency risk (USD/INR, EUR/USD), and tracking error against benchmark indices.

---

### Tier 7: End-User Display Scaling & Responsive Text Sizing Engine

To provide comfortable readability across varying screen sizes, resolutions, and user vision preferences without compromising dense financial table layouts, the platform features an end-user controlled **Text Scaling Engine** (`frontend/src/index.css`, `frontend/src/components/Navbar.jsx`, `frontend/src/App.jsx`).

#### 1. Why Naive Class Hardcoding Fails
Directly substituting Tailwind font classes (e.g., swapping `text-xs` for `text-base` in table markup) breaks optical density in financial dashboards:
* Cells overflow horizontally, causing column misalignment and awkward line wrapping.
* Padding and icon sizes remain static while text expands, creating visual clutter.
* Destroys data density on smaller laptop screens while underutilizing high-resolution displays.

#### 2. Root-Level Harmonic `rem` Scaling Architecture
Because Tailwind CSS derives all standard typography classes (`text-xs`, `text-sm`, `text-base`, `text-lg`, `text-xl`) from relative root units (`rem`), modifying the root `html` font size scales every text element, icon gap, and cell padding in exact proportional harmony:

$$\text{Rendered Size (px)} = \text{Root Font Size} \times \text{Class rem Value}$$

The platform implements 3 curated scaling presets:
| Scale Preset | Root Font Size | Scaling Factor | Target Use Case & Readability |
|---|:---:|:---:|---|
| **Normal** | `16.0px` | **100% (Baseline)** | Default compact density; ideal for multi-column comparison on desktop monitors. |
| **Medium** | `18.0px` | **112% (+12.5%)** | Comfortable reading mode; enlarges text while preserving table column alignment. |
| **Large** | `19.2px` | **120% (+20.0%)** | High visibility & legibility; ideal for 4K / high-DPI displays or relaxed viewing. |

#### 3. Arbitrary Fixed-Pixel Tailwind Overrides
Tailwind compiles arbitrary pixel classes (such as `text-[9px]`, `text-[10px]`, `text-[11px]` used in status badges and timestamps) to fixed `px` values that do not naturally scale with root `rem`. The stylesheet in `frontend/src/index.css` applies scoped overrides under scaling classes:
```css
/* Medium (+12.5%) */
html.scale-comfortable { font-size: 18px; }
html.scale-comfortable [class*="text-[9px]"]  { font-size: 0.65rem !important; /* ~11.7px */ }
html.scale-comfortable [class*="text-[10px]"] { font-size: 0.72rem !important; /* ~13.0px */ }
html.scale-comfortable [class*="text-[11px]"] { font-size: 0.78rem !important; /* ~14.0px */ }

/* Large (+20.0%) */
html.scale-large { font-size: 19.2px; }
html.scale-large [class*="text-[9px]"]  { font-size: 0.69rem !important; /* ~13.2px */ }
html.scale-large [class*="text-[10px]"] { font-size: 0.75rem !important; /* ~14.4px */ }
html.scale-large [class*="text-[11px]"] { font-size: 0.82rem !important; /* ~15.7px */ }
```

#### 4. Top Navbar Control & Browser Persistence
* **Navbar `Aa Size` Dropdown:** Positioned in the header navigation bar right beside the Themes picker. Features an animated dropdown displaying current scale percentage, descriptive badges, and active checkmarks.
* **LocalStorage Persistence:** The user's selection is stored under `portfolio_text_scale` in browser `localStorage`, ensuring preferences persist seamlessly across browser tabs, sessions, and reloads.

---

## 🔌 Complete REST API Endpoints Specification

The platform exposes a high-performance REST backend powered by **FastAPI** (`api.py`):

| Method | Endpoint Route | Access Gate | Description & Parameters |
|:---:|---|:---:|---|
| `GET` | `/api/health` | Public | System health check, active LLM status (Gemini 3.5 Flash & Groq LPU), and runtime stats. |
| `GET` | `/api/auth/config` | Public | Returns public Google OAuth client ID and 2FA configuration status. |
| `POST` | `/api/auth/google` | Public | Validates Google OAuth `id_token` against email whitelist; issues intermediate `pre_auth_token`. |
| `POST` | `/api/auth/totp/verify` | Public | Verifies 6-digit RFC 6238 Authenticator TOTP code; issues verified session JWT. |
| `POST` | `/api/auth/backup/verify` | Public | Verifies single-use emergency backup code; issues verified session JWT. |
| `GET` | `/api/auth/me` | JWT Session | Validates active session token and returns user profile, tenant ID, role, `is_platform_admin`, and authorized member scopes. |
| `POST` / `GET` | `/api/admin/invitations` | Platform Admin | Issues or lists `new_tenant` platform invitations to onboard new isolated households (`INVITE_ONLY` gate). |
| `POST` / `GET` | `/api/tenant/invitations` | Tenant Admin | Issues or lists `join_tenant` member invitations with `role` and `allowed_member_ids` scoping. |
| `DELETE` | `/api/invitations/{invite_id}` | Admin JWT | Revokes an active invitation within the caller's tenant (or any invitation for Platform Admins). |
| `GET` | `/api/tenant/context` | JWT Session | Returns current tenant metadata, `portfolio_members`, masked `broker_connections`, and masked BYOK `ai_config`. |
| `GET` / `POST` / `PUT` / `DELETE` | `/api/tenant/members` | JWT / Tenant Admin | Manages household `PortfolioMember` records (`display_name`, `match_aliases`, `relationship_tag`, `is_default`). |
| `GET` / `POST` / `DELETE` | `/api/tenant/connections` | Tenant Admin | Manages Fernet-encrypted `BrokerConnection` credentials (`DHAN`, `ZERODHA`, `CAMS_IMAP`, `PAASA`, etc.) with masked API responses. |
| `GET` / `PUT` | `/api/tenant/ai-config` | Tenant Admin | Configures per-tenant BYOK Gemini / Groq API keys, model IDs, and provider routing (`tenant_ai_configs`). |
| `GET` | `/api/portfolio` | JWT Session | Consolidates all holdings across tenant connectors. Supports `?force=true` and `?member=<name>`. |
| `POST` | `/api/portfolio/refresh` | JWT Session | Triggers on-demand synchronization sweep across all broker, AMFI NAV, and statement sources. |
| `POST` | `/api/portfolio/refresh-quotes` | Public | Fast dedicated live quote refresh for US stocks, UCITS ETFs, Paasa IBKR, and AMFI NAVs. |
| `GET` | `/api/tax/harvesting-summary` | JWT Session | Per-PAN FY capital gains, FIFO open lots, STCG deferral alerts, and Sec 112A harvesting summary. |
| `GET` | `/api/history/performance` | JWT Session | **Performance Analytics:** Returns TWR curves, PME What-If SIP values, Drawdown, Sharpe/Beta, FY heatmap, and Policy Blend attribution. |
| `POST` | `/api/history/snapshot` | Admin JWT | Records an immediate intraday/EOD valuation snapshot into `portfolio_history.db`. |
| `POST` | `/api/history/backfill` | Admin JWT | Replays tradebooks, CAMS, NPS, EPF, PPF & SGB ledgers to rebuild daily historical net worth. |
| `GET` / `PUT` | `/api/planner/targets` | JWT Session | Retrieves or persists household/member 8-category target allocation weights (`SYNC_POLICY_BLEND`, etc.). |
| `POST` | `/api/planner/rebalance` | JWT Session | Computes liquidity-tiered drift, SIP redirects, NPS switches, and ranked FIFO tax-minimized sell actions. |
| `GET` / `PUT` | `/api/planner/fire-config` | JWT Session | Retrieves or saves FIRE / firing-age scenarios, passive defaults, and lump-sum milestones. |
| `POST` | `/api/planner/fire-simulate` | JWT Session | Runs deterministic bridge, 500-run Monte Carlo fan, stress tests, 24M monthly calendar schedule, yearly roadmap, and sell ladder. |
| `GET` | `/api/market/indices` | Public | **Global Markets Ticker:** Returns live quotes, 1D rupee/percentage changes, and benchmark statuses across 25 global indices. |
| `GET` | `/api/holding/transactions` | JWT Session | Retrieves purchase tax lots, FIFO capital gains, and tradebook execution dates for a security (`?symbol=...`). |
| `POST` | `/api/upload/cas` | JWT Session | Ingests and decrypts newly uploaded CAMS / KFintech Consolidated Account Statement (eCAS) PDFs. |
| `GET` | `/api/proxy/pdf` | Whitelisted | **Streaming PDF Proxy:** Streams primary exchange PDFs and corporate decks with Chrome 120 TLS fingerprint and SHA-256 disk caching (`?url=<encoded_url>`). |
| `GET` | `/api/results/tracker` | JWT Session | **Quarterly Results Engine:** Multi-quarter revenue, PAT, OPM, EPS, DPU, YoY/QoQ growth, and categorized documents collection (`?force=true`). |
| `GET` | `/api/calendar` | JWT Session | **Cash Flow & Catalysts:** 45-day liquidity inflows, monthly SIP schedule, net delta, and REIT/InvIT breakup matrix. |
| `GET` | `/api/lookthrough` | JWT Session | **Global Look-Through:** Economic enterprise exposures decomposed across direct stocks, MFs, and global ETFs (`?force=true`). |
| `GET` | `/api/mf-overlap` | JWT Session | **Fund Overlap Matrix:** Pairwise min-weight overlap scores, shared securities inspector, and fee drag calculator. |
| `GET` | `/api/reit/payouts` | JWT Session | Returns historical and projected REIT & InvIT distribution ledger with 4-way DPU breakups. |
| `POST` | `/api/reit/auto-resolve` | JWT Session | Triggers autonomous Groq LPU pipeline to harvest BSE/NSE disclosures and resolve scheduled meetings. |
| `GET` | `/api/kite/token-status` | JWT Session | Returns Zerodha Kite Connect Personal API token validity, user profile, and expiration countdown. |
| `POST` | `/api/kite/auto-login` | JWT Session | Headless Playwright script that automates Zerodha login, password, and TOTP submission. |
| `GET` | `/api/dhan/token-status` | JWT Session | Checks DhanHQ API v2 access token validity across tenant member client accounts. |
| `POST` | `/api/dhan/renew` | JWT Session | Auto-renews daily DhanHQ trading tokens via Fernet-encrypted credentials stored in PostgreSQL `broker_connections`. |
| `GET` | `/api/insurance/details`| JWT Session | Returns policy parameters, surrender values, and daily accruals from `manual_assets`. |
| `GET` | `/api/cash/details` | JWT Session | Liquid bank savings balances, forward daily interest projections, and historical notes. |
| `POST` | `/api/cash/update` | JWT Session | Updates liquid savings balance in PostgreSQL `manual_assets` and appends `manual_balance_audit`. |
| `GET` | `/api/gratuity/details`| JWT Session | Employer Gratuity benefit valuation and statutory entitlement cap from `manual_assets`. |
| `POST` | `/api/gratuity/update` | JWT Session | Updates statutory gratuity parameters in PostgreSQL `manual_assets` and appends `manual_balance_audit`. |
| `GET` | `/api/ppf/details` | JWT Session | SBI Public Provident Fund passbook ledgers across family members with 7.1% interest engine. |
| `GET` | `/api/epf/details` | JWT Session | Employees' Provident Fund historical ledger with pre/post-2021 tax separation. |
| `GET` | `/api/superannuation/details` | JWT Session | Superannuation Fund Trust ledger and gap reconstruction. |
| `GET` | `/api/indmoney/details`| JWT Session | US direct equity holdings (DriveWealth / Alpaca) with live USD/INR exchange rates. |
| `POST` | `/api/indmoney/update-summary` | JWT Session | Updates INDmoney summary snapshot metadata cleanly on disk. |
| `POST` | `/api/indmoney/upload` | JWT Session | Ingests updated INDmoney order book Excel spreadsheets. |
| `GET` | `/api/paasa/details` | JWT Session | Paasa / Interactive Brokers (IBKR) Flex Query statement status, wallet cash, and parsed UCITS positions. |
| `POST` | `/api/paasa/sync` | JWT Session | Explicitly triggers live sync for Paasa (IBKR Flex), forces quote refresh, and busts portfolio cache (`?force=true`). |
| `POST` | `/api/upload-statement` | JWT Session | Dynamic statement ingestion with auto-routing for NPS eCAS PDFs, CAMS/KFintech statements, and contract notes. |
| `GET` | `/api/copilot/models` | Public | Lists active LLM models (`gemini-3.5-flash`, `openai/gpt-oss-120b`) and operational telemetry. |
| `POST` | `/api/copilot/analyze-fund` | JWT Session | Institutional-grade deep AI due diligence, vehicle classification, and buy/hold/sell advisory for an individual mutual fund / ETF. |
| `POST` | `/api/copilot/analyze-document` | JWT Session | **AI Document Copilot:** Deep institutional due diligence on PDF filings using Gemini multimodal or Groq LPUs with DPU breakdown, growth tables, and interactive Q&A. |
| `POST` | `/api/copilot/chat` | JWT Session | Context-grounded portfolio intelligence query streaming natural language analysis (with historical & FIRE/rebalance grounding). |

---

## 🛠️ Operational Runbook & Server Maintenance

### 1. Development & Local Testing
* **Working Directory:** `<repo-root>/`
* **Python Virtualenv:** `.venv/bin/python3`
* **Building the React Frontend:**
  ```bash
  cd frontend
  npm run build
  ```
  *Compiles assets into `frontend/dist/` (sub-second Rollup / Vite compilation).*
* **Running Database Migrations & Demo Seeder:**
  ```bash
  alembic upgrade head
  python scripts/seed_demo_tenant.py
  ```
* **Restarting the FastAPI Backend:**
  ```bash
  bash scripts/restart_server.sh
  ```
  *Gracefully terminates existing uvicorn instances and launches uvicorn on port `8000` with host `0.0.0.0`.*
* **Verifying Server Health & Logs:**
  ```bash
  curl -s http://localhost:8000/api/health
  tail -f /tmp/uvicorn.log
  ```
* **Running Automated Test Suites (`tests/`):**
  ```bash
  pytest -q
  ```

### 2. Multi-Tenant Invites & BYOK Onboarding
* **Bootstrap Admin:** First user matching `BOOTSTRAP_ADMIN_EMAIL` (set in `.env`) becomes Platform Admin (`is_platform_admin=true`).
* **Invite-Only Onboarding:** Platform Admins issue **Tenant Creation Invites** for new households; Tenant Admins issue **Household Member Invites** scoped to specific `PortfolioMember` scopes.
* **Bring Your Own Keys (BYOK):** Tenants configure encrypted per-household Gemini / Groq API keys, broker OAuth credentials, and manual asset baselines inside the **Settings → Vault** modal.

### 3. PDF Cache Management (`data/pdf_cache/`)
* In-app document previews store downloaded exchange filings in `data/pdf_cache/<sha256>.pdf`.
* To clear or purge cached PDF documents:
  ```bash
  rm -rf data/pdf_cache/*.pdf
  ```
  *(The streaming proxy will automatically re-fetch fresh documents from primary sources on next request).*

---

## 🛡️ Zero-Trust Security & Multi-Factor Authentication (2FA)

### 1. Multi-Tier Authentication Gate
* **Tier 1 — Google OAuth 2.0 + Invite-Only Gate:** Validates user identity against Google's OAuth servers. When `INVITE_ONLY=true`, only `BOOTSTRAP_ADMIN_EMAIL`, existing active `User` records, or valid signed invite tokens (`?invite=...`) are allowed to register and sign in.
* **Tier 2 — RFC 6238 TOTP (Time-based One-Time Password):** Users must verify a 6-digit TOTP token generated by Google Authenticator or Microsoft Authenticator before a session token is issued.
* **Tier 3 — Emergency Backup Codes:** 8 cryptographically hashed emergency codes stored in `data/auth.db` allow emergency login if the primary authenticator device is lost.

### 2. Total DOM Isolation for Unauthenticated Visitors
To prevent data leakage on public domains:
* If a visitor is unauthenticated, `App.jsx` returns early with an opaque `bg-slate-950` backdrop rendering **only** `<AuthModal />`.
* The top navigation bar, broker client IDs, broker balance inspector modals, and portfolio holdings are completely excluded from the Document Object Model (DOM), preventing DOM inspection attacks by non-logged-in users.

---
## 🔒 Security & Privacy

* **Sensitive Tokens & Secrets:** Never committed to git. `.env`, personal `data/*` statements, cached auth tokens, and `tenant_data/` are strictly excluded via `.gitignore`. Broker secrets and BYOK AI keys are encrypted with Fernet at rest inside PostgreSQL (`AUTH_ENCRYPTION_KEY`).
* **Tenant Isolation:** Every database model and API query is scoped by `tenant_id`, and filesystem paths are resolved strictly under `$DATA_DIR/tenants/<tenant_id>/`.

---

## 📄 License
MIT License — Open-Source Multi-Tenant Portfolio Aggregator & Analytics Platform.
