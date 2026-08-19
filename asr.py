"""
Speech-to-text module supporting Vosk and Faster-Whisper backends.
Has keyword-based fallback for when model is not available.
Features silence detection (VAD) for natural conversations.
Features audio enhancement for clearer speech recognition.
"""

import json
import os
import time
from typing import Optional, List

import numpy as np
import sounddevice as sd

from logging_config import get_logger
from config_loader import get_config


logger = get_logger("asr")


MODEL_SAMPLE_RATE = 16000
_sample_rate: int = 16000
_record_seconds: int = 5
_input_device: Optional[int] = None
_model_path: str = "models/vosk-model-small-en-us-0.15"

_silence_threshold: float = 0.005
_silence_duration: float = 1.2
_max_record_duration: float = 10.0

_vad_enabled: bool = True
_vad_silence_duration_ms: int = 800
_vad_min_record_seconds: float = 1.0
_vad_max_record_seconds: float = 10.0
_vad_energy_threshold: float = 0.01

_noise_reduction: bool = True
_audio_normalization: bool = True
_volume_boost: float = 1.5

_config_loaded: bool = False

_model = None
_recognizer = None
_model_loaded = False
_asr_engine: str = "vosk"
_whisper_model_name: str = "base.en"
_whisper_model = None


def _load_config() -> None:
    """Load ASR settings from config."""
    global _sample_rate, _record_seconds, _input_device, _model_path
    global _silence_threshold, _silence_duration, _max_record_duration
    global _vad_enabled, _vad_silence_duration_ms
    global _vad_min_record_seconds, _vad_max_record_seconds, _vad_energy_threshold
    global _noise_reduction, _audio_normalization, _volume_boost
    global _config_loaded, _asr_engine, _whisper_model_name
    
    if _config_loaded:
        return
    
    config = get_config().asr
    _sample_rate = config.get("sample_rate", 16000)
    _record_seconds = config.get("record_seconds", 5)
    _input_device = config.get("input_device")
    _model_path = config.get("model_path", "models/vosk-model-small-en-us-0.15")
    
    vad_config = config.get("vad", {})
    _silence_threshold = vad_config.get("silence_threshold", 0.005)
    _silence_duration = vad_config.get("silence_duration", 1.2)
    _max_record_duration = vad_config.get("max_record_duration", 10.0)
    
    _vad_enabled = config.get("vad_enabled", True)
    _vad_silence_duration_ms = config.get("vad_silence_duration_ms", 800)
    _vad_min_record_seconds = config.get("vad_min_record_seconds", 1.0)
    _vad_max_record_seconds = config.get("vad_max_record_seconds", 10.0)
    _vad_energy_threshold = config.get("vad_energy_threshold", 0.01)
    
    audio_config = config.get("audio_enhancement", {})
    _noise_reduction = audio_config.get("noise_reduction", True)
    _audio_normalization = audio_config.get("normalization", True)
    _volume_boost = audio_config.get("volume_boost", 1.5)
    
    _asr_engine = config.get("engine", "vosk")
    _whisper_model_name = config.get("whisper_model", "base.en")
    
    _config_loaded = True


def _check_local_model() -> bool:
    """
    Check if local Vosk model exists at configured path.
    
    Returns:
        True if model exists, False otherwise.
    """
    if os.path.exists(_model_path) and os.path.isdir(_model_path):
        logger.debug(f"Local model found at {_model_path}")
        return True
    
    logger.error(f"Vosk model not found at {_model_path}")
    logger.error("Please download and extract a Vosk model into the project root")
    logger.error("For example: ./vosk-model-en-us-0.22")
    return False


def _get_recognizer() -> object:
    """
    Get or create the Vosk recognizer instance.
    
    Returns:
        KaldiRecognizer instance.
    
    Raises:
        RuntimeError: If model cannot be loaded.
    """
    global _model, _recognizer
    
    if _recognizer is not None:
        return _recognizer
    
    _load_config()
    
    if not _check_local_model():
        raise RuntimeError("Vosk model not found. Please download a model and update config.json")
    
    try:
        from vosk import Model, KaldiRecognizer
        
        logger.info("Loading Vosk model...")
        _model = Model(_model_path)
        _recognizer = KaldiRecognizer(_model, MODEL_SAMPLE_RATE)
        logger.info("Vosk model loaded successfully")
        return _recognizer
    
    except Exception as e:
        logger.error(f"Failed to load Vosk model: {e}")
        raise


