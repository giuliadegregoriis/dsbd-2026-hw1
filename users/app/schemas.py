from pydantic import BaseModel, Field

# l'API: cosa un client invia e riceve


class UserIn(BaseModel):               # cosa un client invia per registrarsi
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$")   # forma minima: qualcosa@qualcosa


class UserOut(UserIn):                 # cosa users restituisce
    id: int                            # assegnato da users
