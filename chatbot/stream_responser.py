"""Stream Responser – queues TTS synthesis and sequential audio playback.

Mirrors the TypeScript ``StreamResponser`` class: as the LLM streams text
chunks we split them into sentences, eagerly start TTS for each sentence,
and play the resulting audio clips back-to-back.
"""

import logging
import threading
from typing import Callable, Optional

from chatbot import audio as audio_mod
from chatbot import tts as tts_mod
from chatbot.utils import purify_for_tts, split_sentences

logger = logging.getLogger(__name__)


class StreamResponser:
    def __init__(
        self,
        on_sentences: Optional[Callable[[list[str]], None]] = None,
        on_text: Optional[Callable[[str], None]] = None,
    ):
        self._on_sentences = on_sentences
        self._on_text = on_text

        self._partial = ""
        self._display_sentences: list[str] = []
        self._queue: list[dict] = []   # {"sentence": str, "audio_future": Future}
        self._is_playing = False
        self._play_done = threading.Event()
        self._play_done.set()           # initially "done" (nothing to play)
        self._lock = threading.Lock()
        self._stopped = False

    # ── Called by LLM streaming callback ─────────────────────────────────────

    def partial(self, text: str) -> None:
        """Feed a new chunk of streamed text."""
        if self._stopped:
            return
        self._partial += text.replace("\n", " ")
        sentences, remaining = split_sentences(self._partial)

        if sentences:
            self._display_sentences.extend(sentences)
            if self._on_sentences:
                self._on_sentences(list(self._display_sentences))

            for sent in sentences:
                purified = purify_for_tts(sent)
                if not purified:
                    continue
                # Start TTS in background immediately
                future: dict = {"done": threading.Event(), "result": None}

                def _do_tts(t=purified, f=future):
                    f["result"] = tts_mod.synthesize(t)
                    f["done"].set()

                threading.Thread(target=_do_tts, daemon=True).start()

                with self._lock:
                    self._queue.append({"sentence": sent, "future": future})
                    if not self._is_playing:
                        self._is_playing = True
                        self._play_done.clear()
                        threading.Thread(
                            target=self._play_loop, daemon=True
                        ).start()

        self._partial = remaining

    def end_partial(self) -> None:
        """Signal that the LLM has finished streaming."""
        if self._stopped:
            return
        if self._partial.strip():
            self._display_sentences.append(self._partial)
            if self._on_sentences:
                self._on_sentences(list(self._display_sentences))

            purified = purify_for_tts(self._partial)
            if purified:
                future: dict = {"done": threading.Event(), "result": None}

                def _do_tts(t=purified, f=future):
                    f["result"] = tts_mod.synthesize(t)
                    f["done"].set()

                threading.Thread(target=_do_tts, daemon=True).start()

                with self._lock:
                    self._queue.append(
                        {"sentence": self._partial, "future": future}
                    )
                    if not self._is_playing:
                        self._is_playing = True
                        self._play_done.clear()
                        threading.Thread(
                            target=self._play_loop, daemon=True
                        ).start()

            self._partial = ""

        if self._on_text:
            self._on_text(" ".join(self._display_sentences))

    # ── Playback loop (runs in its own thread) ───────────────────────────────

    def _play_loop(self) -> None:
        idx = 0
        while True:
            with self._lock:
                if self._stopped or idx >= len(self._queue):
                    # Check if more items might still arrive
                    if self._partial and not self._stopped:
                        pass  # wait
                    else:
                        self._is_playing = False
                        self._play_done.set()
                        return

            if idx >= len(self._queue):
                # Spin-wait briefly for more items
                import time
                time.sleep(0.2)
                continue

            item = self._queue[idx]
            item["future"]["done"].wait(timeout=30)
            result = item["future"]["result"]

            if self._stopped:
                self._is_playing = False
                self._play_done.set()
                return

            if result:
                data, duration_ms, fmt = result
                if data:
                    logger.info(
                        "Playing audio %d/%d",
                        idx + 1,
                        len(self._queue),
                    )
                    audio_mod.play_audio_bytes(data, fmt)

            idx += 1

    # ── Control ──────────────────────────────────────────────────────────────

    def wait_done(self, timeout: float | None = None) -> None:
        """Block until all queued audio has finished playing."""
        self._play_done.wait(timeout=timeout)

    def stop(self) -> None:
        """Immediately stop playback and discard the queue."""
        self._stopped = True
        with self._lock:
            self._queue.clear()
            self._partial = ""
            self._display_sentences.clear()
        audio_mod.stop_playing()
        self._is_playing = False
        self._play_done.set()

    def reset(self) -> None:
        """Prepare for a new answer cycle."""
        self._stopped = False
        self._partial = ""
        self._display_sentences.clear()
        self._queue.clear()
        self._is_playing = False
        self._play_done = threading.Event()
        self._play_done.set()
