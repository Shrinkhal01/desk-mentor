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
from desk_mentor.errors import LimitError, MentorError  # noqa: E402
from desk_mentor.eyes import Eyes  # noqa: E402
from desk_mentor.keyboard import read_typed_line  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    program = QApplication.instance() or QApplication([])
    for name in ("CHOICES_FILE", "SHOW_FILE", "PLACE_FILE"):
        monkeypatch.setattr(app_file, name, tmp_path / name)
    monkeypatch.setattr(status, "typed_lines", None)
    monkeypatch.setattr(status, "listeners", [])
    monkeypatch.setattr(status, "state", "off")
    status.paused.clear()
    closed = []
    monkeypatch.setattr(app_file.QApplication, "quit", lambda: closed.append(1))
    mentor = app_file.App()
    mentor.program = program
    mentor.closed = closed
    yield mentor
    status.paused.clear()
    mentor.companion.hide()
    mentor.watch_show_file.stop()
    mentor.panel.hide()
    mentor.start_window.hide()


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
    """Repeats what you type, until you press Stop."""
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


def test_only_the_eye_is_there_until_something_is_said(app, monkeypatch):
    brain, eyes = Brain(), Eyes({"max_side": 1600})
    pretend_session(monkeypatch, brain, eyes)
    app.start(TEACH)
    companion = app.companion
    assert wait_until(app, lambda: companion.state == "listening")
    assert companion.eye.isVisible() and not companion.card.isVisible()
    assert companion.eye.width() < 60 and companion.eye.height() < 50

    app.panel.line.setText("hello")
    app.panel.send_line()
    assert wait_until(app, lambda: companion.card.isVisible())
    assert companion.card.message.text() == "You said <b>hello</b>."
    assert companion.card.code.text() == "x = 1"
    assert "You said <b>hello</b>." in app.panel.history.toPlainText()  # shown, not used as HTML
    companion.clear()
    assert wait_until(app, lambda: not companion.card.isVisible())
    app.stop()
    assert wait_until(app, lambda: app.closed)


def test_stop_makes_everything_disappear_at_once(app, monkeypatch):
    brain = Brain()
    pretend_session(monkeypatch, brain, Eyes({"max_side": 1600}))
    app.start(TEACH)
    assert wait_until(app, lambda: app.companion.state == "listening")
    app.companion.say("Something")
    app.stop()
    assert app.companion.windows() == [] and not app.companion.clock.isActive()
    assert brain.interrupted
    assert wait_until(app, lambda: app.closed) and not app.is_running()


def test_a_click_on_the_eye_pauses_and_goes_on(app, monkeypatch):
    pretend_session(monkeypatch, Brain(), Eyes({"max_side": 1600}))
    app.start(TEACH)
    assert wait_until(app, lambda: app.companion.state == "listening")
    eye = app.companion.eye

    def mouse(kind, x, y):
        place = QPointF(x, y)
        event = QMouseEvent(kind, place, place, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(eye, event)

    def click():
        mouse(QEvent.MouseButtonPress, 200, 200)
        mouse(QEvent.MouseButtonRelease, 200, 200)

    click()
    assert status.paused.is_set() and app.companion.shown_state() == "closed"
    click()
    assert not status.paused.is_set() and app.companion.shown_state() == "listening"

    before = eye.pos()  # a drag moves it, and does not pause
    mouse(QEvent.MouseButtonPress, 200, 200)
    mouse(QEvent.MouseMove, 150, 260)
    mouse(QEvent.MouseButtonRelease, 150, 260)
    assert not status.paused.is_set()
    assert (eye.x() - before.x(), eye.y() - before.y()) == (-50, 60)
    assert app_file.read_place() == (eye.x(), eye.y())
    app.stop()
    assert wait_until(app, lambda: app.closed)


def test_the_buttons_come_with_the_mouse(app):
    companion = app.companion
    companion.show()
    companion.state = "watching"
    assert companion.button_names() == []
    companion.mouse_is_near = True
    companion.refresh()
    assert companion.card.names == ["Type", "Pause", "Stop"]
    assert companion.card.state.text() == "Watching"
    companion.set_paused(True)
    assert companion.card.names == ["Type", "Go on", "Stop"]
    letters = sum(companion.card.fontMetrics().horizontalAdvance(word)
                  for word in ["Paused", "Type", "Go on", "Stop"])
    assert companion.card.width() > letters  # nothing is squeezed


def test_the_eye_becomes_dim_when_nothing_happens(app):
    companion = app.companion
    companion.show()
    companion.set_state("watching")
    companion.busy_until = 0
    monkey_near = companion._look_for_the_mouse
    companion._look_for_the_mouse = lambda: None
    for _ in range(40):
        companion.tick()
    assert companion.eye.windowOpacity() < 0.55
    companion.say("Look at line 2.")
    for _ in range(40):
        companion.tick()
    assert companion.eye.windowOpacity() > 0.9
    companion._look_for_the_mouse = monkey_near


def test_the_eyes_of_the_ai_do_not_see_our_windows(app, monkeypatch):
    eyes = Eyes({"max_side": 1600})
    pretend_session(monkeypatch, Brain(), eyes)
    app.start(TEACH)
    assert wait_until(app, lambda: len(eyes.our_windows) == 1)
    left, top, right, bottom = eyes.our_windows[0]
    assert left < 0.5 < right and 0 <= top < bottom < 0.2  # in the middle at the top
    app.stop()
    assert wait_until(app, lambda: app.closed)


def test_problems_are_shown_with_answers(app, monkeypatch):
    def broken(choices, settings, on_start):
        raise MentorError("No Gemini key found.")

    monkeypatch.setattr(app_file, "run_session", broken)
    app.start(TEACH)
    assert wait_until(app, lambda: not app.is_running())
    assert app.companion.card.message.text() == "No Gemini key found."
    assert app.companion.card.names == ["Try again", "Settings", "Close"] and not app.closed
    app.on_button("Close")
    assert app.closed and app.companion.windows() == []


def test_when_gemini_is_used_up_claude_can_take_over(app, monkeypatch):
    started = []

    def used_up(choices, settings, on_start):
        started.append(choices)
        raise LimitError("Gemini's free limit is used up until 1:30 PM.")

    monkeypatch.setattr(app_file, "run_session", used_up)
    monkeypatch.setattr(app_file.hearing, "is_downloaded", lambda: False)
    app.start(Choices("gemini", "voice", "work"))
    assert wait_until(app, lambda: app.companion.card.names == ["Use Claude", "Close"])
    app.on_button("Use Claude")
    assert wait_until(app, lambda: len(started) == 2)
    assert started[1] == Choices("claude", "listen", "work")  # you type, because Gemini was the ears
    assert wait_until(app, lambda: not app.is_running())


def test_closing_the_start_window_leaves_nothing_behind(app):
    app.show_start_window()
    app.start_window.close()
    assert app.closed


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


def test_a_small_label_says_what_it_does_and_stops_only_this_answer(app, monkeypatch):
    brain = Brain()
    stopped = []
    brain.interrupt = lambda: stopped.append(1)
    pretend_session(monkeypatch, brain, Eyes({"max_side": 1600}))
    app.start(TEACH)
    assert wait_until(app, lambda: app.companion.state == "listening")
    app.companion.set_state("thinking")
    card = app.companion.card
    assert wait_until(app, lambda: card.isVisible())
    assert card.state.text() == "Thinking" and card.names == ["\u25a0"] and card.height() < 48
    app.on_button("\u25a0")
    assert stopped and app.is_running()
    app.stop()
    assert wait_until(app, lambda: app.closed)
