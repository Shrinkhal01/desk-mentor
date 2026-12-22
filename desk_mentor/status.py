"""STATUS: one place that knows what desk-mentor is doing right now.

The other parts report here. The window at the top of the screen listens and shows it.
In Terminal mode nobody listens, and the printed lines are enough.
"""

import queue
import threading

listeners = []       # functions that get (kind, text)
state = "off"        # off, preparing, listening, hearing, watching, looking, thinking, speaking, working
paused = threading.Event()  # set while you want to be left alone. No microphone, no pictures
windows_are_still = threading.Event()  # the app sets it
LONGEST_WAIT_SECONDS = 0.5
typed_lines = None   # in the app, the words you typed in the window wait in this queue


def tell(kind, text=""):
    for listener in list(listeners):
        listener(kind, text)


def set_state(new_state):
    global state
    if new_state != state:
        state = new_state
        tell("state", new_state)


def change_state(old_state, new_state):
    """Change it only if nothing else happened in the meantime."""
    if state == old_state:
        set_state(new_state)


def step(text):
    """What it does right now, such as "Opening Notes". The label under the eye shows it."""
    print(f"  ... {text}", flush=True)
    tell("step", text)


def stand_still():
    """Our windows stop moving, and we wait until they do."""
    if in_app():
        windows_are_still.clear()
        tell("freeze", "yes")
        windows_are_still.wait(LONGEST_WAIT_SECONDS)


def move_again():
    tell("freeze", "")


def note(text):
    """A short message from the program, not from the AI."""
    print(f"\n  {text}", flush=True)
    tell("note", text)


def use_window():
    """The app calls this once. From now on you type in the window, not in Terminal."""
    global typed_lines
    typed_lines = queue.Queue()


def in_app():
    return typed_lines is not None
