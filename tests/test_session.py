import pytest

from desk_mentor.errors import MentorError
from desk_mentor.eyes import Eyes as RealEyes
from desk_mentor.eyes import Photo
from desk_mentor.live_reply import LiveReply
from desk_mentor.session import Session, is_goodbye
from desk_mentor.voice import Voice, clean_speech, wait_or_skip
from tests.fakes import FakeGemini


class Eyes:
    open = True

    def look(self):
        return "PICTURE" if self.open else None


class Brain:
    def __init__(self, fail_on=()):
        self.seen = []
        self.fail_on = fail_on

    def think(self, words, picture, on_piece=None):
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


class Speaker:
    """Remembers what it said."""

    def __init__(self):
        self.said = []

    def say_sentences(self, sentences):
        self.said.extend(sentences)
        return ""


def test_commands_are_shown_but_not_read_aloud(capsys):
    speaker = Speaker()
    session = Session(None, Eyes(), Brain(), speaker)
    session.reply("**Run this. Now.**\nTYPE: rm notes.txt. Then stop.")
    assert speaker.said == ["Run this.", "Now.", "I've written it on the screen for you."]
    assert "    rm notes.txt. Then stop." in capsys.readouterr().out


def test_names_with_signs_are_not_damaged():
    assert clean_speech("## Open my_file in C#") == "Open my_file in C#"


def test_a_sentence_is_ready_before_the_answer_is_complete():
    live = LiveReply()
    for piece in ["Look at a.len", "gth on line 3. ", "Which ce"]:
        live.add(piece)
    assert live.parts.get_nowait() == "Look at a.length on line 3."
    live.add("ll?\nTY")
    assert live.parts.get_nowait() == "Which cell?" and live.parts.empty()
    live.add("PE: x = 1. y = 2")
    live.finish("the whole answer is not used again")
    assert list(live) == ["TYPE: x = 1. y = 2"]


def test_you_hear_the_first_sentence_while_the_ai_still_writes():
    import threading
    heard_first = threading.Event()

    class SlowBrain(Brain):
        def think(self, words, picture, on_piece=None):
            on_piece("One. ")
            assert heard_first.wait(5), "the first sentence was not said early"
            on_piece("Two.")
            return "One. Two."

    class EarlySpeaker(Speaker):
        def say_sentences(self, sentences):
            for sentence in sentences:
                self.said.append(sentence)
                heard_first.set()
            return ""

    speaker = EarlySpeaker()
    Session(None, Eyes(), SlowBrain(), speaker).answer("hi", None)
    assert speaker.said == ["One.", "Two."]


def test_voice_falls_back_to_the_mac_voice(monkeypatch):
    settings = {"engine": "gemini", "gemini_model": "m", "gemini_voice": "Kore",
                "kokoro_speed": 1.0}
    voice = Voice(FakeGemini([MentorError("limit")]), settings)
    said = []
    monkeypatch.setattr(voice, "_mac_say", said.append)
    voice.say("one")
    voice.say("two")
    assert said == ["one", "two"]


def test_words_typed_while_it_speaks_are_used_next():
    class Interrupted:
        def say_sentences(self, sentences):
            return "q" if list(sentences)[0].startswith("Click New") else ""

    brain = Brain()
    lines = iter(["help me"])
    Session(lambda: next(lines), Eyes(), brain, Interrupted()).run()
    assert len(brain.seen) == 1


def test_enter_skips_the_speech(monkeypatch):
    typed = [None, None, "stop talking"]
    monkeypatch.setattr("desk_mentor.voice.read_typed_line", lambda: typed.pop(0))
    assert wait_or_skip(lambda: True) == "stop talking"


def test_screenshot_is_made_smaller():
    import base64
    import io

    from PIL import Image
    file = io.BytesIO()
    Image.new("RGB", (3420, 2224)).save(file, "JPEG")
    text = RealEyes({"max_side": 1600}).encode(Photo(file.getvalue()))
    picture = Image.open(io.BytesIO(base64.b64decode(text)))
    assert picture.format == "JPEG" and picture.size[0] == 1600


@pytest.mark.parametrize("words", [
    "Goodbye!", "Um stop using the Mac. You can close for now.", "Okay, stop.", "Stop listening please.",
    "Thanks. That's all for today.", "You can close now", "stop using the mat",
])
def test_these_words_close_it(words):
    assert is_goodbye(words)


@pytest.mark.parametrize("words", [
    "Close the window", "Why does my loop never stop?", "Stop the server and start it again",
    "How do I say goodbye in French", "", "Write a note that says bye to Sam",
])
def test_these_words_do_not_close_it(words):
    assert not is_goodbye(words)
