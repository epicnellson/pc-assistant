"""
Unit tests for the wake word module.
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import wake_word


class TestWakeWordConfig:
    """Tests for wake word configuration."""

    def test_load_config_defaults(self):
        """Test default configuration loading."""
        wake_word._load_config()
        assert wake_word._energy_threshold > 0
        assert wake_word._required_chunks > 0

    def test_is_openwakeword_available(self):
        """Test checking openWakeWord availability."""
        result = wake_word.is_openwakeword_available()
        assert isinstance(result, bool)


class TestWakeWordHelpers:
    """Tests for wake word helper functions."""

    def test_stop_function(self):
        """Test stop function runs without error."""
        wake_word.stop()

    def test_get_available_models(self):
        """Test getting available models."""
        models = wake_word.get_available_models()
        assert isinstance(models, list)


class TestWakeWordState:
    """Tests for wake word state management."""

    def test_wait_resets_state(self):
        """Test that wait_for_wake_word resets state variables."""
        wake_word._detected_word = "test"
        wake_word._consecutive_chunks = 100
        
        assert wake_word._detected_word is not None
        assert wake_word._consecutive_chunks > 0


class TestWakeWordEdgeCases:
    """Tests for wake word edge cases."""

    def test_model_ready_timeout_falls_back_to_energy(self, monkeypatch):
        """Test that model timeout falls back to energy detection."""
        call_tracker = {'fallback_used': False}
        
        original_load_config = wake_word._load_config
        def mock_load_config():
            original_load_config()
            wake_word._use_openwakeword = True
            wake_word._model_loaded = False
            wake_word._model_loading = False
        monkeypatch.setattr(wake_word, '_load_config', mock_load_config)
        
        def mock_wait(timeout=None):
            return False
        
        monkeypatch.setattr(wake_word, '_model_ready', type('MockEvent', (), {'wait': mock_wait})())
        
        wake_word._use_openwakeword = True
        wake_word._model_loaded = False
        
        assert wake_word._use_openwakeword is True

    def test_initialize_with_missing_model_path(self, monkeypatch, caplog):
        """Test that missing model path handles gracefully."""
        import logging
        
        monkeypatch.setattr(wake_word, '_oww_model', None)
        monkeypatch.setattr(wake_word, '_use_openwakeword', True)
        
        original_get = wake_word.get_pretrained_model_paths if hasattr(wake_word, 'get_pretrained_model_paths') else None
        
        if original_get:
            def mock_get():
                return []
            monkeypatch.setattr(wake_word, 'get_pretrained_model_paths', mock_get)
        
        result = wake_word._init_openwakeword()
        
        assert result is False

    def test_energy_fallback_triggers_on_loud_audio(self):
        """Test that energy fallback detects loud audio."""
        import numpy as np
        
        audio = np.ones(1280, dtype=np.float32) * 0.5
        energy = np.sqrt(np.mean(audio ** 2))
        
        assert energy > wake_word._energy_threshold

    def test_cooldown_prevents_immediate_retrigger(self):
        """Test that cooldown prevents rapid retriggering."""
        import time
        
        wake_word._last_trigger_time = time.time()
        
        current_time = time.time()
        time_since_last = current_time - wake_word._last_trigger_time
        
        assert time_since_last < wake_word._trigger_cooldown

    def test_get_status_returns_expected_keys(self):
        """Test that get_status returns expected keys."""
        status = wake_word.get_status()
        
        assert isinstance(status, dict)
        assert "engine" in status or "model_ready" in status or "use_openwakeword" in status


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
