"""Alembic environment: hand-written SQL migrations only (no autogenerate, so no target_metadata)."""
import os

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

url = context.config.get_main_option("sqlalchemy.url") or os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://postgres@localhost:55433/omnievidence"
)

with create_engine(url, poolclass=NullPool).connect() as connection:
    context.configure(connection=connection, transactional_ddl=True)
    with context.begin_transaction():
        context.run_migrations()
