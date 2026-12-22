"""QUICK: does simple things at once, without asking the AI.

"Open Notes", "new tab" and "scroll down" need no thinking. An AI needs some seconds for them, and
each question counts for the daily limit. Here they take a part of a second and cost nothing.

"Open Notes and write a list" is done in two parts. Notes opens while you are still talking, and
the AI does the rest.
"""

import os
import re
import subprocess
import threading
from pathlib import Path
from urllib.parse import quote_plus

from . import status
from .errors import ToolError

APP_FOLDERS = ["/Applications", "/Applications/Utilities", "/System/Applications",
               "/System/Applications/Utilities", "~/Applications"]
FINDER = "/System/Library/CoreServices/Finder.app"

OTHER_NAMES = {  # what people say -> the real name of the app
    "chrome": "google chrome", "vs code": "visual studio code", "vscode": "visual studio code",
    "code": "visual studio code", "settings": "system settings", "word": "microsoft word",
    "excel": "microsoft excel", "powerpoint": "microsoft powerpoint", "facetime": "face time",
    "note": "notes",
}
SITES = {
    "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com",
    "google": "https://www.google.com", "github": "https://github.com",
    "leetcode": "https://leetcode.com", "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai", "wikipedia": "https://www.wikipedia.org",
    "stack overflow": "https://stackoverflow.com", "linkedin": "https://www.linkedin.com",
    "geeksforgeeks": "https://www.geeksforgeeks.org", "geeks for geeks": "https://www.geeksforgeeks.org",
    "google drive": "https://drive.google.com", "google docs": "https://docs.google.com",
    "whatsapp": "https://web.whatsapp.com", "google classroom": "https://classroom.google.com",
}
SEARCH = {"google": "https://www.google.com/search?q=",
          "youtube": "https://www.youtube.com/results?search_query="}


def keys(*names):
    return "press_keys", {"keys": list(names)}


def scroll(amount):
    return "scroll", {"x": 500, "y": 500, "amount": amount}


COMMANDS = {
    "scroll down": scroll(8), "scroll up": scroll(-8),
    "scroll down a bit": scroll(3), "scroll up a bit": scroll(-3),
    "scroll down a little": scroll(3), "scroll up a little": scroll(-3),
    "scroll down more": scroll(12), "scroll up more": scroll(-12),
    "scroll to the top": keys("cmd", "up"), "scroll to the bottom": keys("cmd", "down"),
    "new tab": keys("cmd", "t"), "open a new tab": keys("cmd", "t"),
    "next tab": keys("ctrl", "tab"), "previous tab": keys("ctrl", "shift", "tab"),
    "go back": keys("cmd", "["), "go forward": keys("cmd", "]"),
    "zoom in": keys("cmd", "="), "zoom out": keys("cmd", "-"),
    "full screen": keys("ctrl", "cmd", "f"),
}

POLITE = (r"(?:(?:hey|hi|okay|ok|so|um|uh|now|and|then|please|mentor|just|can you|could you|"
          r"will you|would you|i want you to|go ahead and)\s+)*")
OPEN = re.compile(rf"^{POLITE}(?:open|launch|start|switch to|go to|bring up)\s+"
                  r"(?:up\s+)?(?:the\s+|my\s+)?(.+)$")
FIND = [
    re.compile(rf"^{POLITE}search\s+(?P<site>google|youtube)\s+for\s+(?P<what>.+)$"),
    re.compile(rf"^{POLITE}search\s+(?:for\s+)?(?P<what>.+?)\s+on\s+(?P<site>google|youtube)$"),
    re.compile(rf"^{POLITE}(?:google|search(?:\s+the\s+web)?\s+for)\s+(?P<what>.+)$"),
]
TYPE = re.compile(rf"^{POLITE}type\s+(?P<text>.+)$", re.IGNORECASE | re.DOTALL)
NEEDS_THE_AI = re.compile(r"\b(in|into|on|and then|then|below|above|under|after|before)\b", re.I)
NOTHING_MORE = {"", "app", "application", "website", "please", "now", "for me", "app please",
                "for me please", "again"}
LONGEST_NAME = 4  # words


def plain(words):
    """'Open  VS-Code, please!' -> 'open vs code please'"""
    return " ".join(re.sub(r"[^\w\s]", " ", words.lower()).split())


def find_apps(folders=APP_FOLDERS):
    """Every app on this Mac: its plain name -> where it is."""
    apps = {"finder": FINDER} if Path(FINDER).exists() else {}
    for folder in folders:
        for app in sorted(Path(os.path.expanduser(folder)).glob("*.app")):
            apps.setdefault(plain(app.stem), str(app))
    for said, real in OTHER_NAMES.items():
        if real in apps:
            apps.setdefault(said, apps[real])
    return apps


