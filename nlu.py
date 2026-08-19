"""
Natural Language Understanding module.
Handles intent parsing, action execution, and LLM integration.
Uses a clean intent dispatcher pattern for maintainability.
"""

import datetime
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from typing import Dict, List, Optional, Tuple, Any, Callable, Pattern

from logging_config import get_logger
from config_loader import get_config


logger = get_logger("nlu")


_conversation_history: List[Dict[str, str]] = []
_reminders: List[Dict[str, Any]] = []
_reminders_lock = threading.Lock()
_reminder_check_thread: Optional[threading.Thread] = None


class IntentHandler:
    """Base class for intent handlers."""
    
    def __init__(self, name: str, patterns: List[str]):
        self.name = name
        self.patterns = [p.lower() for p in patterns]
    
    def match(self, text: str) -> bool:
        """Check if text matches this intent."""
        text_lower = text.lower()
        return any(p in text_lower for p in self.patterns)
    
    def handle(self, text: str) -> Optional[str]:
        """Handle the intent. Override in subclass."""
        return None


class GreetingHandler(IntentHandler):
    """Handle greeting intents."""
    
    def __init__(self):
        super().__init__("greeting", ["hello", "hi", "hey", "howdy", "good morning", "good evening", "greetings"])
    
    def handle(self, text: str) -> str:
        return "Hello! How can I help you today?"


class ThanksHandler(IntentHandler):
    """Handle thanks/introduction intents."""
    
    def __init__(self):
        super().__init__("thanks", ["thank", "thanks"])
    
    def handle(self, text: str) -> str:
        if "how are" in text.lower():
            return "I'm doing great, thank you for asking!"
        return "You're welcome! Anything else?"


class GoodbyeHandler(IntentHandler):
    """Handle goodbye intents."""
    
    def __init__(self):
        super().__init__("goodbye", ["bye", "goodbye", "see you", "later"])
    
    def handle(self, text: str) -> str:
        return "Goodbye! Have a great day!"


class TimeQueryHandler(IntentHandler):
    """Handle time query intents."""
    
    def __init__(self):
        super().__init__("time", ["time", "what time"])
    
    def handle(self, text: str) -> Optional[str]:
        now = datetime.datetime.now()
        return f"The current time is {now.strftime('%I:%M %p')}"


class DateQueryHandler(IntentHandler):
    """Handle date query intents."""
    
    def __init__(self):
        super().__init__("date", ["date", "day", "today", "what day"])
    
    def handle(self, text: str) -> Optional[str]:
        now = datetime.datetime.now()
        return f"Today is {now.strftime('%B %d, %Y')}"


class UptimeHandler(IntentHandler):
    """Handle uptime query intents."""
    
    def __init__(self):
        super().__init__("uptime", ["uptime", "how long", "running"])
    
    def handle(self, text: str) -> Optional[str]:
        try:
            result = subprocess.run(
                ["powershell", "-Command", 
                 "(Get-Date) - (Get-CimInstance Win32_OperatingSystem).LastBootUpTime | "
                 "Select-Object -ExpandProperty Days"],
                capture_output=True, text=True, timeout=5
            )
            days = result.stdout.strip()
            return f"Your PC has been running for {days} days"
        except Exception as e:
            logger.error(f"Uptime check failed: {e}")
            return "I couldn't check the uptime right now"


class VolumeHandler(IntentHandler):
    """Handle volume control intents."""
    
    def __init__(self):
        super().__init__("volume", ["volume", "sound", "mute", "louder", "quieter"])
    
    def handle(self, text: str) -> Optional[str]:
        text_lower = text.lower()
        
        if any(k in text_lower for k in ["volume up", "louder", "increase volume"]):
            return self._volume_up()
        elif any(k in text_lower for k in ["volume down", "quieter", "decrease volume", "turn down"]):
            return self._volume_down()
        elif "mute" in text_lower and "unmute" not in text_lower:
            return self._mute()
        elif "unmute" in text_lower:
            return self._unmute()
        return None
    
    def _volume_up(self) -> str:
        try:
            cmd = ("$vol = Get-AudioDevice -PlaybackVolume; "
                   "$newVol = [Math]::Min(100, $vol.Level + 10); "
                   "(Get-AudioDevice -PlaybackVolume).Level = $newVol")
            subprocess.run(["powershell", "-Command", cmd], capture_output=True, timeout=5)
            logger.info("Volume increased")
            return "Volume increased"
        except Exception as e:
            logger.error(f"Volume up failed: {e}")
            return "Couldn't adjust volume"
    
    def _volume_down(self) -> str:
        try:
            cmd = ("$vol = Get-AudioDevice -PlaybackVolume; "
                   "$newVol = [Math]::Max(0, $vol.Level - 10); "
                   "(Get-AudioDevice -PlaybackVolume).Level = $newVol")
            subprocess.run(["powershell", "-Command", cmd], capture_output=True, timeout=5)
            logger.info("Volume decreased")
            return "Volume decreased"
        except Exception as e:
            logger.error(f"Volume down failed: {e}")
            return "Couldn't adjust volume"
    
    def _mute(self) -> str:
        try:
            cmd = "(Get-AudioDevice -PlaybackMute).SetMute($true)"
            subprocess.run(["powershell", "-Command", cmd], capture_output=True, timeout=5)
            logger.info("Volume muted")
            return "Volume muted"
        except Exception as e:
            logger.error(f"Mute failed: {e}")
            return "Couldn't mute"
    
    def _unmute(self) -> str:
        try:
            cmd = "(Get-AudioDevice -PlaybackMute).SetMute($false)"
            subprocess.run(["powershell", "-Command", cmd], capture_output=True, timeout=5)
            logger.info("Volume unmuted")
            return "Volume unmuted"
        except Exception as e:
            logger.error(f"Unmute failed: {e}")
            return "Couldn't unmute"


