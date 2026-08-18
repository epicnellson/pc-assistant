"""
Configuration validation module.
Validates config.json schema and provides helpful error messages.
"""

import json
import os
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

from logging_config import get_logger


logger = get_logger("config_validator")


@dataclass
class ValidationError:
    """Represents a configuration validation error."""
    path: str
    message: str
    severity: str = "error"


@dataclass
class ValidationResult:
    """Result of configuration validation."""
    valid: bool
    errors: List[ValidationError]
    warnings: List[ValidationError]
    
    def get_summary(self) -> str:
        """Get a human-readable summary."""
        lines = []
        if self.valid and not self.warnings:
            lines.append("Configuration is valid!")
        else:
            for error in self.errors:
                lines.append(f"[ERROR] {error.path}: {error.message}")
        for warning in self.warnings:
            lines.append(f"[WARNING] {warning.path}: {warning.message}")
        return "\n".join(lines)


REQUIRED_SECTIONS = [
    "wake_word",
    "asr",
    "nlu",
    "tts",
    "actions",
]

OPTIONAL_SECTIONS = [
    "reminders",
    "ui",
    "tray",
    "logging",
    "assistant",
]

WAKE_WORD_ENGINES = ["openwakeword", "energy", "pvporcupine"]
TTS_ENGINES = ["pyttsx3", "edge-tts", "gtts"]

VALIDATORS = {
    "wake_word": {
        "engine": lambda v: v in WAKE_WORD_ENGINES if v else True,
        "input_device": lambda v: isinstance(v, (int, type(None))),
        "confidence_threshold": lambda v: 0 <= v <= 1 if isinstance(v, (int, float)) else True,
        "trigger_cooldown_seconds": lambda v: v >= 0 if isinstance(v, (int, float)) else True,
    },
    "asr": {
        "model_path": lambda v: isinstance(v, str) and len(v) > 0,
        "sample_rate": lambda v: v in [16000, 44100, 48000] if isinstance(v, int) else True,
        "record_seconds": lambda v: v > 0 if isinstance(v, (int, float)) else True,
        "vad.silence_threshold": lambda v: v > 0 if isinstance(v, (int, float)) else True,
        "vad.silence_duration": lambda v: v > 0 if isinstance(v, (int, float)) else True,
        "vad.max_record_duration": lambda v: v > 0 if isinstance(v, (int, float)) else True,
    },
    "nlu": {
        "use_ollama": lambda v: isinstance(v, bool),
        "ollama_model": lambda v: isinstance(v, str) and len(v) > 0,
        "max_history": lambda v: v >= 0 if isinstance(v, int) else True,
    },
    "tts": {
        "engine": lambda v: v in TTS_ENGINES if v else True,
        "rate": lambda v: v > 0 if isinstance(v, (int, float)) else True,
        "volume": lambda v: 0 <= v <= 1 if isinstance(v, (int, float)) else True,
    },
    "assistant": {
        "continuous_listening": lambda v: isinstance(v, bool),
        "audio_feedback": lambda v: isinstance(v, bool),
        "confirm_destructive": lambda v: isinstance(v, bool),
    },
}


def validate_config(config_path: str = "config.json") -> ValidationResult:
    """
    Validate the configuration file.
    
    Args:
        config_path: Path to config.json file.
    
    Returns:
        ValidationResult with any errors or warnings.
    """
    errors: List[ValidationError] = []
    warnings: List[ValidationError] = []
    
    if not os.path.exists(config_path):
        errors.append(ValidationError(
            path="config.json",
            message=f"Configuration file not found at {config_path}"
        ))
        return ValidationResult(valid=False, errors=errors, warnings=warnings)
    
    try:
        with open(config_path, "r") as f:
            config = json.load(f)
    except json.JSONDecodeError as e:
        errors.append(ValidationError(
            path="config.json",
            message=f"Invalid JSON: {e}"
        ))
        return ValidationResult(valid=False, errors=errors, warnings=warnings)
    
    if not isinstance(config, dict):
        errors.append(ValidationError(
            path="config",
            message="Configuration must be a JSON object"
        ))
        return ValidationResult(valid=False, errors=errors, warnings=warnings)
    
    for section in REQUIRED_SECTIONS:
        if section not in config:
            errors.append(ValidationError(
                path=f"config.{section}",
                message=f"Required section '{section}' is missing"
            ))
    
    for key in config:
        if key not in REQUIRED_SECTIONS and key not in OPTIONAL_SECTIONS:
            warnings.append(ValidationError(
                path=f"config.{key}",
                message=f"Unknown configuration section '{key}'"
            ))
    
    for section, validators in VALIDATORS.items():
        if section not in config:
            continue
        
        section_config = config[section]
        if not isinstance(section_config, dict):
            errors.append(ValidationError(
                path=f"config.{section}",
                message=f"Section '{section}' must be a JSON object"
            ))
            continue
        
        for key, validator in validators.items():
            if "." in key:
                parts = key.split(".")
                value = section_config
                for part in parts:
                    if isinstance(value, dict):
                        value = value.get(part)
                    else:
                        value = None
                        break
                
                if value is not None and not validator(value):
                    warnings.append(ValidationError(
                        path=f"config.{section}.{key}",
                        message=f"Value '{value}' may be invalid for '{key}'"
                    ))
            else:
                if key in section_config:
                    value = section_config[key]
                    if not validator(value):
                        warnings.append(ValidationError(
                            path=f"config.{section}.{key}",
                            message=f"Value '{value}' may be invalid for '{key}'"
                        ))
    
    if "asr" in config and "model_path" in config["asr"]:
        model_path = config["asr"]["model_path"]
        if not os.path.exists(model_path):
            warnings.append(ValidationError(
                path="config.asr.model_path",
                message=f"ASR model not found at '{model_path}'"
            ))
    
    if "nlu" in config and config["nlu"].get("use_ollama", False):
        if not config["nlu"].get("ollama_model"):
            warnings.append(ValidationError(
                path="config.nlu.ollama_model",
                message="Ollama is enabled but no model specified"
            ))
    
    valid = len(errors) == 0
    
    if valid and warnings:
        for warning in warnings:
            logger.warning(f"{warning.path}: {warning.message}")
    
    if errors:
        for error in errors:
            logger.error(f"{error.path}: {error.message}")
    
    return ValidationResult(valid=valid, errors=errors, warnings=warnings)


def validate_and_warn(config_path: str = "config.json") -> bool:
    """
    Validate config and log warnings/errors.
    
    Returns:
        True if valid, False otherwise.
    """
    result = validate_config(config_path)
    if not result.valid:
        logger.error("Configuration validation failed:")
        logger.error(result.get_summary())
        return False
    
    if result.warnings:
        logger.info("Configuration warnings:")
        for warning in result.warnings:
            logger.info(f"  - {warning.path}: {warning.message}")
    
    return True


def get_config_issues(config_path: str = "config.json") -> Dict[str, List[str]]:
    """
    Get a dictionary of configuration issues.
    
    Returns:
        Dict with 'errors' and 'warnings' lists.
    """
    result = validate_config(config_path)
    return {
        "errors": [f"{e.path}: {e.message}" for e in result.errors],
        "warnings": [f"{w.path}: {w.message}" for w in result.warnings]
    }
