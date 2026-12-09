import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import distinct, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import (
    COLLECT_HOUR,
    COLLECT_MINUTE,
    COLLECT_TIMEZONE,
    TWELVEDATA_API_KEY,
)
from app.db import Base, SessionLocal, engine, get_session
from app.models import DailyPrice, WatchlistItem
from app.schemas import (
    AverageCloseOut,
    CollectResultOut,
    LatestCloseOut,
    WatchlistIn,
    WatchlistOut,
)
from app.twelvedata import (
    fetch_daily_history_from_twelvedata,
    fetch_eod_from_twelvedata,
)
from app.users import ensure_user_exists

logger = logging.getLogger("market-data")

Base.metadata.create_all(engine)        # crea le tabelle mancanti all'avvio del servizio


def upsert_daily_price(
    session: Session,
    symbol: str,
    price_date: date,
    close: float,
    open_price: float | None = None,
    high: float | None = None,
    low: float | None = None,
    volume: int | None = None,
) -> DailyPrice:
    clean_symbol = symbol.strip().upper()
    existing = session.scalars(
        select(DailyPrice).where(
            DailyPrice.symbol == clean_symbol,
            DailyPrice.date == price_date,
        )
    ).first()

    if existing is None:
        existing = DailyPrice(
            symbol=clean_symbol,
            date=price_date,
            open=open_price,
            high=high,
            low=low,
            close=close,
            volume=volume,
        )
        session.add(existing)
    else:
        existing.open = open_price
        existing.high = high
        existing.low = low
        existing.close = close
        existing.volume = volume

    session.commit()
    session.refresh(existing)
    return existing


def collect_watchlist_prices(session: Session, days: int = 1) -> tuple[int, int]:
    symbols = session.scalars(select(distinct(WatchlistItem.symbol))).all()
    rows_saved = 0

    for symbol in symbols:
        if days <= 1:
            eod = fetch_eod_from_twelvedata(symbol)
            upsert_daily_price(
                session,
                eod["symbol"],
                eod["date"],
                eod["close"],
                open_price=eod["open"],
                high=eod["high"],
                low=eod["low"],
                volume=eod["volume"],
            )
            rows_saved += 1
        else:
            history = fetch_daily_history_from_twelvedata(symbol, days=days)
            for row in history:
                upsert_daily_price(
                    session,
                    row["symbol"],
                    row["date"],
                    row["close"],
                    open_price=row["open"],
                    high=row["high"],
                    low=row["low"],
                    volume=row["volume"],
                )
                rows_saved += 1

    return len(symbols), rows_saved


def _seconds_until_next_run(
    hour: int = COLLECT_HOUR,
    minute: int = COLLECT_MINUTE,
    tz_name: str = COLLECT_TIMEZONE,
) -> float:
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = timezone(timedelta(hours=1))

    now = datetime.now(tz)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def _scheduled_collect_job() -> None:
    if not TWELVEDATA_API_KEY:
        return
    with SessionLocal() as session:
        try:
            symbols_count, rows_count = collect_watchlist_prices(session, days=1)
            logger.info(
                "Daily collection completed: %d symbols, %d rows saved",
                symbols_count,
                rows_count,
            )
        except Exception as exc:
            logger.warning("Daily collection skipped/failed: %s", exc)


async def _daily_collector_loop() -> None:
    while True:
        wait_seconds = _seconds_until_next_run()
        logger.info("Next scheduled NYSE close collection in %.0f seconds", wait_seconds)
        await asyncio.sleep(wait_seconds)
        await asyncio.to_thread(_scheduled_collect_job)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_daily_collector_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="market-data", lifespan=lifespan)


@app.get("/health")
def health(session: Session = Depends(get_session)):
    session.execute(text("SELECT 1"))   # verifica anche la connessione al database
    return {"service": "market-data", "status": "ok"}


# --- WATCHLIST ---

