"""GPIO button handler for Raspberry Pi.

Reads a momentary push-button connected between a BCM GPIO pin and GND.
The internal pull-up is enabled so the pin reads HIGH when idle and LOW when
pressed.  Press / release / double-click callbacks are supported.

When RPi.GPIO is unavailable (e.g. development machine) the module degrades
gracefully – the web display's virtual button still works via
``simulate_press`` / ``simulate_release``.
"""

import logging
import threading
import time

logger = logging.getLogger(__name__)

try:
    import RPi.GPIO as GPIO

    _GPIO_AVAILABLE = True
except ImportError:
    _GPIO_AVAILABLE = False
    logger.warning("RPi.GPIO not available – GPIO button disabled (web button still works)")


class GPIOButton:
    def __init__(self, pin: int):
        self.pin = pin
        self.on_press = lambda: None
        self.on_release = lambda: None
        self.on_double_click = None  # set to a callable to enable double-click

        self._is_pressed = False
        self._press_times: list[float] = []
        self._release_times: list[float] = []
        self._detect_timer: threading.Timer | None = None
        self._lock = threading.Lock()
        self._enabled = _GPIO_AVAILABLE

        if self._enabled:
            GPIO.setwarnings(False)
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(self.pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            GPIO.add_event_detect(
                self.pin, GPIO.BOTH, callback=self._gpio_callback, bouncetime=50
            )
            logger.info("GPIO button ready on BCM pin %d", self.pin)

    # ── GPIO interrupt handler ───────────────────────────────────────────────

    def _gpio_callback(self, _channel: int) -> None:
        # LOW = pressed (pull-up to GND)
        if GPIO.input(self.pin) == GPIO.LOW:
            self._handle_press_event()
        else:
            self._handle_release_event()

    # ── Shared press / release logic (used by GPIO and web simulation) ───────

    def _handle_press_event(self) -> None:
        with self._lock:
            self._is_pressed = True
            self._press_times.append(time.time())
        if self.on_double_click is not None:
            self._start_double_click_detect()
        else:
            self.on_press()

    def _handle_release_event(self) -> None:
        with self._lock:
            self._is_pressed = False
            self._release_times.append(time.time())
        if self._detect_timer is None:
            self.on_release()

    # ── Double-click detection ───────────────────────────────────────────────

    def _start_double_click_detect(self) -> None:
        if self._detect_timer is not None:
            return

        def _check() -> None:
            with self._lock:
                now = time.time()
                self._press_times = [t for t in self._press_times if now - t <= 1.0]
                self._release_times = [t for t in self._release_times if now - t <= 1.0]
                double = (
                    len(self._press_times) >= 2 and len(self._release_times) >= 2
                )
                # Determine if a single press is still active
                single_active = bool(self._press_times) and (
                    not self._release_times
                    or self._release_times[-1] < self._press_times[-1]
                )
                self._press_times.clear()
                self._release_times.clear()
                self._detect_timer = None

            if double and self.on_double_click:
                self.on_double_click()
            elif single_active:
                self.on_press()

        self._detect_timer = threading.Timer(0.8, _check)
        self._detect_timer.daemon = True
        self._detect_timer.start()

    # ── Public helpers ───────────────────────────────────────────────────────

    @property
    def is_pressed(self) -> bool:
        return self._is_pressed

    def simulate_press(self) -> None:
        """Called from the web display virtual button."""
        self._handle_press_event()

    def simulate_release(self) -> None:
        """Called from the web display virtual button."""
        self._handle_release_event()

    def cleanup(self) -> None:
        if self._detect_timer:
            self._detect_timer.cancel()
        if self._enabled:
            try:
                GPIO.cleanup(self.pin)
            except Exception:
                pass
