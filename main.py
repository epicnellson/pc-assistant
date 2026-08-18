"""
Main entry point for the PC Voice Assistant.
Coordinates wake word detection, ASR, NLU, actions, and TTS.
"""

import logging
import os
import signal
import sys
import threading
import time
from typing import Optional

import logging_config
import wake_word
import asr
import nlu
import tts
import audio_feedback
import config_validator

tray = None


_running: bool = True
_use_gui: bool = False
_logger: Optional[logging.Logger] = None
_shutdown_event: threading.Event = threading.Event()
_tray_manager: Optional["tray.TrayManager"] = None
_asr_model_warning: bool = False
_paused: threading.Event = threading.Event()
_first_loop_entry: bool = True
_current_status: str = "Listening"


def _init_logging(debug: bool = False) -> logging.Logger:
    """Initialize logging for the application."""
    if debug:
        os.environ["LOG_LEVEL"] = "DEBUG"
    logging_config.setup_logging("voice_assistant", debug=debug)
    logger = logging_config.get_logger("main")
    return logger


def _signal_handler(sig: int, frame) -> None:
    """Handle shutdown signals gracefully."""
    global _running
    if _logger:
        _logger.info("Received shutdown signal, stopping...")
    _running = False
    _shutdown_event.set()
    try:
        wake_word.stop()
    except Exception:
        pass


def _shutdown() -> None:
    """Perform graceful shutdown of all components."""
    global _logger, _tray_manager
    
    if _logger:
        _logger.info("Performing graceful shutdown...")
    
    try:
        wake_word.stop()
        if _logger:
            _logger.info("Wake word detection stopped")
    except Exception as e:
        if _logger:
            _logger.error(f"Error stopping wake word: {e}")
    
    try:
        asr.reset_recognizer()
        if _logger:
            _logger.info("ASR recognizer reset")
    except Exception as e:
        if _logger:
            _logger.error(f"Error resetting ASR: {e}")
    
    if _tray_manager:
        _tray_manager.quit()
    
    global tray
    if tray:
        try:
            tray.stop_tray()
        except Exception:
            pass
    
    if _logger:
        _logger.info("Shutdown complete")


def _log_intent(text: str, response: str) -> None:
    """Log recognized intent for debugging."""
    if not _logger:
        return
    
    text_lower = text.lower()
    
    if "hello" in text_lower or "hi" in text_lower:
        _logger.info("Intent: GREETING")
    elif "remind" in text_lower:
        if "OK" in response:
            _logger.info("Intent: REMINDER_CREATE")
        else:
            _logger.info("Intent: REMINDER_QUERY")
    elif "volume" in text_lower or "mute" in text_lower:
        _logger.info("Intent: VOLUME_CONTROL")
    elif "time" in text_lower:
        _logger.info("Intent: TIME_QUERY")
    elif "date" in text_lower or "today" in text_lower:
        _logger.info("Intent: DATE_QUERY")
    elif "open" in text_lower or "launch" in text_lower:
        _logger.info("Intent: OPEN_APP")
    elif "search" in text_lower or "find" in text_lower:
        _logger.info("Intent: SEARCH")
    elif "screenshot" in text_lower or "screen shot" in text_lower:
        _logger.info("Intent: SCREENSHOT")
    elif "shutdown" in text_lower:
        _logger.info("Intent: SHUTDOWN")
    elif "restart" in text_lower or "reboot" in text_lower:
        _logger.info("Intent: RESTART")
    elif "sleep" in text_lower:
        _logger.info("Intent: SLEEP")
    elif "help" in text_lower or "what can you do" in text_lower:
        _logger.info("Intent: HELP")
    elif any(op in text_lower for op in ["plus", "minus", "times"]):
        _logger.info("Intent: MATH")
    elif "trash" in text_lower or "recycle" in text_lower:
        _logger.info("Intent: EMPTY_TRASH")
    elif "process" in text_lower or "tasks" in text_lower:
        _logger.info("Intent: LIST_PROCESSES")
    elif "bye" in text_lower or "goodbye" in text_lower:
        _logger.info("Intent: GOODBYE")
    else:
        _logger.info("Intent: UNKNOWN")


def _process_command(text: str) -> str:
    """Process a command with full error handling."""
    try:
        import time
        start_time = time.time()
        
        response = nlu.process_input(text)
        _log_intent(text, response)
        
        duration = time.time() - start_time
        try:
            import performance_metrics
            performance_metrics.track_command_latency(duration, success=True)
        except ImportError:
            pass
        
        return response
    except Exception as e:
        if _logger:
            _logger.error(f"Error processing command: {e}", exc_info=True)
        return "I encountered an error processing that command."


