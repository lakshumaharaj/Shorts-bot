"""All settings come from environment variables (GitHub secrets / vars)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "output"
MUSIC_DIR = ROOT / "assets" / "music"
HISTORY_FILE = DATA_DIR / "history.json"


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


# --- Script writing (free: Google AI Studio key) ---
GEMINI_API_KEY = env("GEMINI_API_KEY")
# used ONLY for the 6 daily videos, and only once the main key's daily quota is completely used up
GEMINI_BACKUP_API_KEY = env("GEMINI_BACKUP_API_KEY")
# owner's rule (3 Dec): the SPARE video may also use the test key as a last resort (set only on spare-video runs)
GEMINI_SPARE_EXTRA_KEY = env("GEMINI_SPARE_EXTRA_KEY")
# owner's rule (3 Dec): when main AND backup are both used up, the test key may run ONLY a daily video's quality
# steps (audit/rewrite, visual review + its redraw) so they are never skipped (set only on main upload runs)
GEMINI_QUALITY_EXTRA_KEY = env("GEMINI_QUALITY_EXTRA_KEY")
# extra models to try; normally empty because the newest models are discovered from Google automatically
GEMINI_MODELS = [m for m in env("GEMINI_MODELS", "").split(",") if m]

# --- Images (free) ---
# Optional Cloudflare Workers AI (free daily allowance). Pollinations needs no key.
CF_ACCOUNT_ID = env("CF_ACCOUNT_ID")
CF_API_TOKEN = env("CF_API_TOKEN")
IMAGE_STYLE = env(
    "IMAGE_STYLE",
    "hyper-detailed 3D animated render, cinematic lighting, dramatic close-up, "
    "soft depth of field, vibrant colors, clean background, no text, no watermark",
)

# --- Voice ---
# kokoro = free open-source neural voice (default), piper = lighter backup, edge = Microsoft (often blocked on GitHub)
VOICE_ENGINE = env("VOICE_ENGINE", "gemini")
KOKORO_VOICE = env("KOKORO_VOICE", "am_fenrir")
KOKORO_SPEED = float(env("KOKORO_SPEED", "1.0"))
PITCH_SHIFT = env("PITCH_SHIFT", "0") == "1"
# Target video length: 35-50 s (Shorts retain better when shorter), with a buffer (30-58 s allowed). Voice is gently sped up / slowed down to fit.
MIN_SECONDS = float(env("MIN_SECONDS", "30"))
MAX_SECONDS = float(env("MAX_SECONDS", "58"))
GEMINI_VOICE = env("GEMINI_VOICE", "Charon")  # used when VOICE_ENGINE=gemini
TTS_VOICE = env("TTS_VOICE", "en-US-AndrewMultilingualNeural")
TTS_RATE = env("TTS_RATE", "+8%")
# Backup voice that runs inside the bot (https://rhasspy.github.io/piper-samples/)
PIPER_VOICE = env("PIPER_VOICE", "en_US-ryan-high")
PIPER_LENGTH_SCALE = float(env("PIPER_LENGTH_SCALE", "0.9"))  # <1 = faster speech

# --- YouTube ---
YT_CLIENT_ID = env("YT_CLIENT_ID")
YT_CLIENT_SECRET = env("YT_CLIENT_SECRET")
YT_REFRESH_TOKEN = env("YT_REFRESH_TOKEN")
YT_PRIVACY = env("YT_PRIVACY", "private").lower()  # public | unlisted | private
if YT_PRIVACY not in ("public", "unlisted", "private"):
    YT_PRIVACY = "private"  # safe default: never publish by accident
YT_CATEGORY_ID = env("YT_CATEGORY_ID", "27")  # 27 = Education

# --- Video ---
STYLE = env("STYLE", "cinematic")            # cinematic (dark, glowing, minimal characters) | flat (bright cartoon)
CAPTIONS = env("CAPTIONS", "1") == "1"  # big bold captions, spoken word highlighted
SOUND_DESIGN = env("SOUND_DESIGN", "1") == "1"  # subtle ambience, whooshes, impacts, music pad
W, H, FPS = 1080, 1920, 30
CAPTION_FONT = env("CAPTION_FONT", "DejaVu Sans")
MUSIC_VOLUME = float(env("MUSIC_VOLUME", "0.12"))

# Everyday topics that work for anyone aged 13-50 (no niche science, nothing childish).
CATEGORIES = [
    "rare events that happened once (or almost never) in human history (the year without a summer, the dancing plague...)",
    "what if Earth or nature were different (no Moon, Earth spinning faster, all ice melting, no oxygen for 5 seconds...)",
    "what if something everyday changed (drinking water, sleep, money, phones, the internet, food...)",
    "how everyday things actually work, the simple version people search on YouTube (fridge, plane, microwave, Wi-Fi...)",
    "animals with unbelievable real abilities (mantis shrimp punch, octopus brains, tardigrades...)",
    "your body & health awareness that is genuinely useful (what really happens when you skip sleep, drink soda...)",
]

# Series formats rotate so the channel never feels template-made (YouTube penalises repetitive mass-produced content).
FORMATS = {
    "what_if": "WHAT IF: a big 'what if...?' about Earth, nature or everyday life, lived step by step (Day 1 -> Year 1 -> 100 years, or small -> huge).",
    "rare_history": "ONCE IN HUMAN HISTORY: a real event that happened once or almost never; told as a story - where and when, what happened step by step, the strange twist, why it still matters.",
    "how_it_works": "HOW IT ACTUALLY WORKS: a simple everyday thing explained in plain words a 12-year-old gets instantly; no science terms, one clear 'aha' shown inside the object.",
    "animal_power": "ANIMAL SUPERPOWER: one real animal's unbelievable ability, shown with the real-looking animal and compared side by side with something human.",
}
# the daily batch of 6: history and what-if most often (owner's request, 2 Dec 2026)
FORMAT_MIX = ["what_if", "rare_history", "how_it_works", "animal_power"]  # rotates over the 3 shorts a day (9 Dec 2026)
