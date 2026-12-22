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

    def think(self, words, picture):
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

        # Remember only the words. Old pictures cost tokens, and another model
        # may answer the next turn, so we leave out this model's private notes.
        self.turns.append([user_step(text_part(words)), model_step(reply)])
        self.turns = self.turns[-TURNS_TO_REMEMBER:]
        return reply

    def close(self):
        pass
