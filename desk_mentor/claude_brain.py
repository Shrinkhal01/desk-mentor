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

from . import status
from .errors import MentorError
from .hands import describe_tool

TIMEOUT_SECONDS = 120
FIRST_SIGN_SECONDS = 40      # Claude normally starts to answer in 2 to 6 seconds
HANDS_TIMEOUT_SECONDS = 600  # real work takes longer than one answer
TURNS_TO_RETELL = 10
MOST_PICTURES = 15  # then start a fresh Claude, because old pictures use up your plan
HANDS_NOTES = """
YOUR TOOLS
- Call desktop_observe before you act, and again after each action. Use the newest picture for positions.
- Some actions need my OK. Then the result comes only after I have decided, and it tells you what to do next.
- If a result says that the session is paused, I used the mouse or the keyboard. Stop at once, and say in one short sentence how far you are. I have a Continue button, so do not explain how to go on.
- If an action fails, observe first. It may be half done, so never type the same text twice.
- Open apps and websites with desktop_act and semantic_action: launch_app or open_url.
"""


class ClaudeStopped(MentorError):
    """The claude program ended or was silent. A new one may work."""


class ClaudeBrain:
    name = "Claude"

    def __init__(self, model, guide, billing="plan", hands=None, effort="low"):
        if not shutil.which("claude"):
            raise MentorError("Claude Code is not installed, or not on your PATH.")
        self.model = model
        self.guide = guide + HANDS_NOTES if hands else guide
        self.billing = billing
        self.effort = effort
        self.hands = hands
        self.process = None
        self.conversation = []  # used when Claude must start again
        self.pictures_sent = 0
        self.interrupted = False  # you pressed Stop
        self.got_answer = False   # it has already said something

    def get_ready(self):
        """Start Claude before your first question, so the first answer is faster."""
        if self.process is None:
            self._start()

    def think(self, words, picture, on_piece=None):
        """on_piece gets the answer in small pieces, while Claude is still writing it."""
        reply = self._send(words, picture, on_piece)
        self._remember(words, reply)
        return reply

    def check(self, question, picture):
        """Look at the screen for the teacher. Only a real hint is remembered."""
        reply = self._send(question, picture)
        if not reply.upper().startswith("OK"):
            self._remember("(You looked at my screen.)", reply)
        return reply

    def _send(self, words, picture, on_piece=None):
        if self.pictures_sent >= MOST_PICTURES:
            self.close()

        self.interrupted = self.got_answer = False
        if self.hands:
            self.hands.new_request(on_piece)
        try:
            return self._send_once(words, picture, on_piece)
        except ClaudeStopped:
            if self.interrupted:
                return "I stopped."
            if self.got_answer or self.hands:
                raise  # with hands, some work may be done already, so you must decide
            return self._send_once(words, picture, on_piece)

    def _send_once(self, words, picture, on_piece):
        question = words
        if self.process is None or self.process.poll() is not None:
            self._start()
            question = self._retell_conversation() + words

        content = [{"type": "text", "text": question}]
        if picture:
            source = {"type": "base64", "media_type": "image/jpeg", "data": picture}
            content.append({"type": "image", "source": source})
            self.pictures_sent += 1
        return self._ask(content, on_piece)

    def _remember(self, words, reply):
        self.conversation.append((words, reply))
        # The first turn says what you are working on, so it always stays.
        self.conversation = self.conversation[:1] + self.conversation[1:][-TURNS_TO_RETELL:]

    def interrupt(self):
        """Stop an answer that nobody will read. Another thread may call this."""
        self.interrupted = True
        process = self.process
        if process:
            process.kill()

    def close(self):
        self.pictures_sent = 0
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
            "--include-partial-messages",  # send the answer in small pieces
            "--model", self.model,
            "--effort", self.effort,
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

    def _kill_if_silent(self, process):
        if not self.got_answer:
            process.kill()

    def _retell_conversation(self):
        if not self.conversation:
            return ""
        lines = ["We were already talking. This is what we said:"]
        for words, reply in self.conversation:
            lines.append(f"Me: {words}")
            lines.append(f"You: {reply}")
        lines.append("Now I say:")
        return "\n".join(lines) + "\n"

    def _ask(self, content, on_piece=None):
        message = {"type": "user", "message": {"role": "user", "content": content}}
        seconds = HANDS_TIMEOUT_SECONDS if self.hands else TIMEOUT_SECONDS
        process = self.process
        alarms = [threading.Timer(seconds, process.kill)]
        if not self.hands:
            alarms.append(threading.Timer(FIRST_SIGN_SECONDS, self._kill_if_silent, [process]))
        for alarm in alarms:
            alarm.start()
        try:
            self.process.stdin.write(json.dumps(message) + "\n")
            self.process.stdin.flush()
            for line in self.process.stdout:
                for doing in read_progress(line):
                    status.step(doing)
                piece = read_piece(line)
                if piece:
                    self.got_answer = True
                    if on_piece:
                        on_piece(piece)
                result = read_result(line)
                if result is not None:
                    return result
        except BrokenPipeError:
            pass
        except MentorError:
            self.close()
            raise
        finally:
            for alarm in alarms:
                alarm.cancel()

        self.close()
        raise ClaudeStopped("Claude stopped before answering. Please ask again.")


def read_event(line):
    """Turn one line into a dictionary. A line that is not JSON gives an empty one."""
    try:
        event = json.loads(line)
    except ValueError:
        return {}
    return event if isinstance(event, dict) else {}


def read_piece(line):
    """Return the next letters of the answer, if this line has some."""
    event = read_event(line)
    if event.get("type") != "stream_event":
        return ""
    inside = event.get("event") or {}
    if inside.get("type") == "content_block_start":
        is_text = (inside.get("content_block") or {}).get("type") == "text"
        return "\n" if is_text else ""  # a new text starts, so the last sentence is complete
    delta = inside.get("delta") or {}
    return delta.get("text", "") if delta.get("type") == "text_delta" else ""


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
