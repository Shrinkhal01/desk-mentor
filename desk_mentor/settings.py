"""Reads settings.toml and guide.md, and finds the Gemini key."""

import os
import shutil
import subprocess
import tomllib
from pathlib import Path

from .errors import MentorError

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
KEYCHAIN_NAME = "desk-mentor-gemini"


# Used when a line is missing in settings.toml. They also say if a value is text or a number.
DEFAULTS = {
    "gemini": {"backup_models": ["gemini-3.1-flash-lite"]},
    "ears": {"microphone": "", "silence_seconds": 0.9, "engine": "mac",
             "gemini_model": "gemini-3.1-flash-lite"},
    "eyes": {"max_side": 1600},
    "brain": {"gemini_model": "gemini-3.8-flash", "claude_model": "sonnet",
              "claude_effort": "low", "claude_billing": "plan"},
    "teacher": {"pause_seconds": 1.5, "seconds_between_checks": 8},
    "hands": {"ask_before": "risky"},
    "voice": {"engine": "kokoro", "kokoro_speed": 1.2, "kokoro_voice": "am_michael",
              "gemini_model": "gemini-3.8-flash-lite-tts", "gemini_voice": "Kore"},
}


def load_settings(file=PROJECT_FOLDER / "settings.toml"):
    try:
        yours = tomllib.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        yours = {}
    except (OSError, ValueError) as error:  # the error says the line number
        raise MentorError(f"I cannot read settings.toml. {error}")
    return {part: {name: choose_value(yours, part, name, default)
                   for name, default in values.items()}
            for part, values in DEFAULTS.items()}


def choose_value(yours, part, name, default):
    group = yours.get(part, {})
    value = group.get(name, default) if isinstance(group, dict) else default
    is_number = isinstance(default, (int, float))
    wanted = (int, float) if is_number else type(default)
    if not isinstance(value, wanted) or isinstance(value, bool):
        kind = {str: "a text in quotes", list: "a list"}.get(type(default), "a number")
        raise MentorError(f"In settings.toml, {name} under [{part}] must be {kind}.")
    if is_number and value <= 0:
        raise MentorError(f"In settings.toml, {name} under [{part}] must be more than 0.")
    return value


def load_guide():
    return (PROJECT_FOLDER / "guide.md").read_text(encoding="utf-8")


def load_teacher_guide():
    """The rules for watching you work and teaching you."""
    return (PROJECT_FOLDER / "teacher.md").read_text(encoding="utf-8")


def load_hands_guide():
    """The rules for doing the work on the Mac."""
    return (PROJECT_FOLDER / "hands.md").read_text(encoding="utf-8")


def find_gemini_key():
    """Look in the environment first, then in the Mac's Keychain."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key

    if shutil.which("security"):
        command = ["security", "find-generic-password", "-s", KEYCHAIN_NAME, "-w"]
        result = subprocess.run(command, capture_output=True, text=True)
        key = result.stdout.strip()
        if result.returncode == 0 and key:
            return key

    raise MentorError("No Gemini key found. Save it once with: ./start --save-key")


def save_gemini_key():
    """The Mac asks for the key itself, so it never appears on screen or in history."""
    if not shutil.which("security"):
        raise MentorError("This needs a Mac. Elsewhere, set GEMINI_API_KEY instead.")

    print("Paste your Gemini key and press Enter. Then paste it again to confirm.")
    print("Nothing will show while you paste. That is normal.")
    command = ["security", "add-generic-password", "-U",
               "-a", "desk-mentor", "-s", KEYCHAIN_NAME, "-w"]
    result = subprocess.run(command)
    if result.returncode != 0:
        raise MentorError("The key was not saved. Try ./start --save-key again.")
    print("Saved in your Mac's Keychain.")
