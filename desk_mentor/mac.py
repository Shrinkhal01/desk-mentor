"""MAC: small requests to macOS that the window toolkit cannot make.

If one of them fails, the app still works. It only looks a little less tidy.
"""

import ctypes
import sys

SHOW_ON_EVERY_DESKTOP = 1 << 0
STAY_WHEN_DESKTOPS_CHANGE = 1 << 4
SHOW_OVER_FULL_SCREEN_APPS = 1 << 8
ABOVE_NORMAL_WINDOWS = 24      # DeskDive's Confirm card is on 25, so it is always on top of us
NO_DOCK_ICON = 1
PANEL_THAT_DOES_NOT_ACTIVATE = 1 << 7
EVEN_IF_ANOTHER_APP_IS_ACTIVE = 1 << 1


def on_mac(action):
    """Do nothing on other systems, and never let a small problem stop the app."""
    def careful(*details):
        if sys.platform != "darwin":
            return
        try:
            action(*details)
        except Exception as error:
            print(f"  (macOS did not allow {action.__name__}: {error})")
    return careful


@on_mac
def hide_dock_icon():
    from AppKit import NSApplication
    NSApplication.sharedApplication().setActivationPolicy_(NO_DOCK_ICON)


@on_mac
def come_to_front():
    from AppKit import NSApplication
    NSApplication.sharedApplication().activateIgnoringOtherApps_(True)


@on_mac
def float_everywhere(widget):
    """Keep this window above others, on every desktop and over full screen apps."""
    import objc
    view = objc.objc_object(c_void_p=int(widget.winId()))
    window = view.window()
    window.setCollectionBehavior_(
        SHOW_ON_EVERY_DESKTOP | STAY_WHEN_DESKTOPS_CHANGE | SHOW_OVER_FULL_SCREEN_APPS)
    window.setLevel_(ABOVE_NORMAL_WINDOWS)
    window.setHidesOnDeactivate_(False)


@on_mac
def take_keys(widget):
    """Your keys go to this small window, but the app that you use stays the active one."""
    import objc
    window = objc.objc_object(c_void_p=int(widget.winId())).window()
    window.setStyleMask_(window.styleMask() | PANEL_THAT_DOES_NOT_ACTIVATE)
    window.makeKeyAndOrderFront_(None)


@on_mac
def give_keys_back():
    """Your keys go to the app that you used before."""
    from AppKit import NSApplication, NSWorkspace
    yours = NSWorkspace.sharedWorkspace().menuBarOwningApplication()
    if yours and NSApplication.sharedApplication().isActive():
        yours.activateWithOptions_(EVEN_IF_ANOTHER_APP_IS_ACTIVE)


@on_mac
def let_clicks_through(widget, through):
    """While the AI works, its clicks must reach the app that is under our small window."""
    import objc
    window = objc.objc_object(c_void_p=int(widget.winId())).window()
    window.setIgnoresMouseEvents_(through)


def can_see_input():
    return sys.platform == "darwin" and seconds_since_input() is not None and _input_clock is not None


ANY_INPUT = 0xFFFFFFFF
_input_clock = None


def seconds_since_input():
    """How long ago you used the keyboard or the mouse. 0 when we cannot know it.

    can_see_input() tells if this number is real."""
    global _input_clock
    if sys.platform != "darwin":
        return 0.0
    if _input_clock is None:
        try:
            library = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            _input_clock = library.CGEventSourceSecondsSinceLastEventType
        except (OSError, AttributeError):
            return 0.0
        _input_clock.argtypes = [ctypes.c_int32, ctypes.c_uint32]
        _input_clock.restype = ctypes.c_double
    return _input_clock(0, ANY_INPUT)
