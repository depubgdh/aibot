"""Sozlamalar (muhit o'zgaruvchilari). Qolganini admin botning o'zida o'zgartiradi."""
import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x.strip().isdigit()}
CHANNEL_ID = os.getenv("CHANNEL_ID", "")                 # ixtiyoriy: @kanal yoki -100...; botda ham o'rnatiladi
DB_PATH = os.getenv("DB_PATH", "multbot.sqlite3")
PORT = int(os.getenv("PORT", "8080"))
TZ_HOURS = int(os.getenv("TZ_HOURS", "5"))               # O'zbekiston = UTC+5
POST_TIME = os.getenv("POST_TIME", "18:00")              # kunlik joylash vaqti (botda o'zgartiriladi)
TTS_VOICE = os.getenv("TTS_VOICE", "uz-UZ-MadinaNeural")  # erkak ovoz: uz-UZ-SardorNeural
# Hikoya yozuvchi AI (ixtiyoriy). OpenAI-mos har qanday xizmat: OpenAI, Groq, Gemini (OpenAI-compat), OpenRouter...
LLM_URL = os.getenv("LLM_URL", "").rstrip("/")           # masalan https://api.groq.com/openai/v1
LLM_KEY = os.getenv("LLM_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
# Pullik AI video xizmati uchun joy (kelajakda): AI_VIDEO_PROVIDER=runway|kling|veo ...
AI_VIDEO_PROVIDER = os.getenv("AI_VIDEO_PROVIDER", "")
AI_VIDEO_KEY = os.getenv("AI_VIDEO_KEY", "")
W, H, FPS = 720, 1280, 24                                # 9:16 (Shorts / Reels / Telegram)

AUTH_MAX_AGE = 86400
WEBAPP_URL = os.getenv("WEBAPP_URL", os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")
DEV = os.getenv("DEV") == "1"