def _speak_response(response: str, async_mode: bool = True) -> None:
    """Speak response with error handling."""
    if not response:
        return
    
    try:
        tts.speak(response, async_speak=async_mode)
    except Exception as e:
        if _logger:
            _logger.error(f"Error speaking response: {e}")


def _warmup_tts() -> bool:
    """Warm up TTS engine and verify it works."""
    try:
        tts.speak("Assistant ready", async_speak=False)
        if _logger:
            _logger.info("TTS warmup complete")
        return True
    except Exception as e:
        if _logger:
            _logger.warning(f"TTS warmup failed: {e}")
        return False


def _detect_audio_devices() -> dict:
    """Detect and list available audio input devices."""
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        input_devices = []
        
        if isinstance(devices, dict):
            if devices.get('max_input_channels', 0) > 0:
                input_devices.append(devices)
        else:
            for i, d in enumerate(devices):
                if d.get('max_input_channels', 0) > 0:
                    input_devices.append({**d, 'index': i})
        
        return {
            'count': len(input_devices),
            'devices': input_devices
        }
    except Exception as e:
        if _logger:
            _logger.error(f"Failed to detect audio devices: {e}")
        return {'count': 0, 'devices': []}


def _test_microphone(device_index: int, duration: float = 2.0) -> bool:
    """Test a microphone by recording and checking audio level."""
    try:
        import sounddevice as sd
        import numpy as np
        
        audio_data = []
        def callback(indata, frames, time, status):
            if status:
                return
            audio_data.append(indata.copy())
        
        with sd.InputStream(device=device_index, channels=1, samplerate=16000, callback=callback):
            sd.sleep(int(duration * 1000))
        
        if not audio_data:
            return False
        
        audio = np.concatenate(audio_data, axis=0)
        energy = np.sqrt(np.mean(audio ** 2))
        
        return energy > 0.005
    except Exception as e:
        if _logger:
            _logger.debug(f"Microphone test failed: {e}")
        return False


def _select_microphone() -> Optional[int]:
    """Interactive microphone selection."""
    devices_info = _detect_audio_devices()
    
    if devices_info['count'] == 0:
        print("[Setup] No input devices found")
        return None
    
    print("\n" + "=" * 50)
    print("  MICROPHONE SELECTION")
    print("=" * 50)
    
    for i, device in enumerate(devices_info['devices'][:10]):
        name = device.get('name', 'Unknown')[:40]
        print(f"  {i + 1}. {name}")
    
    if devices_info['count'] > 10:
        print(f"  ... and {devices_info['count'] - 10} more devices")
    
    print("\n  0. Use default device")
    print("  Enter number or press Enter to skip: ", end="")
    
    try:
        choice = input().strip()
        if not choice:
            return None
        
        idx = int(choice) - 1
        if 0 <= idx < len(devices_info['devices']):
            device = devices_info['devices'][idx]
            device_idx = device.get('index')
            
            print(f"\n  Testing microphone '{device.get('name', 'Unknown')}'...")
            if _test_microphone(device_idx):
                print("  Microphone test passed!")
                return device_idx
            else:
                print("  Warning: Microphone test failed or no audio detected")
                print("  Using anyway? (y/n): ", end="")
                confirm = input().strip().lower()
                if confirm == 'y':
                    return device_idx
                return None
        else:
            print("  Invalid selection")
            return None
    except (ValueError, EOFError):
        return None


def _run_startup_wizard() -> None:
    """Run startup wizard for first-time setup."""
    print("\n" + "=" * 50)
    print("  PC VOICE ASSISTANT - SETUP WIZARD")
    print("=" * 50)
    print("\n  Welcome! Let's set up your voice assistant.\n")
    
    print("  1. Testing audio output (TTS)...")
    if _warmup_tts():
        print("     TTS: OK")
    else:
        print("     TTS: Failed (check audio output)")
    
    print("\n  2. Detecting microphones...")
    devices = _detect_audio_devices()
    print(f"     Found {devices['count']} input device(s)")
    
    config = logging_config.load_config()
    current_device = config.get('wake_word', {}).get('input_device')
    
    if current_device is not None:
        print(f"     Current setting: device {current_device}")
    else:
        print("     Current setting: default device")
    
    print("\n  Would you like to select a microphone? (y/n): ", end="")
    try:
        response = input().strip().lower()
        if response == 'y':
            selected = _select_microphone()
            if selected is not None:
                print(f"\n  Selected microphone (device {selected})")
                print("  Note: To save this setting, update 'wake_word.input_device' in config.json")
    except EOFError:
        pass
    
    print("\n" + "=" * 50)
    print("  Setup complete! Starting assistant...")
    print("=" * 50 + "\n")


