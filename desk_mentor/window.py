"""WINDOW: what you see. The eye with its label, the bar to type in, and the start window."""

import time
from functools import lru_cache

from PySide6.QtCore import QEvent, QObject, QPoint, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFontDatabase, QFontMetrics, QGuiApplication,
                           QPainter, QPen)
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QRadioButton, QVBoxLayout, QWidget)

from .engine import BRAINS, JOBS, TALKS, Choices, privacy_text
from .logo import WIDTH_FOR_HEIGHT, Pose, draw_eye

STATE_WORDS = {
    "off": "Off", "preparing": "Getting ready", "listening": "Listening",
    "hearing": "I hear you", "watching": "Watching", "looking": "Checking your work",
    "thinking": "Thinking", "speaking": "Speaking", "working": "Working, hands off please",
}
STOP_SIGN = "\u25a0"        # a small square: stop this answer, but not desk-mentor
EYE_HEIGHT = 34
EYE_ROOM = 6               # free space around the eye, for its soft shadow
CARD_WIDTH = 330
CARD_SIDE = 12
BAR_HEIGHT = 34
GOOD_SECONDS = 3           # how long it smiles when your code is fine
KEEP_TEXT_SECONDS = 9      # when it speaks
KEEP_LONGER_SECONDS = 30   # when you must read
SECONDS_BRIGHT = 5         # after this long without news, the eye becomes dim
DIM = 0.6
QUIET_STATES = ("listening", "watching", "closed", "off")
LABEL_STATES = ("preparing", "thinking", "working")  # a small word under the eye
LONGEST_LABEL = 40         # letters, so the label is always one line
FADE_MILLISECONDS = 160
MOVING_MILLISECONDS = 33   # 30 pictures a second while something moves
RESTING_MILLISECONDS = 100

LOOK = """
* { font-family: TEXT_FONT; font-size: 14px;
    color: #F2F2F2; }
QWidget#start { background: #1E1E1E; }
QLabel { background: transparent; }
QLabel#title { font-size: 18px; font-weight: 600; }
QLabel#quiet { color: #C5C5C5; font-size: 13px; }
QLabel#code { background: #171717; border: 1px solid #3A3A3A; border-radius: 3px; padding: 7px;
    color: #F4B69C; font-family: CODE_FONT; }
QLineEdit#bar { background: transparent; border: none; padding: 0 11px; font-size: 13px;
    selection-background-color: #77216F; }
QPushButton { background: #2C2C2C; border: 1px solid #3A3A3A; border-radius: 3px;
    padding: 6px 12px; }
QPushButton:hover { border-color: #E95420; }
QPushButton#main { background: #E95420; color: #1A0802; border: none; font-weight: 600;
    padding: 9px 18px; }
QPushButton#word { background: transparent; border: none; padding: 1px 0; font-size: 13px;
    color: #C5C5C5; }
QPushButton#first { background: transparent; border: none; padding: 1px 0; font-size: 13px;
    color: #E95420; font-weight: 600; }
QPushButton#first:hover { color: #FF7E4D; }
QPushButton#word:hover { color: #E95420; }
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


def draw_box(painter, area, border):
    """The same flat box for the label and for the bar."""
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(border), 1))
    painter.setBrush(QColor("#1E1E1E"))
    painter.drawRoundedRect(QRectF(area).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)


class Logo(QWidget):
    """The eye without any movement, for the start window."""

    def __init__(self, height):
        super().__init__()
        self.setFixedSize(round(height * WIDTH_FOR_HEIGHT) + 12, height + 12)
        self.pose = Pose()
        self.pose.move("watching", 0)

    def paintEvent(self, _event):
        painter = QPainter(self)
        draw_eye(painter, QRectF(self.rect()).adjusted(6, 6, -6, -6), self.pose,
                 self.devicePixelRatioF())
        painter.end()


class StopButton(QPushButton):
    """A small square. We draw it, because a letter would look different in each font."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(20, 20)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Stop this answer")
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#E95420" if self.underMouse() else "#C5C5C5"))
        painter.drawRoundedRect(QRectF(5.5, 5.5, 9, 9), 2, 2)
        painter.end()


