import json
import sys
from pathlib import Path
from datetime import datetime

import requests
from PySide6.QtCore import Qt, QPoint, QTimer, Signal, QObject, QThread
from PySide6.QtGui import QAction, QColor, QPainter, QPen, QBrush, QFont
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QLineEdit, QSystemTrayIcon, QMenu, QMessageBox, QFrame
)

BASE = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
CONFIG_PATH = BASE / "config.json"


def load_config():
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {
            "ollama_url": "http://localhost:11434/api/chat",
            "model": "qwen2.5:3b",
            "autonomy_enabled": True,
            "check_in_minutes": 30,
            "system_prompt": "You are ChatGPT Jr., a helpful personal desktop companion."
        }


class ChatWorker(QObject):
    finished = Signal(str)

    def __init__(self, messages, config):
        super().__init__()
        self.messages = messages
        self.config = config

    def run(self):
        try:
            payload = {
                "model": self.config.get("model", "qwen2.5:3b"),
                "messages": self.messages,
                "stream": False
            }
            response = requests.post(
                self.config.get("ollama_url", "http://localhost:11434/api/chat"),
                json=payload,
                timeout=120
            )
            response.raise_for_status()
            answer = response.json().get("message", {}).get("content", "")
            self.finished.emit(answer or "(The model returned an empty response.)")
        except requests.exceptions.ConnectionError:
            self.finished.emit(
                "I can't reach Ollama yet. Install Ollama, run it, and pull a model "
                "such as qwen2.5:3b. Then restart ChatGPT Jr."
            )
        except Exception as exc:
            self.finished.emit(f"AI request failed: {exc}")


