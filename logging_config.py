"""
Logging configuration for the PC Voice Assistant.
Provides structured logging with file and console handlers.
"""

import logging
import os
import json
import subprocess
import sys
from logging.handlers import RotatingFileHandler
from typing import Optional


DEFAULT_CONFIG = {
    "level": "INFO",
    "file": "logs/assistant.log",
    "console": True,
    "max_bytes": 5_242_880,
    "backup_count": 5,
    "show_logs_on_tray": True,
}


def load_config(config_path: str = "config.json") -> dict:
    """Load logging config from config.json."""
    try:
        with open(config_path, "r") as f:
            config = json.load(f)
            return config.get("logging", DEFAULT_CONFIG)
    except (FileNotFoundError, json.JSONDecodeError):
        return DEFAULT_CONFIG


def _get_log_file_path(config: Optional[dict] = None) -> str:
    """Get the log file path from config."""
    if config is None:
        config = load_config()
    return config.get("file", DEFAULT_CONFIG["file"])


def setup_logging(name: Optional[str] = None, config: Optional[dict] = None, debug: bool = False) -> logging.Logger:
    """
    Set up a logger with file and console handlers.
    
    Args:
        name: Logger name (defaults to root logger).
        config: Logging configuration dict.
    
    Returns:
        Configured logger instance.
    """
    if config is None:
        config = load_config()
    
    logger_name = name or "voice_assistant"
    logger = logging.getLogger(logger_name)
    
    if logger.handlers:
        return logger
    
    if debug:
        level = logging.DEBUG
    else:
        level = getattr(logging, config.get("level", "INFO").upper(), logging.INFO)
    logger.setLevel(level)
    
    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    
    if config.get("console", True):
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
    
    log_file = config.get("file", "logs/assistant.log")
    if log_file:
        try:
            log_dir = os.path.dirname(log_file)
            if log_dir and not os.path.exists(log_dir):
                os.makedirs(log_dir, exist_ok=True)
            
            file_handler = RotatingFileHandler(
                log_file,
                maxBytes=config.get("max_bytes", 5_242_880),
                backupCount=config.get("backup_count", 5),
                encoding="utf-8",
            )
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except (OSError, PermissionError) as e:
            if logger:
                logger.warning(f"Could not create log file: {e}")
    
    return logger


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance with the given name.
    Creates one if it doesn't exist.
    """
    return logging.getLogger(name)


def get_log_file_path() -> str:
    """
    Get the current log file path.
    
    Returns:
        Path to the log file.
    """
    return _get_log_file_path()


def show_log_file() -> bool:
    """
    Open the log file in the default text editor.
    
    Returns:
        True if successful, False otherwise.
    """
    log_path = _get_log_file_path()
    
    if not os.path.exists(log_path):
        log_dir = os.path.dirname(log_path)
        if log_dir and os.path.exists(log_dir):
            files = os.listdir(log_dir)
            log_files = [f for f in files if f.endswith('.log')]
            if log_files:
                log_files.sort(key=lambda x: os.path.getmtime(os.path.join(log_dir, x)), reverse=True)
                log_path = os.path.join(log_dir, log_files[0])
    
    if not os.path.exists(log_path):
        print(f"Log file not found: {log_path}")
        return False
    
    try:
        if sys.platform == 'win32':
            os.startfile(log_path)
        elif sys.platform == 'darwin':
            subprocess.run(['open', log_path])
        else:
            subprocess.run(['xdg-open', log_path])
        return True
    except Exception as e:
        print(f"Failed to open log file: {e}")
        return False


def tail_log_file(lines: int = 50) -> list:
    """
    Get the last N lines of the log file.
    
    Args:
        lines: Number of lines to return.
    
    Returns:
        List of log lines.
    """
    log_path = _get_log_file_path()
    
    if not os.path.exists(log_path):
        return []
    
    try:
        with open(log_path, 'r', encoding='utf-8') as f:
            all_lines = f.readlines()
            return all_lines[-lines:]
    except Exception as e:
        print(f"Failed to read log file: {e}")
        return []


def get_log_stats() -> dict:
    """
    Get statistics about the log file.
    
    Returns:
        Dict with log file stats.
    """
    log_path = _get_log_file_path()
    
    if not os.path.exists(log_path):
        return {"exists": False, "size": 0, "lines": 0}
    
    try:
        size = os.path.getsize(log_path)
        with open(log_path, 'r', encoding='utf-8') as f:
            lines = sum(1 for _ in f)
        
        log_dir = os.path.dirname(log_path)
        backup_count = 0
        if log_dir and os.path.exists(log_dir):
            backup_count = len([f for f in os.listdir(log_dir) if f.endswith('.log.')])
        
        return {
            "exists": True,
            "path": log_path,
            "size": size,
            "size_mb": round(size / (1024 * 1024), 2),
            "lines": lines,
            "backup_count": backup_count,
        }
    except Exception as e:
        return {"exists": False, "error": str(e)}
