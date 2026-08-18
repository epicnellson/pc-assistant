"""
Text-to-speech module.
Supports pyttsx3 (offline) and edge-tts (online, higher quality).
Gracefully degrades when optional dependencies are missing.
"""

import asyncio
import os
import subprocess
import tempfile
import threading
import time
from typing import Optional, List, Dict

from logging_config import get_logger
from config_loader import get_config


logger = get_logger("tts")


_use_edge_tts: bool = False
_edge_tts_available: bool = False
_edge_voice: str = "en-US-JennyNeural"
_pyttsx3_rate: float = 1.0
_config_loaded: bool = False


def _check_edge_tts() -> bool:
    """Check if edge-tts is available."""
    global _edge_tts_available
    try:
        import edge_tts
        _edge_tts_available = True
        return True
    except ImportError:
        _edge_tts_available = False
        return False


def _load_config() -> None:
    """Load TTS settings from config with graceful degradation."""
    global _use_edge_tts, _edge_voice, _pyttsx3_rate
    global _config_loaded
    
    if _config_loaded:
        return
    
    config = get_config().tts
    engine = config.get("engine", "pyttsx3")
    
    _edge_voice = config.get("edge_voice", "en-US-JennyNeural")
    _pyttsx3_rate = config.get("rate", 1.0)
    
    if engine.lower() == "edge-tts":
        if _check_edge_tts():
            _use_edge_tts = True
            logger.info("Using edge-tts for TTS")
        else:
            logger.warning("edge-tts requested but not installed. Falling back to pyttsx3.")
            _use_edge_tts = False
    else:
        _use_edge_tts = False
        logger.info("Using pyttsx3 for TTS")
    
    _config_loaded = True


def _speak_pyttsx3(text: str) -> None:
    """
    Use pyttsx3 for TTS (offline, Windows SAPI).
    
    Args:
        text: Text to speak.
    """
    try:
        import pyttsx3  # type: ignore
        
        engine = pyttsx3.init()
        engine.setProperty("rate", int(150 * _pyttsx3_rate))
        engine.say(text)
        engine.runAndWait()
    
    except ImportError:
        logger.error("pyttsx3 not available")
    except RuntimeError as e:
        if "run loop already started" in str(e):
            try:
                import pyttsx3  # type: ignore
                engine = pyttsx3.init()
                engine.setProperty("rate", int(150 * _pyttsx3_rate))
                engine.say(text)
                engine.runAndWait()
            except Exception:
                pass
        else:
            logger.error(f"pyttsx3 error: {e}")
    except Exception as e:
        logger.error(f"pyttsx3 error: {e}")


async def _speak_edge_async(text: str) -> None:
    """
    Use edge-tts for TTS (online, better quality).
    
    Args:
        text: Text to speak.
    """
    try:
        import edge_tts
        
        communicate = edge_tts.Communicate(text, _edge_voice)
        
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
            temp_path = f.name
        
        try:
            await communicate.save(temp_path)
            
            if not os.path.exists(temp_path):
                logger.error("edge-tts failed to generate audio file")
                return
            
            subprocess.run(
                [
                    "powershell",
                    "-Command",
                    f'Start-Process -FilePath "msedge.exe" -ArgumentList "{temp_path}" -Wait -WindowStyle Hidden',
                ],
                capture_output=True,
                timeout=30,
            )
        
        finally:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
    
    except asyncio.TimeoutError:
        logger.error("edge-tts playback timed out")
    except ImportError:
        logger.error("edge-tts not installed")
    except Exception as e:
        logger.error(f"edge-tts error: {e}")


def speak(text: str, async_speak: bool = True) -> None:
    """
    Convert text to speech and play it.
    
    Args:
        text: Text to speak. If empty or None, returns immediately.
        async_speak: If True, run in background thread (non-blocking).
                    If False, block until complete.
    
    Returns:
        None. Errors are logged but not raised.
    
    Raises:
        No exceptions propagate. All errors are caught and logged.
    
    Note:
        Falls back from edge-tts to pyttsx3 if edge-tts fails or is unavailable.
        If pyttsx3 fails, logs error but does not crash.
    """
    if not text:
        return
    
    _load_config()
    
    def _speak_worker() -> None:
        start_time = time.time()
        try:
            if _use_edge_tts and _edge_tts_available:
                asyncio.run(_speak_edge_async(text))
            else:
                _speak_pyttsx3(text)
        except Exception as e:
            logger.error(f"TTS error: {e}")
        finally:
            duration = time.time() - start_time
            try:
                import performance_metrics
                performance_metrics.track_tts_latency(duration, success=True)
            except ImportError:
                pass
    
    if async_speak:
        thread = threading.Thread(target=_speak_worker, daemon=True)
        thread.start()
    else:
        _speak_worker()


def speak_sync(text: str) -> None:
    """
    Speak text synchronously (blocks until done).
    
    Args:
        text: Text to speak.
    """
    speak(text, async_speak=False)


def get_available_voices() -> List[Dict[str, str]]:
    """
    Get list of available pyttsx3 voices.
    
    Returns:
        List of voice info dicts.
    """
    try:
        import pyttsx3  # type: ignore
        engine = pyttsx3.init()
        voices = engine.getProperty("voices")
        engine.stop()
        if voices:
            return [
                {"id": v.id, "name": v.name, "languages": str(v.languages)}  # type: ignore
                for v in voices  # type: ignore
            ]
        return []
    except Exception as e:  # type: ignore
        logger.error(f"Failed to get voices: {e}")
        return []


def get_engine_info() -> Dict[str, object]:
    """
    Get information about available TTS engines.
    
    Returns:
        Dict containing:
        - active_engine: str, currently active engine name
        - edge_tts_available: bool, whether edge-tts is installed
        - edge_voice: str, configured edge-tts voice
        - rate: float, pyttsx3 speech rate multiplier
    """
    edge_available = _check_edge_tts()
    config = get_config().tts
    configured_engine = config.get("engine", "pyttsx3")
    
    active_engine = "pyttsx3"
    if configured_engine.lower() == "edge-tts" and edge_available:
        active_engine = "edge-tts"
    
    return {
        "active_engine": active_engine,
        "edge_tts_available": edge_available,
        "edge_voice": _edge_voice,
        "rate": _pyttsx3_rate,
    }


def test_tts() -> bool:
    """
    Test TTS system.
    
    Returns:
        True if successful, False otherwise.
    """
    try:
        speak_sync("TTS system is working.")
        return True
    except Exception as e:
        logger.error(f"TTS test failed: {e}")
        return False
