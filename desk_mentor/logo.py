"""LOGO: an eye that talks. It is put together from the pictures in assets/logo-parts.

The parts are drawn on top of each other, so the eye can look around, blink and speak.
tools/make_logo.py cuts the parts out of assets/logo-source.png.
"""

import math
from functools import lru_cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap

from .settings import PROJECT_FOLDER

ASSETS = PROJECT_FOLDER / "assets"
WIDTH_FOR_HEIGHT = 782 / 628   # the shape of the parts
LOOK_SIDEWAYS = 0.07           # how far the pupil moves, as a part of the width
LOOK_UP = 0.03
CLOSED = ("off", "closed")


@lru_cache(maxsize=256)  # the eye grows a little when it hears you, so there are many sizes
def part(name, width, height, colour=None):
    """One part, already small. Making a picture small only once keeps it sharp and quick."""
    picture = QImage(str(ASSETS / "logo-parts" / f"{name}.png"))
    small = QPixmap.fromImage(picture.scaled(width, height, Qt.IgnoreAspectRatio,
                                             Qt.SmoothTransformation))
    if colour:  # the same shape in another colour
        painter = QPainter(small)
        painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
        painter.fillRect(small.rect(), QColor(colour))
        painter.end()
    return small


def draw_logo(painter, box, state="watching", moment=0.0, sharpness=1.0, ray_colour=None):
    """Draw it inside box. moment is the time in seconds. sharpness is 2 on a Retina screen."""
    size = round(box.width() * sharpness), round(box.height() * sharpness)

    def draw(name, x=0.0, y=0.0, strength=1.0, colour=None):
        picture = part(name, *size, colour)
        place = box.translated(x * box.width(), y * box.height())
        painter.setOpacity(strength)
        painter.drawPixmap(place, picture, QRectF(picture.rect()))

    painter.save()
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    if state in CLOSED or is_blinking(state, moment):
        draw("closed")
    else:
        x, y = where_it_looks(state, moment)
        draw("eye")
        draw("pupil", x * LOOK_SIDEWAYS, y * LOOK_UP)
        pulse = 0.55 + 0.45 * math.sin(moment * 9) if state == "hearing" else 1.0
        draw("rays", strength=pulse, colour=ray_colour)
        for number in (1, 2, 3):
            draw(f"wave{number}", strength=wave_strength(state, moment, number))
    painter.restore()


def is_blinking(state, moment):
    return state in ("listening", "watching") and moment % 5 > 4.85


def where_it_looks(state, moment):
    """Left or right, and up or down. Each is from -1 to 1."""
    if state in ("thinking", "preparing"):  # looks up, from side to side
        return math.sin(moment * 2.5), -1
    if state in ("looking", "working"):     # reads your screen, line by line
        return (moment * 1.4 % 1) * 2 - 1, 0
    return 0, 0


def wave_strength(state, moment, number):
    """The waves run outwards while it speaks. Otherwise they are quiet."""
    if state != "speaking":
        return 0.35
    return 0.3 + 0.7 * max(0.0, math.sin(moment * 7 - number * 1.1))


def app_icon():
    return QIcon(str(ASSETS / "app-icon.png"))


def menu_bar_icon():
    """One colour, so the Mac can make it black or white to match the menu bar."""
    picture = QPixmap(str(ASSETS / "menu-bar.png"))
    picture.setDevicePixelRatio(2)
    icon = QIcon(picture)
    icon.setIsMask(True)
    return icon
