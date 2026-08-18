"""
Unit tests for the config loader module.
"""

import pytest
import sys
import os
import json
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestConfigLoader:
    """Tests for configuration loading."""

    def test_config_singleton(self):
        """Test that Config is a singleton."""
        from config_loader import Config
        c1 = Config()
        c2 = Config()
        assert c1 is c2

    def test_config_loads_defaults(self):
        """Test that config loads without crashing."""
        from config_loader import get_config
        config = get_config()
        assert config is not None

    def test_config_get_section(self):
        """Test getting config sections."""
        from config_loader import get_config
        config = get_config()
        
        wake_word = config.get_section("wake_word")
        assert isinstance(wake_word, dict)

    def test_config_get_nested(self):
        """Test getting nested config values."""
        from config_loader import get_config
        config = get_config()
        
        threshold = config.get("wake_word.confidence_threshold")
        assert threshold is not None

    def test_config_get_default(self):
        """Test getting non-existent key returns default."""
        from config_loader import get_config
        config = get_config()
        
        result = config.get("nonexistent.key", "default_value")
        assert result == "default_value"


class TestLoggingConfig:
    """Tests for logging configuration."""

    def test_setup_logging(self):
        """Test logging setup doesn't crash."""
        import logging_config
        logger = logging_config.setup_logging("test")
        assert logger is not None

    def test_get_logger(self):
        """Test getting a logger."""
        import logging_config
        logger = logging_config.get_logger("test_logger")
        assert logger is not None
        assert logger.name == "test_logger"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
