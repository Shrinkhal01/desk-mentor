"""VOICE: shows the reply in Terminal and reads it aloud."""

import base64
import io
import re
import shutil
import subprocess
import time
import wave

import numpy as np

from .ears import read_typed_line
from .errors import MentorError
from .gemini import read_audio, text_part, user_step

TYPE_MARK = "TYPE:"


def split_reply(reply):
    """Separate the words to say from the lines the user must type."""
    to_say = []
    to_type = []
    for line in reply.splitlines():
        line = line.strip()
        if line.upper().startswith(TYPE_MARK):
            to_type.append(line[len(TYPE_MARK):].strip())
        elif line:
            to_say.append(line.lstrip("# "))  # remove heading marks, but keep words like C#

    speech = " ".join(to_say)
    speech = re.sub(r"[*`]", "", speech)  # signs that sound strange when read aloud
    if to_type:
        speech += " I have written what to type in the Terminal window."
    return speech.strip(), to_type


class Voice:
    def __init__(self, gemini, settings):
        self.gemini = gemini
        self.engine = settings["engine"]
        self.model = settings["gemini_model"]
        self.voice = settings["gemini_voice"]

    def say(self, speech):
        """Speak. Press Enter to skip it. Return the words you typed, if any.

        If the Gemini voice fails, the Mac's own voice takes over.
        """
        if not speech:
            return ""
        if self.engine == "gemini":
            try:
                return self._gemini_say(speech)
            except MentorError as error:
                print(f"  (Gemini voice failed, using the Mac voice from now on. {error})")
                self.engine = "mac"
        return self._mac_say(speech)

    def _gemini_say(self, speech):
        answer = self.gemini.ask(
            self.model, [user_step(text_part(speech))],
            generation={"speech_config": [{"voice": self.voice}]},
            response_format={"type": "audio", "mime_type": "audio/wav"})
        sound = read_audio(answer)
        if not sound:
            raise MentorError("Gemini sent no sound.")
        return play_wav(base64.b64decode(sound))

    def _mac_say(self, speech):
        if not shutil.which("say"):
            print("  (No voice on this computer. Please read the text.)")
            return ""
        # The text goes in through stdin, so text that starts with "-" is safe.
        speaker = subprocess.Popen(["say"], stdin=subprocess.PIPE, text=True)
        speaker.stdin.write(speech)
        speaker.stdin.close()
        try:
            return wait_or_skip(lambda: speaker.poll() is None)
        finally:
            speaker.kill()
            speaker.wait()


def wait_or_skip(is_speaking):
    """Wait until the speech ends, or until you press Enter."""
    while is_speaking():
        typed = read_typed_line()
        if typed is not None:
            return typed
        time.sleep(0.05)
    return ""


def play_wav(data):
    import sounddevice
    try:
        with wave.open(io.BytesIO(data)) as wav:
            rate = wav.getframerate()
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
        sounddevice.play(samples, rate)
        try:
            return wait_or_skip(lambda: sounddevice.get_stream().active)
        finally:
            sounddevice.stop()
    except (wave.Error, EOFError, ValueError, sounddevice.PortAudioError) as error:
        raise MentorError(f"I cannot play the sound. ({error})")
