# 🎯 Comprehensive Architecture Plan: Portfolio Calendar & 360° Grounded GenAI Copilot

This document outlines the detailed architecture, data pipelines, and UI implementation plan for the two core capstone deliverables:
* **Deliverable 3:** Complete Cash Dividend, Distribution & Earnings Calendar
* **Deliverable 4:** GenAI Copilot Grounded in the Complete 360° Global Dataset

---

## 🏛️ System Architecture Overview

```mermaid
flowchart TD
    subgraph DataSources ["📡 Sourcing Layer (Zero Paid APIs)"]
        S1["BSE India Corporate Filings & Result Calendar"]
        S2["Screener.in (Historical Payouts & DPU History)"]
        S3["yfinance (US Dividends & Earnings Dates)"]
        S4["RBI SGB Master Ledger (Semi-Annual Coupons)"]
        S5["Internal Fixed Income Accrual (PPF, EPF, SAF)"]
        S6["AMFI & SEBI Monthly Portfolio Disclosures"]
    end

    subgraph CoreEngines ["⚙️ Processing & Analytics Layer"]
        E1["Calendar & Cashflow Engine\n(modules/calendar_engine.py)"]
        E2["Global Look-Through & Concentration Engine\n(modules/lookthrough_engine.py)"]
        E3["Fundamental Quality & Solvency Engine\n(modules/fundamental_engine.py)"]
    end

    subgraph CopilotAgent ["🤖 Intelligence Layer (CFA-Grade Copilot)"]
        Agent["GenAI Copilot Engine\n(modules/ai/copilot.py)"]
        Tools["Function Calling Tools:\n• get_upcoming_cashflows()\n• get_earnings_calendar()\n• get_look_through_exposure()\n• evaluate_stock_health()"]
        Agent <--> Tools
    end

    subgraph DashboardUI ["🖥️ Frontend Dashboard (React + Vite + Tailwind)"]
        UI1["📅 Cash Flow & Earnings Calendar View"]
        UI2["🧬 Global Look-Through Exposure Matrix"]
        UI3["💬 Interactive Copilot Dock with Smart Suggestions"]
    end

    S1 & S2 & S3 & S4 & S5 --> E1
    S3 & S6 --> E2
    S1 & S2 & S3 --> E3

    E1 & E2 & E3 --> Tools
    E1 --> UI1
    E2 --> UI2
    Agent --> UI3
```

---

# 📅 Deliverable 3: Complete Cash Dividend, Distribution & Earnings Calendar

### 1. Scope of Events Tracked

The Calendar is a dual-track timeline: **Cash Inflows (Passive Income)** and **Corporate Catalysts (Event Risk)**.

| Track | Category | Holdings Covered | Data Source | Metrics Captured |
|:---|:---|:---:|:---|:---|
| 💰 **Cash Inflow** | **Indian Equities** | 27 Stocks | BSE Announcements + Screener | Ex-Date, Record Date, DPS (₹), Total Payout (₹) |
| 💰 **Cash Inflow** | **Indian REITs & InvITs** | 17 Trusts | BSE NDCF Disclosures | Ex-Date, DPU (₹), Split: Dividend / Interest / SPV Debt Repayment |
| 💰 **Cash Inflow** | **Sovereign Gold Bonds** | 22 Tranches | `data/sgb_transactions_master.tsv` | Semi-annual 2.50% coupon payout dates, exact ₹ amount |
| 💰 **Cash Inflow** | **US Stocks & Dist. ETFs** | 20 US Stocks | `yfinance.Ticker.calendar` | Ex-Date, USD DPS, Forex Converted INR payout |
| 💰 **Cash Inflow** | **Fixed Income Accruals** | 9 Accounts | Internal Accrual Engine | Quarterly/Yearly credit date (PPF 7.1%, EPF 8.25%, SAF) |
| 📢 **Earnings Event** | **BSE Results Calendar** | 27 Stocks + 17 REITs | BSE `ResultCalendar` API | Board Meeting Date, Declaring Q1/Q2/Q3/Q4 results |
| 📢 **Earnings Event** | **US Earnings Dates** | 20 US Stocks | `yfinance` Earnings Calendar | Earnings Date (Pre-market vs After-hours), Consensus EPS |

---

### 2. Backend Engine Specification (`modules/calendar_engine.py`)

