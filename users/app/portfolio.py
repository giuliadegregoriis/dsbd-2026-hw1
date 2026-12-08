import httpx
from fastapi import HTTPException

from app.config import PORTFOLIO_URL

# client HTTP verso portfolio


def ensure_no_portfolio(email: str) -> None:
    try:
        response = httpx.get(f"{PORTFOLIO_URL}/portfolios/{email}", timeout=5.0)
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="portfolio service unavailable")

    if response.status_code == 200:
        raise HTTPException(status_code=409, detail="delete portfolio first")
    if response.status_code != 404:
        raise HTTPException(status_code=502, detail="portfolio upstream error")