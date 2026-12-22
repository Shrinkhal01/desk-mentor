"""HANDS: lets the AI use the mouse and keyboard, through the DeskDive app.

DeskDive keeps you in control:
- touch the mouse or keyboard  -> it pauses
- press Escape twice           -> it stops
- a risky action               -> it waits for your click on its Confirm card
"""

import json
import shutil
import subprocess
import sys
import time

from . import status as news
from .errors import MentorError
from .settings import PROJECT_FOLDER

MODES = {"risky": "standard", "everything": "step_confirm"}

# Claude gets these DeskDive tools and nothing else.
TOOLS = ["desktop_observe", "desktop_act", "overlay_annotate", "session_status", "session_stop"]

OK_CHECK_SECONDS = 0.3


class Hands:
    def __init__(self, settings):
        self.program = shutil.which("deskdive")
        if not self.program:
            raise MentorError("DeskDive is not installed. See https://github.com/lymvista/DeskDive")
        if settings["ask_before"] not in MODES:
            raise MentorError('In settings.toml, ask_before must be "risky" or "everything".')
        self.mode = MODES[settings["ask_before"]]
        self.we_started_it = False

    def start(self):
        """Use the DeskDive that is already running, or start one."""
        status = self._status()
        if status is None:
            config = PROJECT_FOLDER / "deskdive" / f"{self.mode}.toml"
            result = self._run("--config", str(config), "daemon", "start")
            status = self._status()
            if result.returncode != 0 or status is None:
                raise MentorError("DeskDive did not start. Run: deskdive doctor")
            self.we_started_it = True

        if status["settings"]["mode"] != self.mode:
            raise MentorError("DeskDive is already running with other settings. "
                              "Run: deskdive daemon stop")

    def ready(self):
        """Get ready for a new request. Return False if you made an emergency stop."""
        status = self._status()
        if status is None:
            return True  # it crashed or was closed. The worker starts it again.
        state = status["session"]["state"]
        if state == "terminated":
            return False
        if state == "paused":
            # You touched the mouse earlier. Your new request means we may go on.
            self.resume()
        return True

    def state(self):
        """ready, running, reviewing (it waits for your OK), paused, terminated or off."""
        status = self._status()
        return status["session"]["state"] if status else "off"

    def wait_for_your_ok(self):
        """Wait while the Confirm card is open. Return True if you clicked Confirm.

        DeskDive closes the card after 10 seconds. It also closes when you click somewhere
        else or press a key. Then the session is paused, and nothing was done.
        """
        news.tell("asking", "yes")  # our own bar hides, because the card opens at the same place
        try:
            while self.state() == "reviewing":
                time.sleep(OK_CHECK_SECONDS)
        finally:
            news.tell("asking", "")
        return not self.is_stopped()

    def is_stopped(self):
        """True if you touched the mouse or made an emergency stop."""
        return self.state() in ("paused", "terminated", "off")

    def resume(self):
        result = self._run("session", "resume")
        if result.returncode != 0:
            raise MentorError("DeskDive cannot continue yet. Is a Confirm card still open?")

    def close(self):
        if self.we_started_it:
            self._run("daemon", "stop")
            self.we_started_it = False

    def claude_options(self):
        """The extra command line options that give Claude these tools."""
        server = {"command": self.program, "args": ["mcp"]}
        notes = {"command": sys.executable, "args": ["-m", "desk_mentor.notes_server"],
                 "env": {"PYTHONPATH": str(PROJECT_FOLDER)}}
        names = [f"mcp__deskdive__{tool}" for tool in TOOLS]
        names += ["mcp__notes__write_note", "mcp__notes__change_note"]
        servers = {"mcpServers": {"deskdive": server, "notes": notes}}
        return ["--mcp-config", json.dumps(servers), "--allowedTools", ",".join(names)]

    def _status(self):
        result = self._run("session", "status", "--json")
        if result.returncode != 0:
            return None
        try:
            return json.loads(result.stdout)["status"]
        except (ValueError, KeyError):
            return None

    def _run(self, *arguments):
        try:
            return subprocess.run([self.program, *arguments],
                                  capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            raise MentorError("DeskDive does not answer. Run: deskdive daemon stop")


def describe_tool(name, details):
    """Say in a few words what Claude is doing now."""
    if name.endswith("desktop_observe"):
        return "looking at the screen"
    if name.endswith("_note"):
        return f"writing the note: {details.get('title', '')}"
    if name.endswith("overlay_annotate"):
        return "drawing on the screen"
    if not name.endswith("desktop_act"):
        return ""

    update = details.get("update") or {}
    semantic = update.get("semantic_action")
    if semantic:
        return f"{semantic.get('intent')}: {semantic.get('target')}"

    action = details.get("action") or update.get("ready") or {}
    if "text" in action:
        return f"typing: {str(action['text'])[:60]}"
    if "key" in action:
        return "pressing: " + "+".join(action["key"].get("chord", []))
    return " ".join(action) or "working"
