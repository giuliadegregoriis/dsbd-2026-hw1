import os

# la configurazione di portfolio: il suo database, dove sta users, la porta gRPC

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://trading:trading@127.0.0.1:5432/portfolio",
)
USERS_URL = os.environ.get("USERS_URL", "http://127.0.0.1:8001")
USERS_TIMEOUT = float(os.environ.get("USERS_TIMEOUT", "2"))
USERS_ATTEMPTS = int(os.environ.get("USERS_ATTEMPTS", "3"))
PAUSE = float(os.environ.get("PAUSE", "0.5"))
GRPC_PORT = int(os.environ.get("GRPC_PORT", "50051"))
INITIAL_CASH = 10000.0