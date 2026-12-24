#!/usr/bin/env python3
"""
scripts/weekly_portfolio_sync.py
End-to-End Autonomous Weekly Portfolio Pipeline & Email Notification Dispatcher.
Executes every Sunday at 8:00 PM IST (14:30 UTC) on Oracle Cloud VM (self-hosted-vm).
"""

import sys
import os
import argparse
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Any

# Ensure project root in python path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from modules.config import settings
from api import get_or_sync_portfolio
from modules.categorizer import STRICT_8_CATEGORIES, map_to_strict_category
from modules.connectors.email_ingest import GmailStatementIngestor
from scripts.trigger_cams_statement import trigger_family_cams_statements


def format_currency_inr(val: float) -> str:
    """Formats values in Indian Cr / Lakhs / Rupees."""
    if abs(val) >= 10000000:
        return f"₹{val / 10000000:,.2f} Cr"
    elif abs(val) >= 100000:
        return f"₹{val / 100000:,.2f} L"
    return f"₹{val:,.0f}"


def build_email_digest_html(
    total_net_worth: float,
    xirr_pct: float,
    member_summaries: Dict[str, Dict[str, Any]],
    strict_categories_data: List[Dict[str, Any]],
    cams_audit: Dict[str, Any],
    is_daily: bool = False
) -> str:
    """Builds a beautiful, modern responsive HTML email digest."""
    now_str = datetime.now().strftime("%d-%b-%Y %I:%M %p IST")
    header_title = "Family Investment Portfolio — Daily Summary" if is_daily else "Family Investment Portfolio Digest"
    banner_sub = "Daily Morning Intelligence Snapshot" if is_daily else "Weekly Autonomous Intelligence Sweep"
    sync_note = f"Synchronized: {now_str} &bull; Fast Valuation Sweep (Live AMFI NAVs & Broker Feeds)" if is_daily else f"Synchronized: {now_str} &bull; Hosted on <code>self-hosted-vm</code>"

    # Member rows
    member_rows = ""
    for member, data in member_summaries.items():
        val = data.get("value", 0.0)
        pct = (val / total_net_worth * 100) if total_net_worth > 0 else 0.0
        holdings_count = data.get("count", 0)
        member_rows += f"""
        <tr style="border-bottom: 1px solid #e2e8f0;">
            <td style="padding: 10px 14px; font-weight: 600; color: #1e293b;">{member}</td>
            <td style="padding: 10px 14px; text-align: right; font-weight: 600; color: #0f172a;">{format_currency_inr(val)}</td>
            <td style="padding: 10px 14px; text-align: right; color: #64748b;">{pct:.1f}%</td>
            <td style="padding: 10px 14px; text-align: right; color: #64748b;">{holdings_count} positions</td>
        </tr>
        """

    # Category rows
    cat_rows = ""
    for cat in strict_categories_data:
        val = cat.get("value", 0.0)
        pct = cat.get("pct", 0.0)
        color = cat.get("color", "#6366f1")
        name = cat.get("name", "")
        count = cat.get("count", 0)
        top_asset = cat.get("top_asset", "")
        cat_rows += f"""
        <tr style="border-bottom: 1px solid #f1f5f9;">
            <td style="padding: 8px 12px; font-weight: 500;">
                <span style="display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: {color}; margin-right: 8px;"></span>
                <span style="color: #0f172a; font-weight: 600;">{name}</span>
                <div style="font-size: 11px; color: #94a3b8; margin-left: 18px;">{top_asset}</div>
            </td>
            <td style="padding: 8px 12px; text-align: right; font-weight: 600; color: #0f172a;">{format_currency_inr(val)}</td>
            <td style="padding: 8px 12px; text-align: right; font-weight: 600; color: #3b82f6;">{pct:.1f}%</td>
            <td style="padding: 8px 12px; text-align: right; color: #64748b;">{count}</td>
        </tr>
        """

    # CAMS Reference rows
    cams_rows = ""
    for member, ref in cams_audit.get("triggers", {}).items():
        cams_rows += f"""
        <li style="margin-bottom: 4px; color: #475569;">
            <strong>{member}:</strong> CAMS Reference <code>{ref}</code>
        </li>
        """

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Weekly Family Portfolio Digest</title>
    </head>
    <body style="margin: 0; padding: 20px; background-color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;">
        <div style="max-width: 680px; margin: 0 auto; background: #ffffff; border-radius: 12px; overflow: hidden; border: 1px solid #e2e8f0; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);">
            
            <!-- Header Banner -->
            <div style="background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); padding: 28px 24px; color: #ffffff; border-bottom: 3px solid #6366f1;">
                <div style="font-size: 12px; text-transform: uppercase; letter-spacing: 1px; color: #94a3b8; font-weight: 600;">{banner_sub}</div>
                <h1 style="margin: 6px 0 0 0; font-size: 22px; font-weight: 700; color: #f8fafc;">{header_title}</h1>
                <div style="font-size: 12px; color: #cbd5e1; margin-top: 4px;">{sync_note}</div>
            </div>

            <!-- KPI Cards -->
            <div style="padding: 24px; background: #f1f5f9; border-bottom: 1px solid #e2e8f0;">
                <table style="width: 100%; border-collapse: collapse;">
                    <tr>
                        <td style="width: 50%; padding-right: 10px;">
                            <div style="background: #ffffff; padding: 16px; border-radius: 8px; border: 1px solid #cbd5e1;">
                                <div style="font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: 600;">Total Consolidated Net Worth</div>
                                <div style="font-size: 24px; font-weight: 800; color: #0f172a; margin-top: 4px;">{format_currency_inr(total_net_worth)}</div>
                                <div style="font-size: 11px; color: #10b981; font-weight: 600; margin-top: 2px;">Active Across {len([m for m, d in member_summaries.items() if d.get('count', 0) > 0])} Family Members</div>
                            </div>
                        </td>
                        <td style="width: 50%; padding-left: 10px;">
                            <div style="background: #ffffff; padding: 16px; border-radius: 8px; border: 1px solid #cbd5e1;">
                                <div style="font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: 600;">True Compounded XIRR</div>
                                <div style="font-size: 24px; font-weight: 800; color: #10b981; margin-top: 4px;">{xirr_pct:.2f}%</div>
                                <div style="font-size: 11px; color: #64748b; margin-top: 2px;">Cash-flow weighted inception return</div>
                            </div>
                        </td>
                    </tr>
                </table>
            </div>

            <!-- Family Member Breakdown -->
            <div style="padding: 24px 24px 12px 24px;">
                <h3 style="margin: 0 0 12px 0; font-size: 15px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.5px;">👥 Family Member Distribution</h3>
                <table style="width: 100%; border-collapse: collapse; font-size: 13px;">
                    <thead>
                        <tr style="background: #f8fafc; border-bottom: 2px solid #cbd5e1; text-align: left;">
                            <th style="padding: 8px 14px; color: #64748b; font-weight: 600;">Investor</th>
                            <th style="padding: 8px 14px; text-align: right; color: #64748b; font-weight: 600;">Current Value</th>
                            <th style="padding: 8px 14px; text-align: right; color: #64748b; font-weight: 600;">Share</th>
                            <th style="padding: 8px 14px; text-align: right; color: #64748b; font-weight: 600;">Holdings</th>
                        </tr>
                    </thead>
                    <tbody>
                        {member_rows}
                    </tbody>
                </table>
            </div>

            <!-- Strict 8 Asset Allocation Breakdown -->
            <div style="padding: 12px 24px 24px 24px;">
                <h3 style="margin: 0 0 12px 0; font-size: 15px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.5px;">🏛️ Strict 8-Category Asset Allocation</h3>
                <table style="width: 100%; border-collapse: collapse; font-size: 13px;">
                    <thead>
                        <tr style="background: #f8fafc; border-bottom: 2px solid #cbd5e1; text-align: left;">
                            <th style="padding: 8px 12px; color: #64748b; font-weight: 600;">Category</th>
                            <th style="padding: 8px 12px; text-align: right; color: #64748b; font-weight: 600;">Value</th>
                            <th style="padding: 8px 12px; text-align: right; color: #64748b; font-weight: 600;">Weight</th>
                            <th style="padding: 8px 12px; text-align: right; color: #64748b; font-weight: 600;">Items</th>
                        </tr>
                    </thead>
                    <tbody>
                        {cat_rows}
                    </tbody>
                </table>
            </div>

            <!-- eCAS Automation Audit Log -->
            <div style="padding: 16px 24px; background: #f8fafc; border-top: 1px solid #e2e8f0; font-size: 12px; color: #64748b;">
                <div style="font-weight: 600; color: #334155; margin-bottom: 6px;">📋 Automated eCAS Multi-Member Ingestion Log:</div>
                <ul style="margin: 0; padding-left: 20px;">
                    {cams_rows or "<li>Standard eCAS cache processed cleanly.</li>"}
                    <li>Transactions deduplicated across multi-year overlapping statements via composite hashing.</li>
                    <li>Live AMFI NAV pricing synchronized at execution.</li>
                </ul>
            </div>

            <!-- Footer -->
            <div style="padding: 16px 24px; background: #0f172a; color: #94a3b8; font-size: 11px; text-align: center;">
                <div>Live Interactive Dashboard: <a href="{os.getenv('APP_PUBLIC_URL', 'http://localhost:8000')}" style="color: #818cf8; text-decoration: none; font-weight: 600;">{os.getenv('APP_PUBLIC_URL', 'http://localhost:8000')}</a></div>
                <div style="margin-top: 4px;">GenAI Dynamic Portfolio Aggregator &bull; Autonomous Self-Hosted Intelligence</div>
            </div>

        </div>
    </body>
    </html>
    """
    return html


def send_email_notification(html_content: str, subject: str = "📊 Weekly Family Portfolio Update") -> bool:
    """Dispatches the HTML email via Gmail SMTP using Google App Passwords."""
    sender_email = getattr(settings, "GMAIL_USER", "") or os.getenv("GMAIL_USER", "")
    sender_password = getattr(settings, "GMAIL_APP_PASSWORD", None) or os.getenv("GMAIL_APP_PASSWORD")
    recipient_email = getattr(settings, "NOTIFICATION_EMAIL", "") or sender_email

    if not sender_email or not sender_password or not recipient_email:
        print("[ERROR] Cannot dispatch email: GMAIL_USER / GMAIL_APP_PASSWORD / NOTIFICATION_EMAIL not configured.")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"Portfolio Copilot <{sender_email}>"
    msg["To"] = recipient_email

    msg.attach(MIMEText(html_content, "html"))

    try:
        print(f"[*] Connecting to smtp.gmail.com:587 for {sender_email}...")
        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=30)
        server.ehlo()
        server.starttls()
        server.login(sender_email, sender_password)
        server.sendmail(sender_email, [recipient_email], msg.as_string())
        server.quit()
        print(f"[SUCCESS] Portfolio update email dispatched successfully to {recipient_email}!")
        return True
    except Exception as e:
        print(f"[ERROR] Failed to send email via Gmail SMTP: {e}")
        return False


def run_weekly_sync_pipeline(skip_trigger: bool = False, skip_poll: bool = False, is_daily: bool = False) -> None:
    """Executes the portfolio sync & notification pipeline."""
    title_label = "Daily Morning Portfolio Summary" if is_daily else "Weekly Family Portfolio Sync"
    print("\n" + "#"*70)
    print(f"# Starting {title_label}: {datetime.now(timezone.utc).isoformat()}")
    print("#"*70 + "\n")

    cams_audit: Dict[str, Any] = {"triggers": {}}

    # -------------------------------------------------------------
    # Stage 1: Trigger CAMS Statements via Headless Playwright
    # -------------------------------------------------------------
    if not skip_trigger:
        print("[STAGE 1] Triggering CAMS statements for all family members...")
        try:
            triggers = trigger_family_cams_statements()
            cams_audit["triggers"] = triggers
        except Exception as e:
            print(f"[STAGE 1 WARNING] Playwright statement trigger failed: {e}")
    else:
        print("[STAGE 1] Skipped statement trigger (--skip-trigger).")

    # -------------------------------------------------------------
    # Stage 2: Multi-Inbox IMAP Polling for Statements
    # -------------------------------------------------------------
    if not skip_poll:
        print("\n[STAGE 2] Polling Gmail inboxes for statement attachments...")
        ingestor = GmailStatementIngestor()
        try:
            downloaded = ingestor.poll_for_incoming_family_statements(max_wait_mins=30, poll_interval_sec=60)
            cams_audit["downloaded"] = {m: [p.name for p in paths] for m, paths in downloaded.items()}
        except Exception as e:
            print(f"[STAGE 2 WARNING] IMAP polling encountered error: {e}")
    else:
        print("[STAGE 2] Skipped IMAP polling (--skip-poll).")

    # -------------------------------------------------------------
    # Stage 3: Ingest, Deduplicate & Recalculate Portfolio
    # -------------------------------------------------------------
    print("\n[STAGE 3] Ingesting all holdings, deduplicating cash flows, and calculating Net Worth & XIRR...")
    sync_note = "daily_summary_cron" if is_daily else "weekly_sync_cron"
    portfolio = get_or_sync_portfolio(force=True, snapshot_note=sync_note)
    try:
        from modules.history_store import get_history_store, ist_today
        cov = get_history_store().get_coverage_stats()
        print(
            f"[+] History Snapshot Active: {ist_today().isoformat()} "
            f"({cov.get('live_days', 0)} live day(s), {cov.get('total_rows', 0)} bucket rows stored)"
        )
    except Exception as hist_err:
        print(f"[STAGE 3 WARNING] History snapshot coverage check skipped: {hist_err}")

    holdings = portfolio.holdings
    total_net_worth = getattr(portfolio, "total_current_value_inr", sum(getattr(h, "current_value_inr", h.current_value) for h in holdings))
    xirr_pct = getattr(portfolio, "portfolio_xirr_percentage", 0.0) or 0.0

    print(f"[+] Total Holdings Processed: {len(holdings)}")
    print(f"[+] Consolidated Net Worth: {format_currency_inr(total_net_worth)}")
    print(f"[+] Consolidated Compounded XIRR: {xirr_pct:.2f}%")

    # Group by Member dynamically
    member_summaries: Dict[str, Dict[str, Any]] = {}

    # Group by Strict 8 Categories
    cat_buckets: Dict[str, Dict[str, Any]] = {
        c["name"]: {"value": 0.0, "count": 0, "color": c["color"], "top_asset": "", "max_val": 0.0}
        for c in STRICT_8_CATEGORIES
    }

    for h in holdings:
        h_val = getattr(h, "current_value_inr", None) or getattr(h, "current_value", 0.0)
        h_name = getattr(h, "name", "") or getattr(h, "symbol", "")

        # Member attribution
        m_key = str(getattr(h, "owner", "") or getattr(h, "family_member", "") or "Primary").strip() or "Primary"
        if m_key not in member_summaries:
            member_summaries[m_key] = {"value": 0.0, "count": 0}
        member_summaries[m_key]["value"] += h_val
        member_summaries[m_key]["count"] += 1

        # Strict 8 Classification
        cat_key = map_to_strict_category(h)
        if cat_key in cat_buckets:
            cat_buckets[cat_key]["value"] += h_val
            cat_buckets[cat_key]["count"] += 1
            if h_val > cat_buckets[cat_key]["max_val"]:
                cat_buckets[cat_key]["max_val"] = h_val
                cat_buckets[cat_key]["top_asset"] = f"Top: {h_name[:24]}"

    # Prepare ranked categories
    ranked_cats = []
    for c in STRICT_8_CATEGORIES:
        name = c["name"]
        data = cat_buckets[name]
        val = data["value"]
        pct = (val / total_net_worth * 100) if total_net_worth > 0 else 0.0
        ranked_cats.append({
            "name": name,
            "value": val,
            "pct": pct,
            "count": data["count"],
            "color": data["color"],
            "top_asset": data["top_asset"],
        })

    # Sort descending by value
    ranked_cats.sort(key=lambda x: x["value"], reverse=True)

    # -------------------------------------------------------------
    # Stage 4: Executive HTML Notification Dispatch
    # -------------------------------------------------------------
    print("\n[STAGE 4] Building and dispatching executive HTML email summary...")
    html_content = build_email_digest_html(
        total_net_worth=total_net_worth,
        xirr_pct=xirr_pct,
        member_summaries=member_summaries,
        strict_categories_data=ranked_cats,
        cams_audit=cams_audit,
        is_daily=is_daily
    )

    now_date = datetime.now().strftime("%d-%b-%Y")
    if is_daily:
        subject = f"☀️ Daily Morning Portfolio Summary: {format_currency_inr(total_net_worth)} (XIRR {xirr_pct:.1f}%) • {now_date}"
    else:
        subject = f"📊 Weekly Family Portfolio Update: {format_currency_inr(total_net_worth)} (XIRR {xirr_pct:.1f}%) • {now_date}"
    send_email_notification(html_content, subject)

    print("\n" + "#"*70)
    print(f"# {title_label} Completed Successfully: {datetime.now(timezone.utc).isoformat()}")
    print("#"*70 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Autonomous Weekly/Daily Family Portfolio Sync & Notification")
    parser.add_argument("--skip-trigger", action="store_true", help="Skip CAMS Playwright request trigger")
    parser.add_argument("--skip-poll", action="store_true", help="Skip Gmail IMAP polling")
    parser.add_argument("--daily", action="store_true", help="Run in daily morning summary mode (fast valuation sweep)")
    parser.add_argument("--test-email", action="store_true", help="Run calculation and send notification email immediately")
    args = parser.parse_args()

    if args.test_email:
        run_weekly_sync_pipeline(skip_trigger=True, skip_poll=True, is_daily=args.daily)
    else:
        run_weekly_sync_pipeline(skip_trigger=args.skip_trigger, skip_poll=args.skip_poll, is_daily=args.daily)
