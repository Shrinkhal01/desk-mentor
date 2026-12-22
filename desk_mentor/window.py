"""WINDOW: what you see. The eye with its card, a panel to type in, and the start window."""

import time
from functools import lru_cache

from PySide6.QtCore import QObject, QPoint, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFontDatabase, QFontMetrics, QGuiApplication,
                           QPainter, QPen)
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QRadioButton, QTextBrowser, QVBoxLayout, QWidget)

from .engine import BRAINS, JOBS, TALKS, Choices, privacy_text
from .logo import WIDTH_FOR_HEIGHT, draw_logo

STATE_WORDS = {
    "off": "Off", "preparing": "Getting ready", "listening": "Listening",
    "hearing": "I hear you", "watching": "Watching", "looking": "Checking your work",
    "thinking": "Thinking", "speaking": "Speaking", "working": "Working",
}
STOP_SIGN = "\u25a0"        # a small square: stop this answer, but not desk-mentor
EYE_HEIGHT = 34
EYE_ROOM = 5               # free space around the eye, so it can grow when it hears you
CARD_WIDTH = 330
GOOD_SECONDS = 5           # how long the rays are green when your code is fine
KEEP_TEXT_SECONDS = 9      # when it speaks
KEEP_LONGER_SECONDS = 30   # when you must read
SECONDS_BRIGHT = 5         # after this long without news, the eye becomes dim
DIM = 0.45
QUIET_STATES = ("listening", "watching", "closed", "off")
LABEL_STATES = ("preparing", "thinking", "working")  # a small word under the eye
FADE_MILLISECONDS = 140
FRAME_MILLISECONDS = 80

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
QPushButton#word { background: transparent; border: none; padding: 1px 0; font-size: 13px;
    color: #C5C5C5; }
QPushButton#word:hover { color: #FF7E4D; }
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


class FloatingWindow(QWidget):
    """A window without a frame that stays on top and never takes the keyboard."""

    changed = Signal()  # it moved, or it got another size

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setStyleSheet(make_look())

    def moveEvent(self, _event):
        self.changed.emit()

    def resizeEvent(self, _event):
        self.changed.emit()

    def showEvent(self, _event):
        self.changed.emit()

    def hideEvent(self, _event):
        self.changed.emit()


