import os

# la configurazione di market-data: il suo database, dove sta users, la fonte esterna

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://trading:trading@127.0.0.1:5432/marketdata",
)
USERS_URL = os.environ.get("USERS_URL", "http://127.0.0.1:8001")
TWELVEDATA_API_KEY = os.environ.get("TWELVEDATA_API_KEY", "")
TWELVEDATA_BASE_URL = os.environ.get("TWELVEDATA_BASE_URL", "https://api.twelvedata.com")
COLLECT_HOUR = int(os.environ.get("COLLECT_HOUR", "22"))
COLLECT_MINUTE = int(os.environ.get("COLLECT_MINUTE", "0"))
COLLECT_TIMEZONE = os.environ.get("COLLECT_TIMEZONE", "Europe/Rome")
REMOTE_TIMEOUT = float(os.environ.get("REMOTE_TIMEOUT", "5"))
REMOTE_ATTEMPTS = int(os.environ.get("REMOTE_ATTEMPTS", "3"))
PAUSE = float(os.environ.get("PAUSE", "0.5"))