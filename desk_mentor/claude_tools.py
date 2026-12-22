"""CLAUDE TOOLS: what Claude may use. They run inside desk-mentor, not inside Claude.

- the tools of DeskDive, to see the screen, to click and to type
- write_note and change_note, the same two Notes tools that Gemini has

Every click goes through here. So our own windows can stand still first, and we can wait for your
Confirm. Claude gets its answer only when you have decided.
Claude talks to us with MCP: one line of JSON comes in, and one line goes out.
"""

import json
import shutil
import socket
import sys
import tempfile
import threading
from pathlib import Path

from .errors import MentorError, ToolError
from .notes import Notes
from .settings import PROJECT_FOLDER
from .tools import NOTE_TOOLS, TOOLS, DeskDiveStopped, DeskDiveTools

DESK_TOOLS = ["desktop_observe", "desktop_act", "overlay_annotate", "session_status",
              "session_stop"]
CONFIRMED = "The user confirmed, and the action is done. Observe the screen and go on."
NOT_CONFIRMED = ("The user did not confirm, so this action was not done. Stop here. Say in one "
                 "short sentence which step needs the OK. Do not try it again by yourself.")
CRASHED = "DeskDive had to start again. Observe the screen before you go on."


def text_result(words, failed=False):
    return {"content": [{"type": "text", "text": words}], "isError": failed}


class ClaudeTools:
    def __init__(self, hands):
        self.hands = hands
        self.notes = Notes()
        self.desk = None
        self.one_at_a_time = threading.Lock()
        self.folder = tempfile.mkdtemp(prefix="desk-mentor-")  # only you may open it
        self.address = str(Path(self.folder) / "tools")
        self.door = socket.socket(socket.AF_UNIX)
        self.door.bind(self.address)
        self.door.listen()
        threading.Thread(target=self._wait_for_claude, daemon=True).start()

    def names(self):
        return [f"mcp__mentor__{name}" for name in (*DESK_TOOLS, *NOTE_TOOLS)]

    def server(self):
        """How Claude Code can start the relay."""
        return {"command": sys.executable, "args": ["-m", "desk_mentor.relay", self.address],
                "env": {"PYTHONPATH": str(PROJECT_FOLDER)}}

    def close(self):
        self.door.close()
        if self.desk:
            self.desk.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    # ---- the connection

    def _wait_for_claude(self):
        while True:
            try:
                line, _ = self.door.accept()
            except OSError:
                return  # we closed the door
            threading.Thread(target=self._serve, args=(line,), daemon=True).start()

    def _serve(self, line):
        with line, line.makefile("rw", encoding="utf-8") as claude:
            for question in claude:
                request = json.loads(question)
                if "id" not in request:
                    continue
                result = self.answer(request.get("method"), request.get("params") or {})
                claude.write(json.dumps({"jsonrpc": "2.0", "id": request["id"],
                                         "result": result}) + "\n")
                claude.flush()

    def answer(self, method, details):
        if method == "initialize":
            return {"protocolVersion": details.get("protocolVersion", "2025-06-18"),
                    "capabilities": {"tools": {}}, "serverInfo": {"name": "mentor", "version": "1"}}
        if method == "tools/list":
            return {"tools": self.list_tools()}
        if method == "tools/call":
            with self.one_at_a_time:
                return self.use(details.get("name"), details.get("arguments") or {})
        return {}

    # ---- the tools

    def list_tools(self):
        notes = [{"name": tool["name"], "description": tool["description"],
                  "inputSchema": tool["parameters"]} for tool in TOOLS
                 if tool["name"] in NOTE_TOOLS]
        desk = [tool for tool in self._desk().list_tools() if tool["name"] in DESK_TOOLS]
        return desk + notes

    def use(self, name, details):
        try:
            if name in NOTE_TOOLS:
                write = self.notes.write if name == "write_note" else self.notes.change
                return text_result(write(details["title"], details["lines"], details["style"]))
            if name == "desktop_act":
                return self._act(details)
            if name in DESK_TOOLS:
                return self._desk().use(name, details)
            return text_result("There is no such tool.", failed=True)
        except KeyError as missing:
            return text_result(f"Missing: {missing}", failed=True)
        except DeskDiveStopped:
            self.desk.close()
            self.desk = None
            self.hands.start()
            return text_result(CRASHED, failed=True)
        except (ToolError, MentorError) as error:
            return text_result(str(error), failed=True)

    def _act(self, details):
        with self.hands.stand_still():
            result = self._desk().use("desktop_act", details)
            if not self.hands.needs_your_ok(result):
                return result
            return text_result(CONFIRMED if self.hands.wait_for_your_ok() else NOT_CONFIRMED)

    def _desk(self):
        if self.desk is None:
            self.desk = DeskDiveTools(self.hands.program)
        return self.desk
