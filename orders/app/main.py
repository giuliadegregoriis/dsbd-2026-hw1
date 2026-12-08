import uuid
from datetime import date

from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base, engine, get_session
from app.marketdata import get_latest_price
from app.models import Order
from app.portfolio_client import apply_order
from app.schemas import OrderIn, OrderOut
from app.users import user_exists

Base.metadata.create_all(engine)        # creates the missing tables when the service starts

app = FastAPI(title="orders")


def find_by_key(session: Session, key: str | None) -> Order | None:
    if key is None:
        return None
    return session.scalars(select(Order).where(Order.request_key == key)).first()


def save_order(session: Session, order: Order, key: str | None) -> Order:
    session.add(order)
    try:
        session.commit()
        return order
    except IntegrityError:
        session.rollback()
        done = find_by_key(session, key)
        if done is not None:
            return done
        raise


@app.get("/health")
def health(session: Session = Depends(get_session)):
    session.execute(text("SELECT 1"))
    return {"service": "orders", "status": "ok"}


@app.post("/orders", response_model=OrderOut, status_code=201)
def create_order(
    data: OrderIn,
    session: Session = Depends(get_session),
    idempotency_key: str | None = Header(default=None),
):
    done = find_by_key(session, idempotency_key)
    if done is not None:
        return done
    session.close()                     # the read is over: no connection during remote calls

    if not user_exists(data.user_email):
        raise HTTPException(status_code=404, detail="unknown user")

    latest = get_latest_price(data.symbol)
    if latest is None:
        order = Order(
            user_email=data.user_email,
            symbol=data.symbol,
            side=data.side,
            quantity=data.quantity,
            status="REJECTED",
            reason="no price available",
            price=None,
            price_date=None,
            request_key=idempotency_key,
        )
        return save_order(session, order, idempotency_key)

    order_key = idempotency_key if idempotency_key is not None else str(uuid.uuid4())
    result = apply_order(
        order_id=order_key,
        user_email=data.user_email,
        symbol=data.symbol,
        side=data.side,
        quantity=data.quantity,
        price=latest["close"],
    )

    order = Order(
        user_email=data.user_email,
        symbol=data.symbol,
        side=data.side,
        quantity=data.quantity,
        status="EXECUTED" if result["applied"] else "REJECTED",
        reason=result["reason"],
        price=latest["close"],
        price_date=date.fromisoformat(latest["date"]),
        request_key=idempotency_key,
    )
    return save_order(session, order, idempotency_key)


@app.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, session: Session = Depends(get_session)):
    order = session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    return order


@app.get("/users/{email}/orders", response_model=list[OrderOut])
def list_user_orders(email: str, session: Session = Depends(get_session)):
    if not user_exists(email):
        raise HTTPException(status_code=404, detail="unknown user")
    return session.scalars(
        select(Order).where(Order.user_email == email).order_by(Order.id)
    ).all()