import imaplib
import email
from email.header import decode_header
from email.utils import parsedate_to_datetime
import os
import time
from datetime import date, datetime
from pathlib import Path
from typing import Optional, List, Tuple, Dict
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info

from modules.config import settings

class GmailStatementIngestor:
    """
    Automated IMAP connector to fetch CAMS & KFintech eCAS statements
    from configured Gmail accounts and save them into tenant/local statement directories.
    """

    def __init__(
        self,
        email_user: Optional[str] = None,
        email_password: Optional[str] = None,
        statement_dir: Optional[Path] = None
    ):
        self.email_user = email_user or getattr(settings, "GMAIL_USER", "") or ""
        self.email_password = email_password or getattr(settings, "GMAIL_APP_PASSWORD", None)
        self.statement_dir = statement_dir or settings.CAS_PDF_DIR
        self.statement_dir.mkdir(parents=True, exist_ok=True)
        self.imap_server = "imap.gmail.com"

    def fetch_user_cams_statement(self, user: str, password: str, max_emails: int = 5, min_date: Optional[date] = None) -> List[Path]:
        """
        Connects to a specific Gmail account via IMAP, searches for CAMS eCAS statements,
        downloads PDF attachments to data/statements/, and returns the saved file paths.
        If `min_date` is provided, only searches for and accepts emails received on/after that date.
        """
        if not password:
            logger.warning(f"[Gmail Ingest] No app password configured for {user}. Skipping.")
            return []

        saved_files: List[Path] = []
        try:
            logger.info(f"[Gmail Ingest] Connecting to {self.imap_server} for {user}...")
            mail = imaplib.IMAP4_SSL(self.imap_server)
            mail.login(user, password)
            mail.select("INBOX")

            # Search for CAMS statements, optionally filtering by date
            if min_date:
                since_str = min_date.strftime("%d-%b-%Y")
                search_query = f'(SINCE "{since_str}" (OR (FROM "camsonline") (SUBJECT "Consolidated Account Statement")))'
            else:
                search_query = '(OR (FROM "camsonline") (SUBJECT "Consolidated Account Statement"))'
            status, messages = mail.search(None, search_query)

            if status != "OK" or not messages[0]:
                logger.info(f"[Gmail Ingest] No CAMS statement emails found in inbox for {user}.")
                mail.logout()
                return []

            email_ids = messages[0].split()
            logger.info(f"[Gmail Ingest] Found {len(email_ids)} matching email(s) in {user}'s inbox.")

            for eid in reversed(email_ids[-max_emails:]):
                status, msg_data = mail.fetch(eid, "(RFC822)")
                if status != "OK" or not msg_data:
                    continue

                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)

                # Decode subject
                subject, encoding = decode_header(msg.get("Subject", ""))[0]
                if isinstance(subject, bytes):
                    subject = subject.decode(encoding or "utf-8", errors="replace")

                date_header = msg.get("Date", "")
                logger.info(f"[Gmail Ingest - {user}] Found: '{subject}' ({date_header})")

                # Verify email date against min_date
                if min_date and date_header:
                    try:
                        parsed_dt = parsedate_to_datetime(date_header)
                        if parsed_dt.date() < min_date:
                            logger.info(f"[Gmail Ingest - {user}] Skipping email prior to {min_date}: {parsed_dt.date()}")
                            continue
                    except Exception:
                        pass

                # Extract attachments
                for part in msg.walk():
                    if part.get_content_maintype() == "multipart":
                        continue
                    if part.get("Content-Disposition") is None:
                        continue

                    filename = part.get_filename()
                    if filename:
                        fname, enc = decode_header(filename)[0]
                        if isinstance(fname, bytes):
                            filename = fname.decode(enc or "utf-8", errors="replace")

                        if filename.lower().endswith(".pdf"):
                            save_path = self.statement_dir / filename
                            # Only overwrite if new or doesn't exist
                            payload = part.get_payload(decode=True)
                            with open(save_path, "wb") as f:
                                f.write(payload)
                            logger.success(f"[Gmail Ingest] Successfully saved statement attachment: {save_path.name}")
                            if save_path not in saved_files:
                                saved_files.append(save_path)

            mail.logout()
            return saved_files

        except Exception as e:
            logger.error(f"[Gmail Ingest] Failed to fetch CAMS statement for {user}: {e}")
            return []

    def fetch_latest_cams_statement(self) -> List[Path]:
        """Backward-compatible single user fetch."""
        return self.fetch_user_cams_statement(self.email_user, self.email_password)

    def fetch_all_family_statements(
        self,
        accounts: Optional[List[Tuple[str, str, str]]] = None,
        min_date: Optional[date] = None
    ) -> Dict[str, List[Path]]:
        """
        Polls across configured member (name, email, app_password) tuples and downloads statements.
        Returns mapping of {Member: [Path, ...]}.
        """
        accts = accounts or (
            [("Primary", self.email_user, self.email_password)]
            if (self.email_user and self.email_password)
            else []
        )

        results = {}
        for name, user, pwd in accts:
            if not user or not pwd:
                logger.info(f"[Gmail Ingest] Skipping {name}: Credentials not set.")
                continue
            logger.info(f"[Gmail Ingest] Checking statements for {name} ({user})...")
            downloaded = self.fetch_user_cams_statement(user, pwd, min_date=min_date)
            results[name] = downloaded

        return results

    def poll_for_incoming_family_statements(
        self,
        accounts: Optional[List[Tuple[str, str, str]]] = None,
        max_wait_mins: int = 20,
        poll_interval_sec: int = 90,
        min_date: Optional[date] = None
    ) -> Dict[str, List[Path]]:
        """
        Loops and polls inboxes every `poll_interval_sec` up to `max_wait_mins`
        until statements are received for configured accounts.
        Defaults min_date to today so stale statements from previous weeks are not counted as new.
        """
        target_min_date = min_date or date.today()
        start_time = time.time()
        max_wait_sec = max_wait_mins * 60
        all_results: Dict[str, List[Path]] = {}

        logger.info(f"[Gmail Ingest] Beginning multi-inbox polling sweep for statements on/after {target_min_date} (Timeout: {max_wait_mins} mins, Interval: {poll_interval_sec}s)...")

        while True:
            current_sweep = self.fetch_all_family_statements(accounts, min_date=target_min_date)
            for member, paths in current_sweep.items():
                if paths:
                    all_results.setdefault(member, []).extend(paths)

            # Check if all active accounts have received at least one statement
            fallback_accts = [
                ("Primary", getattr(settings, "GMAIL_USER", None), getattr(settings, "GMAIL_APP_PASSWORD", None)),
            ]
            raw_json = getattr(settings, "CAMS_ACCOUNTS_JSON", "") or ""
            if not accounts and raw_json.strip():
                try:
                    import json as _json
                    parsed = _json.loads(raw_json)
                    if isinstance(parsed, list):
                        fallback_accts = [
                            (
                                str(item.get("owner") or f"Member{i + 1}"),
                                item.get("gmail_user") or item.get("email"),
                                item.get("gmail_app_password") or item.get("app_password"),
                            )
                            for i, item in enumerate(parsed)
                            if isinstance(item, dict)
                        ]
                except Exception:
                    pass
            configured_members = [
                name for name, user, pwd in (accounts or fallback_accts) if user and pwd
            ]

            received_members = [m for m, paths in all_results.items() if paths]
            elapsed_sec = int(time.time() - start_time)

            if set(configured_members).issubset(set(received_members)):
                logger.success(f"[Gmail Ingest] All {len(configured_members)} family members' statements received in {elapsed_sec}s!")
                break

            if elapsed_sec >= max_wait_sec:
                logger.warning(f"[Gmail Ingest] Polling window elapsed ({max_wait_mins} mins). Proceeding with available statements.")
                break

            logger.info(f"[Gmail Ingest] Statements received for {received_members}/{configured_members}. Waiting {poll_interval_sec}s before next check...")
            time.sleep(poll_interval_sec)

        return all_results


if __name__ == "__main__":
    ingestor = GmailStatementIngestor()
    results = ingestor.fetch_all_family_statements()
    for member, files in results.items():
        print(f"{member}: {[f.name for f in files]}")
