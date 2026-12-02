from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class User(Base):                      # la tabella users, come classe
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)   # l'utente è identificato dall'email
