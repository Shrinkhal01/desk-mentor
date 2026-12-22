import json
from types import SimpleNamespace

import pytest

from desk_mentor import hands as hands_file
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
    notes = {"mcp__mentor__write_note", "mcp__mentor__change_note"}
    assert all(name.startswith("mcp__mentor__") for name in set(allowed) - notes)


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


def test_claude_waits_for_your_ok_inside_one_step(desk, monkeypatch):
    """Issue 4: Claude ended its turn, and after Confirm nobody went on."""
    from desk_mentor.claude_tools import ClaudeTools
    desk.write_text("ready standard")
    hands = Hands({"ask_before": "risky"})
    tools = ClaudeTools(hands)
    said, order = [], []
    monkeypatch.setattr(hands_file.news, "listeners", [lambda *item: order.append(item)])
    monkeypatch.setattr(hands_file.news, "in_app", lambda: True)
    monkeypatch.setattr(hands_file.news, "LONGEST_WAIT_SECONDS", 0)

    def click(state):
        clock = SimpleNamespace(sleep=lambda _: desk.write_text(f"{state} standard"))
        monkeypatch.setattr(hands_file, "time", clock)
    act = {"action": {"text": "needs ok"}}
    hands.new_request(said.append)
    click("ready")
    assert "go on" in tools.use("desktop_act", act)["content"][0]["text"]
    click("paused")
    assert "Stop here" in tools.use("desktop_act", act)["content"][0]["text"]
    tools.close()
    assert len(said) == 1 and "Confirm" in said[0]                    # it asks only once
    assert order == [("freeze", "yes"), ("freeze", "")] * 2           # and nothing of ours moves


def test_it_starts_only_when_your_hand_is_still(desk, monkeypatch):
    desk.write_text("ready standard")
    hands = Hands({"ask_before": "risky"})
    seconds = [0.0, 0.1, 0.2, 0.6]
    monkeypatch.setattr(hands_file, "can_see_input", lambda: True)
    monkeypatch.setattr(hands_file, "seconds_since_input", lambda: seconds.pop(0))
    hands.wait_until_you_let_go()
    assert seconds == []


def test_a_card_that_was_not_confirmed_has_its_own_words(desk, monkeypatch):
    hands = Hands({"ask_before": "risky"})
    paused = {"session": {"state": "paused", "pause_cause": {"review": "expired"}}}
    monkeypatch.setattr(hands, "_status", lambda: paused)
    assert "10 seconds" in hands.pause_note() and hands.why_paused()
    paused["session"]["pause_cause"] = {"review": "target_changed"}
    assert "changed" in hands.pause_note()