def _setup_tray(config: dict) -> Optional[any]:
    """Setup system tray with callbacks."""
    global _tray_manager, tray
    
    tray_config = config.get("tray", {})
    if not tray_config.get("enabled", False):
        if _logger:
            _logger.info("Tray disabled in config, running headless")
        return None
    
    import tray as tray_module
    tray = tray_module
    
    def on_quit():
        _shutdown()
        sys.exit(0)
    
    def get_status():
        return _current_status
    
    tray.start_tray(on_quit, get_status)
    return True


def main_loop_console() -> None:
    """Console-only main loop without GUI - fully voice-driven."""
    global _running, _logger
    
    _logger.info("Starting voice assistant in console mode")
    print("=" * 60)
    print("  PC Voice Assistant")
    print("  Say the wake word to activate")
    print("  Press Ctrl+C to exit")
    print("=" * 60)
    
    _warmup_tts()
    asr.try_load_model()
    
    try:
        nlu.start_reminder_checker()
    except Exception as e:
        if _logger:
            _logger.warning(f"Failed to start reminder checker: {e}")
    
    config = logging_config.load_config()
    _continuous_listening = config.get("assistant", {}).get("continuous_listening", False)
    _audio_feedback = config.get("assistant", {}).get("audio_feedback", True)
    
    if _audio_feedback:
        try:
            audio_feedback.success_beep()
        except Exception:
            pass
    
    _speak_response("I'm ready. Say the wake word to start.")
    
    _max_retries = 3
    _pending_confirmation: Optional[str] = None
    _continuous_mode = _continuous_listening
    
    while _running:
        try:
            if _paused.is_set():
                time.sleep(0.5)
                continue
            
            global _first_loop_entry
            if _first_loop_entry:
                _first_loop_entry = False
                config = logging_config.load_config()
                if config.get("ui", {}).get("enable_tray", False):
                    _speak_response("Voice assistant is ready.")
            
            if _pending_confirmation:
                if _logger:
                    _logger.debug("Waiting for confirmation response...")
                _speak_response("Please confirm.", async_mode=False)
                asr_text = asr.capture_and_transcribe(use_vad=True)
                
                if asr_text and asr_text.strip():
                    confirmation = nlu.handle_confirmation(asr_text)
                    if confirmation == "_CONFIRMED":
                        result = nlu.execute_confirmed_action(_pending_confirmation)
                        _speak_response(result)
                        if _audio_feedback:
                            audio_feedback.success_beep()
                    elif confirmation == "_CANCELLED":
                        _speak_response("Action cancelled.")
                    else:
                        _speak_response("Please say yes or no to confirm.")
                        continue
                
                _pending_confirmation = None
                
                if not _continuous_mode:
                    continue
            
            wake_result = wake_word.wait_for_wake_word()
            
            if wake_result is None:
                if _logger:
                    _logger.warning("Wake word detection returned None, retrying...")
                time.sleep(1)
                continue
            
            if _logger:
                _logger.info(f"Wake word detected: {wake_result}")
            print(f"[Wake Word] Detected: {wake_result}")
            
            global _current_status
            _current_status = "Processing"
            if tray:
                tray.set_tray_status("Processing")
            
            if _audio_feedback:
                audio_feedback.wake_word_beep()
            
            _speak_response("I'm listening.", async_mode=False)
            
            if _audio_feedback:
                audio_feedback.listening_beep()
            
            asr_text = None
            error_count = 0
            retries = 0
            
            _current_status = "Listening"
            if tray:
                tray.set_tray_status("Listening")
            
            while retries < _max_retries and error_count < _max_retries:
                try:
                    asr_text = asr.capture_and_transcribe(use_vad=True)
                    
                    if asr_text == "__voice_detected__":
                        if not _asr_model_warning:
                            _asr_model_warning = True
                            print("[Warning] Voice detected but ASR model not available")
                            _speak_response("Voice detected but speech recognition model not installed.")
                        retries += 1
                        if retries < _max_retries:
                            _speak_response("Please try again.", async_mode=False)
                        continue
                    elif asr_text and asr_text.strip():
                        break
                    else:
                        retries += 1
                        if retries < _max_retries:
                            print(f"[ASR] No speech detected, retrying ({retries}/{_max_retries})")
                            _speak_response("I didn't catch that. Please try again.", async_mode=False)
                        continue
                        
                except Exception as e:
                    error_count += 1
                    if _logger:
                        _logger.error(f"ASR error: {e}", exc_info=True)
                    print(f"[ASR] Error: {e}")
                    
                    if error_count < _max_retries:
                        _speak_response("I had trouble hearing you. Please try again.", async_mode=False)
                    else:
                        _speak_response("I'm having trouble with audio. Please wait a moment.")
                        time.sleep(2)
                    continue
            
            if not asr_text or not asr_text.strip() or asr_text == "__voice_detected__":
                if _logger:
                    _logger.info("No speech detected after all retries")
                if _audio_feedback:
                    audio_feedback.error_beep()
                continue
            
            if _logger:
                _logger.info(f"User said: '{asr_text}'")
            print(f"[User] {asr_text}")
            
            response = _process_command(asr_text)
            
            if nlu.is_confirmation_required(response):
                _pending_confirmation = response
                _speak_response(nlu.get_confirmation_message(response), async_mode=False)
                if _audio_feedback:
                    audio_feedback.confirm_beep()
                continue
            
            if _logger:
                _logger.info(f"Assistant: '{response}'")
            print(f"[Assistant] {response}")
            
            _current_status = "Speaking"
            if tray:
                tray.set_tray_status("Speaking")
            
            _speak_response(response)
            
            _current_status = "Listening"
            if tray:
                tray.set_tray_status("Listening")
            
            if _audio_feedback and response:
                audio_feedback.processing_beep()
            
            if not _continuous_mode:
                if _audio_feedback:
                    audio_feedback.success_beep()
        
        except KeyboardInterrupt:
            if _logger:
                _logger.info("Keyboard interrupt received")
            break
        except Exception as e:
            if _logger:
                _logger.error(f"Error in main loop: {e}", exc_info=True)
            print(f"[Main] Error: {e}")
            print("[Main] Recovering from error...")
            if _audio_feedback:
                audio_feedback.error_beep()
            time.sleep(2)
    
    _shutdown()
    if _logger:
        _logger.info("Voice assistant stopped")


