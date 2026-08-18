"""
Audio feedback module for voice assistant.
Provides beep/chime sounds for different states.
"""

import numpy as np
import sounddevice as sd
from typing import Optional

from logging_config import get_logger


logger = get_logger("audio_feedback")


SAMPLE_RATE = 44100


def _generate_tone(frequency: float, duration: float, volume: float = 0.3) -> np.ndarray:
    """Generate a sine wave tone."""
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), dtype=np.float32)
    tone = np.sin(2 * np.pi * frequency * t)
    fade_len = int(0.01 * SAMPLE_RATE)
    fade = np.linspace(0, 1, fade_len)
    tone[:fade_len] *= fade
    tone[-fade_len:] *= np.flip(fade)
    return (tone * volume).astype(np.float32)


def _generate_chirp(frequency: float, duration: float, volume: float = 0.2) -> np.ndarray:
    """Generate a frequency sweep (chirp) sound."""
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), dtype=np.float32)
    chirp = np.sin(2 * np.pi * frequency * t + 2 * np.pi * (frequency / duration) * t ** 2 / 2)
    fade_len = int(0.01 * SAMPLE_RATE)
    fade = np.linspace(0, 1, fade_len)
    chirp[:fade_len] *= fade
    chirp[-fade_len:] *= np.flip(fade)
    return (chirp * volume).astype(np.float32)


def _play_sound(audio: np.ndarray) -> None:
    """Play audio data through default output device."""
    try:
        with sd.OutputStream(channels=1, samplerate=SAMPLE_RATE, dtype="float32"):
            sd.play(audio, SAMPLE_RATE)
            sd.wait()
    except Exception as e:
        logger.debug(f"Audio feedback error: {e}")


def wake_word_beep() -> None:
    """Play a pleasant chime when wake word is detected."""
    audio = np.concatenate([
        _generate_tone(880, 0.08, 0.25),
        _generate_tone(1108, 0.12, 0.25),
    ])
    _play_sound(audio)


def listening_beep() -> None:
    """Play a soft beep when recording starts."""
    audio = _generate_tone(523, 0.1, 0.15)
    _play_sound(audio)


def success_beep() -> None:
    """Play a success sound when command is recognized."""
    audio = np.concatenate([
        _generate_tone(659, 0.08, 0.2),
        _generate_tone(784, 0.08, 0.2),
        _generate_tone(1047, 0.15, 0.2),
    ])
    _play_sound(audio)


def error_beep() -> None:
    """Play an error sound."""
    audio = np.concatenate([
        _generate_tone(200, 0.15, 0.2),
        _generate_tone(150, 0.2, 0.2),
    ])
    _play_sound(audio)


def processing_beep() -> None:
    """Play a subtle processing indicator."""
    audio = _generate_chirp(400, 0.08, 0.1)
    _play_sound(audio)


def confirm_beep() -> None:
    """Play a confirmation beep."""
    audio = np.concatenate([
        _generate_tone(659, 0.06, 0.15),
        _generate_tone(523, 0.1, 0.15),
    ])
    _play_sound(audio)


def test_audio() -> bool:
    """Test audio output by playing a test tone."""
    try:
        audio = np.concatenate([
            _generate_tone(440, 0.2, 0.3),
            _generate_tone(554, 0.2, 0.3),
            _generate_tone(659, 0.3, 0.3),
        ])
        _play_sound(audio)
        return True
    except Exception as e:
        logger.error(f"Audio test failed: {e}")
        return False
