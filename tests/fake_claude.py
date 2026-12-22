#!/usr/bin/env python3
"""Pretends to be the claude command. The FAKE_CLAUDE variable picks what goes wrong."""
import json
import os
import sys

mode = os.environ.get("FAKE_CLAUDE", "good")
print("a line that is not JSON", flush=True)
turn = 0
for line in sys.stdin:
    turn += 1
    content = json.loads(line)["message"]["content"]
    if mode == "crash_on_2" and turn == 2:
        sys.exit(1)
    if mode == "hang":
        import time
        time.sleep(30)
    print(json.dumps({"type": "system", "subtype": "init"}), flush=True)
    result = {"type": "result", "subtype": "success", "is_error": False,
              "result": json.dumps({"turn": turn, "text": content[0]["text"],
                                    "parts": [part["type"] for part in content],
                                    "api_key": "ANTHROPIC_API_KEY" in os.environ})}
    if mode == "not_signed_in":
        result["is_error"] = True
        result["result"] = "Please run /login"
    for event in ({"type": "content_block_start", "content_block": {"type": "text"}},
                  {"type": "content_block_delta",
                   "delta": {"type": "thinking_delta", "thinking": "secret"}},
                  {"type": "content_block_delta",
                   "delta": {"type": "text_delta", "text": result["result"]}}):
        print(json.dumps({"type": "stream_event", "event": event}), flush=True)
    print(json.dumps(result), flush=True)
