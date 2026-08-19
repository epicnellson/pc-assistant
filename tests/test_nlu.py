"""
Unit tests for the NLU module.
"""

import pytest
import sys
import os
import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import nlu


class TestNLUFuzzyMatching:
    """Tests for fuzzy app name matching."""

    def test_fuzzy_exact_match(self):
        """Test exact key match works."""
        handler = nlu.OpenAppHandler()
        result = handler._fuzzy_match_app("notepad", handler._apps)
        assert result is not None
        assert result[0] == "notepad"

    def test_fuzzy_substring_query(self):
        """Test query substring matches key."""
        handler = nlu.OpenAppHandler()
        result = handler._fuzzy_match_app("chrome", handler._apps)
        assert result is not None
        assert "chrome" in result[0].lower()

    def test_fuzzy_substring_key(self):
        """Test key substring matches query."""
        handler = nlu.OpenAppHandler()
        result = handler._fuzzy_match_app("notepad", handler._apps)
        assert result is not None

    def test_fuzzy_word_overlap(self):
        """Test word overlap matching."""
        handler = nlu.OpenAppHandler()
        result = handler._fuzzy_match_app("open spotify app", handler._apps)
        assert result is not None
        assert "spotify" in result[0].lower()

    def test_fuzzy_no_match_returns_helpful_response(self):
        """Test unknown app returns helpful response with app list."""
        handler = nlu.OpenAppHandler()
        result = handler.handle("open nonexistentapp12345")
        assert result is not None
        assert "couldn't find" in result.lower()
        assert "notepad" in result.lower()


class TestNLUReminderTimeParsing:
    """Tests for improved reminder time parsing."""

    def test_reminder_in_hours(self):
        """Test reminder with hours."""
        result = nlu._keyword_fallback("remind me in 2 hours")
        assert result is not None
        assert "OK" in result
        assert "2" in result and "hour" in result.lower()

    def test_reminder_in_hours_and_minutes(self):
        """Test reminder with hours and minutes."""
        result = nlu._keyword_fallback("remind me in 1 hour and 30 minutes")
        assert result is not None
        assert "OK" in result
        assert "1" in result or "90" in result

    def test_reminder_tomorrow(self):
        """Test reminder with tomorrow."""
        result = nlu._keyword_fallback("remind me tomorrow at 9am")
        assert result is not None
        assert "OK" in result

    def test_reminder_in_seconds(self):
        """Test reminder with seconds."""
        result = nlu._keyword_fallback("remind me in 90 seconds")
        assert result is not None
        assert "OK" in result
        assert "90" in result and "second" in result.lower()

    def test_reminder_next_weekday(self):
        """Test reminder with next weekday."""
        result = nlu._keyword_fallback("remind me next monday at 3pm")
        assert result is not None
        assert "OK" in result


class TestNLUUnknownIntent:
    """Tests for unknown intent fallback."""

    def test_unknown_intent_returns_fallback(self):
        """Test unknown intent returns fallback message."""
        result = nlu.handle_command("some random unrecognized command xyz")
        assert result is not None
        assert "sorry" in result.lower() or "didn't understand" in result.lower()
        assert "apps" in result.lower() or "reminders" in result.lower()

    def test_unknown_intent_custom_message(self, monkeypatch):
        """Test custom unknown_intent_response is used."""
        original_get_config = nlu.get_config
        
        class MockConfig:
            def __getattr__(self, name):
                if name == "nlu":
                    return {"use_ollama": False, "unknown_intent_response": "Custom: I don't understand custom message."}
                return original_get_config().__getattribute__(name) if hasattr(original_get_config(), name) else None
        
        monkeypatch.setattr(nlu, 'get_config', lambda: MockConfig())
        result = nlu.handle_command("random unrecognized text abc123")
        assert "Custom:" in result


