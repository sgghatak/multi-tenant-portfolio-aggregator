# 🚀 genai-dynamic-portfolio-aggregator: Architecture & Roadmap

An autonomous ingestion, normalization, and GenAI-powered portfolio intelligence platform designed to dynamically pull live holdings, positions, and valuations across Indian brokerages (Kite, Dhan, 5paisa), mutual fund RTAs (CAMS, KFintech), and US stock custodians (INDmoney).

---

## 🧠 Future GenAI Integration Possibilities & Use Cases

Designing the system with a unified canonical schema enables plug-and-play GenAI capabilities later:

### 1. 💬 Conversational Portfolio Copilot (Text-to-Portfolio Querying)
* **Natural Language Queries**: Ask questions directly via Telegram, Discord, or Web UI:
  * *"What is my total exposure to US semiconductors across INDmoney, Zerodha ETFs, and my mutual funds?"*
  * *"Which broker holds my largest unrealized loss, and what is the holding period for tax purposes?"*
  * *"How much cashflow/dividends can I expect across Dhan and 5paisa this month?"*
* **Gemini Tool/Function Calling**: The LLM queries the local DuckDB/SQLite holdings database using auto-generated structured filters without exposing full sensitive raw data.

### 2. 🔍 "Look-Through" Concentration & Overlap Discovery
* **Hidden Overlap Detection**: When you own direct stocks in Dhan/Kite and active Mutual Funds in CAMS/KFintech, retail investors rarely see total exposure to individual companies.
* GenAI resolves mutual fund constituent holdings (via AMFI/fund factsheets) and computes your **true aggregate underlying company exposure** (e.g., *"Alert: You have 14.2% total net worth in HDFC Bank across direct shares, Large Cap MF, and Banking ETF"*).

### 3. 📰 Holdings-Aware Real-Time News & Earnings Intelligence (RAG)
* Instead of generic market news, GenAI grounds its research in your exact multi-broker holdings.
* **Autonomous Earnings Summaries**: Summarizes quarterly earnings reports, SEC 10-Q filings (for US stocks), and SEBI filings for companies you own.
* Answers questions like: *"Why did my US portfolio drop 3% yesterday?"* by analyzing market moves against your specific positions (e.g., SOXL chip export restrictions).

### 4. ⚖️ Smart Tax-Loss Harvesting & Rebalancing Advisor
* Evaluates Short Term Capital Gains (STCG) vs. Long Term Capital Gains (LTCG) across all brokers before fiscal year-end.
* Recommends tax-loss harvesting opportunities (selling loss-making positions to offset gains within regulatory limits).
* Generates target rebalancing plans when equity/debt/gold asset weights drift away from your target asset allocation.

### 5. 📄 Multimodal Statement Parsing (Gemini Vision)
* Eliminates fragile, brittle regex code for parsing CAMS/KFintech CAS PDFs or INDmoney statements.
* Multimodal Gemini directly reads complex financial PDFs or contract notes and outputs structured JSON holding records with near 100% accuracy.

---

## 1. Source Connectivity Matrix & Feasibility Assessment

| Provider | Asset Types | Integration Method | Cost / Auth Model | Ingestion Reliability |
| :--- | :--- | :--- | :--- | :--- |
| **Dhan** | Equities, ETFs | **Official DhanHQ REST API v2** (`/holdings`) | **Free** (Permanent/Daily token via Dhan Developer portal) | 🟢 **Native & Stable** (Direct official JSON response) |
| **Zerodha Kite** | Equities, ETFs, Sovereign Gold Bonds | **Free Kite Web Session Engine** (`/oms/portfolio/holdings`) | **100% Free** (No ₹2000/mo KiteConnect subscription; uses `enctoken` or automated TOTP login) | 🟢 **Free & Direct** (Extracts live holdings, LTP, and average costs) |
| **CAMS / KFintech** | Indian Mutual Funds (All AMCs) | **Automated CAS Parser Engine** (`casparser` / `pdfplumber`) | **Free** (Direct email / folder ingestion of eCAS password-protected PDFs) | 🟢 **Free & Comprehensive** (Captures all folios, units, and NAVs) |
| **INDmoney** | US Stocks & Fractional Shares | **Custodian Statement Ingestion** / DriveWealth Parser | **Free** (Automated statement ingestion from notifications) | 🟢 **Free & Direct** (Captures US tickers, USD values & shares) |

---

## 2. High-Level System Architecture

```mermaid
flowchart TD
    subgraph SOURCELAYER["1. Ingestion Connectors"]
        KITE["KiteConnect Adapter<br/>(Zerodha)"]
        DHAN["DhanHQ Adapter<br/>(Dhan)"]
        PAISA["5paisa Adapter<br/>(5paisa)"]
        RTA["CAS / MFCentral Parser<br/>(CAMS & KFintech)"]
        IND["DriveWealth / Statement Parser<br/>(INDmoney US Stocks)"]
    end

    subgraph AUTHLAYER["2. Credential & Session Vault"]
        VAULT["Secret Manager / .env<br/>• API Keys & Secrets<br/>• TOTP Seeds (pyotp)<br/>• Statement Passwords (AES-256)"]
    end

    subgraph NORM["3. Normalization Engine"]
        SCHEMA["Canonical Asset Schema Mapper<br/>• Symbol / ISIN resolution<br/>• Multi-currency conversion (USD -> INR)<br/>• Quantity, Avg Cost, LTP, Valuation"]
    end

    subgraph STORAGE["4. Unified Data Store"]
        DB[("PostgreSQL / DuckDB / Local JSON Store<br/>• Raw snapshots<br/>• Aggregated holdings<br/>• Cashflows & XIRR")]
    end

    subgraph OUTPUT["5. Distribution & Consumption Layer"]
        GSHEET["Google Sheets Dashboard"]
        TG_BOT["Telegram Assistant Daemon"]
        REST_API["FastAPI Local Service"]
    end

    VAULT -.-> KITE
    VAULT -.-> DHAN
    VAULT -.-> PAISA
    VAULT -.-> RTA
    VAULT -.-> IND

    KITE --> SCHEMA
    DHAN --> SCHEMA
    PAISA --> SCHEMA
    RTA --> SCHEMA
    IND --> SCHEMA

    SCHEMA --> DB
    DB --> GSHEET
    DB --> TG_BOT
    DB --> REST_API
```

