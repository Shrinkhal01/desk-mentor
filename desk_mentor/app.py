"""APP: runs desk-mentor in the background, with its own logo and window.

The work happens in a second thread, so the window never freezes. The work tells the window
what happens through status.py, and the window sends your typed words back through a queue.
"""

import fcntl
import json
import os
import signal
import sys
import threading
import traceback

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import hearing, mac, status
from .engine import BRAINS, JOBS, TALKS, Choices, privacy_text, run_session
from .errors import LimitError, MentorError
from .logo import app_icon, menu_bar_icon
from .settings import PROJECT_FOLDER, load_settings
from .window import (KEEP_LONGER_SECONDS, KEEP_TEXT_SECONDS, STOP_SIGN, Companion,
                     StartWindow)

RUN_FOLDER = PROJECT_FOLDER / "run"          # not on GitHub
CHOICES_FILE = RUN_FOLDER / "choices.json"
PLACE_FILE = RUN_FOLDER / "place.json"
LOCK_FILE = RUN_FOLDER / "lock"
SHOW_FILE = RUN_FOLDER / "show"              # a second start asks the first one to show itself
SECONDS_TO_STOP = 6
DOING_SECONDS = 3
BUSY_STATES = ("thinking", "speaking")
STILL_MILLISECONDS = 40
BAR_WAITS_SECONDS = 10       # then an unused bar goes away. A click on the eye brings it back
KEEP_SUBTITLE_SECONDS = 2.5  # you have already heard it


class Messages(QObject):
    """Carries news from the working thread to the window."""
    arrived = Signal(str, str)


