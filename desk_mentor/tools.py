"""TOOLS: the simple actions that Gemini may ask for, and how DeskDive does them.

Gemini says, for example: click, x=250, y=500.
We send that to DeskDive, take a new picture, and give the picture back to Gemini.
"""

import json
import subprocess
import threading
import time

from . import status
from .errors import MentorError

PICTURE_SIZE = [1600, 1600]
ANSWER_SECONDS = 300      # long, because a Confirm card waits for you
HINT_SECONDS = 4          # after this long, a Confirm card is probably open
SCREEN_CHANGES_SECONDS = 0.7
APP_OPENS_SECONDS = 2.5
LONGEST_WAIT_SECONDS = 10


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
    tool("type_text", "Type text where the cursor is.", text=text("The text to type")),
    tool("press_keys", "Press one key, or several keys together.",
         keys={"type": "array", "items": {"type": "string"},
               "description": 'Such as ["cmd", "n"] or ["enter"]'}),
    tool("scroll", "Scroll at this place.", x=X, y=Y,
         amount=number("Positive goes down, negative goes up. 5 is a small scroll")),
    tool("drag", "Drag from one place to another.", from_x=X, from_y=Y, to_x=X, to_y=Y),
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
    if name == "look":
        return "looking at the screen"
    values = ", ".join(str(value)[:60] for value in details.values())
    return f"{name.replace('_', ' ')}: {values}"


class DeskDiveTools:
    """Talks to DeskDive. One line of JSON goes out, and one line comes back (MCP)."""

    def __init__(self, program):
        self.process = subprocess.Popen(
            [program, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True)
        self.last_id = 0
        self._send("initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "desk-mentor", "version": "1"}})

    def look(self):
        """Return a picture of the screen as base64 JPEG text."""
        answer = self._call("desktop_observe", {"max_size": PICTURE_SIZE})
        for part in answer["content"]:
            if part["type"] == "image":
                return part["data"]
        raise ToolError("There is no picture.")

    def do(self, name, details):
        """Do one action. Raise ToolError if it did not work.

        DeskDive may answer "reviewing". Then nothing has happened yet, and it waits for you.
        The worker asks hands.wait_for_your_ok() after each action.
        """
        if name == "look":
            return
        if name == "wait":
            time.sleep(min(max(int(details["seconds"]), 1), LONGEST_WAIT_SECONDS))
            return
        try:
            request = to_deskdive(name, details)
        except (KeyError, TypeError, ValueError) as error:
            raise ToolError(f"Wrong tool or missing details: {error}")

        self._call("desktop_act", request)
        opens_something = name in ("open_app", "open_website")
        time.sleep(APP_OPENS_SECONDS if opens_something else SCREEN_CHANGES_SECONDS)

    def close(self):
        self.process.kill()
        self.process.wait()
        self.process.stdin.close()
        self.process.stdout.close()

    def _call(self, name, arguments):
        answer = self._send("tools/call", {"name": name, "arguments": arguments})
        if answer.get("isError"):
            words = [part.get("text", "") for part in answer.get("content", [])]
            raise ToolError(" ".join(words)[:500])
        return answer

    def _send(self, method, parameters):
        self.last_id += 1
        message = {"jsonrpc": "2.0", "id": self.last_id,
                   "method": method, "params": parameters}
        hint = threading.Timer(HINT_SECONDS, show_confirm_hint)
        alarm = threading.Timer(ANSWER_SECONDS, self.process.kill)
        hint.start()
        alarm.start()
        try:
            self.process.stdin.write(json.dumps(message) + "\n")
            self.process.stdin.flush()
            line = self.process.stdout.readline()
        except BrokenPipeError:
            line = ""
        finally:
            hint.cancel()
            alarm.cancel()

        if not line:
            raise MentorError("DeskDive stopped. Start desk-mentor again.")
        answer = json.loads(line)
        if "error" in answer:
            raise ToolError(str(answer["error"].get("message"))[:500])
        return answer["result"]


class ToolError(Exception):
    """One action failed. Gemini is told why, so it can try another way."""


def show_confirm_hint():
    status.note("DeskDive may need your OK. Look for its card, then click Confirm or Cancel.")
