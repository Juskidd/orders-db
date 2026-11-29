from alembic import context

from db import Base, database_url, make_engine
from models import Order  # noqa: F401 — импорт регистрирует модели в metadata


def run_migrations() -> None:
    if context.is_offline_mode():
        context.configure(
            url=database_url(),
            target_metadata=Base.metadata,
            literal_binds=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    with make_engine().connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
