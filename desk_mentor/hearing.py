"""HEARING: turns speech into text on your Mac. It is free, private and has no daily limit.

Two small models do the work:
- Silero hears if a sound is a voice at all. So noise in the room is ignored.
- Whisper writes down the words. You get it once with ./start --get-ears
"""

import re

import numpy as np

from . import download
from .errors import MentorError
from .settings import PROJECT_FOLDER

NAME = "sherpa-onnx-whisper-base.en"
ADDRESS = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{NAME}.tar.bz2"
CHECKSUM = "475bc7052ce299c007f6d5d5407ba8601f819a2867f6eecee510ed17df581542"
FILES = ["base.en-encoder.int8.onnx", "base.en-decoder.int8.onnx", "base.en-tokens.txt"]
VOICE_DETECTOR = PROJECT_FOLDER / "assets" / "silero_vad.onnx"

SAMPLE_RATE = 16000
SHORTEST_VOICE_SECONDS = 0.25
SOUND_NOTES = re.compile(r"[(\[*][^)\]*]*[)\]*]")  # Whisper writes (music) for sounds


# Whisper learned from videos, so it writes these for a breath or a noise.
INVENTED = {"", "you", "thanks for watching", "thank you for watching", "um", "uh", "hmm", "mm"}


class Spoken(str):
    """Words that you said. They may be misheard, but typed words are always exact."""


def folder():
    return download.MODELS / NAME


def is_downloaded():
    return all((folder() / file).exists() for file in FILES)


def get():
    if is_downloaded():
        try:
            Writer()
            print("The ears are already here.")
            return
        except MentorError:
            print("The files are broken, so I get them again.")
    download.get_package(ADDRESS, CHECKSUM, NAME, FILES, "210 MB")
    print("Done. From now on, your speech is written down on this Mac.")


def as_numbers(samples):
    return samples.astype(np.float32) / 32768


class VoiceDetector:
    def __init__(self):
        import sherpa_onnx
        settings = sherpa_onnx.VadModelConfig()
        settings.silero_vad.model = str(VOICE_DETECTOR)
        settings.silero_vad.min_speech_duration = SHORTEST_VOICE_SECONDS
        settings.sample_rate = SAMPLE_RATE
        self.window = settings.silero_vad.window_size
        self.detector = sherpa_onnx.VoiceActivityDetector(settings, buffer_size_in_seconds=70)

    def is_voice(self, samples):
        sound = as_numbers(samples)
        self.detector.reset()
        for start in range(0, len(sound) - self.window, self.window):
            self.detector.accept_waveform(sound[start:start + self.window])
        self.detector.flush()
        return not self.detector.empty()


class Writer:
    """Writes down what you say."""

    def __init__(self):
        import sherpa_onnx
        encoder, decoder, tokens = (str(folder() / file) for file in FILES)
        try:
            self.whisper = sherpa_onnx.OfflineRecognizer.from_whisper(
                encoder=encoder, decoder=decoder, tokens=tokens, num_threads=4)
        except (RuntimeError, ValueError):
            raise MentorError("The speech model on this Mac is broken. "
                              "Get it again with: ./start --get-ears")

    def write_down(self, samples):
        stream = self.whisper.create_stream()
        stream.accept_waveform(SAMPLE_RATE, as_numbers(samples))
        self.whisper.decode_stream(stream)
        words = SOUND_NOTES.sub("", stream.result.text).strip()
        plain = re.sub(r"[^\w ]", "", words.lower()).strip()
        return "" if plain in INVENTED else words