class VolumeGetHandler(IntentHandler):
    """Handle volume display intents."""
    
    def __init__(self):
        super().__init__("volume_get", ["what's the volume", "what is the volume", 
                                        "current volume", "volume level", "how loud is it"])
    
    def handle(self, text: str) -> Optional[str]:
        try:
            result = subprocess.run(
                ["powershell", "-Command", "(Get-AudioDevice -Playback).Volume"],
                capture_output=True, text=True, timeout=5
            )
            output = result.stdout.strip()
            volume = int(float(output))
            logger.info(f"Volume level: {volume}")
            return f"The volume is currently at {volume} percent."
        except Exception as e:
            logger.error(f"Volume get failed: {e}")
            return "Sorry, I couldn't read the current volume level."


class ScreenshotHandler(IntentHandler):
    """Handle screenshot intents."""
    
    def __init__(self):
        super().__init__("screenshot", ["take a screenshot", "screenshot", "capture screen", 
                                        "take a picture of the screen", "capture the screen"])
    
    def handle(self, text: str) -> Optional[str]:
        try:
            from PIL import ImageGrab
        except ImportError:
            logger.error("Pillow not installed for screenshot")
            return "Screenshot feature requires Pillow. Run: pip install Pillow"
        
        try:
            folder = get_config().actions.get("screenshot_folder", "screenshots")
            os.makedirs(folder, exist_ok=True)
            
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"screenshot_{timestamp}.png"
            filepath = os.path.join(folder, filename)
            
            ImageGrab.grab().save(filepath)
            logger.info(f"Screenshot saved: {filepath}")
            return f"Screenshot saved to {filepath}"
        except Exception as e:
            logger.error(f"Screenshot failed: {e}")
            return "Sorry, I couldn't save the screenshot."


class TrashHandler(IntentHandler):
    """Handle recycle bin intents."""
    
    def __init__(self):
        super().__init__("trash", ["trash", "recycle bin"])
    
    def handle(self, text: str) -> Optional[str]:
        confirm = get_config().assistant.get("confirm_destructive", True)
        
        if confirm:
            return "CONFIRM_EMPTY_TRASH"
        
        try:
            subprocess.run(
                ["powershell", "-Command", "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"],
                capture_output=True, timeout=30
            )
            logger.info("Recycle bin emptied")
            return "Recycle bin emptied"
        except Exception as e:
            logger.error(f"Empty trash failed: {e}")
            return "Failed to empty recycle bin"


class SystemHandler(IntentHandler):
    """Handle system control intents (shutdown, restart, sleep)."""
    
    def __init__(self):
        super().__init__("system", ["shutdown", "shut down", "restart", "reboot", "sleep", "hibernate"])
    
    def handle(self, text: str) -> Optional[str]:
        text_lower = text.lower()
        
        confirm = get_config().assistant.get("confirm_destructive", True)
        
        if "shutdown" in text_lower or "shut down" in text_lower:
            return self._shutdown(confirm)
        elif "restart" in text_lower or "reboot" in text_lower:
            return self._restart(confirm)
        elif "sleep" in text_lower or "hibernate" in text_lower:
            return self._sleep()
        return None
    
    def _shutdown(self, confirm: bool = True) -> str:
        if confirm:
            return "CONFIRM_SHUTDOWN"
        try:
            subprocess.run(["shutdown", "/s", "/t", "0"])
            logger.info("Shutting down PC")
            return "Shutting down PC..."
        except Exception as e:
            logger.error(f"Shutdown failed: {e}")
            return "Failed to shutdown"
    
    def _restart(self, confirm: bool = True) -> str:
        if confirm:
            return "CONFIRM_RESTART"
        try:
            subprocess.run(["shutdown", "/r", "/t", "0"])
            logger.info("Restarting PC")
            return "Restarting PC..."
        except Exception as e:
            logger.error(f"Restart failed: {e}")
            return "Failed to restart"
    
    def _sleep(self) -> str:
        try:
            subprocess.run(
                ["powershell", "-Command",
                 "Add-Type -AssemblyName System.Windows.Forms; "
                 "[System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)"],
                capture_output=True, timeout=5
            )
            logger.info("PC going to sleep")
            return "PC going to sleep..."
        except Exception as e:
            logger.error(f"Sleep failed: {e}")
            return "Failed to sleep"


class SleepPCHandler(IntentHandler):
    """Handle sleep PC intents."""
    
    def __init__(self):
        super().__init__("sleep_pc", ["sleep", "put computer to sleep", "sleep mode", 
                                      "hibernate", "suspend"])
    
    def handle(self, text: str) -> Optional[str]:
        if not get_config().actions.get("allow_sleep", True):
            return "Sleep is disabled in settings."
        
        try:
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0", "1", "0"])
            logger.info("PC going to sleep")
            return "Putting your computer to sleep."
        except Exception as e:
            logger.error(f"Sleep PC failed: {e}")
            return "Sorry, I couldn't put the computer to sleep."


class ProcessHandler(IntentHandler):
    """Handle process listing intents."""
    
    def __init__(self):
        super().__init__("processes", ["processes", "running programs", "tasks"])
    
    def handle(self, text: str) -> Optional[str]:
        try:
            result = subprocess.run(
                ["powershell", "-Command",
                 "Get-Process | Sort-Object -Property CPU -Descending | "
                 "Select-Object -First 10 Name, CPU | Format-Table -AutoSize"],
                capture_output=True, text=True, timeout=10
            )
            return f"Top processes: {result.stdout[:200]}"
        except Exception as e:
            logger.error(f"List processes failed: {e}")
            return "Failed to list processes"


class WhoAmIHandler(IntentHandler):
    """Handle 'who are you' intents."""
    
    def __init__(self):
        super().__init__("whoami", ["who are you", "what are you", "your name"])
    
    def handle(self, text: str) -> Optional[str]:
        return "I'm your PC voice assistant. I can help with opening apps, checking time, searching the web, controlling volume, taking screenshots, reminders, and more!"


