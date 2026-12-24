import os
from pathlib import Path
from typing import Optional
try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env file
if load_dotenv:
    load_dotenv(BASE_DIR / ".env")
else:
    env_p = BASE_DIR / ".env"
    if env_p.exists():
        import os
        for line in env_p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


class Settings:
    # Dhan Multi-Account (loaded dynamically from PostgreSQL in multi-tenant mode;
    # optional JSON list or single primary credentials for standalone CLI fallback)
    DHAN_CLIENT_ID: Optional[str] = os.getenv("DHAN_CLIENT_ID")
    DHAN_ACCESS_TOKEN: Optional[str] = os.getenv("DHAN_ACCESS_TOKEN")
    DHAN_PIN: Optional[str] = os.getenv("DHAN_PIN")
    DHAN_TOTP_SECRET: Optional[str] = os.getenv("DHAN_TOTP_SECRET")
    DHAN_ACCOUNTS_JSON: str = os.getenv("DHAN_ACCOUNTS_JSON", "")

    # Zerodha Kite Connect Personal API (Free)
    KITE_API_KEY: Optional[str] = os.getenv("KITE_API_KEY")
    KITE_API_SECRET: Optional[str] = os.getenv("KITE_API_SECRET")
    KITE_ACCESS_TOKEN: Optional[str] = os.getenv("KITE_ACCESS_TOKEN")
    KITE_USER_ID: Optional[str] = os.getenv("KITE_USER_ID")
    KITE_PASSWORD: Optional[str] = os.getenv("KITE_PASSWORD")
    KITE_TOTP_SEED: Optional[str] = os.getenv("KITE_TOTP_SEED")
    KITE_TOKEN_FILE: Path = BASE_DIR / "data" / "kite_token.json"

    # CAS (CAMS / KFintech)
    CAS_PDF_DIR: Path = BASE_DIR / os.getenv("CAS_PDF_DIR", "data/statements")
    CAS_PDF_PASSWORD: Optional[str] = os.getenv("CAS_PDF_PASSWORD")
    CAMS_ACCOUNTS_JSON: str = os.getenv("CAMS_ACCOUNTS_JSON", "")

    # Primary Notification Recipient & Fallbacks (multi-tenant CAMS/Gmail credentials live in DB Vault)
    NOTIFICATION_EMAIL: str = os.getenv("NOTIFICATION_EMAIL", "")
    GMAIL_USER: Optional[str] = os.getenv("GMAIL_USER", "")
    GMAIL_APP_PASSWORD: Optional[str] = os.getenv("GMAIL_APP_PASSWORD")

    # PPF (Public Provident Fund)
    PPF_PDF_DIR: Path = BASE_DIR / "data" / "ppf"
    PPF_PDF_PASSWORD: Optional[str] = os.getenv("PPF_PDF_PASSWORD")

    # INDmoney / DriveWealth
    INDMONEY_STATEMENT_DIR: Path = BASE_DIR / os.getenv("INDMONEY_STATEMENT_DIR", "data/statements")
    DRIVEWEALTH_USER_ID: Optional[str] = os.getenv("DRIVEWEALTH_USER_ID")
    DRIVEWEALTH_AUTH_TOKEN: Optional[str] = os.getenv("DRIVEWEALTH_AUTH_TOKEN")

    # GenAI
    GROQ_API_KEY: Optional[str] = os.getenv("GROQ_API_KEY")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    # Interactive Brokers (IBKR / Paasa)
    IBKR_FLEX_BASE_URL: str = os.getenv("IBKR_FLEX_BASE_URL", "https://ndcdyn.interactivebrokers.com/Universal/servlet")
    IBKR_FLEX_TOKEN: Optional[str] = os.getenv("IBKR_FLEX_TOKEN")
    IBKR_FLEX_QUERY_ID: Optional[str] = os.getenv("IBKR_FLEX_QUERY_ID")

    # Authentication & Access Control
    GOOGLE_CLIENT_ID: Optional[str] = os.getenv("GOOGLE_CLIENT_ID")
    AUTH_JWT_SECRET: str = os.getenv("AUTH_JWT_SECRET", "")
    AUTH_ENCRYPTION_KEY: str = os.getenv("AUTH_ENCRYPTION_KEY", "")
    AUTH_SUPER_ADMIN_EMAIL: str = os.getenv("AUTH_SUPER_ADMIN_EMAIL", "")
    BOOTSTRAP_ADMIN_EMAIL: str = os.getenv("BOOTSTRAP_ADMIN_EMAIL", os.getenv("AUTH_SUPER_ADMIN_EMAIL", ""))
    INVITE_ONLY: bool = os.getenv("INVITE_ONLY", "true").lower() in ("true", "1", "yes")
    DEFAULT_TENANT_ID: str = os.getenv("DEFAULT_TENANT_ID", "00000000-0000-0000-0000-000000000001")

    # Security & API Docs
    ENABLE_API_DOCS: bool = os.getenv("ENABLE_API_DOCS", "false").lower() in ("true", "1", "yes")

    # Global
    BASE_CURRENCY: str = os.getenv("BASE_CURRENCY", "INR")
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # Externalized Binary / Statement Storage & Portfolio Persistence
    DATA_DIR: Path = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()
    HISTORY_DB_PATH: Path = DATA_DIR / "portfolio_history.db"
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")

    @classmethod
    def get_tenant_dir(cls, tenant_id: str, subdir: str = "") -> Path:
        """Resolve and validate a per-tenant directory inside DATA_DIR."""
        clean_tid = (tenant_id or "").strip()
        if not clean_tid or "/" in clean_tid or "\\" in clean_tid or ".." in clean_tid:
            raise ValueError(f"Invalid tenant_id for storage path: {tenant_id!r}")
        base = (cls.DATA_DIR / "tenants" / clean_tid).resolve()
        target = (base / subdir).resolve() if subdir else base
        if not target.is_relative_to(base):
            raise ValueError(f"Path traversal blocked for subdir: {subdir!r}")
        return target


settings = Settings()
