"""AUDIO: finds your microphones and speakers again after something was plugged in or out.

The sound library makes its list of devices only once. After you unplug headphones, or after
the Mac was asleep, the list is wrong until the library starts again.
"""


def restart():
    """Only the working thread calls this, and only while nothing plays or records."""
    import sounddevice
    try:
        sounddevice.stop()
        sounddevice._terminate()
        sounddevice._initialize()
    except Exception as error:
        print(f"  (The sound system did not start again: {error})")
