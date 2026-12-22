"""The app, without a real screen."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from desk_mentor import app as app_file  # noqa: E402
from desk_mentor import status  # noqa: E402
from desk_mentor.engine import Choices  # noqa: E402
from desk_mentor.errors import MentorError  # noqa: E402
from desk_mentor.eyes import Eyes  # noqa: E402
from desk_mentor.keyboard import read_typed_line  # noqa: E402
from desk_mentor.window import BAR_WIDTH, WIDE_BAR  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    program = QApplication.instance() or QApplication([])
    for name in ("CHOICES_FILE", "SHOW_FILE"):
        monkeypatch.setattr(app_file, name, tmp_path / name)
    monkeypatch.setattr(status, "typed_lines", None)
    monkeypatch.setattr(status, "listeners", [])
    monkeypatch.setattr(status, "state", "off")
    mentor = app_file.App()
    mentor.program = program
    yield mentor
    mentor.bar.clock.stop()
    mentor.watch_show_file.stop()
    mentor.bar.hide()
    mentor.panel.hide()


def wait_until(app, ready, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        app.program.processEvents()
        if ready():
            return True
        time.sleep(0.01)
    return False


class Brain:
    interrupted = False

    def interrupt(self):
        self.interrupted = True


def pretend_session(monkeypatch, brain, eyes):
    """Repeats what you type, until you press End session."""
    def run(choices, settings, on_start):
        on_start(eyes, brain)
        status.set_state("listening")
        while True:
            words = read_typed_line()
            if words:
                status.tell("mentor_starts")
                status.tell("mentor", f"You said <b>{words}</b>.")
                status.tell("code", "x = 1")
                status.tell("mentor_ends")
            time.sleep(0.01)

    monkeypatch.setattr(app_file, "run_session", run)


TEACH = Choices("claude", "voice", "teach")


def test_a_whole_session_in_the_window(app, monkeypatch):
    brain, eyes = Brain(), Eyes({"max_side": 1600})
    pretend_session(monkeypatch, brain, eyes)
    app.start(TEACH)
    assert wait_until(app, lambda: app.bar.words.text() == "Listening")
    assert "Close bank pages" in app.bar.text.text()  # the privacy text comes first

    app.panel.line.setText("hello")
    app.panel.send_line()
    assert wait_until(app, lambda: app.bar.code.text() == "x = 1")
    assert app.bar.text.text() == "You said <b>hello</b>."
    assert "You said <b>hello</b>." in app.panel.history.toPlainText()  # shown, not used as HTML
    assert app.bar.width() == WIDE_BAR

    app.stop()
    assert wait_until(app, lambda: not app.is_running())
    assert brain.interrupted and app.bar.words.text() == "Click to start"
    assert app.bar.width() == BAR_WIDTH and app.bar.text.text() == ""
    assert app_file.read_last_choices() == {"brain": "claude", "talk": "voice", "job": "teach"}


def test_the_eyes_know_where_the_bar_is(app, monkeypatch):
    eyes = Eyes({"max_side": 1600})
    pretend_session(monkeypatch, Brain(), eyes)
    app.start(TEACH)
    assert wait_until(app, lambda: len(eyes.our_windows) == 1)
    left, top, right, bottom = eyes.our_windows[0]
    assert left < 0.5 < right and 0 <= top < bottom < 0.5
    app.stop()
    assert wait_until(app, lambda: not app.is_running())


def test_problems_are_shown_and_you_can_start_again(app, monkeypatch):
    def broken(choices, settings, on_start):
        raise MentorError("No Gemini key found.")

    monkeypatch.setattr(app_file, "run_session", broken)
    app.start(TEACH)
    assert wait_until(app, lambda: not app.is_running())
    assert "No Gemini key found." in app.bar.text.text()
    assert app.start_action.isEnabled()


def test_a_click_opens_the_panel_and_a_drag_moves_the_bar(app, monkeypatch):
    clicks = []
    app.bar.clicked.connect(lambda: clicks.append(1))
    app.on_bar_clicked = lambda: None
    app.start_window.show = lambda: None

    def mouse(kind, x, y):
        place = QPointF(x, y)
        event = QMouseEvent(kind, place, place, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(app.bar, event)

    mouse(QEvent.MouseButtonPress, 10, 10)
    mouse(QEvent.MouseButtonRelease, 10, 10)
    assert clicks == [1]
    before = app.bar.center
    mouse(QEvent.MouseButtonPress, 10, 10)
    mouse(QEvent.MouseMove, 90, 60)
    mouse(QEvent.MouseButtonRelease, 90, 60)
    assert clicks == [1] and app.bar.center.x() == before.x() + 80


def test_strange_saved_choices_are_ignored(app):
    app_file.CHOICES_FILE.write_text('{"brain": "robot", "talk": "text", "job": 3}')
    assert app_file.read_last_choices() == {"talk": "text"}
    app_file.CHOICES_FILE.write_text("not json")
    assert app_file.read_last_choices() == {}


def test_every_option_fits_in_the_start_window(app):
    app.start_window.show()
    app.program.processEvents()
    for group in (app.start_window.jobs, app.start_window.talks, app.start_window.brains):
        for button in group.buttons():
            assert button.sizeHint().width() <= app.start_window.width() - 48, button.text()
    app.start_window.hide()


def test_the_logo_changes_with_the_state():
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter

    from desk_mentor.logo import draw_logo
    QApplication.instance() or QApplication([])

    def picture(state, moment):
        image = QImage(80, 64, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        draw_logo(painter, QRectF(0, 0, 80, 64), state, moment)
        painter.end()
        return bytes(image.constBits())

    awake = picture("watching", 1)
    assert any(awake)
    assert picture("watching", 2) == awake
    assert picture("watching", 4.9) == picture("off", 0) != awake  # it blinks
    assert picture("thinking", 1) != awake
    assert picture("speaking", 0.3) != picture("speaking", 0.6)    # the waves move
