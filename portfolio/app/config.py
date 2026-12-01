import os

# la configurazione di portfolio: il suo database, dove sta users, il capitale iniziale

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://trading:trading@127.0.0.1:5432/portfolio")
USERS_URL = os.environ.get("USERS_URL", "http://127.0.0.1:8001")
INITIAL_CAPITAL = 10_000                                        # USD, come da homework