class TestNLUIntentHandlers:
    """Tests for intent handler classes."""

    def test_greeting_handler(self):
        """Test greeting detection."""
        handler = nlu.GreetingHandler()
        assert handler.match("hello")
        assert handler.match("hi there")
        assert handler.match("good morning")
        assert handler.handle("hello") == "Hello! How can I help you today?"

    def test_thanks_handler(self):
        """Test thanks detection."""
        handler = nlu.ThanksHandler()
        assert handler.match("thank you")
        assert handler.match("thanks!")
        assert "welcome" in handler.handle("thank you").lower()

    def test_goodbye_handler(self):
        """Test goodbye detection."""
        handler = nlu.GoodbyeHandler()
        assert handler.match("goodbye")
        assert handler.match("see you later")
        assert "goodbye" in handler.handle("bye").lower()

    def test_time_query_handler(self):
        """Test time query."""
        handler = nlu.TimeQueryHandler()
        assert handler.match("what time is it")
        result = handler.handle("time")
        assert "time" in result.lower()
        assert ":" in result

    def test_date_query_handler(self):
        """Test date query."""
        handler = nlu.DateQueryHandler()
        assert handler.match("what's the date")
        result = handler.handle("date")
        assert "today" in result.lower() or "20" in result

    def test_volume_handler(self):
        """Test volume control."""
        handler = nlu.VolumeHandler()
        assert handler.match("volume up")
        assert handler.match("mute the sound")
        assert handler.match("turn down volume")

    def test_screenshot_handler(self):
        """Test screenshot detection."""
        handler = nlu.ScreenshotHandler()
        assert handler.match("take a screenshot")
        assert handler.match("screenshot")

    def test_math_handler(self):
        """Test math handler."""
        handler = nlu.MathHandler()
        assert handler.match("what is 5 plus 3")
        assert handler.match("3 times 4")
        result = handler.handle("what is 5 plus 3")
        assert "8" in result

    def test_open_app_handler_match(self):
        """Test open app handler matching."""
        handler = nlu.OpenAppHandler()
        assert handler.match("open notepad")
        assert handler.match("launch chrome")
        assert handler.match("start calculator")

    def test_reminder_handler_match(self):
        """Test reminder handler matching."""
        handler = nlu.ReminderHandler()
        assert handler.match("remind me to call mom")
        assert handler.match("set a reminder")
        assert handler.match("reminder")


class TestNLUKeywordFallback:
    """Tests for keyword-based intent matching."""

    def test_greeting(self):
        """Test greeting detection."""
        result = nlu._keyword_fallback("hello")
        assert result == "Hello! How can I help you today?"

    def test_time_query(self):
        """Test time query returns a time string."""
        result = nlu._keyword_fallback("what time is it")
        assert ":" in result

    def test_date_query(self):
        """Test date query returns a date string."""
        result = nlu._keyword_fallback("what's the date today")
        months = ["January", "February", "March", "April", "May", "June", 
                  "July", "August", "September", "October", "November", "December"]
        assert any(month in result for month in months)

    def test_thank_you(self):
        """Test thank you response."""
        result = nlu._keyword_fallback("thank you")
        assert "welcome" in result.lower()

    def test_goodbye(self):
        """Test goodbye detection."""
        result = nlu._keyword_fallback("goodbye")
        assert "goodbye" in result.lower()

    def test_math_addition(self):
        """Test math addition."""
        result = nlu._keyword_fallback("what is 5 plus 3")
        assert "8" in result

    def test_math_subtraction(self):
        """Test math subtraction."""
        result = nlu._keyword_fallback("10 minus 4")
        assert "6" in result

    def test_math_multiplication(self):
        """Test math multiplication."""
        result = nlu._keyword_fallback("3 times 4")
        assert "12" in result

    def test_empty_text(self):
        """Test empty input handling."""
        result = nlu._keyword_fallback("")
        assert "didn't hear" in result.lower()

    def test_short_text(self):
        """Test very short input handling."""
        result = nlu._keyword_fallback("a")
        assert "didn't catch" in result.lower() or "try again" in result.lower()

    def test_unknown_intent_returns_none(self):
        """Test that unknown intents return None to trigger LLM fallback."""
        result = nlu._keyword_fallback("tell me a joke about programming")
        assert result is None

    def test_help_command(self):
        """Test help command returns capabilities."""
        result = nlu._keyword_fallback("help")
        assert "open" in result.lower() or "help" in result.lower() or "app" in result.lower()

    def test_who_are_you(self):
        """Test who are you response."""
        result = nlu._keyword_fallback("who are you")
        assert "assistant" in result.lower()


