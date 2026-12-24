# 🎯 Comprehensive Architecture Plan: Portfolio Calendar & 360° Grounded GenAI Copilot

This document outlines the detailed architecture, data pipelines, and UI implementation plan for the two core capstone deliverables:
* **Deliverable 3:** Complete Cash Dividend, Distribution & Earnings Calendar
* **Deliverable 4:** GenAI Copilot Grounded in the Complete 360° Global Dataset (including 30 Domestic Indian Mutual Funds)

---

## 🏛️ System Architecture Overview

```mermaid
flowchart TD
    subgraph DataSources ["📡 Sourcing Layer (Zero Paid APIs)"]
        S1["BSE India Corporate Filings & Result Calendar"]
        S2["Screener.in (Historical Payouts & DPU History)"]
        S3["yfinance (US Dividends, LSE UCITS & Earnings Dates)"]
        S4["RBI SGB Master Ledger (Semi-Annual Coupons)"]
        S5["Internal Fixed Income Accrual (PPF, EPF, SAF)"]
        S6["AMFI & SEBI Monthly Portfolio Disclosures\n(Underlying holdings of 30 Domestic MFs)"]
        S7["Active Family SIP Ledger (Monthly Bank Debit Dates)"]
    end

    subgraph CoreEngines ["⚙️ Processing & Analytics Layer"]
        E1["Calendar & Cashflow Engine\n(modules/calendar_engine.py)\n• Cash Inflows (Divs, DPU, SGB, IDCW)\n• Cash Outflows (SIP commitments)\n• Corporate & Disclosure Catalysts"]
        E2["Global Look-Through & Concentration Engine\n(modules/lookthrough_engine.py)\n• Direct Stocks + MFs + UCITS Overlap\n• True Company & Sector Aggregation"]
        E3["Fundamental Quality & Solvency Engine\n(modules/fundamental_engine.py)\n• ROCE, FCF, D/E, 10-Yr CAGR, TER %"]
    end

    subgraph CopilotAgent ["🤖 Intelligence Layer (CFA-Grade Copilot)"]
        Agent["GenAI Copilot Engine\n(modules/ai/copilot.py)"]
        Tools["Function Calling Tools:\n• get_upcoming_cashflows()\n• get_earnings_calendar()\n• get_look_through_exposure()\n• get_mutual_fund_overlap()\n• evaluate_stock_health()"]
        Agent <--> Tools
    end

    subgraph DashboardUI ["🖥️ Frontend Dashboard (React + Vite + Tailwind)"]
        UI1["📅 Cash Flow & Earnings Calendar View\n(Net Cashflow, SIP Timelines, Payout Grid)"]
        UI2["🧬 Global Look-Through Exposure Matrix\n(True Top 10 Stocks across Direct + MFs + UCITS)"]
        UI3["💬 Interactive Copilot Dock with Smart Suggestions"]
    end

    S1 & S2 & S3 & S4 & S5 & S7 --> E1
    S3 & S6 --> E2
    S1 & S2 & S3 & S6 --> E3

    E1 & E2 & E3 --> Tools
    E1 --> UI1
    E2 --> UI2
    Agent --> UI3
```

---

# 📅 Deliverable 3: Complete Cash Dividend, Distribution & Earnings Calendar

### 1. Scope of Events Tracked

The Calendar operates as a unified dual-track timeline: **Net Cash Flows (Passive Inflows vs. SIP Outflows)** and **Market Catalysts (Earnings & SEBI Disclosure Dates)**.

