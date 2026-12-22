"""EYES: takes one picture of your screen, makes it smaller, and deletes the file."""

import base64
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from .errors import MentorError

GREY = 128  # our own windows get this colour, so the AI does not see them


class Photo:
    """One picture of the screen. It is opened only as big as needed, because that is faster.

    On a Retina screen, a small grey copy takes 6 milliseconds and not 66.
    """

    def __init__(self, data, hidden_areas=()):
        self.data = data
        self.hidden_areas = list(hidden_areas)

    def small_grey(self, size):
        picture = Image.open(io.BytesIO(self.data))
        picture.draft("L", size)  # the JPEG reader skips the details that we do not need
        return self._hide(picture.convert("L").resize(size), GREY)

    def in_colour(self, max_side):
        picture = Image.open(io.BytesIO(self.data)).convert("RGB")
        picture.thumbnail((max_side, max_side))
        return self._hide(picture, (GREY, GREY, GREY))

    def _hide(self, picture, colour):
        for area in self.hidden_areas:
            picture.paste(colour, to_pixels(area, *picture.size))
        return picture


class Eyes:
    def __init__(self, settings):
        self.max_side = settings["max_side"]
        self.open = True
        # In the app, this says where our own windows are: left, top, right and bottom,
        # as parts of the screen from 0 to 1. The AI must not see them.
        self.our_windows = []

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
            path = Path(folder) / "screen.jpg"
            # -x no sound, -m main screen only, -C show the mouse pointer, -t kind of file
            command = ["screencapture", "-x", "-m", "-C", "-t", "jpg", str(path)]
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
            data = path.read_bytes()
        # A window may have moved during the photo, so hide its old and its new place.
        return Photo(data, dict.fromkeys(windows_before + self.our_windows))

    def encode(self, photo):
        """Make the picture smaller, and turn it into base64 JPEG text."""
        file = io.BytesIO()
        photo.in_colour(self.max_side).save(file, "JPEG", quality=85)
        return base64.b64encode(file.getvalue()).decode()


def to_pixels(area, width, height):
    left, top, right, bottom = area
    return (max(0, int(left * width)), max(0, int(top * height)),
            min(width, int(right * width) + 1), min(height, int(bottom * height) + 1))