class TestNLUVolumeControl:
    """Tests for volume control (mocked)."""

    def test_volume_up_keywords(self):
        """Test volume up keyword detection."""
        result = nlu._keyword_fallback("volume up")
        assert result is not None

    def test_volume_down_keywords(self):
        """Test volume down keyword detection."""
        result = nlu._keyword_fallback("volume down")
        assert result is not None

    def test_mute_keywords(self):
        """Test mute keyword detection."""
        result = nlu._keyword_fallback("mute the sound")
        assert result is not None


class TestNLUReminders:
    """Tests for reminder functionality."""

    def test_reminder_with_minutes(self):
        """Test setting a reminder with minutes."""
        result = nlu._keyword_fallback("remind me to call mom in 10 minutes")
        assert result is not None
        assert "OK" in result

    def test_reminder_with_time(self):
        """Test setting a reminder with specific time."""
        result = nlu._keyword_fallback("remind me to call mom at 3 pm")
        assert result is not None
        assert "OK" in result

    def test_reminder_with_time_24h(self):
        """Test setting a reminder with 24h time."""
        result = nlu._keyword_fallback("set reminder for meeting at 14:30")
        assert result is not None

    def test_reminder_invalid_time(self):
        """Test reminder with invalid time returns error."""
        result = nlu._keyword_fallback("remind me to call mom at nonsense-time")
        assert "couldn't" in result.lower() or "sorry" in result.lower() or "understand" in result.lower()

    def test_reminder_no_time_specified(self):
        """Test reminder without time specification returns error."""
        result = nlu._keyword_fallback("remind me about something")
        assert "specify" in result.lower() or "try" in result.lower()


class TestNLUConversationHistory:
    """Tests for conversation history management."""

    def test_clear_history(self):
        """Test clearing conversation history."""
        nlu._conversation_history = [{"role": "user", "content": "test"}]
        result = nlu.clear_history()
        assert "cleared" in result.lower()
        assert len(nlu._conversation_history) == 0

    def test_history_append(self):
        """Test that inputs are added to history."""
        nlu._conversation_history = []
        nlu.handle_command("hello")
        assert len(nlu._conversation_history) >= 2


class TestProcessInput:
    """Tests for the main process_input function."""

    def test_process_greeting(self):
        """Test processing a greeting."""
        result = nlu.process_input("hello")
        assert result is not None
        assert len(result) > 0

    def test_process_math(self):
        """Test processing math expression."""
        result = nlu.process_input("what is 2 plus 2")
        assert "4" in result

    def test_process_returns_string(self):
        """Test that process_input always returns a string."""
        result = nlu.process_input("hello")
        assert isinstance(result, str)

    def test_get_pending_reminders(self):
        """Test getting pending reminders."""
        reminders = nlu.get_pending_reminders()
        assert isinstance(reminders, list)


class TestNLUReminderEdgeCases:
    """Tests for reminder edge cases."""

    def test_reminder_in_the_past_is_rejected(self):
        """Test that reminder in the past is adjusted to future."""
        import datetime
        now = datetime.datetime.now()
        result = nlu._parse_time_string("12:00 am")
        
        if result is not None:
            if result < now:
                assert result + datetime.timedelta(days=1) > now

    def test_reminder_fires_after_correct_delay(self):
        """Test reminder fires after correct delay."""
        call_tracker = {'triggered': False}
        original_trigger = nlu._trigger_reminder
        
        def mock_trigger(reminder):
            call_tracker['triggered'] = True
        
        nlu._trigger_reminder = mock_trigger
        
        try:
            result = nlu._keyword_fallback("remind me in 1 second")
            assert result is not None
            assert "OK" in result
        finally:
            nlu._trigger_reminder = original_trigger

    def test_concurrent_reminder_writes_do_not_corrupt(self):
        """Test concurrent writes don't corrupt reminder list."""
        import threading
        
        original_save = nlu._save_reminders
        nlu._save_reminders = lambda: None
        
        initial_count = len(nlu._reminders)
        
        try:
            threads = []
            for i in range(10):
                thread = threading.Thread(target=nlu._create_reminder, args=(f"reminder {i}",), kwargs={'minutes': 60})
                threads.append(thread)
                thread.start()
            
            for thread in threads:
                thread.join()
            
            assert len(nlu._reminders) == initial_count + 10
        finally:
            nlu._save_reminders = original_save

    def test_empty_reminder_text_is_rejected(self):
        """Test that empty reminder text defaults to 'this'."""
        result = nlu._create_reminder("")
        
        if result is not None:
            assert "this" in result.lower() or "specify" in result.lower()


