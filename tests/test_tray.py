"""
Unit tests for the tray module.
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestTrayModule:
    """Tests for tray module functions."""

    def test_tray_noop_when_pystray_missing(self):
        """Test that tray functions work when pystray is not installed."""
        import tray
        
        original_pystray = tray._pystray
        tray._pystray = None
        
        try:
            import builtins
            original_import = builtins.__import__
            
            def mock_import(name, *args, **kwargs):
                if name == "pystray":
                    raise ImportError("No module named 'pystray'")
                return original_import(name, *args, **kwargs)
            
            builtins.__import__ = mock_import
            
            try:
                tray._pystray = None
                
                tray.start_tray(lambda: None, lambda: "Listening")
                tray.stop_tray()
                tray.set_tray_status("Paused")
            finally:
                builtins.__import__ = original_import
        finally:
            tray._pystray = original_pystray

    def test_tray_disabled_in_config(self):
        """Test that tray is not started when disabled in config."""
        import logging_config
        config = logging_config.load_config()
        
        ui_config = config.get("ui", {})
        assert ui_config.get("enable_tray", False) == False

    def test_set_tray_status_updates_state(self):
        """Test that set_tray_status updates internal state."""
        import tray
        
        original_status = tray._current_status
        
        try:
            tray._current_status = "Initial"
            tray.set_tray_status("Paused")
            assert tray._current_status == "Paused"
            
            tray.set_tray_status("Listening")
            assert tray._current_status == "Listening"
        finally:
            tray._current_status = original_status


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