| Track | Category | Holdings Covered | Data Source | Metrics Captured |
|:---|:---|:---:|:---|:---|
| 💰 **Cash Inflow** | **Indian Equities** | 27 Stocks | BSE Announcements + Screener | Ex-Date, Record Date, DPS (₹), Total Payout (₹) |
| 💰 **Cash Inflow** | **Indian REITs & InvITs** | 17 Trusts | BSE NDCF Disclosures | Ex-Date, DPU (₹), Split: Dividend / Interest / SPV Debt Repayment |
| 💰 **Cash Inflow** | **Sovereign Gold Bonds** | 22 Tranches | `data/sgb_transactions_master.tsv` | Semi-annual 2.50% coupon payout dates, exact ₹ amount |
| 💰 **Cash Inflow** | **US Stocks & Dist. ETFs** | 20 US Stocks | `yfinance.Ticker.calendar` | Ex-Date, USD DPS, Forex Converted INR payout |
| 💰 **Cash Inflow** | **Indian MFs (IDCW Option)**| IDCW Folios | CAMS / AMC Announcements | Record Date, IDCW Per Unit (₹), Bank Credit Date |
| 💰 **Cash Inflow** | **Fixed Income Accruals** | 9 Accounts | Internal Accrual Engine | Quarterly/Yearly credit date (PPF 7.1%, EPF 8.25%, SAF) |
| 💳 **Cash Outflow**| **Active SIP Commitments** | 30 Domestic MFs | CAMS eCAS SIP Mandates | Scheduled Debit Dates (5th, 10th, 15th), Monthly Commitment (₹) |
| 📢 **Catalyst Event**| **BSE Results Calendar** | 27 Stocks + 17 REITs | BSE `ResultCalendar` API | Board Meeting Date, Declaring Q1/Q2/Q3/Q4 results |
| 📢 **Catalyst Event**| **US Earnings Dates** | 20 US Stocks | `yfinance` Earnings Calendar | Earnings Date (Pre-market vs After-hours), Consensus EPS |
| 📢 **Catalyst Event**| **SEBI AMC Portfolio Disclosures** | 30 Domestic MFs | SEBI Mandated (10th of month) | Monthly portfolio release date triggering look-through recalculation |

---

### 2. Backend Engine Specification (`modules/calendar_engine.py`)

* **Event Object Model**:
  ```python
  class EventDirection(str, Enum):
      INFLOW = "INFLOW"     # Dividends, DPU, SGB coupons, IDCW
      OUTFLOW = "OUTFLOW"   # SIP debits
      CATALYST = "CATALYST" # Board meetings, Earnings, SEBI disclosures

  class PortfolioCalendarEvent(BaseModel):
      event_id: str                      # Hash of (symbol, event_type, date)
      date: date                         # Event date (Ex-date / Meeting date / SIP date)
      symbol: str                        # Stock / REIT / SGB / MF Scheme name
      asset_name: str                    # Friendly title
      event_type: EventType              # DIVIDEND, REIT_DISTRIBUTION, SGB_COUPON, MF_SIP_DEBIT, EARNINGS_RELEASE, MF_PORTFOLIO_REFRESH
      direction: EventDirection          # INFLOW, OUTFLOW, CATALYST
      holding_quantity: float            # User's current quantity or SIP installment
      rate_per_unit: Optional[float]     # DPS, DPU, or SIP amount
      estimated_cash_flow_inr: float     # Positive for inflows, negative for SIP outflows
      tax_treatment_hint: str            # "Exempt", "Taxable at Slab", "Sec 56(2)(xii) Capital Repayment"
      status: str                        # "Declared", "Projected", "Completed"
  ```
* **Net Monthly Cash Flow Calculation**:
  $$\text{Net Monthly Cashflow} = \sum \text{Cash Inflows (Dividends + DPU + SGB)} - \sum \text{Scheduled SIP Outflows}$$
