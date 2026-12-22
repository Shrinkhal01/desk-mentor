"""BRAIN with HANDS, choice 1: Gemini does the work on your Mac.

The loop: look -> Gemini picks an action -> do it -> look again -> ... -> finished.
"""

import threading
import time

from . import status
from .errors import MentorError, ToolError
from .gemini import data_part, model_step, read_text, text_part, user_step
from .notes import Notes
from .tools import NOTE_TOOLS, TOOLS, DeskDiveStopped, DeskDiveTools, describe

MOST_ROUNDS = 40
EARLY_IS_FRESH_SECONDS = 2
MOST_RESTARTS = 2  # of DeskDive, for one request
TURNS_TO_REMEMBER = 10
PICTURES_TO_KEEP = 1  # one is enough, and a smaller question gets a faster answer

ASK_FOR_OK = "I need your OK for this step. Please click Confirm on the card. "
NO_OK = ("I didn't get your OK, so I stopped. You have 10 seconds to click Confirm on the card. "
         "Say continue, and I'll ask again.")
LET_GO = ("I can't start while the mouse is moving. Please let go of the mouse, "
          "then say continue.")
TOO_LONG = ("This is taking many steps, so I stopped to check with you. "
            "Tell me to go on if it looks right.")
FAILED = ("It failed: {}. It may be half done. Look at this new picture first. For example, "
          "some letters may already be typed, so do not type them twice.")

CRASHED = ("The program that clicks and types had to start again. This action was probably not "
           "done. Look at this new picture before you go on.")


class Stopped(Exception):
    """You stopped the work. The message says why, and it is shown to you."""


