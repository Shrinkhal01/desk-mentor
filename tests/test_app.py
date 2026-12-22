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
    if mentor.is_running():  # let the pretend session end by itself
        status.typed_lines.put(None)
        mentor.work.join(2)
        program.processEvents()
    status.paused.clear()
    mentor.companion.hide()
    mentor.watch_show_file.stop()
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

    app.send("hello")
    assert wait_until(app, lambda: companion.card.isVisible())
    assert companion.card.message.text() == "You said <b>hello</b>."
    assert companion.card.code.text() == "x = 1"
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


TYPING = Choices("claude", "text", "work")


def start_typing_session(app, monkeypatch):
    pretend_session(monkeypatch, Brain(), Eyes({"max_side": 1600}))
    app.start(TYPING)
    assert wait_until(app, lambda: app.companion.bar.isVisible())
    return app.companion.bar


def test_typing_needs_only_one_slim_line(app, monkeypatch):
    """Issue 3: a big chat window covered the screen, for you and for the AI."""
    bar = start_typing_session(app, monkeypatch)
    assert bar.height() < 40 and bar.width() <= 330
    sent = []
    monkeypatch.setattr(app, "send", sent.append)
    bar.line.setText("  set an alarm ")
    bar.line.returnPressed.emit()
    assert sent == ["set an alarm"] and not bar.isVisible() and bar.line.text() == ""


def test_nothing_covers_the_screen_while_it_works(app, monkeypatch):
    bar = start_typing_session(app, monkeypatch)
    app.on_message("state", "working")
    assert not bar.isVisible()
    app.on_message("step", "Clicking")
    assert not bar.isVisible() and app.companion.card.height() < 40
    app.on_message("state", "listening")
    assert not bar.isVisible()  # not before it is your turn
    app.on_message("you", "hello")
    app.on_message("state", "working")
    app.on_message("state", "listening")
    assert bar.isVisible()


def test_words_that_you_are_typing_are_never_lost(app, monkeypatch):
    bar = start_typing_session(app, monkeypatch)
    bar.line.setText("half a sent")
    for state in ("looking", "watching", "speaking", "watching"):
        app.on_message("state", state)
        assert bar.isVisible() and bar.line.text() == "half a sent"