class Eye(FloatingWindow):
    """Only the eye. It is all that you see most of the time.

    Click it to pause or to go on. Drag it to another place. A right click opens the menu.
    """

    clicked = Signal()
    menu_wanted = Signal(QPoint)
    dropped = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(round(EYE_HEIGHT * WIDTH_FOR_HEIGHT) + 2 * EYE_ROOM,
                          EYE_HEIGHT + 2 * EYE_ROOM)
        self.setCursor(Qt.PointingHandCursor)
        self.state = "off"
        self.level = 0.0          # how loud you are, from 0 to 1
        self.good_until = 0.0
        self.has_problem = False
        self.pressed_at = None
        self.dragged = False

    def set_level(self, level):
        self.level = max(level, self.level * 0.75)  # fall slowly, so it looks calm

    def show_good(self):
        self.good_until = time.monotonic() + GOOD_SECONDS

    def ray_colour(self):
        if self.has_problem:
            return "#FCE94F"
        return "#8AE234" if time.monotonic() < self.good_until else None

    def paintEvent(self, _event):
        painter = QPainter(self)
        grow = EYE_ROOM * min(1.0, self.level) if self.state in ("hearing", "listening") else 0
        room = EYE_ROOM - grow
        box = QRectF(self.rect()).adjusted(room, room, -room, -room)
        draw_logo(painter, box, self.state, time.monotonic(), self.devicePixelRatioF(),
                  self.ray_colour())
        painter.end()

    def go_home(self):
        """In the middle at the top, under the menu bar."""
        screen = self.screen().availableGeometry()
        self.move(screen.center().x() - self.width() // 2, screen.top() + 4)

    def stay_on_screen(self):
        """After a drag, or when a monitor is gone."""
        screen = (QGuiApplication.screenAt(self.geometry().center()) or self.screen())
        area = screen.availableGeometry()
        self.move(min(max(self.x(), area.left()), area.right() - self.width()),
                  min(max(self.y(), area.top()), area.bottom() - self.height()))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pressed_at = event.globalPosition().toPoint() - self.pos()
            self.dragged = False

    def mouseMoveEvent(self, event):
        if self.pressed_at is None:
            return
        place = event.globalPosition().toPoint() - self.pressed_at
        if self.dragged or (place - self.pos()).manhattanLength() > 5:
            self.dragged = True
            self.move(place)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        was_dragged = self.dragged
        self.pressed_at = None
        self.dragged = False
        if was_dragged:
            self.stay_on_screen()
            self.dropped.emit()
        else:
            self.clicked.emit()

    def contextMenuEvent(self, event):
        self.menu_wanted.emit(event.globalPos())


class Card(FloatingWindow):
    """The words next to the eye. It comes when there is something to say, and goes away."""

    pressed = Signal(str)  # the name of the button

    def __init__(self):
        super().__init__()
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.PlainText)
        self.code = QLabel()
        self.code.setObjectName("code")
        self.code.setWordWrap(True)
        self.code.setTextFormat(Qt.PlainText)
        self.state = QLabel()
        self.state.setObjectName("quiet")

        self.row = QWidget()
        self.buttons = QHBoxLayout(self.row)
        self.buttons.setContentsMargins(0, 0, 0, 0)
        self.buttons.setSpacing(14)
        self.buttons.addWidget(self.state)
        self.buttons.addStretch(1)
        self.names = []

        everything = QVBoxLayout(self)
        everything.setContentsMargins(14, 10, 14, 10)
        everything.setSpacing(8)
        everything.addWidget(self.message)
        everything.addWidget(self.code)
        everything.addWidget(self.row)

        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(FADE_MILLISECONDS)
        self.fade.finished.connect(self._after_fade)

    def set_content(self, message, code, state, names):
        """Show these words and buttons. With nothing to show, the card goes away."""
        if not (message or code or names or state):
            self.fade_to(0)
            return
        self.message.setText(message)
        self.code.setText(code)
        self.state.setText(state)
        self._set_buttons(names)
        self.message.setVisible(bool(message))
        self.code.setVisible(bool(code))
        self.row.setVisible(bool(names or state))
        self._fit()
        self.fade_to(1)

    def _set_buttons(self, names):
        if names == self.names:
            return
        while self.buttons.count() > 2:
            self.buttons.takeAt(2).widget().deleteLater()
        for name in names:
            button = QPushButton(name)
            button.setObjectName("word")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, name=name: self.pressed.emit(name))
            self.buttons.addWidget(button)
            button.show()  # a hidden button has no size, and the card would be too small
        self.names = list(names)

    def _fit(self):
        """Short words get a small card. Long words get more lines, not a wider card."""
        letters = QFontMetrics(self.message.font()).horizontalAdvance(self.message.text())
        width = min(CARD_WIDTH, letters + 32)
        if self.code.text():
            width = CARD_WIDTH
        if self.names or self.state.text():
            self.buttons.activate()
            width = max(width, self.buttons.sizeHint().width() + 28)
        self.setFixedWidth(max(width, 90))
        self.layout().activate()
        self.setFixedHeight(max(self.layout().heightForWidth(self.width()),
                                self.layout().minimumSize().height()))

    def fade_to(self, strength):
        is_there = self.isVisible() and self.fade.endValue() != 0
        if (strength == 1) == is_there:
            return
        self.fade.stop()
        if strength == 1 and not self.isVisible():
            self.setWindowOpacity(0)
            self.show()
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(float(strength))
        self.fade.start()

    def _after_fade(self):
        if self.fade.endValue() == 0:
            self.hide()

    def place_next_to(self, eye):
        """In the middle under the eye, or over it when there is no room."""
        area = eye.screen().availableGeometry()
        middle = eye.geometry().center().x() - self.width() // 2
        x = min(max(middle, area.left() + 8), area.right() - self.width() - 8)
        y = eye.geometry().bottom() + 4
        if y + self.height() > area.bottom():
            y = eye.y() - self.height() - 4
        self.move(x, y)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#3A3A3A"), 1))
        painter.setBrush(QColor("#1E1E1E"))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        painter.end()