class HelpHandler(IntentHandler):
    """Handle help intents."""
    
    def __init__(self):
        super().__init__("help", ["help", "what can you do", "commands", "capabilities"])
    
    def handle(self, text: str) -> Optional[str]:
        return """I can help you with:
- Opening apps (notepad, calculator, browser)
- Opening websites (YouTube, Google, etc.)
- Checking time and date
- Web searches
- Volume control
- Taking screenshots
- Reminders
- Emptying recycle bin
- System shutdown/restart
- And more! Just ask me anything."""


class StatsHandler(IntentHandler):
    """Handle performance stats requests."""
    
    def __init__(self):
        super().__init__("stats", ["stats", "performance", "metrics", "statistics"])
    
    def handle(self, text: str) -> Optional[str]:
        try:
            import performance_metrics
            return performance_metrics.get_performance_summary()
        except ImportError:
            return "Performance metrics module not available."


class MathHandler:
    """Handle math expression intents."""
    
    PATTERNS = [
        (r"(\d+)\s*(?:plus|add|\+)\s*(\d+)", lambda m: f"{m.group(1)} plus {m.group(2)} equals {int(m.group(1)) + int(m.group(2))}"),
        (r"(\d+)\s*(?:minus|subtract|\-)\s*(\d+)", lambda m: f"{m.group(1)} minus {m.group(2)} equals {int(m.group(1)) - int(m.group(2))}"),
        (r"(\d+)\s*(?:times|multiply|\*)\s*(\d+)", lambda m: f"{m.group(1)} times {m.group(2)} equals {int(m.group(1)) * int(m.group(2))}"),
    ]
    
    def match(self, text: str) -> bool:
        return any(re.search(p[0], text.lower()) for p in self.PATTERNS)
    
    def handle(self, text: str) -> Optional[str]:
        for pattern, formatter in self.PATTERNS:
            match = re.search(pattern, text.lower())
            if match:
                return formatter(match)
        return None


class OpenAppHandler:
    """Handle open app/website intents."""
    
    def __init__(self):
        self._apps: Dict[str, str] = {}
        self._websites: Dict[str, str] = {}
        self._load_config()
    
    def _load_config(self) -> None:
        self._apps = get_config().actions.get("apps", {})
        self._websites = get_config().actions.get("websites", {})
    
    def _fuzzy_match_app(self, query: str, apps: Dict[str, str]) -> Tuple[str, str] | None:
        """
        Try to match a user query string to an app key in config apps dict.
        
        Args:
            query: The app name from user input (e.g., "chrome").
            apps: Dict mapping app names to commands from config.
        
        Returns:
            Tuple of (matched_key, app_command) if match found, None otherwise.
        
        Matching priority (highest to lowest):
        1. Exact key match (already handled before this is called)
        2. Query is a substring of a key ("chrome" matches "google chrome")
        3. Key is a substring of query ("notepad" matches "open notepad plus")
        4. All query words appear in key ("vs code" matches "visual studio code")
        5. Majority of query words appear in key (>= fuzzy_match_threshold%)
        
        Note:
            Uses fuzzy_match_threshold from nlu config (default: 0.6 = 60%).
        """
        query_lower = query.lower().strip()
        if not query_lower:
            return None
        query_words = set(query_lower.split())
        threshold = get_config().nlu.get("fuzzy_match_threshold", 0.6)
        
        for key, cmd in apps.items():
            key_lower = key.lower()
            key_words = set(key_lower.split())
            
            if key_lower in query_lower:
                return (key, cmd)
            
            if query_lower in key_lower:
                return (key, cmd)
            
            common_words = query_words & key_words
            if common_words == query_words:
                return (key, cmd)
            
            if len(query_words) > 0:
                overlap_ratio = len(common_words) / len(query_words)
                if overlap_ratio >= threshold:
                    return (key, cmd)
        
        return None
    
    def match(self, text: str) -> bool:
        text_lower = text.lower()
        return any(k in text_lower for k in ["open", "launch", "start"])
    
    def handle(self, text: str) -> Optional[str]:
        match = re.search(r"(?:open|launch|start)\s+(.+)", text.lower())
        if not match:
            return None
        
        target = match.group(1).strip()
        
        for site, url in self._websites.items():
            if site in target:
                webbrowser.open(url)
                logger.info(f"Opened website: {site}")
                return f"Opening {site}"
        
        for key, cmd in self._apps.items():
            if key in target:
                return self._open_app(key, cmd)
        
        fuzzy_result = self._fuzzy_match_app(target, self._apps)
        if fuzzy_result:
            matched_key, cmd = fuzzy_result
            logger.info(f"Fuzzy matched '{target}' to '{matched_key}'")
            return self._open_app(matched_key, cmd)
        
        app_list = ", ".join(sorted(self._apps.keys()))
        return f"I couldn't find an app called '{target}'. Available apps: {app_list}"
    
    def _open_app(self, name: str, cmd: str) -> str:
        try:
            if cmd == "chrome":
                subprocess.Popen(["cmd", "/c", "start", "", "chrome", "--new-window"])
            elif cmd == "msedge":
                subprocess.Popen(["cmd", "/c", "start", "", "msedge"])
            elif cmd == "code":
                subprocess.Popen(["code"])
            elif cmd.startswith("ms-settings"):
                subprocess.Popen(["cmd", "/c", "start", "", cmd])
            else:
                subprocess.Popen(cmd)
            logger.info(f"Opened app: {name}")
            return f"Opening {name}"
        except Exception as e:
            logger.error(f"Failed to open {name}: {e}")
            return f"Failed to open {name}"


class SearchHandler(IntentHandler):
    """Handle web search intents."""
    
    def __init__(self):
        super().__init__("search", ["search", "find", "look up"])
    
    def handle(self, text: str) -> Optional[str]:
        query = text.lower()
        for kw in ["search for", "search", "find", "look up"]:
            query = query.replace(kw, "").strip()
        
        if not query:
            return None
        
        search_url = get_config().actions.get("web_search_url", "https://google.com/search?q=")
        webbrowser.open(f"{search_url}{query}")
        logger.info(f"Searching for: {query}")
        return f"Searching for {query}"