* **Projection Logic for Undeclared Future Payouts**:
  * For months where corporate actions or distributions are expected based on historical seasonal patterns (e.g. TCS interim in Jan, final in May; REITs quarterly in Nov, Feb, May, Aug), the engine marks them as `Projected` until officially `Declared` by BSE.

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
│ NEXT 30 DAYS INFLOW   │ MONTHLY SIP COMMITMENT│ NET MONTHLY CASHFLOW  │ UPCOMING CATALYSTS            │
│ +₹42,850              │ -₹25,000              │ +₹17,850 (Surplus)    │ 6 Earnings • 1 AMC Refresh    │
│ Across 5 payouts      │ Across 4 active SIPs  │ Positive cashflow     │ In next 21 days               │
└───────────────────────┴───────────────────────┴───────────────────────┴───────────────────────────────┘
```

#### B. Side-by-Side Calendar View:
* **Left Column (65% width): Interactive Month Grid**
  * Days highlighted with badge indicators:
    * 🟢 **Green Badge:** Cash Dividend / REIT Distribution / SGB Coupon.
    * 🔴 **Red Badge:** Scheduled Mutual Fund SIP Debit.
    * 🔵 **Blue Badge:** Quarterly Earnings Declaration Date (BSE/US).
    * 🟣 **Purple Badge:** SEBI Monthly AMC Portfolio Release Date (10th of month).
  * Clicking any day filters the right-hand panel instantly.
* **Right Column (35% width): Chronological Action Timeline**
  * Card-based feed of upcoming events with badges:
    * *Example Card 1:*  
      **02-Nov-2026** • `EMBASSY` (Embassy Office Parks REIT)  
      **Q2 Distribution:** ₹5.60 / unit (Held: 1,500 units) $\rightarrow$ **+₹8,400 Cash Inflow**  
      *Tax breakdown:* 48% SPV Debt Repayment (Tax-Free), 52% Interest (Taxable).
    * *Example Card 2:*  
      **10-Nov-2026** • `PARAG_PARIKH_FLEXI` (Parag Parikh Flexi Cap Fund - Direct)  
      **Monthly SIP Debit:** Auto-debit from HDFC Bank $\rightarrow$ **-₹10,000 Outflow**  
      *Event:* SEBI Monthly Portfolio Disclosure published for October.
    * *Example Card 3:*  
      **12-Nov-2026** • `TATAMOTORS` (Tata Motors Ltd)  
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

    User->>Copilot: "What is my true total exposure to HDFC Bank across direct stocks and mutual funds?"
    Copilot->>Dispatcher: call get_look_through_exposure(company_or_ticker="HDFC Bank")
    Dispatcher->>DB: Scan direct holdings + 30 AMC monthly portfolio disclosures
    DB-->>Dispatcher: Returns Direct (₹4.2L) + 14 MFs (₹11.8L) = ₹16.0L Total (2.8% of portfolio)
    Dispatcher-->>Copilot: Structured Look-Through JSON payload
    Copilot->>User: Synthesizes conversational breakdown with top contributing mutual funds and risk commentary
```

---

### 2. Tool Calling Registry for the Copilot (Including Indian Mutual Funds)

| Tool Function | Parameters | What It Provides the Copilot |
|:---|:---|:---|
| `get_upcoming_cashflows` | `days: int = 30` | Detailed schedule of upcoming dividends, REIT DPU, SGB coupons, and SIP debits. |
| `get_earnings_calendar` | `days: int = 30` | Upcoming board meetings declaring results for your held stocks. |
| `get_look_through_exposure` | `company_or_ticker: str` | True combined rupee exposure to a specific company across **Direct Stocks + 30 Domestic MFs + US Stocks + UCITS ETFs**. |
| `get_mutual_fund_overlap` | `fund_a: str, fund_b: str` | Pairwise holdings overlap %, common underlying stocks, and redundancy analysis. |
| `get_fund_manager_performance` | `scheme_name: str` | Alpha ($\alpha$), Beta ($\beta$), Sharpe Ratio, Sortino Ratio, and Total Expense Ratio (TER %) check (Direct vs. Regular). |
| `get_stock_fundamentals` | `symbol: str` | Screener/yfinance ratios (ROCE, Debt/Equity, 5-yr CAGR, FCF, P/E vs median). |
| `get_reit_income_profile` | `symbol: str` | Yield-on-cost, distribution history, and tax breakdown. |
| `simulate_trim_or_rebalance` | `symbol: str, units: float` | Computes capital gains tax impact, new cash balance, and resulting asset allocation drift. |

---

### 3. Example Copilot Conversations Grounded in Real Data

#### Scenario A: Cashflow & Net Passive Income Query
> **User:** *"What does my cash flow look like for November?"*  
> **Copilot:**  
> *"In November 2026, your projected net cash flow is positive at **+₹17,850**:**  
> • **Inflows (+₹42,850):**  
>   1. Nov 02: **Embassy REIT** — +₹8,400 (₹5.60/unit on 1,500 units; ₹4,032 tax-free capital repayment).  
>   2. Nov 14: **SGB 2026-I** — +₹6,250 (Semi-annual 2.5% coupon, tax-free).  
>   3. Nov 18: **PowerGrid InvIT** — +₹4,800 (₹3.00/unit on 1,600 units).  
>   4. Nov 25: **TCS** (Projected Interim) — +₹9,200.  
> • **Outflows (-₹25,000):**  
>   1. Nov 10: Scheduled SIP debits across 4 direct mutual funds totaling -₹25,000.*