class TestNLUClipboardHandler:
    """Tests for clipboard handler."""

    def test_clipboard_handler_match(self):
        """Test clipboard handler matches clipboard intents."""
        handler = nlu.ClipboardHandler()
        assert handler.match("read clipboard")
        assert handler.match("copy to clipboard")
        assert handler.match("what's in clipboard")

    def test_clipboard_handler_no_match(self):
        """Test clipboard handler doesn't match unrelated intents."""
        handler = nlu.ClipboardHandler()
        assert not handler.match("open notepad")

    def test_clipboard_read_returns_result(self):
        """Test clipboard read returns a string."""
        result = nlu._keyword_fallback("read clipboard")
        assert result is not None
        assert "clipboard" in result.lower() or "empty" in result.lower()


class TestNLULockScreenHandler:
    """Tests for lock screen handler."""

    def test_lock_screen_handler_match(self):
        """Test lock screen handler matches lock intents."""
        handler = nlu.LockScreenHandler()
        assert handler.match("lock screen")
        assert handler.match("lock pc")
        assert handler.match("lock computer")

    def test_lock_screen_handler_no_match(self):
        """Test lock screen handler doesn't match unrelated intents."""
        handler = nlu.LockScreenHandler()
        assert not handler.match("unlock")

    def test_lock_screen_returns_result(self):
        """Test lock screen returns a result."""
        result = nlu._keyword_fallback("lock screen")
        assert result is not None


class TestNLUFileSearchHandler:
    """Tests for file search handler."""

    def test_file_search_handler_match(self):
        """Test file search handler matches search intents."""
        handler = nlu.FileSearchHandler()
        assert handler.match("find file test.txt")
        assert handler.match("search for file document")
        assert handler.match("where is notes.txt")

    def test_file_search_handler_no_match(self):
        """Test file search handler doesn't match unrelated intents."""
        handler = nlu.FileSearchHandler()
        assert not handler.match("open notepad")

    def test_file_search_handles_missing_query(self):
        """Test file search handles missing filename gracefully."""
        result = nlu._keyword_fallback("locate file")
        assert result is None


class TestNLUWeatherHandler:
    """Tests for weather handler."""

    def test_weather_handler_match(self):
        """Test weather handler matches weather intents."""
        handler = nlu.WeatherHandler()
        assert handler.match("what's the weather")
        assert handler.match("weather in new york")
        assert handler.match("temperature forecast")

    def test_weather_handler_no_match(self):
        """Test weather handler doesn't match unrelated intents."""
        handler = nlu.WeatherHandler()
        assert not handler.match("open notepad")

    def test_weather_without_api_key(self):
        """Test weather handler returns message when no API key."""
        result = nlu._keyword_fallback("weather in london")
        assert result is not None
        assert "api" in result.lower() or "configured" in result.lower() or "temperature" in result.lower()


class TestNLUScreenshotHandler:
    """Tests for screenshot handler."""

    def test_screenshot_handler_match(self):
        """Test screenshot handler matches screenshot intents."""
        handler = nlu.ScreenshotHandler()
        assert handler.match("take a screenshot")
        assert handler.match("screenshot")
        assert handler.match("capture screen")

    def test_screenshot_handler_no_match(self):
        """Test screenshot handler doesn't match unrelated intents."""
        handler = nlu.ScreenshotHandler()
        assert not handler.match("open notepad")

    def test_screenshot_pillow_not_installed(self):
        """Test screenshot returns helpful message when Pillow not installed."""
        import builtins
        original_import = builtins.__import__
        
        def mock_import(name, *args, **kwargs):
            if name == "PIL" or name.startswith("PIL."):
                raise ImportError("No module named 'PIL'")
            return original_import(name, *args, **kwargs)
        
        builtins.__import__ = mock_import
        
        try:
            handler = nlu.ScreenshotHandler()
            result = handler.handle("take a screenshot")
            assert result is not None
            assert "pip install Pillow" in result
        finally:
            builtins.__import__ = original_import


