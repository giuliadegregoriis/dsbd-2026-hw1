import time

import httpx
from fastapi import HTTPException

from app.config import MARKETDATA_URL, PAUSE, REMOTE_ATTEMPTS, REMOTE_TIMEOUT

# the call to market-data: the only way orders reads the latest close price


def get_latest_price(symbol: str) -> dict | None:
    for attempt in range(1, REMOTE_ATTEMPTS + 1):
        try:
            response = httpx.get(
                f"{MARKETDATA_URL}/prices/{symbol}/latest",
                timeout=REMOTE_TIMEOUT,
            )
        except httpx.TransportError:
            if attempt == REMOTE_ATTEMPTS:
                raise HTTPException(status_code=503, detail="market-data unavailable")
            time.sleep(PAUSE * attempt)
            continue

        if response.status_code == 404:
            return None
        if response.status_code == 429:
            raise HTTPException(status_code=429, detail="market-data rate limit exceeded")
        if response.status_code >= 500:
            if attempt == REMOTE_ATTEMPTS:
                raise HTTPException(status_code=503, detail="market-data unavailable")
            time.sleep(PAUSE * attempt)
            continue
        if response.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"market-data error: {response.status_code}")
        return response.json()
    return None