class App:
    def __init__(self):
        self.settings = load_settings()
        self.messages = Messages()
        self.messages.arrived.connect(self.on_message)
        status.listeners.append(self.messages.arrived.emit)

        self.choices = None
        self.work = None      # the thread of the session
        self.eyes = None
        self.brain = None
        self.stopping = False
        self.after_stop = "quit"  # or "settings", when you want to choose again
        self.reply = []       # the sentences of the answer that is coming in
        self.code = []
        self.heard = ""       # the sentence that you hear right now

        self.is_first_turn = self.is_your_turn = True
        self.hide_bar_later = QTimer(singleShot=True)
        self.hide_bar_later.timeout.connect(self.close_unused_bar)

        self.places = []
        self.forget_old_places = QTimer(singleShot=True)
        self.forget_old_places.timeout.connect(self.use_new_places)

        self.companion = Companion()
        self.start_window = StartWindow(read_last_choices())
        self.companion.pressed.connect(self.on_button)
        self.companion.changed.connect(self.tell_eyes_where_we_are)
        self.companion.eye.clicked.connect(self.on_eye_clicked)
        self.companion.eye.menu_wanted.connect(lambda place: self.menu.popup(place))
        self.companion.eye.dropped.connect(self.save_place)
        self.companion.bar.sent.connect(self.send_typed)
        self.companion.bar.left.connect(self.close_bar)
        self.start_window.started.connect(self.start)
        self.start_window.closed.connect(self.on_start_window_closed)
        self.make_menu()

        self.watch_show_file = QTimer()
        self.watch_show_file.timeout.connect(self.show_if_asked)
        self.watch_show_file.start(700)

    def make_menu(self):
        """The same menu opens from the menu bar, and with a right click on the eye."""
        self.menu = QMenu()
        self.pause_action = self.menu.addAction("Pause", self.change_pause)
        self.type_action = self.menu.addAction("Type...", self.open_bar)
        self.eyes_action = self.menu.addAction("Close its eyes", self.change_eyes)
        self.menu.addAction("Show what was said", self.show_log)
        self.menu.addAction("Change settings...", self.change_settings)
        self.menu.addAction("Move the eye to its corner", self.move_eye_home)
        self.menu.addSeparator()
        self.menu.addAction("Stop desk-mentor", self.stop)
        self.menu.aboutToShow.connect(self.update_menu)
        self.tray = QSystemTrayIcon(menu_bar_icon())
        self.tray.setToolTip("desk-mentor")
        self.tray.setContextMenu(self.menu)
        self.tray.show()

    def update_menu(self):
        self.pause_action.setText("Go on" if status.paused.is_set() else "Pause")
        self.pause_action.setEnabled(self.is_running())
        self.type_action.setEnabled(self.is_running())
        can_see = self.eyes is None or self.eyes.open
        self.eyes_action.setText("Close its eyes" if can_see else "Open its eyes")
        self.eyes_action.setEnabled(self.is_running())

    # ---- windows

    def show_start_window(self):
        self.companion.hide()
        self.start_window.adjustSize()
        middle = self.start_window.screen().availableGeometry().center()
        self.start_window.move(middle - self.start_window.rect().center())
        self.bring_up(self.start_window)

    # ---- typing

    def you_type(self):
        """True if you chose to type in this session, and not to speak."""
        return self.choices is not None and not self.choices.you_speak

    def open_bar(self, take_keys=True):
        self.hide_bar_later.stop()
        self.companion.open_bar()
        mac.float_everywhere(self.companion.bar)
        if take_keys:
            mac.take_keys(self.companion.bar)
            self.companion.bar.activateWindow()
            self.companion.bar.line.setFocus()
        else:
            self.hide_bar_later.start(BAR_WAITS_SECONDS * 1000)

    def close_bar(self):
        if self.companion.bar.isVisible():
            self.companion.close_bar()
            mac.give_keys_back()

    def close_unused_bar(self):
        bar = self.companion.bar
        if not bar.line.hasFocus() and not bar.line.text():
            self.close_bar()

    def send_typed(self, text):
        self.close_bar()
        self.companion.clear()
        self.send(text)

    def on_eye_clicked(self):
        """When you speak, a click means pause. When you type, it opens the bar."""
        if not self.you_type() or status.paused.is_set():
            self.change_pause()
        elif self.companion.bar.isVisible():
            self.close_bar()
        else:
            self.open_bar()

    def change_eyes(self):
        self.send("close your eyes" if self.eyes and self.eyes.open else "open your eyes")

    def show_log(self):
        """The whole conversation is in this file. It is not on the screen all the time."""
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(RUN_FOLDER / "log.txt")))

    def bring_up(self, window):
        window.show()
        mac.come_to_front()
        window.raise_()
        window.activateWindow()

    def on_start_window_closed(self):
        if not self.is_running():
            QApplication.quit()  # you do not want it now, so nothing stays behind

    def move_eye_home(self):
        self.companion.eye.go_home()
        self.save_place()

    def save_place(self):
        eye = self.companion.eye
        PLACE_FILE.write_text(json.dumps([eye.x(), eye.y()]), encoding="utf-8")

    def show_if_asked(self):
        if SHOW_FILE.exists():
            SHOW_FILE.unlink(missing_ok=True)
            if self.is_running():
                self.companion.refresh()
            else:
                self.show_start_window()

    def tell_eyes_where_we_are(self):
        """The AI must not see our own windows, and our changes are not your work."""
        if not self.eyes:
            return
        whole = QApplication.primaryScreen().geometry()

        def part_of_screen(x, y, width, height):
            left, top = (x - whole.x()) / whole.width(), (y - whole.y()) / whole.height()
            return left, top, left + width / whole.width(), top + height / whole.height()

        self.places = [part_of_screen(*window.frameGeometry().getRect())
                       for window in self.companion.windows()]
        # The screen needs a moment to show the change, so hide the old place a little longer.
        self.eyes.our_windows = self.eyes.our_windows + self.places
        self.forget_old_places.start(400)

    def use_new_places(self):
        if self.eyes:
            self.eyes.our_windows = list(self.places)

    # ---- the session

    def is_running(self):
        return self.work is not None

    def start(self, choices):
        if self.is_running():
            return
        self.choices = choices
        self.start_window.hide()
        self.is_first_turn = self.is_your_turn = True
        status.paused.clear()
        self.companion.set_paused(False)
        self.companion.is_still = False
        self.companion.clear()
        self.companion.show(read_place())
        for window in (self.companion.eye, self.companion.card):
            mac.float_everywhere(window)
        save_last_choices(choices)
        status.use_window()
        self.stopping = False
        self.after_stop = "quit"
        self.work = threading.Thread(target=self.do_work, args=(choices,), daemon=True)
        self.work.start()

    def do_work(self, choices):
        """This runs in the second thread. It must not touch the windows."""
        problem = kind = ""
        try:
            run_session(choices, self.settings, self.on_session_start)
        except (EOFError, KeyboardInterrupt):
            pass  # you pressed Stop
        except LimitError as error:
            problem, kind = str(error), "limit"
        except MentorError as error:
            problem = str(error)
        except Exception:
            traceback.print_exc()
            problem = f"Something broke. The details are in {RUN_FOLDER.name}/log.txt"
        status.set_state("off")
        status.tell("limit" if kind else "ended", problem)

    def on_session_start(self, eyes, brain):
        self.eyes = eyes
        self.brain = brain
        status.tell("eyes_ready")

    def send(self, text):
        if self.is_running():
            status.typed_lines.put(text)

    def change_pause(self):
        """No microphone and no pictures, until you want it again."""
        if not self.is_running():
            return
        if status.paused.is_set():
            status.paused.clear()
        else:
            status.paused.set()
            self.send("")  # it also stops talking
        self.companion.clear()
        self.companion.set_paused(status.paused.is_set())

    def stop_this_answer(self):
        """You changed your mind. desk-mentor stays, and listens again."""
        self.companion.clear()
        self.send("")
        if self.brain:
            self.brain.interrupt()

    def change_settings(self):
        if self.is_running():
            self.stop("settings")
        else:
            self.show_start_window()

    def stop(self, after="quit"):
        """Everything disappears at once. The rest is cleaned up behind the scenes."""
        self.after_stop = after
        self.companion.hide()
        if not self.is_running():
            self.on_ended("")
            return
        self.stopping = True
        status.paused.clear()
        status.typed_lines.put(None)
        if self.brain:
            self.brain.interrupt()  # do not wait for an answer that nobody will read
        if after == "quit":
            QTimer.singleShot(SECONDS_TO_STOP * 1000, QApplication.quit)

    def on_button(self, name):
        if name == "Type":
            self.open_bar()
        elif name == "Continue":
            self.companion.clear()
            self.send("continue")
        elif name == "Not now":
            self.companion.clear()
            if self.you_type():
                self.open_bar()
        elif name in ("Pause", "Go on"):
            self.change_pause()
        elif name == STOP_SIGN:
            if self.companion.state == "speaking":
                self.send("")  # the answer is ready, so only the voice must stop
            else:
                self.stop_this_answer()
        elif name == "Try again":
            self.start(self.choices)
        elif name == "Use Claude":
            self.start(without_gemini(self.choices))
        elif name == "Settings":
            self.show_start_window()
        else:  # Stop or Close
            self.stop()

    # ---- news from the session

    def on_message(self, kind, text):
        if self.stopping and kind not in ("ended", "limit"):
            return
        if kind == "state":
            self.companion.set_state(text)
            self.open_or_close_bar(text)
            for window in (self.companion.eye, self.companion.card):
                mac.let_clicks_through(window, text == "working")
        elif kind == "doing":  # it began while you are still talking
            self.companion.say(text, seconds=DOING_SECONDS)
        elif kind == "step":
            self.companion.set_step(text)
        elif kind == "level":
            self.companion.eye.set_level(float(text))
        elif kind == "freeze":
            self.companion.stand_still(bool(text))
            if text:  # the screen needs a moment to show the last change
                QTimer.singleShot(STILL_MILLISECONDS, status.windows_are_still.set)
        elif kind == "touched":
            self.is_your_turn = False  # first this one question, without the bar
            self.companion.say(text, choices=["Continue", "Not now"])
        elif kind == "ok":
            self.companion.eye.show_good()
        elif kind == "eyes_ready":
            self.tell_eyes_where_we_are()
        elif kind == "you":
            self.is_your_turn = True  # after the answer
            self.companion.clear()  # the old answer is finished
        elif kind == "mentor_starts":
            self.reply, self.code, self.heard = [], [], ""
        elif kind == "mentor":
            self.reply.append(text)
            if not self.choices.it_speaks:
                self.show_reply()
        elif kind == "saying":  # like the subtitles of a film: only what you hear now
            self.heard = text
            self.show_reply()
        elif kind == "code":
            self.code.append(text)
            self.show_reply()
        elif kind == "mentor_ends":
            must_read = self.code or not self.choices.it_speaks
            self.show_reply(KEEP_LONGER_SECONDS if must_read else KEEP_SUBTITLE_SECONDS)
        elif kind == "note":
            self.companion.say(text, seconds=KEEP_TEXT_SECONDS)
        elif kind == "ended":
            self.on_ended(text)
        elif kind == "limit":
            self.on_ended(text, ["Use Claude", "Close"])

    def show_reply(self, seconds=None):
        words = self.heard if self.choices.it_speaks and self.heard else " ".join(self.reply)
        self.companion.say(words, "\n".join(self.code), seconds)

    def open_or_close_bar(self, state):
        """When you type, the bar comes when it is your turn. It is never there while it works."""
        bar = self.companion.bar
        if state == "working" or (state in BUSY_STATES and not bar.line.text()):
            self.close_bar()
        elif state in ("listening", "watching") and self.you_type() and self.is_your_turn:
            # Take the keys only at the start and after work on the Mac. Otherwise you may be
            # typing in your own app right now.
            self.open_bar(take_keys=self.is_first_turn or self.choices.job == "work")
            self.is_your_turn = self.is_first_turn = False

    def on_ended(self, problem, answers=("Try again", "Settings", "Close")):
        was_stopping = self.stopping
        self.stopping = False
        self.work = self.eyes = self.brain = None
        if problem and not was_stopping:
            self.companion.show()
            self.companion.say(problem, choices=answers, problem=True)
        elif self.after_stop == "settings":
            self.show_start_window()
        else:
            QApplication.quit()


