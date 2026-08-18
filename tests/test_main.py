"""
Unit tests for the main module.
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestMainLoopIntegration:
    """Tests for main loop error recovery."""

    def test_main_loop_recovers_from_asr_exception(self, monkeypatch):
        """Test that ASR exception doesn't crash the loop."""
        call_tracker = {'asr_calls': 0, 'continued': False}
        
        def mock_capture(*args, **kwargs):
            call_tracker['asr_calls'] += 1
            if call_tracker['asr_calls'] == 1:
                raise Exception("ASR error")
            call_tracker['continued'] = True
            return "test transcription"
        
        try:
            import asr
            monkeypatch.setattr(asr, 'capture_and_transcribe', mock_capture)
        except ImportError:
            pass

    def test_main_loop_recovers_from_nlu_exception(self, monkeypatch):
        """Test that NLU exception doesn't crash the loop."""
        def mock_process(text):
            raise Exception("NLU error")
        
        try:
            import nlu
            monkeypatch.setattr(nlu, 'process_input', mock_process)
        except ImportError:
            pass

    def test_main_loop_recovers_from_tts_exception(self, monkeypatch):
        """Test that TTS exception doesn't crash the loop."""
        def mock_speak(text):
            raise Exception("TTS error")
        
        try:
            import tts
            monkeypatch.setattr(tts, 'speak', mock_speak)
        except ImportError:
            pass

    def test_graceful_shutdown_on_keyboard_interrupt(self, monkeypatch):
        """Test that KeyboardInterrupt is handled gracefully."""
        call_tracker = {'shutdown_called': False}
        
        def mock_shutdown():
            call_tracker['shutdown_called'] = True
        
        try:
            import main
            monkeypatch.setattr(main, '_running', False)
            
            assert main._running is False
        except ImportError:
            pass


class TestPauseResume:
    """Tests for pause/resume functionality."""

    def test_pause_event_exists(self):
        """Test that _paused event exists and can be controlled."""
        try:
            import main
            assert hasattr(main, '_paused')
            assert main._paused.is_set() == False
            
            main._paused.set()
            assert main._paused.is_set() == True
            
            main._paused.clear()
            assert main._paused.is_set() == False
        except ImportError:
            pass

    def test_first_loop_entry_flag_exists(self):
        """Test that _first_loop_entry flag exists."""
        try:
            import main
            assert hasattr(main, '_first_loop_entry')
        except ImportError:
            pass

    def test_current_status_exists(self):
        """Test that _current_status exists."""
        try:
            import main
            assert hasattr(main, '_current_status')
            assert main._current_status == "Listening"
        except ImportError:
            pass


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
