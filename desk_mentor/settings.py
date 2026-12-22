"""Reads settings.toml and guide.md, and finds the Gemini key."""

import os
import shutil
import subprocess
import tomllib
from pathlib import Path

from .errors import MentorError

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
KEYCHAIN_NAME = "desk-mentor-gemini"


def load_settings():
    with open(PROJECT_FOLDER / "settings.toml", "rb") as file:
        return tomllib.load(file)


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
