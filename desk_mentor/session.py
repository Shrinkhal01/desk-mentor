"""One conversation: hear, look, think, speak, and again until you say goodbye."""

import re
import threading

from . import status
from .errors import LimitError, MentorError
from .live_reply import TYPE_MARK, LiveReply
from .voice import clean_speech, show_notification
from .watcher import Hint

# Any of these closes desk-mentor, when it is a whole sentence.
GOODBYE = {
    "q", "quit", "exit", "goodbye", "good bye", "bye", "bye bye", "stop", "stop it", "close",
    "stop session", "end session", "stop listening", "stop watching", "stop using mac",
    "stop using my mac", "close app", "close yourself", "turn off", "turn yourself off",
    "shut down", "go away", "thats all", "thats it", "that is all", "you can go", "you can stop",
    "you can close", "you can close app", "leave me alone", "stop desk mentor", "close desk mentor",
}
# Words that change nothing: "um, okay, you can close now please" is "you can close".
SMALL_WORDS = {"um", "uh", "okay", "ok", "so", "please", "now", "for", "the", "hey", "well", "just",
               "today", "thanks", "thank", "yeah"}
CLOSE_EYES = {"close your eyes"}
OPEN_EYES = {"open your eyes"}
CONTINUE = {"continue", "you can continue", "please continue"}

PROBLEMS_BEFORE_STOPPING = 3


def simplify(words):
    """'Goodbye!' becomes 'goodbye', so commands are easy to compare."""
    return re.sub(r"[^a-z ]", "", words.lower()).strip()


def is_goodbye(words):
    """True if one whole sentence says that you want to stop."""
    sentences = re.split(r"[.!?]+", words)
    for sentence in sentences:
        short = [word for word in simplify(sentence).split() if word not in SMALL_WORDS]
        if " ".join(short) in GOODBYE or short[:2] == ["stop", "using"]:
            return True
    return False


class Session:
    def __init__(self, get_words, eyes, brain, voice, hands=None, watcher=None):
        self.get_words = get_words  # a function: listens to the mic, or reads the keyboard
        self.eyes = eyes
        self.brain = brain
        self.voice = voice          # None when you chose text only
        self.hands = hands          # None when it may only guide you
        self.watcher = watcher      # None unless you want a live teacher
        self.typed_early = ""       # words you typed while it was speaking

    def run(self):
        if self.hands:
            self.reply("Hi! What should I do for you?")
        elif self.watcher:
            self.reply("Hi! What are you working on? Tell me first, then I start watching.")
        else:
            self.reply("Hi! What do you want to do today?")
        problems = 0

        while True:
            try:
                words = self.typed_early or self.get_words()
                self.typed_early = ""
                if isinstance(words, Hint):
                    self.give_hint(words)
                    continue
                if not words.strip():
                    continue
                keep_going = self.one_turn(words)
                problems = 0
            except LimitError:
                raise  # asking again does not help today
            except MentorError as error:
                problems += 1
                status.note(f"PROBLEM: {error}")
                if problems >= PROBLEMS_BEFORE_STOPPING:
                    status.note("This keeps failing, so I am stopping. Run ./start --check")
                    return
                continue
            if not keep_going:
                return

    def one_turn(self, words):
        """Return False when the user says goodbye."""
        print(f"\nYou: {words}")
        status.tell("you", words)
        command = simplify(words)

        if is_goodbye(words):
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

        if self.hands and not self.hands_are_ready(command):
            return True

        # With hands, the brain takes its own pictures while it works.
        picture = None if self.hands else self.eyes.look()
        if picture is None and not self.hands:
            words += "\n(There is no picture. The user closed your eyes.)"
        if self.hands:
            status.set_state("working")
            print("  working... Touch the mouse to pause me. Press Escape twice to stop me.")
        else:
            status.set_state("thinking")
            print("  thinking...")
        self.answer(words, picture)
        return True

    def answer(self, words, picture):
        """Say the first sentence while the AI is still writing the others."""
        live = LiveReply()

        def ask():
            try:
                live.finish(self.think(words, picture, live.add))
            except Exception as error:
                live.fail(error)

        asking = threading.Thread(target=ask, daemon=True)
        asking.start()
        self.show_and_say(live)
        asking.join()

    def think(self, words, picture, on_piece=None):
        if not self.watcher:
            return self.brain.think(words, picture, on_piece)
        with self.watcher.brain_lock:  # wait if the teacher is looking right now
            answer = self.brain.think(words, picture, on_piece)
        self.watcher.after_talking()
        self.watcher.start()  # it begins after your first words, and only once
        return answer

    def give_hint(self, hint):
        """The teacher saw something. Your code window is in front, so show it there too."""
        if not self.voice and not status.in_app():
            show_notification(hint)
        self.reply(hint)
        self.watcher.after_talking()

    def hands_are_ready(self, command):
        if not self.eyes.open:
            self.reply("I cannot work with my eyes closed. Say: open your eyes.")
            return False
        if command in CONTINUE:
            self.hands.resume()
            return True
        if not self.hands.ready():
            self.reply("You stopped me. Say: continue, when I may use the Mac again.")
            return False
        return True

    def reply(self, text):
        live = LiveReply()
        live.finish(text)
        self.show_and_say(live)

    def show_and_say(self, parts):
        """parts are sentences to say, and lines that start with TYPE: to show."""
        def sentences():
            code_was_shown = False
            name = "Mentor: "
            for part in parts:
                if part.upper().startswith(TYPE_MARK):
                    code = part[len(TYPE_MARK):].strip()
                    print(f"\n    {code}", flush=True)
                    status.tell("code", code)
                    code_was_shown = True
                else:
                    speech = clean_speech(part)
                    print(f"{name}{speech}", flush=True)
                    name = "        "
                    status.tell("mentor", speech)
                    yield speech
            if code_was_shown:
                yield "I've written it on the screen for you."

        print()
        status.tell("mentor_starts")
        if self.voice:
            self.typed_early = self.voice.say_sentences(sentences()) or ""
        else:
            for _ in sentences():
                pass
        status.tell("mentor_ends")
