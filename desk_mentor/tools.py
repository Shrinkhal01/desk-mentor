"""TOOLS: the simple actions that Gemini may ask for, and how DeskDive does them.

Gemini says, for example: click, x=250, y=500.
We send that to DeskDive, take a new picture, and give the picture back to Gemini.
"""

import base64
import io
import json
import subprocess
import threading
import time
from urllib.parse import urlsplit

import numpy as np
from PIL import Image

from .errors import MentorError, ToolError

PICTURE_SIZE = [1600, 1600]
ANSWER_SECONDS = 60
SCREEN_CHANGES_SECONDS = 0.5  # after a click, a scroll or a drag
TYPING_SECONDS = 0.2          # typing changes the screen at once
APP_OPENS_SECONDS = 2.5
FIRST_LOOK_SECONDS = 0.4      # after an app opens, look again and again until it stands still
LOOK_AGAIN_SECONDS = 0.15
ALREADY_OPEN_SECONDS = 1.2    # nothing changes when the app was in front already
SMALL_SIZE = (96, 60)
LONGEST_WAIT_SECONDS = 10
STALE = "Stale observation"
NOTE_TOOLS = ("write_note", "change_note")
SIMPLE_WORDS = {"look": "Looking at the screen", "click": "Clicking", "double_click": "Clicking",
                "right_click": "Opening a menu", "type_text": "Typing", "scroll": "Scrolling",
                "drag": "Dragging", "wait": "Waiting"}
MOUSE_TOOLS = ("click", "double_click", "right_click", "scroll")


def tool(name, description, **properties):
    """Describe one tool in the way the Gemini API wants it."""
    return {
        "type": "function",
        "name": name,
        "description": description,
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
        },
    }


def number(description):
    return {"type": "integer", "description": description}


def text(description):
    return {"type": "string", "description": description}


def note_tool(name, description):
    return tool(name, description,
                title=text("A short title"),
                lines={"type": "array", "items": {"type": "string"},
                       "description": "One text for each line or list item"},
                style={"type": "string", "enum": ["bullets", "numbers", "plain"],
                       "description": "bullets for a list"},
                nothing_left={"type": "boolean", "description":
                              "true if my whole request is done after this note"})


X = number("From 0 (left edge) to 1000 (right edge) of the picture")
Y = number("From 0 (top edge) to 1000 (bottom edge) of the picture")

TOOLS = [
    tool("look", "Take a new picture of the screen."),
    tool("open_app", "Open a Mac app, or bring it to the front. Use this and not the Dock.",
         app=text("The app's name, such as Notes or Google Chrome")),
    tool("open_website", "Open a web address in the browser.",
         address=text("The full address, starting with https://")),
    tool("click", "Click once at this place.", x=X, y=Y),
    tool("double_click", "Click twice at this place.", x=X, y=Y),
    tool("right_click", "Open the menu at this place.", x=X, y=Y),
    tool("type_text", "Type text where the cursor is. Put all lines in one text, with \\n between "
         "them, because the user must confirm each text or key that starts a new line.",
         text=text("The text to type")),
    tool("press_keys", "Press one key, or several keys together.",
         keys={"type": "array", "items": {"type": "string"},
               "description": 'Such as ["cmd", "n"] or ["enter"]'}),
    tool("scroll", "Scroll at this place.", x=X, y=Y,
         amount=number("Positive goes down, negative goes up. 5 is a small scroll")),
    tool("drag", "Drag from one place to another.", from_x=X, from_y=Y, to_x=X, to_y=Y),
    note_tool("write_note", "Make a new note in the Notes app. Always use this for notes and "
              "lists in Notes. It needs no clicks and no typing."),
    note_tool("change_note", "Write the last note again, with new content. Give the whole note, "
              "not only the new part. Only for a note that you made with write_note."),
    tool("wait", "Wait for something to load.", seconds=number("From 1 to 10")),
]


def place(x, y):
    """Gemini counts from 0 to 1000. DeskDive counts from 0 to 1."""
    x = min(max(float(x), 0), 1000) / 1000
    y = min(max(float(y), 0), 1000) / 1000
    return {"point": {"x": x, "y": y}}


def click(details, button="left", count=1):
    target = place(details["x"], details["y"])
    return {"action": {"click": {"target": target, "button": button, "count": count}}}


def native(intent, target, effect):
    return {"update": {"semantic_action": {
        "intent": intent, "target": target, "expected_effect": effect}}}


def to_deskdive(name, details):
    """Translate one Gemini action into a DeskDive action."""
    if name == "open_app":
        return native("launch_app", details["app"], "The app is in front")
    if name == "open_website":
        return native("open_url", details["address"], "The page is open")
    if name == "click":
        return click(details)
    if name == "double_click":
        return click(details, count=2)
    if name == "right_click":
        return click(details, button="right")
    if name == "type_text":
        return {"action": {"text": str(details["text"])}}
    if name == "press_keys":
        return {"action": {"key": {"chord": [str(key) for key in details["keys"]]}}}
    if name == "scroll":
        target = place(details["x"], details["y"])
        return {"action": {"scroll": {"target": target, "delta": int(details["amount"])}}}
    if name == "drag":
        start = place(details["from_x"], details["from_y"])
        end = place(details["to_x"], details["to_y"])
        return {"action": {"drag": {"from": start, "to": end}}}
    raise KeyError(name)


