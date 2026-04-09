"""Web-based display server (Flask + Flask-SocketIO).

Serves the HTML display UI and pushes real-time status updates to all
connected browsers via WebSocket.  Also relays the virtual button presses
and text input from the web UI.
"""

import logging
import os
import threading
from typing import Callable, Optional

from flask import Flask, send_from_directory
from flask_socketio import SocketIO

from chatbot import config

logger = logging.getLogger(__name__)


class DisplayServer:
    """Singleton-style display server.

    Call ``update(**kwargs)`` to push partial status changes.  The web UI
    reflects changes instantly via Socket.IO.
    """

    def __init__(self):
        self._status = {
            "status": "starting",
            "emoji": "\U0001f60a",  # 😊
            "text": "",
            "scroll_speed": 3,
            "brightness": 100,
            "RGB": "#00FF30",
            "battery_color": "#000000",
            "battery_level": None,
            "image": "",
            "network_connected": False,
            "rag_icon_visible": False,
            "image_icon_visible": False,
        }

        # Callbacks (set by ChatFlow)
        self.on_button_press: Callable[[], None] = lambda: None
        self.on_button_release: Callable[[], None] = lambda: None
        self.on_text_input: Callable[[str], None] = lambda t: None

        # Flask + SocketIO
        web_dir = os.path.join(config.BASE_DIR, "web")
        template_dir = os.path.join(web_dir, "templates")
        static_dir = os.path.join(web_dir, "static")

        self._app = Flask(
            __name__,
            template_folder=template_dir,
            static_folder=static_dir,
            static_url_path="/static",
        )
        self._app.config["SECRET_KEY"] = "whisplay-chatbot"
        self._sio = SocketIO(self._app, cors_allowed_origins="*", async_mode="threading")

        self._register_routes()
        self._register_socketio()

    # ── Routes ───────────────────────────────────────────────────────────────

    def _register_routes(self):
        @self._app.route("/")
        def index():
            return send_from_directory(
                self._app.template_folder, "index.html"
            )

        @self._app.route("/img/<path:filename>")
        def serve_img(filename):
            img_dir = os.path.join(self._app.static_folder, "img")
            return send_from_directory(img_dir, filename)

    def _register_socketio(self):
        @self._sio.on("connect")
        def on_connect():
            self._sio.emit("state", self._build_payload())

        @self._sio.on("button")
        def on_button(data):
            action = data.get("action", "")
            if action == "press":
                self.on_button_press()
            elif action == "release":
                self.on_button_release()

        @self._sio.on("text_input")
        def on_text_input(data):
            text = (data.get("text", "") or "").strip()
            if text:
                self.on_text_input(text)

        @self._sio.on("ping_msg")
        def on_ping(_data):
            self._sio.emit("pong_msg")

    # ── Status management ────────────────────────────────────────────────────

    def update(self, **kwargs) -> None:
        """Merge *kwargs* into current status and broadcast to all clients."""
        changed = False
        for k, v in kwargs.items():
            if k in self._status and self._status[k] != v:
                self._status[k] = v
                changed = True
            elif k not in self._status:
                self._status[k] = v
                changed = True
        if changed:
            self._broadcast()

    def get_status(self) -> dict:
        return dict(self._status)

    def _build_payload(self) -> dict:
        return {"ready": True, **self._status}

    def _broadcast(self) -> None:
        try:
            self._sio.emit("state", self._build_payload())
        except Exception:
            pass  # no clients connected yet

    # ── Run ──────────────────────────────────────────────────────────────────

    def run(self) -> None:
        """Start the server (blocking).  Call from a daemon thread."""
        logger.info(
            "Web display at http://%s:%d", config.WEB_HOST, config.WEB_PORT
        )
        self._sio.run(
            self._app,
            host=config.WEB_HOST,
            port=config.WEB_PORT,
            allow_unsafe_werkzeug=True,
            log_output=False,
        )
