import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import GRPC_PORT, INITIAL_CASH
from app.db import Base, engine, get_session
from app.grpc_server import create_grpc_server
from app.models import Portfolio
from app.schemas import PortfolioIn, PortfolioOut, PositionOut
from app.users import ensure_user_exists

logger = logging.getLogger("portfolio")

Base.metadata.create_all(engine)        # crea le tabelle mancanti all'avvio del servizio


@asynccontextmanager
async def lifespan(app: FastAPI):
    grpc_server = create_grpc_server(GRPC_PORT)
    await grpc_server.start()
    logger.info("gRPC server started on port %d", GRPC_PORT)
    try:
        yield
    finally:
        await grpc_server.stop(grace=5)


app = FastAPI(title="portfolio", lifespan=lifespan)


def _to_portfolio_out(portfolio: Portfolio) -> PortfolioOut:
    active_positions = [
        PositionOut(symbol=p.symbol, quantity=p.quantity)
        for p in sorted(portfolio.positions, key=lambda item: item.symbol)
        if p.quantity > 0
    ]
    return PortfolioOut(
        id=portfolio.id,
        user_email=portfolio.user_email,
        cash=portfolio.cash,
        positions=active_positions,
    )


@app.get("/health")
def health(session: Session = Depends(get_session)):
    session.execute(text("SELECT 1"))   # verifica anche la connessione al database
    return {"service": "portfolio", "status": "ok"}


@app.post("/portfolios", response_model=PortfolioOut, status_code=201)
def create_portfolio(
    data: PortfolioIn,
    session: Session = Depends(get_session),
):
    session.close()                     # rilascia la connessione DB prima della chiamata remota
    ensure_user_exists(data.email)

    portfolio = Portfolio(user_email=data.email, cash=INITIAL_CASH)
    session.add(portfolio)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="portfolio already exists")

    session.refresh(portfolio)
    return _to_portfolio_out(portfolio)


@app.get("/portfolios/{email}", response_model=PortfolioOut)
def get_portfolio(
    email: str,
    session: Session = Depends(get_session),
):
    session.close()
    ensure_user_exists(email)

    portfolio = session.scalars(
        select(Portfolio).where(Portfolio.user_email == email)
    ).first()
    if portfolio is None:
        raise HTTPException(status_code=404, detail="portfolio not found")

    return _to_portfolio_out(portfolio)


@app.delete("/portfolios/{email}", status_code=204)
def delete_portfolio(
    email: str,
    session: Session = Depends(get_session),
):
    portfolio = session.scalars(
        select(Portfolio).where(Portfolio.user_email == email)
    ).first()
    if portfolio is None:
        raise HTTPException(status_code=404, detail="portfolio not found")

    session.delete(portfolio)
    session.commit()