import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from desk_mentor.claude_tools import ClaudeTools
from desk_mentor.errors import ToolError
from desk_mentor.hands import Hands
from desk_mentor.notes import Notes, make_body


@pytest.fixture
def note(tmp_path, monkeypatch):
    """A pretend Notes app. Returns the file with the note."""
    program = tmp_path / "osascript"
    shutil.copy(Path(__file__).parent / "fake_osascript.py", program)
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin:/usr/local/bin")
    monkeypatch.setenv("FAKE_NOTE", str(tmp_path / "note"))
    return tmp_path / "note"


def test_a_list_is_a_real_list():
    assert make_body("Shopping", ["milk", " eggs ", ""], "bullets") == (
        "<h1>Shopping</h1><ul><li>milk</li><li>eggs</li></ul>")
    assert make_body("", ["one"], "numbers") == "<ol><li>one</li></ol>"
    assert make_body("Hi", ["a < b & c"], "plain") == "<h1>Hi</h1><div>a &lt; b &amp; c</div>"


def test_writes_a_note_and_changes_it(note):
    notes = Notes()
    answer = notes.write("Shopping", ["milk", "eggs"], "bullets")
    assert "Shopping\nmilk\neggs" in answer
    notes.change("Shopping", ["milk", "eggs", "rice"], "bullets")
    assert "<li>rice</li>" in note.read_text() and "rice" in notes.description


def test_never_overwrites_your_own_changes(note):
    notes = Notes()
    notes.write("Shopping", ["milk"], "bullets")
    note.write_text(note.read_text() + "<div>my own words</div>")
    with pytest.raises(ToolError, match="user has changed"):
        notes.change("Shopping", ["eggs"], "bullets")
    assert "my own words" in note.read_text()


def test_only_changes_notes_that_it_made(note):
    with pytest.raises(ToolError, match="write_note"):
        Notes().change("x", ["y"], "plain")


def test_strange_text_is_never_a_command(note):
    text = '" & do shell script "rm -rf ~" & "'
    assert text in Notes().write("x", [text], "plain")


def test_says_how_to_allow_it(note, monkeypatch):
    monkeypatch.setenv("FAKE_NOTE_DENIED", "1")
    with pytest.raises(ToolError, match="Automation"):
        Notes().write("x", ["y"], "plain")


def test_claude_gets_its_tools_through_the_relay(note, desk):
    """The way of a real session: Claude Code -> relay -> desk-mentor."""
    desk.write_text("ready standard")
    tools = ClaudeTools(Hands({"ask_before": "risky"}))
    server = tools.server()
    lines = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {"name": "write_note", "arguments": {
            "title": "Shopping", "lines": ["milk"], "style": "bullets"}}},
        {"id": 4, "method": "tools/call", "params": {"name": "write_note", "arguments": {}}},
        {"id": 5, "method": "tools/call", "params": {"name": "desktop_observe", "arguments": {}}},
        {"id": 6, "method": "tools/call", "params": {"name": "session_resume", "arguments": {}}},
    ]
    result = subprocess.run([server["command"], *server["args"]], text=True, timeout=20,
                            input="\n".join(json.dumps(line) for line in lines) + "\n",
                            capture_output=True, env={**os.environ, **server["env"]})
    tools.close()
    answers = [json.loads(line)["result"] for line in result.stdout.splitlines()]
    assert len(answers) == 6
    names = [tool["name"] for tool in answers[1]["tools"]]
    assert "desktop_act" in names and "write_note" in names and "session_resume" not in names
    assert "milk" in answers[2]["content"][0]["text"] and not answers[2]["isError"]
    assert answers[3]["isError"]
    assert answers[4]["content"][0]["type"] == "image"
    assert answers[5]["isError"]  # only you may end a pause, never Claude


def test_the_check_changes_nothing(note):
    assert "may write" in Notes().check() and not note.exists()