@app.post("/watchlist", response_model=WatchlistOut, status_code=201)
def add_to_watchlist(
    data: WatchlistIn,
    session: Session = Depends(get_session),
):
    ensure_user_exists(data.email)

    clean_symbol = data.symbol.strip().upper()
    existing_item = session.scalars(
        select(WatchlistItem).where(
            WatchlistItem.user_email == data.email,
            WatchlistItem.symbol == clean_symbol,
        )
    ).first()
    if existing_item is not None:
        raise HTTPException(status_code=409, detail="symbol already in watchlist")

    history = fetch_daily_history_from_twelvedata(clean_symbol, days=30)
    saved_prices: list[DailyPrice] = []
    for row in history:
        saved_prices.append(
            upsert_daily_price(
                session,
                row["symbol"],
                row["date"],
                row["close"],
                open_price=row["open"],
                high=row["high"],
                low=row["low"],
                volume=row["volume"],
            )
        )

    latest_price = max(saved_prices, key=lambda p: p.date)

    item = WatchlistItem(user_email=data.email, symbol=latest_price.symbol)
    session.add(item)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="symbol already in watchlist")

    session.refresh(item)
    return WatchlistOut(
        id=item.id,
        user_email=item.user_email,
        symbol=item.symbol,
        latest_close=latest_price.close,
        latest_date=latest_price.date,
    )


@app.get("/watchlist/{email}", response_model=list[WatchlistOut])
def get_watchlist(
    email: str,
    session: Session = Depends(get_session),
):
    ensure_user_exists(email)

    items = session.scalars(
        select(WatchlistItem)
        .where(WatchlistItem.user_email == email)
        .order_by(WatchlistItem.id)
    ).all()

    result: list[WatchlistOut] = []
    for item in items:
        latest = session.scalars(
            select(DailyPrice)
            .where(DailyPrice.symbol == item.symbol)
            .order_by(DailyPrice.date.desc())
        ).first()
        result.append(
            WatchlistOut(
                id=item.id,
                user_email=item.user_email,
                symbol=item.symbol,
                latest_close=latest.close if latest else None,
                latest_date=latest.date if latest else None,
            )
        )
    return result


@app.delete("/watchlist/{email}/{symbol:path}", status_code=204)
def remove_from_watchlist(
    email: str,
    symbol: str,
    session: Session = Depends(get_session),
):
    ensure_user_exists(email)

    clean_symbol = symbol.strip().upper()
    item = session.scalars(
        select(WatchlistItem).where(
            WatchlistItem.user_email == email,
            WatchlistItem.symbol == clean_symbol,
        )
    ).first()

    if item is None:
        raise HTTPException(status_code=404, detail="symbol not in watchlist")

    session.delete(item)
    session.commit()


# --- RACCOLTA GIORNALIERA, ULTIMA CHIUSURA E MEDIA N GIORNI ---

@app.post("/prices/collect", response_model=CollectResultOut)
def trigger_collection(
    days: int = Query(default=1, ge=1, le=30),
    session: Session = Depends(get_session),
):
    symbols_count, rows_count = collect_watchlist_prices(session, days=days)
    return CollectResultOut(
        symbols_processed=symbols_count,
        rows_saved=rows_count,
    )


@app.get("/prices/{symbol:path}/latest", response_model=LatestCloseOut)
def get_latest_close(
    symbol: str,
    session: Session = Depends(get_session),
):
    clean_symbol = symbol.strip().upper()
    latest = session.scalars(
        select(DailyPrice)
        .where(DailyPrice.symbol == clean_symbol)
        .order_by(DailyPrice.date.desc())
    ).first()

    if latest is None:
        if not TWELVEDATA_API_KEY:
            raise HTTPException(status_code=404, detail="no daily prices stored for symbol")

        eod = fetch_eod_from_twelvedata(clean_symbol)
        latest = upsert_daily_price(
            session,
            eod["symbol"],
            eod["date"],
            eod["close"],
            open_price=eod["open"],
            high=eod["high"],
            low=eod["low"],
            volume=eod["volume"],
        )

    return LatestCloseOut(
        symbol=latest.symbol,
        date=latest.date,
        open=latest.open,
        high=latest.high,
        low=latest.low,
        close=latest.close,
        volume=latest.volume,
    )


@app.get("/prices/{symbol:path}/average", response_model=AverageCloseOut)
def get_average_close(
    symbol: str,
    days: int = Query(default=5, ge=1, le=365),
    session: Session = Depends(get_session),
):
    clean_symbol = symbol.strip().upper()
    rows = session.scalars(
        select(DailyPrice)
        .where(DailyPrice.symbol == clean_symbol)
        .order_by(DailyPrice.date.desc())
        .limit(days)
    ).all()

    if not rows:
        raise HTTPException(status_code=404, detail="no daily prices stored for symbol")

    avg_close = round(sum(r.close for r in rows) / len(rows), 4)
    return AverageCloseOut(
        symbol=clean_symbol,
        days_requested=days,
        days_available=len(rows),
        average_close=avg_close,
        from_date=rows[-1].date,
        to_date=rows[0].date,
    )