def main_loop_gui(app, window) -> int:
    """Main loop with GUI integration."""
    global _running, _logger
    
    _logger.info("Starting voice assistant in GUI mode")
    print("[Main] Starting GUI mode...")
    
    _warmup_tts()
    window.add_message("System", "Assistant ready! Say 'hello' to start.")
    
    try:
        nlu.start_reminder_checker()
    except Exception as e:
        if _logger:
            _logger.warning(f"Failed to start reminder checker: {e}")
    
    def voice_thread() -> None:
        """Background thread for voice processing."""
        while _running:
            try:
                window.update_status("Listening for wake word...")
                
                wake_result = wake_word.wait_for_wake_word()
                
                if wake_result is None:
                    time.sleep(0.5)
                    continue
                
                window.update_status("Wake word detected, listening...")
                window.add_message("System", f"Wake word '{wake_result}' detected! Listening for command...")
                if _logger:
                    _logger.info(f"Wake word detected: {wake_result}")
                
                asr_text = None
                try:
                    asr_text = asr.capture_and_transcribe()
                except Exception as e:
                    if _logger:
                        _logger.error(f"ASR error: {e}")
                    response = "Sorry, I had trouble hearing you."
                    window.add_message("Assistant", response)
                    _speak_response(response)
                    continue
                
                if not asr_text or not asr_text.strip():
                    response = "I didn't hear anything. Please try again or type your command."
                    window.add_message("Assistant", response)
                    _speak_response(response)
                    continue
                
                window.add_message("You", asr_text)
                window.update_status("Processing...")
                if _logger:
                    _logger.info(f"User said: '{asr_text}'")
                
                response = _process_command(asr_text)
                
                window.add_message("Assistant", response)
                window.update_status("Speaking...")
                if _logger:
                    _logger.info(f"Assistant: '{response}'")
                
                _speak_response(response)
                window.update_status("Idle")
            
            except Exception as e:
                if _logger:
                    _logger.error(f"Error in voice thread: {e}", exc_info=True)
                print(f"[Main] Error in voice thread: {e}")
                try:
                    window.update_status(f"Error: {str(e)[:50]}")
                except Exception:
                    pass
                time.sleep(1)
    
    voice_thread_handle = threading.Thread(target=voice_thread, daemon=True)
    voice_thread_handle.start()
    
    def on_listen_toggle(listening: bool) -> None:
        """Callback when listen button is toggled."""
        if listening:
            window.update_status("Manual listening started...")
        else:
            window.update_status("Idle")
    
    def on_text_submit(text: str) -> None:
        """Callback when text is submitted manually."""
        window.add_message("You", text)
        if _logger:
            _logger.info(f"User typed: '{text}'")
        
        response = _process_command(text)
        window.add_message("Assistant", response)
        _speak_response(response)
        if _logger:
            _logger.info(f"Assistant: '{response}'")
    
    window.on_listen_callback = on_listen_toggle
    window.on_text_submit_callback = on_text_submit
    
    window.show()
    
    exit_code = app.exec()
    
    _shutdown()
    return exit_code


