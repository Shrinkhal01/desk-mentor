"""BRAIN, choice 2: Claude does the thinking, through your own Claude Code app.

One Claude process stays open for the whole session, so it remembers everything.
We send one line of JSON for each question and read lines until the "result" line.
"""

import json
import os
import shutil
import subprocess
import tempfile
import threading

from .errors import MentorError
from .hands import describe_tool

TIMEOUT_SECONDS = 120
HANDS_TIMEOUT_SECONDS = 600  # real work takes longer than one answer
TURNS_TO_RETELL = 10
HANDS_NOTES = """
YOUR TOOLS
- Call desktop_observe before you act, and again after each action. Use the newest picture for positions.
- Open apps and websites with desktop_act and semantic_action: launch_app or open_url.
"""


class ClaudeBrain:
    name = "Claude"

    def __init__(self, model, guide, billing="plan", hands=None):
        if not shutil.which("claude"):
            raise MentorError("Claude Code is not installed, or not on your PATH.")
        self.model = model
        self.guide = guide + HANDS_NOTES if hands else guide
        self.billing = billing
        self.hands = hands
        self.process = None
        self.conversation = []  # used only if Claude stops and must start again

    def think(self, words, picture):
        question = words
        if self.process is None or self.process.poll() is not None:
            self._start()
            question = self._retell_conversation() + words

        content = [{"type": "text", "text": question}]
        if picture:
            source = {"type": "base64", "media_type": "image/jpeg", "data": picture}
            content.append({"type": "image", "source": source})

        reply = self._ask(content)
        self.conversation.append((words, reply))
        self.conversation = self.conversation[-TURNS_TO_RETELL:]
        return reply

    def close(self):
        if self.process is None:
            return
        self.process.kill()
        self.process.wait()
        self.process.stdin.close()
        self.process.stdout.close()
        self.process = None

    def _start(self):
        self.close()
        command = [
            "claude", "-p",
            "--input-format", "stream-json",
            "--output-format", "stream-json", "--verbose",
            "--model", self.model,
            "--system-prompt", self.guide,
            "--tools", "",               # Claude has no tools for files or commands
            "--strict-mcp-config",       # no connectors, except the hands below
            "--setting-sources", "",     # no personal hooks or plugins
            "--disable-slash-commands",
            "--no-session-persistence",  # do not save screenshots in Claude's history
        ]
        if self.hands:
            command += self.hands.claude_options()

        environment = dict(os.environ)
        if self.billing == "plan":
            # With this key set, Claude Code would bill the API and not your plan.
            environment.pop("ANTHROPIC_API_KEY", None)
            environment.pop("ANTHROPIC_AUTH_TOKEN", None)

        self.process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, env=environment,
            cwd=tempfile.gettempdir())

    def _retell_conversation(self):
        if not self.conversation:
            return ""
        lines = ["We were already talking. This is what we said:"]
        for words, reply in self.conversation:
            lines.append(f"Me: {words}")
            lines.append(f"You: {reply}")
        lines.append("Now I say:")
        return "\n".join(lines) + "\n"

    def _ask(self, content):
        message = {"type": "user", "message": {"role": "user", "content": content}}
        seconds = HANDS_TIMEOUT_SECONDS if self.hands else TIMEOUT_SECONDS
        alarm = threading.Timer(seconds, self.process.kill)
        alarm.start()
        try:
            self.process.stdin.write(json.dumps(message) + "\n")
            self.process.stdin.flush()
            for line in self.process.stdout:
                for doing in read_progress(line):
                    print(f"  ... {doing}")
                result = read_result(line)
                if result is not None:
                    return result
        except BrokenPipeError:
            pass
        except MentorError:
            self.close()
            raise
        finally:
            alarm.cancel()

        self.close()
        raise MentorError("Claude stopped before answering. Please ask again.")


def read_event(line):
    """Turn one line into a dictionary. A line that is not JSON gives an empty one."""
    try:
        event = json.loads(line)
    except ValueError:
        return {}
    return event if isinstance(event, dict) else {}


def read_progress(line):
    """Return what Claude is doing with its hands, if this line tells it."""
    event = read_event(line)
    if event.get("type") != "assistant":
        return []
    doing = []
    for part in event["message"]["content"]:
        if part.get("type") == "tool_use":
            text = describe_tool(part.get("name", ""), part.get("input") or {})
            if text:
                doing.append(text)
    return doing


def read_result(line):
    """Return Claude's answer if this line holds it. Return None for other lines."""
    event = read_event(line)
    if event.get("type") != "result":
        return None

    text = (event.get("result") or "").strip()
    if event.get("is_error") or event.get("subtype") != "success":
        details = text[:300] or "no details given"
        raise MentorError(
            f"Claude had a problem: {details}. If it says you are not signed in, "
            "run claude in Terminal and type /login")
    if not text:
        raise MentorError("Claude gave an empty answer. Please ask again.")
    return text
