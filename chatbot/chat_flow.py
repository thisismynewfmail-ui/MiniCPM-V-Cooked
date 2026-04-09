"""Chat flow state machine.

States:
  sleep          – idle, waiting for button press
  listening      – recording audio (manual, button held)
  asr            – recognizing speech
  answer         – LLM streaming + TTS playback
  (sleep)        – cycle restarts

The GPIO button and web UI button both feed into the same callbacks.
"""

import logging
import os
import threading
import time

from chatbot import asr as asr_mod
from chatbot import audio as audio_mod
from chatbot import config
from chatbot import llm as llm_mod
from chatbot.display import DisplayServer
from chatbot.gpio_button import GPIOButton
from chatbot.stream_responser import StreamResponser
from chatbot.utils import extract_emoji, time_tag

logger = logging.getLogger(__name__)

# ── Flow names ───────────────────────────────────────────────────────────────
SLEEP = "sleep"
LISTENING = "listening"
ASR = "asr"
ANSWER = "answer"


class ChatFlow:
    """Manages the voice-chat loop driven by a GPIO button and web display."""

    def __init__(self, display: DisplayServer, button: GPIOButton):
        self.display = display
        self.button = button

        self._state = SLEEP
        self._answer_id = 0
        self._record_path = ""
        self._asr_text = ""
        self._record_done: threading.Event | None = None
        self._record_stop = lambda: None
        self._listen_start_time = 0.0

        # Stream responser handles TTS queue + playback
        self._responser = StreamResponser(
            on_sentences=self._on_sentences,
            on_text=self._on_text_update,
        )

        # Wire button callbacks
        self.button.on_press = self._on_button_press
        self.button.on_release = self._on_button_release

        # Wire web display callbacks
        self.display.on_button_press = self._on_button_press
        self.display.on_button_release = self._on_button_release
        self.display.on_text_input = self._on_text_input

        logger.info("[%s] ChatBot started.", time_tag())

    # ── State machine ────────────────────────────────────────────────────────

    def _transition(self, state: str) -> None:
        logger.info("[%s] %s → %s", time_tag(), self._state, state)
        self._state = state
        handler = {
            SLEEP: self._enter_sleep,
            LISTENING: self._enter_listening,
            ASR: self._enter_asr,
            ANSWER: self._enter_answer,
        }.get(state)
        if handler:
            handler()

    # ── SLEEP ────────────────────────────────────────────────────────────────

    def _enter_sleep(self) -> None:
        self.display.update(
            status="idle",
            emoji="\U0001f634",  # 😴
            RGB="#000055",
            rag_icon_visible=False,
            text="Press and hold the button to speak.",
        )

    # ── LISTENING ────────────────────────────────────────────────────────────

    def _enter_listening(self) -> None:
        self._answer_id += 1
        self._listen_start_time = time.time()
        self._record_path = os.path.join(
            config.RECORDINGS_DIR, f"user-{int(time.time() * 1000)}.wav"
        )

        # If button was already released before we got here, go back
        if not self.button.is_pressed:
            logger.info("[listening] Button already released, back to sleep")
            self._transition(SLEEP)
            return

        self._record_done, self._record_stop = audio_mod.record_manual(
            self._record_path
        )

        self.display.update(
            status="listening",
            emoji=config.DEFAULT_EMOJI,
            RGB="#00ff00",
            text="Listening...",
            rag_icon_visible=False,
        )

        # Wait for recording to finish in a background thread
        def _wait():
            self._record_done.wait(timeout=120)
            if self._state == LISTENING:
                self._transition(ASR)

        threading.Thread(target=_wait, daemon=True).start()

    # ── ASR ──────────────────────────────────────────────────────────────────

    def _enter_asr(self) -> None:
        self.display.update(status="recognizing")

        def _do_asr():
            text = asr_mod.recognize(self._record_path)
            if self._state != ASR:
                return  # user pressed button again
            if text:
                logger.info("ASR result: %s", text)
                self._asr_text = text
                self.display.update(status="recognizing", text=text)
                self._transition(ANSWER)
            else:
                logger.info("ASR returned empty – back to sleep")
                self._transition(SLEEP)

        threading.Thread(target=_do_asr, daemon=True).start()

    # ── ANSWER ───────────────────────────────────────────────────────────────

    def _enter_answer(self) -> None:
        self.display.update(status="answering...", RGB="#00c8a3")

        current_id = self._answer_id
        self._responser.reset()

        def _do_answer():
            def partial_cb(chunk: str) -> None:
                if self._answer_id == current_id:
                    self._responser.partial(chunk)

            def end_cb() -> None:
                if self._answer_id == current_id:
                    self._responser.end_partial()

            def thinking_cb(chunk: str) -> None:
                if self._answer_id == current_id:
                    self.display.update(
                        status="Thinking",
                        emoji="\U0001f914",  # 🤔
                        RGB="#ff6800",
                    )

            llm_mod.chat_stream(
                self._asr_text, partial_cb, end_cb, thinking_cb
            )

            # Wait for all TTS playback to complete
            self._responser.wait_done(timeout=300)

            if self._state == ANSWER:
                self._transition(SLEEP)

        threading.Thread(target=_do_answer, daemon=True).start()

    # ── Callbacks from StreamResponser ───────────────────────────────────────

    def _on_sentences(self, sentences: list[str]) -> None:
        if self._state != ANSWER:
            return
        full = " ".join(sentences)
        emoji = extract_emoji(full)
        self.display.update(
            status="answering",
            emoji=emoji,
            text=full,
            RGB="#0000ff",
            scroll_speed=3,
        )

    def _on_text_update(self, text: str) -> None:
        if self._state != ANSWER:
            return
        self.display.update(status="answering", text=text, scroll_speed=3)

    # ── Button callbacks ─────────────────────────────────────────────────────

    def _on_button_press(self) -> None:
        if self._state == SLEEP:
            self._transition(LISTENING)
        elif self._state == ANSWER:
            # Interrupt answer and start a new recording
            self._responser.stop()
            self._transition(LISTENING)
        elif self._state == ASR:
            # Interrupt ASR and start a new recording
            self._transition(LISTENING)

    def _on_button_release(self) -> None:
        if self._state == LISTENING:
            if time.time() - self._listen_start_time < 0.5:
                # Too short – cancel
                logger.info("[listening] Button released too quickly, cancelling")
                self._record_stop()
                self._transition(SLEEP)
                return
            self._record_stop()
            self.display.update(RGB="#ff6800")

    # ── Text input (web UI) ──────────────────────────────────────────────────

    def _on_text_input(self, text: str) -> None:
        if self._state != SLEEP:
            return
        self._answer_id += 1
        self._asr_text = text
        self.display.update(status="recognizing", text=text)
        self._transition(ANSWER)

    # ── Main loop ────────────────────────────────────────────────────────────

    def run(self) -> None:
        """Enter the initial state and block forever."""
        self._transition(SLEEP)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
