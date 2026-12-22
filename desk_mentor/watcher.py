"""WATCHER: looks at your screen while you work, and tells you about mistakes.

Looking is free, because it happens on your Mac. Asking the AI is not free. So we ask only
when the screen has really changed and you have stopped typing for a moment.
"""

import queue
import threading
import time
import traceback

import numpy as np

from . import status
from .errors import LimitError, MentorError
from .eyes import to_pixels
from .mac import seconds_since_input

LOOK_EVERY_SECONDS = 1.0
SMALL_SIZE = (800, 520)       # small grey pictures are enough to see a change
DIFFERENT = 40                # how much a pixel must change to count
CURSOR_PIXELS = 15            # a blinking cursor changes about this many pixels
ENOUGH_PIXELS = 40            # about one new word
LONGEST_TYPING_SECONDS = 45   # look anyway if you never stop typing
PROBLEMS_BEFORE_RESTING = 3
REST_SECONDS = 20             # then it tries only this often, until it works again
QUIET_SECONDS = 5             # after this long without a key or the mouse, it looks less often
SECONDS_BETWEEN_QUIET_LOOKS = 10
TERMINAL_SECONDS = 0.3        # Terminal needs a moment to show a new line

CHECK = """(This is an automatic look at my screen. I did not say anything.)
Compare it with what I am trying to do. Answer in exactly one of these ways:
OK
STOP: one or two short sentences. Say where the mistake is and give a small hint, not the answer.
GOOD: one short sentence. Only when I have just finished a whole part correctly.
If you are not sure, or I am in the middle of a line, answer OK. Most of the time the answer is OK."""


class Hint(str):
    """Words from the teacher, not from you."""


class ChangeDetector:
    """Decides when it is worth asking the AI."""

    def __init__(self, pause_seconds, seconds_between_checks):
        self.pause_seconds = pause_seconds
        self.seconds_between_checks = seconds_between_checks
        self.last_check = -1000
        self.start_again()

    def start_again(self):
        """Forget the old picture. The next one is the new starting point."""
        self.checked = None
        self.checked_before = None
        self.previous = None
        self.moved_at = 0
        self.has_change = False  # something is new, but it was not checked yet
        self.started_at = None

    def add(self, picture, now):
        """Give it a small grey picture. It returns True when the AI should look."""
        if self.checked is None:
            self.checked = picture.copy()
            self.previous = picture.copy()
            return False

        if changed_pixels(picture, self.previous) > CURSOR_PIXELS:
            self.moved_at = now
            if self.started_at is None:
                self.started_at = now
        self.previous = picture.copy()

        self.has_change = changed_pixels(picture, self.checked) >= ENOUGH_PIXELS
        if not self.has_change:
            self.started_at = None
            return False
        if now - self.last_check < self.seconds_between_checks:
            return False

        stopped_typing = now - self.moved_at >= self.pause_seconds
        typing_for_long = (self.started_at is not None
                           and now - self.started_at >= LONGEST_TYPING_SECONDS)
        if not stopped_typing and not typing_for_long:
            return False

        self.checked_before = self.checked
        self.checked = picture.copy()
        self.has_change = False
        self.started_at = None
        self.last_check = now
        return True

    def was_not_checked(self):
        """The AI did not answer, so this change is still new."""
        self.checked = self.checked_before
        self.has_change = True

    def ignore_change(self, before, after):
        """We changed the screen ourselves. That must not count as your work."""
        if self.checked is None:
            return
        ours = find_changes(before, after)
        self.checked = np.where(ours, after, self.checked)
        self.previous = np.where(ours, after, self.previous)

    def ignore_areas(self, picture, areas):
        """Our window moved or changed its size. Take these parts from the new picture."""
        if self.checked is None:
            return
        height, width = picture.shape
        for area in areas:
            left, top, right, bottom = to_pixels(area, width, height)
            for old in (self.checked, self.previous):
                old[top:bottom, left:right] = picture[top:bottom, left:right]


def find_changes(one, two):
    difference = np.abs(one.astype(np.int16) - two.astype(np.int16))
    return difference > DIFFERENT


def changed_pixels(one, two):
    return int(np.count_nonzero(find_changes(one, two)))


def make_small(photo):
    return np.array(photo.small_grey(SMALL_SIZE))