def without_gemini(choices):
    """The same session with Claude. If only Gemini can write down your speech, you type."""
    talk = choices.talk
    if choices.you_speak and not hearing.is_downloaded():
        talk = "listen" if choices.it_speaks else "text"
    return Choices("claude", talk, choices.job)


def read_place():
    """Where you put the eye last time."""
    try:
        x, y = json.loads(PLACE_FILE.read_text(encoding="utf-8"))
        return int(x), int(y)
    except (OSError, ValueError, TypeError):
        return None


def read_last_choices():
    """Your last choices, or nothing if the file is missing or strange."""
    try:
        last = json.loads(CHOICES_FILE.read_text(encoding="utf-8"))
        allowed = {"brain": BRAINS, "talk": TALKS, "job": JOBS}
        return {name: last[name] for name in allowed if last.get(name) in allowed[name].values()}
    except (OSError, ValueError, AttributeError):
        return {}


def save_last_choices(choices):
    CHOICES_FILE.write_text(json.dumps(vars(choices)), encoding="utf-8")


def run_app(options):
    RUN_FOLDER.mkdir(exist_ok=True)
    lock = open(LOCK_FILE, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        SHOW_FILE.touch()
        print("desk-mentor is already running. Look for the eye on your screen.")
        return 0

    if options.in_background and (RUN_FOLDER / "log.txt").exists():
        os.truncate(RUN_FOLDER / "log.txt", 0)  # keep only the last start

    program = QApplication(sys.argv[:1])
    program.setApplicationName("desk-mentor")
    program.setWindowIcon(app_icon())
    program.setQuitOnLastWindowClosed(False)
    mac.hide_dock_icon()

    app = App()
    signal.signal(signal.SIGTERM, lambda *_: app.stop())  # ./start --restart asks us to close
    if options.brain and options.talk and options.do:
        app.start(Choices(options.brain, options.talk, options.do))
        app.companion.say(privacy_text(app.choices), seconds=KEEP_TEXT_SECONDS)
    else:
        app.show_start_window()
    program.exec()
    # A thread may still wait for the internet. Nothing is left to save, so stop it hard.
    sys.stdout.flush()
    os._exit(0)
