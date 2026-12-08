import time

import httpx
from fastapi import HTTPException

from app.config import PAUSE, USERS_ATTEMPTS, USERS_TIMEOUT, USERS_URL

# client HTTP verso users (stessa logica di catalogue.py)


def ensure_user_exists(email: str) -> None:
    for attempt in range(1, USERS_ATTEMPTS + 1):
        try:
            response = httpx.get(
                f"{USERS_URL}/users/{email}",
                timeout=USERS_TIMEOUT,
            )
        except httpx.TransportError:
            if attempt == USERS_ATTEMPTS:
                raise HTTPException(status_code=503, detail="users unavailable")
            time.sleep(PAUSE * attempt)
            continue
        if response.status_code == 404:
            raise HTTPException(status_code=404, detail="user not found")
        if response.status_code >= 500:
            if attempt == USERS_ATTEMPTS:
                raise HTTPException(status_code=503, detail="users unavailable")
            time.sleep(PAUSE * attempt)
            continue
        response.raise_for_status()
        return