"""
Wake word detection module.
Supports openWakeWord (ML-based) and energy-threshold fallback detection.
Features background model loading for faster startup.
"""

import numpy as np
from threading import Event, Lock, Thread
from typing import Optional, List, Dict, Any

import sounddevice as sd

try:
    from openwakeword import Model, get_pretrained_model_paths
    OPENWAKEWORD_AVAILABLE = True
except ImportError:
    OPENWAKEWORD_AVAILABLE = False

from logging_config import get_logger
from config_loader import get_config


logger = get_logger("wake_word")


SAMPLE_RATE = 16000
CHUNK_SIZE = 1280

_input_device: Optional[int] = None
_confidence_threshold: float = 0.5
_trigger_cooldown: float = 2.0
_last_trigger_time: float = 0.0

_energy_threshold: float = 0.02
_required_chunks: int = 3

_wake_event = Event()
_detected_word: Optional[str] = None
_consecutive_chunks: int = 0

_oww_model: Optional[Any] = None
_oww_models: List[str] = []
_use_openwakeword: bool = False
_initialized: bool = False
_model_loading: bool = False
_model_loaded: bool = False
_model_ready = Event()
_config_loaded: bool = False


def _load_config() -> None:
    """Load wake word settings from config."""
    global _input_device, _confidence_threshold, _trigger_cooldown
    global _energy_threshold, _required_chunks, _use_openwakeword, _initialized
    global _config_loaded
    
    if _config_loaded:
        return
    
    config = get_config().wake_word
    _input_device = config.get("input_device")
    _confidence_threshold = config.get("confidence_threshold", 0.5)
    _trigger_cooldown = config.get("trigger_cooldown_seconds", 2.0)
    
    energy_config = config.get("energy_fallback", {})
    _energy_threshold = energy_config.get("threshold", 0.02)
    _required_chunks = energy_config.get("required_chunks", 3)
    
    _use_openwakeword = config.get("engine") == "openwakeword" and OPENWAKEWORD_AVAILABLE
    # NOTE: _use_openwakeword is set here based on config preference.
    # It may be set to False later by _init_openwakeword() if model loading fails.
    # The actual model readiness is tracked by _model_loaded and _model_ready Event.
    
    custom_keywords = config.get("custom_keywords", [])
    
    if not _initialized:
        if _use_openwakeword:
            logger.info("=" * 50)
            logger.info("WAKE WORD CONFIGURATION")
            logger.info(f"  Engine: openWakeWord (ML-based)")
            logger.info(f"  Confidence threshold: {_confidence_threshold}")
            logger.info(f"  Trigger cooldown: {_trigger_cooldown}s")
            logger.info(f"  Input device: {_input_device or 'default'}")
            if custom_keywords:
                logger.info(f"  Custom keywords: {', '.join(custom_keywords)}")
            logger.info("  Model: Loading in background...")
            logger.info("=" * 50)
        else:
            logger.info("=" * 50)
            logger.info("WAKE WORD CONFIGURATION")
            logger.info(f"  Engine: Energy-based (fallback)")
            logger.info(f"  Energy threshold: {_energy_threshold}")
            logger.info(f"  Required chunks: {_required_chunks}")
            logger.info(f"  Input device: {_input_device or 'default'}")
            if custom_keywords:
                logger.info(f"  Custom keywords: {', '.join(custom_keywords)}")
            logger.info("=" * 50)
        _initialized = True
    
    _config_loaded = True


def _init_openwakeword_async() -> None:
    """Initialize openWakeWord model in background thread."""
    global _oww_model, _oww_models, _model_loading, _model_loaded
    
    if _model_loading or _model_loaded:
        return
    
    _model_loading = True
    
    def _load():
        global _oww_model, _oww_models, _model_loading, _model_loaded
        try:
            logger.info("Background: Loading openWakeWord model...")
            
            model_paths = get_pretrained_model_paths()
            _oww_models = [path.split('/')[-1].replace('.tflite', '') for path in model_paths]
            
            _oww_model = Model(
                verbose=False,
                inference_interval=get_config().wake_word.get("inference_interval", 10),
            )
            
            _model_loaded = True
            _model_loading = False
            
            logger.info("Background: openWakeWord model loaded successfully")
            logger.info(f"  Available models: {', '.join(_oww_models)}")
            
            _model_ready.set()
        
        except Exception as e:
            logger.error(f"Background: Failed to load openWakeWord: {e}")
            _model_loading = False
            _model_ready.set()
    
    Thread(target=_load, daemon=True).start()


def _init_openwakeword() -> bool:
    """
    Initialize openWakeWord model (synchronous).
    
    Returns:
        True if initialization successful, False otherwise.
    """
    global _oww_model, _oww_models, _model_loaded
    
    if not OPENWAKEWORD_AVAILABLE:
        logger.warning("openWakeWord not installed - falling back to energy detection")
        return False
    
    if _oww_model is not None or _model_loaded:
        return True
    
    try:
        logger.info("Initializing openWakeWord model...")
        
        model_paths = get_pretrained_model_paths()
        _oww_models = [path.split('/')[-1].replace('.tflite', '') for path in model_paths]
        
        _oww_model = Model(
            verbose=False,
            inference_interval=get_config().wake_word.get("inference_interval", 10),
        )
        
        _model_loaded = True
        
        logger.info("-" * 50)
        logger.info("openWakeWord initialized successfully")
        logger.info(f"  Available models: {len(_oww_models)}")
        for model in _oww_models:
            logger.info(f"    - {model}")
        logger.info(f"  Confidence threshold: {_confidence_threshold}")
        logger.info("-" * 50)
        
        _model_ready.set()
        return True
    
    except Exception as e:
        logger.error(f"Failed to initialize openWakeWord: {e}")
        logger.warning("Falling back to energy-based detection")
        _oww_model = None
        _use_openwakeword = False
        _model_ready.set()
        return False


