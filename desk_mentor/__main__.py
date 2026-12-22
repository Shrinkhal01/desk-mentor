"""Start here. Opens the app, or runs in Terminal when you ask for it."""

import argparse
import sys

from . import __version__, hearing, kokoro_voice
from .check import run_check
from .engine import BRAINS, JOBS, TALKS, Choices, privacy_text, run_session
from .errors import MentorError
from .settings import load_settings, save_gemini_key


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


def read_options():
    parser = argparse.ArgumentParser(prog="./start", description=__doc__)
    parser.add_argument("--brain", choices=list(BRAINS.values()), help="who thinks")
    parser.add_argument("--talk", choices=list(TALKS.values()),
                        help="voice = both speak, text = both type, speak = only you speak, "
                             "listen = only it speaks")
    parser.add_argument("--do", choices=list(JOBS.values()), help="what it does for you")
    parser.add_argument("--restart", action="store_true",
                        help="close the running desk-mentor and start again")
    parser.add_argument("--terminal", action="store_true",
                        help="stay in this Terminal window, without the app")
    parser.add_argument("--make-app", action="store_true",
                        help="make desk-mentor.app, so you can start it without Terminal")
    parser.add_argument("--save-key", action="store_true", help="save your Gemini key")
    parser.add_argument("--check", action="store_true", help="test every part")
    parser.add_argument("--get-voice", action="store_true",
                        help="download the natural Kokoro voice (350 MB, only once)")
    parser.add_argument("--get-ears", action="store_true",
                        help="write down your speech on this Mac, not in the cloud (210 MB, once)")
    parser.add_argument("--stop", action="store_true", help="close desk-mentor completely")
    parser.add_argument("--version", action="version", version=f"desk-mentor {__version__}")
    parser.add_argument("--in-background", action="store_true", help=argparse.SUPPRESS)
    return parser.parse_args()


def run_in_terminal(options, settings):
    brain = options.brain or BRAINS[choose("Who should think in this session?", list(BRAINS))]
    talk = options.talk or TALKS[choose("How do you want to talk?", list(TALKS))]
    job = options.do or JOBS[choose("What should I do?", list(JOBS))]
    choices = Choices(brain, talk, job)
    print(f"\n{privacy_text(choices)}")
    print('Say "close your eyes" to stop the pictures. Say "goodbye", or type q, to finish.')
    run_session(choices, settings)


def main():
    options = read_options()
    try:
        if options.save_key:
            save_gemini_key()
        elif options.get_voice:
            kokoro_voice.get()
        elif options.get_ears:
            hearing.get()
        elif options.check:
            return run_check(load_settings())
        elif options.terminal:
            run_in_terminal(options, load_settings())
        else:
            from .app import run_app  # the window parts are loaded only when needed
            return run_app(options)
    except MentorError as error:
        print(f"\nPROBLEM: {error}")
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
