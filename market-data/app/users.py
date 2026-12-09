import time

import httpx
from fastapi import HTTPException

from app.config import PAUSE, REMOTE_ATTEMPTS, REMOTE_TIMEOUT, USERS_URL

# la chiamata a users: l'unico modo in cui market-data verifica che l'utente esista


def ensure_user_exists(email: str) -> None:
    for attempt in range(1, REMOTE_ATTEMPTS + 1):
        try:
            response = httpx.get(
                f"{USERS_URL}/users/{email}",
                timeout=REMOTE_TIMEOUT,
            )
        except httpx.TransportError:
            if attempt == REMOTE_ATTEMPTS:
                raise HTTPException(status_code=503, detail="users unavailable")
            time.sleep(PAUSE * attempt)
            continue

        if response.status_code == 404:
            raise HTTPException(status_code=404, detail="unknown user")
        if response.status_code >= 500:
            if attempt == REMOTE_ATTEMPTS:
                raise HTTPException(status_code=503, detail="users unavailable")
            time.sleep(PAUSE * attempt)
            continue
        if response.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"users error: {response.status_code}")
        return