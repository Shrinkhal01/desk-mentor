import pytest

from desk_mentor.errors import MentorError
from desk_mentor.eyes import shrink
from desk_mentor.session import Session
from desk_mentor.voice import Voice, split_reply, wait_or_skip
from tests.fakes import FakeGemini


class Eyes:
    open = True

    def look(self):
        return "PICTURE" if self.open else None


class Brain:
    def __init__(self, fail_on=()):
        self.seen = []
        self.fail_on = fail_on

    def think(self, words, picture):
        self.seen.append((words, picture))
        if len(self.seen) in self.fail_on:
            raise MentorError("brain problem")
        return "Click New.\nTYPE: git status"


def run(lines, brain):
    lines = iter(lines)
    Session(lambda: next(lines), Eyes(), brain, None).run()


def test_keeps_going_until_goodbye(capsys):
    brain = Brain()
    run(["help me", "", "done", "next", "Goodbye!"], brain)
    assert [words for words, _ in brain.seen] == ["help me", "done", "next"]
    assert "git status" in capsys.readouterr().out


def test_one_problem_does_not_end_the_session():
    brain = Brain(fail_on=[1, 2])
    run(["a", "b", "c", "bye"], brain)
    assert len(brain.seen) == 3


def test_stops_after_three_problems_in_a_row(capsys):
    run(["a", "b", "c", "d"], Brain(fail_on=[1, 2, 3]))
    assert "--check" in capsys.readouterr().out


def test_closed_eyes_send_no_picture():
    brain = Brain()
    run(["Close your eyes.", "hello", "open your eyes", "hello", "bye"], brain)
    assert [picture for _, picture in brain.seen] == [None, "PICTURE"]


def test_q_ends_the_session():
    brain = Brain()
    run(["q"], brain)
    assert brain.seen == []


def test_goodbye_inside_a_sentence_does_not_end_it():
    brain = Brain()
    run(["how do I say goodbye in French", "goodbye"], brain)
    assert len(brain.seen) == 1


def test_commands_are_shown_but_not_read_aloud():
    speech, to_type = split_reply("**Run this.**\nTYPE: rm notes.txt")
    assert to_type == ["rm notes.txt"]
    assert "notes.txt" not in speech and "*" not in speech


def test_names_with_signs_are_not_damaged():
    assert split_reply("## Open my_file in C#")[0] == "Open my_file in C#"


def test_voice_falls_back_to_the_mac_voice(monkeypatch):
    settings = {"engine": "gemini", "gemini_model": "m", "gemini_voice": "Kore"}
    voice = Voice(FakeGemini([MentorError("limit")]), settings)
    said = []
    monkeypatch.setattr(voice, "_mac_say", said.append)
    voice.say("one")
    voice.say("two")
    assert said == ["one", "two"]


def test_words_typed_while_it_speaks_are_used_next():
    class Speaker:
        def say(self, speech):
            return "q" if speech.startswith("Click New") else ""

    brain = Brain()
    lines = iter(["help me"])
    Session(lambda: next(lines), Eyes(), brain, Speaker()).run()
    assert len(brain.seen) == 1


def test_enter_skips_the_speech(monkeypatch):
    typed = [None, None, "stop talking"]
    monkeypatch.setattr("desk_mentor.voice.read_typed_line", lambda: typed.pop(0))
    assert wait_or_skip(lambda: True) == "stop talking"


def test_screenshot_is_made_smaller(tmp_path):
    import base64
    import io

    from PIL import Image
    Image.new("RGBA", (3420, 2224)).save(tmp_path / "a.png")
    picture = Image.open(io.BytesIO(base64.b64decode(shrink(tmp_path / "a.png", 1600))))
    assert picture.format == "JPEG" and picture.size[0] == 1600
