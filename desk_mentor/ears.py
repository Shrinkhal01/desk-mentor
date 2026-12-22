"""EARS: records you until you stop talking, then turns the sound into text.

You can also type while it listens. That is useful when the microphone fails.
"""

import base64
import io
import queue
import select
import sys
import wave

import numpy as np

from .errors import MentorError
from .gemini import data_part, read_text, text_part, user_step

SAMPLE_RATE = 16000
BLOCK_SECONDS = 0.05
BLOCK_SIZE = int(SAMPLE_RATE * BLOCK_SECONDS)

NOISE_CHECK_SECONDS = 0.5     # listen to the room first
QUIETEST_SPEECH = 120         # loudness below this is never speech
SPEECH_IS_LOUDER_BY = 3       # speech must be 3 times louder than the room
HIGHEST_LIMIT = 1500          # normal speech always passes, even in a noisy room
MINIMUM_SPEECH_SECONDS = 0.3  # shorter sounds are clicks and coughs
KEEP_BEFORE_SECONDS = 0.4     # so the first word is not cut off
LONGEST_SPEECH_SECONDS = 60
DEAD_MIC_SECONDS = 8          # a working mic is never at exactly zero for this long
HINT_SECONDS = 10             # if it hears nothing for this long, it shows some help
BAR_LENGTH = 20

NOTHING = "[nothing]"
WRITE_WORDS = (
    "You only write down speech. Write exactly the words the person says, in the language "
    "they use. Do not answer them and do not add anything. "
    f"If there are no clear words, write {NOTHING}"
)


def loudness(block):
    return float(np.sqrt(np.mean(block.astype(np.float64) ** 2)))


class SpeechCatcher:
    """Give it small blocks of sound. It returns the full recording when you stop talking.

    One catcher is used for the whole session. It learns the room noise only once,
    because later you may answer so fast that your voice would be taken for noise.
    """

    def __init__(self, silence_seconds):
        self.silence_blocks = blocks_in(silence_seconds)
        self.learn_the_room_again()

    def learn_the_room_again(self):
        self.room_levels = []
        self.limit = None
        self.forget_sound()

    def forget_sound(self):
        self.recent = []
        self.recording = []
        self.loud_blocks = 0
        self.quiet_blocks = 0

    def add(self, block):
        level = loudness(block)

        if self.limit is None:
            self._learn_room_noise(level)
            return None

        is_loud = level > self.limit

        if not self.recording:
            self.recent.append(block)
            self.recent = self.recent[-blocks_in(KEEP_BEFORE_SECONDS):]
            if not is_loud:
                return None
            self.recording = self.recent
            self.recent = []
            self.loud_blocks = 1
            self.quiet_blocks = 0
            return None

        self.recording.append(block)
        if is_loud:
            self.loud_blocks += 1
            self.quiet_blocks = 0
        else:
            self.quiet_blocks += 1

        too_long = len(self.recording) >= blocks_in(LONGEST_SPEECH_SECONDS)
        if self.quiet_blocks < self.silence_blocks and not too_long:
            return None

        recording = self._finish()
        if too_long:
            # It never became quiet. Perhaps a fan was turned on.
            self.learn_the_room_again()
        return recording

    def _learn_room_noise(self, level):
        self.room_levels.append(level)
        if len(self.room_levels) >= blocks_in(NOISE_CHECK_SECONDS):
            room = float(np.median(self.room_levels))
            limit = room * SPEECH_IS_LOUDER_BY
            self.limit = min(max(limit, QUIETEST_SPEECH), HIGHEST_LIMIT)

    def _finish(self):
        recording = self.recording
        enough_speech = self.loud_blocks >= blocks_in(MINIMUM_SPEECH_SECONDS)
        self.forget_sound()
        if not enough_speech:
            return None
        return np.concatenate(recording)


def blocks_in(seconds):
    return max(1, round(seconds / BLOCK_SECONDS))


