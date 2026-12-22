"""EARS: records you until you stop talking, then turns the sound into text.

You can also type while it listens. That is useful when the microphone fails.
"""

import base64
import io
import queue
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import audio, hearing, status
from .errors import LimitError, MentorError, MicrophoneError
from .gemini import data_part, read_text, text_part, user_step
from .keyboard import read_typed_line

SAMPLE_RATE = 16000
BLOCK_SECONDS = 0.05
BLOCK_SIZE = int(SAMPLE_RATE * BLOCK_SECONDS)

NOISE_CHECK_SECONDS = 0.5     # listen to the room first
QUIETEST_SPEECH = 120         # loudness below this is never speech
SPEECH_IS_LOUDER_BY = 3       # speech must be 3 times louder than the room
HIGHEST_LIMIT = 1500          # normal speech always passes, even in a noisy room
EARLY_SECONDS = 0.35          # start writing after this much silence, while we still wait
FIRST_AHEAD_SECONDS = 1.1     # while you still talk, write down your first words after this
AHEAD_EVERY_SECONDS = 0.5
MINIMUM_SPEECH_SECONDS = 0.3  # shorter sounds are clicks and coughs
KEEP_BEFORE_SECONDS = 0.4     # so the first word is not cut off
LONGEST_SPEECH_SECONDS = 60
LOOK_FOR_MIC_SECONDS = 2      # after the microphone was lost
DEAD_MIC_SECONDS = 8          # a working mic is never at exactly zero for this long
HINT_SECONDS = 10             # if it hears nothing for this long, it shows some help
BAR_LENGTH = 20

PAUSED = object()
NOTHING = "[nothing]"
WRITE_WORDS = (
    "You only write down speech. Write exactly the words the person says, in the language "
    "they use. Do not answer them and do not add anything. "
    f"If there are no clear words, write {NOTHING}"
)


def sounds_like_voice(block):
    """A voice is mostly deep sound, from 80 to 1000 Hz. A key press is mostly sharp sound."""
    strength = np.abs(np.fft.rfft(block.astype(np.float64))) ** 2
    pitch = np.fft.rfftfreq(len(block), 1 / SAMPLE_RATE)
    everything = strength[pitch >= 80].sum()
    deep = strength[(pitch >= 80) & (pitch <= 1000)].sum()
    return everything > 0 and deep / everything > 0.5


def loudness(block):
    return float(np.sqrt(np.mean(block.astype(np.float64) ** 2)))


class SpeechCatcher:
    """Give it small blocks of sound. It returns the full recording when you stop talking.

    One catcher is used for the whole session. It learns the room noise only once,
    because later you may answer so fast that your voice would be taken for noise.
    """

    def __init__(self, silence_seconds):
        self.silence_blocks = blocks_in(silence_seconds)
        self.ignore_typing = False  # True while you write code next to the microphone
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
        if is_loud and self.ignore_typing:
            is_loud = sounds_like_voice(block)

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

    def just_became_quiet(self):
        """True once in every pause: perhaps you are finished. Then we can start to write."""
        return bool(self.recording) and self.quiet_blocks == blocks_in(EARLY_SECONDS)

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


def find_microphone(wanted, quiet=False):
    """Return the number of the first mic with this name, or None for the Mac's default."""
    if not wanted:
        return None
    import sounddevice
    for number, device in enumerate(sounddevice.query_devices()):
        if device["max_input_channels"] > 0 and wanted.lower() in device["name"].lower():
            return number
    if not quiet:
        print(f"  (No microphone is called {wanted}, so I am using the default one.)")
    return None


def draw_bar(level, limit):
    """The bar is half full exactly at the limit. More than half full means speech."""
    filled = min(BAR_LENGTH, int(level / limit * BAR_LENGTH / 2))
    word = "I hear you" if level > limit else "listening "
    return f"  {word} [{'#' * filled}{'.' * (BAR_LENGTH - filled)}]"


def show_bar(level, limit):
    if sys.stdout.isatty():
        print(f"\r{draw_bar(level, limit)}", end="", flush=True)


def wait_while_paused():
    """The microphone is off now. Only typed words get through."""
    while status.paused.is_set():
        typed = read_typed_line()
        if typed:
            return typed
        time.sleep(0.1)
    return ""


