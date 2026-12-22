"""Gives Claude the same two Notes tools that Gemini has.

Claude Code starts this small program and talks to it with MCP: one line of JSON comes in,
and one line goes out.
"""

import json
import sys

from .errors import ToolError
from .notes import Notes
from .tools import NOTE_TOOLS, TOOLS


def list_tools():
    return [{"name": tool["name"], "description": tool["description"],
             "inputSchema": tool["parameters"]} for tool in TOOLS if tool["name"] in NOTE_TOOLS]


def use_tool(notes, name, details):
    write = {"write_note": notes.write, "change_note": notes.change}.get(name)
    failed = False
    try:
        if write is None:
            raise ToolError("There is no such tool.")
        words = write(details["title"], details["lines"], details["style"])
    except KeyError as missing:
        words, failed = f"Missing: {missing}", True
    except ToolError as error:
        words, failed = str(error), True
    return {"content": [{"type": "text", "text": words}], "isError": failed}


def answer(notes, method, details):
    if method == "initialize":
        return {"protocolVersion": details.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}}, "serverInfo": {"name": "notes", "version": "1"}}
    if method == "tools/list":
        return {"tools": list_tools()}
    if method == "tools/call":
        return use_tool(notes, details.get("name"), details.get("arguments") or {})
    return {}


def main():
    notes = Notes()
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue  # only news, it needs no answer
        result = answer(notes, request.get("method"), request.get("params") or {})
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)


if __name__ == "__main__":
    main()
