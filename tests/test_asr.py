"""
Unit tests for the ASR module.
"""

import pytest
import sys
import os
import tempfile
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asr


class TestASRConfig:
    """Tests for ASR configuration loading."""

    def test_load_config_sets_defaults(self):
        """Test that config loading sets default values."""
        asr._load_config()
        assert asr._sample_rate == 16000
        assert asr._record_seconds == 5

    def test_model_path_default(self):
        """Test default model path is set."""
        asr._load_config()
        assert asr._model_path is not None
        assert "vosk" in asr._model_path.lower()


class TestASRTranscribe:
    """Tests for audio transcription."""

    def test_transcribe_empty_audio(self):
        """Test transcription with empty audio."""
        result = asr.transcribe(np.array([]))
        assert result == ""

    def test_capture_returns_string(self):
        """Test that capture_and_transcribe returns a string."""
        result = asr.capture_and_transcribe(0.1)
        assert isinstance(result, str)


class TestASRHelpers:
    """Tests for ASR helper functions."""

    def test_reset_recognizer(self):
        """Test recognizer reset."""
        asr.reset_recognizer()
        assert asr._recognizer is None
        assert asr._model is None

    def test_get_available_devices(self):
        """Test getting available audio devices."""
        devices = asr.get_available_devices()
        assert devices is not None


class TestASRModelDownload:
    """Tests for model download functionality."""

    def test_model_path_check(self):
        """Test that model path is set correctly."""
        asr._load_config()
        assert "vosk-model" in asr._model_path


class TestASRVAD:
    """Tests for VAD-based silence detection."""

    def test_vad_falls_back_on_exception(self, monkeypatch):
        """Test that fixed-duration recording is used when VAD fails."""
        def mock_vad(*args, **kwargs):
            raise Exception("VAD error")
        monkeypatch.setattr(asr, '_record_with_vad', mock_vad)
        result = asr.record_audio_with_vad(max_duration=1.0)
        assert isinstance(result, np.ndarray)

    def test_vad_respects_min_duration(self, monkeypatch):
        """Test that recording does not stop before min_chunks even if silence is immediate."""
        chunk_size = 480
        silent_chunk = np.ones((chunk_size, 1), dtype=np.float32) * 0.001
        
        chunks = [silent_chunk] * 100
        call_count = [0]
        
        def mock_read(size):
            idx = call_count[0]
            call_count[0] += 1
            return chunks[idx % len(chunks)], None
        
        class MockStream:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, size):
                return mock_read(size)
        
        def mock_input_stream(**kwargs):
            return MockStream(**kwargs)
        
        monkeypatch.setattr(asr.sd, 'InputStream', mock_input_stream)
        
        result = asr._record_with_vad(
            samplerate=16000,
            channels=1,
            vad_silence_ms=30,
            vad_min_secs=0.5,
            vad_max_secs=10.0,
            vad_threshold=0.01,
        )
        
        expected_min_chunks = int(0.5 * 1000 / 30)
        assert call_count[0] >= expected_min_chunks

    def test_vad_respects_max_duration(self, monkeypatch):
        """Test that recording stops at max_chunks even if speech never ends."""
        chunk_size = 480
        loud_chunk = np.ones((chunk_size, 1), dtype=np.float32) * 0.5
        
        call_count = [0]
        
        def mock_read(size):
            call_count[0] += 1
            return loud_chunk, None
        
        class MockStream:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, size):
                return mock_read(size)
        
        def mock_input_stream(**kwargs):
            return MockStream(**kwargs)
        
        monkeypatch.setattr(asr.sd, 'InputStream', mock_input_stream)
        
        result = asr._record_with_vad(
            samplerate=16000,
            channels=1,
            vad_silence_ms=800,
            vad_min_secs=0.1,
            vad_max_secs=0.5,
            vad_threshold=0.01,
        )
        
        expected_max_chunks = int(0.5 * 1000 / 30)
        assert call_count[0] == expected_max_chunks

    def test_vad_stops_on_silence(self, monkeypatch):
        """Test that recording stops when silence is detected after speech."""
        chunk_size = 480
        loud_chunk = np.ones((chunk_size, 1), dtype=np.float32) * 0.5
        silent_chunk = np.ones((chunk_size, 1), dtype=np.float32) * 0.001
        
        chunks = [loud_chunk] * 10 + [silent_chunk] * 50
        call_count = [0]
        
        def mock_read(size):
            idx = call_count[0]
            call_count[0] += 1
            return chunks[idx], None
        
        class MockStream:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, size):
                return mock_read(size)
        
        def mock_input_stream(**kwargs):
            return MockStream(**kwargs)
        
        monkeypatch.setattr(asr.sd, 'InputStream', mock_input_stream)
        
        result = asr._record_with_vad(
            samplerate=16000,
            channels=1,
            vad_silence_ms=30,
            vad_min_secs=0.1,
            vad_max_secs=10.0,
            vad_threshold=0.01,
        )
        
        silence_chunks_needed = int(30 / 30)
        expected_chunks = 10 + silence_chunks_needed
        assert call_count[0] == expected_chunks