class Ears:
    def __init__(self, gemini, settings):
        self.gemini = gemini
        self.model = settings["gemini_model"]
        self.wanted_microphone = settings["microphone"]
        self.silence_seconds = settings["silence_seconds"]
        self.catcher = SpeechCatcher(self.silence_seconds)
        self.microphone = find_microphone(self.wanted_microphone)

        self.detector = hearing.VoiceDetector()
        self.writer = None  # None means that Gemini writes down your words
        if settings["engine"] == "mac":
            if hearing.is_downloaded():
                self.writer = hearing.Writer()
            else:
                status.note("Your speech goes to Gemini, and its free limit is small. "
                            "To do it on this Mac, run once: ./start --get-ears")
        self.helper = ThreadPoolExecutor(max_workers=1)
        self.on_first_words = None  # a function(words, you_paused). True means: that is all
        self.is_worth_hearing = lambda words: True
        self.on_pause = None        # a function, called when you are probably finished
        self._new_sentence()
        self.rest_state = "listening"
        self.watcher = None  # the live teacher, if you want one

    def teacher_is_watching(self):
        """While it watches, you are silent and typing for a long time. That is normal."""
        return self.watcher is not None and self.watcher.watching

    def microphone_name(self):
        import sounddevice
        try:
            return sounddevice.query_devices(self.microphone, "input")["name"]
        except (ValueError, sounddevice.PortAudioError):
            raise MicrophoneError("I cannot find a microphone. Check System Settings, Sound, Input.")

    def listen(self):
        """Wait until you speak or type, and return your words, or a hint from the teacher."""
        while True:
            typed = wait_while_paused()
            if typed:
                return typed
            self.catcher.forget_sound()
            self._new_sentence()
            self.catcher.ignore_typing = self.teacher_is_watching()
            self.rest_state = "watching" if self.teacher_is_watching() else "listening"
            status.set_state(self.rest_state)
            try:
                result = self._run_microphone(self._hear_or_read)
            except MicrophoneError as error:
                result = self._wait_for_microphone(error)
            if result is PAUSED:
                continue
            if isinstance(result, str):
                return result
            if not self.detector.is_voice(result):
                continue  # a door, a fan or a key. It is not sent anywhere.

            status.set_state("thinking")
            print("\n  I heard you. Writing down your words...")
            try:
                words = self.write_down(result)
            except LimitError:
                raise
            except MentorError as error:
                status.note(f"PROBLEM: {error}")
                continue
            if words:
                return hearing.Spoken(words)
            if not self.teacher_is_watching():
                status.note("I found no clear words. Please say it again.")

    def _wait_for_microphone(self, error):
        """The microphone is lost. Typing still works, and we look for it until it is back."""
        status.note(f"{error} You can still type. I'll listen again when it works.")
        next_look = time.monotonic() + LOOK_FOR_MIC_SECONDS
        while True:
            typed = wait_while_paused() or read_typed_line()
            if typed:
                return typed
            time.sleep(0.1)
            if time.monotonic() < next_look:
                continue
            audio.restart()
            self.microphone = find_microphone(self.wanted_microphone, quiet=True)
            self.catcher.learn_the_room_again()
            try:
                self._run_microphone(lambda block: block.any() or None)
            except MicrophoneError:
                next_look = time.monotonic() + LOOK_FOR_MIC_SECONDS
                continue
            status.note("I can hear you again.")
            return PAUSED  # start listening from the beginning

    def _hear_or_read(self, block):
        """Return typed words, or a finished recording, or None to keep listening."""
        if status.paused.is_set():
            return PAUSED
        typed = read_typed_line()
        if typed:
            return typed
        if self.teacher_is_watching() and not self.catcher.recording:
            hint = self.watcher.next_hint()
            if hint:
                return hint
        recording = self.catcher.add(block)
        if self.whole_request:
            if self.catcher.quiet_blocks:
                return hearing.Spoken(self.whole_request)  # no need to wait for more silence
            self.whole_request = ""  # you went on talking
        if self.writer and self.catcher.just_became_quiet():
            self._start_writing()
        elif self.writer and self.on_first_words:
            self._listen_ahead()
        self._show_hearing(block)
        if self.catcher.limit and not self.teacher_is_watching():
            show_bar(loudness(block), self.catcher.limit)
        return recording

    def _start_writing(self):
        """You are quiet for a moment. If you say nothing more, the words are ready at once."""
        for older in (self.early and self.early[1], self.ahead):
            if older:
                older.cancel()
        sound = np.concatenate(self.catcher.recording)
        self.early = (len(sound), self.helper.submit(self._write_and_tell, sound, True))

    def _listen_ahead(self):
        """Write down your first words while you are still talking, so an app can open already."""
        length = len(self.catcher.recording) * BLOCK_SECONDS
        is_busy = self.ahead is not None and not self.ahead.done()
        is_quiet = self.catcher.quiet_blocks > 0
        if length < self.next_ahead or is_busy or is_quiet or not self.keep_hearing:
            return
        self.next_ahead = length + AHEAD_EVERY_SECONDS
        sound = np.concatenate(self.catcher.recording)
        self.ahead = self.helper.submit(self._write_and_tell, sound, False)

    def _write_and_tell(self, sound, you_paused):
        words = self.writer.write_down(sound)
        if self.on_first_words and words:
            if self.on_first_words(words, you_paused):
                self.whole_request = words
            elif you_paused and self.on_pause:
                self.on_pause()
            self.keep_hearing = self.is_worth_hearing(words)
        return words

    def _new_sentence(self):
        self.early = None          # (the length of the sound, its words), written while we wait
        self.ahead = None          # the same, but while you are still talking
        self.next_ahead = FIRST_AHEAD_SECONDS
        self.keep_hearing = True
        self.whole_request = ""

    def _show_hearing(self, block):
        if self.catcher.recording:
            status.set_state("hearing")
        else:
            status.change_state("hearing", self.rest_state)
        if self.catcher.limit:
            status.tell("level", str(min(1.0, loudness(block) / self.catcher.limit / 4)))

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
                        raise MicrophoneError(DEAD_MIC_HELP)
                    too_quiet = blocks_heard == blocks_in(HINT_SECONDS)
                    silent = not self.catcher.recording and not self.teacher_is_watching()
                    if too_quiet and silent:
                        status.note(f"I hear no speech from {self.microphone_name()}. "
                                    "Speak closer to the Mac, or type your words.")

                    result = use_block(block)
                    if result is not None:
                        return result
        except queue.Empty:
            raise MicrophoneError("The microphone stopped sending sound. Was it unplugged?")
        except (ValueError, sounddevice.PortAudioError) as error:
            raise MicrophoneError(f"I cannot use the microphone. ({error})")

    def write_down(self, samples):
        if self.writer:
            early, self.early = self.early, None
            silence = blocks_in(self.silence_seconds - EARLY_SECONDS) * BLOCK_SIZE
            if early and len(samples) - early[0] <= silence:  # you said nothing more
                return early[1].result()
            return self.helper.submit(self.writer.write_down, samples).result()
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
