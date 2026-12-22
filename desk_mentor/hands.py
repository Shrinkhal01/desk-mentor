"""HANDS: lets the AI use the mouse and keyboard, through the DeskDive app.

DeskDive keeps you in control:
- touch the mouse or keyboard  -> it pauses
- press Escape twice           -> it stops
- a risky action               -> it waits for your click on its Confirm card
"""

import json
import os
import shutil
import signal
import subprocess
import time
from contextlib import contextmanager

from . import status as news
from .errors import MentorError, ToolError
from .mac import can_see_input, seconds_since_input
from .settings import PROJECT_FOLDER
from .tools import DeskDiveTools, describe, is_waiting_for_ok

MODES = {"risky": "standard", "everything": "step_confirm"}

ANSWER_SECONDS = 10
OK_CHECK_SECONDS = 0.3
HAND_CHECK_SECONDS = 0.4
LET_GO_SECONDS = 10

# Why DeskDive paused, in simple words.
PAUSED = {
    "monitor_lost": "DeskDive lost sight of your mouse and keyboard, so it paused. "
                    "Move the mouse a little, then say continue.",
    "no_progress": "I tried a few times and nothing changed on the screen, so I stopped. "
                   "Say continue, and I'll try another way.",
}
TOUCHED = "I stopped because you used the mouse or the keyboard. Say continue, and I'll go on."
SCREEN_CHANGED = "The screen changed while the card was open, so DeskDive refused the step."
PAUSE_NOTES = {
    "monitor_lost": "Paused, because DeskDive lost sight of your mouse and keyboard.",
    "no_progress": "Paused, because nothing changed on the screen.",
    "operator": "Paused, and the last step was not done.",
    "expired": "I did not get your OK in 10 seconds, so this step was not done.",
    "target_changed": SCREEN_CHANGED, "focus_changed": SCREEN_CHANGED,
}
TOUCHED_NOTE = "Paused, because you used the mouse or the keyboard."
ASK_FOR_OK = "I need your OK for this step. Please click Confirm on the card."
STILL_SECONDS = 0.5       # so long without the mouse and the keyboard means: you let go


