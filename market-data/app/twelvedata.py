import time
from datetime import date

import httpx
from fastapi import HTTPException

from app.config import (
    PAUSE,
    REMOTE_ATTEMPTS,
    REMOTE_TIMEOUT,
    TWELVEDATA_API_KEY,
    TWELVEDATA_BASE_URL,
)

# client HTTP verso Twelve Data (raccolta giornaliera OHLCV)


def fetch_daily_history_from_twelvedata(symbol: str, days: int = 1) -> list[dict]:
    if not TWELVEDATA_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="TWELVEDATA_API_KEY is not configured",
        )

    clean_symbol = symbol.strip().upper()
    response = None
    for attempt in range(1, REMOTE_ATTEMPTS + 1):
        try:
            response = httpx.get(
                f"{TWELVEDATA_BASE_URL}/time_series",
                params={
                    "symbol": clean_symbol,
                    "interval": "1day",
                    "outputsize": days,
                    "apikey": TWELVEDATA_API_KEY,
                },
                timeout=REMOTE_TIMEOUT,
            )
        except httpx.TransportError:
            if attempt == REMOTE_ATTEMPTS:
                raise HTTPException(status_code=503, detail="twelvedata service unavailable")
            time.sleep(PAUSE * attempt)
            continue

        if response.status_code >= 500:
            if attempt == REMOTE_ATTEMPTS:
                raise HTTPException(status_code=503, detail="twelvedata service unavailable")
            time.sleep(PAUSE * attempt)
            continue
        break

    assert response is not None
    try:
        payload = response.json()
    except ValueError:
        payload = {}

    if isinstance(payload, dict) and payload.get("status") == "error":
        code = payload.get("code")
        message = payload.get("message", "twelvedata error")
        if code in (400, 404) or response.status_code in (400, 404):
            raise HTTPException(status_code=404, detail=f"symbol not found: {message}")
        if code == 429 or response.status_code == 429:
            raise HTTPException(status_code=429, detail=message)
        raise HTTPException(status_code=502, detail=message)

    if response.status_code in (400, 404):
        raise HTTPException(status_code=404, detail="symbol not found")
    if response.status_code == 429:
        raise HTTPException(status_code=429, detail="twelvedata rate limit exceeded")
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail="twelvedata upstream error")

    values = payload.get("values") or []
    if not values:
        raise HTTPException(status_code=404, detail="no daily bars returned by twelvedata")

    meta_symbol = payload.get("meta", {}).get("symbol", clean_symbol).upper()
    bars: list[dict] = []
    for row in values:
        raw_vol = row.get("volume")
        bars.append(
            {
                "symbol": meta_symbol,
                "date": date.fromisoformat(row["datetime"][:10]),
                "open": float(row["open"]) if row.get("open") is not None else None,
                "high": float(row["high"]) if row.get("high") is not None else None,
                "low": float(row["low"]) if row.get("low") is not None else None,
                "close": float(row["close"]),
                "volume": int(float(raw_vol)) if raw_vol is not None else None,
            }
        )
    return bars

def fetch_eod_from_twelvedata(symbol: str) -> dict:
    return fetch_daily_history_from_twelvedata(symbol, days=1)[0]