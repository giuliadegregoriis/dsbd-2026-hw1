from pydantic import BaseModel, Field

# l'API: cosa un client invia e riceve


class UserIn(BaseModel):              
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$")  


class UserOut(UserIn):                
    id: int                          