* **Event Object Model**:
  ```python
  class PortfolioCalendarEvent(BaseModel):
      event_id: str                      # Hash of (symbol, event_type, date)
      date: date                         # Event date (Ex-date / Meeting date)
      symbol: str                        # Stock / REIT / SGB symbol
      asset_name: str                    # Friendly title
      event_type: EventType              # DIVIDEND, REIT_DISTRIBUTION, SGB_COUPON, EARNINGS_RELEASE
      holding_quantity: float            # User's current quantity held
      rate_per_unit: Optional[float]     # DPS or DPU in base currency
      estimated_cash_flow_inr: float     # (quantity * rate_per_unit) or SGB interest
      tax_treatment_hint: str            # "Exempt", "Taxable at Slab", "Sec 56(2)(xii) Capital Repayment"
      status: str                        # "Declared", "Projected", "Completed"
  ```
* **Projection Logic for Undeclared Future Payouts**:
  * For months where dividends/distributions are expected based on historical seasonal patterns (e.g. TCS pays interim dividends in January and final in May/June; REITs pay quarterly in Nov, Feb, May, Aug), the engine marks them as `Projected` with historical average yields until officially `Declared` by BSE.

---

### 3. Dashboard UI Design (How It Shows in the App)

We introduce a dedicated **"📅 Cash Flow & Catalysts"** view in the dashboard, switchable via top navigation pills:

```
┌───────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ [📊 Holdings Overview]   [📅 Cash Flow & Catalysts]   [🧬 Look-Through Exposure]   [🛡️ Quality Scorecard] │
└───────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

#### A. KPI Bar at the Top of Calendar View:
```
┌───────────────────────┬───────────────────────┬───────────────────────┬───────────────────────────────┐
│ NEXT 30 DAYS INFLOW   │ NEXT 12 MONTHS RUNRATE│ UPCOMING EARNINGS     │ TAX-EXEMPT INFLOW RATIO       │
│ ₹42,850               │ ₹3,84,200             │ 6 Held Companies      │ 68.4%                         │
│ Across 5 payouts      │ Projected Annual Div  │ In next 21 days       │ SGB + Capital Repayment + PPF │
└───────────────────────┴───────────────────────┴───────────────────────┴───────────────────────────────┘
```

#### B. Side-by-Side Calendar View:
* **Left Column (65% width): Interactive Month Grid**
  * Days highlighted with badge indicators:
    * 🟢 **Green Badge:** Cash Dividend / REIT Distribution.
    * 🟡 **Gold Badge:** SGB Semi-Annual Coupon Payout.
    * 🔵 **Blue Badge:** Quarterly Earnings Declaration Date.
  * Clicking any day filters the right-hand panel instantly.
* **Right Column (35% width): Chronological Action Timeline**
  * Card-based feed of upcoming events with badges:
    * *Example Card 1:*  
      **02-Nov-2026** • `EMBASSY` (Embassy Office Parks REIT)  
      **Q2 Distribution:** ₹5.60 / unit (Held: 1,500 units) $\rightarrow$ **₹8,400 Cash Inflow**  
      *Tax breakdown:* 48% SPV Debt Repayment (Tax-Free), 52% Interest (Taxable).
    * *Example Card 2:*  
      **05-Nov-2026** • `TATAMOTORS` (Tata Motors Ltd)  
      **Q2 FY26 Earnings Declaration:** Board meeting scheduled. Trailing P/E: 10.4x.

---

# 🤖 Deliverable 4: GenAI Copilot Grounded in 360° Global Dataset

### 1. Architecture of the Enhanced Copilot

The existing Copilot (`modules/ai/copilot.py`) is upgraded from a passive summary respondent to an **Agentic Tool-Equipped Assistant** using OpenAI-compatible / Groq function calling:

```mermaid
sequenceDiagram
    autonumber
    participant User as Investor / Dashboard UI
    participant Copilot as GenAI Copilot (Groq / Gemini)
    participant Dispatcher as Function Dispatcher
    participant DB as Live Portfolio & Cached Analytics

    User->>Copilot: "What dividends and REIT payouts am I receiving this month?"
    Copilot->>Dispatcher: call get_upcoming_cashflows(days=30)
    Dispatcher->>DB: Query Calendar Engine for active positions
    DB-->>Dispatcher: Returns Embassy (₹8.4k), SGB 2026-I (₹6.2k), TCS (₹4.5k)
    Dispatcher-->>Copilot: Structured Cashflow JSON payload
    Copilot->>User: Synthesizes conversational response with tax breakdown and action items
