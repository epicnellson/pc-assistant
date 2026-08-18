"""
PyQt6 GUI for Voice Assistant with System Tray.
Provides visual interface and runs in background.
"""

import sys
import threading
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QTextEdit, QLabel, QLineEdit, QSystemTrayIcon,
    QMenu, QMessageBox
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QIcon, QAction


class VoiceAssistantGUI(QMainWindow):
    """Main GUI window for the voice assistant."""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PC Voice Assistant")
        self.setGeometry(100, 100, 500, 400)
        
        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Layout
        layout = QVBoxLayout(central_widget)
        
        # Status label
        self.status_label = QLabel("Status: Idle")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status_label)
        
        # Conversation display
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        layout.addWidget(self.chat_display)
        
        # Input field (for manual input)
        input_layout = QHBoxLayout()
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Type command here...")
        self.input_field.returnPressed.connect(self.on_manual_submit)
        
        self.send_button = QPushButton("Send")
        self.send_button.clicked.connect(self.on_manual_submit)
        
        input_layout.addWidget(self.input_field)
        input_layout.addWidget(self.send_button)
        layout.addLayout(input_layout)
        
        # Control buttons
        button_layout = QHBoxLayout()
        
        self.listen_button = QPushButton("🎤 Start Listening")
        self.listen_button.clicked.connect(self.toggle_listening)
        
        self.clear_button = QPushButton("Clear Chat")
        self.clear_button.clicked.connect(self.clear_chat)
        
        button_layout.addWidget(self.listen_button)
        button_layout.addWidget(self.clear_button)
        layout.addLayout(button_layout)
        
        # State
        self.is_listening = False
        
        # Callbacks (set by main.py)
        self.on_listen_callback = None
        self.on_text_submit_callback = None
        
        # Setup system tray
        self.setup_tray()
        
        # Auto-scroll timer
        self.timer = QTimer()
        self.timer.timeout.connect(self.check_updates)
        self.timer.start(100)
        
        self.add_message("System", "Assistant ready! Say 'hello' or click Start Listening.")
    
    
    def setup_tray(self):
        """Setup system tray icon."""
        self.tray_icon = QSystemTrayIcon(self)
        
        # Create tray menu
        tray_menu = QMenu()
        
        show_action = QAction("Show Window", self)
        show_action.triggered.connect(self.show)
        tray_menu.addAction(show_action)
        
        listen_action = QAction("🎤 Start Listening", self)
        listen_action.triggered.connect(self.toggle_listening)
        tray_menu.addAction(listen_action)
        
        tray_menu.addSeparator()
        
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.quit_app)
        tray_menu.addAction(quit_action)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.tray_activated)
        
        # Set tooltip
        self.tray_icon.setToolTip("PC Voice Assistant")
        
        # Show tray icon
        self.tray_icon.show()
    
    
    def tray_activated(self, reason):
        """Handle tray icon click."""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show()
    
    
    def toggle_listening(self):
        """Toggle listening mode."""
        self.is_listening = not self.is_listening
        
        if self.is_listening:
            self.listen_button.setText("⏹ Stop Listening")
            self.status_label.setText("Status: Listening...")
            self.add_message("System", "Listening for wake word...")
        else:
            self.listen_button.setText("🎤 Start Listening")
            self.status_label.setText("Status: Idle")
        
        if self.on_listen_callback:
            self.on_listen_callback(self.is_listening)
    
    
    def on_manual_submit(self):
        """Handle manual text input."""
        text = self.input_field.text().strip()
        if text and self.on_text_submit_callback:
            self.input_field.clear()
            self.add_message("You", text)
            self.on_text_submit_callback(text)
    
    
    def add_message(self, sender, message):
        """Add message to chat display."""
        self.chat_display.append(f"<b>{sender}:</b> {message}")
    
    
    def clear_chat(self):
        """Clear chat display."""
        self.chat_display.clear()
    
    
    def check_updates(self):
        """Check for updates (can be used for async updates)."""
        pass
    
    
    def update_status(self, status):
        """Update status label."""
        self.status_label.setText(f"Status: {status}")
    
    
    def closeEvent(self, event):
        """Override close to minimize to tray instead."""
        event.ignore()
        self.hide()
    
    
    def quit_app(self):
        """Quit the application."""
        self.tray_icon.hide()
        QApplication.quit()


def create_gui():
    """Create and return GUI instance."""
    app = QApplication(sys.argv)
    window = VoiceAssistantGUI()
    return app, window
