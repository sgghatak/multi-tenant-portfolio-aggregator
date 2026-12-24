from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from modules.config import settings

_CACHED_ENGINES: dict[str, Engine] = {}


def normalize_database_url(raw_url: Optional[str] = None) -> str:
    """Normalize DATABASE_URL for SQLAlchemy + psycopg (or fallback SQLite path)."""
    url = (raw_url if raw_url is not None else settings.DATABASE_URL or "").strip()
    if not url:
        sqlite_path = Path(settings.DATA_DIR) / "portfolio_app.db"
        sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{sqlite_path.as_posix()}"

    lower = url.lower()
    if lower.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if lower.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    if lower.startswith("postgresql+"):
        scheme_base, rest = url.split("://", 1)
        driver_base = scheme_base.split("+", 1)[0]
        return f"{driver_base}+psycopg://{rest}"
    return url


def create_db_engine(database_url: Optional[str] = None) -> Engine:
    """Create a SQLAlchemy Engine configured for PostgreSQL 18 or SQLite."""
    normalized = normalize_database_url(database_url)
    if normalized.startswith("sqlite:"):
        if not normalized.startswith("sqlite:///:memory:"):
            db_file = normalized.replace("sqlite:///", "", 1)
            Path(db_file).parent.mkdir(parents=True, exist_ok=True)
        return create_engine(
            normalized,
            future=True,
            connect_args={"check_same_thread": False, "timeout": 30.0},
        )

    return create_engine(
        normalized,
        future=True,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )


def get_engine(database_url: Optional[str] = None) -> Engine:
    """Return a cached Engine for the normalized target URL."""
    normalized = normalize_database_url(database_url)
    engine = _CACHED_ENGINES.get(normalized)
    if engine is None:
        engine = create_db_engine(normalized)
        _CACHED_ENGINES[normalized] = engine
    return engine


@contextmanager
def session_scope(
    database_url: Optional[str] = None,
    engine: Optional[Engine] = None,
) -> Iterator[Session]:
    """Provide a transactional SQLAlchemy Session scope."""
    target_engine = engine if engine is not None else get_engine(database_url)
    factory = sessionmaker(bind=target_engine, autoflush=False, expire_on_commit=False, future=True)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