```

---

### 2. Tool Calling Registry for the Copilot

| Tool Function | Parameters | What It Provides the Copilot |
|:---|:---|:---|
| `get_upcoming_cashflows` | `days: int = 30` | Detailed schedule of upcoming dividends, REIT DPU, and SGB coupons. |
| `get_earnings_calendar` | `days: int = 30` | Upcoming board meetings declaring results for your held stocks. |
| `get_look_through_exposure` | `company_or_ticker: str` | True combined rupee exposure to a specific company across direct stocks, ETFs, and mutual funds. |
| `get_stock_fundamentals` | `symbol: str` | Screener/yfinance ratios (ROCE, Debt/Equity, 5-yr CAGR, FCF, P/E vs median). |
| `get_reit_income_profile` | `symbol: str` | Yield-on-cost, distribution history, and tax breakdown. |
| `simulate_trim_or_rebalance` | `symbol: str, units: float` | Computes capital gains tax impact, new cash balance, and resulting asset allocation drift. |

---

### 3. Example Copilot Conversations Grounded in Real Data

#### Scenario A: Cashflow & Passive Income Query
> **User:** *"How much passive income will my portfolio generate in November?"*  
> **Copilot:**  
> *"In November 2026, you have **₹28,650** in scheduled cash inflows across 4 instruments:*  
> 1. *Nov 02: **Embassy REIT** — ₹8,400 (₹5.60/unit on 1,500 units). ₹4,032 is tax-free capital repayment.*  
> 2. *Nov 14: **SGB 2026-I** — ₹6,250 (Semi-annual 2.5% coupon, 100% tax-free).*  
> 3. *Nov 18: **PowerGrid InvIT** — ₹4,800 (₹3.00/unit on 1,600 units).*  
> 4. *Nov 25: **TCS** (Projected Interim) — ₹9,200.*  
> *Your total annualized passive cash yield on current invested equity is **3.42%**."*

#### Scenario B: Look-Through Concentration Query
> **User:** *"What is my true total exposure to Nvidia across all my accounts?"*  
> **Copilot:**  
> *"Your total consolidated exposure to **NVIDIA Corp** is **₹16,55,400** (approx. **2.9%** of your total ₹5.70 Cr net worth), held across 4 separate vehicles:*  
> • *Direct US Stock (INDmoney): ₹9,80,000 (59% of exposure)*  
> • *SOXL ETF (INDmoney): ₹3,10,000 (19% of exposure)*  
> • *CSPX & EQQQ UCITS (Paasa/IBKR): ₹3,05,400 (18% of exposure)*  
> • *Motilal Oswal Nasdaq 100 MF (CAMS): ₹60,000 (4% of exposure)*  
> *Notice: Any 10% move in Nvidia impacts your portfolio by approximately ₹1.65 Lakhs."*

---

### 4. Dashboard Copilot UI Enhancement

In the React UI:
1. **Contextual Action Chips:** Above the chat input, show 3 dynamic pills based on today's calendar:
   * 💡 `Upcoming Payouts This Month`
   * 💡 `Earnings Declaring This Week`
   * 💡 `Top 5 Look-Through Stocks`
2. **Interactive Citations:** When the Copilot mentions an asset (e.g. `[EMBASSY](holding:EMBASSY)`), clicking the link highlights that holding in the table or opens its calendar drawer.

---

## 🚀 Execution Roadmap

| Step | Milestone | Duration | Primary Files Affected |
|:---:|:---|:---:|:---|
| **Step 1** | **BSE & yfinance Calendar Harvester** | 2 days | `modules/connectors/bse_calendar.py`, `modules/connectors/us_calendar.py` |
| **Step 2** | **Unified Cashflow & SGB Schedule Engine** | 1 day | `modules/calendar_engine.py` |
| **Step 3** | **Global Look-Through Exposure Parser** | 2 days | `modules/lookthrough_engine.py` |
| **Step 4** | **Function-Calling Agentic Copilot Upgrade** | 2 days | `modules/ai/copilot.py` |
| **Step 5** | **React Calendar & Catalyst Dashboard View** | 2 days | `frontend/src/components/CalendarView.jsx`, `App.jsx` |
| **Step 6** | **End-to-End Verification & Docker Rollout** | 1 day | Full pipeline test on `self-hosted-vm` |
