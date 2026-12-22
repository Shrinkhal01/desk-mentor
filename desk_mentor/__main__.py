"""Start here. Asks for your choices once, then runs the session."""

import argparse
import sys

from .check import run_check
from .claude_brain import ClaudeBrain
from .ears import Ears
from .errors import MentorError
from .eyes import Eyes
from .gemini import Gemini
from .gemini_brain import GeminiBrain
from .session import Session
from .settings import find_gemini_key, load_guide, load_settings, save_gemini_key
from .voice import Voice


def choose(question, choices):
    """Show numbered choices and return the one the user picks."""
    print(f"\n{question}")
    for number, choice in enumerate(choices, start=1):
        print(f"  {number}. {choice}")
    while True:
        answer = input("Type a number: ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(choices):
            return choices[int(answer) - 1]
        print("Please type one of the numbers.")


def make_brain(name, gemini, settings):
    guide = load_guide()
    if name == "Claude":
        return ClaudeBrain(settings["claude_model"], guide, settings["claude_billing"])
    return GeminiBrain(gemini, settings["gemini_model"], guide)


def type_words():
    return input("\nYou (type): ")


def read_options():
    parser = argparse.ArgumentParser(prog="./start", description=__doc__)
    parser.add_argument("--save-key", action="store_true", help="save your Gemini key")
    parser.add_argument("--check", action="store_true", help="test every part")
    parser.add_argument("--brain", choices=["gemini", "claude"], help="skip the first question")
    parser.add_argument("--talk", choices=["voice", "text"], help="skip the second question")
    return parser.parse_args()


def start_session(options, settings):
    brain_name = (options.brain or choose("Who should think in this session?",
                                          ["Gemini", "Claude"])).capitalize()
    talk = (options.talk or choose("How do you want to talk?", ["Voice", "Text"])).lower()

    # Claude with text needs no Gemini at all. Everything else does.
    gemini = None
    if brain_name == "Gemini" or talk == "voice":
        gemini = Gemini(find_gemini_key(), settings["gemini"]["backup_model"])

    brain = make_brain(brain_name, gemini, settings["brain"])
    eyes = Eyes(settings["eyes"])

    if talk == "voice":
        ears = Ears(gemini, settings["ears"])
        print(f"\nMicrophone: {ears.microphone_name()}")
        print("Stay quiet for one second. I am measuring the room noise...")
        ears.learn_the_room()

        def get_words():
            print("\n  listening...")
            return ears.listen()

        voice = Voice(gemini, settings["voice"])
    else:
        get_words = type_words
        voice = None

    print(f"Brain: {brain.name}")
    print("Each time you speak, a picture of your main screen is sent to the AI.")
    print('Say "close your eyes" to stop that. Say "goodbye" or press Ctrl + C to finish.')

    try:
        Session(get_words, eyes, brain, voice).run()
    finally:
        brain.close()
        if gemini:
            print(f"\nGemini tokens used in this session: {gemini.tokens_used}")


def main():
    options = read_options()
    try:
        if options.save_key:
            save_gemini_key()
        elif options.check:
            return run_check(load_settings())
        else:
            start_session(options, load_settings())
    except MentorError as error:
        print(f"\nPROBLEM: {error}")
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
