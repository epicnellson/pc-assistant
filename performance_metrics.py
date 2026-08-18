"""
Performance metrics module for voice assistant.
Tracks and logs timing metrics for various operations.
"""

import time
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from collections import defaultdict

from logging_config import get_logger


logger = get_logger("metrics")


@dataclass
class OperationMetric:
    """Stores metrics for a single operation."""
    name: str
    start_time: float
    end_time: Optional[float] = None
    duration: Optional[float] = None
    success: bool = True
    error: Optional[str] = None
    
    def complete(self, success: bool = True, error: Optional[str] = None) -> None:
        """Mark the operation as complete."""
        self.end_time = time.time()
        self.duration = self.end_time - self.start_time
        self.success = success
        self.error = error


class PerformanceMetrics:
    """Tracks performance metrics for the voice assistant."""
    
    def __init__(self, max_history: int = 100):
        self._metrics: Dict[str, List[OperationMetric]] = defaultdict(list)
        self._active_operations: Dict[str, OperationMetric] = {}
        self._max_history = max_history
        self._total_stats: Dict[str, Dict[str, float]] = {}
    
    def start_operation(self, name: str) -> OperationMetric:
        """Start tracking an operation."""
        metric = OperationMetric(name=name, start_time=time.time())
        self._active_operations[name] = metric
        return metric
    
    def end_operation(self, name: str, success: bool = True, error: Optional[str] = None) -> Optional[float]:
        """End tracking an operation and return its duration."""
        if name not in self._active_operations:
            return None
        
        metric = self._active_operations.pop(name)
        metric.complete(success=success, error=error)
        
        self._metrics[name].append(metric)
        if len(self._metrics[name]) > self._max_history:
            self._metrics[name].pop(0)
        
        self._update_stats(name)
        
        return metric.duration
    
    def get_operation_duration(self, name: str) -> Optional[float]:
        """Get the duration of a currently active operation."""
        if name in self._active_operations:
            return time.time() - self._active_operations[name].start_time
        return None
    
    def _update_stats(self, name: str) -> None:
        """Update aggregate statistics for an operation."""
        if name not in self._metrics or not self._metrics[name]:
            return
        
        durations = [m.duration for m in self._metrics[name] if m.duration is not None]
        if not durations:
            return
        
        self._total_stats[name] = {
            "count": len(durations),
            "total": sum(durations),
            "avg": sum(durations) / len(durations),
            "min": min(durations),
            "max": max(durations),
            "success_rate": sum(1 for m in self._metrics[name] if m.success) / len(self._metrics[name])
        }
    
    def get_stats(self, name: Optional[str] = None) -> Dict:
        """Get statistics for an operation or all operations."""
        if name:
            return self._total_stats.get(name, {})
        return dict(self._total_stats)
    
    def get_recent(self, name: str, count: int = 10) -> List[Dict]:
        """Get recent metrics for an operation."""
        if name not in self._metrics:
            return []
        
        recent = self._metrics[name][-count:]
        return [
            {
                "duration": m.duration,
                "success": m.success,
                "error": m.error,
                "timestamp": m.start_time
            }
            for m in recent
        ]
    
    def get_summary(self) -> str:
        """Get a human-readable summary of all metrics."""
        if not self._total_stats:
            return "No performance data available yet."
        
        lines = ["Performance Summary:", "-" * 40]
        
        for name, stats in sorted(self._total_stats.items()):
            lines.append(
                f"  {name}: "
                f"count={stats['count']}, "
                f"avg={stats['avg']*1000:.1f}ms, "
                f"min={stats['min']*1000:.1f}ms, "
                f"max={stats['max']*1000:.1f}ms, "
                f"success={stats['success_rate']*100:.0f}%"
            )
        
        return "\n".join(lines)
    
    def reset(self) -> None:
        """Reset all metrics."""
        self._metrics.clear()
        self._active_operations.clear()
        self._total_stats.clear()


_metrics = PerformanceMetrics()


def get_metrics() -> PerformanceMetrics:
    """Get the global metrics instance."""
    return _metrics


def time_operation(name: str):
    """Decorator/context manager for timing operations."""
    class Timer:
        def __init__(self):
            self.metric = None
        
        def __enter__(self):
            self.metric = _metrics.start_operation(name)
            return self
        
        def __exit__(self, exc_type, exc_val, exc_tb):
            success = exc_type is None
            error = str(exc_val) if exc_val else None
            _metrics.end_operation(name, success=success, error=error)
            return False
    
    return Timer()


def track_asr_latency(duration: float, success: bool = True) -> None:
    """Track ASR transcription latency."""
    metric = OperationMetric(name="asr_transcribe", start_time=time.time() - duration)
    metric.complete(success=success)
    _metrics._metrics["asr_transcribe"].append(metric)
    if len(_metrics._metrics["asr_transcribe"]) > _metrics._max_history:
        _metrics._metrics["asr_transcribe"].pop(0)
    _metrics._update_stats("asr_transcribe")


def track_tts_latency(duration: float, success: bool = True) -> None:
    """Track TTS generation/playback latency."""
    metric = OperationMetric(name="tts_speak", start_time=time.time() - duration)
    metric.complete(success=success)
    _metrics._metrics["tts_speak"].append(metric)
    if len(_metrics._metrics["tts_speak"]) > _metrics._max_history:
        _metrics._metrics["tts_speak"].pop(0)
    _metrics._update_stats("tts_speak")


def track_wake_word_latency(duration: float, success: bool = True) -> None:
    """Track wake word detection latency."""
    metric = OperationMetric(name="wake_word", start_time=time.time() - duration)
    metric.complete(success=success)
    _metrics._metrics["wake_word"].append(metric)
    if len(_metrics._metrics["wake_word"]) > _metrics._max_history:
        _metrics._metrics["wake_word"].pop(0)
    _metrics._update_stats("wake_word")


def track_command_latency(duration: float, success: bool = True) -> None:
    """Track total command processing latency."""
    metric = OperationMetric(name="command_total", start_time=time.time() - duration)
    metric.complete(success=success)
    _metrics._metrics["command_total"].append(metric)
    if len(_metrics._metrics["command_total"]) > _metrics._max_history:
        _metrics._metrics["command_total"].pop(0)
    _metrics._update_stats("command_total")


def get_performance_summary() -> str:
    """Get performance summary string."""
    return _metrics.get_summary()


def get_all_stats() -> Dict:
    """Get all performance statistics."""
    return _metrics.get_stats()
