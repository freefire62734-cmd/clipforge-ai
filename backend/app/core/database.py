from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from .config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    pass


def ensure_schema() -> None:
    """Create tables and add lightweight columns for existing local databases."""
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    if "users" in tables:
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        if "password_hash" not in user_columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE users ADD COLUMN password_hash VARCHAR(128)"))

    if "payment_orders" in tables:
        order_columns = {column["name"] for column in inspector.get_columns("payment_orders")}
        migrations = [
            ("sender_number", "ALTER TABLE payment_orders ADD COLUMN sender_number VARCHAR(120)"),
            ("transaction_id", "ALTER TABLE payment_orders ADD COLUMN transaction_id VARCHAR(120)"),
            ("review_note", "ALTER TABLE payment_orders ADD COLUMN review_note TEXT"),
            ("reviewed_at", "ALTER TABLE payment_orders ADD COLUMN reviewed_at DATETIME"),
        ]
        for name, sql in migrations:
            if name not in order_columns:
                with engine.begin() as connection:
                    connection.execute(text(sql))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
