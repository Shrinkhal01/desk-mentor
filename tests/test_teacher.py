import io
import threading
import time

import numpy as np
import pytest
from PIL import Image, ImageDraw

from desk_mentor.check import check_teacher
from desk_mentor.claude_brain import MOST_PICTURES, ClaudeBrain
from desk_mentor.ears import BLOCK_SIZE, SAMPLE_RATE, SpeechCatcher, sounds_like_voice
from desk_mentor.errors import MentorError
from desk_mentor.eyes import Photo
from desk_mentor.gemini_brain import GeminiBrain
from desk_mentor.session import Session
from desk_mentor.watcher import ChangeDetector, Hint, Watcher, make_small, read_answer
from tests.fakes import FakeGemini, spoken

SETTINGS = {"pause_seconds": 2, "seconds_between_checks": 10}


def screen(code, cursor=False):
    """A pretend editor on a Retina screen."""
    photo = Image.new("RGB", (3420, 2224), "white")
    draw = ImageDraw.Draw(photo)
    draw.text((200, 200), code, fill="black", font_size=28)
    if cursor:
        draw.rectangle((1500, 900, 1504, 934), fill="black")
    return photo


def as_photo(picture, hidden_areas=()):
    file = io.BytesIO()
    picture.save(file, "JPEG", quality=92)
    return Photo(file.getvalue(), hidden_areas)


def times_checked(frames):
    """frames is a list of (seconds, photo). Returns the seconds when the AI was asked."""
    detector = ChangeDetector(2, 10)
    return [second for second, photo in frames if detector.add(make_small(as_photo(photo)), second)]


def test_a_still_screen_with_a_blinking_cursor_costs_nothing():
    frames = [(second, screen("int a = 5;", cursor=second % 2 == 0)) for second in range(60)]
    assert times_checked(frames) == []


def test_it_waits_until_you_stop_typing():
    code = "for (int i = 0; i <= n; i++)"
    typing = [(second, screen(code[:second * 4])) for second in range(8)]
    waiting = [(second, screen(code)) for second in range(8, 30)]
    checks = times_checked(typing + waiting)
    assert len(checks) == 1 and 8 <= checks[0] <= 11


