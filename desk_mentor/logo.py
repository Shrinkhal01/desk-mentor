"""LOGO: one eye with a calm movement for each state.

The eye is made of layers from assets/logo-parts. A Pose says how far the lid is closed, where
the pupil looks and how high the three bars are. Each new state only sets a new goal, and the
pose glides there. So nothing ever jumps.
"""

import math
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap

from .settings import PROJECT_FOLDER

ASSETS = PROJECT_FOLDER / "assets"
WIDTH_FOR_HEIGHT = 480 / 345     # the shape of the eye

# Everything below is a part of the width of the eye.
LOOK_SIDEWAYS, LOOK_UP = 0.085, 0.03
BAR_WIDTH, BAR_GAP = 0.044, 0.0725
BAR_HEIGHTS = (0.107, 0.207, 0.107)
SHADOW_ROOM = 0.08               # tools/make_logo.py needs the same number

ORANGE, PEACH = "#FFA45C", "#FF7D68"
WARNING, WARNING_DARK = "#FCE94F", "#EDD400"

GLIDE_SECONDS = 0.14             # about how long a change takes
BLINK_EVERY, BLINK_SECONDS = 7.0, 0.3
RESTING = (1.0, 1.0, 1.0)
CLOSED_STATES = ("off", "closed")
WAITING_STATES = ("listening", "watching")


class Pose:
    def __init__(self):
        self.lid = 1.0           # 1 is closed
        self.smile = 0.0
        self.x, self.y = 0.0, 0.0
        self.bars = list(RESTING)
        self.moment = None

    def move(self, state, moment, level=0.0, is_good=False):
        """Glide towards the goal of this state. Return True while something moves."""
        passed = 1.0 if self.moment is None else max(0.0, moment - self.moment)
        self.moment = moment
        step = 1 - math.exp(-passed / GLIDE_SECONDS)
        lid, smile, x, y, bars = find_goal(state, moment, level, is_good)

        before = (self.lid, self.smile, self.x, self.y, *self.bars)
        self.lid = lid if is_blinking(state, moment) else self.lid + (lid - self.lid) * step
        self.smile += (smile - self.smile) * step
        self.x += (x - self.x) * step
        self.y += (y - self.y) * step
        self.bars = [bar + (goal - bar) * step for bar, goal in zip(self.bars, bars)]
        after = (self.lid, self.smile, self.x, self.y, *self.bars)
        return max(abs(new - old) for new, old in zip(after, before)) > 0.002


def find_goal(state, moment, level, is_good):
    """Where everything should be in this state: lid, smile, x, y and the three bars."""
    if state in CLOSED_STATES:
        return 1, 0, 0, 0, RESTING
    if is_blinking(state, moment):
        return blink_lid(moment), 0, 0, 0, RESTING
    smile = 1 if is_good else 0
    if state == "hearing":     # the bars follow your voice
        return 0, 0, 0, 0, (0.7 + level, 0.65 + 0.7 * level, 0.7 + level)
    if state == "speaking":    # a quiet wave runs through the bars
        return 0, smile, 0, 0, [1 + 0.32 * math.sin(moment * 8 - part * 1.5) for part in range(3)]
    if state in ("thinking", "preparing"):  # looks up, and the bars become three dots
        return 0, 0, 0.55 * math.sin(moment * 1.5), -0.9, (0.42, 0.22, 0.42)
    if state in ("working", "looking"):     # reads your screen
        return 0, 0, 0.9 * math.sin(moment * 1.9), 0.3, RESTING
    return 0, smile, 0, 0, RESTING


def is_blinking(state, moment):
    return state in WAITING_STATES and moment % BLINK_EVERY > BLINK_EVERY - BLINK_SECONDS


def blink_lid(moment):
    """Goes softly from 0 to 1 and back to 0."""
    part = (moment % BLINK_EVERY - (BLINK_EVERY - BLINK_SECONDS)) / BLINK_SECONDS
    return math.sin(part * math.pi) ** 0.7 if 0 < part < 1 else 0.0


