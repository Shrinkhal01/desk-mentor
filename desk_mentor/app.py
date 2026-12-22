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

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import mac, status
from .engine import BRAINS, JOBS, TALKS, Choices, privacy_text, run_session
from .errors import MentorError
from .logo import app_icon, menu_bar_icon
from .settings import PROJECT_FOLDER, load_settings
from .window import KEEP_LONGER_SECONDS, KEEP_TEXT_SECONDS, Bar, Panel, StartWindow

RUN_FOLDER = PROJECT_FOLDER / "run"          # not on GitHub
CHOICES_FILE = RUN_FOLDER / "choices.json"
LOCK_FILE = RUN_FOLDER / "lock"
SHOW_FILE = RUN_FOLDER / "show"              # a second start asks the first one to show itself
SECONDS_TO_STOP = 6


class Messages(QObject):
    """Carries news from the working thread to the window."""
    arrived = Signal(str, str)


class App:
    def __init__(self):
        self.settings = load_settings()
        self.last = read_last_choices()
        self.messages = Messages()
        self.messages.arrived.connect(self.on_message)
        status.listeners.append(self.messages.arrived.emit)

        self.work = None      # the thread of the session
        self.eyes = None
        self.brain = None
        self.quitting = False
        self.stopping = False
        self.reply = []       # the sentences of the answer that is coming in
        self.code = []

        self.places = []
        self.forget_old_places = QTimer(singleShot=True)
        self.forget_old_places.timeout.connect(self.use_new_places)

        self.bar = Bar()
        self.panel = Panel()
        self.start_window = StartWindow(self.last)
        self.bar.clicked.connect(self.on_bar_clicked)
        self.bar.skip.connect(lambda: self.send(""))
        self.bar.moved.connect(self.tell_eyes_where_we_are)
        self.panel.sent.connect(self.send)
        self.panel.stop.connect(self.stop)
        self.panel.changed.connect(self.tell_eyes_where_we_are)
        self.start_window.started.connect(self.start)
        self.make_menu()

        self.watch_show_file = QTimer()
        self.watch_show_file.timeout.connect(self.show_if_asked)
        self.watch_show_file.start(700)

    def make_menu(self):
        self.menu = QMenu()
        self.start_action = QAction("Start a session...")
        self.start_action.triggered.connect(self.show_start_window)
        self.panel_action = QAction("Open the panel")
        self.panel_action.triggered.connect(self.show_panel)
        self.stop_action = QAction("End session")
        self.stop_action.triggered.connect(self.stop)
        self.home_action = QAction("Move the bar back to the top")
        self.home_action.triggered.connect(self.move_bar_home)
        self.quit_action = QAction("Quit desk-mentor")
        self.quit_action.triggered.connect(self.quit)
        for action in (self.start_action, self.panel_action, self.stop_action, None,
                       self.home_action, None, self.quit_action):
            self.menu.addSeparator() if action is None else self.menu.addAction(action)
        self.tray = QSystemTrayIcon(menu_bar_icon())
        self.tray.setToolTip("desk-mentor")
        self.tray.setContextMenu(self.menu)
        self.tray.show()
        self.update_menu()

    def update_menu(self):
        running = self.is_running()
        self.start_action.setEnabled(not running)
        self.panel_action.setEnabled(running)
        self.stop_action.setEnabled(running)

    # ---- windows

    def show_bar(self):
        self.bar.show()
        mac.float_everywhere(self.bar)

    def show_start_window(self):
        if not self.is_running():
            self.start_window.adjustSize()
            middle = self.bar.screen().availableGeometry().center()
            self.start_window.move(middle - self.start_window.rect().center())
            self.bring_up(self.start_window)

    def show_panel(self):
        if not self.panel.isVisible():
            self.panel.move(self.bar.center.x() - self.panel.width() // 2,
                            self.bar.geometry().bottom() + 60)
        self.bring_up(self.panel)
        self.panel.line.setFocus()

    def bring_up(self, window):
        window.show()
        mac.come_to_front()
        window.raise_()
        window.activateWindow()

    def on_bar_clicked(self):
        if not self.is_running():
            self.show_start_window()
        elif self.panel.isVisible():
            self.panel.hide()
        else:
            self.show_panel()

    def move_bar_home(self):
        self.bar.go_home()
        self.bar.refresh()

    def show_if_asked(self):
        if SHOW_FILE.exists():
            SHOW_FILE.unlink(missing_ok=True)
            self.show_bar()
            if not self.is_running():
                self.show_start_window()

    def tell_eyes_where_we_are(self):
        """The AI must not see our own window, and our changes are not your work."""
        if not self.eyes:
            return
        whole = QApplication.primaryScreen().geometry()

        def part_of_screen(x, y, width, height):
            left, top = (x - whole.x()) / whole.width(), (y - whole.y()) / whole.height()
            return left, top, left + width / whole.width(), top + height / whole.height()

        self.places = [part_of_screen(*window.frameGeometry().getRect())
                       for window in (self.bar, self.panel) if window.isVisible()]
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
        self.start_window.hide()
        self.panel.history.clear()
        self.panel.set_eyes_closed(False)
        self.bar.eyes_closed = False
        self.bar.it_speaks = choices.it_speaks
        if self.bar.hands_are_on != (choices.job == "work"):
            self.bar.hands_are_on = choices.job == "work"
            self.bar.go_home()
        self.bar.set_text(privacy_text(choices), seconds=KEEP_LONGER_SECONDS)
        self.show_bar()
        save_last_choices(choices)
        status.use_window()
        self.stopping = False
        self.work = threading.Thread(target=self.do_work, args=(choices,), daemon=True)
        self.work.start()
        self.update_menu()

    def do_work(self, choices):
        """This runs in the second thread. It must not touch the windows."""
        problem = ""
        try:
            run_session(choices, self.settings, self.on_session_start)
        except (EOFError, KeyboardInterrupt):
            pass  # you pressed End session
        except MentorError as error:
            problem = str(error)
        except Exception:
            traceback.print_exc()
            problem = f"Something broke. The details are in {RUN_FOLDER.name}/log.txt"
        status.set_state("off")
        status.tell("ended", problem)

    def on_session_start(self, eyes, brain):
        self.eyes = eyes
        self.brain = brain
        status.tell("eyes_ready")

    def send(self, text):
        if self.is_running():
            status.typed_lines.put(text)

    def stop(self):
        if self.is_running():
            self.stopping = True
            status.typed_lines.put(None)
            if self.brain:
                self.brain.interrupt()  # do not wait for an answer that nobody will read

    def quit(self):
        self.quitting = True
        if not self.is_running():
            QApplication.quit()
            return
        self.stop()
        QTimer.singleShot(SECONDS_TO_STOP * 1000, QApplication.quit)

    # ---- news from the session

    def on_message(self, kind, text):
        if kind == "state":
            self.bar.set_state(text)
        elif kind == "level":
            self.bar.sound.set_level(float(text))
        elif kind == "asking":  # DeskDive's Confirm card opens at the same place as our bar
            self.bar.hide() if text else self.show_bar()
        elif kind == "ok":
            self.bar.show_ok()
        elif kind == "eyes_ready":
            self.tell_eyes_where_we_are()
        elif kind == "you":
            self.panel.add("You", text)
        elif kind == "mentor_starts":
            self.reply, self.code = [], []
        elif kind == "mentor":
            self.reply.append(text)
            self.show_reply()
        elif kind == "code":
            self.code.append(text)
            self.show_reply()
        elif kind == "mentor_ends":
            self.panel.add("Mentor", " ".join(self.reply))
            for line in self.code:
                self.panel.add("Code", line)
            must_read = self.code or not self.bar.it_speaks
            self.show_reply(KEEP_LONGER_SECONDS if must_read else KEEP_TEXT_SECONDS)
            self.update_eyes()
        elif kind == "note" and not self.stopping:
            self.panel.add("Note", text)
            self.bar.set_text(text, seconds=KEEP_TEXT_SECONDS)
        elif kind == "ended":
            self.on_ended(text)

    def show_reply(self, seconds=None):
        self.bar.set_text(" ".join(self.reply), "\n".join(self.code), seconds)

    def update_eyes(self):
        closed = bool(self.eyes) and not self.eyes.open
        self.panel.set_eyes_closed(closed)
        self.bar.eyes_closed = closed
        self.bar.refresh()

    def on_ended(self, problem):
        self.work = self.eyes = self.brain = None
        self.panel.hide()
        self.bar.eyes_closed = False
        self.update_menu()
        if problem and not self.stopping:
            self.bar.set_text(f"PROBLEM: {problem}")
        else:
            self.bar.hide_text()
        if self.quitting:
            QApplication.quit()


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
        print("desk-mentor is already running. Look at the top of your screen.")
        return 0

    if options.in_background and (RUN_FOLDER / "log.txt").exists():
        os.truncate(RUN_FOLDER / "log.txt", 0)  # keep only the last start

    program = QApplication(sys.argv[:1])
    program.setApplicationName("desk-mentor")
    program.setWindowIcon(app_icon())
    program.setQuitOnLastWindowClosed(False)
    mac.hide_dock_icon()

    app = App()
    signal.signal(signal.SIGTERM, lambda *_: app.quit())  # ./start --restart asks us to close
    app.show_bar()
    if options.brain and options.talk and options.do:
        app.start(Choices(options.brain, options.talk, options.do))
    else:
        app.show_start_window()
    program.exec()
    # A thread may still wait for the internet. Nothing is left to save, so stop it hard.
    sys.stdout.flush()
    os._exit(0)