class ClipboardHandler(IntentHandler):
    """Handle clipboard read/write intents."""
    
    def __init__(self):
        super().__init__("clipboard", ["clipboard", "copy", "paste"])
    
    def handle(self, text: str) -> Optional[str]:
        text_lower = text.lower()
        
        if any(k in text_lower for k in ["read clipboard", "what's on clipboard", "clipboard content", "copy from clipboard"]):
            return self._read_clipboard()
        elif any(k in text_lower for k in ["copy to clipboard", "put in clipboard", "save to clipboard"]):
            return self._write_clipboard(text)
        
        return None
    
    def _read_clipboard(self) -> str:
        try:
            import pyperclip
            content = pyperclip.paste()
            if not content:
                return "Clipboard is empty"
            preview = content[:100] + "..." if len(content) > 100 else content
            logger.info("Clipboard read successfully")
            return f"Clipboard contains: {preview}"
        except Exception as e:
            logger.error(f"Clipboard read failed: {e}")
            return "Failed to read clipboard"
    
    def _write_clipboard(self, text: str) -> str:
        try:
            import pyperclip
            for kw in ["copy to clipboard", "put in clipboard", "save to clipboard", "copy"]:
                text = re.sub(kw, "", text, flags=re.IGNORECASE).strip()
            if text:
                pyperclip.copy(text)
                logger.info(f"Copied to clipboard: {text[:50]}")
                return f"Copied to clipboard: {text[:50]}"
            return "Nothing to copy"
        except Exception as e:
            logger.error(f"Clipboard write failed: {e}")
            return "Failed to copy to clipboard"


class LockScreenHandler(IntentHandler):
    """Handle lock screen intents."""
    
    def __init__(self):
        super().__init__("lock_screen", ["lock screen", "lock pc", "lock computer"])
    
    def handle(self, text: str) -> Optional[str]:
        if "lock" not in text.lower():
            return None
        return self._lock_screen()
    
    def _lock_screen(self) -> str:
        try:
            import ctypes
            ctypes.windll.user32.LockWorkStation()
            logger.info("Screen locked")
            return "Screen locked"
        except Exception as e:
            logger.error(f"Lock screen failed: {e}")
            return "Failed to lock screen"


class FileSearchHandler(IntentHandler):
    """Handle file search intents."""
    
    def __init__(self):
        super().__init__("file_search", ["find file", "search file", "where is", "locate file", "search for file"])
    
    def handle(self, text: str) -> Optional[str]:
        text_lower = text.lower()
        
        for kw in ["find file", "search file", "where is", "locate file", "search for file"]:
            if kw in text_lower:
                filename = text_lower.replace(kw, "").strip()
                if filename:
                    return self._search_file(filename)
                break
        
        return None
    
    def _search_file(self, filename: str) -> str:
        import os
        import threading
        import queue
        
        config = get_config().actions
        search_roots = config.get("file_search_roots", ["C:\\Users\\DELL"])
        max_results = config.get("file_search_max_results", 20)
        timeout = config.get("file_search_timeout_seconds", 30)
        
        results = []
        result_queue = queue.Queue()
        stop_event = threading.Event()
        
        def search_directory(root: str) -> None:
            if stop_event.is_set():
                return
            try:
                for dirpath, dirnames, filenames in os.walk(root):
                    if stop_event.is_set():
                        return
                    for f in filenames:
                        if stop_event.is_set():
                            return
                        if filename.lower() in f.lower():
                            full_path = os.path.join(dirpath, f)
                            try:
                                size = os.path.getsize(full_path)
                                result_queue.put((full_path, size))
                            except OSError:
                                pass
                            if result_queue.qsize() >= max_results:
                                stop_event.set()
                                return
            except (PermissionError, OSError):
                pass
        
        threads = []
        for root in search_roots:
            if os.path.exists(root):
                t = threading.Thread(target=search_directory, args=(root,))
                t.start()
                threads.append(t)
        
        def timeout_thread():
            time.sleep(timeout)
            stop_event.set()
        
        timer = threading.Thread(target=timeout_thread)
        timer.start()
        
        for t in threads:
            t.join(timeout=timeout + 1)
        
        while not result_queue.empty():
            results.append(result_queue.get())
        
        if results:
            results.sort(key=lambda x: x[1])
            result_list = "\n".join([f"{path} ({size} bytes)" for path, size in results[:5]])
            logger.info(f"File search found {len(results)} results for {filename}")
            return f"Found {len(results)} files matching '{filename}':\n{result_list}"
        else:
            logger.info(f"File search found no results for {filename}")
            return f"No files found matching '{filename}'"


class WeatherHandler(IntentHandler):
    """Handle weather query intents."""
    
    def __init__(self):
        super().__init__("weather", ["weather", "temperature", "forecast"])
    
    def handle(self, text: str) -> Optional[str]:
        text_lower = text.lower()
        if not any(k in text_lower for k in ["weather", "temperature", "forecast"]):
            return None
        return self._get_weather(text)
    
    def _get_weather(self, text: str) -> str:
        try:
            import urllib.request
            import urllib.error
            
            config = get_config().actions
            api_key = config.get("weather_api_key", "")
            city = config.get("weather_default_city", "New York")
            units = config.get("weather_units", "metric")
            
            for kw in ["in", "at", "for"]:
                if kw in text.lower():
                    parts = text.lower().split(kw)
                    if len(parts) > 1:
                        potential_city = parts[1].strip().split()[0].title()
                        if potential_city and len(potential_city) > 1:
                            city = potential_city
            
            if not api_key:
                return "Weather API key not configured. Please set weather_api_key in config.json"
            
            url = f"https://api.openweathermap.org/data/2.5/weather?q={city}&appid={api_key}&units={units}"
            
            with urllib.request.urlopen(url, timeout=10) as response:
                data = json.loads(response.read().decode())
            
            temp = data["main"]["temp"]
            condition = data["weather"][0]["description"].title()
            humidity = data["main"]["humidity"]
            
            unit_str = "C" if units == "metric" else "F"
            logger.info(f"Weather query for {city}: {temp}{unit_str}, {condition}")
            return f"Weather in {city}: {temp}{unit_str}, {condition}, humidity {humidity}%"
        except urllib.error.HTTPError:
            return "Weather API error. Check your API key."
        except Exception as e:
            logger.error(f"Weather query failed: {e}")
            return "Failed to get weather information"


