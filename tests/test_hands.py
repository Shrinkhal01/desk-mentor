import json

import pytest

from desk_mentor.claude_brain import ClaudeBrain, read_progress
from desk_mentor.errors import MentorError
from desk_mentor.hands import Hands, describe_tool
from desk_mentor.session import Session


def test_starts_and_stops_its_own_deskdive(desk):
    hands = Hands({"ask_before": "everything"})
    hands.start()
    assert desk.read_text() == "ready step_confirm"
    hands.close()
    assert not desk.exists()


def test_leaves_your_running_deskdive_alone(desk):
    desk.write_text("ready standard")
    hands = Hands({"ask_before": "risky"})
    hands.start()
    hands.close()
    assert desk.exists()


def test_refuses_a_deskdive_with_weaker_rules(desk):
    desk.write_text("ready standard")
    with pytest.raises(MentorError, match="other settings"):
        Hands({"ask_before": "everything"}).start()


def test_a_wrong_setting_is_refused(desk):
    with pytest.raises(MentorError, match="ask_before"):
        Hands({"ask_before": "never"})


def test_touching_the_mouse_is_only_a_pause(desk):
    hands = Hands({"ask_before": "risky"})
    desk.write_text("paused standard")
    assert hands.ready() is True
    assert desk.read_text() == "ready standard"


def test_an_emergency_stop_stays_stopped(desk):
    hands = Hands({"ask_before": "risky"})
    desk.write_text("terminated standard")
    assert hands.ready() is False
    assert desk.read_text() == "terminated standard"


class Eyes:
    open = True

    def look(self):
        return "PICTURE" if self.open else None


class Brain:
    def __init__(self):
        self.heard = []

    def think(self, words, picture, on_piece=None):
        self.heard.append(words)
        return "Done."


def run(lines, hands):
    brain = Brain()
    lines = iter(lines)
    Session(lambda: next(lines), Eyes(), brain, None, hands).run()
    return brain.heard


def test_only_the_word_continue_ends_an_emergency_stop(desk):
    hands = Hands({"ask_before": "risky"})
    desk.write_text("terminated standard")
    assert run(["open Notes", "Continue.", "open Notes", "bye"], hands) == ["Continue.", "open Notes"]


def test_no_work_with_closed_eyes(desk):
    hands = Hands({"ask_before": "risky"})
    desk.write_text("ready standard")
    assert run(["close your eyes", "open Notes", "continue", "bye"], hands) == []


def test_claude_gets_the_screen_tools_and_nothing_else(desk, monkeypatch):
    started = []
    real_popen = __import__("subprocess").Popen

    def popen(command, **options):
        started.append(command)
        return real_popen(command, **options)

    monkeypatch.setattr("desk_mentor.claude_brain.subprocess.Popen", popen)
    brain = ClaudeBrain("sonnet", "guide", hands=Hands({"ask_before": "risky"}))
    brain.think("hello", None)
    brain.close()
    command = started[0]
    assert command[command.index("--tools") + 1] == ""
    allowed = command[command.index("--allowedTools") + 1].split(",")
    notes = {"mcp__notes__write_note", "mcp__notes__change_note"}
    assert all(name.startswith("mcp__deskdive__") for name in set(allowed) - notes)


def test_shows_what_claude_is_doing():
    part = {"type": "tool_use", "name": "mcp__deskdive__desktop_act",
            "input": {"action": {"text": "hello"}}}
    line = json.dumps({"type": "assistant", "message": {"content": [part]}})
    assert read_progress(line) == ["Typing"]
    assert read_progress("not json") == []
    act = "desktop_act"
    assert describe_tool(act, {"action": {"key": {"chord": ["cmd", "s"]}}}) == "Pressing cmd+s"
    assert describe_tool(act, {"action": {"click": {}}}) == "Clicking"
    launch = {"semantic_action": {"intent": "launch_app", "target": "Notes"}}
    assert describe_tool(act, {"update": launch}) == "Opening Notes"
    page = {"semantic_action": {"intent": "open_url", "target": "https://mail.google.com/mail/u/0"}}
    assert describe_tool(act, {"action": page}) == "Opening mail.google.com"  # not "semantic_action"
