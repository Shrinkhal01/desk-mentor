import io
import sys
import tarfile
import types

import pytest

from desk_mentor import download, kokoro_voice, voice
from desk_mentor.errors import MentorError
from desk_mentor.settings import load_settings
from desk_mentor.speakable import make_speakable, say_number

KNOWN = set("""try at i n is a b dot length line look high low mid minus plus set equals divided by the
    not o of log squared less than or equal to double mod found point array's well done about
    percent type error on self left child string list hash map one two five zero hundred thousand
    ten power sharp c and x y s f space integer then it as""".split())


@pytest.mark.parametrize("code, words", [
    ("Look at line 2.", "Look at line two."),
    ("a.length", "a dot length"),
    ("i <= n", "i less than or equal to n"),
    ("O(n log n) not O(n^2)", "O of n log n not O of n squared"),
    ("mid = low + (high - low) / 2",
     "mid equals low plus high minus low divided by two"),
    ("mid = high - 1", "mid equals high minus one"),
    ("About 50% - well done", "About fifty percent, well done"),
    ("!found", "not found"),
    ("C#", "C sharp"),
    ("Use BFS", "U s e B F S"),
    ("typeerror", "type error"),
    ("Map<String, List<Integer>>", "Map of String, List of Integer"),
    ("2.5 and 100,000", "two point five and one hundred thousand"),
])
def test_code_becomes_words(code, words):
    assert make_speakable(code, KNOWN | {"fifty"}) == words


def test_big_numbers():
    assert say_number(1_234_567) == (
        "one million two hundred thirty four thousand five hundred sixty seven")


class PretendKokoro:
    def __init__(self, name="af_heart", speed=1.0):
        self.made = []

    def make_sound(self, sentence):
        self.made.append(sentence)
        return [0.0], 24000


def speaker(monkeypatch, kokoro):
    monkeypatch.setattr(voice, "KokoroVoice", kokoro)
    return voice.Voice(None, load_settings()["voice"])


def test_kokoro_speaks_every_sentence(monkeypatch):
    played = []
    monkeypatch.setattr(voice, "play_sound", lambda samples, rate: played.append(rate))
    monkeypatch.setattr(voice, "read_typed_line", lambda: None)
    mentor = speaker(monkeypatch, PretendKokoro)
    assert mentor.say("Look at line 2. Why? Try it.") == ""
    assert mentor.kokoro.made == ["Look at line 2.", "Why?", "Try it."] and len(played) == 3


def test_enter_stops_kokoro_before_the_next_sentence(monkeypatch):
    played = []

    def press_enter(samples, rate):
        played.append(rate)
        return "q"

    monkeypatch.setattr(voice, "play_sound", press_enter)
    monkeypatch.setattr(voice, "read_typed_line", lambda: None)
    mentor = speaker(monkeypatch, PretendKokoro)
    shown = []
    sentences = (shown.append(text) or text for text in ["One.", "Two.", "Three."])
    assert mentor.say_sentences(sentences) == "q"
    assert shown == ["One.", "Two.", "Three."]  # you can still read the rest
    assert len(played) == 1