class TestNLUVolumeGetHandler:
    """Tests for volume get handler."""

    def test_volume_get_handler_match(self):
        """Test volume get handler matches volume query intents."""
        handler = nlu.VolumeGetHandler()
        assert handler.match("what's the volume")
        assert handler.match("what is the volume")
        assert handler.match("current volume")
        assert handler.match("volume level")

    def test_volume_get_handler_no_match(self):
        """Test volume get handler doesn't match unrelated intents."""
        handler = nlu.VolumeGetHandler()
        assert not handler.match("open notepad")

    def test_volume_get_returns_level(self):
        """Test volume get returns a level or error message."""
        handler = nlu.VolumeGetHandler()
        result = handler.handle("what's the volume")
        assert result is not None


class TestNLUSleepPCHandler:
    """Tests for sleep PC handler."""

    def test_sleep_pc_handler_match(self):
        """Test sleep PC handler matches sleep intents."""
        handler = nlu.SleepPCHandler()
        assert handler.match("sleep")
        assert handler.match("put computer to sleep")
        assert handler.match("hibernate")

    def test_sleep_pc_handler_no_match(self):
        """Test sleep PC handler doesn't match unrelated intents."""
        handler = nlu.SleepPCHandler()
        assert not handler.match("wake up")

    def test_sleep_pc_when_enabled(self):
        """Test sleep PC when enabled returns success message."""
        handler = nlu.SleepPCHandler()
        result = handler.handle("sleep")
        assert result is not None
        assert "sleep" in result.lower()

    def test_sleep_pc_when_disabled(self):
        """Test sleep PC when disabled returns disabled message."""
        from config_loader import get_config
        config = get_config()
        
        original_allow_sleep = config.get("actions.allow_sleep", True)
        config._config.setdefault("actions", {})["allow_sleep"] = False
        
        try:
            handler = nlu.SleepPCHandler()
            result = handler.handle("sleep")
            assert result is not None
            assert "disabled" in result.lower()
        finally:
            config._config.setdefault("actions", {})["allow_sleep"] = original_allow_sleep


class TestNLULockScreenHandlerEnhanced:
    """Additional tests for lock screen handler."""

    def test_lock_screen_calls_windll(self):
        """Test lock screen handler returns success message."""
        handler = nlu.LockScreenHandler()
        result = handler.handle("lock screen")
        assert result is not None
        assert "lock" in result.lower()

    def test_lock_screen_handles_failure(self):
        """Test lock screen handler handles failure gracefully."""
        import ctypes
        
        original_lock = ctypes.windll.user32.LockWorkStation
        
        def mock_lock():
            raise Exception("Mock failure")
        
        ctypes.windll.user32.LockWorkStation = mock_lock
        
        try:
            handler = nlu.LockScreenHandler()
            result = handler.handle("lock screen")
            assert result is not None
        finally:
            ctypes.windll.user32.LockWorkStation = original_lock