class GeminiWorker:
    name = "Gemini"

    def __init__(self, gemini, model, guide, hands):
        self.gemini = gemini
        self.model = model
        self.guide = guide
        self.hands = hands
        self.tools = None
        self.notes = Notes()
        self.turns = []
        self.actions_done = 0
        self.done_now = []       # what it did for this request
        self.say = None          # says a sentence at once, before the work is finished
        self.said_something = False
        self.must_end = False
        self.restarts = 0
        self.looking = threading.Lock()
        self.note_report = ""  # set when the note was the last step
        self.early = None  # (when, picture), taken while you finished your sentence

    def get_ready(self):
        """Connect to DeskDive before your first request, so the first action is faster."""
        if self.tools is None:
            self.tools = DeskDiveTools(self.hands.program)

    def interrupt(self):
        self.must_end = True

    def think(self, words, _picture, on_piece=None):
        """Do what the user asked, and return a short report."""
        self.say = on_piece
        self.said_something = False
        self.done_now = []
        self.must_end = False
        self.restarts = 0
        self.note_report = ""
        try:
            reply = self._work(words)
        except Stopped as reason:
            reply = str(reason)
        self._remember(words, reply)
        if self.said_something:
            on_piece("\n" + reply)  # the early sentence came first, so add the rest
        return reply

    def _work(self, words):
        picture = self._first_look()

        steps = [step for turn in self.turns for step in turn]
        if self.notes.description:
            words += f"\n(The last note that you wrote. {self.notes.description})"
        steps.append(user_step(text_part(words), data_part("image", "image/jpeg", picture)))

        for _ in range(MOST_ROUNDS):
            forget_old_pictures(steps)
            answer = self.gemini.ask(self.model, steps, system=self.guide, tools=TOOLS,
                                     generation={"thinking_level": "low", "tool_choice": "auto"})
            if self.must_end:
                raise Stopped("I stopped.")
            steps.extend(answer)

            calls = [step for step in answer if step.get("type") == "function_call"]
            if not calls:
                return read_text(answer) or self._no_report()
            for call in calls:
                is_last = call is calls[-1]
                steps.append(self._do(call, is_last))
            if self.note_report and len(calls) == 1:
                return self.note_report  # Notes itself said that it is there. No need to ask again
        return TOO_LONG

    def _no_report(self):
        """Gemini said nothing. Never call that a success."""
        if self.done_now:
            return "I did the steps, but I can't tell if it worked. Please have a look."
        return "I got an empty answer and did nothing. Please ask me again."

    def look_early(self):
        """You are probably finished with talking. So take the first picture now."""
        with self.looking:
            try:
                if self.tools and self.hands.state() == "ready":
                    self.early = (time.monotonic(), self.tools.look())
            except (ToolError, MentorError):
                self.early = None  # the normal way takes care of it

    def _early_picture(self):
        with self.looking:  # wait if it is just being taken
            early, self.early = self.early, None
        if early and time.monotonic() - early[0] < EARLY_IS_FRESH_SECONDS:
            return early[1]
        return None

    def _first_look(self):
        picture = self._early_picture()
        if picture:
            return picture
        state = self.hands.state()
        if state == "reviewing" and not self.hands.wait_for_your_ok():
            raise Stopped(NO_OK)
        try:
            if state == "off":
                picture = self._start_deskdive_again()
            else:
                self.get_ready()
                picture = self.hands.first_look(self.tools.look)
        except DeskDiveStopped:
            picture = self._start_deskdive_again()
        except ToolError as error:
            raise MentorError(f"DeskDive cannot see the screen. ({error})")
        if picture is None:
            raise Stopped(LET_GO)
        return picture

    def _start_deskdive_again(self):
        """It crashed, or somebody closed it. Return a new picture."""
        self.restarts += 1
        if self.restarts > MOST_RESTARTS:
            raise MentorError("DeskDive keeps stopping. Run: deskdive doctor")
        status.note("DeskDive had stopped. I'm starting it again...")
        self.close()
        self.hands.start()
        self.get_ready()
        return self.hands.first_look(self.tools.look)

    def _do(self, call, is_last):
        """Do one action, and return the result for Gemini."""
        name = call.get("name", "")
        details = call.get("arguments") or {}
        what = describe(name, details)
        status.step(what)
        try:
            if name in NOTE_TOOLS:
                message, picture = self._write_note(name, details), None
            else:
                if self.tools.do(name, details, wait=not is_last):
                    self._wait_for_ok()
                # One new picture for each round is enough.
                message = "Done. This is the screen now." if is_last else "Done."
                picture = self.tools.look_when_calm(name) if is_last else None
        except DeskDiveStopped:
            return result_step(call, CRASHED, self._start_deskdive_again())
        except ToolError as error:
            state = self.hands.state()
            if state == "off":
                return result_step(call, CRASHED, self._start_deskdive_again())
            if state in ("paused", "terminated"):
                raise Stopped(self.hands.why_paused())
            print(f"      that did not work: {error}")
            return result_step(call, FAILED.format(error), self._look_again())
        self.actions_done += 1
        self.done_now.append(in_detail(name, details))
        return result_step(call, message, picture)

    def _write_note(self, name, details):
        try:
            title, lines, style = details["title"], details["lines"], details["style"]
        except KeyError as missing:
            raise ToolError(f"Missing: {missing}")
        write = self.notes.write if name == "write_note" else self.notes.change
        message = write(title, lines, style)
        if details.get("nothing_left") is True:
            self.note_report = f"Done. Your note {title} is in Notes."
        return message

    def _wait_for_ok(self):
        if self.say:
            self.say(ASK_FOR_OK)
            self.said_something = True
        if not self.hands.wait_for_your_ok():
            raise Stopped(NO_OK)

    def _look_again(self):
        """A failed action may be half done, so Gemini must see the screen before it tries again."""
        try:
            return self.tools.look()
        except ToolError:
            return None

    def _remember(self, words, reply):
        """Remember what was said and done, but not every picture."""
        if self.done_now:
            reply += f"\n(Done so far: {'; '.join(self.done_now)})"
        self.turns.append([user_step(text_part(words)), model_step(reply)])
        self.turns = self.turns[-TURNS_TO_REMEMBER:]

    def close(self):
        if self.tools:
            self.tools.close()
            self.tools = None


def in_detail(name, details):
    """For the AI's own memory, such as "type_text: milk"."""
    values = ", ".join(str(value) for value in details.values())
    return f"{name}: {' '.join(values.split())[:60]}"


def result_step(call, message, picture=None):
    result = [text_part(message)]
    if picture:
        result.append(data_part("image", "image/jpeg", picture))
    return {"type": "function_result", "name": call.get("name"),
            "call_id": call.get("id"), "result": result}


def forget_old_pictures(steps):
    """Keep only the newest pictures, because every picture is paid for again each round."""
    kept = 0
    for step in reversed(steps):
        key = {"user_input": "content", "function_result": "result"}.get(step.get("type"))
        if not key:
            continue
        if any(part.get("type") == "image" for part in step[key]):
            kept += 1
            if kept > PICTURES_TO_KEEP:
                step[key] = [part for part in step[key] if part.get("type") != "image"]
