import json
import logging
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, Any, Optional, List
from curl_cffi import requests
from bs4 import BeautifulSoup

from modules.config import settings

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DISCLOSURES_CACHE_PATH = BASE_DIR / "data/reit_disclosures.json"

# In-memory throttle to avoid hammering endpoints on every single request
_LAST_AUTO_RESOLVE_TS: Optional[datetime] = None
AUTO_RESOLVE_COOLDOWN_SECONDS = 600  # 10 minutes


def load_persisted_reit_disclosures() -> Dict[str, Any]:
    """Loads dynamically persisted REIT disclosures from disk."""
    if DISCLOSURES_CACHE_PATH.exists():
        try:
            with open(DISCLOSURES_CACHE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception as e:
            logger.warning(f"[REIT Auto-Resolver] Error reading {DISCLOSURES_CACHE_PATH}: {e}")
    return {}


def save_persisted_reit_disclosures(disclosures: Dict[str, Any]) -> None:
    """Saves dynamic REIT disclosures to disk."""
    try:
        DISCLOSURES_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(DISCLOSURES_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(disclosures, f, indent=2, ensure_ascii=False)
        logger.info(f"[REIT Auto-Resolver] Persisted {len(disclosures)} disclosures to {DISCLOSURES_CACHE_PATH.name}")
    except Exception as e:
        logger.error(f"[REIT Auto-Resolver] Failed to write disclosures cache: {e}")


def fetch_screener_announcements(symbol: str) -> str:
    """Fetches the latest corporate announcement text for a given REIT symbol from Screener."""
    clean_sym = symbol.strip().upper()
    url = f"https://www.screener.in/company/{clean_sym}/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    try:
        r = requests.get(url, headers=headers, impersonate="chrome120", timeout=10)
        if r.status_code != 200:
            return ""
        soup = BeautifulSoup(r.text, "html.parser")
        ann_text = []
        for h in soup.find_all(["h2", "h3", "h4"]):
            if "announcement" in h.text.lower():
                parent = h.find_parent("section") or h.find_parent("div")
                if parent:
                    ann_text.append(parent.get_text(separator=" ", strip=True))
        return " ".join(ann_text)
    except Exception as e:
        logger.warning(f"[REIT Auto-Resolver] Failed to fetch announcements for {symbol}: {e}")
        return ""


def extract_distribution_with_ai(symbol: str, name: str, announcement_text: str) -> Optional[Dict[str, Any]]:
    """Uses Groq LPU to extract structured DPU and dates from announcement text."""
    if not settings.GROQ_API_KEY:
        return None

    today_str = date.today().isoformat()
    prompt = f"""Extract quarterly distribution / DPU or upcoming board meeting details from this corporate announcement for {name} ({symbol}):
"{announcement_text[:1800]}"
Today is {today_str}.

Return ONLY a valid JSON object with keys:
- "declared": boolean (true if DPU or distribution has been officially approved / declared in recent meeting)
- "dpu": number (e.g. 6.67 or 5.70; positive number if declared, or null if only meeting is scheduled)
- "record_date": string in YYYY-MM-DD format (if declared or scheduled) or null
- "payout_date": string in YYYY-MM-DD format (if declared or ~7-10 days after record date) or null
- "board_meeting_scheduled": boolean (true if a future/upcoming board meeting is scheduled to consider results/distribution)
- "board_meeting_date": string in YYYY-MM-DD format (if meeting is announced) or null
- "note": concise 1-sentence summary of the announcement
"""
    system_instruction = "You are a quantitative financial parser. Output ONLY valid raw JSON with no markdown formatting, no code fences, and no surrounding text."

    try:
        from modules.ai.copilot import GenAIPortfolioCopilot
        copilot = GenAIPortfolioCopilot()
        raw_reply = copilot._execute_groq(prompt, system_instruction, "", target_model="openai/gpt-oss-120b")
        cleaned = raw_reply.strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        data = json.loads(cleaned)
        return data
    except Exception as e:
        logger.warning(f"[REIT Auto-Resolver] AI parsing failed for {symbol}: {e}")
    return None


def resolve_pending_reit_meetings(master_disclosures: Dict[str, Any], force: bool = False) -> Dict[str, Any]:
    """
    Autonomous progression pipeline:
    1. For BOARD_MEETING_SCHEDULED where board_meeting_date <= today:
       Checks for declared DPU -> auto-promotes to CONFIRMED_ANNOUNCED (Table B -> Table A).
    2. For PROJECTED_RUNRATE (Table C):
       Checks for new board meeting intimations -> promotes to BOARD_MEETING_SCHEDULED (Table C -> Table B),
       or directly to CONFIRMED_ANNOUNCED if DPU already approved (Table C -> Table A).
    """
    global _LAST_AUTO_RESOLVE_TS
    now = datetime.now()

    # Throttle automatic background executions unless force=True
    if not force and _LAST_AUTO_RESOLVE_TS:
        elapsed = (now - _LAST_AUTO_RESOLVE_TS).total_seconds()
        if elapsed < AUTO_RESOLVE_COOLDOWN_SECONDS:
            return master_disclosures

    _LAST_AUTO_RESOLVE_TS = now
    today = date.today()
    updated = False

    for sym, meta in master_disclosures.items():
        status = meta.get("payout_status")
        name = meta.get("name", sym)

        # -------------------------------------------------------------
        # Track 1: Board meeting date has arrived or passed (<= today)
        # -------------------------------------------------------------
        if status == "BOARD_MEETING_SCHEDULED":
            bm_date_str = meta.get("board_meeting_date")
            if not bm_date_str:
                continue

            try:
                bm_date = datetime.strptime(bm_date_str, "%Y-%m-%d").date()
            except Exception:
                continue

            if bm_date <= today:
                logger.info(f"[REIT Auto-Resolver] 🔍 Checking board meeting outcome for {name} ({sym}) - scheduled {bm_date_str}...")
                ann_text = fetch_screener_announcements(sym)
                if not ann_text:
                    continue

                keywords = ["dpu", "distribution", "dividend", "q2", "results", "record date"]
                if any(k in ann_text.lower() for k in keywords):
                    parsed = extract_distribution_with_ai(sym, name, ann_text)
                    if parsed and parsed.get("declared") and float(parsed.get("dpu", 0.0) or 0.0) > 0:
                        dpu_val = round(float(parsed["dpu"]), 3)
                        rec_date = parsed.get("record_date") or meta.get("record_date") or today.isoformat()
                        payout_date = parsed.get("payout_date") or (datetime.strptime(rec_date, "%Y-%m-%d").date() + timedelta(days=8)).isoformat()
                        note_str = parsed.get("note") or f"Declared {today.strftime('%d %b %Y')}: DPU ₹{dpu_val}/unit. Record date {rec_date}."

                        meta["payout_status"] = "CONFIRMED_ANNOUNCED"
                        meta["dpu"] = dpu_val
                        meta["record_date"] = rec_date
                        meta["payout_date"] = payout_date
                        meta["announcement_date"] = today.isoformat()
                        meta["note"] = note_str
                        if "board_meeting_date" in meta:
                            del meta["board_meeting_date"]

                        logger.info(f"[REIT Auto-Resolver] 🎉 AUTO-CONFIRMED {name} ({sym}): DPU ₹{dpu_val}, Record Date: {rec_date}")
                        updated = True

        # -------------------------------------------------------------
        # Track 2: Run-Rate projected items (Table C) - check for newly scheduled meetings or direct declarations
        # -------------------------------------------------------------
        elif status == "PROJECTED_RUNRATE":
            ann_text = fetch_screener_announcements(sym)
            if not ann_text:
                continue

            keywords = ["board meeting", "dpu", "distribution", "financial results", "record date"]
            if any(k in ann_text.lower() for k in keywords):
                parsed = extract_distribution_with_ai(sym, name, ann_text)
                if not parsed:
                    continue

                # Case 2a: Direct DPU Declaration
                if parsed.get("declared") and float(parsed.get("dpu", 0.0) or 0.0) > 0:
                    dpu_val = round(float(parsed["dpu"]), 3)
                    rec_date = parsed.get("record_date") or (today + timedelta(days=5)).isoformat()
                    payout_date = parsed.get("payout_date") or (datetime.strptime(rec_date, "%Y-%m-%d").date() + timedelta(days=8)).isoformat()

                    meta["payout_status"] = "CONFIRMED_ANNOUNCED"
                    meta["dpu"] = dpu_val
                    meta["record_date"] = rec_date
                    meta["payout_date"] = payout_date
                    meta["announcement_date"] = today.isoformat()
                    meta["note"] = parsed.get("note") or f"Declared {today.strftime('%d %b %Y')}: DPU ₹{dpu_val}/unit."
                    if "board_meeting_date" in meta:
                        del meta["board_meeting_date"]
                    logger.info(f"[REIT Auto-Resolver] 🎉 AUTO-CONFIRMED {name} ({sym}) from Run-Rate: DPU ₹{dpu_val}")
                    updated = True

                # Case 2b: Board Meeting Scheduled
                elif parsed.get("board_meeting_scheduled") and parsed.get("board_meeting_date"):
                    new_bm_date = parsed["board_meeting_date"]
                    meta["payout_status"] = "BOARD_MEETING_SCHEDULED"
                    meta["board_meeting_date"] = new_bm_date
                    meta["note"] = parsed.get("note") or f"Board Meeting scheduled for {new_bm_date} to declare Q2 DPU."
                    if parsed.get("record_date"):
                        meta["record_date"] = parsed["record_date"]
                    logger.info(f"[REIT Auto-Resolver] 📅 AUTO-INTIMATED Board Meeting for {name} ({sym}) on {new_bm_date}")
                    updated = True

    if updated:
        save_persisted_reit_disclosures(master_disclosures)

    return master_disclosures