def make_wav(samples):
    file = io.BytesIO()
    with wave.open(file, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(samples.astype(np.int16).tobytes())
    return file.getvalue()


def find_microphone(wanted):
    """Return the number of the first mic with this name, or None for the Mac's default."""
    if not wanted:
        return None
    import sounddevice
    for number, device in enumerate(sounddevice.query_devices()):
        if device["max_input_channels"] > 0 and wanted.lower() in device["name"].lower():
            return number
    print(f"  (No microphone is called {wanted}, so I am using the default one.)")
    return None


def read_typed_line():
    """Return a line you typed, or None if you typed nothing. It never waits."""
    if not sys.stdin.isatty():
        return None
    ready, _, _ = select.select([sys.stdin], [], [], 0)
    if not ready:
        return None
    return sys.stdin.readline().strip()


def draw_bar(level, limit):
    """The bar is half full exactly at the limit. More than half full means speech."""
    filled = min(BAR_LENGTH, int(level / limit * BAR_LENGTH / 2))
    word = "I hear you" if level > limit else "listening "
    return f"  {word} [{'#' * filled}{'.' * (BAR_LENGTH - filled)}]"


def show_bar(level, limit):
    if sys.stdout.isatty():
        print(f"\r{draw_bar(level, limit)}", end="", flush=True)


class Ears:
    def __init__(self, gemini, settings):
        self.gemini = gemini
        self.model = settings["gemini_model"]
        self.catcher = SpeechCatcher(settings["silence_seconds"])
        self.microphone = find_microphone(settings["microphone"])

    def microphone_name(self):
        import sounddevice
        try:
            return sounddevice.query_devices(self.microphone, "input")["name"]
        except (ValueError, sounddevice.PortAudioError):
            raise MentorError("I cannot find a microphone. Check System Settings, Sound, Input.")

    def listen(self):
        """Wait until you speak or type, and return your words."""
        while True:
            self.catcher.forget_sound()
            result = self._run_microphone(self._hear_or_read)
            if isinstance(result, str):
                return result

            print("\n  I heard you. Writing down your words...")
            words = self.write_down(result)
            if words:
                return words
            print("  I could not understand that. Please say it again.")

    def _hear_or_read(self, block):
        """Return typed words, or a finished recording, or None to keep listening."""
        typed = read_typed_line()
        if typed:
            return typed
        recording = self.catcher.add(block)
        if self.catcher.limit:
            show_bar(loudness(block), self.catcher.limit)
        return recording

    def learn_the_room(self):
        """Measure the room noise once, while you are quiet."""
        def use_block(block):
            self.catcher.add(block)
            return self.catcher.limit

        self._run_microphone(use_block)

    def record(self):
        """Return the sound of one thing you said."""
        self.catcher.forget_sound()
        return self._run_microphone(self.catcher.add)

    def _run_microphone(self, use_block):
        """Give every block of sound to use_block, until it returns something."""
        import sounddevice
        blocks = queue.Queue()

        def save_block(data, _frames, _time, _status):
            blocks.put(data[:, 0].copy())

        blocks_heard = 0
        mic_is_alive = False

        try:
            stream = sounddevice.InputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                blocksize=BLOCK_SIZE, device=self.microphone, callback=save_block)
            with stream:
                while True:
                    block = blocks.get(timeout=5)
                    blocks_heard += 1
                    if block.any():
                        mic_is_alive = True
                    if not mic_is_alive and blocks_heard > blocks_in(DEAD_MIC_SECONDS):
                        raise MentorError(DEAD_MIC_HELP)
                    if blocks_heard == blocks_in(HINT_SECONDS) and not self.catcher.recording:
                        print(f"\n  I hear no speech from {self.microphone_name()}.")
                        print("  Speak closer to the Mac, or type your words and press Enter.")

                    result = use_block(block)
                    if result is not None:
                        return result
        except queue.Empty:
            raise MentorError("The microphone stopped sending sound. Was it unplugged?")
        except (ValueError, sounddevice.PortAudioError) as error:
            raise MentorError(f"I cannot use the microphone. ({error})")

    def write_down(self, samples):
        sound = base64.b64encode(make_wav(samples)).decode()
        step = user_step(text_part("Write down this speech."),
                         data_part("audio", "audio/wav", sound))
        answer = self.gemini.ask(self.model, [step], system=WRITE_WORDS,
                                 generation={"thinking_level": "low"})
        words = read_text(answer)
        if NOTHING in words.lower():
            return ""
        return words


DEAD_MIC_HELP = (
    "The microphone is silent. Open System Settings, Sound, Input and choose "
    "MacBook Air Microphone. Also check Privacy & Security, Microphone, for Terminal."
)