class Companion(QObject):
    """The eye and its card together. It decides what you see at each moment."""

    pressed = Signal(str)
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.eye = Eye()
        self.card = Card()
        self.card.pressed.connect(self.pressed)
        self.eye.changed.connect(self._eye_moved)
        self.card.changed.connect(self.changed)

        self.state = "off"
        self.is_paused = False
        self.message = ""
        self.code = ""
        self.choices = []         # buttons that you must answer, such as "Use Claude"
        self.mouse_is_near = False
        self.near_since = None
        self.busy_until = 0.0     # until then the eye is bright

        self.hide_words = QTimer(self, singleShot=True)
        self.hide_words.timeout.connect(self.clear)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)

    # ---- show and hide

    def show(self, place=None):
        if not self.eye.isVisible():
            self.eye.go_home()
            if place:
                self.eye.move(*place)
            self.eye.stay_on_screen()
        self.eye.show()
        self.clock.start(FRAME_MILLISECONDS)
        self.refresh()

    def hide(self):
        """Nothing stays on the screen, and nothing uses the processor."""
        self.clock.stop()
        self.hide_words.stop()
        self.card.fade.stop()
        self.card.hide()
        self.eye.hide()

    def windows(self):
        return [window for window in (self.eye, self.card) if window.isVisible()]

    # ---- what it shows

    def set_state(self, state):
        self.state = state
        self.refresh()

    def set_paused(self, paused):
        self.is_paused = paused
        self.refresh()

    def say(self, message, code="", seconds=None, choices=(), problem=False):
        self.message, self.code, self.choices = message, code, list(choices)
        self.eye.has_problem = problem
        self.hide_words.stop()
        if seconds:
            self.hide_words.start(int(seconds * 1000))
        self.refresh()

    def clear(self):
        self.say("")

    def shown_state(self):
        return "closed" if self.is_paused else self.state

    def button_names(self):
        if self.choices:
            return self.choices
        if self.mouse_is_near:
            return ["Type", "Go on" if self.is_paused else "Pause", "Stop"]
        if self.state == "thinking":
            return [STOP_SIGN]
        return ["Skip"] if self.state == "speaking" and self.message else []

    def refresh(self):
        self.busy_until = time.monotonic() + SECONDS_BRIGHT
        self.eye.state = self.shown_state()
        words = "Paused" if self.is_paused else STATE_WORDS.get(self.state, self.state)
        has_label = self.state in LABEL_STATES and not self.message and not self.is_paused
        shows_state = self.mouse_is_near or has_label
        self.card.set_content(self.message, self.code, words if shows_state else "",
                              self.button_names())
        self.card.place_next_to(self.eye)
        self.eye.update()

    def _eye_moved(self):
        self.card.place_next_to(self.eye)
        self.changed.emit()

    # ---- many times a second

    def tick(self):
        self._look_for_the_mouse()
        self.eye.set_level(0)
        is_quiet = (self.shown_state() in QUIET_STATES and not self.message
                    and not self.mouse_is_near and time.monotonic() > self.busy_until)
        wanted = DIM if is_quiet else 1.0
        now = self.eye.windowOpacity()
        if abs(wanted - now) > 0.02:
            self.eye.setWindowOpacity(now + (wanted - now) * 0.25)
        self.eye.update()

    def _look_for_the_mouse(self):
        """The buttons come when the mouse rests on the eye, and go when it leaves."""
        mouse = QCursor.pos()
        areas = [self.eye.geometry()]
        if self.mouse_is_near and self.card.isVisible():
            areas.append(self.card.geometry().adjusted(-8, -8, 8, 8))
        is_near = any(area.contains(mouse) for area in areas)
        if is_near == self.mouse_is_near:
            self.near_since = None
            return
        self.near_since = self.near_since or time.monotonic()
        if time.monotonic() - self.near_since > (0.15 if is_near else 0.5):
            self.near_since = None
            self.mouse_is_near = is_near
            self.refresh()


class Panel(QWidget):
    """Opens with the button Type. You can type here and read what was said."""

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
        stop_button = QPushButton("Stop")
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
    closed = Signal()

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

    def closeEvent(self, _event):
        self.closed.emit()

    def update_privacy(self):
        self.privacy.setText(privacy_text(self.choices()))
