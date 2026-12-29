"""Database tables and connection."""
import os
from datetime import UTC, datetime

from sqlalchemy import URL, ForeignKey, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow():
    # MySQL DATETIME has no timezone, so every time is stored as plain UTC.
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Monitor(Base):
    __tablename__ = "monitors"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    url: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Check(Base):
    __tablename__ = "checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    checked_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    is_up: Mapped[bool]
    status_code: Mapped[int | None]
    response_ms: Mapped[int | None]
    error: Mapped[str | None] = mapped_column(String(200))


def database_url():
    """Use DATABASE_URL if given, otherwise build a MySQL URL from DB_* values."""
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return URL.create(
        "mysql+pymysql",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.getenv("DB_HOST", "db"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.environ["DB_NAME"],
    )


def make_engine(url=None):
    # DB_SSL_CA turns on encryption and checks the server. Used on AWS, not in Docker Compose.
    ca = os.getenv("DB_SSL_CA")
    options = {"ssl": {"ca": ca}} if ca and not url else {}
    # pool_pre_ping replaces dead connections after a database restart.
    return create_engine(url or database_url(), pool_pre_ping=True, connect_args=options)
