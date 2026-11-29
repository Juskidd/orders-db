"""Проверка на отдельной пустой PostgreSQL-базе из DATABASE_URL."""

from decimal import Decimal
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import event, func, inspect, select, text
from sqlalchemy.orm import selectinload

from db import make_engine, session_factory
from models import Order, User
from repositories import OrderRepository, UserRepository
from service import create_order


def check_migrations(config, engine):
    assert not inspect(engine).get_table_names(), "Для verify.py нужна пустая БД"
    command.upgrade(config, "0001")
    with engine.begin() as conn:
        user_id = conn.execute(
            text(
                "INSERT INTO users (email, balance) VALUES ('old@example.org', 100) RETURNING id"
            )
        ).scalar_one()
        conn.execute(
            text("INSERT INTO orders (user_id, amount) VALUES (:uid, 10)"),
            {"uid": user_id},
        )
    command.upgrade(config, "head")
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT status FROM orders")) == "pending"
        conn.execute(text("UPDATE orders SET status = 'completed'"))
    print("upgrade: старая запись получила pending; меняем её на completed")
    command.downgrade(config, "0001")
    assert "status" not in {
        col["name"] for col in inspect(engine).get_columns("orders")
    }
    print("downgrade: колонки status нет")
    command.upgrade(config, "head")
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT status FROM orders")) == "pending"
    print("повторный upgrade: старая запись снова pending")


def check_atomic_order(sessions):
    with sessions.begin() as session:
        repo = UserRepository(session)
        user = repo.create("buyer@example.org", Decimal("110.00"))
    with sessions() as session:
        assert UserRepository(session).get_by_email(user.email).id == user.id
    with sessions() as session:
        order = create_order(session, user.id, Decimal("30.00"))
        assert order.status == "pending"
    with sessions() as session:
        assert session.get(User, user.id).balance == Decimal("80.00")

    def fail_after_debit(repo, user_id, _amount):
        assert repo.session.get(User, user_id).balance == Decimal("70.00")
        repo.session.flush()  # Списание уже передано БД внутри незавершённой транзакции.
        raise RuntimeError("контрольный сбой")

    with (
        sessions() as session,
        patch.object(OrderRepository, "create", fail_after_debit),
    ):
        try:
            create_order(session, user.id, Decimal("10.00"))
        except RuntimeError as exc:
            assert str(exc) == "контрольный сбой"
        else:
            raise AssertionError("Сбой должен прервать заказ")
    with sessions() as session:
        balance = session.get(User, user.id).balance
        count = session.scalar(
            select(func.count()).select_from(Order).where(Order.user_id == user.id)
        )
        assert (balance, count) == (Decimal("80.00"), 1)
    print(f"rollback: баланс {balance}, заказов {count} (столько же, сколько до сбоя)")


def check_queries(engine, sessions):
    with sessions.begin() as session:
        UserRepository(session).create("third@example.org", Decimal("25.00"))
    statements = []

    def record(_conn, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(" ".join(statement.split()))

    def measure(batch: bool):
        statements.clear()
        with sessions() as session:
            stmt = select(User).order_by(User.id)
            if batch:
                stmt = stmt.options(selectinload(User.orders))
            rows = [
                (user.email, [order.amount for order in user.orders])
                for user in session.scalars(stmt)
            ]
        return rows, statements.copy()

    event.listen(engine, "before_cursor_execute", record)
    try:
        naive_rows, naive = measure(False)
        batch_rows, batch = measure(True)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert naive_rows == batch_rows
    assert len(naive) == 1 + len(naive_rows) == 4
    assert len(batch) == 2 and " IN " in batch[-1]
    for label, queries in [("lazy", naive), ("selectinload", batch)]:
        print(f"{label}: {len(queries)} SELECT")
        for statement in queries:
            print(statement)


if __name__ == "__main__":
    engine = make_engine()
    try:
        check_migrations(Config("alembic.ini"), engine)
        sessions = session_factory(engine)
        check_atomic_order(sessions)
        check_queries(engine, sessions)
        command.check(Config("alembic.ini"))
    finally:
        engine.dispose()