class ReminderHandler:
    """Handle reminder intents with improved parsing."""
    
    MINUTES_PATTERNS = [
        r"remind me in (\d+) minutes?",
        r"remind me to (.+?) in (\d+) minutes?",
        r"set a reminder to (.+?) in (\d+) minutes?",
        r"set a reminder in (\d+) minutes?",
        r"reminder to (.+?) in (\d+) minutes?",
        r"reminder in (\d+) minutes?",
    ]
    
    HOURS_PATTERNS = [
        r"remind me in (\d+) hours?",
        r"remind me to (.+?) in (\d+) hours?",
        r"set a reminder to (.+?) in (\d+) hours?",
        r"set a reminder in (\d+) hours?",
    ]
    
    HOURS_MINUTES_PATTERNS = [
        r"remind me in (\d+) hour(?:s)?\s+and\s+(\d+)\s+minutes?",
        r"remind me to (.+?) in (\d+) hour(?:s)?\s+and\s+(\d+)\s+minutes?",
        r"set a reminder to (.+?) in (\d+) hour(?:s)?\s+and\s+(\d+)\s+minutes?",
    ]
    
    SECONDS_PATTERNS = [
        r"remind me in (\d+) seconds?",
        r"remind me to (.+?) in (\d+) seconds?",
        r"set a reminder to (.+?) in (\d+) seconds?",
    ]
    
    AT_TIME_PATTERNS = [
        r"remind me to (.+?) at (.+)$",
        r"set a reminder to (.+?) at (.+)$",
        r"set reminder for (.+?) at (.+)$",
        r"tomorrow at (.+)$",
    ]
    
    NEXT_WEEKDAY_PATTERNS = [
        r"next\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\s+at\s+(.+)$",
    ]
    
    def __init__(self):
        self._confirm_tts = True
    
    def match(self, text: str) -> bool:
        text_lower = text.lower()
        return any(p in text_lower for p in ["remind", "reminder"])
    
    def handle(self, text: str) -> Optional[str]:
        text_lower = text.lower()
        
        for pattern in self.SECONDS_PATTERNS:
            match = re.search(pattern, text_lower)
            if match:
                groups = match.groups()
                if len(groups) == 2:
                    reminder_text = groups[0].strip()
                    seconds = int(groups[1])
                else:
                    reminder_text = "this"
                    seconds = int(groups[0])
                result = _create_reminder(reminder_text, seconds=seconds)
                if result and result.startswith("OK"):
                    return result
                elif result:
                    return result
        
        for pattern in self.HOURS_MINUTES_PATTERNS:
            match = re.search(pattern, text_lower)
            if match:
                groups = match.groups()
                if len(groups) == 3:
                    reminder_text = groups[0].strip()
                    hours = int(groups[1])
                    minutes = int(groups[2])
                else:
                    continue
                result = _create_reminder(reminder_text, hours=hours, minutes=minutes)
                if result and result.startswith("OK"):
                    return result
                elif result:
                    return result
        
        for pattern in self.HOURS_PATTERNS:
            match = re.search(pattern, text_lower)
            if match:
                groups = match.groups()
                if len(groups) == 2:
                    reminder_text = groups[0].strip()
                    hours = int(groups[1])
                else:
                    reminder_text = "this"
                    hours = int(groups[0])
                result = _create_reminder(reminder_text, hours=hours)
                if result and result.startswith("OK"):
                    return result
                elif result:
                    return result
        
        for pattern in self.MINUTES_PATTERNS:
            match = re.search(pattern, text_lower)
            if match:
                groups = match.groups()
                
                if len(groups) == 2:
                    reminder_text = groups[0].strip()
                    minutes = int(groups[1])
                elif len(groups) == 1:
                    reminder_text = "this"
                    minutes = int(groups[0])
                else:
                    continue
                
                result = _create_reminder(reminder_text, minutes=minutes)
                if result and result.startswith("OK"):
                    return result
                elif result:
                    return result
        
        for pattern in self.NEXT_WEEKDAY_PATTERNS:
            match = re.search(pattern, text_lower)
            if match:
                groups = match.groups()
                weekday = groups[0].strip()
                at_time = groups[1].strip()
                result = _create_reminder("this", at_time=f"next {weekday} at {at_time}")
                if result and result.startswith("OK"):
                    return result
                elif result:
                    return result
        
        for pattern in self.AT_TIME_PATTERNS:
            match = re.search(pattern, text_lower)
            if match:
                groups = match.groups()
                if pattern.startswith(r"tomorrow"):
                    at_time = groups[0].strip()
                    reminder_text = "this"
                else:
                    reminder_text = groups[0].strip()
                    at_time = groups[1].strip()
                
                result = _create_reminder(reminder_text, at_time=at_time)
                if result and result.startswith("OK"):
                    return result
                elif result:
                    return result
        
        return "I didn't understand the reminder. Try 'remind me in 10 minutes' or 'remind me at 5 pm'"
    
    def set_confirm_tts(self, value: bool) -> None:
        self._confirm_tts = value


