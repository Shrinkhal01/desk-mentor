"""WINDOW: what you see. A small bar at the top, a panel to type in, and the start window."""

import time
from functools import lru_cache

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QRadioButton, QTextBrowser, QVBoxLayout, QWidget)

from .engine import BRAINS, JOBS, TALKS, Choices, privacy_text
from .logo import WIDTH_FOR_HEIGHT, draw_logo

STATE_WORDS = {
    "off": "Click to start", "preparing": "Getting ready", "listening": "Listening",
    "hearing": "I hear you", "watching": "Watching", "looking": "Checking your work",
    "thinking": "Thinking", "speaking": "Speaking", "working": "Working", "closed": "Eyes closed",
}
BAR_WIDTH = 232
WIDE_BAR = 400
ROOM_FOR_DESKDIVE = 62     # DeskDive has its own small bar at the top, so ours goes under it
OK_SECONDS = 6
KEEP_TEXT_SECONDS = 14     # when it speaks
KEEP_LONGER_SECONDS = 40   # when you must read

LOOK = """
* { font-family: TEXT_FONT; font-size: 14px;
    color: #F2F2F2; }
QWidget#panel, QWidget#start { background: #1E1E1E; }
QLabel { background: transparent; }
QLabel#title { font-size: 18px; font-weight: 600; }
QLabel#quiet { color: #C5C5C5; font-size: 13px; }
QLabel#code { background: #171717; border: 1px solid #3A3A3A; border-radius: 3px; padding: 7px;
    color: #F4B69C; font-family: CODE_FONT; }
QTextBrowser, QLineEdit { background: #171717; border: 1px solid #3A3A3A; border-radius: 3px;
    padding: 7px; selection-background-color: #77216F; }
QLineEdit:focus { border-color: #E95420; }
QPushButton { background: #2C2C2C; border: 1px solid #3A3A3A; border-radius: 3px;
    padding: 6px 12px; }
QPushButton:hover { border-color: #E95420; }
QPushButton#main { background: #E95420; color: #1A0802; border: none; font-weight: 600;
    padding: 9px 18px; }
QPushButton#small { padding: 2px 9px; font-size: 12px; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: #555555; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QRadioButton { spacing: 9px; padding: 3px 0; }
QRadioButton::indicator { width: 13px; height: 13px; border-radius: 7px;
    border: 1px solid #888888; background: #171717; }
QRadioButton::indicator:checked { border: 4px solid #E95420; width: 7px; height: 7px;
    background: #F2F2F2; }
"""

TEXT_FONTS = ["Ubuntu", "Ubuntu Sans", "Helvetica Neue", "DejaVu Sans"]
CODE_FONTS = ["Ubuntu Mono", "JetBrains Mono", "Menlo", "DejaVu Sans Mono"]


@lru_cache(maxsize=1)
def make_look():
    """Use the first font that this computer has. Asking for a missing font takes time."""
    installed = set(QFontDatabase.families())

    def first(fonts):
        return next((f'"{font}"' for font in fonts if font in installed), "sans-serif")

    return LOOK.replace("TEXT_FONT", first(TEXT_FONTS)).replace("CODE_FONT", first(CODE_FONTS))


class Logo(QWidget):
    """The living logo. The eye looks around, blinks and talks."""

    def __init__(self, height):
        super().__init__()
        self.state = "off"
        self.setFixedSize(round(height * WIDTH_FOR_HEIGHT), height)

    def paintEvent(self, _event):
        painter = QPainter(self)
        draw_logo(painter, QRectF(self.rect()), self.state, time.monotonic(),
                  self.devicePixelRatioF())
        painter.end()


class SoundBars(QWidget):
    """Five small bars that show how loud you are."""

    SHAPE = (0.5, 0.8, 1.0, 0.7, 0.45)

    def __init__(self):
        super().__init__()
        self.level = 0.0
        self.setFixedSize(26, 18)

    def set_level(self, level):
        self.level = max(level, self.level * 0.7)  # fall slowly, so it looks calm

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#72D3F8" if self.level > 0.25 else "#888888"))
        for number, part in enumerate(self.SHAPE):
            height = max(2, self.level * part * self.height())
            painter.drawRect(QRectF(number * 5, (self.height() - height) / 2, 3, height))
        painter.end()