def main_console_typed() -> None:
    """Console mode with typed commands only (no voice)."""
    global _running, _logger
    
    _logger.info("Starting voice assistant in TYPED mode (no voice)")
    print("=" * 60)
    print("  PC Voice Assistant - Typed Commands Mode")
    print("  Type 'help' for commands, 'exit' to quit")
    print("=" * 60)
    
    _warmup_tts()
    _speak_response("Typed command mode ready.")
    
    try:
        nlu.start_reminder_checker()
    except Exception as e:
        if _logger:
            _logger.warning(f"Failed to start reminder checker: {e}")
    
    while _running:
        try:
            print("\n> ", end="", flush=True)
            text = input().strip()
            
            if not text:
                continue
            
            if text.lower() in ["exit", "quit", "bye"]:
                print("Goodbye!")
                _speak_response("Goodbye!")
                break
            
            if text.lower() == "help":
                print("\nAvailable commands:")
                print("  hello, hi, hey - Greeting")
                print("  what time is it - Get current time")
                print("  open [app] - Open application")
                print("  volume up/down - Control volume")
                print("  remind me in [X] minutes - Set reminder")
                print("  exit - Quit")
                continue
            
            if _logger:
                _logger.info(f"You typed: '{text}'")
            
            response = _process_command(text)
            
            if _logger:
                _logger.info(f"Assistant: '{response}'")
            print(f"Assistant: {response}")
            
            _speak_response(response)
        
        except KeyboardInterrupt:
            print("\nGoodbye!")
            break
        except EOFError:
            break
        except Exception as e:
            if _logger:
                _logger.error(f"Error: {e}", exc_info=True)
            print(f"Error: {e}")
    
    _shutdown()
    if _logger:
        _logger.info("Typed mode stopped")


def main() -> None:
    """Main entry point."""
    global _logger, _use_gui
    
    import argparse
    parser = argparse.ArgumentParser(description="PC Voice Assistant")
    parser.add_argument("--typed", "-t", action="store_true", help="Use typed commands only (no voice)")
    parser.add_argument("--voice", "-v", action="store_true", help="Use voice commands (requires ASR)")
    parser.add_argument("--gui", "-g", action="store_true", help="Enable GUI mode")
    parser.add_argument("--debug", "-d", action="store_true", help="Enable debug logging")
    parser.add_argument("--setup", "-s", action="store_true", help="Run setup wizard")
    args = parser.parse_args()
    
    _logger = _init_logging(debug=args.debug)
    _logger.info("=" * 60)
    _logger.info("PC Voice Assistant starting")
    _logger.info("=" * 60)
    
    if not args.setup:
        validation_result = config_validator.validate_config()
        if not validation_result.valid:
            _logger.error("Configuration validation failed:")
            for error in validation_result.errors:
                _logger.error(f"  - {error.path}: {error.message}")
            _logger.info("Run with --setup to fix configuration issues")
        elif validation_result.warnings:
            for warning in validation_result.warnings:
                _logger.warning(f"  - {warning.path}: {warning.message}")
    
    if args.setup:
        _run_startup_wizard()
    
    try:
        wake_word_status = wake_word.get_status()
        _logger.info(f"Wake word status: {wake_word_status}")
    except Exception as e:
        _logger.warning(f"Could not get wake word status: {e}")
    
    log_stats = logging_config.get_log_stats()
    _logger.info(f"Log file: {log_stats}")
    
    if args.typed:
        print("[Main] Using TYPED command mode")
        main_console_typed()
        return
    
    if args.gui:
        _use_gui = True
    
    if _use_gui:
        try:
            import gui
            _logger.info("GUI mode enabled")
            print("[Main] GUI mode enabled")
            
            app, window = gui.create_gui()
            sys.exit(main_loop_gui(app, window))
        
        except ImportError as e:
            _logger.warning(f"GUI not available: {e}, falling back to console mode")
            print(f"[Main] GUI not available: {e}")
            print("[Main] Falling back to console mode...")
            _use_gui = False
    
    main_loop_console()
    
    _shutdown()
    _logger.info("PC Voice Assistant shutdown complete")


if __name__ == "__main__":
    main()