---

## 3. Canonical Unified Data Model

Regardless of whether an asset is an Indian stock from Dhan, a US tech stock from INDmoney, or a mutual fund from CAMS, every holding gets standardized into a canonical object:

```json
{
  "holding_id": "DHAN:INFY:INE009A01021",
  "source": "DHAN",
  "source_account": "Family_1",
  "asset_class": "EQUITY",
  "symbol": "INFY",
  "isin": "INE009A01021",
  "name": "Infosys Ltd",
  "quantity": 50.0,
  "average_price": 1420.50,
  "currency": "INR",
  "current_price": 1895.00,
  "invested_value": 71025.00,
  "current_value": 94750.00,
  "unrealized_pnl": 23725.00,
  "pnl_percentage": 33.40,
  "forex_rate": 1.0,
  "current_value_inr": 94750.00,
  "last_synced_at": "2026-10-18T21:20:00Z"
}
```

---

## 4. Module-by-Module Implementation Blueprint

### `modules/connectors/`
* **`kite_connector.py`**:
  * Uses `kiteconnect.KiteConnect`.
  * Generates login session automatically using API Key, Secret, User ID, Password, and TOTP seed (`pyotp.TOTP`).
  * Fetches `kite.holdings()` and converts into canonical schema.
* **`dhan_connector.py`**:
  * Calls DhanHQ v2 `/holdings` endpoint using `client_id` and permanent access token.
  * Direct JSON transformation.
* **`five_paisa_connector.py`**:
  * Uses `py5paisa.FivePaisaClient`.
  * Performs TOTP-based authentication and pulls `client.holdings()`.
* **`cams_kfintech_connector.py`**:
  * Handles periodic CAMS Consolidated Account Statement (CAS).
  * Automatically fetches statement from dedicated Gmail inbox or local folder.
  * Decrypts password-protected PDF using PAN/DOB and extracts fund name, folio, units, and NAV using tabular PDF parsing (`pdfplumber` / `casparser`).
* **`indmoney_connector.py`**:
  * Ingestion strategy:
    * **Option A**: Direct DriveWealth API integration (INDmoney executes US trades through DriveWealth LLC).
    * **Option B**: Automated daily/monthly statement email parser from INDmoney notifications.

### `modules/aggregator.py`
* Merges overlapping assets (e.g., if you own `INFY` across both Zerodha and Dhan, it computes the consolidated units and blended average cost).
* Classifies assets into clean allocation categories (Indian Large-Cap, Mid-Cap, Small-Cap, US Tech, Mutual Funds, Cash/Debt).

### `modules/sync_manager.py`
* Orchestrates parallel synchronization using `asyncio` or ThreadPool to fetch all brokers concurrently in under 5 seconds.
* Implements robust retry policies, rate limit handling, and credential expiry warnings.

---

## 5. Security & Credential Hygiene

> [!IMPORTANT]
> **Zero Plaintext Credentials in Repositories:**
> 1. All broker API keys, client IDs, secrets, and TOTP seeds are stored in `.env.secrets` (git-ignored) or encrypted local keystores.
> 2. PDF statement passwords (PAN / DOB) are never logged or stored in unencrypted plain text.
> 3. Read-only permissions: Broker API tokens are configured with strictly **read-only / portfolio permissions** (no trading / order-placement privileges).

---

## 6. Phased Execution Roadmap

```mermaid
flowchart LR
    P1["Phase 1: Foundation<br/>• Project skeleton<br/>• DhanHQ & 5paisa APIs"]
    P2["Phase 2: Kite & Security<br/>• KiteConnect auto-TOTP<br/>• Secret Vault & Normalizer"]
    P3["Phase 3: CAMS & INDmoney<br/>• CAS statement parser<br/>• INDmoney / DriveWealth ingestion"]
    P4["Phase 4: Synthesis & Output<br/>• Unified portfolio engine<br/>• Telegram alerts & Dashboard"]

    P1 --> P2 --> P3 --> P4
```

1. **Phase 1 (Direct Broker APIs)**:
   * Scaffold new standalone repository / directory: `C:\Users\sggha\.gemini\antigravity\scratch\dynamic-portfolio-aggregator`.
   * Implement **DhanHQ** and **5paisa** direct APIs (fastest to set up and verify).
2. **Phase 2 (Zerodha Kite & Unified Schema)**:
   * Implement **Zerodha KiteConnect** automated TOTP handshake.
   * Build the canonical holding normalizer and duplicate merger.
3. **Phase 3 (Mutual Funds & US Stocks)**:
   * Implement CAMS/KFintech CAS parsing engine (using `casparser` library to parse eCAS PDFs automatically).
   * Implement INDmoney statement/DriveWealth connector for US stocks.
4. **Phase 4 (Reporting & Integration)**:
   * Connect to Google Sheets or SQLite/DuckDB.
   * Provide a Telegram bot or web dashboard to query holdings on demand.
