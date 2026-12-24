# 📊 Implementation Plan: Quarterly Results & Earnings Tracker

## Executive Summary
This proposal plans a dedicated top-level navigation tab **"Quarterly Results"** (positioned immediately after **Holdings Overview**) to track newly announced and historical quarterly financial performances for all **Indian Stocks, REITs, and InvITs** in the portfolio.

---

## 1. Data Source Strategy: Screener.in vs. BSE India

| Capability | Screener.in | BSE India (bseindia.com) | Recommended Synthesis |
| :--- | :--- | :--- | :--- |
| **Historical Quarters** | **Best-in-Class**: Normalized table of 8–12 consecutive quarters (Revenue, Operating Margin %, PAT, EPS, DPU). | Harder to parse; stored as discrete PDF/XBRL filings across quarters. | **Use Screener for historical multi-quarter series & normalized trends**. |
| **Real-time Declaration Notice** | 15–30 min delay after exchange filing. | **Instant**: BSE Corporate Announcements API / feed publishes within seconds of board meeting conclusion. | **Use BSE for real-time announcement triggers and result date stamps**. |
| **Data Normalization** | High: Consistent format across standalone and consolidated numbers. | Raw: Formatting varies across issuers, especially between REITs and operating companies. | **Screener cleans up accounting line-item naming discrepancies**. |
| **REITs & InvITs Specifics** | Dedicated tracking for Net Property Income (NPI), NDCF, and Distribution per unit (DPU). | Files full Unaudited/Audited Financials PDF. | Screener provides clean revenue & PAT numbers; our existing REIT auto-resolver extracts DPU & NDCF. |

> [!TIP]
> **Hybrid Architecture**:
> 1. **BSE India**: Acts as the fast-signal event detector (knows the exact day/time results are submitted).
> 2. **Screener.in**: Acts as the deep financial data warehouse (provides multi-quarter historical tables: Sales, Operating Profit, PAT, EPS, and YoY/QoQ calculations with zero manual parsing).

---

## 2. Target UI / UX Layout

### A. Navigation Placement
In [`Navbar.jsx`](../frontend/src/components/Navbar.jsx), insert right after **Holdings Overview**:
```
[ 📊 Holdings Overview (197) ]  👉  [ 📑 Quarterly Results (New) ]  [ 📅 Cash Flow & Catalysts ]  ...
```

### B. View Layout & Controls
1. **Header KPI Strip**:
   - **Declared This Quarter**: `X / Y companies (Z%)`
   - **Weighted Portfolio Sales Growth (YoY)**: `+XX.X%`
   - **Weighted Portfolio Profit Growth (YoY)**: `+YY.Y%`
   - **Upcoming Results This Week**: Count & date tags
2. **Filter & Grouping Bar**:
   - Asset Filter: `All (Active Holdings)` | `Stocks Only` | `REITs & InvITs`
   - Sector / Market Cap filter: `Large Cap` | `Mid Cap` | `Small Cap`
   - Status: `Declared (Current Q)` | `Pending / Scheduled`
3. **Interactive Multi-Quarter Results Table**:
   - Columns:
     - **Company / Asset**: Symbol, Logo/Icon, Weight in Portfolio (₹ and %)
     - **Result Date & Status**: E.g., `Declared (28 Oct)` or `Scheduled (05 Nov)`
     - **Revenue / Sales (₹ Cr)**: Latest Q | Previous Q (QoQ %) | Same Q Last Year (YoY %)
     - **Operating Profit Margin (OPM %)**: Latest Q vs. Previous Q
     - **Net Profit / PAT (₹ Cr)**: Latest Q | YoY Growth % (Green/Red pills)
     - **EPS / DPU (₹)**: Current Quarter vs Prior Quarters
     - **AI Earnings Spark**: 1-sentence Groq/Gemini summary (e.g., *"Robust margin expansion led by commercial occupancy gains"*).
     - **Expandable History Drawer**: Clicking a row slides down the full 8-quarter financial trend with mini sparkline charts.

---

## 3. Backend Architecture & Caching

```mermaid
flowchart TD
    A["Portfolio Engine (Active Indian Equities, REITs, InvITs)"] --> B["Results Ingestion Engine (modules/earnings_tracker.py)"]
    B --> C["Screener Crawler (curl_cffi chrome120)"]
    B --> D["BSE Corporate Action / Announcement API"]
    C --> E["Extracts Normalized Historical Quarters (Sales, PAT, EPS, OPM)"]
    D --> F["Captures Exact Release Timestamps & Outcome PDFs"]
    E & F --> G["AI Synthesis (Groq LPU / Gemini 2.5 Flash)"]
    G --> H["Local Cache (data/cache/quarterly_results.json)"]
    H --> I["FastAPI Endpoint (/api/results/tracker)"]
    I --> J["Frontend: QuarterlyResultsView.jsx"]
```

### Proposed Canonical Schema:
```json
{
  "symbol": "MINDSPACE",
  "name": "Mindspace Business Parks REIT",
  "asset_type": "REIT",
  "portfolio_weight_pct": 3.42,
  "shares": 1500,
  "current_quarter": "Q2 FY25 (Sep 2024)",
  "status": "DECLARED",
  "declared_date": "2026-10-28",
  "latest_metrics": {
    "revenue_cr": 648.2,
    "revenue_yoy_pct": 14.2,
    "pat_cr": 142.5,
    "pat_yoy_pct": 8.7,
    "opm_pct": 71.4,
    "dpu": 6.67
  },
  "quarterly_history": [
    {"quarter": "Sep 2024", "sales": 648.2, "pat": 142.5, "opm": 71.4, "dpu": 6.67},
    {"quarter": "Jun 2024", "sales": 612.4, "pat": 135.1, "opm": 70.8, "dpu": 6.45},
    {"quarter": "Mar 2024", "sales": 598.0, "pat": 128.9, "opm": 69.5, "dpu": 6.30},
    {"quarter": "Dec 2023", "sales": 574.5, "pat": 121.2, "opm": 68.2, "dpu": 6.15}
  ],
  "ai_takeaway": "Steady NOI growth driven by strong re-leasing spreads and 91% committed occupancy."
}
```

---

## 4. Implementation Steps (When Approved)

1. **Backend Collector (`modules/connectors/results_harvester.py`)**:
   - Harvests the `#quarters` table from Screener for all Indian stocks and REIT/InvIT symbols present in Zerodha & Dhan holdings.
   - Enriches with BSE outcome timestamps.
   - Computes YoY and QoQ variances automatically.
2. **Cache & Background Sync**:
   - Cache results in `data/cache/quarterly_results.json` with a 12-hour TTL (or force refresh on demand).
3. **API Endpoint (`/api/results/tracker`)**:
   - Serves normalized data to frontend with optional filtering by asset type and status.
4. **Frontend View Component (`QuarterlyResultsView.jsx`)**:
   - Builds responsive, modern data table with color-coded variance indicators, sorting, search, and export capabilities.
5. **Navbar Integration**:
   - Mounts the new tab immediately following `Holdings Overview`.
