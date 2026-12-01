import os

# la configurazione di market-data: il suo database, dove sta users, la fonte esterna

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://trading:trading@127.0.0.1:5432/marketdata")
USERS_URL = os.environ.get("USERS_URL", "http://127.0.0.1:8001")
TWELVEDATA_API_KEY = os.environ.get("TWELVEDATA_API_KEY", "")   # la fonte esterna è ancora da decidere
