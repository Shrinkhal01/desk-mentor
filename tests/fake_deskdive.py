#!/usr/bin/env python3
"""Pretends to be the deskdive command. It keeps its state in the file FAKE_DESKDIVE."""
import json
import os
import sys
from pathlib import Path

file = Path(os.environ["FAKE_DESKDIVE"])
arguments = sys.argv[1:]

if arguments[:2] == ["session", "status"]:
    if not file.exists():
        sys.exit(4)
    state, mode = file.read_text().split()
    session = {"state": state}
    cause = Path(f"{file}.cause")
    if state == "paused" and cause.exists():
        session["pause_cause"] = cause.read_text()
    print(json.dumps({"status": {"session": session, "settings": {"mode": mode}}}))
elif arguments == ["session", "resume"]:
    file.write_text("ready " + file.read_text().split()[1])
elif arguments[-2:] == ["daemon", "start"]:
    file.write_text("ready " + Path(arguments[1]).stem)
elif arguments == ["daemon", "stop"]:
    file.unlink()
elif arguments == ["mcp"]:
    for line in sys.stdin:
        request = json.loads(line)
        answer = {"jsonrpc": "2.0", "id": request["id"]}
        details = request["params"].get("arguments", {})
        name = request["params"].get("name")
        hand = Path(f"{file}.hand")  # how many pictures fail, because a hand moves the mouse
        if name == "desktop_observe" and hand.exists() and int(hand.read_text()) > 0:
            hand.write_text(str(int(hand.read_text()) - 1))
            file.write_text("paused standard")
        state = file.read_text().split()[0]
        if request["method"] == "initialize":
            answer["result"] = {}
        elif request["method"] == "tools/list":
            names = ["desktop_observe", "desktop_act", "session_status", "session_resume"]
            answer["result"] = {"tools": [{"name": name} for name in names]}
        elif state != "ready" and not (state == "reviewing" and name == "desktop_observe"):
            answer["error"] = {"code": 1, "message": f"session is currently {state}"}
        elif name == "desktop_observe":
            picture = {"type": "image", "mimeType": "image/jpeg", "data": "PICTURE"}
            answer["result"] = {"isError": False, "content": [picture]}
        else:
            with open(f"{file}.log", "a") as log:
                log.write(json.dumps(details) + "\n")
            failed = "Missing App" in line
            if "touch the mouse" in line:
                file.write_text("paused standard")
                failed = True
            if "needs ok" in line:
                file.write_text("reviewing standard")
            words = {"type": "text", "text": "no such app" if failed else json.dumps(
                {"status": "reviewing" if "needs ok" in line else "executed"})}
            answer["result"] = {"isError": failed, "content": [words]}
        print(json.dumps(answer), flush=True)