def _create_reminder(text: str, minutes: Optional[int] = None, hours: Optional[int] = None, 
                    seconds: Optional[int] = None, at_time: Optional[str] = None) -> Optional[str]:
    """
    Create a reminder with improved parsing.
    
    Args:
        text: Reminder text.
        minutes: Minutes from now.
        hours: Hours from now.
        seconds: Seconds from now.
        at_time: Specific time string.
    
    Returns:
        Confirmation message starting with "OK" or error message.
    """
    if not text or not text.strip():
        text = "this"
    
    reminder_time: Optional[datetime.datetime] = None
    reminder_id = f"reminder_{int(time.time())}"
    
    now = datetime.datetime.now()
    
    if seconds is not None and seconds > 0:
        reminder_time = now + datetime.timedelta(seconds=seconds)
    elif hours is not None and hours > 0:
        total_minutes = hours * 60 + (minutes or 0)
        reminder_time = now + datetime.timedelta(minutes=total_minutes)
    elif minutes is not None and minutes > 0:
        reminder_time = now + datetime.timedelta(minutes=minutes)
    elif at_time:
        reminder_time = _parse_time_string(at_time)
        if reminder_time is None:
            return f"Sorry, I couldn't understand the time '{at_time}'. Try formats like '5 pm', '14:30', or '5:30 pm'"
    else:
        return "Please specify when to remind you. Try 'remind me in 10 minutes' or 'remind me at 5 pm'"
    
    if reminder_time is None:
        return "Sorry, I couldn't set the reminder. Please try again."
    
    reminder = {
        "id": reminder_id,
        "text": text,
        "time": reminder_time.isoformat(),
        "triggered": False,
    }
    
    with _reminders_lock:
        _reminders.append(reminder)
    
    _save_reminders()
    
    time_str = reminder_time.strftime("%#I:%M %p") if os.name == 'nt' else reminder_time.strftime("%-I:%M %p")
    
    if seconds is not None and seconds > 0:
        confirmation = f"OK, I'll remind you about '{text}' in {seconds} seconds"
    elif hours is not None and hours > 0:
        if minutes and minutes > 0:
            confirmation = f"OK, I'll remind you about '{text}' in {hours} hours and {minutes} minutes"
        else:
            confirmation = f"OK, I'll remind you about '{text}' in {hours} hours"
    elif minutes is not None:
        confirmation = f"OK, I'll remind you about '{text}' in {minutes} minutes"
    else:
        confirmation = f"OK, I'll remind you about '{text}' at {time_str}"
    
    logger.info(f"Reminder set: {confirmation}")
    return f"OK. {confirmation}"


def _parse_time_string(time_str: str, for_date: Optional[datetime.datetime] = None) -> Optional[datetime.datetime]:
    """
    Parse various time string formats into datetime objects.
    
    Args:
        time_str: Time string to parse (e.g., "5 pm", "tomorrow at 9am").
        for_date: Reference date for relative parsing. Defaults to now.
    
    Returns:
        datetime object if parse successful, None if parsing fails.
    
    Supported formats:
    - "5 pm", "5PM", "5:30 pm", "5:30PM"
    - "14:30", "14:30:00"
    - "noon", "midnight"
    - "tomorrow at 9am" (uses for_date + 1 day)
    - "next monday at 3pm" (finds next occurrence of weekday)
    
    Note:
        Times in the past are automatically adjusted to the next occurrence
        (e.g., "5 pm" at 6 pm returns tomorrow's 5 pm).
    """
    if not time_str:
        return None
    
    now = for_date if for_date else datetime.datetime.now()
    time_str = time_str.strip().lower()
    
    tomorrow_match = re.match(r"tomorrow\s+at\s+(.+)", time_str)
    if tomorrow_match:
        tomorrow_date = now + datetime.timedelta(days=1)
        return _parse_time_string(tomorrow_match.group(1), tomorrow_date)
    
    next_weekday_match = re.match(r"next\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\s+at\s+(.+)", time_str)
    if next_weekday_match:
        weekday_name = next_weekday_match.group(1)
        time_part = next_weekday_match.group(2)
        weekday_map = {
            "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6
        }
        target_weekday = weekday_map.get(weekday_name)
        if target_weekday is not None:
            days_ahead = target_weekday - now.weekday()
            if days_ahead <= 0:
                days_ahead += 7
            next_date = now + datetime.timedelta(days=days_ahead)
            return _parse_time_string(time_part, next_date)
    
    if time_str in ["noon", "midday"]:
        return now.replace(hour=12, minute=0, second=0, microsecond=0)
    
    if time_str == "midnight":
        target = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if target <= now:
            target += datetime.timedelta(days=1)
        return target
    
    match = re.match(r"(\d{1,2})(?::(\d{2}))?(?::(\d{2}))?\s*(am|pm)?", time_str)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2)) if match.group(2) else 0
        second = int(match.group(3)) if match.group(3) else 0
        ampm = match.group(4)
        
        if ampm == "pm" and hour != 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        
        target = now.replace(hour=hour, minute=minute, second=second, microsecond=0)
        
        if target <= now:
            target += datetime.timedelta(days=1)
        
        return target
    
    return None


def _save_reminders() -> None:
    """
    Save reminders to file atomically using temp file + os.replace.
    
    Writes to a temporary file first, then atomically replaces the target file.
    This prevents corruption if the process is killed mid-write.
    
    Returns:
        None. Errors are logged but not raised.
    
    Note:
        Uses _reminders_lock to prevent concurrent writes.
    """
    global _reminders
    try:
        with _reminders_lock:
            path = get_config().reminders.get("storage_path", "reminders.json")
            temp_path = path + ".tmp"
            
            with open(temp_path, "w") as f:
                json.dump(_reminders, f, indent=2)
            
            os.replace(temp_path, path)
    except Exception as e:
        logger.error(f"Failed to save reminders: {e}")


def _check_reminders() -> None:
    """
    Background thread to check and trigger reminders.
    
    Runs in an infinite loop, checking for due reminders every
    check_interval_seconds (from config). Triggers notifications
    via plyer (if available) and TTS.
    
    Returns:
        Never returns. Runs until process is killed.
    
    Note:
        Must be started as a daemon thread to allow clean exit.
        Uses _reminders_lock to safely access the reminders list.
    """
    global _reminders
    
    while True:
        try:
            now = datetime.datetime.now()
            with _reminders_lock:
                reminders_to_check = list(_reminders)
            
            for reminder in reminders_to_check:
                if reminder.get("triggered"):
                    continue
                
                try:
                    reminder_time = datetime.datetime.fromisoformat(reminder["time"])
                    if now >= reminder_time:
                        _trigger_reminder(reminder)
                        with _reminders_lock:
                            reminder["triggered"] = True
                except (ValueError, KeyError) as e:
                    logger.error(f"Invalid reminder data: {e}")
                    with _reminders_lock:
                        reminder["triggered"] = True
            
            with _reminders_lock:
                _reminders = [r for r in _reminders if not r.get("triggered")]
            
            if _reminders:
                _save_reminders()
        
        except Exception as e:
            logger.error(f"Reminder check error: {e}")
        
        check_interval = get_config().reminders.get("check_interval_seconds", 30)
        time.sleep(check_interval)


