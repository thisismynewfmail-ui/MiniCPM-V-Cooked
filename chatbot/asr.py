"""Automatic Speech Recognition (ASR) providers.

Supported backends (selected via ASR_SERVER env var):
  - openai    : OpenAI Whisper API (cloud)
  - whisper   : Local openai-whisper model
  - gemini    : Google Gemini API
"""

import logging
import os

from chatbot import config

logger = logging.getLogger(__name__)


def _get_openai_client():
    from openai import OpenAI

    kwargs = {"api_key": config.OPENAI_API_KEY}
    if config.OPENAI_API_BASE_URL:
        kwargs["base_url"] = config.OPENAI_API_BASE_URL
    return OpenAI(**kwargs)


def _recognize_openai(audio_path: str) -> str:
    client = _get_openai_client()
    lang = config.WHISPER_LANGUAGE.lower()[:2] if config.WHISPER_LANGUAGE else None
    with open(audio_path, "rb") as f:
        result = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            **({"language": lang} if lang else {}),
        )
    return result.text.strip()


def _recognize_local_whisper(audio_path: str) -> str:
    import whisper  # type: ignore

    model_path = config.WHISPER_MODEL_SIZE_OR_PATH
    model = whisper.load_model(model_path)
    lang = config.WHISPER_LANGUAGE if config.WHISPER_LANGUAGE else None
    result = model.transcribe(audio_path, language=lang)
    return result["text"].strip()


def _recognize_gemini(audio_path: str) -> str:
    from google import genai  # type: ignore

    client = genai.Client(api_key=config.GEMINI_API_KEY)
    with open(audio_path, "rb") as f:
        audio_bytes = f.read()

    response = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=[
            {"text": "Transcribe the following audio accurately. Return only the transcription text."},
            {"inline_data": {"mime_type": "audio/wav", "data": audio_bytes}},
        ],
    )
    return response.text.strip()


# ── Public API ───────────────────────────────────────────────────────────────

_BACKENDS = {
    "openai": _recognize_openai,
    "whisper": _recognize_local_whisper,
    "gemini": _recognize_gemini,
}


def recognize(audio_path: str) -> str:
    """Recognize speech from *audio_path*.  Returns transcribed text or ``""``."""
    if not os.path.exists(audio_path):
        return ""
    if os.path.getsize(audio_path) < 1000:
        logger.info("Audio file too small – skipping ASR")
        return ""

    backend = _BACKENDS.get(config.ASR_SERVER)
    if backend is None:
        logger.error("Unsupported ASR_SERVER=%r", config.ASR_SERVER)
        return ""

    try:
        text = backend(audio_path)
        logger.info("[ASR] %s", text)
        return text
    except Exception as exc:
        logger.error("ASR failed: %s", exc)
        return ""
