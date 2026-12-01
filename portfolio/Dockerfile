# L'immagine base: Debian con Python 3.11
FROM python:3.11-slim

# La cartella dove girano le istruzioni successive e il servizio
WORKDIR /app

# La lista dei pacchetti, poi i pacchetti
COPY requirements.txt .
RUN pip install -r requirements.txt

# Il codice del servizio
COPY app/ app/

# Il processo che il container avvia
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003"]
