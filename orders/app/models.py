from datetime import date

from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Order(Base):                      # the table orders, as a class
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_email: Mapped[str]
    symbol: Mapped[str]
    side: Mapped[str]
    quantity: Mapped[int]
    status: Mapped[str]                 # "EXECUTED" or "REJECTED"
    reason: Mapped[str]
    price: Mapped[float | None]
    price_date: Mapped[date | None]
    request_key: Mapped[str | None] = mapped_column(unique=True)