def describe(name, details):
    """Say in a few words what is happening now."""
    if name in NOTE_TOOLS:
        return f"Writing the note {details.get('title', '')}"
    if name == "open_app":
        return f"Opening {details.get('app', 'an app')}"
    if name == "open_website":
        return f"Opening {short_address(details.get('address', ''))}"
    if name == "press_keys":
        return f"Pressing {'+'.join(str(key) for key in details.get('keys') or [])}"
    return SIMPLE_WORDS.get(name, "Working")


def short_address(address):
    """https://www.youtube.com/results?q=x -> youtube.com"""
    return urlsplit(str(address)).netloc.removeprefix("www.") or "a page"


def make_small(data):
    try:
        with Image.open(io.BytesIO(base64.b64decode(data))) as picture:
            picture.draft("L", SMALL_SIZE)
            return np.asarray(picture.convert("L").resize(SMALL_SIZE), dtype=np.int16)
    except (OSError, ValueError):
        return None


def is_same(one, two):
    """A blinking cursor is still the same. A new window is not."""
    if one is None or two is None:
        return False
    return np.count_nonzero(np.abs(one - two) > 12) < one.size * 0.01


def is_waiting_for_ok(answer):
    for part in answer.get("content", []):
        try:
            if json.loads(part.get("text", "")).get("status") == "reviewing":
                return True
        except (ValueError, AttributeError):
            continue
    return False


def seconds_to_wait(name):
    """How long the screen needs before a new picture is useful."""
    if name in ("open_app", "open_website"):
        return APP_OPENS_SECONDS
    if name in ("type_text", "press_keys"):
        return TYPING_SECONDS
    return SCREEN_CHANGES_SECONDS


class DeskDiveStopped(MentorError):
    """DeskDive crashed, or somebody closed it."""


class DeskDiveTools:
    """Talks to DeskDive. One line of JSON goes out, and one line comes back (MCP)."""

    def __init__(self, program):
        self.process = subprocess.Popen(
            [program, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True)
        self.last_id = 0
        self.last_small = None  # a tiny copy of the last picture, to see if something changed
        self._send("initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "desk-mentor", "version": "1"}})

    def list_tools(self):
        return self._send("tools/list", {})["tools"]

    def use(self, name, arguments):
        """Send it as it is, and return the whole answer."""
        return self._send("tools/call", {"name": name, "arguments": arguments})

    def look(self):
        """Return a picture of the screen as base64 JPEG text."""
        answer = self._call("desktop_observe", {"max_size": PICTURE_SIZE})
        for part in answer["content"]:
            if part["type"] == "image":
                self.last_small = make_small(part["data"])
                return part["data"]
        raise ToolError("There is no picture.")

    def look_when_calm(self, name):
        """Wait only until the screen has changed and stands still, then return the picture."""
        most = seconds_to_wait(name)
        if most <= SCREEN_CHANGES_SECONDS:
            time.sleep(most)
            return self.look()
        before, end = self.last_small, time.monotonic() + most
        enough = time.monotonic() + ALREADY_OPEN_SECONDS
        time.sleep(FIRST_LOOK_SECONDS)
        picture, small = self.look(), self.last_small
        while time.monotonic() < end:
            time.sleep(LOOK_AGAIN_SECONDS)
            older, (picture, small) = small, (self.look(), self.last_small)
            stands_still = is_same(older, small)
            if stands_still and (not is_same(before, small) or time.monotonic() > enough):
                break
        return picture

    def do(self, name, details, wait=True):
        """Do one action. Raise ToolError if it did not work.

        Return True if DeskDive answers "reviewing". Then nothing has happened yet, because it
        shows its Confirm card and waits for you.
        """
        if name == "look":
            return False
        try:
            if name == "wait":
                time.sleep(min(max(int(details["seconds"]), 1), LONGEST_WAIT_SECONDS))
                return False
            request = to_deskdive(name, details)
        except (KeyError, TypeError, ValueError) as error:
            raise ToolError(f"Wrong tool or missing details: {error}")

        if name in MOUSE_TOOLS:
            request["post_action"] = "client_managed"  # we look at the result ourselves
        try:
            answer = self._call("desktop_act", request)
        except ToolError as error:
            if STALE not in str(error):
                raise
            self.look()  # DeskDive wants a new look at the screen first. Nothing was done yet.
            answer = self._call("desktop_act", request)
        if is_waiting_for_ok(answer):
            return True
        if wait:
            time.sleep(seconds_to_wait(name))
        return False

    def has_ended(self):
        return self.process.poll() is not None

    def close(self):
        self.process.kill()
        self.process.wait()
        self.process.stdout.close()
        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass  # DeskDive had already stopped

    def _call(self, name, arguments):
        answer = self.use(name, arguments)
        if answer.get("isError"):
            words = [part.get("text", "") for part in answer.get("content", [])]
            raise ToolError(" ".join(words)[:500])
        return answer

    def _send(self, method, parameters):
        self.last_id += 1
        message = {"jsonrpc": "2.0", "id": self.last_id,
                   "method": method, "params": parameters}
        alarm = threading.Timer(ANSWER_SECONDS, self.process.kill)
        alarm.start()
        try:
            self.process.stdin.write(json.dumps(message) + "\n")
            self.process.stdin.flush()
            line = self.process.stdout.readline()
        except BrokenPipeError:
            line = ""
        finally:
            alarm.cancel()

        if not line:
            raise DeskDiveStopped("DeskDive stopped. Start desk-mentor again.")
        answer = json.loads(line)
        if "error" in answer:
            raise ToolError(str(answer["error"].get("message"))[:500])
        return answer["result"]