def read_answer(answer):
    """Return the hint, or an empty string when everything is fine."""
    answer = answer.strip()
    for mark in ("STOP:", "GOOD:"):
        if mark in answer:
            return answer.split(mark, 1)[1].strip()
    if answer.upper().startswith("OK"):
        return ""
    return answer


class Watcher:
    def __init__(self, eyes, brain, settings):
        self.eyes = eyes
        self.brain = brain
        self.detector = ChangeDetector(settings["pause_seconds"],
                                       settings["seconds_between_checks"])
        self.hints = queue.Queue()
        self.brain_lock = threading.Lock()  # the brain can do only one thing at a time
        self.finished = threading.Event()
        self.must_start_again = threading.Event()
        self.hidden_before = []
        self.last_look = -1000
        self.seconds_since_input = seconds_since_input
        self.watching = False
        self.checks_done = 0
        self.problems = 0

    def start(self):
        if self.watching:
            return
        self.watching = True
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self.finished.set()

    def next_hint(self):
        """Return a waiting hint, or None. It never waits."""
        try:
            return self.hints.get_nowait()
        except queue.Empty:
            return None

    def after_talking(self):
        """We just talked, so old hints are out of date."""
        while self.next_hint():
            pass
        self.must_start_again.set()

    def _run(self):
        while not self.finished.wait(self._seconds_to_wait()):
            if status.paused.is_set():
                self.must_start_again.set()
                continue
            try:
                self.look_once(time.monotonic())
                if not self.detector.has_change:
                    self._it_works()  # nothing waits for an answer
            except LimitError as error:
                self.hints.put(Hint(f"I cannot watch any more. {error}"))
                self.watching = False
                return
            except Exception as error:
                if self.finished.is_set():
                    return  # the brain was closed while it was looking. That is fine.
                self._after_problem(error)

    def _seconds_to_wait(self):
        return REST_SECONDS if self.problems >= PROBLEMS_BEFORE_RESTING else LOOK_EVERY_SECONDS

    def _after_problem(self, error):
        """The internet may be gone for a moment. Tell it once, and try again more slowly."""
        if not isinstance(error, MentorError):
            traceback.print_exc()  # it goes to run/log.txt
            error = "Something broke inside me."
        self.problems += 1
        if self.problems == PROBLEMS_BEFORE_RESTING:
            self.hints.put(Hint(f"I cannot see your work right now. {error} I'll keep trying."))

    def _it_works(self):
        if self.problems >= PROBLEMS_BEFORE_RESTING:
            self.hints.put(Hint("I can see your work again."))
        self.problems = 0

    def look_once(self, now):
        if self.must_start_again.is_set():
            self.must_start_again.clear()
            self.detector.start_again()
        if not self.eyes.open:
            return

        if self._nothing_can_be_new(now):
            return
        self.last_look = now
        photo = self.eyes.take_photo()
        small = make_small(photo)
        if photo.hidden_areas != self.hidden_before:  # our own window is not your work
            self.detector.ignore_areas(small, self.hidden_before + photo.hidden_areas)
            self.hidden_before = photo.hidden_areas
        if not self.detector.add(small, now):
            return

        with self.brain_lock:
            if self.finished.is_set():
                return
            self.checks_done += 1
            status.change_state("watching", "looking")
            try:
                hint = read_answer(self.brain.check(CHECK, self.eyes.encode(photo)))
            except Exception:
                self.detector.was_not_checked()
                raise
            finally:
                status.change_state("looking", "watching")
        # If we talked while the AI was looking, this answer is already old.
        if not self.eyes.open or self.must_start_again.is_set():
            return
        if hint:
            self.hints.put(Hint(hint))
        else:
            self.show_ok()

    def _nothing_can_be_new(self, now):
        """You did not touch anything, so the screen is probably the same. Save the battery."""
        return (self.seconds_since_input() > QUIET_SECONDS and not self.detector.has_change
                and now - self.last_look < SECONDS_BETWEEN_QUIET_LOOKS)

    def show_ok(self):
        """Print one line, and make sure this line does not look like your work."""
        if status.in_app():
            print(f"  {time.strftime('%H:%M')}  I looked at your screen: OK", flush=True)
            status.tell("ok", time.strftime("%H:%M"))
            return
        before = make_small(self.eyes.take_photo())
        print(f"\r  {time.strftime('%H:%M')}  I looked at your screen: OK", flush=True)
        time.sleep(TERMINAL_SECONDS)
        self.detector.ignore_change(before, make_small(self.eyes.take_photo()))
