from collections.abc import Iterator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

DB_URL = settings.resolved_database_url
connect_args = {"check_same_thread": False} if DB_URL.startswith("sqlite") else {}
engine = create_engine(DB_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def upgrade_schema() -> None:
    """Apply the additive vacancy occupation columns to existing databases."""
    columns = {column["name"] for column in inspect(engine).get_columns("vacancies")}
    additions = {
        "occupation_code": "VARCHAR(32)",
        "occupation_name": "VARCHAR(256)",
    }
    with engine.begin() as connection:
        for name, sql_type in additions.items():
            if name not in columns:
                connection.execute(text(f"ALTER TABLE vacancies ADD COLUMN {name} {sql_type}"))


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