@lru_cache(maxsize=64)
def layer(name, width, height):
    """One layer, already small. Making a picture small only once keeps it sharp and quick."""
    picture = QImage(str(ASSETS / "logo-parts" / f"{name}.png"))
    return QPixmap.fromImage(picture.scaled(width, height, Qt.IgnoreAspectRatio,
                                            Qt.SmoothTransformation))


def draw_eye(painter, box, pose, sharpness=1.0, has_problem=False):
    """Draw it inside box. sharpness is 2 on a Retina screen."""
    width, height = round(box.width() * sharpness), round(box.height() * sharpness)
    whole = QRectF(0, 0, width, height)
    painter.save()
    painter.setRenderHint(QPainter.SmoothPixmapTransform)

    # A soft shadow, a little lower, so the eye is easy to see on light and on dark windows.
    room = box.width() * SHADOW_ROOM
    shadow = layer("shadow", width + round(2 * room * sharpness),
                   height + round(2 * room * sharpness))
    painter.drawPixmap(box.adjusted(-room, -room * 0.7, room, room * 1.3), shadow,
                       QRectF(shadow.rect()))
    painter.drawPixmap(box, layer("body", width, height), whole)
    painter.drawPixmap(box, draw_inside(width, height, pose, has_problem), whole)
    if pose.smile > 0.01:
        painter.setOpacity(pose.smile)
        painter.drawPixmap(box, layer("smile", width, height), whole)
    painter.restore()


def draw_inside(width, height, pose, has_problem):
    """The pupil and the lid. They are visible only inside the opening of the eye."""
    inside = QPixmap(width, height)
    inside.fill(Qt.transparent)
    painter = QPainter(inside)
    painter.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)

    move = QPointF(pose.x * LOOK_SIDEWAYS * width, pose.y * LOOK_UP * width)
    painter.drawPixmap(move, layer("pupil", width, height))
    draw_bars(painter, QPointF(width / 2, height / 2) + move, width, pose.bars, has_problem)
    if pose.lid > 0.01:
        painter.setClipPath(lid_shape(width, height, pose.lid))
        painter.drawPixmap(0, 0, layer("lid", width, height))
        painter.setClipping(False)
    painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    painter.drawPixmap(0, 0, layer("opening", width, height))
    painter.end()
    return inside


def draw_bars(painter, middle, width, bars, has_problem):
    top, bottom = (WARNING, WARNING_DARK) if has_problem else (ORANGE, PEACH)
    thick = BAR_WIDTH * width
    for number, (size, normal) in enumerate(zip(bars, BAR_HEIGHTS)):
        tall = max(thick, normal * size * width)
        left = middle.x() + (number - 1) * BAR_GAP * width - thick / 2
        bar = QRectF(left, middle.y() - tall / 2, thick, tall)
        colours = QLinearGradient(bar.topLeft(), bar.bottomLeft())
        colours.setColorAt(0, QColor(top))
        colours.setColorAt(1, QColor(bottom))
        painter.setPen(Qt.NoPen)
        painter.setBrush(colours)
        painter.drawRoundedRect(bar, thick / 2, thick / 2)


def lid_shape(width, height, closed):
    """The lid comes down from the top, with a round lower edge."""
    edge = height * (0.12 + 0.86 * closed)
    shape = QPainterPath(QPointF(0, 0))
    shape.lineTo(width, 0)
    shape.lineTo(width, edge - height * 0.18)
    shape.quadTo(QPointF(width / 2, edge + height * 0.18), QPointF(0, edge - height * 0.18))
    shape.closeSubpath()
    return shape


def app_icon():
    return QIcon(str(ASSETS / "app-icon.png"))


def menu_bar_icon():
    """One colour, so the Mac can make it black or white to match the menu bar."""
    picture = QPixmap(str(ASSETS / "menu-bar.png"))
    picture.setDevicePixelRatio(2)
    icon = QIcon(picture)
    icon.setIsMask(True)
    return icon