def find_name(words, apps):
    """Find the app or website at the start of the words. Return (name, address, the rest)."""
    words = words.split()
    # "Photobooth" and "Photo Booth" are the same, so compare them without spaces.
    names = {name.replace(" ", ""): name for name in [*SITES, *apps]}
    for length in range(min(LONGEST_NAME, len(words)), 0, -1):
        name = names.get("".join(words[:length]))
        if name:
            return name, apps.get(name) or SITES[name], " ".join(words[length:])
    return None


def has_rival(name, apps):
    """True for "photos", because it may still become "Photo Booth" while you are talking."""
    start = name.removesuffix("s")
    return any(other.startswith(start) and apps[other] != apps.get(name) for other in apps)


def open_on_mac(address):
    """The Mac's own "open" command. It is much faster than using the mouse."""
    try:
        result = subprocess.run(["open", address], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ToolError(str(error))
    if result.returncode != 0:
        raise ToolError(result.stderr.strip() or "It did not open.")


class Quick:
    def __init__(self, hands, eyes, apps=None):
        self.hands = hands
        self.eyes = eyes
        self.apps = find_apps() if apps is None else apps
        self.lock = threading.Lock()  # the ears call hear(), and the session calls do()
        self.opened = None            # what we opened while you were still talking
        self.done = []                # the AI is told about it with your next request

    # ---- while you are talking

    def hear(self, words, you_paused):
        """The first words of a sentence. Return True if this is already the whole request."""
        text = plain(words)
        if you_paused and text in COMMANDS:
            return True  # do() does it now, without waiting for more silence
        found = self._find_open(text)
        if not found:
            return False
        name, address, rest = found
        if not you_paused and (not rest or has_rival(name, self.apps)):
            return False  # the name may not be complete
        with self.lock:
            if self.opened == address:
                return you_paused and rest in NOTHING_MORE
            if not self._may_act():
                return False
            try:
                open_on_mac(address)
            except ToolError:
                return False  # the AI will try it
            self.opened = address
            status.tell("doing", f"Opening {show_name(name)}")
        return you_paused and rest in NOTHING_MORE

    def is_worth_hearing(self, words):
        """False as soon as it is clear that this sentence does not begin with "open"."""
        text = plain(words)
        return len(text.split()) < 4 or bool(OPEN.match(text))

    def _may_act(self):
        """Never while you have stopped us with Escape, or closed the eyes."""
        return self.eyes.open and self.hands.state() != "terminated"

    # ---- when you are finished

    def do(self, words):
        """Return what was done, if this was the whole request. Otherwise return ""."""
        with self.lock:
            opened, self.opened = self.opened, None
        try:
            return self._do(words, opened)
        except ToolError as error:
            print(f"      the quick way did not work: {error}")
            return ""  # the AI tries it

    def _do(self, words, opened):
        text = plain(words)
        if text in COMMANDS:
            self._use_hands(*COMMANDS[text])
            return self._remember(text.capitalize())

        found = self._find_open(text)
        if found:
            name, address, rest = found
            if address != opened:
                open_on_mac(address)
            report = self._remember(f"Opened {show_name(name)}")
            return report if rest in NOTHING_MORE else ""

        for pattern in FIND:
            match = pattern.match(text)
            if match:
                site = match.groupdict().get("site") or "google"
                open_on_mac(SEARCH[site] + quote_plus(match["what"]))
                return self._remember(f"Searched {show_name(site)} for {match['what']}")

        match = TYPE.match(words.strip())
        if match and not NEEDS_THE_AI.search(match["text"]):
            self._use_hands("type_text", {"text": match["text"]})
            return self._remember(f"Typed: {match['text']}")
        return ""

    def _find_open(self, text):
        match = OPEN.match(text)
        return find_name(match[1], self.apps) if match else None

    def _use_hands(self, name, details):
        with self.hands.stand_still():
            if self.hands.quick_tools().do(name, details) and not self.hands.wait_for_your_ok():
                raise ToolError("You did not confirm it.")

    def _remember(self, what):
        self.done.append(what)
        return what

    def tell_the_ai(self):
        """A line for your next request, so the AI knows what is already done."""
        done, self.done = self.done, []
        return f"\n(Already done, so do not do it again: {'; '.join(done)}.)" if done else ""


def show_name(name):
    known = {"youtube": "YouTube", "github": "GitHub", "chatgpt": "ChatGPT", "vscode": "VS Code",
             "vs code": "VS Code", "leetcode": "LeetCode", "linkedin": "LinkedIn"}
    return known.get(name, name.title())