def test_the_eye_opens_the_bar_when_you_type_and_escape_closes_it(app, monkeypatch):
    from PySide6.QtGui import QKeyEvent
    bar = start_typing_session(app, monkeypatch)
    QApplication.sendEvent(bar.line, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
    assert not bar.isVisible()
    app.on_eye_clicked()
    assert bar.isVisible() and not status.paused.is_set()


def test_an_unused_bar_goes_away(app, monkeypatch):
    bar = start_typing_session(app, monkeypatch)
    monkeypatch.setattr(bar.line, "hasFocus", lambda: False)
    bar.line.setText("x")
    app.close_unused_bar()
    assert bar.isVisible()
    bar.line.clear()
    app.close_unused_bar()
    assert not bar.isVisible()


def test_nothing_of_ours_moves_while_a_step_runs(app, monkeypatch):
    """Issue 4: DeskDive refused every Confirm, because our eye had moved in the meantime."""
    pretend_session(monkeypatch, Brain(), Eyes({"max_side": 1600}))
    app.start(TEACH)
    assert wait_until(app, lambda: app.companion.state == "listening")
    app.on_message("state", "working")
    status.windows_are_still.clear()
    app.on_message("freeze", "yes")
    assert wait_until(app, status.windows_are_still.is_set)
    companion = app.companion

    def look():
        eye, card = companion.eye, companion.card
        return (eye.grab().toImage(), card.isVisible(), card.message.text(), card.geometry(),
                eye.windowOpacity(), card.windowOpacity())
    before = look()
    app.on_message("step", "Clicking")
    app.on_message("saying", "I need your OK.")
    for _ in range(30):
        companion.tick()
        app.program.processEvents()
        time.sleep(0.01)
    assert look() == before
    app.on_message("freeze", "")
    assert companion.card.message.text() == "I need your OK."


def test_after_a_pause_one_button_goes_on(app, monkeypatch):
    pretend_session(monkeypatch, Brain(), Eyes({"max_side": 1600}))
    app.start(TEACH)
    assert wait_until(app, lambda: app.companion.eye.isVisible())
    app.on_message("touched", "Paused, because you used the mouse or the keyboard.")
    assert app.companion.card.names == ["Continue", "Not now"]
    sent = []
    monkeypatch.setattr(app, "send", sent.append)
    app.on_button("Continue")
    assert sent == ["continue"] and app.companion.choices == []


def test_the_bar_does_not_compete_with_the_continue_button(app, monkeypatch):
    bar = start_typing_session(app, monkeypatch)
    app.on_message("you", "set an alarm")
    app.on_message("state", "working")
    app.on_message("touched", "Paused.")
    app.on_message("state", "listening")
    assert not bar.isVisible() and app.companion.card.names == ["Continue", "Not now"]
    app.on_button("Not now")
    assert bar.isVisible() and app.companion.choices == []


def test_the_buttons_come_with_the_mouse(app):
    companion = app.companion
    companion.show()
    companion.state = "watching"
    assert companion.button_names() == []
    companion.mouse_is_near = True
    companion.refresh()
    assert companion.card.names == ["Type", "Pause", "Stop"]
    assert companion.card.message.text() == "Watching"
    companion.set_paused(True)
    assert companion.card.names == ["Type", "Go on", "Stop"]
    letters = sum(companion.card.fontMetrics().horizontalAdvance(word)
                  for word in ["Type", "Go on", "Stop"])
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
    assert companion.eye.windowOpacity() < 0.65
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


def follow(pose, state, seconds, start=0.0, **details):
    """Play some seconds of a state, 30 pictures a second. Return the biggest single change."""
    biggest = 0
    for number in range(round(seconds * 30)):
        before = (pose.lid, pose.smile, pose.x, pose.y, *pose.bars)
        pose.move(state, start + number / 30, **details)
        after = (pose.lid, pose.smile, pose.x, pose.y, *pose.bars)
        biggest = max(biggest, max(abs(new - old) for new, old in zip(after, before)))
    return biggest


def test_each_state_has_its_own_calm_movement():
    from desk_mentor.logo import Pose
    pose = Pose()
    follow(pose, "watching", 3)
    assert pose.lid < 0.01 and not pose.move("watching", 3.0)   # open, and nothing moves
    assert follow(pose, "thinking", 2, start=3) < 0.3            # it glides and never jumps
    assert pose.y < -0.8 and max(pose.bars) < 0.5               # looks up, with three dots
    follow(pose, "hearing", 1, start=5, level=0.8)
    assert pose.bars[0] > 1.3
    follow(pose, "watching", 0.8, start=8, is_good=True)
    assert pose.smile > 0.9
    follow(pose, "closed", 1, start=9)
    assert pose.lid > 0.99


def test_it_blinks_only_while_it_waits():
    from desk_mentor.logo import BLINK_EVERY, Pose
    lids = []
    pose = Pose()
    for number in range(round(BLINK_EVERY * 30)):
        pose.move("listening", number / 30)
        lids.append(pose.lid)
    assert max(lids[60:]) > 0.9 and lids[-60] < 0.01
    assert follow(pose, "working", BLINK_EVERY) < 0.4 and pose.lid < 0.01


def test_the_eye_is_drawn_in_every_state():
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter

    from desk_mentor.logo import Pose, draw_eye
    QApplication.instance() or QApplication([])

    def picture(state, has_problem=False):
        pose = Pose()
        pose.move(state, 1.0)
        image = QImage(80, 64, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        draw_eye(painter, QRectF(6, 6, 64, 46), pose, 1.0, has_problem)
        painter.end()
        return bytes(image.constBits())

    pictures = {picture("watching"), picture("thinking"), picture("closed"), picture("working"),
                picture("watching", has_problem=True)}
    assert len(pictures) == 5 and all(any(one) for one in pictures)


def test_with_a_voice_you_read_only_what_you_hear(app, monkeypatch):
    pretend_session(monkeypatch, Brain(), Eyes({"max_side": 1600}))
    app.start(TEACH)
    assert wait_until(app, lambda: app.companion.state == "listening")
    for kind, text in (("mentor_starts", ""), ("mentor", "One."), ("saying", "One."),
                       ("mentor", "Two."), ("saying", "Two.")):
        app.on_message(kind, text)
    assert app.companion.card.message.text() == "Two."
    app.on_message("mentor_ends", "")
    assert app.reply == ["One.", "Two."]
    app.stop()
    assert wait_until(app, lambda: app.closed)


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
    assert card.message.text() == "Thinking" and card.height() < 40
    assert card.stop_button.isVisible() and card.names == []
    card.stop_button.click()
    assert stopped and app.is_running()

    app.companion.set_state("working")
    width = 0
    for step in ("Looking at the screen", "Clicking", "Opening a page with a very long name in it"):
        app.on_message("step", step)
        assert card.message.text()[:8] == step[:8] and card.height() < 40  # always one line
        assert card.width() >= width  # it never becomes smaller, so it is not restless
        width = card.width()
    app.stop()
    assert wait_until(app, lambda: app.closed)
