from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

is_sqlite = settings.DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=not is_sqlite,
    future=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def ensure_schema_columns(target_engine=None) -> None:
    """Safely add any newly introduced columns to existing relational tables."""
    eng = target_engine or engine
    inspector = inspect(eng)
    existing_tables = set(inspector.get_table_names())

    migrations: dict[str, list[tuple[str, str]]] = {
        "medical_records": [
            ("file_hash", "VARCHAR(64)"),
            ("status_message", "VARCHAR(500)"),
            ("error_message", "TEXT"),
            ("patient_name_warning", "VARCHAR(500)"),
        ],
        "extracted_entities": [
            ("page_number", "INTEGER DEFAULT 1"),
        ],
    }

    with eng.begin() as conn:
        for table_name, columns in migrations.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
            for col_name, col_type in columns:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