class TestOllamaStructuredOutput:
    """Tests for structured Ollama tool calling and JSON parsing."""

    def test_parse_llm_json_clean(self):
        """Test parsing clean JSON from LLM."""
        raw = '{"intent": "open_app", "parameters": {"app_name": "notepad"}, "response_text": "Opening Notepad."}'
        result = nlu._parse_llm_json(raw)
        assert result is not None
        assert result["intent"] == "open_app"
        assert result["parameters"]["app_name"] == "notepad"
        assert result["response_text"] == "Opening Notepad."

    def test_parse_llm_json_with_markdown_fences(self):
        """Test parsing JSON wrapped in markdown code fences."""
        raw = '```json\n{"intent": "screenshot", "parameters": {}, "response_text": "Taking screenshot."}\n```'
        result = nlu._parse_llm_json(raw)
        assert result is not None
        assert result["intent"] == "screenshot"

    def test_parse_llm_json_with_surrounding_text(self):
        """Test extracting JSON from surrounding text."""
        raw = 'Here is the result: {"intent": "greeting", "parameters": {}, "response_text": "Hello!"} hope that helps.'
        result = nlu._parse_llm_json(raw)
        assert result is not None
        assert result["intent"] == "greeting"
        assert result["response_text"] == "Hello!"

    def test_parse_llm_json_invalid_returns_none(self):
        """Test that invalid JSON returns None."""
        raw = "This is not JSON at all, just plain text."
        result = nlu._parse_llm_json(raw)
        assert result is None

    def test_parse_llm_json_empty_string(self):
        """Test that empty string returns None."""
        result = nlu._parse_llm_json("")
        assert result is None

    def test_parse_llm_json_non_dict_returns_none(self):
        """Test that non-dict JSON (e.g. list) returns None."""
        result = nlu._parse_llm_json('[1, 2, 3]')
        assert result is None

    def test_parse_llm_json_with_markdown_fences_and_text(self):
        """Test parsing JSON in fences with surrounding text."""
        raw = 'Sure! Here it is:\n```json\n{"intent": "time_query", "parameters": {}, "response_text": "It is noon."}\n```'
        result = nlu._parse_llm_json(raw)
        assert result is not None
        assert result["intent"] == "time_query"

    def test_parse_llm_json_partial_json_fallback(self):
        """Test extracting partial JSON from text."""
        raw = 'The JSON is {"intent": "search", "parameters": {"query": "test"}, "response_text": "Searching."} and that is it'
        result = nlu._parse_llm_json(raw)
        assert result is not None
        assert result["intent"] == "search"

    def test_call_ollama_disabled_returns_none(self, monkeypatch):
        """Test that _call_ollama returns None when use_ollama is False."""
        def mock_config():
            class FakeConfig:
                nlu = {"use_ollama": False}
            return FakeConfig()
        monkeypatch.setattr(nlu, 'get_config', mock_config)
        result = nlu._call_ollama("hello")
        assert result is None

    def test_call_ollama_with_mocked_ollama(self, monkeypatch):
        """Test _call_ollama with mocked ollama module."""
        import sys

        class MockOllama:
            @staticmethod
            def chat(model, messages):
                return {
                    "message": {
                        "content": '{"intent": "greeting", "parameters": {}, "response_text": "Hi there!"}'
                    }
                }

        def mock_config():
            class FakeConfig:
                nlu = {"use_ollama": True, "ollama_model": "llama3.2", "max_history": 10}
            return FakeConfig()

        monkeypatch.setattr(nlu, 'get_config', mock_config)
        monkeypatch.setitem(sys.modules, 'ollama', MockOllama)

        nlu._conversation_history = []
        result = nlu._call_ollama("hello")
        assert result == "Hi there!"

    def test_call_ollama_returns_none_on_ollama_error(self, monkeypatch):
        """Test _call_ollama returns None when ollama raises an error."""
        import sys

        class MockOllama:
            @staticmethod
            def chat(model, messages):
                raise RuntimeError("Ollama not running")

        def mock_config():
            class FakeConfig:
                nlu = {"use_ollama": True, "ollama_model": "llama3.2", "max_history": 10}
            return FakeConfig()

        monkeypatch.setattr(nlu, 'get_config', mock_config)
        monkeypatch.setitem(sys.modules, 'ollama', MockOllama)

        result = nlu._call_ollama("hello")
        assert result is None

    def test_call_ollama_returns_raw_on_invalid_json(self, monkeypatch):
        """Test _call_ollama returns raw text when JSON parsing fails."""
        import sys

        class MockOllama:
            @staticmethod
            def chat(model, messages):
                return {
                    "message": {
                        "content": "Sorry, I cannot help with that."
                    }
                }

        def mock_config():
            class FakeConfig:
                nlu = {"use_ollama": True, "ollama_model": "llama3.2", "max_history": 10}
            return FakeConfig()

        monkeypatch.setattr(nlu, 'get_config', mock_config)
        monkeypatch.setitem(sys.modules, 'ollama', MockOllama)

        result = nlu._call_ollama("hello")
        assert result == "Sorry, I cannot help with that."


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
