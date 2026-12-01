import os

# la configurazione di users, letta dall'ambiente all'avvio

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://trading:trading@127.0.0.1:5432/users")
