# Architecture & UI/UX Plan: In-Modal AI Document Analysis (Gemini & Groq)

## Executive Summary
This document outlines the technical design to integrate multi-model AI document intelligence directly into the **Quarterly Results Pop-up Viewer** (`PdfViewerModal.jsx`). Users viewing any quarterly PDF (financial results filings, investor presentations, earnings transcripts, or valuation reports) can select an AI model from the familiar **AI Copilot** suite (Google Gemini 3.5 Flash, Groq GPT-OSS 120B, etc.) to generate instant institutional-grade summaries, DPU breakdowns, growth metrics, and run interactive document Q&A.

---

## 1. User Experience & UI Design

### 1.1 Header Controls in `PdfViewerModal.jsx`
The modal header will be extended with the familiar AI Copilot controls:

```
+---------------------------------------------------------------------------------------------------------+
| [📄] Mindspace Business Parks REIT [MINDSPACE] [Sep 2026]    [📑 Results & DPU] [📊 PPT] [🎙️ Transcript] |
|                                                                                                         |
| Controls: [⚡ Model: Google Gemini 3.5 Flash ▾] [✨ Analyze Document] | [↔ Split View] [🔗 Source] [⬇] [✕] |
+---------------------------------------------------------------------------------------------------------+
```

1. **AI Model Selector Dropdown**:
   - Fetches available models dynamically from `GET /api/copilot/models`.
   - Options matching the AI Copilot:
     - `⚡ Auto (Gemini ↔ Groq)` *(Recommended · Smart fallback)*
     - `Google Gemini 3.5 Flash` *(1M Token Context, Native PDF Multimodal)*
     - `Google Gemini 3 Flash Preview` *(Ultra-fast)*
     - `Groq: GPT-OSS 120B` *(LPU Speed, Deep reasoning)*
     - `Groq: Qwen 27B` *(High throughput)*
2. **"✨ Analyze Document" Action Button**:
   - Triggers one-click comprehensive financial extraction and strategic appraisal.
   - Shows loading skeleton with animated progress (`Extracting balance sheet & DPU tables...`).
3. **Layout View Modes**:
   - **Split View (Default on Desktop)**: 60% PDF Iframe on the left, 40% AI Insights Panel on the right.
   - **PDF Only**: Maximizes the PDF reading view.
   - **AI Only**: Maximizes the structured AI report.

---

### 1.2 The AI Analysis Panel (Right Side-by-Side Pane)

The AI panel renders structured GitHub-Flavored Markdown with real-time copy and Q&A:

```
+-------------------------------------------------------------+
| 🤖 AI Document Intelligence             [Groq 120B] [📋 Copy] |
+-------------------------------------------------------------+
| 📊 Executive Summary                                        |
| • Mindspace REIT reported Q2 FY27 Net Operating Income      |
|   of ₹521 Cr (+12.8% YoY) with committed occupancy at 91.2%.|
|                                                             |
| 💰 DPU & Distribution Breakdown                             |
| | Component       | Amount / Unit | Tax Status (Sec 10(23FD))|
| | Dividend        | ₹4.17 (62.5%) | Exempt (SPV 115BAA)     |
| | Return of Cap.  | ₹2.50 (37.5%) | Capital Reduction       |
| | Total DPU       | ₹6.67         | Payable Nov 13, 2026    |
|                                                             |
| 📈 YoY Financial Performance                                 |
| • Revenue from Operations: ₹648 Cr (+14.1% YoY)             |
| • Net Profit (PAT): ₹182 Cr (+18.4% YoY)                    |
| • Weighted Avg Lease Expiry (WALE): 6.8 years               |
|                                                             |
| ⚠️ Key Risks & Management Commentary                         |
| • SEZ vacancy in Hyderabad park declining to 8.4%.          |
| • Gross debt steady at ₹5,840 Cr; avg cost of debt 7.82%.  |
|                                                             |
| ─────────────────────────────────────────────────────────── |
| 💬 Ask a question about this filing...             [ Send ] |
+-------------------------------------------------------------+
```

---

## 2. Technical Architecture & Data Flow

