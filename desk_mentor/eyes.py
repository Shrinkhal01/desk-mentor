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

    def look(self):
        """Return the screen as base64 JPEG text, or None while the eyes are closed."""
        if not self.open:
            return None
        if not shutil.which("screencapture"):
            raise MentorError("Screenshots only work on a Mac.")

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
                    "Screen Recording, turn on Terminal, then quit and reopen it."
                )
            return shrink(path, self.max_side)


def shrink(path, max_side):
    with Image.open(path) as picture:
        picture = picture.convert("RGB")
        picture.thumbnail((max_side, max_side))
        file = io.BytesIO()
        picture.save(file, "JPEG", quality=85)
    return base64.b64encode(file.getvalue()).decode()