def place_under(window, eye, used=0):
    """In the middle under the eye, or over it when there is no room. used is taken already."""
    area = eye.screen().availableGeometry()
    middle = eye.geometry().center().x() - window.width() // 2
    x = min(max(middle, area.left() + 8), area.right() - window.width() - 8)
    y = eye.geometry().bottom() + 4 + used
    if y + window.height() > area.bottom():
        y = eye.y() - window.height() - 4 - used
    window.move(x, y)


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
        self.pose = Pose()
        self.level = 0.0          # how loud you are, from 0 to 1
        self.good_until = 0.0
        self.has_problem = False
        self.pressed_at = None
        self.dragged = False

    def set_level(self, level):
        self.level = max(level, self.level * 0.85)  # fall slowly, so it looks calm

    def show_good(self):
        self.good_until = time.monotonic() + GOOD_SECONDS

    def wake_up(self):
        """It starts closed and then opens softly."""
        self.pose = Pose()
        self.pose.moment = time.monotonic()

    def move_on(self):
        """Glide a little further. Return True while something moves."""
        now = time.monotonic()
        is_moving = self.pose.move(self.state, now, self.level, now < self.good_until)
        if is_moving:
            self.update()
        return is_moving

    def paintEvent(self, _event):
        painter = QPainter(self)
        room = EYE_ROOM
        draw_eye(painter, QRectF(self.rect()).adjusted(room, room, -room, -room), self.pose,
                 self.devicePixelRatioF(), self.has_problem)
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
    """The words under the eye. Usually it is one short line with a small stop button.

    It comes when there is something to say, and goes away again.
    """

    pressed = Signal(str)  # the name of the button

    def __init__(self):
        super().__init__()
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.PlainText)
        self.stop_button = StopButton()
        self.stop_button.clicked.connect(lambda: self.pressed.emit(STOP_SIGN))
        first_line = QHBoxLayout()
        first_line.setSpacing(8)
        first_line.addWidget(self.message, 1)
        first_line.addWidget(self.stop_button, 0, Qt.AlignTop)

        self.code = QLabel()
        self.code.setObjectName("code")
        self.code.setWordWrap(True)
        self.code.setTextFormat(Qt.PlainText)

        self.row = QWidget()
        self.buttons = QHBoxLayout(self.row)
        self.buttons.setContentsMargins(0, 0, 0, 0)
        self.buttons.setSpacing(16)
        self.names = []
        self.is_label = False

        everything = QVBoxLayout(self)
        everything.setContentsMargins(CARD_SIDE, 6, CARD_SIDE, 6)
        everything.setSpacing(8)
        everything.addLayout(first_line)
        everything.addWidget(self.code)
        everything.addWidget(self.row, 0, Qt.AlignHCenter)

        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(FADE_MILLISECONDS)
        self.fade.finished.connect(self._after_fade)

    def set_content(self, message, code="", names=(), can_stop=False, is_label=False,
                    is_question=False):
        """Show these words and buttons. With nothing to show, the card goes away."""
        if not (message or code or names):
            self.fade_to(0)
            return
        # While the label changes its words, it never becomes smaller. That would be restless.
        smallest = self.width() if is_label and self.is_label and self.isVisible() else 0
        self.is_label = is_label
        self.message.setText(message)
        self.message.setStyleSheet(f"font-size: 13px; color: {'#C5C5C5' if is_label else '#F2F2F2'};")
        self.message.setAlignment(Qt.AlignVCenter | (Qt.AlignHCenter if is_label else Qt.AlignLeft))
        self.code.setText(code)
        self._set_buttons(list(names), is_question)
        self.message.setVisible(bool(message))
        self.stop_button.setVisible(can_stop)
        self.code.setVisible(bool(code))
        self.row.setVisible(bool(names))
        self._fit(smallest)
        self.fade_to(1)

    def _set_buttons(self, names, is_question):
        if names == self.names:
            return
        while self.buttons.count():
            self.buttons.takeAt(0).widget().deleteLater()
        for name in names:
            button = QPushButton(name)
            # When you must choose, the first answer is the one that we recommend.
            button.setObjectName("first" if is_question and name == names[0] else "word")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, name=name: self.pressed.emit(name))
            self.buttons.addWidget(button)
            button.show()  # a hidden button has no size, and the card would be too small
        self.names = names

    def _fit(self, smallest):
        """Short words get a small card. Long words get more lines, not a wider card."""
        self.message.ensurePolished()
        letters = QFontMetrics(self.message.font()).horizontalAdvance(self.message.text())
        stop = 28 if self.stop_button.isVisibleTo(self) else 0
        width = CARD_WIDTH if self.code.text() else letters + 2 * CARD_SIDE + 4 + stop
        if self.names:
            self.buttons.activate()
            width = max(width, self.buttons.sizeHint().width() + 2 * CARD_SIDE)
        self.setFixedWidth(min(CARD_WIDTH, max(width, smallest)))
        self.layout().activate()
        self.setFixedHeight(max(32, self.layout().heightForWidth(self.width()),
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

    def finish_fade(self):
        if self.fade.state() == QPropertyAnimation.Running:
            self.fade.stop()
            self.setWindowOpacity(self.fade.endValue())
            self._after_fade()

    def _after_fade(self):
        if self.fade.endValue() == 0:
            self.hide()

    def paintEvent(self, _event):
        painter = QPainter(self)
        draw_box(painter, self.rect(), "#3A3A3A")
        painter.end()


class Companion(QObject):
    """The eye and its card together. It decides what you see at each moment."""

    pressed = Signal(str)
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.eye = Eye()
        self.card = Card()
        self.bar = TypeBar()
        self.card.pressed.connect(self.pressed)
        self.eye.changed.connect(self._eye_moved)
        self.card.changed.connect(self.changed)
        self.bar.changed.connect(self.changed)

        self.state = "off"
        self.is_paused = False
        self.message = ""
        self.code = ""
        self.step = ""            # what it does right now, such as "Opening Notes"
        self.choices = []         # buttons that you must answer, such as "Use Claude"
        self.mouse_is_near = False
        self.near_since = None
        self.busy_until = 0.0     # until then the eye is bright
        self.is_still = False

        self.hide_words = QTimer(self, singleShot=True)
        self.hide_words.timeout.connect(self.clear)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)

    # ---- show and hide

    def show(self, place=None):
        if not self.eye.isVisible():
            self.eye.wake_up()
            self.eye.go_home()
            if place:
                self.eye.move(*place)
            self.eye.stay_on_screen()
        self.eye.show()
        self.clock.start(MOVING_MILLISECONDS)
        self.refresh()

    def hide(self):
        """Nothing stays on the screen, and nothing uses the processor."""
        self.clock.stop()
        self.hide_words.stop()
        self.bar.hide()
        self.card.fade.stop()
        self.card.hide()
        self.eye.hide()

    def windows(self):
        return [window for window in (self.eye, self.card, self.bar) if window.isVisible()]

    def stand_still(self, still):
        """While DeskDive does a step, not one point of our windows may change."""
        self.is_still = still
        if still:
            self.card.finish_fade()
        else:
            self.refresh()

    def open_bar(self):
        place_under(self.bar, self.eye)
        self.bar.show()
        self.refresh()

    def close_bar(self):
        if self.bar.isVisible():
            self.bar.hide()
            self.refresh()

    # ---- what it shows

    def set_state(self, state):
        self.state = state
        self.step = ""
        self.refresh()

    def set_step(self, step):
        self.step = step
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

    def label(self):
        """One short line about what it does, while it is busy or the mouse is near."""
        if self.bar.isVisible() and not self.mouse_is_near:
            return ""
        if self.is_paused:
            return "Paused" if self.mouse_is_near else ""
        if self.state in LABEL_STATES or self.mouse_is_near:
            words = self.step or STATE_WORDS.get(self.state, self.state)
            is_long = len(words) > LONGEST_LABEL
            return words[:LONGEST_LABEL - 1].rstrip() + "\u2026" if is_long else words
        return ""

    def button_names(self):
        if self.choices:
            return self.choices
        if self.mouse_is_near:
            return ["Type", "Go on" if self.is_paused else "Pause", "Stop"]
        return []

    def refresh(self):
        if self.is_still:
            return  # everything new is shown a moment later
        self.busy_until = time.monotonic() + SECONDS_BRIGHT
        self.eye.state = self.shown_state()
        self.eye.update()
        self.clock.setInterval(MOVING_MILLISECONDS)
        is_talking = self.state == "speaking" and bool(self.message)
        can_stop = (self.state == "thinking" or is_talking) and not self.is_paused
        self.card.set_content(self.message or self.label(), self.code, self.button_names(),
                              can_stop and not self.choices, is_label=not self.message,
                              is_question=bool(self.choices))
        self._place_all()

    def _place_all(self):
        """The bar is always directly under the eye, so it stays where you type."""
        place_under(self.bar, self.eye)
        place_under(self.card, self.eye, BAR_HEIGHT + 4 if self.bar.isVisible() else 0)

    def _eye_moved(self):
        self._place_all()
        self.changed.emit()

    # ---- many times a second

    def tick(self):
        if self.is_still:
            return
        self._look_for_the_mouse()
        self.eye.set_level(0)
        is_moving = self.eye.move_on()
        is_quiet = (self.shown_state() in QUIET_STATES and not self.message
                    and not self.mouse_is_near and time.monotonic() > self.busy_until)
        wanted = DIM if is_quiet else 1.0
        now = self.eye.windowOpacity()
        if abs(wanted - now) > 0.02:
            self.eye.setWindowOpacity(now + (wanted - now) * 0.15)
            is_moving = True
        # Nothing moves most of the time, and then it hardly uses the processor.
        self.clock.setInterval(MOVING_MILLISECONDS if is_moving else RESTING_MILLISECONDS)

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


class TypeBar(QWidget):
    """One slim line to type in, and nothing else.

    It opens under the eye and goes away as soon as you press Return or Escape.
    """

    sent = Signal(str)
    left = Signal()      # you do not want to type now
    changed = Signal()

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setStyleSheet(make_look())
        self.setFixedSize(CARD_WIDTH, BAR_HEIGHT)

        self.line = QLineEdit(self)
        self.line.setObjectName("bar")
        self.line.setGeometry(1, 1, CARD_WIDTH - 2, BAR_HEIGHT - 2)
        self.line.setPlaceholderText("Type, then press Return")
        self.line.returnPressed.connect(self.send_line)
        self.line.installEventFilter(self)

    def send_line(self):
        text = self.line.text().strip()
        self.line.clear()
        if text:
            self.sent.emit(text)
        else:
            self.left.emit()

    def eventFilter(self, _line, event):
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self.line.clear()
            self.left.emit()
            return True
        if event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self.update()  # the border shows if your keys go here
            if event.type() == QEvent.FocusOut and not self.line.text():
                self.left.emit()  # you clicked into another app
        return False

    def paintEvent(self, _event):
        painter = QPainter(self)
        draw_box(painter, self.rect(), "#E95420" if self.line.hasFocus() else "#3A3A3A")
        painter.end()

    def moveEvent(self, _event):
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
        self.logo = Logo(44)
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