```mermaid
flowchart TD
    User["User in PdfViewerModal"] -->|"Clicks ✨ Analyze Document"| UI["PdfViewerModal.jsx"]
    UI -->|"POST /api/copilot/analyze-document"| API["FastAPI: /api/copilot/analyze-document"]
    
    API --> CheckCache{"Cached in data/cache/ai_doc_analysis/?"}
    CheckCache -->|"Cache Hit (<50ms)"| ReturnCached["Return Cached JSON"]
    
    CheckCache -->|"Cache Miss"| GetPDF["Retrieve local cached PDF from data/pdf_cache/"]
    
    GetPDF --> ModelRouter{"Selected Model Provider?"}
    
    ModelRouter -->|"Google Gemini"| GeminiBranch["Send native PDF bytes to Google GenAI Client (1M context)"]
    ModelRouter -->|"Groq LPU"| GroqBranch["Extract text via pypdf/pdfplumber -> Send to Groq API"]
    ModelRouter -->|"Auto"| AutoBranch["Try Gemini Multimodal -> Fallback to Groq LPU"]
    
    GeminiBranch --> StructuredPrompt["Structured Financial System Prompt"]
    GroqBranch --> StructuredPrompt
    AutoBranch --> StructuredPrompt
    
    StructuredPrompt --> LLMOutput["Generate Markdown Analysis"]
    LLMOutput --> CacheWrite["Write to data/cache/ai_doc_analysis/<sha256>_<model>.json"]
    CacheWrite --> ReturnCached
    ReturnCached --> UI
```

---

## 3. Backend Implementation Plan

### 3.1 New REST Endpoint in `api.py`
```python
class DocumentAnalysisRequest(BaseModel):
    url: str
    symbol: str
    company_name: str
    quarter: Optional[str] = None
    doc_type: Optional[str] = "OUTCOME"
    model: Optional[str] = "gemini-3.5-flash"
    custom_question: Optional[str] = None

@app.post("/api/copilot/analyze-document")
def analyze_document_endpoint(req: DocumentAnalysisRequest):
    """
    Downloads/loads cached PDF, passes to Gemini (native multimodal) or Groq (extracted text),
    and returns structured financial analysis & DPU evaluation.
    """
```

### 3.2 Dual-Engine Document Processing in `modules/ai/copilot.py`
1. **Gemini Engine (`gemini-3.5-flash` / `gemini-3-flash-preview`)**:
   - Takes the PDF file directly via `types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf")`.
   - **Advantage**: Full visual understanding of tables, charts, notes to accounts, and layout without any text parsing loss.
2. **Groq LPU Engine (`openai/gpt-oss-120b` / `qwen-2.5-32b`)**:
   - Extracts text using `pypdf` page by page.
   - Focuses extraction on primary outcome pages (Unaudited Balance Sheet, Profit & Loss, DPU tables).
   - Delivers responses at ultra-high tokens-per-second via Groq LPUs.
3. **Auto Engine**:
   - Primary: Gemini 3.5 Flash for multimodal visual fidelity.
   - Secondary: Groq GPT-OSS 120B fallback if Gemini API limits or timeouts occur.

### 3.3 Prompt Engineering Specification
The system instruction will enforce a standardized financial schema:
- **1. Executive Takeaway (3 bullet points)**
- **2. Distribution & DPU Matrix (Table: Component, ₹/unit, %, Tax Treatment under Sec 10(23FD) / Sec 115BAA)**
- **3. Financial Statement Highlights (Revenue, EBITDA/OPM, PAT, Net Debt)**
- **4. Operational KPIs (Occupancy, WALE, Toll collections / Traffic growth)**
- **5. Guidance & Management Tone**

---

## 4. Performance & Caching Strategy
- **Zero Redundant Cost**: The analysis is keyed by `SHA256(pdf_bytes) + model_id`.
- **Sub-50ms Reloads**: Once generated, opening the analysis or switching documents is instantaneous.
- **Background Pre-fetch (Optional)**: Can optionally pre-analyze the latest primary filing for top portfolio holdings upon cache generation.

---

## 5. Implementation Roadmap

| Phase | Milestone | Scope |
| :---: | :--- | :--- |
| **Phase 1** | **Backend Copilot Method** | Implement `analyze_document(pdf_path, symbol, model_id, prompt)` in `modules/ai/copilot.py` with native Gemini PDF upload and Groq text fallback. |
| **Phase 2** | **FastAPI Endpoint** | Add `POST /api/copilot/analyze-document` in `api.py` with disk cache layer in `data/cache/ai_doc_analysis/`. |
| **Phase 3** | **Frontend Model Selector & Header** | Update `frontend/src/components/PdfViewerModal.jsx` to render the model dropdown, "✨ Analyze Document" button, and view mode toggles. |
| **Phase 4** | **Split-Screen Analysis Drawer** | Render the side-by-side AI insights panel with Markdown formatting, tabular DPU visualization, and interactive Q&A input. |
| **Phase 5** | **Verification & Testing** | Test across RIIT (30-page board outcome), Mindspace (10MB results PDF), and Fractal (IT earnings). |
