from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Order, User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, email: str, balance: Decimal) -> User:
        user = User(email=email, balance=balance)
        self.session.add(user)
        return user

    def get_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def get_by_id(self, user_id: int, *, lock: bool = False) -> User | None:
        return self.session.get(
            User, user_id, with_for_update=lock, populate_existing=lock
        )


class OrderRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, user_id: int, amount: Decimal) -> Order:
        order = Order(user_id=user_id, amount=amount, status="pending")
        self.session.add(order)
        return order
