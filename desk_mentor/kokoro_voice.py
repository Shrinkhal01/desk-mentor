"""KOKORO: a natural voice that runs on your Mac. No internet, no key and no daily limit.

Model: Kokoro-82M (Apache 2.0). It runs with the sherpa-onnx package.
"""

import hashlib
import tarfile

import numpy as np
import requests

from .errors import MentorError
from .settings import PROJECT_FOLDER
from .speakable import make_speakable

NAME = "kokoro-multi-lang-v1_0"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/{NAME}.tar.bz2"
CHECKSUM = "60703707bc05ccd48d60e1eb723f38b07d6e474795a0b6a588d7220400e0f7a4"
MODELS = PROJECT_FOLDER / "models"
FOLDER = MODELS / NAME
NEEDED_FILES = ["model.onnx", "voices.bin", "tokens.txt", "lexicon-us-en.txt", "LICENSE"]
WORDS_FILE = "words.txt"  # the voice's own words, plus our code words. It is made last.

VOICES = {  # name -> its number inside the model
    "af_heart": 3, "af_bella": 2, "af_nicole": 6, "am_michael": 16, "am_fenrir": 14,
    "am_onyx": 17, "bf_emma": 21, "bm_george": 26,
}

# How to say code words that the voice does not know. One sign is one sound.
CODE_SOUNDS = {
    "int": "ˈɪnt", "arr": "əɹˈA", "idx": "ˈɪndˌɛks", "str": "stɹˈɪŋ", "num": "nˈʌm",
    "curr": "kˈɜɹ", "ptr": "pˈYntəɹ", "tmp": "tˈɛmp", "cnt": "kˈWnt", "elif": "ˈɛlsˌɪf",
    "arg": "ˈɑɹɡ", "dict": "dˈɪkt", "struct": "stɹˈʌkt", "enum": "ˈinʌm", "tuple": "tˈʌpᵊl",
    "deque": "dˈɛk", "trie": "tɹˈI", "xor": "ˈɛksˌɔɹ", "iterator": "ˈɪɾəɹˌAɾəɹ",
    "heapify": "hˈipəfˌI", "memoize": "mˈɛmOˌIz", "memoized": "mˈɛmOˌIzd",
    "memoization": "mˌɛmOəzˈAʃən", "amortized": "ˈæməɹtˌIzd", "initialized": "ɪnˈɪʃəlˌIzd",
    "inorder": "ˈɪnˌɔɹdəɹ", "postorder": "pˈOstˌɔɹdəɹ", "kadane": "kədˈAn",
    "numpy": "nˈʌmpˌI", "pytorch": "pˈItˌɔɹʧ", "json": "ʤˈAsᵊn", "sudo": "sˈudˌu",
}


def add_ending(sounds):
    """Sounds of the word with an s: stack -> stacks, array -> arrays, index -> indexes"""
    if sounds[-1] in "szʃʒʧʤ":
        return sounds + "ᵻz"
    if sounds[-1] in "ptkfθ":
        return sounds + "s"
    return sounds + "z"


def is_downloaded():
    return (FOLDER / WORDS_FILE).exists()


def download():
    """Get the voice from the sherpa-onnx page on GitHub, and check that the file is right."""
    if is_downloaded():
        print("The Kokoro voice is already here.")
        return
    MODELS.mkdir(exist_ok=True)
    package = MODELS / "download.part"
    print("Getting the Kokoro voice (350 MB). This happens only once.")
    checksum = hashlib.sha256()
    try:
        with requests.get(URL, stream=True, timeout=60) as reply:
            reply.raise_for_status()
            total = int(reply.headers.get("Content-Length", 0))
            done = 0
            with open(package, "wb") as file:
                for piece in reply.iter_content(1024 * 1024):
                    file.write(piece)
                    checksum.update(piece)
                    done += len(piece)
                    if total:
                        print(f"\r  {done * 100 // total}%", end="", flush=True)
        print()
        if checksum.hexdigest() != CHECKSUM:
            raise MentorError("The downloaded file is broken. Please try again.")
        print("Unpacking...")
        unpack(package)
    except (requests.RequestException, OSError, tarfile.TarError) as error:
        raise MentorError(f"I could not get the voice. ({error})")
    finally:
        package.unlink(missing_ok=True)
    write_words()
    print("Done. The Kokoro voice is ready.")


def unpack(package):
    """Take out only the files we need."""
    FOLDER.mkdir(exist_ok=True)
    missing = {f"{NAME}/{name}": name for name in NEEDED_FILES}
    with tarfile.open(package) as archive:
        for item in archive:
            name = missing.pop(item.name.removeprefix("./"), None)
            if name:
                (FOLDER / name).write_bytes(archive.extractfile(item).read())
    if missing:
        raise MentorError("The voice package does not have all its files.")


def write_words():
    """Add our code words, and the missing -s forms, to the words of the voice."""
    lines = (FOLDER / "lexicon-us-en.txt").read_text(encoding="utf-8").splitlines()
    known = {line.split(" ", 1)[0] for line in lines}
    sounds_of = dict(line.split(" ", 1) for line in lines if " " in line)
    sounds_of = {word: sounds.replace(" ", "") for word, sounds in sounds_of.items()}
    sounds_of.update(CODE_SOUNDS)

    extra = {word: sounds for word, sounds in CODE_SOUNDS.items() if word not in known}
    for word, sounds in sounds_of.items():
        if not word.isalpha() or len(word) < 2 or word.endswith("s"):
            continue
        needs_es = sounds[-1] in "szʃʒʧʤ" and not word.endswith("e")  # box -> boxes
        for longer in (word + ("es" if needs_es else "s"), word + "'s"):
            if longer not in known:
                extra[longer] = add_ending(sounds)
    lines += [f"{word} {' '.join(sounds)}" for word, sounds in extra.items()]
    (FOLDER / WORDS_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")


class KokoroVoice:
    def __init__(self, name, speed=1.0):
        if name not in VOICES:
            raise MentorError(f"There is no voice {name}. Choose one of: {', '.join(VOICES)}")
        if not is_downloaded():
            raise MentorError("It is not on this Mac yet. Get it with: ./start --get-voice")
        try:
            import sherpa_onnx
        except ImportError:
            raise MentorError("The package sherpa-onnx is missing.")

        self.number = VOICES[name]
        self.speed = speed
        words = FOLDER / WORDS_FILE
        with open(words, encoding="utf-8") as file:
            self.known_words = {line.split(" ", 1)[0].strip() for line in file}
        kokoro = sherpa_onnx.OfflineTtsKokoroModelConfig(
            model=str(FOLDER / "model.onnx"), voices=str(FOLDER / "voices.bin"),
            tokens=str(FOLDER / "tokens.txt"), lexicon=str(words))
        model = sherpa_onnx.OfflineTtsModelConfig(kokoro=kokoro, num_threads=4)
        self.engine = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=model))

    def make_sound(self, sentence):
        """Return the sound and its speed (samples per second)."""
        words = make_speakable(sentence, self.known_words)
        audio = self.engine.generate(words, sid=self.number, speed=self.speed)
        if len(audio.samples) == 0:
            raise MentorError("Kokoro made no sound.")
        return np.array(audio.samples, dtype=np.float32), audio.sample_rate
