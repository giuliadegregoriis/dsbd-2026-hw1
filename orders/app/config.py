import os

# la configurazione di orders: il suo database, dove stanno gli altri servizi

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://trading:trading@127.0.0.1:5432/orders")
USERS_URL = os.environ.get("USERS_URL", "http://127.0.0.1:8001")
MARKETDATA_URL = os.environ.get("MARKETDATA_URL", "http://127.0.0.1:8002")
PORTFOLIO_GRPC_ADDR = os.environ.get("PORTFOLIO_GRPC_ADDR", "127.0.0.1:50051")   # host:porta del gRPC di portfolio
