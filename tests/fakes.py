"""Pretend services, so the tests need no Mac, no internet and no keys."""

from copy import deepcopy


def spoken(text):
    return [{"type": "model_output", "content": [{"type": "text", "text": text}]}]


class FakeGemini:
    """Gives the prepared answers one by one, and remembers every question."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.questions = []
        self.tokens_used = 0

    def ask(self, model, steps, **options):
        self.questions.append({"model": model, "steps": deepcopy(steps), **options})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
