"""Windows notification sounds for Project Hedwig (``winsound``).

All tone sequences, frequencies and durations are preserved exactly from the
original implementation.  Every ``winsound`` call is defensive: if a beep fails
the code falls back to ``MessageBeep`` and ultimately swallows errors, so audio
never interferes with uploading -- identical to the original behaviour.

On non-Windows platforms ``winsound`` is absent; importing this module still
succeeds and the helpers degrade to silent no-ops rather than crashing.
"""

from __future__ import annotations

import threading
import time
from typing import Iterable, Tuple

from constants import (
    ERROR_BEEP_SECONDS,
    UPLOAD_ERROR_TONE_SECONDS,
)

try:
    import winsound
except ImportError:  # pragma: no cover - non-Windows fallback
    winsound = None  # type: ignore[assignment]

# A tone is a (frequency_hz, duration_ms) pair; frequency <= 0 means a silent gap.
Tone = Tuple[int, int]


def _play_tone_sequence(sequence: Iterable[Tone]) -> None:
    """Play ``sequence`` on a daemon thread so the UI never blocks on audio."""

    def _play() -> None:
        for frequency_hz, duration_ms in sequence:
            try:
                if winsound is None:
                    time.sleep(duration_ms / 1000.0)
                elif frequency_hz <= 0:
                    # Non-positive frequency encodes a deliberate pause.
                    time.sleep(duration_ms / 1000.0)
                else:
                    winsound.Beep(int(frequency_hz), int(duration_ms))
            except Exception:
                try:
                    if winsound is not None:
                        winsound.MessageBeep()
                except Exception:
                    pass
            # Small gap between tones for a cleaner cadence.
            time.sleep(0.05)

    threading.Thread(target=_play, daemon=True).start()


def play_success_sound() -> None:
    """Gentle two-tone chime signalling a successful upload."""
    sequence = [(784, 120), (988, 140), (0, 80), (988, 100)]
    _play_tone_sequence(sequence)


def play_error_sound() -> None:
    """Attention-grabbing repeated low beeps played on upload failure."""

    def _play_long() -> None:
        end = time.time() + UPLOAD_ERROR_TONE_SECONDS
        while time.time() < end:
            try:
                if winsound is not None:
                    winsound.Beep(100, 100)
                else:
                    time.sleep(0.1)
            except Exception:
                try:
                    if winsound is not None:
                        winsound.MessageBeep(winsound.MB_ICONHAND)
                except Exception:
                    pass
            time.sleep(0.1)

    threading.Thread(target=_play_long, daemon=True).start()


def play_newfile_sound() -> None:
    """Short high chime announcing a newly detected file."""
    sequence = [(1320, 80), (0, 30), (1760, 80)]
    _play_tone_sequence(sequence)


def beep_for_error() -> None:
    """Beep for ``ERROR_BEEP_SECONDS`` to demand attention after a failure."""

    def _beep() -> None:
        end = time.time() + ERROR_BEEP_SECONDS
        while time.time() < end:
            try:
                if winsound is not None:
                    winsound.Beep(750, 400)
                else:
                    time.sleep(0.4)
            except Exception:
                try:
                    if winsound is not None:
                        winsound.MessageBeep()
                except Exception:
                    pass
            time.sleep(0.1)

    threading.Thread(target=_beep, daemon=True).start()