class Bar(QWidget):
    """The bar at the top of your screen. It never takes the keyboard from your editor."""

    clicked = Signal()
    skip = Signal()
    moved = Signal()

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setStyleSheet(make_look())

        self.state = "off"
        self.eyes_closed = False
        self.it_speaks = True
        self.hands_are_on = False
        self.ok_until = 0
        self.pressed_at = None
        self.dragged = False
        self.center = None       # where the middle of the top edge is

        self.logo = Logo(34)
        self.words = QLabel(STATE_WORDS["off"])
        self.sound = SoundBars()
        self.skip_button = QPushButton("Skip")
        self.skip_button.setObjectName("small")
        self.skip_button.clicked.connect(self.skip)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        top.addWidget(self.logo)
        top.addWidget(self.words, 1)
        top.addWidget(self.sound)
        top.addWidget(self.skip_button)

        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.PlainText)
        self.code = QLabel()
        self.code.setObjectName("code")
        self.code.setWordWrap(True)
        self.code.setTextFormat(Qt.PlainText)

        everything = QVBoxLayout(self)
        everything.setContentsMargins(11, 6, 11, 7)
        everything.setSpacing(7)
        everything.addLayout(top)
        everything.addWidget(self.text)
        everything.addWidget(self.code)

        self.hide_text_timer = QTimer(self, singleShot=True)
        self.hide_text_timer.timeout.connect(self.hide_text)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(80)
        self.refresh()

    # ---- what it shows

    def set_state(self, state):
        self.state = state
        self.refresh()

    def show_ok(self):
        self.ok_until = time.monotonic() + OK_SECONDS
        self.refresh()

    def set_text(self, text, code="", seconds=None):
        self.text.setText(text)
        self.code.setText(code)
        self.hide_text_timer.stop()
        if seconds:
            self.hide_text_timer.start(int(seconds * 1000))
        self.refresh()

    def hide_text(self):
        self.set_text("")

    def refresh(self):
        shown = "closed" if self.eyes_closed and self.state == "watching" else self.state
        is_ok = shown == "watching" and time.monotonic() < self.ok_until
        self.logo.state = shown
        self.words.setText("Looks OK" if is_ok else STATE_WORDS.get(shown, shown))
        self.words.setStyleSheet(f"color: {'#8AE234' if is_ok else '#F2F2F2'};")
        self.sound.setVisible(self.state in ("listening", "hearing", "watching"))
        self.skip_button.setVisible(self.state == "speaking")
        self.text.setVisible(bool(self.text.text()))
        self.code.setVisible(bool(self.code.text()))
        self.resize_around_center()

    def resize_around_center(self):
        is_wide = bool(self.text.text() or self.code.text())
        self.setFixedWidth(WIDE_BAR if is_wide else BAR_WIDTH)
        height = self.layout().heightForWidth(self.width())
        self.setFixedHeight(max(height, self.layout().minimumSize().height()))
        if self.center is None:
            self.go_home()
        self.move(self.center.x() - self.width() // 2, self.center.y())

    def go_home(self):
        screen = self.screen().availableGeometry()
        room = ROOM_FOR_DESKDIVE if self.hands_are_on else 0
        self.center = QPoint(screen.center().x(), screen.top() + 6 + room)

    def tick(self):
        if self.ok_until and time.monotonic() > self.ok_until:
            self.ok_until = 0
            self.refresh()
        self.sound.set_level(0)
        self.logo.update()
        if self.sound.isVisible():
            self.sound.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#3A3A3A"), 1))
        painter.setBrush(QColor("#300A24"))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        painter.end()

    # ---- click it to open the panel, or drag it to another place

    def mousePressEvent(self, event):
        self.pressed_at = event.globalPosition().toPoint() - self.center
        self.dragged = False

    def mouseMoveEvent(self, event):
        if self.pressed_at is None:
            return
        place = event.globalPosition().toPoint() - self.pressed_at
        if self.dragged or (place - self.center).manhattanLength() > 5:
            self.dragged = True
            self.center = place
            self.move(place.x() - self.width() // 2, place.y())

    def mouseReleaseEvent(self, _event):
        was_dragged = self.dragged
        self.pressed_at = None
        self.dragged = False
        if was_dragged:
            self.moved.emit()
        else:
            self.clicked.emit()

    def moveEvent(self, _event):
        self.moved.emit()

    def resizeEvent(self, _event):
        self.moved.emit()


class Panel(QWidget):
    """Opens when you click the bar. You can type here and read what was said."""

    sent = Signal(str)
    stop = Signal()
    changed = Signal()

    def __init__(self):
        super().__init__(None, Qt.Window | Qt.WindowStaysOnTopHint)
        self.setObjectName("panel")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setWindowTitle("desk-mentor")
        self.setStyleSheet(make_look())
        self.resize(430, 400)

        self.history = QTextBrowser()
        self.line = QLineEdit()
        self.line.setPlaceholderText("Type to your mentor, then press Return")
        self.line.returnPressed.connect(self.send_line)
        self.eyes_button = QPushButton("Close your eyes")
        self.eyes_button.clicked.connect(self.change_eyes)
        self.eyes_closed = False
        stop_button = QPushButton("End session")
        stop_button.clicked.connect(self.stop)

        buttons = QHBoxLayout()
        buttons.addWidget(self.eyes_button)
        buttons.addStretch(1)
        buttons.addWidget(stop_button)
        everything = QVBoxLayout(self)
        everything.setContentsMargins(14, 14, 14, 14)
        everything.setSpacing(10)
        everything.addWidget(self.history, 1)
        everything.addWidget(self.line)
        everything.addLayout(buttons)

    def send_line(self):
        text = self.line.text().strip()
        if text:
            self.sent.emit(text)
            self.line.clear()

    def change_eyes(self):
        self.eyes_button.setEnabled(False)  # until it is done, so a double click counts once
        self.sent.emit("open your eyes" if self.eyes_closed else "close your eyes")

    def set_eyes_closed(self, closed):
        self.eyes_closed = closed
        self.eyes_button.setEnabled(True)
        self.eyes_button.setText("Open your eyes" if closed else "Close your eyes")

    def add(self, who, text):
        """Add a line. Text from the AI is escaped, so it can never become a link or picture."""
        safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        colors = {"You": "#C5C5C5", "Mentor": "#F2F2F2", "Code": "#F4B69C", "Note": "#FCE94F"}
        if who == "Code":
            safe = f"<code>{safe}</code>"
        self.history.append(f'<p style="color:{colors[who]}">'
                            f'<b style="color:#FF7E4D">{who}</b>&nbsp; {safe}</p>')

    def moveEvent(self, _event):
        self.changed.emit()

    def resizeEvent(self, _event):
        self.changed.emit()

    def showEvent(self, _event):
        self.changed.emit()

    def hideEvent(self, _event):
        self.changed.emit()


class StartWindow(QWidget):
    """Asks your three choices. It remembers them for next time."""

    started = Signal(object)

    def __init__(self, last):
        super().__init__(None, Qt.Window)
        self.setObjectName("start")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setWindowTitle("desk-mentor")
        self.setStyleSheet(make_look())
        self.setFixedWidth(470)

        everything = QVBoxLayout(self)
        everything.setContentsMargins(24, 22, 24, 22)
        everything.setSpacing(4)
        head = QHBoxLayout()
        head.setSpacing(12)
        self.logo = Logo(52)
        self.logo.state = "watching"
        title = QLabel("desk-mentor")
        title.setObjectName("title")
        head.addWidget(self.logo)
        head.addWidget(title, 1)
        everything.addLayout(head)

        self.jobs = self._question(everything, "What should I do?", JOBS, last.get("job", "teach"))
        self.talks = self._question(everything, "How do we talk?", TALKS, last.get("talk", "voice"))
        self.brains = self._question(everything, "Who thinks?", BRAINS, last.get("brain", "claude"))

        self.privacy = QLabel()
        self.privacy.setObjectName("quiet")
        self.privacy.setWordWrap(True)
        everything.addSpacing(10)
        everything.addWidget(self.privacy)
        everything.addSpacing(10)
        self.button = QPushButton("Start")
        self.button.setObjectName("main")
        self.button.setDefault(True)
        self.button.clicked.connect(lambda: self.started.emit(self.choices()))
        everything.addWidget(self.button)
        self.update_privacy()

    def _question(self, layout, title, answers, chosen):
        layout.addSpacing(12)
        label = QLabel(title)
        label.setStyleSheet("font-weight: 600;")
        layout.addWidget(label)
        group = QButtonGroup(self)
        for text, value in answers.items():
            button = QRadioButton(text)
            button.value = value
            button.setChecked(value == chosen)
            group.addButton(button)
            layout.addWidget(button)
        group.buttonClicked.connect(lambda _button: self.update_privacy())
        return group

    def choices(self):
        return Choices(self.brains.checkedButton().value, self.talks.checkedButton().value,
                       self.jobs.checkedButton().value)

    def update_privacy(self):
        self.privacy.setText(privacy_text(self.choices()))
