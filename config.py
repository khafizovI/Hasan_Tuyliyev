import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
CHANNEL_ID = os.getenv("CHANNEL_ID")
SUBSCRIPTION_TEXT = os.getenv("SUBSCRIPTION_TEXT")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set. Please create a .env file based on .env.example.")

# Comma-separated list of admin IDs -> set[int]
ADMIN_IDS = set()
_raw_admins = os.getenv("ADMIN_IDS", "")
for part in _raw_admins.replace(" ", "").split(","):
    if part:
        try:
            ADMIN_IDS.add(int(part))
        except ValueError:
            pass

DATABASE_PATH = os.getenv("DATABASE_PATH", "data/bot.db")
REWARDS_TEXT = os.getenv("REWARDS_TEXT", "No rewards configured yet. Please contact the admin.")

# Taplink URL for 'Internetda biz' button
TAPLINK_URL = os.getenv(
    "TAPLINK_URL",
    "https://taplink.cc/hasantuyliyev?fbclid=PAdGRjcANgqWdleHRuA2FlbQIxMQABp4SPOiFQXt44_Yb4ZzPFkjIom4DtuCo4hFc4ZWmBPHh-v6ak-hSfQEue2jHG_aem_LjZcly7e5DqPc8B6OfSl9A",
)


def _get_sticker(key: str):
    val = os.getenv(key, "").strip()
    return val or None


def _get_bool(key: str, default: bool = False) -> bool:
    v = os.getenv(key)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "y", "on"}


# Daily report settings
_chat = os.getenv("REPORT_CHAT_ID", "").strip()
REPORT_CHAT_ID = int(_chat) if _chat not in {"", None} else None
DAILY_REPORT_ENABLED = _get_bool("DAILY_REPORT_ENABLED", False)
try:
    DAILY_REPORT_HOUR = max(0, min(23, int(os.getenv("DAILY_REPORT_HOUR", "9"))))
except ValueError:
    DAILY_REPORT_HOUR = 9
try:
    DAILY_REPORT_MINUTE = max(0, min(59, int(os.getenv("DAILY_REPORT_MINUTE", "0"))))
except ValueError:
    DAILY_REPORT_MINUTE = 0


