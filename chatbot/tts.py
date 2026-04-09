"""Text-to-Speech (TTS) providers.

Supported backends (selected via TTS_SERVER env var):
  - openai   : OpenAI TTS API (cloud)
  - gemini   : Google Gemini TTS API
  - piper    : Piper TTS (local, via binary)
  - espeak-ng: espeak-ng (local)

Each backend returns ``(audio_bytes, duration_ms, format_str)`` or
``(None, 0, format_str)`` on failure.
"""

import io
import logging
import os
import struct
import subprocess
import wave

from chatbot import config

logger = logging.getLogger(__name__)

# Type alias for TTS result
TTSResult = tuple[bytes | None, int, str]


def _estimate_duration_ms(text: str) -> int:
    """Rough estimate: ~150 ms per word."""
    return max(500, len(text.split()) * 150)


# ── OpenAI ───────────────────────────────────────────────────────────────────

def _tts_openai(text: str) -> TTSResult:
    from openai import OpenAI

    kwargs = {"api_key": config.OPENAI_API_KEY}
    if config.OPENAI_API_BASE_URL:
        kwargs["base_url"] = config.OPENAI_API_BASE_URL
    client = OpenAI(**kwargs)

    response = client.audio.speech.create(
        model=config.OPENAI_TTS_MODEL,
        voice=config.OPENAI_TTS_VOICE,
        input=text,
        response_format="mp3",
    )
    data = response.content
    duration = _estimate_duration_ms(text)
    return data, duration, "mp3"


# ── Gemini ───────────────────────────────────────────────────────────────────

def _tts_gemini(text: str) -> TTSResult:
    from google import genai  # type: ignore

    client = genai.Client(api_key=config.GEMINI_API_KEY)

    tts_model = os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
    speaker = os.getenv("GEMINI_TTS_SPEAKER", "Callirrhoe")

    response = client.models.generate_content(
        model=tts_model,
        contents=text,
        config={
            "response_modalities": ["AUDIO"],
            "speech_config": {
                "voice_config": {"prebuilt_voice_config": {"voice_name": speaker}}
            },
        },
    )

    audio_data = response.candidates[0].content.parts[0].inline_data.data
    # Gemini returns raw PCM – wrap in WAV
    wav_buf = _pcm_to_wav(audio_data, sample_rate=24000)
    duration = len(audio_data) // (24000 * 2) * 1000  # 16-bit mono
    return wav_buf, max(duration, 500), "wav"


# ── Piper (local) ───────────────────────────────────────────────────────────

def _tts_piper(text: str) -> TTSResult:
    binary = config.PIPER_BINARY_PATH
    model = config.PIPER_MODEL_PATH
    if not binary or not model:
        raise RuntimeError("PIPER_BINARY_PATH and PIPER_MODEL_PATH must be set")

    proc = subprocess.run(
        [binary, "--model", model, "--output-raw"],
        input=text.encode(),
        capture_output=True,
        timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Piper failed: {proc.stderr.decode()}")

    wav_buf = _pcm_to_wav(proc.stdout, sample_rate=22050)
    duration = len(proc.stdout) // (22050 * 2) * 1000
    return wav_buf, max(duration, 500), "wav"


# ── espeak-ng (local) ───────────────────────────────────────────────────────

def _tts_espeak(text: str) -> TTSResult:
    binary = os.getenv("ESPEAK_NG_BINARY_PATH", "espeak-ng")
    voice = os.getenv("ESPEAK_NG_VOICE", "en")
    speed = os.getenv("ESPEAK_NG_SPEED", "175")

    proc = subprocess.run(
        [binary, "-v", voice, "-s", speed, "--stdout", text],
        capture_output=True,
        timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"espeak-ng failed: {proc.stderr.decode()}")

    duration = _wav_duration_ms(proc.stdout)
    return proc.stdout, duration, "wav"


# ── Helpers ──────────────────────────────────────────────────────────────────

def _pcm_to_wav(pcm: bytes, sample_rate: int = 24000, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return buf.getvalue()


def _wav_duration_ms(data: bytes) -> int:
    try:
        buf = io.BytesIO(data)
        with wave.open(buf, "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return int(frames / rate * 1000) if rate else 0
    except Exception:
        return 1000


# ── Public API ───────────────────────────────────────────────────────────────

_BACKENDS = {
    "openai": _tts_openai,
    "gemini": _tts_gemini,
    "piper": _tts_piper,
    "espeak-ng": _tts_espeak,
}


def synthesize(text: str) -> TTSResult:
    """Convert *text* to speech audio.

    Returns ``(audio_bytes, duration_ms, format)`` or ``(None, 0, fmt)`` on
    failure.
    """
    text = text.strip()
    if not text:
        return None, 0, "mp3"

    backend = _BACKENDS.get(config.TTS_SERVER)
    if backend is None:
        logger.error("Unsupported TTS_SERVER=%r", config.TTS_SERVER)
        return None, 0, "mp3"

    try:
        return backend(text)
    except Exception as exc:
        logger.error("TTS failed: %s", exc)
        return None, 0, "mp3"