def test_mac_voice_when_kokoro_is_missing(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(kokoro_voice, "FOLDER", tmp_path)
    mentor = voice.Voice(None, load_settings()["voice"])
    assert mentor.engine == "mac" and "--get-voice" in capsys.readouterr().out


def test_mac_voice_when_kokoro_breaks_while_speaking(monkeypatch):
    class Broken(PretendKokoro):
        def make_sound(self, sentence):
            raise RuntimeError("no memory")

    said = []
    monkeypatch.setattr(voice, "read_typed_line", lambda: None)
    mentor = speaker(monkeypatch, Broken)
    monkeypatch.setattr(mentor, "_mac_say", said.append)
    mentor.say("Hello.")
    assert said == ["Hello."]


class Reply:
    headers = {}

    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def raise_for_status(self):
        pass

    def iter_content(self, _size):
        yield self.data


def pretend_package():
    file = io.BytesIO()
    with tarfile.open(fileobj=file, mode="w:bz2") as archive:
        for name in kokoro_voice.NEEDED_FILES + ["../../bad.txt"]:
            data = "stack s t ˈ æ k\nbox b ˈ ɑ k s\n".encode()
            item = tarfile.TarInfo(f"{kokoro_voice.NAME}/{name}")
            item.size = len(data)
            archive.addfile(item, io.BytesIO(data))
    return file.getvalue()


def test_download_unpacks_only_what_it_needs(monkeypatch, tmp_path):
    import hashlib
    package = pretend_package()
    monkeypatch.setattr(download, "MODELS", tmp_path / "models")
    monkeypatch.setattr(kokoro_voice, "FOLDER", tmp_path / "models" / kokoro_voice.NAME)
    monkeypatch.setattr(download.requests, "get", lambda *a, **k: Reply(package))

    with pytest.raises(MentorError, match="broken"):  # the checksum is wrong
        kokoro_voice.get()
    assert not kokoro_voice.is_downloaded()

    monkeypatch.setattr(kokoro_voice, "CHECKSUM", hashlib.sha256(package).hexdigest())
    kokoro_voice.get()
    words = kokoro_voice.Words(kokoro_voice.FOLDER / "words.db")
    assert words.sounds("stacks") == "stˈæks" and words.sounds("Boxes") == "bˈɑksᵻz"
    assert words.sounds("stack's") == "stˈæks" and words.sounds("deques") == "dˈɛks"
    assert "arr" in words and "boxs" in words and "xyzzy" not in words
    assert not list(tmp_path.rglob("bad.txt")) and not list(tmp_path.rglob("*.part"))


def test_words_from_an_older_version_are_changed_once(monkeypatch, tmp_path):
    monkeypatch.setattr(kokoro_voice, "FOLDER", tmp_path)
    (tmp_path / "lexicon-us-en.txt").write_text("stack s t ˈ æ k\n", encoding="utf-8")
    assert not kokoro_voice.is_downloaded()
    (tmp_path / "words.txt").write_text("old", encoding="utf-8")
    assert kokoro_voice.is_downloaded() and not (tmp_path / "words.txt").exists()
    assert "stack" in kokoro_voice.Words(tmp_path / "words.db")


class Speakers(types.ModuleType):
    class PortAudioError(Exception):
        pass

    def __init__(self, broken=0, never_ends=False):
        super().__init__("sounddevice")
        self.broken, self.never_ends, self.played, self.restarts = broken, never_ends, 0, 0

    def play(self, samples, rate):
        if self.broken:
            self.broken -= 1
            raise self.PortAudioError("no such device")
        self.played += 1

    def get_stream(self):
        return types.SimpleNamespace(active=self.never_ends)

    def stop(self):
        pass

    def _terminate(self):
        self.restarts += 1

    def _initialize(self):
        pass


@pytest.mark.parametrize("broken, never_ends, restarts", [(1, False, 1), (0, True, 0)])
def test_unplugged_headphones_do_not_break_the_voice(monkeypatch, broken, never_ends, restarts):
    speakers = Speakers(broken, never_ends)
    monkeypatch.setitem(sys.modules, "sounddevice", speakers)
    monkeypatch.setattr(voice, "EXTRA_PLAY_SECONDS", 0.1)
    assert voice.play_sound([0] * 100, 1000) is voice.SPOKE_ALL
    assert speakers.played == 1 and speakers.restarts == restarts


def test_long_sentences_are_cut_at_commas_and_nothing_is_lost():
    text = ("Your loop goes one step too far, so it reads past the end of the array, "
            "and that is why you see an error, which looks strange at first.")
    parts = voice.cut_long(text)
    assert len(parts) == 2 and " ".join(parts) == text
    assert voice.cut_long("No commas here at all") == ["No commas here at all"]
