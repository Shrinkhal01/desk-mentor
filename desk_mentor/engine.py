"""ENGINE: puts all parts together and runs one session. Terminal and the app both use it."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from . import hearing, status
from .claude_brain import ClaudeBrain
from .ears import Ears
from .eyes import Eyes
from .gemini import Gemini
from .gemini_brain import GeminiBrain
from .gemini_worker import GeminiWorker
from .hands import Hands
from .keyboard import wait_for_line
from .quick import Quick
from .session import Session
from .settings import find_gemini_key, load_guide, load_hands_guide, load_teacher_guide
from .voice import Voice
from .watcher import Watcher

BRAINS = {"Claude": "claude", "Gemini": "gemini"}
TALKS = {
    "I speak, it speaks": "voice",
    "I speak, it types": "speak",
    "I type, it speaks": "listen",
    "I type, it types": "text",
}
JOBS = {
    "Teach me live, and tell me about mistakes": "teach",
    "Do the work for me on this Mac": "work",
    "Only guide me, one step at a time": "guide",
}


@dataclass
class Choices:
    brain: str
    talk: str
    job: str

    @property
    def you_speak(self):
        return self.talk in ("voice", "speak")

    @property
    def it_speaks(self):
        return self.talk in ("voice", "listen")


def make_brain(name, gemini, settings, job, hands):
    guides = {"teach": load_teacher_guide, "work": load_hands_guide, "guide": load_guide}
    guide = guides[job]()
    if name == "claude":
        return ClaudeBrain(settings["claude_model"], guide, settings["claude_billing"], hands,
                           settings["claude_effort"])
    if hands:
        return GeminiWorker(gemini, settings["gemini_model"], guide, hands)
    return GeminiBrain(gemini, settings["gemini_model"], guide)


def make_ears(gemini, settings):
    ears = Ears(gemini, settings)
    print(f"Microphone: {ears.microphone_name()}. Measuring the room noise for one second.")
    ears.learn_the_room()
    return ears


def privacy_text(choices):
    """What is sent to the AI. You see this before every session."""
    brain = choices.brain.capitalize()
    if choices.job == "work":
        text = f"I can click and type on this Mac, and pictures of your screen go to {brain}."
    elif choices.job == "teach":
        text = (f"Pictures of your main screen go to {brain} when it changes. "
                "Close bank pages, passwords and private chats now.")
    else:
        text = f"Each time you ask, a picture of your main screen goes to {brain}."
    if choices.you_speak and not hearing.is_downloaded():
        text += " Your voice goes to Gemini."
    return text


def run_session(choices, settings, on_start=None):
    """on_start gets the eyes and the brain, so the app can hide its window and stop us."""
    status.set_state("preparing")

    # Only some choices need a Gemini key.
    gemini = None
    gemini_voice = choices.it_speaks and settings["voice"]["engine"] == "gemini"
    gemini_ears = choices.you_speak and not (
        settings["ears"]["engine"] == "mac" and hearing.is_downloaded())
    if choices.brain == "gemini" or gemini_ears or gemini_voice:
        gemini = Gemini(find_gemini_key(), settings["gemini"]["backup_models"])

    hands = Hands(settings["hands"]) if choices.job == "work" else None
    brain = make_brain(choices.brain, gemini, settings["brain"], choices.job, hands)
    eyes = Eyes(settings["eyes"])
    watcher = Watcher(eyes, brain, settings["teacher"]) if choices.job == "teach" else None
    if on_start:
        on_start(eyes, brain)

    try:
        if hands:
            hands.start()
        brain.get_ready()  # it starts while the voice and the microphone get ready
        with ThreadPoolExecutor() as helpers:  # load the voice while the microphone gets ready
            voice = helpers.submit(Voice, gemini, settings["voice"]) if choices.it_speaks else None
            # When you want to confirm every step, nothing may happen the quick way.
            quick = Quick(hands, eyes) if hands and hands.mode == "standard" else None
            get_words = make_listener(choices, gemini, settings, watcher, quick, brain)
        voice = voice.result() if voice else None
        Session(get_words, eyes, brain, voice, hands, watcher, quick).run()
    finally:
        if watcher:
            watcher.stop()
            print(f"\nTimes I checked your screen: {watcher.checks_done}")
        brain.close()
        if hands:
            hands.close()
        if gemini:
            print(f"\nGemini tokens used in this session: {gemini.tokens_used}")
        status.set_state("off")


def make_listener(choices, gemini, settings, watcher, quick=None, brain=None):
    """Return a function that waits for your next words."""
    if not choices.you_speak:
        return lambda: wait_for_line(watcher)

    ears = make_ears(gemini, settings["ears"])
    ears.watcher = watcher
    if quick:
        ears.on_first_words = quick.hear
        ears.is_worth_hearing = quick.is_worth_hearing
        ears.on_pause = getattr(brain, "look_early", None)

    def listen():
        if ears.teacher_is_watching():
            print("\n  Watching. Write your code. Speak to me any time.")
        else:
            print("\n  Your turn. Speak, or type and press Enter.")
        return ears.listen()

    return listen
