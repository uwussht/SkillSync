from collections.abc import Iterator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

DB_URL = settings.resolved_database_url
connect_args = {"check_same_thread": False} if DB_URL.startswith("sqlite") else {}
engine = create_engine(DB_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def upgrade_schema() -> None:
    """Apply additive columns to databases created by an earlier version."""
    additions = {
        "vacancies": {
            "occupation_code": "VARCHAR(32)",
            "occupation_name": "VARCHAR(256)",
            "specialty_code": "VARCHAR(64)",
        },
        "syllabi": {
            "declared_total_hours": "INTEGER DEFAULT 0",
            "declared_theory_hours": "INTEGER DEFAULT 0",
            "declared_practice_hours": "INTEGER DEFAULT 0",
        },
    }
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as connection:
        for table, columns in additions.items():
            if table not in tables:
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, sql_type in columns.items():
                if name not in existing:
                    connection.execute(
                        text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}")
                    )


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