def _get_whisper_model():
    """Get or create the faster-whisper model instance."""
    global _whisper_model

    if _whisper_model is not None:
        return _whisper_model

    _load_config()

    try:
        from faster_whisper import WhisperModel

        logger.info(f"Loading faster-whisper model '{_whisper_model_name}'...")
        _whisper_model = WhisperModel(_whisper_model_name, device="cpu", compute_type="int8")
        logger.info("faster-whisper model loaded successfully")
        return _whisper_model

    except ImportError:
        logger.error("faster-whisper not installed. Install with: pip install faster-whisper")
        raise
    except Exception as e:
        logger.error(f"Failed to load faster-whisper model: {e}")
        raise


def _resample_audio(audio: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
    """
    Resample audio from one sample rate to another.
    
    Args:
        audio: Input audio array.
        orig_sr: Original sample rate.
        target_sr: Target sample rate.
    
    Returns:
        Resampled audio array.
    """
    if orig_sr == target_sr:
        return audio
    
    try:
        import scipy.signal as signal
        num_samples = int(len(audio) * target_sr / orig_sr)
        resampled = signal.resample(audio, num_samples)
        return resampled.astype(audio.dtype)
    except ImportError:
        logger.warning("scipy not available, skipping resample")
        return audio
    except Exception as e:
        logger.warning(f"Resampling failed: {e}")
        return audio


def _high_pass_filter(audio: np.ndarray, sample_rate: int, cutoff: float = 80.0) -> np.ndarray:
    """
    Apply high-pass filter to remove low frequency noise.
    
    Args:
        audio: Input audio array.
        sample_rate: Audio sample rate.
        cutoff: Cutoff frequency in Hz.
    
    Returns:
        Filtered audio array.
    """
    try:
        import scipy.signal as signal
        nyquist = sample_rate / 2
        normalized_cutoff = cutoff / nyquist
        b, a = signal.butter(2, normalized_cutoff, btype='high')
        filtered = signal.filtfilt(b, a, audio)
        return filtered.astype(audio.dtype)
    except ImportError:
        return audio
    except Exception as e:
        logger.warning(f"High-pass filter failed: {e}")
        return audio


def _normalize_audio(audio: np.ndarray, target_level: float = 0.8) -> np.ndarray:
    """
    Normalize audio to a target level.
    
    Args:
        audio: Input audio array.
        target_level: Target peak level (0.0 to 1.0).
    
    Returns:
        Normalized audio array.
    """
    if len(audio) == 0:
        return audio
    
    peak = np.max(np.abs(audio))
    if peak > 0:
        normalized = audio * (target_level / peak)
        return np.clip(normalized, -1.0, 1.0)
    return audio


def _apply_gain(audio: np.ndarray, gain: float) -> np.ndarray:
    """
    Apply gain to audio.
    
    Args:
        audio: Input audio array.
        gain: Gain multiplier.
    
    Returns:
        Audio with gain applied.
    """
    if gain <= 0:
        return audio
    
    amplified = audio * gain
    return np.clip(amplified, -1.0, 1.0)


def _remove_silence(audio: np.ndarray, threshold: float = 0.01) -> np.ndarray:
    """
    Remove leading and trailing silence from audio.
    
    Args:
        audio: Input audio array.
        threshold: Energy threshold for silence.
    
    Returns:
        Audio with silence removed.
    """
    if len(audio) == 0:
        return audio
    
    energy = np.abs(audio)
    non_silent = energy > threshold
    
    if not np.any(non_silent):
        return audio
    
    first_idx = np.argmax(non_silent)
    last_idx = len(non_silent) - np.argmax(non_silent[::-1]) - 1
    
    return audio[first_idx:last_idx + 1]


def _enhance_audio(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """
    Apply all audio enhancements for clearer speech recognition.
    
    Args:
        audio: Input audio array.
        sample_rate: Audio sample rate.
    
    Returns:
        Enhanced audio array.
    """
    _load_config()
    
    if len(audio) == 0:
        return audio
    
    original_energy = np.sqrt(np.mean(audio ** 2))
    
    if _noise_reduction:
        audio = _high_pass_filter(audio, sample_rate, cutoff=80.0)
    
    if _audio_normalization:
        audio = _normalize_audio(audio, target_level=0.8)
    
    if _volume_boost > 1.0:
        audio = _apply_gain(audio, _volume_boost)
    
    new_energy = np.sqrt(np.mean(audio ** 2))
    if new_energy < original_energy * 0.5 and original_energy > 0.001:
        audio = _apply_gain(audio, 2.0)
    
    return audio


def _record_with_vad(samplerate: int, channels: int, vad_silence_ms: int,
                     vad_min_secs: float, vad_max_secs: float,
                     vad_threshold: float) -> np.ndarray:
    """
    Record audio until silence is detected or max duration reached.
    
    Uses energy-based voice activity detection to stop recording when the user
    stops speaking. Records in 30ms chunks to balance responsiveness and
    CPU usage.
    
    Args:
        samplerate: Audio sample rate in Hz (e.g., 16000).
        channels: Number of audio channels (typically 1 for mono).
        vad_silence_ms: Milliseconds of continuous silence to trigger stop.
        vad_min_secs: Minimum recording duration in seconds (prevents
                      stopping too early).
        vad_max_secs: Maximum recording duration in seconds (safety limit).
        vad_threshold: Energy threshold for speech detection. Audio louder
                       than this is considered speech.
    
    Returns:
        NumPy array of recorded audio samples as float32.
    
    Raises:
        No exceptions propagate. Errors are logged by caller.
    
    Note:
        Will not stop recording before min_secs even if silence is detected.
        Will always stop at max_secs regardless of speech status.
    """
    chunk_duration_ms = 30
    chunk_size = int(samplerate * chunk_duration_ms / 1000)
    silence_chunks_needed = int(vad_silence_ms / chunk_duration_ms)
    min_chunks = int(vad_min_secs * 1000 / chunk_duration_ms)
    max_chunks = int(vad_max_secs * 1000 / chunk_duration_ms)
    
    recorded_chunks: List[np.ndarray] = []
    silence_counter = 0
    speech_detected = False
    
    with sd.InputStream(samplerate=samplerate, channels=channels,
                        dtype='float32') as stream:
        for i in range(max_chunks):
            chunk, _ = stream.read(chunk_size)
            recorded_chunks.append(chunk.copy())
            energy = np.sqrt(np.mean(chunk ** 2))
            
            if energy > vad_threshold:
                speech_detected = True
                silence_counter = 0
            else:
                silence_counter += 1
            
            if (i >= min_chunks and speech_detected
                    and silence_counter >= silence_chunks_needed):
                break
    
    return np.concatenate(recorded_chunks, axis=0)


def record_audio(seconds: Optional[float] = None) -> np.ndarray:
    """
    Record audio from the microphone.
    
    Args:
        seconds: Recording duration in seconds. Defaults to config value.
    
    Returns:
        NumPy array of audio samples as float32, or empty array on error.
    """
    if seconds is None:
        seconds = _record_seconds
    
    _load_config()
    
    logger.debug(f"Recording audio for {seconds} seconds at {_sample_rate} Hz...")
    
    audio_data: List[np.ndarray] = []
    
    def callback(indata: np.ndarray, frames: int, time, status: sd.CallbackFlags) -> None:
        if status:
            logger.debug(f"Recording status: {status}")
        audio_data.append(indata.copy())
    
    try:
        with sd.InputStream(
            channels=1,
            samplerate=_sample_rate,
            dtype="float32",
            device=_input_device,
            callback=callback,
        ):
            sd.sleep(int(seconds * 1000))
    
    except sd.PortAudioError as e:
        logger.error(f"PortAudio error during recording: {e}")
        return np.array([])
    except Exception as e:
        logger.error(f"Error during recording: {e}")
        return np.array([])
    
    if audio_data:
        audio = np.concatenate(audio_data, axis=0)
        
        if _sample_rate != MODEL_SAMPLE_RATE:
            logger.debug(f"Resampling from {_sample_rate} Hz to {MODEL_SAMPLE_RATE} Hz")
            audio = _resample_audio(audio.flatten(), _sample_rate, MODEL_SAMPLE_RATE)
        else:
            audio = audio.flatten()
        
        return audio
    
    return np.array([])


def record_audio_with_vad(max_duration: Optional[float] = None) -> np.ndarray:
    """
    Record audio with voice activity detection (VAD).
    Stops recording when silence is detected for a configurable duration.
    Falls back to fixed duration recording if VAD fails.
    
    Args:
        max_duration: Maximum recording duration in seconds.
    
    Returns:
        NumPy array of audio samples as float32, or empty array on error.
    """
    _load_config()
    
    if max_duration is None:
        max_duration = _vad_max_record_seconds
    
    logger.debug(f"Recording with VAD (max {max_duration}s) at {_sample_rate} Hz...")
    
    try:
        audio = _record_with_vad(
            samplerate=_sample_rate,
            channels=1,
            vad_silence_ms=_vad_silence_duration_ms,
            vad_min_secs=_vad_min_record_seconds,
            vad_max_secs=max_duration,
            vad_threshold=_vad_energy_threshold,
        )
        
        if _sample_rate != MODEL_SAMPLE_RATE:
            logger.debug(f"Resampling from {_sample_rate} Hz to {MODEL_SAMPLE_RATE} Hz")
            audio = _resample_audio(audio.flatten(), _sample_rate, MODEL_SAMPLE_RATE)
        else:
            audio = audio.flatten()
        
        if len(audio) > 0:
            audio = _enhance_audio(audio, MODEL_SAMPLE_RATE)
            audio = _remove_silence(audio, threshold=0.005)
            duration = len(audio) / MODEL_SAMPLE_RATE
            logger.debug(f"Recorded {duration:.1f}s of audio with VAD")
        
        return audio
    
    except Exception as e:
        logger.warning(f"VAD recording failed, falling back to fixed duration: {e}")
        return record_audio(seconds=max_duration)


def _transcribe_vosk(audio: np.ndarray, start_time: float) -> str:
    """Transcribe audio using Vosk."""
    if not _model_loaded or _recognizer is None:
        logger.debug("Model not loaded, using keyword-based ASR")
        return _keyword_based_asr(audio)
    
    try:
        recognizer = _get_recognizer()
    except RuntimeError as e:
        logger.error(f"Could not get recognizer: {e}")
        return _keyword_based_asr(audio)
    
    audio_int16 = (audio * 32767).astype(np.int16)
    
    recognizer.Reset()
    
    chunk_size = 3200
    for i in range(0, len(audio_int16), chunk_size):
        chunk = audio_int16[i : i + chunk_size]
        recognizer.AcceptWaveform(chunk.tobytes())
    
    result = recognizer.FinalResult()
    
    try:
        data = json.loads(result)
        text = data.get("text", "")
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse Vosk result: {e}")
        text = ""
    
    duration = time.time() - start_time
    try:
        import performance_metrics
        performance_metrics.track_asr_latency(duration, success=bool(text))
    except ImportError:
        pass
    
    if text:
        logger.info(f"Vosk transcribed: '{text}'")
    else:
        logger.debug("No speech detected in audio")
    
    return text


def _transcribe_whisper(audio: np.ndarray, start_time: float) -> str:
    """Transcribe audio using faster-whisper."""
    try:
        model = _get_whisper_model()
    except Exception as e:
        logger.error(f"Whisper model unavailable, falling back to keyword ASR: {e}")
        return _keyword_based_asr(audio)
    
    try:
        segments, info = model.transcribe(audio, language="en", beam_size=5)
        text = " ".join(segment.text.strip() for segment in segments)
        
        duration = time.time() - start_time
        try:
            import performance_metrics
            performance_metrics.track_asr_latency(duration, success=bool(text))
        except ImportError:
            pass
        
        if text:
            logger.info(f"Whisper transcribed: '{text}'")
        else:
            logger.debug("No speech detected in audio")
        
        return text
    
    except Exception as e:
        logger.error(f"Whisper transcription failed: {e}")
        duration = time.time() - start_time
        try:
            import performance_metrics
            performance_metrics.track_asr_latency(duration, success=False)
        except ImportError:
            pass
        return _keyword_based_asr(audio)


def transcribe(audio: np.ndarray) -> str:
    """
    Transcribe audio using the configured ASR engine (Vosk or faster-whisper).
    
    Args:
        audio: NumPy array of audio samples (should be at 16000 Hz).
    
    Returns:
        Transcribed text string.
    """
    import time
    start_time = time.time()
    
    if len(audio) == 0:
        logger.warning("Empty audio provided for transcription")
        return ""
    
    _load_config()
    
    if _asr_engine == "whisper":
        return _transcribe_whisper(audio, start_time)
    else:
        return _transcribe_vosk(audio, start_time)


def capture_and_transcribe(seconds: Optional[float] = None, use_vad: bool = True) -> str:
    """
    Record audio and transcribe it.
    Uses Vosk if model is available, otherwise falls back to keyword detection.
    
    Args:
        seconds: Recording duration in seconds. Defaults to config value.
        use_vad: Use voice activity detection (VAD) for natural conversations.
    
    Returns:
        Transcribed text string.
    """
    global _model_loaded
    
    if use_vad:
        audio = record_audio_with_vad()
    else:
        audio = record_audio(seconds)
    
    if len(audio) > 0:
        if _model_loaded and _recognizer is not None:
            return transcribe(audio)
        else:
            return _keyword_based_asr(audio)
    
    return ""


def _keyword_based_asr(audio: np.ndarray) -> str:
    """
    Simple keyword-based ASR fallback using energy detection.
    Detects common command keywords from audio energy patterns.
    
    Args:
        audio: Audio data array.
    
    Returns:
        Empty string if no voice detected, or message about missing model.
    """
    if len(audio) == 0:
        return ""
    
    energy = np.sqrt(np.mean(audio ** 2))
    logger.debug(f"Audio energy: {energy:.4f}")
    
    if energy < 0.01:
        logger.debug("Audio too quiet for keyword detection")
        return ""
    
    logger.warning("ASR model not available. Voice detected but cannot transcribe.")
    return "__voice_detected__"


def try_load_model() -> bool:
    """
    Attempt to load the configured ASR model.
    
    Returns:
        True if model loaded successfully, False otherwise.
    """
    global _model_loaded
    
    if _model_loaded:
        return True
    
    _load_config()
    
    if _asr_engine == "whisper":
        try:
            _get_whisper_model()
            _model_loaded = True
            logger.info("faster-whisper model loaded successfully")
            return True
        except Exception as e:
            logger.warning(f"Failed to load faster-whisper model: {e}")
            logger.info("Using keyword-based ASR fallback")
            return False
    
    if os.path.exists(_model_path) and os.path.isdir(_model_path):
        try:
            from vosk import Model, KaldiRecognizer
            
            logger.info("Loading Vosk model...")
            global _model, _recognizer
            _model = Model(_model_path)
            _recognizer = KaldiRecognizer(_model, MODEL_SAMPLE_RATE)
            _model_loaded = True
            logger.info("Vosk model loaded successfully")
            return True
        except Exception as e:
            logger.warning(f"Failed to load Vosk model: {e}")
    
    logger.info("Using keyword-based ASR fallback (no ASR model)")
    return False


def get_available_devices() -> List[dict]:
    """
    Get list of available audio input devices.
    
    Returns:
        List of device info dictionaries.
    """
    devices = sd.query_devices()
    if isinstance(devices, dict):
        return [devices]
    return devices


def reset_recognizer() -> None:
    """Reset the recognizer to clear state."""
    global _recognizer, _model, _whisper_model
    _recognizer = None
    _model = None
    _whisper_model = None
    logger.debug("Recognizer reset")
