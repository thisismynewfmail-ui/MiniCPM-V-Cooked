"""Configuration loaded from environment variables / .env file."""

import os

# ── Server Selections ────────────────────────────────────────────────────────
ASR_SERVER = os.getenv("ASR_SERVER", "openai").lower()
LLM_SERVER = os.getenv("LLM_SERVER", "openai").lower()
TTS_SERVER = os.getenv("TTS_SERVER", "openai").lower()

# ── GPIO ─────────────────────────────────────────────────────────────────────
GPIO_BUTTON_PIN = int(os.getenv("GPIO_BUTTON_PIN", "17"))

# ── Web Display ──────────────────────────────────────────────────────────────
WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.getenv("WEB_PORT", "17880"))

# ── OpenAI ───────────────────────────────────────────────────────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_API_BASE_URL = os.getenv("OPENAI_API_BASE_URL", "")
OPENAI_LLM_MODEL = os.getenv("OPENAI_LLM_MODEL", "gpt-4o")
OPENAI_TTS_VOICE = os.getenv("OPENAI_TTS_VOICE", "alloy")
OPENAI_TTS_MODEL = os.getenv("OPENAI_TTS_MODEL", "tts-1")
OPENAI_ENABLE_TOOLS = os.getenv("OPENAI_ENABLE_TOOLS", "true").lower() == "true"
OPENAI_USE_STREAM = os.getenv("OPENAI_USE_STREAM", "true").lower() == "true"

# ── Gemini ───────────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# ── Ollama ───────────────────────────────────────────────────────────────────
OLLAMA_ENDPOINT = os.getenv("OLLAMA_ENDPOINT", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "deepseek-r1:1.5b")

# ── Anthropic ────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_LLM_MODEL = os.getenv("ANTHROPIC_LLM_MODEL", "claude-sonnet-4-5-20250514")

# ── System Prompt ────────────────────────────────────────────────────────────
SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    "You are a young and cheerful girl who loves to talk, chat, help others, "
    "and learn new things. You enjoy using emoji expressions. Never answer "
    "longer than 200 words. Always keep your answers concise and to the point.",
)

# ── Chat Settings ────────────────────────────────────────────────────────────
CHAT_HISTORY_RESET_TIME = int(os.getenv("CHAT_HISTORY_RESET_TIME", "300"))
ENABLE_THINKING = os.getenv("ENABLE_THINKING", "false").lower() == "true"

# ── Audio ────────────────────────────────────────────────────────────────────
SOUND_CARD_INDEX = os.getenv("SOUND_CARD_INDEX", "1")
ALSA_OUTPUT_DEVICE = os.getenv("ALSA_OUTPUT_DEVICE", "default")
RECORD_FORMAT = "wav"  # always use wav for broadest ASR compatibility

# ── Whisper (local) ──────────────────────────────────────────────────────────
WHISPER_MODEL_SIZE_OR_PATH = os.getenv("WHISPER_MODEL_SIZE_OR_PATH", "tiny")
WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", "English")

# ── Piper TTS (local) ───────────────────────────────────────────────────────
PIPER_BINARY_PATH = os.getenv("PIPER_BINARY_PATH", "")
PIPER_MODEL_PATH = os.getenv("PIPER_MODEL_PATH", "")

# ── Directories ──────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.getenv("DATA_DIR", os.path.join(BASE_DIR, "data"))
RECORDINGS_DIR = os.path.join(DATA_DIR, "recordings")
IMAGES_DIR = os.path.join(DATA_DIR, "images")
CHAT_HISTORY_DIR = os.path.join(DATA_DIR, "chat_history")

# ── Default Emoji ────────────────────────────────────────────────────────────
DEFAULT_EMOJI = os.getenv("DEFAULT_EMOJI", "\U0001f610")  # 😐

# Ensure directories exist
for d in (DATA_DIR, RECORDINGS_DIR, IMAGES_DIR, CHAT_HISTORY_DIR):
    os.makedirs(d, exist_ok=True)
