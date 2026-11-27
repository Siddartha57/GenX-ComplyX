"""Database engine, session factory and declarative Base."""
from collections.abc import Iterator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str) -> Engine:
    is_sqlite = url.startswith("sqlite")
    engine = create_engine(
        url,
        # FastAPI runs sync endpoints in a threadpool; background tasks use their own sessions.
        connect_args={"check_same_thread": False} if is_sqlite else {},
    )
    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")   # SQLite ignores FKs unless enabled
            cur.execute("PRAGMA journal_mode=WAL")  # API + background pipeline can read/write together
            cur.close()
    return engine


engine = _make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables (idempotent) and upgrade databases created before login existed."""
    from . import models  # noqa: F401  (registers tables on Base.metadata)

    Base.metadata.create_all(bind=engine)
    add_login_columns(engine)


def add_login_columns(engine: Engine) -> None:
    """complyx.db files from before the login feature have no username/password columns.
    create_all() never alters existing tables, so add them here (no data is lost)."""
    columns = {c["name"] for c in inspect(engine).get_columns("users")}
    missing = [(name, ddl) for name, ddl in (
        ("username", "VARCHAR(60)"),
        ("password_hash", "VARCHAR(200) NOT NULL DEFAULT ''"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
    ) if name not in columns]
    if not missing:
        return
    with engine.begin() as conn:
        for name, ddl in missing:
            conn.execute(text(f"ALTER TABLE users ADD COLUMN {name} {ddl}"))
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username)"))