class PixelBuddy(QWidget):
    """Tiny pixel-art avatar. Transparent and always on top."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(112, 144)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._drag_offset = None
        self._frame = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(450)

    def _animate(self):
        self._frame = (self._frame + 1) % 2
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        # Pixel-art palette
        ink = QColor("#171923")
        accent = QColor("#55D6E8")
        eye = QColor("#FFFFFF")

        def pixel(x, y, w, h, color):
            p.fillRect(x, y, w, h, color)

        # Soft shadow
        pixel(34, 126, 44, 5, QColor(0, 0, 0, 45))
        # Head
        pixel(34, 18, 44, 36, ink)
        pixel(39, 13, 34, 5, ink)
        pixel(29, 23, 5, 26, ink)
        pixel(78, 23, 5, 26, ink)
        # Face
        pixel(39, 24, 34, 24, QColor("#F4F4F5"))
        pixel(45, 32, 5, 5, accent)
        pixel(62, 32, 5, 5, accent)
        pixel(52, 41, 9, 3, ink)
        # Neck + torso
        pixel(52, 54, 9, 8, ink)
        pixel(48, 62, 17, 31, ink)
        # Arms (two-frame wave)
        if self._frame == 0:
            pixel(36, 66, 12, 7, ink)
            pixel(25, 72, 11, 7, ink)
            pixel(65, 66, 12, 7, ink)
            pixel(77, 72, 10, 7, ink)
        else:
            pixel(36, 62, 7, 18, ink)
            pixel(28, 55, 8, 8, ink)
            pixel(65, 66, 12, 7, ink)
            pixel(77, 72, 10, 7, ink)
        # Legs
        pixel(48, 93, 7, 25, ink)
        pixel(58, 93, 7, 25, ink)
        pixel(42, 117, 13, 7, ink)
        pixel(58, 117, 15, 7, ink)
        # Tiny status gem
        pixel(53, 4, 8, 6, accent)
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drag_offset is not None:
            distance = (event.globalPosition().toPoint() -
                        (self.frameGeometry().topLeft() + self._drag_offset)).manhattanLength()
            self._drag_offset = None
            if distance < 8:
                self.clicked.emit()


class ChatPanel(QWidget):
    def __init__(self, app_controller):
        super().__init__()
        self.controller = app_controller
        self.setWindowTitle("ChatGPT Jr.")
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint)
        self.resize(390, 500)
        self.history = []

        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel("ChatGPT Jr.")
        title.setStyleSheet("font-size: 18px; font-weight: 700;")
        self.status = QLabel("● ON")
        self.status.setStyleSheet("color: #159B70; font-weight: 700;")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.status)
        layout.addLayout(header)

        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText("Your conversations will appear here.")
        self.transcript.append(
            "Jr.: Hey! I'm here. Click the character any time to open this panel."
        )
        layout.addWidget(self.transcript)

        row = QHBoxLayout()
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("Message ChatGPT Jr...")
        self.entry.returnPressed.connect(self.send_message)
        send = QPushButton("Send")
        send.clicked.connect(self.send_message)
        row.addWidget(self.entry)
        row.addWidget(send)
        layout.addLayout(row)

        self.toggle = QPushButton("Turn AI OFF")
        self.toggle.clicked.connect(self.controller.toggle_ai)
        layout.addWidget(self.toggle)

        self.setStyleSheet("""
            QWidget { background: #171923; color: #F4F4F5; }
            QTextEdit, QLineEdit { background: #242938; border: 1px solid #3B4358;
                border-radius: 8px; padding: 8px; color: #F4F4F5; }
            QPushButton { background: #2D8494; border: 0; border-radius: 8px;
                padding: 9px; color: white; font-weight: 600; }
            QPushButton:hover { background: #36A0B2; }
        """)

    def set_enabled_state(self, enabled):
        self.status.setText("● ON" if enabled else "● OFF")
        self.status.setStyleSheet(
            "color: #159B70; font-weight: 700;" if enabled
            else "color: #E06C75; font-weight: 700;"
        )
        self.toggle.setText("Turn AI OFF" if enabled else "Turn AI ON")

    def send_message(self):
        text = self.entry.text().strip()
        if not text:
            return
        if not self.controller.ai_enabled:
            self.transcript.append("Jr.: I'm switched off. Turn me on before chatting.")
            return
        self.entry.clear()
        self.transcript.append(f"You: {text}")
        self.history.append({"role": "user", "content": text})
        self.controller.ask_model(self.history, self)

    def add_reply(self, reply):
        self.transcript.append(f"Jr.: {reply}")
        self.history.append({"role": "assistant", "content": reply})


class JrApp:
    def __init__(self, qt_app):
        self.qt_app = qt_app
        self.config = load_config()
        self.ai_enabled = True
        self.autonomy_enabled = bool(self.config.get("autonomy_enabled", True))
        self.last_check_in = datetime.now()
        self.buddy = PixelBuddy()
        self.panel = ChatPanel(self)
        self.buddy.clicked.connect(self.toggle_panel)

        self.tray = QSystemTrayIcon()
        self.tray.setToolTip("ChatGPT Jr.")
        self.tray.setIcon(qt_app.style().standardIcon(qt_app.style().StandardPixmap.SP_ComputerIcon))
        menu = QMenu()
        self.ai_action = QAction("AI: ON", menu)
        self.ai_action.triggered.connect(self.toggle_ai)
        menu.addAction(self.ai_action)
        self.autonomy_action = QAction("Autonomy: ON", menu)
        self.autonomy_action.triggered.connect(self.toggle_autonomy)
        menu.addAction(self.autonomy_action)
        menu.addSeparator()
        quit_action = QAction("Quit ChatGPT Jr.", menu)
        quit_action.triggered.connect(qt_app.quit)
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.show()

        # Visible, low-risk autonomy heartbeat. No file or app access in v0.1.
        self.heartbeat = QTimer()
        self.heartbeat.timeout.connect(self.autonomy_tick)
        self.heartbeat.start(60_000)

        self.buddy.move(120, 220)
        self.buddy.show()
        self.panel.set_enabled_state(True)

    def toggle_panel(self):
        if self.panel.isVisible():
            self.panel.hide()
        else:
            self.panel.show()
            self.panel.raise_()
            self.panel.activateWindow()

    def toggle_ai(self):
        self.ai_enabled = not self.ai_enabled
        self.ai_action.setText(f"AI: {'ON' if self.ai_enabled else 'OFF'}")
        self.panel.set_enabled_state(self.ai_enabled)
        if not self.ai_enabled:
            self.panel.transcript.append("Jr.: Switched off. I won't process requests.")
        else:
            self.panel.transcript.append("Jr.: I'm back online.")

    def toggle_autonomy(self):
        self.autonomy_enabled = not self.autonomy_enabled
        self.autonomy_action.setText(
            f"Autonomy: {'ON' if self.autonomy_enabled else 'OFF'}"
        )
        self.panel.transcript.append(
            "Jr.: Autonomy " + ("enabled." if self.autonomy_enabled else "paused.")
        )

    def autonomy_tick(self):
        if not self.ai_enabled or not self.autonomy_enabled:
            return
        # Deliberately conservative placeholder: no unsolicited actions.
        # Future routines will be explicit, user-configured, and logged.
        interval = max(5, int(self.config.get("check_in_minutes", 30)))
        elapsed = (datetime.now() - self.last_check_in).total_seconds() / 60
        if elapsed >= interval:
            self.last_check_in = datetime.now()
            # No popup by default; heartbeat only records that the agent is alive.

    def ask_model(self, history, panel):
        messages = [{"role": "system", "content": self.config.get("system_prompt", "")}]
        messages.extend(history[-20:])
        thread = QThread()
        worker = ChatWorker(messages, self.config)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(panel.add_reply)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.start()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    controller = JrApp(app)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
