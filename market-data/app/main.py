from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import Base, engine, get_session

# TODO: importare i models qui prima di create_all
Base.metadata.create_all(engine)

app = FastAPI(title="market-data")


@app.get("/health")
def health(session: Session = Depends(get_session)):
    session.execute(text("SELECT 1"))     # verifica anche la connessione al database
    return {"service": "market-data", "status": "ok"}
