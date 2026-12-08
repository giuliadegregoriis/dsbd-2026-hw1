from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AppliedOrder, Portfolio, Position


def apply_order_tx(
    session: Session,
    order_id: str,
    user_email: str,
    symbol: str,
    side: str,
    quantity: int,
    price: float,
) -> AppliedOrder:
    clean_order_id = order_id.strip()
    clean_symbol = symbol.strip().upper()
    clean_side = side.strip().upper()

    # 1. Controllo idempotenza: se l'ordine è già stato processato, restituisce l'esito salvato
    existing = session.scalars(
        select(AppliedOrder).where(AppliedOrder.order_id == clean_order_id)
    ).first()
    if existing is not None:
        return existing

    # 2. Lock pessimistico sul portafoglio per serializzare ordini concorrenti dello stesso utente
    portfolio = session.scalars(
        select(Portfolio)
        .where(Portfolio.user_email == user_email)
        .with_for_update()
    ).first()

    if portfolio is None:
        record = AppliedOrder(
            order_id=clean_order_id,
            user_email=user_email,
            symbol=clean_symbol,
            side=clean_side,
            quantity=quantity,
            price=price,
            applied=False,
            reason="portfolio not found",
            cash_after=0.0,
            position_quantity_after=0,
        )
        session.add(record)
        return _commit_idempotent(session, record, clean_order_id)

    position = session.scalars(
        select(Position)
        .where(
            Position.portfolio_id == portfolio.id,
            Position.symbol == clean_symbol,
        )
        .with_for_update()
    ).first()

    current_qty = position.quantity if position is not None else 0
    total_amount = round(quantity * price, 4)

    # 3. Verifica delle condizioni e aggiornamento saldi (invarianti 1 e 3)
    if clean_side == "BUY":
        if portfolio.cash < total_amount:
            record = AppliedOrder(
                order_id=clean_order_id,
                user_email=user_email,
                symbol=clean_symbol,
                side=clean_side,
                quantity=quantity,
                price=price,
                applied=False,
                reason="insufficient cash",
                cash_after=portfolio.cash,
                position_quantity_after=current_qty,
            )
            session.add(record)
            return _commit_idempotent(session, record, clean_order_id)

        portfolio.cash = round(portfolio.cash - total_amount, 4)
        new_qty = current_qty + quantity
        if position is None:
            position = Position(
                portfolio_id=portfolio.id,
                symbol=clean_symbol,
                quantity=new_qty,
            )
            session.add(position)
        else:
            position.quantity = new_qty

    elif clean_side == "SELL":
        if current_qty < quantity:
            record = AppliedOrder(
                order_id=clean_order_id,
                user_email=user_email,
                symbol=clean_symbol,
                side=clean_side,
                quantity=quantity,
                price=price,
                applied=False,
                reason="insufficient shares",
                cash_after=portfolio.cash,
                position_quantity_after=current_qty,
            )
            session.add(record)
            return _commit_idempotent(session, record, clean_order_id)

        portfolio.cash = round(portfolio.cash + total_amount, 4)
        new_qty = current_qty - quantity
        position.quantity = new_qty

    else:
        record = AppliedOrder(
            order_id=clean_order_id,
            user_email=user_email,
            symbol=clean_symbol,
            side=clean_side,
            quantity=quantity,
            price=price,
            applied=False,
            reason="invalid order side",
            cash_after=portfolio.cash,
            position_quantity_after=current_qty,
        )
        session.add(record)
        return _commit_idempotent(session, record, clean_order_id)

    record = AppliedOrder(
        order_id=clean_order_id,
        user_email=user_email,
        symbol=clean_symbol,
        side=clean_side,
        quantity=quantity,
        price=price,
        applied=True,
        reason="executed",
        cash_after=portfolio.cash,
        position_quantity_after=new_qty,
    )
    session.add(record)
    return _commit_idempotent(session, record, clean_order_id)


def _commit_idempotent(
    session: Session,
    record: AppliedOrder,
    order_id: str,
) -> AppliedOrder:
    try:
        session.commit()
        session.refresh(record)
        return record
    except IntegrityError:
        session.rollback()
        existing = session.scalars(
            select(AppliedOrder).where(AppliedOrder.order_id == order_id)
        ).first()
        if existing is not None:
            return existing
        raise