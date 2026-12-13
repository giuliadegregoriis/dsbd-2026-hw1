from pydantic import BaseModel, Field



class UserIn(BaseModel):              
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$")  


class UserOut(UserIn):                
    id: int                          