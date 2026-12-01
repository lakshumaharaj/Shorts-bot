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
    "space & the universe (big 'what if' questions everyone wonders about)",
    "famous history everyone knows (pyramids, dinosaurs, Titanic, ancient Rome...)",
    "your body (why do we..., what happens to you when...)",
    "food & drink everyone eats (why it tastes/works that way)",
    "planet Earth & weather (why is the sky..., what if the ocean...)",
    "'what would happen if...' scenarios about everyday life",
    "how everyday things really work (phones, money, planes, sleep...)",
    "common animals people love (cats, dogs, sharks, birds... why do they...)",
    "the mind & everyday habits (why do we..., why does it feel like...)",
    "great inventions that changed daily life",
]

# Series formats rotate so the channel never feels template-made (YouTube penalises repetitive mass-produced content).
FORMATS = {
    "what_if": "WHAT IF: a big 'what if...?' lived step by step (Day 1 -> Year 1 -> 100 years, or small -> huge).",
    "survive": "COULD YOU SURVIVE: put 'you' in an extreme situation; each step is a new danger and what keeps you alive (or not).",
    "myth": "MYTH OR FACT: open with a thing everyone believes, reveal the twist, then the real reason with proof.",
    "why": "WHY DOES...: an everyday mystery ('Why do we yawn?'); start from the weirdest part, peel it back layer by layer.",
    "versus": "WHO WINS / WHICH IS BIGGER: two famous things go head to head in 3 rounds; a surprising winner.",
    "how_it_was": "HOW DID THEY...: how people did something before modern tech (pyramids, ice, light); show the clever trick.",
}