def _trigger_reminder(reminder: Dict[str, Any]) -> None:
    """Trigger a reminder notification."""
    logger.info(f"Reminder triggered: {reminder['text']}")
    
    try:
        from plyer import notification
        timeout = get_config().reminders.get("notification_timeout", 10)
        notification.notify(
            title="Voice Assistant Reminder",
            message=reminder["text"],
            timeout=timeout,
        )
    except ImportError:
        logger.warning("plyer not installed for desktop notifications")
    except Exception as e:
        logger.error(f"Desktop notification failed: {e}")
    
    try:
        import tts
        tts.speak(f"Reminder: {reminder['text']}")
    except Exception as e:
        logger.error(f"TTS reminder notification failed: {e}")


def start_reminder_checker() -> None:
    """Start the background reminder checker thread."""
    global _reminder_check_thread
    
    if _reminder_check_thread is not None and _reminder_check_thread.is_alive():
        return
    
    if not get_config().reminders.get("enabled", True):
        logger.info("Reminders disabled in config")
        return
    
    _reminder_check_thread = threading.Thread(target=_check_reminders, daemon=True)
    _reminder_check_thread.start()
    logger.info("Reminder checker started")


INTENT_HANDLERS: List[object] = [
    ReminderHandler(),
    MathHandler(),
    GreetingHandler(),
    ThanksHandler(),
    GoodbyeHandler(),
    TimeQueryHandler(),
    DateQueryHandler(),
    UptimeHandler(),
    VolumeHandler(),
    VolumeGetHandler(),
    ScreenshotHandler(),
    TrashHandler(),
    SleepPCHandler(),
    SystemHandler(),
    ProcessHandler(),
    WhoAmIHandler(),
    HelpHandler(),
    FileSearchHandler(),
    SearchHandler(),
    StatsHandler(),
    ClipboardHandler(),
    LockScreenHandler(),
    WeatherHandler(),
]

OPEN_APP_HANDLER = OpenAppHandler()
MATH_HANDLER = MathHandler()
REMINDER_HANDLER = ReminderHandler()


def _keyword_fallback(text: str) -> Optional[str]:
    """
    Keyword-based intent matching dispatcher.
    
    Args:
        text: User input text.
    
    Returns:
        Response string or None to fall through to LLM.
    """
    if not text or not text.strip():
        return "I didn't hear anything. Please try again."
    
    if len(text.strip()) < 2:
        return "I didn't catch that. Could you say it again?"
    
    if REMINDER_HANDLER.match(text):
        result = REMINDER_HANDLER.handle(text)
        if result:
            return result
    
    if MATH_HANDLER.match(text):
        result = MATH_HANDLER.handle(text)
        if result:
            return result
    
    for handler in INTENT_HANDLERS:
        if handler.match(text):
            result = handler.handle(text)
            if result:
                return result
    
    if OPEN_APP_HANDLER.match(text):
        result = OPEN_APP_HANDLER.handle(text)
        if result:
            return result
    
    return None


def _parse_llm_json(raw: str) -> Optional[Dict[str, Any]]:
    """
    Safely parse JSON from LLM output, handling markdown fences and partial JSON.
    
    Args:
        raw: Raw string output from the LLM.
    
    Returns:
        Parsed dict with keys 'intent', 'parameters', 'response_text', or None.
    """
    text = raw.strip()
    
    if text.startswith("```"):
        lines = text.split("\n")
        fenced = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(fenced).strip()
    
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start:end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    
    logger.debug(f"Failed to parse LLM JSON: {raw[:200]}")
    return None


def _call_ollama(prompt: str) -> Optional[str]:
    """
    Call Ollama LLM for natural language processing with structured JSON output.
    
    Args:
        prompt: User input text.
    
    Returns:
        LLM response text or None on error.
    """
    nlu_config = get_config().nlu
    
    if not nlu_config.get("use_ollama", False):
        return None
    
    model = nlu_config.get("ollama_model", "llama3.2")
    
    try:
        import ollama
        
        system_prompt = """You are a helpful PC voice assistant for Windows. You can control the PC via voice.

You MUST respond with a JSON object containing these keys:
- "intent": The detected intent (e.g. "open_app", "time_query", "screenshot", "volume_up", "volume_down", "search", "reminder", "shutdown", "restart", "sleep", "lock_screen", "greeting", "goodbye", "general", etc.)
- "parameters": An object with any relevant parameters (e.g. {"app_name": "notepad"}, {"query": "python tutorials"}, {"minutes": 5, "text": "meeting"}, {})
- "response_text": A short conversational response to speak to the user (1-2 sentences)

Available intents: open_app, time_query, date_query, screenshot, volume_up, volume_down, mute, unmute, search, reminder, shutdown, restart, sleep, lock_screen, trash, processes, greeting, goodbye, thanks, weather, file_search, clipboard_read, clipboard_write, general

Examples:
User: "open notepad" -> {"intent": "open_app", "parameters": {"app_name": "notepad"}, "response_text": "Opening Notepad."}
User: "what time is it" -> {"intent": "time_query", "parameters": {}, "response_text": "The current time is shown on your screen."}
User: "take a screenshot" -> {"intent": "screenshot", "parameters": {}, "response_text": "Taking a screenshot now."}
User: "set a reminder for 5 minutes to check the oven" -> {"intent": "reminder", "parameters": {"minutes": 5, "text": "check the oven"}, "response_text": "I'll remind you in 5 minutes to check the oven."}
User: "how are you doing today" -> {"intent": "general", "parameters": {}, "response_text": "I'm doing great, thanks for asking! How can I help you?"}

Respond ONLY with valid JSON. No extra text."""

        messages = [{"role": "system", "content": system_prompt}]
        
        max_history = nlu_config.get("max_history", 10)
        for msg in _conversation_history[-max_history:]:
            messages.append(msg)
        
        messages.append({"role": "user", "content": prompt})
        
        response = ollama.chat(model, messages=messages)
        raw_content = response["message"]["content"]
        
        parsed = _parse_llm_json(raw_content)
        
        if parsed:
            intent = parsed.get("intent", "general")
            parameters = parsed.get("parameters", {})
            response_text = parsed.get("response_text", "")
            
            if response_text:
                logger.debug(f"Ollama intent={intent}, params={parameters}")
                return response_text
            else:
                logger.debug("Ollama returned no response_text")
                return None
        else:
            logger.debug("Ollama returned non-JSON, using raw response")
            return raw_content.strip() if raw_content else None
    
    except ImportError:
        logger.debug("ollama package not installed")
        return None
    except Exception as e:
        logger.debug(f"Ollama not available: {e}")
        return None