class Hands:
    def __init__(self, settings):
        self.program = shutil.which("deskdive")
        if not self.program:
            raise MentorError("DeskDive is not installed. See https://github.com/lymvista/DeskDive")
        if settings["ask_before"] not in MODES:
            raise MentorError('In settings.toml, ask_before must be "risky" or "everything".')
        self.mode = MODES[settings["ask_before"]]
        self.we_started_it = False
        self.process_id = None
        self._quick_tools = None
        self.claude_tools = None
        self.say = None
        self.has_asked = False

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
        self.process_id = (status.get("instance") or {}).get("pid")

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

    @contextmanager
    def stand_still(self):
        """Use it around every action.

        When you click Confirm, DeskDive compares the screen with its last picture. If something
        moved, it refuses your click, to be safe. So our own eye and label must not move.
        """
        news.stand_still()
        try:
            yield
        finally:
            news.move_again()

    def needs_your_ok(self, answer):
        """True if DeskDive shows its Confirm card now. Nothing has happened yet."""
        return is_waiting_for_ok(answer)

    def wait_for_your_ok(self):
        """Wait while the Confirm card is open. Return True if you clicked Confirm.

        DeskDive closes the card after 10 seconds. It also closes when you click somewhere
        else or press a key. Then the session is paused, and nothing was done.
        """
        if self.say and not self.has_asked:  # once for each request is enough
            self.has_asked = True
            self.say(ASK_FOR_OK + "\n")
        while self.state() in ("reviewing", "running"):
            time.sleep(OK_CHECK_SECONDS)
        return not self.is_stopped()

    def new_request(self, say):
        """say tells you something at once, while the AI is still working."""
        self.say = say
        self.has_asked = False

    def is_stopped(self):
        """True if you touched the mouse or made an emergency stop."""
        return self.state() in ("paused", "terminated", "off")

    def quick_tools(self):
        """A second line to DeskDive for simple actions, so they never wait for the AI's line."""
        if self._quick_tools is None or self._quick_tools.has_ended():
            self._quick_tools = DeskDiveTools(self.program)
        return self._quick_tools

    def pause_cause(self):
        status = self._status() or {"session": {}}
        cause = status["session"].get("pause_cause")
        return str(cause["review"]) if isinstance(cause, dict) and "review" in cause else str(cause)

    def why_paused(self):
        """What it says."""
        return PAUSED.get(self.pause_cause(), TOUCHED)

    def pause_note(self):
        """The short words next to the Continue button."""
        return PAUSE_NOTES.get(self.pause_cause(), TOUCHED_NOTE)

    def wait_until_you_let_go(self):
        """You have just clicked or typed. The work must not begin while your hand still moves,
        because then DeskDive would pause at once."""
        start = time.monotonic()
        told = False
        while can_see_input() and seconds_since_input() < STILL_SECONDS:
            waited = time.monotonic() - start
            if waited > LET_GO_SECONDS:
                return
            if waited > 1.5 and not told:
                news.note("Please let go of the mouse and the keyboard.")
                told = True
            time.sleep(0.05)

    def first_look(self, look):
        """Take the first picture for a new request. Return None if it stays paused.

        DeskDive pauses if your hand moves the mouse while it takes a picture. At this moment
        you have just asked for something, and nothing is done yet. So we wait until you let go.
        """
        end = time.monotonic() + LET_GO_SECONDS
        told = False
        while True:
            try:
                return look()
            except ToolError:
                if self.state() != "paused":
                    raise
            if time.monotonic() > end:
                return None
            if not told and time.monotonic() > end - LET_GO_SECONDS + 1:
                news.note("Please let go of the mouse for a moment.")
                told = True
            time.sleep(HAND_CHECK_SECONDS)
            self._run("session", "resume")

    def resume(self):
        result = self._run("session", "resume")
        if result.returncode == 0:
            return
        if self.state() == "reviewing":
            raise MentorError("A Confirm card is still open. Click Confirm or Cancel on it.")
        raise MentorError("DeskDive cannot continue yet. Move the mouse a little, and ask again.")

    def close(self):
        if self.claude_tools:
            self.claude_tools.close()
            self.claude_tools = None
        if self._quick_tools:
            self._quick_tools.close()
            self._quick_tools = None
        if not self.we_started_it:
            return
        self.we_started_it = False
        try:
            self._run("daemon", "stop")
            for _ in range(20):  # it says yes first and ends a moment later
                if self._status() is None:
                    break
                time.sleep(0.1)
        except MentorError:  # it hangs. We started it, so we may end it.
            if self.process_id:
                os.kill(self.process_id, signal.SIGKILL)

    def claude_options(self):
        """The extra command line options that give Claude its tools, and nothing else."""
        from .claude_tools import ClaudeTools
        if self.claude_tools is None:
            self.claude_tools = ClaudeTools(self)
        servers = {"mcpServers": {"mentor": self.claude_tools.server()}}
        return ["--mcp-config", json.dumps(servers),
                "--allowedTools", ",".join(self.claude_tools.names())]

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
                                  capture_output=True, text=True, timeout=ANSWER_SECONDS)
        except subprocess.TimeoutExpired:
            raise MentorError("DeskDive does not answer. Start desk-mentor again: ./start --restart")


def describe_tool(name, details):
    """Say in a few words what Claude is doing now."""
    if name.endswith("desktop_observe"):
        return describe("look", {})
    if name.endswith("_note"):
        return describe("write_note", details)
    if name.endswith("overlay_annotate"):
        return "Drawing on the screen"
    if not name.endswith("desktop_act"):
        return ""

    update = details.get("update") or {}
    action = details.get("action") or update.get("ready") or {}
    wish = update.get("semantic_action") or action.get("semantic_action") or {}
    if wish.get("intent") == "launch_app":
        return describe("open_app", {"app": wish.get("target", "an app")})
    if wish.get("intent") == "open_url":
        return describe("open_website", {"address": wish.get("target", "")})
    if "key" in action:
        return describe("press_keys", {"keys": action["key"].get("chord", [])})
    if "text" in action:
        return describe("type_text", {})
    return describe(next(iter(action), ""), {})
