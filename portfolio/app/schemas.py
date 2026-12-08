from pydantic import BaseModel, ConfigDict, Field

# l'API: cosa un client invia e riceve


class PortfolioIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$")


class PositionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    quantity: int


class PortfolioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_email: str
    cash: float
    positions: list[PositionOut] = []