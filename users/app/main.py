from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base, engine, get_session
from app.models import User
from app.portfolio import ensure_no_portfolio
from app.schemas import UserIn, UserOut

Base.metadata.create_all(engine)        # crea le tabelle mancanti all'avvio del servizio

app = FastAPI(title="users")


def find_by_email(session: Session, email: str) -> User | None:
    return session.scalars(select(User).where(User.email == email)).first()


@app.get("/health")
def health(session: Session = Depends(get_session)):
    session.execute(text("SELECT 1"))   # verifica anche la connessione al database
    return {"service": "users", "status": "ok"}


@app.post("/users", response_model=UserOut, status_code=201)
def create_user(data: UserIn, session: Session = Depends(get_session)):
    user = User(**data.model_dump())            # una riga, dai dati della richiesta
    session.add(user)
    try:
        session.commit()                        # una INSERT, in una transazione locale
    except IntegrityError:                      # il vincolo unique ha rifiutato la riga
        session.rollback()
        raise HTTPException(status_code=409, detail="email already registered")
    return user


@app.get("/users", response_model=list[UserOut])
def list_users(session: Session = Depends(get_session)):
    return session.scalars(select(User).order_by(User.id)).all()


@app.get("/users/{email}", response_model=UserOut)
def get_user(email: str, session: Session = Depends(get_session)):
    user = find_by_email(session, email)        # SELECT ... WHERE email = ?
    if user is None:
        raise HTTPException(status_code=404, detail="user not found")
    return user


@app.delete("/users/{email}", status_code=204)
def delete_user(email: str, session: Session = Depends(get_session)):
    user = find_by_email(session, email)
    if user is None:
        raise HTTPException(status_code=404, detail="user not found")

    ensure_no_portfolio(email)                  # impedisce la cancellazione se ha ancora un portafoglio

    session.delete(user)                        # una DELETE, al commit
    session.commit()