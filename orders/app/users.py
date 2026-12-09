import time

import httpx
from fastapi import HTTPException

from app.config import PAUSE, REMOTE_ATTEMPTS, REMOTE_TIMEOUT, USERS_URL

# the call to users: the only way orders checks if a user exists


def user_exists(email: str) -> bool:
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
            return False
        if response.status_code >= 500:
            if attempt == REMOTE_ATTEMPTS:
                raise HTTPException(status_code=503, detail="users unavailable")
            time.sleep(PAUSE * attempt)
            continue
        if response.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"users error: {response.status_code}")
        return True
    return False