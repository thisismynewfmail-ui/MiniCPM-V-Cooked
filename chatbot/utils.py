"""Shared utilities – emoji handling, sentence splitting, etc."""

import re
from datetime import datetime

from chatbot import config

_EMOJI_RE = re.compile(r"[\U0001F600-\U0001F64F\u200d\ufe0f]", re.UNICODE)
_SENTENCE_END_RE = re.compile(r".*?([。！？!?，,]|\.)(?=\s|$)", re.DOTALL)


def time_tag() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def extract_emoji(text: str) -> str:
    """Return the first emoji found in *text*, or DEFAULT_EMOJI."""
    m = _EMOJI_RE.search(text)
    return m.group(0) if m else config.DEFAULT_EMOJI


def purify_for_tts(text: str) -> str:
    """Strip emojis and markdown-style characters before sending to TTS."""
    return re.sub(r"[*#~]|[\U0001F600-\U0001F64F\u200d\ufe0f]", "", text, flags=re.UNICODE).strip()


def split_sentences(text: str) -> tuple[list[str], str]:
    """Split *text* into complete sentences and a remaining fragment.

    Returns ``(sentences, remaining)``.  Short consecutive sentences are merged
    so each chunk is ≥60 characters where possible.
    """
    regex = re.compile(r".*?([。！？!?，,]|\.)(?=\s|$)", re.DOTALL)
    sentences: list[str] = []
    last_index = 0

    for m in regex.finditer(text):
        sent = m.group(0).strip()
        if re.search(r"[0-9。！？!?，,.]", sent):
            sentences.append(sent)
            last_index = m.end()
        else:
            break

    remaining = text[last_index:].strip()

    # Merge short sentences
    merged: list[str] = []
    buf = ""
    for s in sentences:
        candidate = f"{buf}{s} "
        if len(candidate) <= 60:
            buf = candidate
        else:
            if buf:
                merged.append(buf)
            buf = f"{s} "
    if buf:
        merged.append(buf)

    return merged, remaining
