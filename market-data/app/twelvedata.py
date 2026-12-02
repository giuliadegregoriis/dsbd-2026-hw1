import httpx
from fastapi import HTTPException

from app.config import TWELVEDATA_API_KEY, TWELVEDATA_BASE_URL

# client HTTP verso Twelve Data


def fetch_quote_from_twelvedata(symbol: str) -> dict:
    if not TWELVEDATA_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="TWELVEDATA_API_KEY is not configured",
        )

    try:
        response = httpx.get(
            f"{TWELVEDATA_BASE_URL}/quote",
            params={"symbol": symbol.upper(), "apikey": TWELVEDATA_API_KEY},
            timeout=8.0,
        )
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="twelvedata service unavailable")

    if response.status_code == 429:
        raise HTTPException(status_code=429, detail="twelvedata rate limit exceeded")
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail="twelvedata upstream error")

    payload = response.json()

    # Twelve Data segnala errori applicativi nel body JSON anche con HTTP 200
    if payload.get("status") == "error":
        code = payload.get("code")
        message = payload.get("message", "twelvedata error")
        if code in (400, 404):
            raise HTTPException(status_code=404, detail=f"symbol not found: {message}")
        if code == 429:
            raise HTTPException(status_code=429, detail=message)
        raise HTTPException(status_code=502, detail=message)

    raw_price = payload.get("close") or payload.get("price")
    if raw_price is None:
        raise HTTPException(status_code=502, detail="missing price in twelvedata response")

    return {
        "symbol": payload.get("symbol", symbol).upper(),
        "name": payload.get("name", ""),
        "currency": payload.get("currency", "USD"),
        "price": float(raw_price),
    }