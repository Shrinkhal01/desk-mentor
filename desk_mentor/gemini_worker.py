"""BRAIN with HANDS, choice 1: Gemini does the work on your Mac.

The loop: look -> Gemini picks an action -> do it -> look again -> ... -> finished.
"""

from . import status
from .errors import MentorError
from .gemini import data_part, model_step, read_text, text_part, user_step
from .tools import TOOLS, DeskDiveTools, ToolError, describe

MOST_ROUNDS = 40
TURNS_TO_REMEMBER = 10
PICTURES_TO_KEEP = 2
STOPPED = "The user paused or stopped you. Do nothing more. Say what you finished, and wait."

NO_ANSWER = ("This action needs the user's OK on DeskDive's card, and the user did not answer. "
             "It was not done. Ask the user to click Confirm or Cancel on the card.")
FAILED = ("It failed: {}. It may be half done. Look at this new picture first. For example, "
          "some letters may already be typed, so do not type them twice.")


class GeminiWorker:
    name = "Gemini"

    def __init__(self, gemini, model, guide, hands):
        self.gemini = gemini
        self.model = model
        self.guide = guide
        self.hands = hands
        self.tools = None
        self.turns = []
        self.actions_done = 0

    def get_ready(self):
        pass

    def interrupt(self):
        pass

    def think(self, words, _picture, _on_piece=None):
        """Do what the user asked, and return a short report."""
        if self.tools is None:
            self.tools = DeskDiveTools(self.hands.program)

        if not self.hands.wait_for_your_ok():
            return "DeskDive still waits for your OK. Click Confirm or Cancel on its card first."
        try:
            picture = self.tools.look()
        except ToolError as error:
            raise MentorError(f"DeskDive cannot see the screen. ({error})")

        steps = [step for turn in self.turns for step in turn]
        steps.append(user_step(text_part(words), data_part("image", "image/jpeg", picture)))
        stopped = False

        for _ in range(MOST_ROUNDS):
            forget_old_pictures(steps)
            may_act = "none" if stopped else "auto"
            answer = self.gemini.ask(
                self.model, steps, system=self.guide, tools=TOOLS,
                generation={"thinking_level": "low", "tool_choice": may_act})
            steps.extend(answer)

            calls = [step for step in answer if step.get("type") == "function_call"]
            if not calls or stopped:
                return self._finish(words, read_text(answer) or "I have stopped.")

            for call in calls:
                if stopped:
                    steps.append(result_step(call, STOPPED))
                    continue
                result, stopped = self._do(call)
                steps.append(result)

        return self._finish(words, "This is taking many steps, so I stopped to check with you. "
                                   "Tell me to go on if it looks right.")

    def close(self):
        if self.tools:
            self.tools.close()
            self.tools = None

    def _do(self, call):
        """Do one action. Return the result for Gemini, and True if the user stopped us."""
        name = call.get("name", "")
        details = call.get("arguments") or {}
        status.note(f"... {describe(name, details)}")
        try:
            self.tools.do(name, details)
            if not self.hands.wait_for_your_ok():
                return result_step(call, NO_ANSWER), True
            picture = self.tools.look()
        except ToolError as error:
            if self.hands.is_stopped():
                return result_step(call, STOPPED), True
            print(f"      that did not work: {error}")
            return result_step(call, FAILED.format(error), self._look_again()), False
        self.actions_done += 1
        return result_step(call, "Done. This is the screen now.", picture), False

    def _look_again(self):
        """A failed action may be half done, so Gemini must see the screen before it tries again."""
        try:
            return self.tools.look()
        except ToolError:
            return None

    def _finish(self, words, reply):
        # Remember what was said, but not every click and picture.
        self.turns.append([user_step(text_part(words)), model_step(reply)])
        self.turns = self.turns[-TURNS_TO_REMEMBER:]
        return reply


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
