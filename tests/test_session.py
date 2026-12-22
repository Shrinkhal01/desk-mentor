import pytest

from desk_mentor.errors import MentorError
from desk_mentor.eyes import Eyes as RealEyes
from desk_mentor.eyes import Photo
from desk_mentor.hearing import Spoken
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


def test_failed_answers_never_end_the_session(capsys):
    """The internet may be gone for some minutes."""
    brain = Brain(fail_on=[1, 2, 3, 4, 5])
    run(["a", "b", "c", "d", "e", "f", "bye"], brain)
    assert len(brain.seen) == 6 and "git status" in capsys.readouterr().out


def test_a_bug_inside_does_not_end_the_session(capsys):
    class Broken(Brain):
        def think(self, words, picture, on_piece=None):
            self.seen.append(words)
            raise KeyError("a bug")
    brain = Broken()
    run(["a", "b", "bye"], brain)
    shown = capsys.readouterr()
    assert brain.seen == ["a", "b"] and "ask again" in shown.out and "KeyError" in shown.err


def test_it_stops_when_it_can_never_hear_you(capsys):
    def broken_ears():
        raise MentorError("no microphone")
    Session(broken_ears, Eyes(), Brain(), None).run()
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


class ReadyHands:
    now = "ready"

    def ready(self):
        return True

    def state(self):
        return self.now

    def pause_note(self):
        return "Paused."

    def wait_until_you_let_go(self):
        pass

    def resume(self):
        pass


def run_with_hands(lines, brain):
    lines = iter(lines)
    Session(lambda: next(lines), Eyes(), brain, None, hands=ReadyHands()).run()


def test_one_odd_spoken_word_does_nothing_on_the_mac(capsys):
    """From the log of 22 December: a noise was heard as "k2", and "k2" was typed."""
    brain = Brain()
    run_with_hands([Spoken("k2"), Spoken("Continue."), "k2", Spoken("open notes"), "bye"], brain)
    assert [words for words, _ in brain.seen] == ["Continue.", "k2", "open notes"]
    assert 'I heard only "k2"' in capsys.readouterr().out


def test_one_word_is_fine_as_an_answer_to_a_question():
    class Asks(Brain):
        def think(self, words, picture, on_piece=None):
            super().think(words, picture)
            return "Which app do you want?"
    brain = Asks()
    run_with_hands(["open it", Spoken("Notes."), "bye"], brain)
    assert [words for words, _ in brain.seen] == ["open it", "Notes."]


@pytest.mark.parametrize("words", ["Stop this", "Stop there.", "Stop me", "Okay, stop that."])
def test_a_badly_heard_stop_still_stops(words):
    assert is_goodbye(words)
    assert not is_goodbye("stop that loop at n")


def test_a_long_first_sentence_starts_at_the_comma():
    live = LiveReply()
    live.add("Your loop goes one step too far, so it reads past the end, and that is ")
    assert live.parts.get_nowait() == "Your loop goes one step too far," and live.parts.empty()
    live.finish()
    assert list(live) == ["so it reads past the end, and that is"]
    short = LiveReply()
    short.add("Yes, that is right. ")
    assert short.parts.get_nowait() == "Yes, that is right."


def test_a_pause_is_told_to_the_app_and_it_never_goes_on_by_itself(monkeypatch):
    from desk_mentor import status
    news = []
    monkeypatch.setattr(status, "listeners", [lambda *item: news.append(item)])
    hands, brain = ReadyHands(), Brain()
    hands.now = "paused"
    lines = iter(["set an alarm", "bye"])
    Session(lambda: next(lines), Eyes(), brain, None, hands=hands).run()
    assert ("touched", "Paused.") in news and len(brain.seen) == 1
