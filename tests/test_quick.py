import base64
import io
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

import desk_mentor.ears as ears_file
from desk_mentor import quick as quick_file
from desk_mentor import tools
from desk_mentor.ears import BLOCK_SIZE, SAMPLE_RATE, Ears
from desk_mentor.errors import ToolError
from desk_mentor.quick import Quick, find_apps, plain
from desk_mentor.session import Session
from tests.fakes import FakeGemini

APPS = {"notes": "/N.app", "note": "/N.app", "photos": "/P.app", "photo booth": "/B.app",
        "safari": "/S.app", "google chrome": "/C.app", "chrome": "/C.app"}


class FakeHands:
    def __init__(self, state="ready"):
        self.now = state
        self.used = []

    def state(self):
        return self.now

    def ready(self):
        return True

    def wait_until_you_let_go(self):
        pass

    def stand_still(self):
        return nullcontext()

    def quick_tools(self):
        return SimpleNamespace(do=lambda *action: self.used.append(action))


@pytest.fixture
def quick(monkeypatch):
    result = Quick(FakeHands(), SimpleNamespace(open=True, look=lambda: None), APPS)
    result.addresses = []
    monkeypatch.setattr(quick_file, "open_on_mac", result.addresses.append)
    return result


@pytest.mark.parametrize("words, address", [
    ("Open notes.", "/N.app"), ("Can you please open up the Photo Booth app?", "/B.app"),
    ("Open Photobooth", "/B.app"), ("Open leet code", "leetcode.com"),
    ("Hey mentor, launch Chrome for me please", "/C.app"), ("Go to YouTube.", "youtube.com"),
    ("Search YouTube for binary search", "search_query=binary+search"),
    ("Search for two pointers on Google", "q=two+pointers")])
def test_simple_requests_need_no_ai(quick, words, address):
    assert quick.do(words) and address in quick.addresses[0]


@pytest.mark.parametrize("words", [
    "Don't open notes", "How do I open notes?", "Open a new note about apples", "Open the door",
    "Why does Chrome open so slowly?", "Type hello in the search box", "I like to go back home",
    "Delete this new tab"])
def test_everything_else_goes_to_the_ai(quick, words):
    assert quick.do(words) == "" and not quick.addresses and not quick.hands.used


def test_keys_and_typing_go_through_deskdive(quick):
    assert quick.do("New tab.") and quick.do("Type Hello World!")
    assert quick.hands.used == [("press_keys", {"keys": ["cmd", "t"]}),
                                ("type_text", {"text": "Hello World!"})]


def test_the_app_opens_while_you_are_still_talking(quick):
    assert quick.hear("Open", False) is False and not quick.addresses
    assert quick.hear("Open notes", False) is False and not quick.addresses  # not sure yet
    assert quick.hear("Open notes and write", False) is False
    assert quick.addresses == ["/N.app"]
    assert quick.do("Open notes and write milk and eggs") == ""   # the AI does the rest
    assert quick.addresses == ["/N.app"]                           # and it is opened only once
    assert "Opened Notes" in quick.tell_the_ai() and quick.tell_the_ai() == ""


def test_photos_waits_because_it_may_become_photo_booth(quick):
    quick.hear("Open photos but", False)
    assert not quick.addresses
    quick.hear("Open photo booth and", False)  # now nothing else fits
    assert quick.addresses == ["/B.app"]


def test_a_whole_request_is_finished_at_the_first_pause(quick):
    assert quick.hear("Open notes.", True) and quick.hear("Scroll down.", True)
    assert not quick.hear("Open notes and write", True)


def test_nothing_is_opened_early_after_an_emergency_stop_or_with_closed_eyes(quick):
    quick.hands.now = "terminated"
    assert not quick.hear("Open notes.", True)
    quick.hands.now, quick.eyes.open = "ready", False
    assert not quick.hear("Open notes.", True) and not quick.addresses


def test_when_the_quick_way_fails_the_ai_tries_it(quick, monkeypatch):
    def broken(_address):
        raise ToolError("Unable to find application")
    monkeypatch.setattr(quick_file, "open_on_mac", broken)
    assert quick.do("Open notes.") == "" and quick.tell_the_ai() == ""


def test_the_session_asks_the_ai_only_for_the_rest(quick):
    asked = []
    brain = SimpleNamespace(think=lambda words, *_: asked.append(words) or "Done.")
    lines = iter(["Open notes", "Make a list", "bye"])
    Session(lambda: next(lines), quick.eyes, brain, None, quick.hands, quick=quick).run()
    assert len(asked) == 1 and asked[0].startswith("Make a list") and "Opened Notes" in asked[0]