def _audio_callback_oww(indata: np.ndarray, frames: int, time, status: sd.CallbackFlags) -> None:
    """
    Audio callback for openWakeWord detection.
    
    Args:
        indata: Input audio data.
        frames: Number of frames.
        time: Timestamp.
        status: Callback status flags.
    """
    global _detected_word, _last_trigger_time
    
    if status:
        logger.debug(f"Audio callback status: {status}")
    
    try:
        audio = indata[:, 0].astype(np.float32)
        predictions = _oww_model.predict(audio=audio)
        
        for model_name, scores in predictions.items():
            score = scores.get("score", 0.0)
            
            if score > _confidence_threshold:
                import time as time_module
                current_time = time_module.time()
                
                if current_time - _last_trigger_time < _trigger_cooldown:
                    logger.debug(f"Wake word '{model_name}' detected but ignored (cooldown): score={score:.3f}")
                    continue
                
                logger.info("*" * 50)
                logger.info(f"WAKE WORD DETECTED!")
                logger.info(f"  Model: {model_name}")
                logger.info(f"  Confidence: {score:.3f} (threshold: {_confidence_threshold})")
                logger.info("*" * 50)
                
                _detected_word = model_name
                _last_trigger_time = current_time
                _wake_event.set()
                break
    
    except Exception as e:
        logger.error(f"Error in audio callback: {e}")


def _audio_callback_energy(indata: np.ndarray, frames: int, time, status: sd.CallbackFlags) -> None:
    """
    Audio callback for energy-based detection (fallback).
    
    Args:
        indata: Input audio data.
        frames: Number of frames.
        time: Timestamp.
        status: Callback status flags.
    """
    global _consecutive_chunks, _last_trigger_time, _detected_word
    
    if status:
        logger.debug(f"Audio callback status: {status}")
    
    audio = indata[:, 0]
    energy = np.sqrt(np.mean(audio ** 2))
    
    if energy > _energy_threshold:
        _consecutive_chunks += 1
        if _consecutive_chunks >= _required_chunks:
            import time as time_module
            current_time = time_module.time()
            
            if current_time - _last_trigger_time < _trigger_cooldown:
                _consecutive_chunks = 0
                return
            
            logger.info("*" * 50)
            logger.info("VOICE ACTIVITY DETECTED (energy fallback)")
            logger.info(f"  Energy: {energy:.3f} (threshold: {_energy_threshold})")
            logger.info("*" * 50)
            
            _detected_word = "voice_detected"
            _last_trigger_time = current_time
            _wake_event.set()
    else:
        _consecutive_chunks = 0


def wait_for_wake_word() -> Optional[str]:
    """
    Block until a wake word is detected.
    
    Starts listening on the configured audio input device using either
    openWakeWord (ML-based) or energy threshold (fallback) detection.
    
    Returns:
        The name of the detected wake word (e.g., "alexa", "hey computer"),
        or None on error.
    
    Raises:
        No exceptions propagate. PortAudio errors are caught and logged.
    
    Note:
        Falls back to energy-based detection if:
        - openWakeWord is not installed
        - Model loading times out (30 second timeout)
        - Model loading fails
    """
    global _wake_event, _detected_word, _consecutive_chunks, _model_loading, _model_loaded
    
    _wake_event.clear()
    _detected_word = None
    _consecutive_chunks = 0
    
    _load_config()
    
    if _use_openwakeword:
        if not _model_loaded and not _model_loading:
            _init_openwakeword_async()
        
        if _model_loaded and _oww_model is None:
            _init_openwakeword()
        
        if not _model_loaded:
            logger.info("Waiting for openWakeWord model to load (timeout: 30s)...")
            if not _model_ready.wait(timeout=30):
                logger.error("openWakeWord model loading timed out, falling back to energy detection")
                _use_openwakeword = False
    
    callback = _audio_callback_oww if (_use_openwakeword and _oww_model) else _audio_callback_energy
    
    engine = "openWakeWord" if (_use_openwakeword and _oww_model) else "Energy-based"
    if _model_loading:
        logger.info(f"Listening for wake word ({engine} detection)... [model loading in background]")
    else:
        logger.info(f"Listening for wake word ({engine} detection)...")
    
    try:
        with sd.InputStream(
            channels=1,
            samplerate=SAMPLE_RATE,
            blocksize=CHUNK_SIZE,
            dtype="float32",
            device=_input_device,
            callback=callback,
        ):
            _wake_event.wait()
    
    except sd.PortAudioError as e:
        logger.error(f"PortAudio error: {e}")
        return None
    except Exception as e:
        logger.error(f"Error in wait_for_wake_word: {e}")
        return None
    
    return _detected_word


def stop() -> None:
    """Stop wake word detection."""
    _wake_event.set()
    logger.debug("Wake word detection stopped")


def is_openwakeword_available() -> bool:
    """Check if openWakeWord is installed and available."""
    return OPENWAKEWORD_AVAILABLE


def is_initialized() -> bool:
    """Check if wake word detection is initialized."""
    return _initialized


def get_available_models() -> List[str]:
    """Get list of available openWakeWord models."""
    return _oww_models.copy()


def get_status() -> Dict[str, Any]:
    """Get current wake word detection status."""
    return {
        "initialized": _initialized,
        "engine": "openWakeWord" if (_use_openwakeword and _oww_model) else "Energy-based",
        "models_available": len(_oww_models) if _oww_models else 0,
        "confidence_threshold": _confidence_threshold,
        "trigger_cooldown": _trigger_cooldown,
    }