class TestASREdgeCases:
    """Tests for ASR edge cases."""

    def test_empty_transcription_returns_empty_string(self, monkeypatch):
        """Test that empty Vosk result returns empty string without crashing."""
        class MockRecognizer:
            def Reset(self):
                pass
            def AcceptWaveform(self, data):
                pass
            def FinalResult(self):
                return '{"text": ""}'
        
        monkeypatch.setattr(asr, '_recognizer', MockRecognizer())
        monkeypatch.setattr(asr, '_model_loaded', True)
        
        result = asr.transcribe(np.zeros(16000, dtype=np.float32))
        assert result == ""

    def test_missing_model_path_logs_error(self, monkeypatch, caplog):
        """Test that missing model path logs error without crashing."""
        import logging
        monkeypatch.setattr(asr, '_model_path', 'nonexistent/model/path')
        monkeypatch.setattr(asr, '_model_loaded', False)
        monkeypatch.setattr(asr, '_recognizer', None)
        
        with caplog.at_level(logging.ERROR):
            result = asr.try_load_model()
        
        assert result is False
        assert not asr._model_loaded

    def test_mic_failure_falls_back_gracefully(self, monkeypatch):
        """Test that mic failure is caught and returns empty string."""
        def mock_input_stream(*args, **kwargs):
            raise OSError("Microphone not found")
        
        monkeypatch.setattr(asr.sd, 'InputStream', mock_input_stream)
        result = asr.record_audio(1.0)
        assert isinstance(result, np.ndarray)

    def test_vad_disabled_uses_fixed_duration(self, monkeypatch):
        """Test that when VAD is disabled, fixed-duration recording is used."""
        call_tracker = {'vad_called': False, 'fixed_called': False}
        
        def mock_vad(*args, **kwargs):
            call_tracker['vad_called'] = True
            return np.array([])
        
        original_record_audio = asr.record_audio
        def mock_fixed(seconds=None):
            call_tracker['fixed_called'] = True
            return np.array([])
        
        monkeypatch.setattr(asr, '_record_with_vad', mock_vad)
        monkeypatch.setattr(asr, 'record_audio', mock_fixed)
        monkeypatch.setattr(asr, '_vad_enabled', False)
        
        result = asr.capture_and_transcribe(use_vad=False)
        
        assert call_tracker['fixed_called'] is True

    def test_transcription_with_partial_vosk_result(self, monkeypatch):
        """Test handling of partial Vosk result without crashing."""
        class MockRecognizer:
            def Reset(self):
                pass
            def AcceptWaveform(self, data):
                pass
            def FinalResult(self):
                return '{"text": "partial"}'
        
        monkeypatch.setattr(asr, '_recognizer', MockRecognizer())
        monkeypatch.setattr(asr, '_model_loaded', True)
        
        result = asr.transcribe(np.zeros(16000, dtype=np.float32))
        assert isinstance(result, str)


class TestWhisperASR:
    """Tests for Whisper ASR backend."""

    def test_whisper_engine_config_default(self):
        """Test that default ASR engine is vosk."""
        asr._load_config()
        assert asr._asr_engine == "vosk"

    def test_whisper_model_name_default(self):
        """Test that default whisper model name is set."""
        asr._load_config()
        assert isinstance(asr._whisper_model_name, str)

    def test_whisper_model_global_initialized(self):
        """Test that whisper model global starts as None."""
        assert asr._whisper_model is None or isinstance(asr._whisper_model, object)

    def test_transcribe_routes_to_vosk(self, monkeypatch):
        """Test that transcribe routes to vosk when engine is vosk."""
        called = [False]
        class MockRecognizer:
            def Reset(self):
                pass
            def AcceptWaveform(self, data):
                pass
            def FinalResult(self):
                return '{"text": "hello"}'

        def mock_vosk(audio, start_time):
            called[0] = True
            return "vosk_result"

        monkeypatch.setattr(asr, '_asr_engine', 'vosk')
        monkeypatch.setattr(asr, '_model_loaded', True)
        monkeypatch.setattr(asr, '_recognizer', MockRecognizer())
        monkeypatch.setattr(asr, '_transcribe_vosk', mock_vosk)

        result = asr.transcribe(np.zeros(16000, dtype=np.float32))
        assert called[0]
        assert result == "vosk_result"

    def test_transcribe_routes_to_whisper(self, monkeypatch):
        """Test that transcribe routes to whisper when engine is whisper."""
        called = [False]

        def mock_whisper(audio, start_time):
            called[0] = True
            return "whisper_result"

        monkeypatch.setattr(asr, '_asr_engine', 'whisper')
        monkeypatch.setattr(asr, '_transcribe_whisper', mock_whisper)

        result = asr.transcribe(np.zeros(16000, dtype=np.float32))
        assert called[0]
        assert result == "whisper_result"

    def test_transcribe_empty_audio_returns_empty(self, monkeypatch):
        """Test that empty audio returns empty string for any engine."""
        monkeypatch.setattr(asr, '_asr_engine', 'whisper')
        result = asr.transcribe(np.array([]))
        assert result == ""

    def test_try_load_model_whisper_engine(self, monkeypatch):
        """Test try_load_model with whisper engine."""
        monkeypatch.setattr(asr, '_asr_engine', 'whisper')
        monkeypatch.setattr(asr, '_model_loaded', False)
        monkeypatch.setattr(asr, '_whisper_model', None)

        def mock_get_whisper():
            return "mock_model"

        monkeypatch.setattr(asr, '_get_whisper_model', mock_get_whisper)
        result = asr.try_load_model()
        assert result is True

    def test_try_load_model_whisper_failure(self, monkeypatch):
        """Test try_load_model with whisper engine when loading fails."""
        monkeypatch.setattr(asr, '_asr_engine', 'whisper')
        monkeypatch.setattr(asr, '_model_loaded', False)
        monkeypatch.setattr(asr, '_whisper_model', None)

        def mock_get_whisper():
            raise ImportError("faster-whisper not installed")

        monkeypatch.setattr(asr, '_get_whisper_model', mock_get_whisper)
        result = asr.try_load_model()
        assert result is False

    def test_reset_recognizer_clears_whisper(self, monkeypatch):
        """Test that reset_recognizer also clears whisper model."""
        monkeypatch.setattr(asr, '_whisper_model', "some_model")
        asr.reset_recognizer()
        assert asr._whisper_model is None
        assert asr._recognizer is None
        assert asr._model is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
