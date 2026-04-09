#!/usr/bin/env python3
"""
Whisplay AI Chatbot – Python Edition
=====================================

A pocket-sized voice-interactive AI chatbot for Raspberry Pi.

Press a GPIO button (or the web UI button) → speak → the bot listens,
transcribes, sends to an LLM, streams TTS back, and speaks the answer.

Usage:
    python3 start.py

Configuration is read from a ``.env`` file in the project root.
See ``.env.template`` for all available options.

Hardware:
    - Raspberry Pi (Zero 2 W / 3 / 4 / 5)
    - Momentary push-button on a GPIO pin (default BCM 17)
    - USB or I2S microphone
    - Speaker (3.5 mm jack, HDMI, I2S, or USB)

The HTML display is served at http://<pi-ip>:17880 by default.
"""

import logging
import os
import signal
import socket
import sys
import threading
import time

# ── Load .env before anything else ──────────────────────────────────────────
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

from chatbot import config  # noqa: E402
from chatbot.chat_flow import ChatFlow  # noqa: E402
from chatbot.display import DisplayServer  # noqa: E402
from chatbot.gpio_button import GPIOButton  # noqa: E402

# ── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("start")


# ── Network monitor ─────────────────────────────────────────────────────────

def network_monitor(display: DisplayServer) -> None:
    """Periodically check internet connectivity and update the display."""
    while True:
        try:
            socket.create_connection(("cloudflare.com", 443), timeout=5)
            display.update(network_connected=True)
        except OSError:
            display.update(network_connected=False)
        time.sleep(10)


# ── Main ────────────────────────────────────────────────────────────────────

def main() -> None:
    logger.info("=" * 50)
    logger.info("  Whisplay AI Chatbot – Python Edition")
    logger.info("=" * 50)
    logger.info("ASR  : %s", config.ASR_SERVER)
    logger.info("LLM  : %s", config.LLM_SERVER)
    logger.info("TTS  : %s", config.TTS_SERVER)
    logger.info("GPIO : BCM pin %d", config.GPIO_BUTTON_PIN)
    logger.info("Web  : http://%s:%d", config.WEB_HOST, config.WEB_PORT)
    logger.info("=" * 50)

    # 1. Web display server (runs in a daemon thread)
    display = DisplayServer()
    display_thread = threading.Thread(target=display.run, daemon=True)
    display_thread.start()

    # 2. GPIO button
    button = GPIOButton(config.GPIO_BUTTON_PIN)

    # 3. Network monitor (daemon thread)
    net_thread = threading.Thread(
        target=network_monitor, args=(display,), daemon=True
    )
    net_thread.start()

    # 4. Chat flow (state machine)
    flow = ChatFlow(display, button)

    # 5. Graceful shutdown
    def cleanup(signum=None, frame=None):
        logger.info("Shutting down...")
        button.cleanup()
        sys.exit(0)

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    # 6. Run (blocks forever)
    flow.run()


if __name__ == "__main__":
    main()
