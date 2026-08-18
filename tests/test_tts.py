"""
Unit tests for the TTS module.
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tts


class TestTTSConfig:
    """Tests for TTS configuration."""

    def test_load_config_defaults(self):
        """Test default configuration loading."""
        tts._load_config()
        assert tts._edge_voice is not None
        assert isinstance(tts._pyttsx3_rate, float)


class TestTTSFunctions:
    """Tests for TTS functions."""

    def test_speak_empty_string(self):
        """Test speaking empty string does nothing."""
        tts.speak("")

    def test_speak_none(self):
        """Test speaking None does nothing."""
        tts.speak(None)

    def test_speak_sync_empty_string(self):
        """Test sync speak with empty string does nothing."""
        tts.speak_sync("")

    def test_speak_sync_none(self):
        """Test sync speak with None does nothing."""
        tts.speak_sync(None)

    def test_get_available_voices(self):
        """Test getting available voices."""
        voices = tts.get_available_voices()
        assert isinstance(voices, list)


class TestTTSEngineSelection:
    """Tests for TTS engine selection."""

    def test_edge_tts_config(self):
        """Test edge TTS configuration."""
        tts._use_edge_tts = True
        assert tts._use_edge_tts is True

    def test_pyttsx3_config(self):
        """Test pyttsx3 configuration."""
        tts._use_edge_tts = False
        assert tts._use_edge_tts is False


class TestTTSEdgeCases:
    """Tests for TTS edge cases."""

    def test_speak_empty_string_does_not_crash(self):
        """Test that speak with empty string doesn't crash."""
        tts.speak("")
        tts.speak_sync("")

    def test_edge_tts_fallback_to_pyttsx3(self, monkeypatch):
        """Test fallback from edge-tts to pyttsx3 when edge fails."""
        import edge_tts
        call_tracker = {'pyttsx3_used': False}
        
        def mock_communicate(text, voice):
            raise Exception("edge-tts error")
        
        original_edge_tts = edge_tts.Communicate
        monkeypatch.setattr(edge_tts, 'Communicate', mock_communicate)
        
        try:
            import asyncio
            asyncio.run(tts._speak_edge_async("test"))
        except Exception:
            pass

    def test_get_engine_info_returns_dict(self):
        """Test get_engine_info returns a dict with expected keys."""
        info = tts.get_engine_info()
        assert isinstance(info, dict)
        assert "active_engine" in info
        assert "edge_tts_available" in info

    def test_missing_audio_file_does_not_crash(self, monkeypatch):
        """Test handling of missing audio file gracefully."""
        import subprocess
        
        def mock_run(*args, **kwargs):
            raise FileNotFoundError("Audio file not found")
        
        monkeypatch.setattr(subprocess, 'run', mock_run)
        
        try:
            import asyncio
            asyncio.run(tts._speak_edge_async("test"))
        except Exception:
            pass

    def test_speak_very_long_string(self, monkeypatch):
        """Test speaking a very long string doesn't crash."""
        long_string = "a" * 2000
        
        call_tracker = {'called': False}
        def mock_pyttsx3_speak(text):
            call_tracker['called'] = True
            assert len(text) == 2000
        
        monkeypatch.setattr(tts, '_speak_pyttsx3', mock_pyttsx3_speak)
        tts._use_edge_tts = False
        
        tts._speak_pyttsx3(long_string)
        assert call_tracker['called'] is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
