from decimal import Decimal

from sqlalchemy.orm import Session

from models import Order
from repositories import OrderRepository, UserRepository


def create_order(session: Session, user_id: int, amount: Decimal) -> Order:
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Сумма заказа должна быть положительной")
    if amount != amount.quantize(Decimal("0.01")):
        raise ValueError("Сумма заказа указывается с точностью до копеек")
    with session.begin():
        user = UserRepository(session).get_by_id(user_id, lock=True)
        if user is None:
            raise LookupError(f"Пользователь {user_id} не найден")
        if user.balance < amount:
            raise ValueError("Недостаточно средств")
        user.balance -= amount
        order = OrderRepository(session).create(user_id, amount)
    return order