def test_apps_are_found_by_what_people_say(tmp_path):
    for name in ("Visual Studio Code", "\u200eWhatsApp", "Notes"):
        (tmp_path / f"{name}.app").mkdir()
    apps = find_apps([str(tmp_path)])
    assert apps["vs code"].endswith("Visual Studio Code.app") and "whatsapp" in apps
    assert plain("Open  VS-Code, please!") == "open vs code please"


class Writer:
    """Hears one more word for each half second."""

    def write_down(self, samples):
        words = "open notes and write milk eggs".split()
        return " ".join(words[:round(len(samples) / SAMPLE_RATE * 2)])


def talk(monkeypatch, blocks, on_first_words):
    settings = {"engine": "gemini", "gemini_model": "m", "silence_seconds": 0.9, "microphone": ""}
    ears = Ears(FakeGemini([]), settings)
    ears.writer, ears.on_first_words = Writer(), on_first_words
    ears.helper = SimpleNamespace(submit=now)  # no second thread, so the test is always the same
    ears.catcher.limit = 120
    monkeypatch.setattr(ears_file, "read_typed_line", lambda: None)
    monkeypatch.setattr(ears.detector, "is_voice", lambda samples: True)
    used = []

    def microphone(use):
        for block in blocks:
            used.append(1)
            found = use(block)
            if found is not None:
                return found
        raise AssertionError("it never finished")
    monkeypatch.setattr(ears, "_run_microphone", microphone)
    return ears.listen(), len(used) * BLOCK_SIZE / SAMPLE_RATE


def now(action, *details):
    result = action(*details)
    return SimpleNamespace(result=lambda: result, done=lambda: True, cancel=lambda: True)


def sound(seconds, level):
    random = np.random.default_rng(0)
    return [random.normal(0, level, BLOCK_SIZE).astype(np.int16)
            for _ in range(round(seconds * SAMPLE_RATE / BLOCK_SIZE))]


def test_the_ears_tell_the_first_words_while_you_talk(monkeypatch):
    heard = []
    words, _ = talk(monkeypatch, sound(3, 2000) + sound(1.5, 20),
                    lambda words, paused: heard.append((words, paused)))
    assert heard[0] == ("open notes", False) and ("open notes and", False) in heard
    assert heard[-1][1] is True and words == "open notes and write milk eggs"


def test_a_short_request_does_not_wait_for_the_whole_silence(monkeypatch):
    _, seconds = talk(monkeypatch, sound(1, 2000) + sound(1.5, 20), lambda words, paused: paused)
    assert seconds < 1.5  # with the whole silence it is 1.9


def test_it_never_cuts_you_off_when_you_go_on_talking(monkeypatch):
    words, _ = talk(monkeypatch, sound(1, 2000) + sound(0.35, 20) + sound(1.6, 2000)
                    + sound(1.5, 20), lambda words, paused: paused and len(words) < 12)
    assert len(words.split()) >= 5


def picture(brightness):
    file = io.BytesIO()
    Image.new("RGB", (320, 200), (brightness,) * 3).save(file, "JPEG")
    return base64.b64encode(file.getvalue()).decode()


@pytest.mark.parametrize("pictures, looks", [([10, 10, 200, 200, 200], 4), ([200, 200, 200], 2)])
def test_after_an_app_opens_it_looks_until_the_screen_stands_still(monkeypatch, pictures, looks):
    monkeypatch.setattr(tools, "FIRST_LOOK_SECONDS", 0)
    monkeypatch.setattr(tools, "LOOK_AGAIN_SECONDS", 0)
    tool = tools.DeskDiveTools.__new__(tools.DeskDiveTools)
    tool.last_small = tools.make_small(picture(10))
    waiting = [picture(brightness) for brightness in pictures]
    used = []

    def look():
        used.append(waiting.pop(0))
        tool.last_small = tools.make_small(used[-1])
        return used[-1]
    tool.look = look
    assert tool.look_when_calm("open_app") == picture(200) and len(used) == looks


@pytest.mark.skipif(sys.platform == "darwin", reason="it would really open something")
def test_a_missing_open_command_is_a_normal_problem(monkeypatch):
    monkeypatch.setenv("PATH", "")
    with pytest.raises(ToolError):
        quick_file.open_on_mac("/N.app")
