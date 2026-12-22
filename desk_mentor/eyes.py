"""EYES: takes one picture of your screen, makes it smaller, and deletes the file."""

import base64
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from .errors import MentorError


class Eyes:
    def __init__(self, settings):
        self.max_side = settings["max_side"]
        self.open = True
        # In the app, this says where our own windows are: left, top, right and bottom,
        # as parts of the screen from 0 to 1. The AI must not see them.
        self.our_windows = []
        self.hidden_areas = []  # what was really hidden in the last photo

    def look(self):
        """Return the screen as base64 JPEG text, or None while the eyes are closed."""
        if not self.open:
            return None
        return self.encode(self.take_photo())

    def take_photo(self):
        """Take a picture of the main screen. The file is deleted at once."""
        if not shutil.which("screencapture"):
            raise MentorError("Screenshots only work on a Mac.")

        windows_before = list(self.our_windows)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "screen.png"
            # -x no sound, -m main screen only, -C show the mouse pointer
            command = ["screencapture", "-x", "-m", "-C", str(path)]
            try:
                subprocess.run(command, capture_output=True, timeout=15)
            except subprocess.TimeoutExpired:
                raise MentorError("Taking the screenshot took too long.")
            if not path.exists():
                raise MentorError(
                    "I cannot see your screen. Open System Settings, Privacy & Security, "
                    "Screen Recording, turn on desk-mentor or Terminal (the one you "
                    "started me from), then quit it and start again."
                )
            with Image.open(path) as picture:
                photo = picture.convert("RGB")
        # A window may have moved during the photo, so hide its old and its new place.
        self.hidden_areas = list(dict.fromkeys(windows_before + self.our_windows))
        for area in self.hidden_areas:
            photo.paste((128, 128, 128), to_pixels(area, *photo.size))
        return photo

    def encode(self, photo):
        """Make the picture smaller, and turn it into base64 JPEG text."""
        small = photo.copy()
        small.thumbnail((self.max_side, self.max_side))
        file = io.BytesIO()
        small.save(file, "JPEG", quality=85)
        return base64.b64encode(file.getvalue()).decode()


def to_pixels(area, width, height):
    left, top, right, bottom = area
    return (max(0, int(left * width)), max(0, int(top * height)),
            min(width, int(right * width) + 1), min(height, int(bottom * height) + 1))
