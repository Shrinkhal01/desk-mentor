"""VOICE: shows the reply in Terminal and reads it aloud."""

import base64
import io
import queue
import re
import shutil
import subprocess
import threading
import time
import wave

import numpy as np

from . import audio, status
from .errors import MentorError
from .gemini import read_audio, text_part, user_step
from .keyboard import read_typed_line
from .kokoro_voice import KokoroVoice
from .speakable import say_signs

SPOKE_ALL = None        # nobody pressed Enter
LONGEST_PART = 80       # letters
EXTRA_PLAY_SECONDS = 2
NORMAL_WORDS = 175      # the Mac voice says about this many words in a minute


def clean_speech(part):
    """Remove signs that sound strange when read aloud, but keep words like C#."""
    return re.sub(r"\*\*|`", "", part.strip().lstrip("# ")).strip()


def cut_long(sentence):
    """Cut a long sentence at its commas. Short parts are ready sooner and need less memory."""
    parts = [""]
    for piece in re.split(r"(?<=[,;:]) +", sentence):
        if parts[-1] and len(parts[-1]) + len(piece) > LONGEST_PART:
            parts.append(piece)
        else:
            parts[-1] = f"{parts[-1]} {piece}".strip()
    return parts


def show_notification(text):
    """Show the hint in the corner of the screen, because Terminal may be hidden."""
    if not shutil.which("osascript"):
        return
    script = ["-e", "on run argv",
              "-e", 'display notification (item 1 of argv) with title "desk-mentor" '
                    'sound name "Ping"',
              "-e", "end run"]
    subprocess.run(["osascript", *script, f"Teacher: {text}"], capture_output=True, timeout=10)


class Voice:
    def __init__(self, gemini, settings):
        self.gemini = gemini
        self.engine = settings["engine"]
        self.model = settings["gemini_model"]
        self.voice = settings["gemini_voice"]
        self.speed = settings["kokoro_speed"]
        self.kokoro = None
        if self.engine == "kokoro":
            try:
                self.kokoro = KokoroVoice(settings["kokoro_voice"], self.speed)
            except MentorError as error:
                self._use_mac_voice("Kokoro", error)

    def _use_mac_voice(self, broken, error):
        status.note(f"({broken} voice does not work, so I use the Mac voice. {error})")
        self.engine = "mac"

    def say(self, speech):
        return self.say_sentences(re.split(r"(?<=[.?!]) +", speech) if speech else [])

    def say_sentences(self, sentences):
        """Say sentences one by one. The AI may still be writing the last ones.

        Press Enter to skip them. Return the words you typed, if any.
        If the chosen voice fails, the Mac's own voice takes over.
        """
        if self.engine == "kokoro":
            return self._kokoro_say(sentences)
        if self.engine == "gemini":  # one long text, because each request counts
            speech = " ".join(sentences)
            try:
                return self._gemini_say(speech) or ""
            except MentorError as error:
                self._use_mac_voice("Gemini", error)
                sentences = [speech]

        typed = SPOKE_ALL
        for sentence in sentences:
            if typed is SPOKE_ALL:  # after a skip, only show the other sentences
                typed = self._mac_say(sentence)
        return typed or ""

    def _kokoro_say(self, sentences):
        """Make the next sentence while you hear this one, so there is little waiting."""
        ready = queue.Queue()
        skipped = threading.Event()

        def make_sounds():
            try:
                for sentence in sentences:
                    for part in cut_long(sentence):
                        if skipped.is_set():
                            break
                        try:
                            sound = self.kokoro.make_sound(part)
                        except Exception as error:
                            sound = error
                        ready.put((part, sound))
                ready.put(None)  # that was the last one
            except Exception as error:  # the AI failed, not the voice
                ready.put(error)

        maker = threading.Thread(target=make_sounds, daemon=True)
        maker.start()
        while True:
            typed = wait_or_skip(ready.empty)
            if typed is SPOKE_ALL:
                item = ready.get()
                if item is None:
                    return ""
                if isinstance(item, Exception):
                    raise item
                typed = self._play_or_use_mac(*item)
            if typed is not SPOKE_ALL:
                skipped.set()
                maker.join()  # the other sentences are still shown
                return typed

    def _play_or_use_mac(self, sentence, sound):
        if not isinstance(sound, Exception):
            try:
                status.set_state("speaking")
                status.tell("saying", sentence)
                return play_sound(*sound)
            except MentorError as error:
                sound = error
        if self.engine != "mac":
            self._use_mac_voice("Kokoro", sound)
        return self._mac_say(sentence)

    def _gemini_say(self, speech):
        answer = self.gemini.ask(
            self.model, [user_step(text_part(speech))],
            generation={"speech_config": [{"voice": self.voice}]},
            response_format={"type": "audio", "mime_type": "audio/wav"})
        sound = read_audio(answer)
        if not sound:
            raise MentorError("Gemini sent no sound.")
        status.set_state("speaking")
        status.tell("saying", speech)
        return play_wav(base64.b64decode(sound))

    def _mac_say(self, speech):
        status.tell("saying", speech)
        if not shutil.which("say"):
            print("  (No voice on this computer. Please read the text.)")
            return SPOKE_ALL
        status.set_state("speaking")
        # The text goes in through stdin, so text that starts with "-" is safe.
        speaker = subprocess.Popen(["say", "-r", str(int(NORMAL_WORDS * self.speed))],
                                   stdin=subprocess.PIPE, text=True)
        speaker.stdin.write(say_signs(speech))
        speaker.stdin.close()
        try:
            return wait_or_skip(lambda: speaker.poll() is None)
        finally:
            speaker.kill()
            speaker.wait()


def wait_or_skip(is_busy):
    """Wait until it is ready. Return SPOKE_ALL, or the words you typed to skip it."""
    while is_busy():
        typed = read_typed_line()
        if typed is not None:
            return typed
        time.sleep(0.05)
    return SPOKE_ALL


def play_sound(samples, rate):
    """If it fails, headphones were perhaps unplugged. So look for the speakers and try again."""
    import sounddevice
    for last_try in (False, True):
        try:
            return play_once(sounddevice, samples, rate)
        except (ValueError, sounddevice.PortAudioError) as error:
            if last_try:
                raise MentorError(f"I cannot play the sound. ({error})")
            audio.restart()


def play_once(sounddevice, samples, rate):
    # A speaker that disappears never says that it is finished, so the clock decides too.
    end = time.monotonic() + len(samples) / rate + EXTRA_PLAY_SECONDS
    sounddevice.play(samples, rate)
    try:
        return wait_or_skip(
            lambda: sounddevice.get_stream().active and time.monotonic() < end)
    finally:
        sounddevice.stop()


def play_wav(data):
    try:
        with wave.open(io.BytesIO(data)) as wav:
            rate = wav.getframerate()
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
    except (wave.Error, EOFError) as error:
        raise MentorError(f"I cannot play the sound. ({error})")
    return play_sound(samples, rate)
