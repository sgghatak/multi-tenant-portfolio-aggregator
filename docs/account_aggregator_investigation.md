# 🏛️ Investigation & Architecture Plan: Option 2 (Account Aggregator Framework)

This document investigates using the **RBI-regulated Account Aggregator (AA) Ecosystem** (via **Setu** or **Finvu**) to dynamically pull live Indian Mutual Fund holdings across **CAMS** and **KFintech**.

---

## 1. How the AA Ecosystem Works for Mutual Funds

Under the Reserve Bank of India (RBI) and SEBI regulatory framework:
* **FIP (Financial Information Provider):** **CAMS** and **KFintech** act as registered FIPs. They hold all mutual fund records across all 44+ Indian AMCs (SBI, HDFC, ICICI, Parag Parikh, Nippon, Quant, etc.).
* **AA (Account Aggregator):** Entities like **Finvu**, **CAMS Finserv**, and **OneMoney** route the consent and data packets without reading them (data is end-to-end encrypted).
* **Gateway / Orchestrator:** **Setu (by Pine Labs)** or **Finvu Developer Platform** acts as an API gateway that handles multi-AA routing through a single unified REST interface.
* **FIU (Financial Information User):** The application requesting the data with user consent (`genai-dynamic-portfolio-aggregator`).

```mermaid
sequenceDiagram
    autonumber
    participant App as Portfolio Aggregator
    participant GW as AA Gateway (Setu / Finvu)
    participant AA as Account Aggregator<br/>(Finvu / CAMS Finserv)
    participant User as You (Mobile OTP)
    participant RTA as FIP (CAMS & KFintech)

    App->>GW: 1. POST /consent (fiTypes: ["MUTUAL_FUNDS"], mobile: "98xxxxxx")
    GW->>AA: 2. Register Consent Request
    AA->>User: 3. SMS notification / Webview approval link
    User->>AA: 4. Authenticate & Authorize via OTP
    AA->>RTA: 5. Fetch verified mutual fund data
    RTA-->>AA: 6. Return encrypted ReBIT XML/JSON
    AA-->>GW: 7. Forward encrypted payload
    GW-->>App: 8. Deliver payload to Webhook / Callback
    Note over App: 9. Decrypt using private key & map into CanonicalHolding!
```

---

## 2. Technical Requirements for Implementation

To integrate via Setu Bridge or Finvu Sandbox:

### A. Core API Endpoints
1. **Consent Creation:**
   * `POST /consents`
   * **Payload:**
     ```json
     {
       "fiTypes": ["MUTUAL_FUNDS"],
       "consentMode": "STORE",
       "fetchType": "PERIODIC",
       "frequency": {"unit": "DAY", "value": 1},
       "dataFilter": [{"type": "TRANSACTION", "operator": ">=", "value": "2020-01-01"}],
       "customer": {"id": "your_mobile@finvu"}
     }
     ```
2. **Consent Status Check:**
   * `GET /consents/{consent_id}` -> Returns `ACTIVE`, `PENDING`, or `REJECTED`.
3. **Data Session Initialization:**
   * `POST /sessions` -> Generates an ephemeral session with your public Diffie-Hellman key (`KeyMaterial`).
4. **Data Retrieval:**
   * `GET /sessions/{session_id}` -> Delivers encrypted financial data (XML or JSON).

### B. Cryptography Requirements (ReBIT Standard)
* The AA network mandates **end-to-end zero-knowledge encryption**:
  * You generate an ECDH / Curve25519 or RSA-2048 keypair.
  * Your public key is shared in the session request.
  * CAMS/KFintech encrypt the mutual fund payload with your public key.
  * Your local Python script decrypts the payload with your private key.

### C. Data Schema Returned (ReBIT `MUTUAL_FUNDS`)
The decrypted output returns a canonical ReBIT structure:
```json
{
  "account": {
    "type": "MUTUAL_FUNDS",
    "fipId": "CAMS-FIP",
    "maskedAccNumber": "xxxx1234",
    "summary": {
      "investmentValue": 1540000.00,
      "currentValue": 2850000.00
    },
    "holdings": [
      {
        "amc": "Parag Parikh Financial Advisory Services",
        "scheme": "Parag Parikh Flexi Cap Fund - Direct Plan - Growth",
        "isin": "INF879O01019",
        "folioNo": "1234567/89",
        "units": 3412.541,
        "nav": 83.52,
        "navDate": "2026-10-18"
      }
    ]
  }
}
```

---

## 3. Practical Feasibility Assessment: Personal vs. Commercial

| Factor | Option 2: Account Aggregator (AA) | Option 1: eCAS Parser (`casparser`) |
| :--- | :--- | :--- |
| **Developer Onboarding** | Requires registering on **Setu Bridge** or **Finvu Developer Portal** for API keys. | **Instant**: No accounts, keys, or registration needed. |
| **Sandbox vs. Production** | Sandbox provides mock data immediately. **Production live data** requires compliance as an RBI/SEBI entity or developer agreement with Setu/Finvu. | **Live Production Immediately**: Works on your actual real-world mutual funds today. |
| **Setup Complexity** | High: Needs Webview redirect, webhook receiver, and ReBIT ECDH decryption code. | Low: Pure local Python extraction (`casparser` library). |
| **Automation Level** | High: Once consent is granted, data can be fetched periodically in the background. | High: Can auto-read periodic email CAS statements or local PDFs. |
| **Cost** | Free in sandbox; commercial per-fetch micro-fees in production. | **100% Free forever**. |

---

## 4. Recommended Action Plan for Option 2

If you want to pursue Option 2:
1. **Step 1 (Gateway Signup):** Create a developer account on **[Setu Bridge (docs.setu.co)](https://docs.setu.co/data/account-aggregator)** or **[Finvu Sandbox](https://finvu.github.io/sandbox/)**.
2. **Step 2 (Local Connector Skeleton):** We build `modules/connectors/aa_connector.py` implementing:
   * Consent creation request targeting `MUTUAL_FUNDS`.
   * ECDH ReBIT keypair generation and decryption module.
   * Transformation of decrypted ReBIT JSON into our `CanonicalHolding` schema.
3. **Step 3 (Dual Support):** We can support **both**!
   * The connector can ingest live eCAS PDFs for your real-world funds today, while also supporting the AA Gateway API for automated background syncing.
