"""KEYBOARD: reads what you type, without stopping everything else."""

import queue
import select
import sys
import time

from . import status


def read_typed_line():
    """Return a line you typed, or None if you typed nothing. It never waits."""
    if status.in_app():
        return read_from_window()
    if not sys.stdin.isatty():
        return None
    ready, _, _ = select.select([sys.stdin], [], [], 0)
    if not ready:
        return None
    line = sys.stdin.readline()
    if line == "":  # you pressed Ctrl + D
        raise EOFError
    return line.strip()


def read_from_window():
    try:
        line = status.typed_lines.get_nowait()
    except queue.Empty:
        return None
    if line is None:  # you pressed Stop
        raise EOFError
    return line.strip()


def wait_for_line(watcher):
    """Wait until you type a line, or until the teacher has a hint."""
    status.set_state("watching" if watcher and watcher.watching else "listening")
    print("\nYou (type): ", end="", flush=True)
    if not status.in_app() and not sys.stdin.isatty():
        return input()
    while True:
        typed = read_typed_line()
        if typed is not None:
            return typed
        hint = watcher.next_hint() if watcher else None
        if hint:
            print()
            return hint
        time.sleep(0.1)