def handle_command(text: str) -> str:
    """
    Handle user command with intent dispatcher and LLM fallback.
    
    Main entry point for NLU processing. Tries keyword-based intent
    matching first, then falls back to Ollama LLM if enabled,
    and finally returns the configured unknown_intent_response.
    
    Args:
        text: User input text (typically from ASR transcription).
    
    Returns:
        Response string. Never returns None or empty string.
    
    Fallback behavior:
        1. Try keyword-based intent matching (_keyword_fallback)
        2. If no match and Ollama enabled: try _call_ollama
        3. Return unknown_intent_response from config (or default message)
    
    Note:
        Adds all inputs/outputs to conversation history.
    """
    global _conversation_history
    
    nlu_config = get_config().nlu
    max_history = nlu_config.get("max_history", 10)
    
    _conversation_history.append({"role": "user", "content": text})
    
    result = _keyword_fallback(text)
    
    if result:
        _conversation_history.append({"role": "assistant", "content": result})
        if len(_conversation_history) > max_history * 2:
            _conversation_history = _conversation_history[-max_history * 2:]
        return result
    
    if nlu_config.get("use_ollama", False):
        llm_response = _call_ollama(text)
        if llm_response:
            _conversation_history.append({"role": "assistant", "content": llm_response})
            if len(_conversation_history) > max_history * 2:
                _conversation_history = _conversation_history[-max_history * 2:]
            return llm_response
    
    fallback = nlu_config.get(
        "unknown_intent_response",
        "Sorry, I didn't understand that. I can help with: opening apps, setting reminders, controlling volume, searching the web, and telling the time."
    )
    _conversation_history.append({"role": "assistant", "content": fallback})
    if len(_conversation_history) > max_history * 2:
        _conversation_history = _conversation_history[-max_history * 2:]
    return fallback


def process_input(text: str) -> str:
    """
    Process user input and return response.
    
    Args:
        text: User input text.
    
    Returns:
        Response string.
    """
    return handle_command(text)


def clear_history() -> str:
    """Clear conversation history."""
    global _conversation_history
    _conversation_history = []
    logger.info("Conversation history cleared")
    return "Conversation history cleared"


def get_pending_reminders() -> List[Dict[str, Any]]:
    """Get list of pending reminders."""
    with _reminders_lock:
        return [r for r in _reminders if not r.get("triggered")]


def handle_confirmation(text: str) -> Optional[str]:
    """
    Handle confirmation responses (yes/no) for destructive actions.
    
    Args:
        text: User response to confirmation.
    
    Returns:
        Action result or None if not a confirmation.
    """
    text_lower = text.lower().strip()
    
    if text_lower in ["yes", "yeah", "yep", "confirm", "do it", "go ahead", "sure", "ok"]:
        return "_CONFIRMED"
    elif text_lower in ["no", "nope", "cancel", "don't", "stop"]:
        return "_CANCELLED"
    
    return None


def execute_confirmed_action(action: str) -> str:
    """
    Execute a previously confirmed destructive action.
    
    Args:
        action: The action type (shutdown, restart, empty_trash).
    
    Returns:
        Result message.
    """
    if action == "CONFIRM_SHUTDOWN":
        try:
            subprocess.run(["shutdown", "/s", "/t", "0"])
            logger.info("Shutting down PC")
            return "Shutting down PC..."
        except Exception as e:
            logger.error(f"Shutdown failed: {e}")
            return "Failed to shutdown"
    
    elif action == "CONFIRM_RESTART":
        try:
            subprocess.run(["shutdown", "/r", "/t", "0"])
            logger.info("Restarting PC")
            return "Restarting PC..."
        except Exception as e:
            logger.error(f"Restart failed: {e}")
            return "Failed to restart"
    
    elif action == "CONFIRM_EMPTY_TRASH":
        try:
            subprocess.run(
                ["powershell", "-Command", "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"],
                capture_output=True, timeout=30
            )
            logger.info("Recycle bin emptied")
            return "Recycle bin emptied"
        except Exception as e:
            logger.error(f"Empty trash failed: {e}")
            return "Failed to empty recycle bin"
    
    return "Unknown action"


def is_confirmation_required(response: str) -> bool:
    """Check if response indicates a confirmation is required."""
    return response in ["CONFIRM_SHUTDOWN", "CONFIRM_RESTART", "CONFIRM_EMPTY_TRASH"]


def get_confirmation_message(action: str) -> str:
    """Get the confirmation prompt message for an action."""
    messages = {
        "CONFIRM_SHUTDOWN": "Are you sure you want to shut down? Say yes or no.",
        "CONFIRM_RESTART": "Are you sure you want to restart? Say yes or no.",
        "CONFIRM_EMPTY_TRASH": "Are you sure you want to empty the recycle bin? This cannot be undone. Say yes or no.",
    }
    return messages.get(action, "Please confirm.")
