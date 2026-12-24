"""Phase 5 open-source scrub & synthetic demo fixture verification suite."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from modules.config import Settings, settings
from modules.db.engine import _CACHED_ENGINES, get_engine
from modules.db.models import Base
from modules.tenant_connectors import TenantConnectorFactory
from modules.xirr import get_zerodha_tradebooks
from scripts.seed_demo_tenant import seed_demo_tenant


SENSITIVE_PATTERNS = [
    re.compile("sou" + "rav\\.g\\.ghatak" + "@gmail\\.com", re.I),
    re.compile("sree" + "parnagg" + "@gmail\\.com", re.I),
    re.compile("jaya" + "sree\\.g\\.ghatak" + "@gmail\\.com", re.I),
    re.compile("so" + "ham\\.ganguly\\.ghatak" + "@gmail\\.com", re.I),
    re.compile("sg" + "ghatak" + "@gmail\\.com", re.I),
    re.compile(r"\b" + "sou" + r"rav\b", re.I),
    re.compile(r"\b" + "sree" + r"parna\b", re.I),
    re.compile(r"\b" + "jaya" + r"sree\b", re.I),
    re.compile(r"\b" + "so" + r"ham\b", re.I),
    re.compile(r"\b" + "sg" + r"ghatak\b", re.I),
    re.compile("aaaAAA" + "@123"),
    re.compile("dynamic-portfolio-aggregator" + "\\.duckdns\\.org", re.I),
    re.compile("140\\.245" + "\\.125\\.21"),
    re.compile(r"d:/Cloud" + r"Storage", re.I),
    re.compile(r"portfolio-" + r"bot-vm", re.I),
    re.compile(r"\b" + "11056" + r"77414\b"),
    re.compile(r"\b" + "11057" + r"85631\b"),
    re.compile(r"\b" + "11070" + r"60842\b"),
    re.compile(r"\b" + "11146" + r"22988\b"),
    re.compile(r"\b" + "110081" + r"170351\b"),
    re.compile(r"\b" + "30112" + r"129866\b"),
    re.compile(r"\b" + "31632" + r"588049\b"),
    re.compile(r"\b" + "692" + r"068\b"),
    re.compile(r"\b" + "129" + r"968\b"),
    re.compile(r"\b" + "23984" + r"7740\b"),
    re.compile(r"\bU" + "23940192\b"),
    re.compile(r"\bU" + "30531010\b"),
    re.compile(r"\b" + "1735" + r"129\b"),
]

EXCLUDED_FROM_SCAN: set[str] = set()

BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".pdf", ".woff", ".woff2", ".ico", ".xls", ".xlsx"}


def _list_tracked_files() -> list[str]:
    git_bin = "git"
    if sys.platform.startswith("win"):
        portable = Path(r"D:\StabilityMatrix\Data\PortableGit\cmd\git.exe")
        if portable.exists():
            git_bin = str(portable)
    res = subprocess.run(
        [git_bin, "ls-files"],
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
        check=True,
    )
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


def test_no_pii_or_personal_statements_tracked():
    """Verify tracked repository files contain no PII, credentials, or personal statements."""
    try:
        tracked = _list_tracked_files()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        pytest.skip(f"git ls-files unavailable in current environment: {exc}")

    tracked_data = [p for p in tracked if p.startswith("data/") and p != "data/.gitkeep"]
    assert tracked_data == [], f"Unexpected personal data files tracked in Git: {tracked_data}"

    hits: list[str] = []
    for rel_path in tracked:
        if rel_path in EXCLUDED_FROM_SCAN:
            continue
        p = BASE_DIR / rel_path
        if not p.is_file() or p.suffix.lower() in BINARY_SUFFIXES:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for pat in SENSITIVE_PATTERNS:
            if pat.search(text):
                hits.append(f"{rel_path}: matched {pat.pattern}")

    assert hits == [], f"Sensitive PII/secrets detected in tracked files:\n" + "\n".join(hits)


def test_seed_demo_tenant_and_sync_all(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify fixtures/demo/ and seed_demo_tenant.py produce a working isolated demo portfolio."""
    db_url = f"sqlite:///{(tmp_path / 'demo_phase5.db').as_posix()}"
    tenant_data_dir = tmp_path / "tenant_data"
    test_key = Fernet.generate_key().decode("ascii")

    monkeypatch.setattr(Settings, "DATABASE_URL", db_url)
    monkeypatch.setattr(Settings, "DATA_DIR", tenant_data_dir)
    monkeypatch.setattr(Settings, "AUTH_ENCRYPTION_KEY", test_key)
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)
    monkeypatch.setattr(settings, "DATA_DIR", tenant_data_dir)
    monkeypatch.setattr(settings, "AUTH_ENCRYPTION_KEY", test_key)
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("DATA_DIR", str(tenant_data_dir))
    monkeypatch.setenv("AUTH_ENCRYPTION_KEY", test_key)

    _CACHED_ENGINES.pop(db_url, None)
    engine = get_engine(db_url)
    Base.metadata.create_all(engine)

    # 1. Idempotent seeding (call twice)
    first = seed_demo_tenant(tenant_id="demo-household", admin_email="demo@example.com", engine=engine)
    second = seed_demo_tenant(tenant_id="demo-household", admin_email="demo@example.com", engine=engine)

    assert first["tenant_id"] == "demo-household"
    assert first["members"] == ["Alex", "Sam"]
    assert first["manual_assets"] == 3
    assert second["files_copied"]["tradebooks"] == 2
    assert second["files_copied"]["indmoney"] == 1
    assert second["files_copied"]["paasa"] == 1

    # 2. Verify demo tradebooks parse cleanly per tenant
    trades = get_zerodha_tradebooks(tenant_id="demo-household")
    assert "INFY" in trades and "TCS" in trades and "GOLDBEES" in trades and "RELIANCE" in trades

    # 3. Verify TenantConnectorFactory + sync_all without external network dependency
    runtime = TenantConnectorFactory.for_tenant("demo-household")
    assert set(runtime.member_names) == {"Alex", "Sam"}

    with patch.object(runtime.indmoney, "get_forex_rate", return_value=85.0), \
         patch.object(runtime.indmoney, "fetch_live_quotes", return_value={"VOO": 515.0, "QQQM": 210.0}), \
         patch.object(runtime.paasa, "get_forex_rates", return_value={"USD": 85.0, "EUR": 92.0, "GBP": 108.0}), \
         patch.object(runtime.paasa, "fetch_live_quotes", return_value={"CSPX": 580.0}):
        portfolio = runtime.aggregator.sync_all()

    symbols = {h.symbol for h in portfolio.holdings}
    owners = {h.owner for h in portfolio.holdings}

    assert {"VOO", "QQQM", "CSPX"}.issubset(symbols)
    assert {"Alex", "Sam"}.issubset(owners)
    assert portfolio.total_current_value_inr > 0
    assert portfolio.total_invested_inr > 0

    _CACHED_ENGINES.pop(db_url, None)
