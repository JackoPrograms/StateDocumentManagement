from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Generator

from sqlalchemy import String, create_engine, text, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://docuser:docpass@localhost:5432/docdb",
)


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    doc_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(256), nullable=False)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    filepath: Mapped[str] = mapped_column(String(1024), nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


@contextmanager
def get_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def insert_document(
    doc_id: str, owner: str, filename: str, filepath: str, status: str = "queued_for_processing"
) -> None:
    from services.common import now_iso

    ts = now_iso()
    with get_session() as session:
        session.add(
            Document(
                doc_id=doc_id,
                owner=owner,
                filename=filename,
                filepath=filepath,
                status=status,
                created_at=ts,
                updated_at=ts,
            )
        )


def get_document(doc_id: str) -> dict[str, Any] | None:
    with get_session() as session:
        row = session.get(Document, doc_id)
        if not row:
            return None
        return row_to_dict(row)


def update_document_status(doc_id: str, status: str) -> bool:
    from services.common import now_iso

    ts = now_iso()
    with get_session() as session:
        result = session.execute(
            update(Document).where(Document.doc_id == doc_id).values(status=status, updated_at=ts)
        )
        return result.rowcount > 0  # type: ignore[union-attr]


def row_to_dict(row: Document) -> dict[str, Any]:
    return {
        "doc_id": row.doc_id,
        "owner": row.owner,
        "filename": row.filename,
        "filepath": row.filepath,
        "status": row.status,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def pg_stat_numbackends() -> int | None:
    """For p8: match methodology pg_stat_database_numbackends{datname='docdb'}."""
    try:
        with engine.connect() as conn:
            r = conn.execute(
                text("SELECT numbackends FROM pg_stat_database WHERE datname = :d"),
                {"d": "docdb"},
            ).fetchone()
        return int(r[0]) if r else None
    except Exception:
        return None
