#!/usr/bin/env python3
"""
scripts/trigger_cams_statement.py
Automated Headless Browser eCAS Statement Trigger via CAMS Online.
Reads configured (name, email, pdf_password) accounts from environment / caller.
"""

import sys
import time
import os
import re
from typing import Dict, List, Optional, Tuple
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from modules.config import settings

CAMS_URL = "https://www.camsonline.com/Investors/Statements/Consolidated-Account-Statement"

DEFAULT_FAMILY_ACCOUNTS = [
    item for item in [
        {
            "name": os.getenv("CAMS_PRIMARY_NAME", "Primary"),
            "email": os.getenv("CAMS_PRIMARY_EMAIL", getattr(settings, "GMAIL_USER", "")),
            "password": os.getenv("CAMS_PRIMARY_PASSWORD", getattr(settings, "CAS_PDF_PASSWORD", "")),
        }
    ]
    if item["email"] and item["password"]
]


def trigger_single_cams_statement(page, name: str, email: str, password: str, screenshot_dir: Optional[Path] = None) -> Optional[str]:
    """
    Automates submission of a single eCAS request for a given email and password.
    Returns the CAMS reference ID if captured, or confirmation notice.
    """
    print(f"\n{'='*60}")
    print(f"[*] Triggering eCAS request for {name} ({email})...")
    print(f"{'='*60}")

    print(f"[*] Navigating to {CAMS_URL}...")
    page.goto(CAMS_URL, wait_until="networkidle", timeout=60000)
    time.sleep(3)

    if screenshot_dir:
        page.screenshot(path=str(screenshot_dir / f"{name}_01_initial.png"))

    # Dismiss any promotional popup overlays or backdrops
    print("[*] Dismissing promotional overlays & banners...")
    page.keyboard.press("Escape")
    time.sleep(0.5)
    page.evaluate("""() => {
        document.querySelectorAll('.cdk-overlay-backdrop').forEach(el => el.remove());
        document.querySelectorAll('.cdk-overlay-container dialog, .cdk-global-overlay-wrapper, img.navi_banner').forEach(el => el.remove());
    }""")
    time.sleep(1)

    # 1. Select 'Detailed (includes transaction listing)'
    print("[*] Selecting 'Detailed' statement...")
    try:
        detailed_elem = page.locator("mat-radio-button:has-text('Detailed'), label:has-text('Detailed'), text=Detailed (includes transaction listing)").first
        if detailed_elem.is_visible(timeout=3000):
            detailed_elem.click(force=True)
        else:
            page.locator("input[value='detailed']").check(force=True)
    except Exception as e:
        print(f"[-] Detailed fallback: {e}")
        page.locator("input[value='detailed']").check(force=True)

    time.sleep(2)

    # 2. Select 'Since Inception' if available
    try:
        inception = page.locator("mat-radio-button:has-text('Since Inception'), label:has-text('Since Inception'), text=Since Inception").first
        if inception.is_visible(timeout=2000):
            inception.click(force=True)
            print("[+] Selected 'Since Inception'")
            time.sleep(1)
    except Exception:
        pass

    # 3. Enter Email
    print(f"[*] Entering email: {email}...")
    email_input = page.locator("input[formcontrolname='email'], input[placeholder*='email' i], input[type='email'], input[name*='email' i]").first
    email_input.scroll_into_view_if_needed()
    email_input.click(force=True)
    email_input.fill("")
    email_input.press_sequentially(email, delay=35)
    time.sleep(0.5)

    # 4. Fill Password and Confirm Password
    print(f"[*] Entering encryption password...")
    pwd_inputs = page.locator("input[type='password']").all()
    if len(pwd_inputs) >= 2:
        pwd_inputs[0].click(force=True)
        pwd_inputs[0].fill("")
        pwd_inputs[0].press_sequentially(password, delay=35)
        time.sleep(0.3)
        pwd_inputs[1].click(force=True)
        pwd_inputs[1].fill("")
        pwd_inputs[1].press_sequentially(password, delay=35)
    elif len(pwd_inputs) == 1:
        pwd_inputs[0].fill(password)
        try:
            page.locator("input[formcontrolname*='confirm' i], input[name*='confirm' i]").first.fill(password)
        except Exception:
            pass

    time.sleep(1)
    if screenshot_dir:
        page.screenshot(path=str(screenshot_dir / f"{name}_02_form_filled.png"))

    # 5. Click Submit
    print("[*] Submitting eCAS request form...")
    submit_btn = page.locator("button:has-text('Submit'), input[type='submit'], button[type='submit']").first
    submit_btn.scroll_into_view_if_needed()
    submit_btn.click(force=True)
    print("[+] Form submitted! Awaiting CAMS confirmation response...")

    # Wait for response modal/alert
    time.sleep(8)
    if screenshot_dir:
        page.screenshot(path=str(screenshot_dir / f"{name}_03_submitted.png"))

    # Extract reference ID or confirmation text
    ref_id = None
    page_text = page.locator("body").inner_text()
    
    # Check for CP reference ID pattern e.g. CP228967785
    match = re.search(r'\b(CP\d{8,12})\b', page_text)
    if match:
        ref_id = match.group(1)
        print(f"[SUCCESS] CAMS Reference ID captured for {name}: {ref_id}")
    else:
        # Check modal text
        for sel in [".cdk-overlay-container", ".modal", ".alert", "mat-dialog-container"]:
            for loc in page.locator(sel).all():
                if loc.is_visible():
                    txt = loc.inner_text().strip()
                    m2 = re.search(r'\b(CP\d{8,12})\b', txt)
                    if m2:
                        ref_id = m2.group(1)
                        print(f"[SUCCESS] CAMS Reference ID in modal for {name}: {ref_id}")
                        break
            if ref_id:
                break

    if not ref_id:
        print(f"[INFO] Request registered for {name}. Checking relevant response lines:")
        for line in page_text.splitlines():
            l = line.strip()
            if any(k in l.lower() for k in ['success', 'request', 'registered', 'email', 'processed', 'thank', 'reference', 'within']):
                print(f"  • {l}")
                if not ref_id and "reference" in l.lower():
                    ref_id = l

    return ref_id or "SUCCESS_REGISTERED"


