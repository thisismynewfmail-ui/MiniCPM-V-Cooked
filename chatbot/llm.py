"""LLM chat provider with streaming support.

Supported backends (selected via LLM_SERVER env var):
  - openai     : OpenAI ChatGPT API
  - ollama     : Ollama (local, via OpenAI-compatible endpoint)
  - gemini     : Google Gemini API
  - anthropic  : Anthropic Claude API
"""

import json
import logging
import time
from typing import Callable, Optional

from chatbot import config

logger = logging.getLogger(__name__)

# ── Chat history ─────────────────────────────────────────────────────────────

_messages: list[dict] = [{"role": "system", "content": config.SYSTEM_PROMPT}]
_last_message_time: float = 0.0


def reset_history() -> None:
    global _messages
    _messages = [{"role": "system", "content": config.SYSTEM_PROMPT}]


def _maybe_reset() -> None:
    global _last_message_time
    if time.time() - _last_message_time > config.CHAT_HISTORY_RESET_TIME:
        reset_history()
    _last_message_time = time.time()


# ── OpenAI backend ───────────────────────────────────────────────────────────

def _openai_client():
    from openai import OpenAI

    kwargs = {"api_key": config.OPENAI_API_KEY}
    if config.OPENAI_API_BASE_URL:
        kwargs["base_url"] = config.OPENAI_API_BASE_URL
    return OpenAI(**kwargs)


def _chat_openai(
    user_text: str,
    partial_cb: Callable[[str], None],
    end_cb: Callable[[], None],
    thinking_cb: Optional[Callable[[str], None]] = None,
) -> None:
    client = _openai_client()
    _messages.append({"role": "user", "content": user_text})

    stream = client.chat.completions.create(
        model=config.OPENAI_LLM_MODEL,
        messages=_messages,
        stream=True,
    )
    answer = ""
    for chunk in stream:
        delta = chunk.choices[0].delta if chunk.choices else None
        if delta and delta.content:
            answer += delta.content
            partial_cb(delta.content)

    _messages.append({"role": "assistant", "content": answer})
    end_cb()


# ── Ollama backend (OpenAI-compatible) ───────────────────────────────────────

def _chat_ollama(
    user_text: str,
    partial_cb: Callable[[str], None],
    end_cb: Callable[[], None],
    thinking_cb: Optional[Callable[[str], None]] = None,
) -> None:
    from openai import OpenAI

    client = OpenAI(api_key="ollama", base_url=f"{config.OLLAMA_ENDPOINT}/v1")
    _messages.append({"role": "user", "content": user_text})

    stream = client.chat.completions.create(
        model=config.OLLAMA_MODEL,
        messages=_messages,
        stream=True,
    )
    answer = ""
    for chunk in stream:
        delta = chunk.choices[0].delta if chunk.choices else None
        if delta and delta.content:
            answer += delta.content
            partial_cb(delta.content)

    _messages.append({"role": "assistant", "content": answer})
    end_cb()


# ── Gemini backend ───────────────────────────────────────────────────────────

def _chat_gemini(
    user_text: str,
    partial_cb: Callable[[str], None],
    end_cb: Callable[[], None],
    thinking_cb: Optional[Callable[[str], None]] = None,
) -> None:
    from google import genai  # type: ignore

    client = genai.Client(api_key=config.GEMINI_API_KEY)
    _messages.append({"role": "user", "content": user_text})

    # Gemini uses its own message format
    gemini_msgs = []
    for m in _messages:
        role = "model" if m["role"] == "assistant" else "user"
        if m["role"] == "system":
            role = "user"  # Gemini treats system as user with a prefix
        gemini_msgs.append({"role": role, "parts": [{"text": m["content"]}]})

    response = client.models.generate_content_stream(
        model=config.GEMINI_MODEL,
        contents=gemini_msgs,
    )
    answer = ""
    for chunk in response:
        if chunk.text:
            answer += chunk.text
            partial_cb(chunk.text)

    _messages.append({"role": "assistant", "content": answer})
    end_cb()


# ── Anthropic backend ────────────────────────────────────────────────────────

def _chat_anthropic(
    user_text: str,
    partial_cb: Callable[[str], None],
    end_cb: Callable[[], None],
    thinking_cb: Optional[Callable[[str], None]] = None,
) -> None:
    import anthropic  # type: ignore

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    _messages.append({"role": "user", "content": user_text})

    # Filter out the system message for the API call
    system_msg = config.SYSTEM_PROMPT
    api_messages = [m for m in _messages if m["role"] != "system"]

    with client.messages.stream(
        model=config.ANTHROPIC_LLM_MODEL,
        max_tokens=4096,
        system=system_msg,
        messages=api_messages,
    ) as stream:
        answer = ""
        for text in stream.text_stream:
            answer += text
            partial_cb(text)

    _messages.append({"role": "assistant", "content": answer})
    end_cb()


# ── Public API ───────────────────────────────────────────────────────────────

_BACKENDS = {
    "openai": _chat_openai,
    "ollama": _chat_ollama,
    "gemini": _chat_gemini,
    "anthropic": _chat_anthropic,
}


def chat_stream(
    user_text: str,
    partial_cb: Callable[[str], None],
    end_cb: Callable[[], None],
    thinking_cb: Optional[Callable[[str], None]] = None,
) -> None:
    """Send *user_text* to the configured LLM and stream the response.

    *partial_cb* is called with each text chunk as it arrives.
    *end_cb* is called once when the response is complete.
    """
    _maybe_reset()

    backend = _BACKENDS.get(config.LLM_SERVER)
    if backend is None:
        logger.error("Unsupported LLM_SERVER=%r", config.LLM_SERVER)
        end_cb()
        return

    try:
        backend(user_text, partial_cb, end_cb, thinking_cb)
    except Exception as exc:
        logger.error("LLM error: %s", exc)
        end_cb()
