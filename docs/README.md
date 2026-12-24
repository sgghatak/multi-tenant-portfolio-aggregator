# Architecture & Design Documents Index

This directory archives all technical planning blueprints, architecture specs, and UI/UX design documents for the **GenAI Dynamic Portfolio Aggregator**.

---

## 📑 Architecture & Planning Documents

| Document | Topic | Description |
| :--- | :--- | :--- |
| **[document_analysis_copilot_plan.md](document_analysis_copilot_plan.md)** | **AI Document Copilot** | Dual-engine architecture (Gemini native multimodal + Groq LPU fallback) for in-modal PDF financial analysis, DPU breakdowns under Sec 10(23FD), and interactive document Q&A in `PdfViewerModal.jsx`. |
| **[quarterly_presentation_popup_plan.md](quarterly_presentation_popup_plan.md)** | **PDF Viewer Modal & Proxy** | In-app pop-up viewer modal design, FastAPI streaming proxy engine (`/api/proxy/pdf`), SHA-256 disk caching, and `X-Frame-Options` bypass. |
| **[quarterly_results_tracker_plan.md](quarterly_results_tracker_plan.md)** | **Earnings Surveillance Engine** | Architecture for multi-quarter earnings surveillance, hybrid Screener + BSE scraping, pre/post-IPO scrip mapping, and 8-quarter financial trend drawers. |
| **[comprehensive_plan_calendar_and_copilot.md](comprehensive_plan_calendar_and_copilot.md)** | **Cash Flow & AI Copilot** | 45-day liquidity forecasting calendar, 4-way REIT distribution breakup matrix with 10% TDS accounting, and multi-LLM Copilot grounding framework. |
| **[dynamic_portfolio_aggregator_plan.md](dynamic_portfolio_aggregator_plan.md)** | **Platform Foundation** | Foundational architecture for multi-broker portfolio normalization, canonical schema, True Compounded XIRR engine, and automated token refreshes. |
| **[account_aggregator_investigation.md](account_aggregator_investigation.md)** | **Open Banking / AA Research** | Investigation of RBI Account Aggregator (AA) ecosystem, Setu / Anumati APIs, consent flows, and CAS statement parsing fallbacks. |
