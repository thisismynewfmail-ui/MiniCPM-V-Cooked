"""Audio recording and playback via sox / mpg123.

All recording produces 16 kHz mono WAV files (maximum ASR compatibility).
Playback supports both WAV (via sox/aplay) and MP3 (via mpg123).
"""

import logging
import os
import signal
import subprocess
import threading
import time

from chatbot import config

logger = logging.getLogger(__name__)

_recording_procs: list[subprocess.Popen] = []
_player_proc: subprocess.Popen | None = None
_is_playing = False
_play_lock = threading.Lock()


def _kill_recording_procs() -> None:
    global _recording_procs
    for proc in _recording_procs:
        try:
            proc.send_signal(signal.SIGINT)
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    _recording_procs.clear()


# ── Recording ────────────────────────────────────────────────────────────────

def record_manual(output_path: str) -> tuple:
    """Start recording; returns ``(result_event, stop_func)``.

    *result_event* is a ``threading.Event`` that is set when recording finishes.
    Call *stop_func()* to end the recording (e.g. on button release).
    """
    _kill_recording_procs()
    done = threading.Event()

    args = [
        "sox", "-t", "alsa", "default",
        "-t", "wav", "-c", "1", "-r", "16000",
        output_path,
    ]
    logger.info("Recording (manual) → %s", output_path)
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    _recording_procs.append(proc)

    def _wait():
        proc.wait()
        done.set()

    threading.Thread(target=_wait, daemon=True).start()

    def stop():
        _kill_recording_procs()

    return done, stop


def record_auto(output_path: str, max_duration: int = 10,
                voice_level: int = 30) -> threading.Event:
    """Record with silence detection.  Returns an ``Event`` set on completion."""
    _kill_recording_procs()
    done = threading.Event()

    args = [
        "sox", "-t", "alsa", "default",
        "-t", "wav", "-c", "1", "-r", "16000",
        output_path,
        "silence", "1", "0.1", f"{voice_level}%",
        "1", "0.7", f"{voice_level}%",
    ]
    logger.info("Recording (auto, max %ds) → %s", max_duration, output_path)
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    _recording_procs.append(proc)

    def _wait():
        try:
            proc.wait(timeout=max_duration)
        except subprocess.TimeoutExpired:
            _kill_recording_procs()
        done.set()

    threading.Thread(target=_wait, daemon=True).start()
    return done


def stop_recording() -> None:
    _kill_recording_procs()


# ── Playback ─────────────────────────────────────────────────────────────────

def play_chime() -> None:
    """Short ascending chime to acknowledge wake-up."""
    try:
        proc = subprocess.Popen(
            [
                "sox", "-n", "-t", "alsa", config.ALSA_OUTPUT_DEVICE,
                "synth", "0.10", "sine", "720", "vol", "0.4", ":",
                "synth", "0.12", "sine", "980", "vol", "0.35", ":",
                "synth", "0.14", "sine", "1320", "vol", "0.3",
                "fade", "q", "0.02", "0.30", "0.08", "gain", "-30",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        proc.wait(timeout=2)
    except Exception as exc:
        logger.debug("Chime playback failed: %s", exc)


def play_audio_bytes(data: bytes, fmt: str = "mp3") -> None:
    """Play raw audio bytes (blocking)."""
    global _player_proc, _is_playing
    stop_playing()
    with _play_lock:
        _is_playing = True
    try:
        if fmt == "wav":
            cmd = ["sox", "-t", "wav", "-", "-t", "alsa", config.ALSA_OUTPUT_DEVICE]
        else:
            cmd = ["mpg123", "-q", "-", "-o", "alsa", "-a", config.ALSA_OUTPUT_DEVICE]
        proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        _player_proc = proc
        proc.communicate(input=data, timeout=120)
    except subprocess.TimeoutExpired:
        logger.warning("Audio playback timed out")
    except Exception as exc:
        logger.error("Playback error: %s", exc)
    finally:
        with _play_lock:
            _is_playing = False
            _player_proc = None


def play_file(path: str) -> None:
    """Play an audio file (blocking)."""
    global _player_proc, _is_playing
    stop_playing()
    with _play_lock:
        _is_playing = True
    try:
        proc = subprocess.Popen(
            ["sox", path, "-t", "alsa", config.ALSA_OUTPUT_DEVICE],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        _player_proc = proc
        proc.wait(timeout=120)
    except Exception as exc:
        logger.error("File playback error: %s", exc)
    finally:
        with _play_lock:
            _is_playing = False
            _player_proc = None


def stop_playing() -> None:
    global _player_proc, _is_playing
    with _play_lock:
        if _player_proc and _player_proc.poll() is None:
            try:
                _player_proc.kill()
            except Exception:
                pass
            _player_proc = None
        _is_playing = False


def is_playing() -> bool:
    return _is_playing
