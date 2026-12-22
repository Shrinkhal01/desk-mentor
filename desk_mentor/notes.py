"""NOTES: writes into Apple's Notes app directly, without the mouse and keyboard.

Typing a list needs the Enter key, and DeskDive asks for your OK before every Enter.
Notes also accepts whole notes from a small script. That takes one step and is much faster.

It can only make new notes, and change a note that it made itself in this session.
"""

import html
import shutil
import subprocess

from .errors import ToolError

SECONDS = 60  # long, because macOS may ask you once for permission

# The text comes in as an argument and is never a part of the script. So a note with
# strange signs in it can never become a command.
NEW_NOTE = """
on run argv
    tell application "Notes"
        set theNote to make new note with properties {body:item 1 of argv}
        set theId to id of theNote
        try
            show theNote
            activate
        end try
        return theId
    end tell
end run
"""
CHANGE_NOTE = """
on run argv
    tell application "Notes"
        set body of note id (item 1 of argv) to item 2 of argv
        try
            show note id (item 1 of argv)
            activate
        end try
    end tell
end run
"""
READ_NOTE = """
on run argv
    tell application "Notes" to return plaintext of note id (item 1 of argv)
end run
"""
COUNT_ACCOUNTS = 'tell application "Notes" to return count of accounts'
NO_PERMISSION = "-1743"
LIST_TAGS = {"bullets": "ul", "numbers": "ol"}


def make_body(title, lines, style):
    """Notes keeps its text as simple HTML."""
    safe = [html.escape(str(line).strip(), quote=False) for line in lines if str(line).strip()]
    body = f"<h1>{html.escape(str(title), quote=False)}</h1>" if title else ""
    if style in LIST_TAGS:
        tag = LIST_TAGS[style]
        items = "".join(f"<li>{line}</li>" for line in safe)
        return f"{body}<{tag}>{items}</{tag}>"
    return body + "".join(f"<div>{line}</div>" for line in safe)


class Notes:
    def __init__(self):
        self.note = None        # the id of the last note we made
        self.text = ""          # what it said when we last wrote it
        self.description = ""   # for the AI, so it knows what "that list" means

    def check(self):
        """Is Notes ready, and may we use it? This changes nothing."""
        self._run(COUNT_ACCOUNTS)
        return "may write in the Notes app"

    def write(self, title, lines, style):
        self.note = self._run(NEW_NOTE, make_body(title, lines, style))
        return self._check(title, lines, style)

    def change(self, title, lines, style):
        if not self.note:
            raise ToolError("You have not written a note in this session. Use write_note.")
        if self._read().split() != self.text.split():  # spaces do not matter
            raise ToolError("The user has changed this note. Do not overwrite it. "
                            "Use write_note to make a new one, and tell the user.")
        self._run(CHANGE_NOTE, self.note, make_body(title, lines, style))
        return self._check(title, lines, style)

    def _check(self, title, lines, style):
        """Read the note again, so we report what is really there."""
        self.text = self._read()
        self.description = f"title: {title}, style: {style}, lines: {list(lines)}"
        missing = [line for line in lines if str(line).strip() not in self.text]
        if missing:
            raise ToolError(f"These lines are missing in the note: {missing}")
        return f"The note is open in Notes. It now says:\n{self.text}"

    def _read(self):
        return self._run(READ_NOTE, self.note)

    def _run(self, script, *details):
        if not shutil.which("osascript"):
            raise ToolError("Notes works only on a Mac.")
        try:
            result = subprocess.run(["osascript", "-", *details], input=script,
                                    capture_output=True, text=True, timeout=SECONDS)
        except subprocess.TimeoutExpired:
            raise ToolError("Notes did not answer. Perhaps macOS shows a permission question.")
        if NO_PERMISSION in result.stderr:
            raise ToolError("macOS does not allow this yet. Ask the user to open System Settings, "
                            "Privacy & Security, Automation, and turn on Notes for desk-mentor "
                            "or Terminal.")
        if result.returncode != 0:
            raise ToolError(f"Notes had a problem: {result.stderr.strip()[:200]}")
        return result.stdout.strip()
