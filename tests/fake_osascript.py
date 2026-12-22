#!/usr/bin/env python3
"""Pretends to be osascript with the Notes app. The note is kept in the file FAKE_NOTE."""
import html
import os
import re
import sys
from pathlib import Path

file = Path(os.environ["FAKE_NOTE"])
script = sys.stdin.read()
details = sys.argv[2:]
if os.environ.get("FAKE_NOTE_DENIED"):
    sys.exit("execution error: Not authorized to send Apple events to Notes. (-1743)")
if "make new note" in script:
    file.write_text(details[0])
    print("note-1")
elif "set body of note" in script:
    file.write_text(details[1])
elif "plaintext of note" in script:
    words = re.sub(r"</(h1|li|div)>", "\n", file.read_text())
    print(html.unescape(re.sub(r"<[^>]+>", "", words)).strip())
