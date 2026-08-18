"""
Tray icon module for PC Voice Assistant.
Provides system tray functionality using pystray.
"""

import logging
import os
import subprocess
import threading
from typing import Callable, Optional

logger = logging.getLogger("tray")

_pystray = None
_pil_image = None
_tray_icon = None
_tray_thread = None
_status_callback: Optional[Callable[[], str]] = None
_on_quit_callback: Optional[Callable[[], None]] = None
_current_status = "Listening"


def _try_import_pystray():
    """Try to import pystray, return None if not available."""
    global _pystray
    if _pystray is None:
        try:
            import pystray
            _pystray = pystray
        except ImportError:
            _pystray = False
    return _pystray if _pystray else None


def _try_import_pil():
    """Try to import PIL, return None if not available."""
    global _pil_image
    if _pil_image is None:
        try:
            from PIL import Image, ImageDraw
            _pil_image = (Image, ImageDraw)
        except ImportError:
            _pil_image = False
    return _pil_image if _pil_image else None


def _create_icon_image():
    """Create a simple icon programmatically using Pillow."""
    result = _try_import_pil()
    if not result:
        return None
    
    Image, ImageDraw = result
    
    try:
        size = 64
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        
        draw.ellipse([8, 8, size - 8, size - 8], fill=(99, 102, 241))
        
        return img
    except Exception:
        try:
            return Image.new("RGBA", (64, 64), (99, 102, 241, 255))
        except Exception:
            return None


def _on_pause(icon, item):
    """Handle pause menu item click."""
    from main import _paused
    _paused.set()
    _refresh_menu(icon)


def _on_resume(icon, item):
    """Handle resume menu item click."""
    from main import _paused
    _paused.clear()
    _refresh_menu(icon)


def _on_open_log(icon, item):
    """Handle open log file menu item click."""
    try:
        subprocess.Popen(["notepad", "logs/assistant.log"])
    except Exception as e:
        logger.error(f"Failed to open log file: {e}")


def _on_settings(icon, item):
    """Handle settings menu item click."""
    try:
        subprocess.Popen(["notepad", "config.json"])
    except Exception as e:
        logger.error(f"Failed to open settings: {e}")


def _on_quit(icon, item):
    """Handle quit menu item click."""
    if _on_quit_callback:
        _on_quit_callback()
    icon.stop()


def _is_paused():
    """Check if assistant is paused."""
    try:
        from main import _paused
        return _paused.is_set()
    except Exception:
        return False


def _get_status_text():
    """Get the current status text."""
    return f"Status: {_current_status}"


def _get_pause_text():
    """Get the pause/resume menu item text."""
    return "Resume" if _is_paused() else "Pause"


def _get_pause_action():
    """Get the pause/resume action."""
    return _on_resume if _is_paused() else _on_pause


def _build_menu(icon):
    """Build the tray menu."""
    pystray = _try_import_pystray()
    if not pystray:
        return pystray.Menu()
    
    return pystray.Menu(
        pystray.MenuItem("Voice Assistant", lambda i, t: None, enabled=False),
        pystray.MenuSeparator(),
        pystray.MenuItem(_get_status_text, lambda i, t: None, enabled=False),
        pystray.MenuItem(_get_pause_text, _get_pause_action()),
        pystray.MenuSeparator(),
        pystray.MenuItem("Open Log File", _on_open_log),
        pystray.MenuItem("Settings", _on_settings),
        pystray.MenuSeparator(),
        pystray.MenuItem("Quit", _on_quit),
    )


def _refresh_menu(icon):
    """Refresh the tray menu."""
    try:
        icon.menu = _build_menu(icon)
    except Exception as e:
        logger.error(f"Failed to refresh menu: {e}")


def _run_tray():
    """Run the tray icon (blocking)."""
    global _tray_icon
    
    pystray = _try_import_pystray()
    if not pystray:
        return
    
    image = _create_icon_image()
    if not image:
        logger.error("Failed to create tray icon image")
        return
    
    try:
        _tray_icon = pystray.Icon(
            "voice_assistant",
            "Voice Assistant",
            _build_menu(None),
            image
        )
        _tray_icon.run()
    except Exception as e:
        logger.error(f"Tray icon error: {e}")


def start_tray(on_quit_callback: Callable[[], None], get_status_callback: Callable[[], str]) -> None:
    """
    Start the tray icon in a daemon thread.
    
    Args:
        on_quit_callback: Function to call when Quit is clicked
        get_status_callback: Function that returns current status string
    """
    global _on_quit_callback, _status_callback, _tray_thread
    
    pystray = _try_import_pystray()
    if not pystray:
        logger.warning("pystray not installed, tray icon disabled. Run: pip install pystray")
        return
    
    _on_quit_callback = on_quit_callback
    _status_callback = get_status_callback
    
    if _tray_thread is not None and _tray_thread.is_alive():
        return
    
    _tray_thread = threading.Thread(target=_run_tray, daemon=True)
    _tray_thread.start()
    logger.info("Tray icon started")


def stop_tray() -> None:
    """Stop the tray icon."""
    global _tray_icon, _tray_thread
    
    if _tray_icon:
        try:
            _tray_icon.stop()
        except Exception as e:
            logger.error(f"Error stopping tray: {e}")
        _tray_icon = None
    
    _tray_thread = None
    logger.info("Tray icon stopped")


def set_tray_status(status: str) -> None:
    """
    Update the dynamic status menu item text.
    
    Args:
        status: New status string ("Listening", "Processing", "Speaking", "Paused")
    """
    global _current_status, _tray_icon
    _current_status = status
    
    if _tray_icon and hasattr(_tray_icon, 'menu'):
        _refresh_menu(_tray_icon)
