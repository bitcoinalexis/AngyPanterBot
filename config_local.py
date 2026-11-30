import os

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "si", "on")


MASTER_API_KEY = os.getenv("BYBIT_API_KEY", "")
MASTER_API_SECRET = os.getenv("BYBIT_API_SECRET", "")
BYBIT_TESTNET = _env_bool("BYBIT_TESTNET", False)
EXECUTE_REAL_TRADES = _env_bool("EXECUTE_REAL_TRADES", False)
PLAY_SOUND = _env_bool("PLAY_NOTIFICATION_SOUND", False)

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

if not MASTER_API_KEY or not MASTER_API_SECRET:
    print("Aviso: BYBIT_API_KEY / BYBIT_API_SECRET no configuradas. Copia .env.example a .env y completa tus credenciales.")
