"""
Configuration loader for the PC Voice Assistant.
Loads settings from config.json and provides easy access.
"""

import json
import os
from typing import Any, Optional


class Config:
    """Configuration manager that loads from config.json."""
    
    _instance: Optional["Config"] = None
    _config: dict = {}
    
    def __new__(cls) -> "Config":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load()
        return cls._instance
    
    def _load(self, config_path: str = "config.json") -> None:
        """Load configuration from JSON file."""
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                self._config = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            print(f"Warning: Could not load config.json: {e}")
            self._config = {}
    
    def get(self, key: str, default: Any = None) -> Any:
        """
        Get a top-level config value.
        
        Args:
            key: Config key (e.g., "wake_word.energy_threshold")
            default: Default value if key not found
        
        Returns:
            Config value or default.
        """
        keys = key.split(".")
        value = self._config
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
                if value is None:
                    return default
            else:
                return default
        return value
    
    def get_section(self, section: str) -> dict:
        """Get an entire config section."""
        return self._config.get(section, {})
    
    @property
    def wake_word(self) -> dict:
        """Wake word configuration."""
        return self._config.get("wake_word", {})
    
    @property
    def asr(self) -> dict:
        """ASR configuration."""
        return self._config.get("asr", {})
    
    @property
    def nlu(self) -> dict:
        """NLU configuration."""
        return self._config.get("nlu", {})
    
    @property
    def tts(self) -> dict:
        """TTS configuration."""
        return self._config.get("tts", {})
    
    @property
    def actions(self) -> dict:
        """Actions configuration."""
        return self._config.get("actions", {})
    
    @property
    def reminders(self) -> dict:
        """Reminders configuration."""
        return self._config.get("reminders", {})
    
    def reload(self) -> None:
        """Reload configuration from file."""
        self._load()


_config = Config()


def get_config() -> Config:
    """Get the global config instance."""
    return _config
