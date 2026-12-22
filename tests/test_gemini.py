from types import SimpleNamespace

import pytest
import requests

from desk_mentor import gemini as gemini_file
from desk_mentor.errors import BusyError, LimitError, MentorError
from desk_mentor.gemini import Gemini, read_audio, read_text
from tests.fakes import spoken


class Reply:
    def __init__(self, status_code, data):
        self.status_code = status_code
        self.data = data

    def json(self):
        if self.data is None:
            raise ValueError
        return self.data


def prepare(monkeypatch, replies):
    calls = []

    def post(url, json, headers, timeout):
        calls.append(dict(json))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(gemini_file.requests, "Session", lambda: SimpleNamespace(post=post))
    monkeypatch.setattr(gemini_file, "busy_until", {})
    monkeypatch.setattr(gemini_file.time, "sleep", lambda seconds: None)
    return calls


GOOD = Reply(200, {"status": "completed", "steps": spoken("hi"), "usage": {"total_tokens": 7}})


def test_tries_again_after_a_bad_moment(monkeypatch):
    calls = prepare(monkeypatch, [requests.ConnectionError(), Reply(503, None), GOOD])
    gemini = Gemini("key")
    assert read_text(gemini.ask("m", [])) == "hi"
    assert len(calls) == 3 and gemini.tokens_used == 7
    assert calls[0]["store"] is False


@pytest.mark.parametrize("status, words", [(429, "limit"), (403, "key"), (404, "model")])
def test_errors_say_what_to_do(monkeypatch, status, words):
    calls = prepare(monkeypatch, [Reply(status, {"error": {"message": "x"}})])
    with pytest.raises(MentorError, match=words):
        Gemini("key").ask("m", [])
    assert len(calls) == 1


def test_gives_up_politely_without_internet(monkeypatch):
    prepare(monkeypatch, [requests.ConnectionError()] * 3)
    with pytest.raises(MentorError, match="internet"):
        Gemini("key").ask("m", [])


def test_a_busy_model_is_replaced_by_the_backup(monkeypatch):
    calls = prepare(monkeypatch, [Reply(503, None), Reply(503, None), GOOD])
    assert read_text(Gemini("key", ["backup"]).ask("main", [])) == "hi"
    # No second try for the first model. The last one gets more tries, because nothing is left.
    assert [call["model"] for call in calls] == ["main", "backup", "backup"]


def test_a_busy_model_rests_for_five_minutes(monkeypatch):
    clock = [1000]
    calls = prepare(monkeypatch, [Reply(503, None), GOOD, GOOD, GOOD])
    monkeypatch.setattr(gemini_file.time, "time", lambda: clock[0])
    gemini = Gemini("key", ["backup"])
    gemini.ask("main", [])
    gemini.ask("main", [])
    clock[0] += 301
    gemini.ask("main", [])
    assert [call["model"] for call in calls] == ["main", "backup", "backup", "main"]


@pytest.mark.parametrize("status", [404, 429])
def test_a_model_that_is_unknown_or_used_up_is_replaced_at_once(monkeypatch, status):
    calls = prepare(monkeypatch, [Reply(status, None), Reply(status, None), GOOD])
    Gemini("key", ["second", "third"]).ask("main", [])
    assert [call["model"] for call in calls] == ["main", "second", "third"]


def test_the_backup_is_not_used_for_voice(monkeypatch):
    calls = prepare(monkeypatch, [Reply(503, None)] * 3)
    with pytest.raises(MentorError, match="busy"):
        Gemini("key", ["backup"]).ask("voice", [], response_format={"type": "audio"})
    assert len(calls) == 3


def test_reads_only_real_output():
    steps = [{"type": "thought", "content": [{"type": "text", "text": "secret"}]}] + spoken("yes")
    assert read_text(steps) == "yes"
    assert read_audio(steps) == ""


def used_up(time_left):
    return Reply(429, {"error": {"message": f"limit: 20 per day. Please retry in {time_left} or upgrade"}})


def test_a_limit_for_the_day_is_said_once_and_clearly(monkeypatch):
    calls = prepare(monkeypatch, [used_up("15h36m55s"), used_up("2h0m1s")])
    gemini = Gemini("key", ["backup"])
    for _ in range(2):
        with pytest.raises(LimitError, match="used up until"):
            gemini.ask("main", [])
    assert len(calls) == 2  # the second time it does not even ask


def test_a_short_limit_is_not_a_limit_for_the_day(monkeypatch):
    prepare(monkeypatch, [used_up("15h1m1s"), used_up("21.5s")])
    with pytest.raises(BusyError):
        Gemini("key", ["backup"]).ask("main", [])
