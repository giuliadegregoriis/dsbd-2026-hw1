from datetime import date

from pydantic import BaseModel, Field

# l'API: cosa un client invia e riceve


class WatchlistIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$")
    symbol: str = Field(min_length=1, max_length=32)


class WatchlistOut(BaseModel):
    id: int
    user_email: str
    symbol: str
    latest_close: float | None = None
    latest_date: date | None = None


class CollectResultOut(BaseModel):
    symbols_processed: int
    rows_saved: int


class LatestCloseOut(BaseModel):
    symbol: str
    date: date
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float
    volume: int | None = None


class AverageCloseOut(BaseModel):
    symbol: str
    days_requested: int
    days_available: int
    average_close: float
    from_date: date
    to_date: date