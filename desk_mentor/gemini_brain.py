"""BRAIN, choice 1: Gemini does the thinking."""

from .errors import MentorError
from .gemini import data_part, model_step, read_text, text_part, user_step

TURNS_TO_REMEMBER = 30


class GeminiBrain:
    name = "Gemini"

    def __init__(self, gemini, model, guide):
        self.gemini = gemini
        self.model = model
        self.guide = guide
        self.turns = []  # one list of steps for each finished turn

    def get_ready(self):
        pass

    def interrupt(self):
        pass

    def think(self, words, picture, on_piece=None):
        reply = self._ask(words, picture)
        self._remember(words, reply)
        return reply

    def check(self, question, picture):
        """Look at the screen for the teacher. Only a real hint is remembered."""
        reply = self._ask(question, picture)
        if not reply.upper().startswith("OK"):
            self._remember("(You looked at my screen.)", reply)
        return reply

    def _ask(self, words, picture):
        history = []
        for turn in self.turns:
            history.extend(turn)

        content = [text_part(words)]
        if picture:
            content.append(data_part("image", "image/jpeg", picture))

        answer = self.gemini.ask(self.model, history + [user_step(*content)], system=self.guide,
                                 generation={"thinking_level": "low"})
        reply = read_text(answer)
        if not reply:
            raise MentorError("Gemini gave an empty answer. Please ask again.")
        return reply

    def _remember(self, words, reply):
        # Remember only the words. Old pictures cost tokens, and another model
        # may answer the next turn, so we leave out this model's private notes.
        self.turns.append([user_step(text_part(words)), model_step(reply)])
        # The first turn says what you are working on, so it always stays.
        self.turns = self.turns[:1] + self.turns[1:][-TURNS_TO_REMEMBER:]

    def close(self):
        pass
