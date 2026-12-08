from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

# the API: what a client sends and receives


class OrderIn(BaseModel):
    user_email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$")
    symbol: str = Field(min_length=1)
    side: Literal["BUY", "SELL"]
    quantity: int = Field(gt=0)

    @field_validator("symbol", "side", mode="before")
    @classmethod
    def normalize_upper(cls, value: str) -> str:
        return value.strip().upper() if isinstance(value, str) else value


class OrderOut(OrderIn):
    id: int
    status: str
    reason: str
    price: float | None = None
    price_date: date | None = None