def test_it_leaves_time_between_two_checks():
    frames = [(second, screen("line\n" * (second // 4 + 1))) for second in range(60)]
    checks = times_checked(frames)
    assert 3 <= len(checks) <= 6
    assert all(after - before >= 10 for before, after in zip(checks, checks[1:]))


def test_it_looks_even_if_you_never_stop():
    frames = [(second, screen("a = b;\n" * second)) for second in range(60)]
    assert 1 <= len(times_checked(frames)) <= 2


@pytest.mark.parametrize("answer, hint", [
    ("OK", ""), ("ok.", ""), ("STOP: Line 4 goes too far.", "Line 4 goes too far."),
    ("GOOD: Your loop is right.", "Your loop is right."), ("OK\nSTOP: Look at i.", "Look at i."),
])
def test_reads_the_answer(answer, hint):
    assert read_answer(answer) == hint


class Eyes:
    open = True
    text = "start"

    def take_photo(self):
        return as_photo(screen(self.text))

    def encode(self, photo):
        return "PICTURE"

    def look(self):
        return "PICTURE" if self.open else None


class Brain:
    def __init__(self, answer="STOP: Check the loop."):
        self.answer = answer
        self.heard = []

    def check(self, question, picture):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def think(self, words, picture, on_piece=None):
        self.heard.append(words)
        return "Fine."


def make_mistake(watcher, eyes):
    watcher.look_once(0)
    eyes.text = "for (int i = 0; i <= n; i++)"
    watcher.look_once(20)
    watcher.look_once(23)


def test_a_mistake_becomes_a_hint():
    eyes = Eyes()
    watcher = Watcher(eyes, Brain(), SETTINGS)
    make_mistake(watcher, eyes)
    assert watcher.next_hint() == "Check the loop." and watcher.next_hint() is None


def test_closed_eyes_never_send_a_picture():
    eyes = Eyes()
    eyes.open = False
    watcher = Watcher(eyes, Brain(), SETTINGS)
    make_mistake(watcher, eyes)
    assert watcher.checks_done == 0


def test_after_talking_old_hints_are_forgotten():
    eyes = Eyes()
    watcher = Watcher(eyes, Brain(), SETTINGS)
    make_mistake(watcher, eyes)
    watcher.after_talking()
    assert watcher.next_hint() is None
    watcher.look_once(60)  # this picture is the new starting point
    watcher.look_once(70)
    assert watcher.checks_done == 1


def test_a_broken_camera_is_reported_once(monkeypatch):
    monkeypatch.setattr("desk_mentor.watcher.LOOK_EVERY_SECONDS", 0.01)
    eyes = Eyes()

    def broken():
        raise MentorError("no permission")

    eyes.take_photo = broken
    watcher = Watcher(eyes, Brain(), SETTINGS)
    watcher.start()
    time.sleep(0.3)
    assert "no permission" in watcher.next_hint() and watcher.next_hint() is None


def test_the_session_says_the_hint_and_does_not_answer_it():
    said = []

    class Speaker:
        def say_sentences(self, sentences):
            said.extend(sentences)

    eyes, brain = Eyes(), Brain()
    watcher = Watcher(eyes, brain, SETTINGS)
    started = []
    watcher.start = lambda: started.append(brain.heard[:])
    lines = iter(["binary search", Hint("Check the loop."), "q"])
    Session(lambda: next(lines), eyes, brain, Speaker(), None, watcher).run()
    assert "Check the loop." in said
    assert brain.heard == ["binary search"]
    assert started == [["binary search"]]  # it watches only after you said what you do


def test_our_own_ok_line_does_not_cause_another_look(capsys, monkeypatch):
    monkeypatch.setattr("desk_mentor.watcher.TERMINAL_SECONDS", 0)
    shown = []

    class EyesOnTerminal(Eyes):
        def take_photo(self):
            shown.append(capsys.readouterr().out)
            photo = screen(self.text)
            ImageDraw.Draw(photo).text((1800, 1500), "".join(shown), fill="black", font_size=28)
            return as_photo(photo)

    eyes = EyesOnTerminal()
    watcher = Watcher(eyes, Brain("OK"), SETTINGS)
    make_mistake(watcher, eyes)
    for second in range(24, 120):
        watcher.look_once(second)
    assert "OK" in "".join(shown) and watcher.checks_done == 1
    eyes.text += " total++;"  # your own work still counts
    for second in range(120, 130):
        watcher.look_once(second)
    assert watcher.checks_done == 2


def test_the_sound_bar_shows_until_the_teacher_watches(monkeypatch):
    from desk_mentor import ears as ears_file
    bars = []
    monkeypatch.setattr(ears_file, "show_bar", lambda level, limit: bars.append(level))
    monkeypatch.setattr(ears_file, "read_typed_line", lambda: None)
    ears = ears_file.Ears(None, {"engine": "gemini", "gemini_model": "m",
                                  "silence_seconds": 1, "microphone": ""})
    ears.catcher.limit = 120
    ears.watcher = Watcher(Eyes(), Brain(), SETTINGS)
    quiet = np.zeros(BLOCK_SIZE, dtype=np.int16)
    ears._hear_or_read(quiet)
    assert len(bars) == 1
    ears.watcher.watching = True
    ears._hear_or_read(quiet)
    assert len(bars) == 1


def test_your_question_waits_for_a_running_check():
    eyes, brain = Eyes(), Brain()
    watcher = Watcher(eyes, brain, SETTINGS)
    session = Session(None, eyes, brain, None, None, watcher)
    watcher.brain_lock.acquire()
    question = threading.Thread(target=session.think, args=("why?", None))
    question.start()
    time.sleep(0.1)
    assert brain.heard == []
    watcher.brain_lock.release()
    question.join(2)
    assert brain.heard == ["why?"]


def test_gemini_remembers_hints_but_not_every_look():
    brain = GeminiBrain(FakeGemini([spoken("OK"), spoken("STOP: Line 4.")]), "m", "g")
    brain.check("look", "PICTURE")
    assert brain.turns == []
    brain.check("look", "PICTURE")
    assert len(brain.turns) == 1


def test_claude_starts_fresh_after_many_pictures_but_keeps_the_goal(desk):
    import json
    brain = ClaudeBrain("sonnet", "guide")
    brain.think("I am solving binary search", "PICTURE")
    for _ in range(MOST_PICTURES - 1):
        last = json.loads(brain.think("done", "PICTURE"))
    fresh = json.loads(brain.think("done", "PICTURE"))
    brain.close()
    assert last["turn"] == MOST_PICTURES and fresh["turn"] == 1
    assert "I am solving binary search" in fresh["text"]


@pytest.mark.parametrize("answers, problem", [
    (["OK", "OK"], "missed"), (["STOP: Wrong.", "STOP: Wrong."], "correct code"),
])
def test_the_teacher_check_can_fail(answers, problem):
    from desk_mentor.eyes import Eyes as RealEyes
    brain = GeminiBrain(FakeGemini([spoken("Fine.")] + [spoken(a) for a in answers]), "m", "g")
    with pytest.raises(MentorError, match=problem):
        check_teacher(brain, RealEyes({"max_side": 1600}))


def test_typing_sounds_are_not_speech():
    random = np.random.default_rng(0)
    seconds = np.arange(BLOCK_SIZE) / SAMPLE_RATE
    voice = sum(np.sin(2 * np.pi * 140 * n * seconds) / n for n in range(1, 20)) * 3000
    click = random.normal(0, 3000, BLOCK_SIZE) * np.exp(-seconds * 200)
    assert sounds_like_voice(voice) and not sounds_like_voice(click)

    catcher = SpeechCatcher(1.0)
    catcher.ignore_typing = True
    quiet = [random.normal(0, 20, BLOCK_SIZE).astype(np.int16) for _ in range(30)]
    typing = [click.astype(np.int16)] * 60
    talking = [voice.astype(np.int16)] * 30
    assert all(catcher.add(block) is None for block in quiet + typing + quiet)
    assert any(catcher.add(block) is not None for block in talking + quiet)


def test_our_window_does_not_count_but_code_next_to_it_does():
    class EyesWithWindow(Eyes):
        text = "int a = 5;"
        window = (0.3, 0.0, 0.7, 0.05)

        def take_photo(self):
            photo = screen("")
            ImageDraw.Draw(photo).text((1500, 300), self.text, fill="black", font_size=28)
            return as_photo(photo, [self.window])

    eyes = EyesWithWindow()
    watcher = Watcher(eyes, Brain("OK"), SETTINGS)
    for second in range(20):
        watcher.look_once(second)
    eyes.window = (0.3, 0.0, 0.7, 0.3)  # it grows, and covers the code
    for second in range(20, 40):
        watcher.look_once(second)
    eyes.window = (0.3, 0.0, 0.7, 0.05)
    for second in range(40, 60):
        watcher.look_once(second)
    assert watcher.checks_done == 0
    eyes.text = "int a = 5; int b = a.length;"  # typed just under the small window
    for second in range(60, 80):
        watcher.look_once(second)
    assert watcher.checks_done == 1


def test_it_looks_less_often_when_you_do_nothing():
    looks = []

    class CountingEyes(Eyes):
        def take_photo(self):
            looks.append(1)
            return super().take_photo()

    eyes = CountingEyes()
    watcher = Watcher(eyes, Brain("OK"), SETTINGS)
    watcher.seconds_since_input = lambda: 60
    for second in range(60):
        watcher.look_once(second)
    assert len(looks) == 6
    watcher.seconds_since_input = lambda: 0
    for second in range(60, 70):
        watcher.look_once(second)
    assert len(looks) == 16


def test_the_teacher_goes_on_after_the_internet_was_gone(monkeypatch):
    """The mistake that you made in the meantime must not be lost."""
    monkeypatch.setattr("desk_mentor.watcher.LOOK_EVERY_SECONDS", 0.01)
    monkeypatch.setattr("desk_mentor.watcher.REST_SECONDS", 0.05)
    eyes, brain = Eyes(), Brain(MentorError("no internet"))
    watcher = Watcher(eyes, brain, {"pause_seconds": 0.01, "seconds_between_checks": 0.02})
    watcher.start()
    time.sleep(0.1)
    eyes.text = "for (int i = 0; i <= n; i++)"
    time.sleep(0.5)
    assert "no internet" in watcher.next_hint() and watcher.next_hint() is None
    brain.answer = "STOP: Check the loop."
    time.sleep(0.4)
    watcher.stop()
    assert {watcher.next_hint(), watcher.next_hint()} == {"Check the loop.",
                                                          "I can see your work again."}


def test_a_bug_while_looking_does_not_end_the_watching(monkeypatch, capsys):
    monkeypatch.setattr("desk_mentor.watcher.LOOK_EVERY_SECONDS", 0.01)
    eyes = Eyes()
    take_photo, broken = eyes.take_photo, [1, 1]
    eyes.take_photo = lambda: broken.pop() / 0 if broken else take_photo()
    watcher = Watcher(eyes, Brain(), SETTINGS)
    watcher.start()
    time.sleep(0.3)
    watcher.stop()
    assert watcher.detector.checked is not None and "ZeroDivisionError" in capsys.readouterr().err