#### Scenario B: Global Look-Through Concentration Query
> **User:** *"What is my true total exposure to HDFC Bank across all accounts?"*  
> **Copilot:**  
> *"Your true consolidated economic exposure to **HDFC Bank** is **₹16,04,500** (approx. **2.81%** of your total ₹5.70 Cr net worth):*  
> • **Direct Shares (Dhan & Zerodha):** ₹4,22,000 (26.3% of total exposure)  
> • **Inside 14 Domestic Mutual Funds:** ₹11,82,500 (73.7% of total exposure)  
>   - *Top MF contributor:* Mirae Asset Large & Midcap Fund (holds 6.2% in HDFC Bank $\rightarrow$ ₹3,41,000)  
>   - *Second MF contributor:* Parag Parikh Flexi Cap Fund (holds 5.4% in HDFC Bank $\rightarrow$ ₹2,80,000)*  
> *Your total exposure is well within the recommended 5% single-stock concentration limit."*

#### Scenario C: Mutual Fund Overlap & Expense Drag Audit
> **User:** *"Do I have high overlap between my Large Cap and Flexi Cap mutual funds?"*  
> **Copilot:**  
> *"Yes. Comparing **Mirae Asset Large & Midcap** and **Parag Parikh Flexi Cap**:*  
> • **Holdings Overlap:** **54.2%** of their portfolio weights are invested in identical companies (primarily *HDFC Bank, ICICI Bank, ITC, and Infosys*).  
> • **Manager Alpha:** Parag Parikh has delivered an Alpha of **+4.1%** over Nifty 500 TRI with a lower Beta (0.78), while Mirae has delivered **+1.8%** Alpha with higher Beta (0.94).  
> • **TER Check:** Both are **Direct-Growth** plans (saving you ~0.85% p.a. vs Regular plans).*  
> *Recommendation: You are reasonably diversified, but be aware that any major downturn in private sector banking will impact both funds simultaneously."*

---

### 4. Dashboard Copilot UI Enhancement

In the React UI:
1. **Contextual Action Chips:** Above the chat input, show 4 dynamic pills based on your portfolio and today's calendar:
   * 💡 `Net Cashflow This Month`
   * 💡 `True HDFC & Reliance Exposure`
   * 💡 `Fund Overlap Scanner`
   * 💡 `Earnings Declaring This Week`
2. **Interactive Citations:** When the Copilot mentions an asset (e.g. `[EMBASSY](holding:EMBASSY)` or `[PARAG_PARIKH](mf:PARAG_PARIKH)`), clicking the link highlights that holding in the table or opens its calendar/overlap drawer.

---

## 🚀 Execution Roadmap

| Step | Milestone | Duration | Primary Files Affected |
|:---:|:---|:---:|:---|
| **Step 1** | **BSE, yfinance & SIP Calendar Harvester** | 2 days | `modules/connectors/bse_calendar.py`, `modules/connectors/us_calendar.py` |
| **Step 2** | **Unified Cashflow & Net SIP Schedule Engine** | 1 day | `modules/calendar_engine.py` |
| **Step 3** | **AMFI & AMC Monthly Portfolio Harvester (Look-Through)** | 2 days | `modules/connectors/mf_disclosures.py`, `modules/lookthrough_engine.py` |
| **Step 4** | **Mutual Fund Overlap & Risk Metrics Engine** | 1 day | `modules/mf_analytics.py` |
| **Step 5** | **Function-Calling Agentic Copilot Upgrade** | 2 days | `modules/ai/copilot.py` |
| **Step 6** | **React Calendar & Look-Through Dashboard Views** | 2 days | `frontend/src/components/CalendarView.jsx`, `LookthroughView.jsx`, `App.jsx` |
| **Step 7** | **End-to-End Verification & Docker Rollout** | 1 day | Full pipeline test on `self-hosted-vm` |
