from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

# l'API: cosa un client invia e riceve


class QuoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str
    currency: str
    price: float
    updated_at: datetime
    source: str = "twelvedata"


class WatchlistIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$")
    symbol: str = Field(min_length=1, max_length=32)


class WatchlistOut(BaseModel):
    id: int
    user_email: str
    symbol: str
    price: float | None = None