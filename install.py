"""
Startup shortcut helper for PC Voice Assistant.
Creates or removes a Windows shortcut in the Startup folder.
"""

import os
import sys


def create_shortcut():
    """Create a Windows shortcut in the user's Startup folder."""
    try:
        from win32com.client import Dispatch
    except ImportError:
        print("pywin32 is required for this feature. Run: pip install pywin32")
        return False
    
    try:
        startup_folder = os.path.join(
            os.environ["APPDATA"],
            "Microsoft",
            "Windows",
            "Start Menu",
            "Programs",
            "Startup"
        )
        
        shortcut_path = os.path.join(startup_folder, "VoiceAssistant.lnk")
        
        shell = Dispatch("WScript.Shell")
        shortcut = shell.CreateShortcut(shortcut_path)
        
        pythonw_path = sys.executable.replace("python.exe", "pythonw.exe")
        script_dir = os.path.dirname(os.path.abspath(__file__))
        
        shortcut.TargetPath = pythonw_path
        shortcut.Arguments = f'"{os.path.join(script_dir, "main.py")}"'
        shortcut.WorkingDirectory = script_dir
        shortcut.Description = "PC Voice Assistant"
        
        shortcut.Save()
        
        print("Startup shortcut created. The assistant will start automatically on login.")
        return True
        
    except Exception as e:
        print(f"Failed to create shortcut: {e}")
        return False


def remove_shortcut():
    """Remove the Windows shortcut from the Startup folder."""
    try:
        startup_folder = os.path.join(
            os.environ["APPDATA"],
            "Microsoft",
            "Windows",
            "Start Menu",
            "Programs",
            "Startup"
        )
        
        shortcut_path = os.path.join(startup_folder, "VoiceAssistant.lnk")
        
        if os.path.exists(shortcut_path):
            os.remove(shortcut_path)
            print("Startup shortcut removed.")
        else:
            print("Startup shortcut not found.")
        
        return True
        
    except Exception as e:
        print(f"Failed to remove shortcut: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--remove":
        remove_shortcut()
    else:
        create_shortcut()
