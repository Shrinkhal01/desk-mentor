"""KOKORO: a natural voice that runs on your Mac. No internet, no key and no daily limit.

Model: Kokoro-82M (Apache 2.0). It runs with the sherpa-onnx package.
"""

import hashlib
import re
import sqlite3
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
WORDS_FILE = "words.db"   # it is made last, so when it is there, everything is there
OLD_WORDS_FILE = "words.txt"
ONE_WORD_FILE = "one-word.txt"
HISSING = "szʃʒʧʤ"        # after these sounds, the ending is a whole syllable: box, boxes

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
    if sounds[-1] in HISSING:
        return sounds + "ᵻz"
    if sounds[-1] in "ptkfθ":
        return sounds + "s"
    return sounds + "z"


class Words:
    """A dictionary on the disk: word -> its sounds.

    It has 178,000 words. In memory they would need more than 100 MB, and we use only a few.
    """

    def __init__(self, file):
        self.data = sqlite3.connect(file, check_same_thread=False)

    def __contains__(self, word):
        return self.sounds(word) is not None

    def sounds(self, word):
        word = word.lower()
        known = CODE_SOUNDS.get(word) or self._find(word)
        if known:
            return known
        for ending in ("'s", "es", "s"):
            base = word.removesuffix(ending)
            if base == word or len(base) < 2:
                continue
            sounds = CODE_SOUNDS.get(base) or self._find(base)
            if sounds and (ending != "es" or sounds[-1] in HISSING):
                return add_ending(sounds)
        return None

    def _find(self, word):
        row = self.data.execute("SELECT sounds FROM words WHERE word = ?", (word,)).fetchone()
        return row[0] if row else None


def make_words_file():
    """Turn the word list of the voice into a small database. This happens only once."""
    unfinished = FOLDER / "words.part"
    unfinished.unlink(missing_ok=True)
    data = sqlite3.connect(unfinished)
    data.execute("CREATE TABLE words (word TEXT PRIMARY KEY, sounds TEXT) WITHOUT ROWID")
    with open(FOLDER / "lexicon-us-en.txt", encoding="utf-8") as lines:
        pairs = (line.strip().split(" ", 1) for line in lines if " " in line.strip())
        rows = ((word, sounds.replace(" ", "")) for word, sounds in pairs)
        data.executemany("INSERT OR IGNORE INTO words VALUES (?, ?)", rows)
    data.commit()
    data.close()
    # The voice engine wants a word list too, but it does not need it. So it gets one word.
    (FOLDER / ONE_WORD_FILE).write_text("kokoro k ˈ O k ə ɹ O\n", encoding="utf-8")
    unfinished.rename(FOLDER / WORDS_FILE)
    (FOLDER / OLD_WORDS_FILE).unlink(missing_ok=True)


def is_downloaded():
    if (FOLDER / WORDS_FILE).exists():
        return True
    if (FOLDER / OLD_WORDS_FILE).exists():  # from an older version of desk-mentor
        make_words_file()
        return True
    return False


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
    make_words_file()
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
        self.words = Words(FOLDER / WORDS_FILE)
        kokoro = sherpa_onnx.OfflineTtsKokoroModelConfig(
            model=str(FOLDER / "model.onnx"), voices=str(FOLDER / "voices.bin"),
            tokens=str(FOLDER / "tokens.txt"), lexicon=str(FOLDER / ONE_WORD_FILE))
        model = sherpa_onnx.OfflineTtsModelConfig(kokoro=kokoro, num_threads=4)
        self.engine = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=model))
        self.how = sherpa_onnx.GenerationConfig()
        self.how.sid = self.number
        self.how.speed = speed

    def make_sound(self, sentence):
        """Return the sound and its speed (samples per second)."""
        words = make_speakable(sentence, self.words)
        sounds = self.write_sounds(words)
        self.how.phoneme_codepoints = [[ord(sign) for sign in sounds]]
        audio = self.engine.generate(words, self.how)
        if len(audio.samples) == 0:
            raise MentorError("Kokoro made no sound.")
        return np.array(audio.samples, dtype=np.float32), audio.sample_rate

    def write_sounds(self, text):
        """Look at line two. -> lˈʊk æt lˈIn tˈu."""
        result = []
        for piece in re.findall(r"[A-Za-z']+|[.,?!;:]", text):
            if piece in ".,?!;:":
                result.append(piece)
            else:
                result.append(" " + (self.words.sounds(piece) or ""))
        return "".join(result).strip()
