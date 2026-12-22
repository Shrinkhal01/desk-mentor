"""One conversation: hear, look, think, speak, and again until you say goodbye."""

import re

from .errors import MentorError
from .voice import split_reply

GOODBYE = {"goodbye", "good bye", "bye", "bye bye", "stop session", "end session"}
CLOSE_EYES = {"close your eyes"}
OPEN_EYES = {"open your eyes"}

PROBLEMS_BEFORE_STOPPING = 3


def simplify(words):
    """'Goodbye!' becomes 'goodbye', so commands are easy to compare."""
    return re.sub(r"[^a-z ]", "", words.lower()).strip()


class Session:
    def __init__(self, get_words, eyes, brain, voice):
        self.get_words = get_words  # a function: listens to the mic, or reads the keyboard
        self.eyes = eyes
        self.brain = brain
        self.voice = voice          # None when you chose text only

    def run(self):
        self.reply("Hi! What do you want to do today?")
        problems = 0

        while True:
            try:
                words = self.get_words()
                if not words.strip():
                    continue
                keep_going = self.one_turn(words)
                problems = 0
            except MentorError as error:
                problems += 1
                print(f"\n  PROBLEM: {error}")
                if problems >= PROBLEMS_BEFORE_STOPPING:
                    print("  This keeps failing, so I am stopping. Run ./start --check")
                    return
                continue
            if not keep_going:
                return

    def one_turn(self, words):
        """Return False when the user says goodbye."""
        print(f"\nYou: {words}")
        command = simplify(words)

        if command in GOODBYE:
            self.reply("Goodbye! Well done today.")
            return False
        if command in CLOSE_EYES:
            self.eyes.open = False
            self.reply("My eyes are closed. Say: open your eyes, when I may look again.")
            return True
        if command in OPEN_EYES:
            self.eyes.open = True
            self.reply("My eyes are open.")
            return True

        picture = self.eyes.look()
        if picture is None:
            words += "\n(There is no picture. The user closed your eyes.)"
        print("  thinking...")
        self.reply(self.brain.think(words, picture))
        return True

    def reply(self, text):
        speech, to_type = split_reply(text)
        print(f"\nMentor: {speech}")
        for line in to_type:
            print(f"\n    {line}")
        if self.voice:
            self.voice.say(speech)