def trigger_family_cams_statements(accounts: Optional[List[Dict[str, str]]] = None) -> Dict[str, str]:
    """
    Iterates through family accounts to request eCAS statements via Playwright.
    Returns mapping of {Member: RefID_or_Status}.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[ERROR] 'playwright' is not installed. Run: pip install playwright && playwright install chromium")
        return {}

    accts = accounts or DEFAULT_FAMILY_ACCOUNTS
    screenshot_dir = PROJECT_ROOT / "data" / "sync_snapshots"
    screenshot_dir.mkdir(parents=True, exist_ok=True)

    results = {}

    launch_args = [
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-dev-shm-usage",
    ]

    print("[*] Launching headless browser for CAMS automated requests...")
    with sync_playwright() as p:
        # Prefer system chromium or msedge if available
        browser = None
        if sys.platform == "win32":
            try:
                browser = p.chromium.launch(channel="msedge", headless=True, args=launch_args)
            except Exception:
                pass
        if not browser:
            browser = p.chromium.launch(headless=True, args=launch_args)

        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
            viewport={"width": 1366, "height": 900}
        )
        page = context.new_page()

        for acct in accts:
            name = acct.get("name", "Investor")
            email = acct.get("email")
            password = acct.get("password")
            if not email or not password:
                print(f"[SKIP] Account {name} missing email or password.")
                continue

            try:
                ref = trigger_single_cams_statement(page, name, email, password, screenshot_dir)
                results[name] = ref
            except Exception as e:
                print(f"[ERROR] Failed statement request for {name} ({email}): {e}")
                results[name] = f"ERROR: {e}"

            time.sleep(3)

        browser.close()

    print("\n" + "="*60)
    print("CAMS STATEMENT TRIGGER SUMMARY:")
    for name, status in results.items():
        print(f"  • {name}: {status}")
    print("="*60 + "\n")
    return results


if __name__ == "__main__":
    trigger_family_cams_statements()
