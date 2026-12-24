# Architectural Plan: Quarterly Results PDF & Investor Presentation Pop-up Viewer

## 1. Overview & Objective
Enable users in the **Quarterly Results** tab to view the primary **Investor Presentation**, **Financial Results & Outcome**, or **Earnings Call Transcript** directly inside the app through an interactive, full-screen capable pop-up PDF viewer, without navigating away or being blocked by exchange security restrictions.

---

## 2. Technical Challenge: Browser Frame Security (X-Frame-Options)
When testing direct embedding of exchange filings:
```http
X-Frame-Options: SAMEORIGIN
Content-Security-Policy: frame-ancestors 'self'
```
Stock exchange servers (BSE India / NSE India) and several corporate investor portals enforce strict `SAMEORIGIN` headers. If an app attempts to load these directly inside an HTML `<iframe>` modal, modern browsers block the connection immediately with:
> *Refused to display 'https://www.bseindia.com/...' in a frame because it set 'X-Frame-Options' to 'sameorigin'.*

### Solution: Secure Backend PDF Streaming Proxy
To overcome this reliably and securely:
- FastAPI will provide a lightweight streaming proxy endpoint:
  ```
  GET /api/proxy/pdf?url=<encoded_url>
  ```
- The backend fetches the PDF stream using impersonated Chrome headers (`curl_cffi` / `requests`), caches it briefly for performance, and serves it to the frontend with:
  ```http
  Content-Type: application/pdf
  Content-Disposition: inline
  Cache-Control: public, max-age=86400
  ```
  *(Without foreign `X-Frame-Options`, allowing seamless in-app embedding).*

---

## 3. Data Extraction Architecture

```mermaid
flowchart TD
    A["Quarterly Engine Scraper"] --> B["Screener #documents Section"]
    A --> C["BSE/NSE Announcements Feed"]
    A --> D["data/quarterly_results_overrides.json"]
    
    B --> E["Parsed Documents Array"]
    C --> E
    D --> E
    
    E --> F["Investor Presentation (PPT / PDF)"]
    E --> G["Financial Results & Outcome Filing (PDF)"]
    E --> H["Earnings Call Transcript (PDF)"]
    
    F & G & H --> I["Frontend QuarterlyResultsView"]
    I --> J["Pop-up PDF Viewer Modal"]
    J --> K["FastAPI PDF Proxy (/api/proxy/pdf)"]
```

### Document Schema per Company:
```json
{
  "symbol": "MINDSPACE",
  "documents": [
    {
      "id": "presentation",
      "title": "Investor Presentation",
      "type": "PPT_PDF",
      "date": "2026-11-02",
      "url": "https://www.mindspacereit.com/.../Corporate-Presentation_Q2-FY27.pdf"
    },
    {
      "id": "outcome",
      "title": "Board Outcome & Financial Results",
      "type": "BSE_FILING",
      "date": "2026-11-02",
      "url": "https://www.bseindia.com/xml-data/corpfiling/AttachLive/77643294-5b0a-4a9e-9db7-3542344cd1ed.pdf"
    },
    {
      "id": "transcript",
      "title": "Earnings Call Transcript",
      "type": "TRANSCRIPT",
      "date": "2026-11-03",
      "url": "https://..."
    }
  ]
}
```

---

## 4. UI/UX Design

### A. Quick-Access Triggers in `QuarterlyResultsView.jsx`
1. **Main Table Row Badge**:
   - Beside the status badge (`Declared (Q2 DPU)` or `Declared (Sep 2026)`), display a clickable badge:
     `[ 📄 Presentation ]` or `[ 📑 Results PDF ]`
   - Lets the user open the PDF in 1 click without even needing to expand the row.
2. **Expanded Drawer Action Bar** (as in the screenshot):
   - In the header row above the trend table, replace the basic external link with an interactive button:
     `[ 📊 View Presentation & Filings ]`

### B. Pop-up PDF Viewer Modal (`PdfViewerModal.jsx`)
- **Dimensions**: Centered responsive dialog (92vw / 90vh) with backdrop blur.
- **Top Header Bar**:
  - Company name, ticker, and declaration quarter (e.g. `Mindspace Business Parks REIT (MINDSPACE) — Q2 FY27`).
  - Document Tab Switcher (if multiple PDFs are available: e.g. `[ Investor Presentation ]` | `[ Results Filing ]` | `[ Concall Transcript ]`).
  - Action Controls:
    - ↗️ **Open in New Tab** (direct link for full-page reading).
    - 💾 **Download** (quick save to local disk).
    - ⛶ **Fullscreen Toggle**.
    - ✕ **Close (Esc key or backdrop click)**.
- **Viewer Body**:
  - Interactive PDF frame powered by `/api/proxy/pdf?url=...`.
  - Built-in PDF reader controls: page thumbnails, zoom in/out, page rotation, text search.
  - Loading skeleton and error fallback (with direct external link if proxy fails).

---

## 5. Implementation Steps
1. **Backend Proxy (`api.py`)**:
   - Implement `GET /api/proxy/pdf` with URL validation and streaming response.
2. **Engine Parser Enhancement (`modules/quarterly_results_engine.py`)**:
   - Extract `documents` (presentations, outcome PDFs, transcripts) from Screener `#documents` and exchange disclosures.
3. **Frontend Component (`frontend/src/components/PdfViewerModal.jsx`)**:
   - Build the modal with header, document tabs, and embedded viewer.
4. **Integration (`QuarterlyResultsView.jsx`)**:
   - Hook up state `activePdfModal` to trigger the modal from both row badge and expanded drawer.
5. **Testing & Verification**:
   - Test on devvm (`http://192.168.1.201:8000`) for top holdings: Mindspace, Embassy, Fractal, ICICI AMC, etc.
