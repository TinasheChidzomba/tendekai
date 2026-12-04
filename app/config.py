"""All settings come from the .env file (copy .env.example to .env and fill it in)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def env(name: str, default: str = "") -> str:
    value = os.getenv(name, default)
    return value.strip() if isinstance(value, str) else default


CAIMEX_API_KEY = env("CAIMEX_API_KEY")
CAIMEX_BASE_URL = env("CAIMEX_BASE_URL", "https://api.caimex.ai/v1").rstrip("/")
CAIMEX_CA_BUNDLE = env("CAIMEX_CA_BUNDLE")          # optional path to a .pem file
CAIMEX_TIMEOUT = float(env("CAIMEX_TIMEOUT", "25"))

_fast = env("MODEL_FAST", "caimex/auto")
MODELS = {
    "fast": _fast,                                   # scan, extract, classify (C3, C5, C6)
    "strong": env("MODEL_STRONG") or _fast,          # judge, only when unsure (C4)
    "omni": env("MODEL_OMNI"),                       # hear voice notes (C1); empty = voice off
    "vision": env("MODEL_VISION") or env("MODEL_OMNI"),  # read photos (C2); empty = photos off
    "embed": env("MODEL_EMBED"),                     # retrieval for Mutero Check; empty = keyword search
    "chat": env("MODEL_CHAT") or _fast,              # answer and explain (C7, C8)
    "naive": env("MODEL_NAIVE") or _fast,            # ONLY for the guard-off sandbox demo
    "asr": env("MODEL_ASR"),                         # optional speech-to-text model
}
MODEL_FALLBACK = env("MODEL_FALLBACK")               # optional second model if the first fails

DEMO_MODE = env("DEMO_MODE", "auto").lower()         # auto | on | off
SANDBOX = env("SANDBOX", "on").lower() in ("on", "true", "1", "yes")   # allows the guard-off demo
DB_PATH = Path(env("DB_PATH", str(ROOT / "data" / "tendekai.db")))


def ai_enabled() -> bool:
    """Real CAIMEX calls only when a key exists and demo mode is not forced on."""
    if DEMO_MODE in ("on", "true", "1", "yes"):
        return False
    return bool(CAIMEX_API_KEY)
