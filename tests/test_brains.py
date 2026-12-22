import json
import shutil
from pathlib import Path

import pytest

from desk_mentor import claude_brain
from desk_mentor.claude_brain import ClaudeBrain
from desk_mentor.errors import MentorError
from desk_mentor.gemini_brain import GeminiBrain
from tests.fakes import FakeGemini, spoken


def test_gemini_remembers_words_but_drops_old_pictures():
    gemini = FakeGemini([spoken("one"), spoken("two")])
    brain = GeminiBrain(gemini, "m", "guide")
    brain.think("first", "PICTURE1")
    assert brain.think("second", "PICTURE2") == "two"
    sent = json.dumps(gemini.questions[1]["steps"])
    assert "first" in sent and "one" in sent and "PICTURE2" in sent
    assert "PICTURE1" not in sent


def test_gemini_history_leaves_out_private_notes():
    notes = [{"type": "thought", "signature": "SECRET"}]
    gemini = FakeGemini([notes + spoken("one"), spoken("two")])
    brain = GeminiBrain(gemini, "m", "guide")
    brain.think("first", None)
    brain.think("second", None)
    assert "SECRET" not in json.dumps(gemini.questions[1]["steps"])


def test_gemini_failure_does_not_damage_the_memory():
    brain = GeminiBrain(FakeGemini([spoken("one"), MentorError("busy"), spoken("three")]), "m", "g")
    brain.think("first", None)
    with pytest.raises(MentorError):
        brain.think("second", None)
    assert brain.think("third", None) == "three"
    assert len(brain.turns) == 2


@pytest.fixture
def claude(tmp_path, monkeypatch):
    shutil.copy(Path(__file__).parent / "fake_claude.py", tmp_path / "claude")
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin:/usr/local/bin")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    brain = ClaudeBrain("sonnet", "guide")
    yield brain
    brain.close()


def test_claude_stays_open_and_sees_the_picture(claude):
    first = json.loads(claude.think("hello", "PICTURE"))
    second = json.loads(claude.think("done", None))
    assert first["parts"] == ["text", "image"]
    assert (first["turn"], second["turn"]) == (1, 2)


def test_claude_uses_the_plan_and_not_the_api_key(claude):
    assert json.loads(claude.think("hello", None))["api_key"] is False
    claude.close()
    claude.billing = "api"
    assert json.loads(claude.think("hello", None))["api_key"] is True


def test_claude_restarts_and_is_told_the_conversation(claude, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "crash_on_2")
    claude.think("my goal is linked lists", None)
    with pytest.raises(MentorError):
        claude.think("done", None)
    again = json.loads(claude.think("are you there", None))
    assert again["turn"] == 1
    assert "my goal is linked lists" in again["text"] and "are you there" in again["text"]


def test_claude_not_signed_in_tells_you_what_to_do(claude, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "not_signed_in")
    with pytest.raises(MentorError, match="/login"):
        claude.think("hello", None)


def test_claude_that_hangs_is_stopped(claude, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "hang")
    monkeypatch.setattr(claude_brain, "TIMEOUT_SECONDS", 1)
    with pytest.raises(MentorError, match="stopped"):
        claude.think("hello", None)


def test_claude_sends_the_answer_in_pieces(desk):
    pieces = []
    claude = ClaudeBrain("sonnet", "guide")
    claude.get_ready()
    ready = claude.process
    reply = claude.think("hello", None, pieces.append)
    assert "".join(pieces).strip() == reply and "secret" not in "".join(pieces)
    assert claude.process is ready  # the one that we started early
    claude.close()
