"""./start --check tests each part alone, so you know exactly which one is broken."""

from .claude_brain import ClaudeBrain
from .ears import Ears
from .errors import MentorError
from .eyes import Eyes
from .gemini import Gemini
from .gemini_brain import GeminiBrain
from .settings import find_gemini_key, load_guide
from .voice import Voice


def run_check(settings):
    """Return 0 if everything works and 1 if something does not."""
    results = []

    def test(name, action):
        print(f"\n{name}...")
        try:
            details = action()
            print(f"  OK    {details}")
            results.append(True)
            return True
        except MentorError as error:
            print(f"  FAIL  {error}")
            results.append(False)
            return False

    pictures = []

    def test_eyes():
        pictures.append(Eyes(settings["eyes"]).look())
        return "took a picture of your screen"

    def ask(brain):
        try:
            question = "This is a test. In one short sentence, say what you see on my screen."
            return brain.think(question, pictures[0] if pictures else None)
        finally:
            brain.close()

    test("EYES", test_eyes)

    brain_settings = settings["brain"]
    test("BRAIN Claude", lambda: ask(ClaudeBrain(
        brain_settings["claude_model"], load_guide(), brain_settings["claude_billing"])))

    keys = []

    def test_key():
        keys.append(find_gemini_key())
        return "found your Gemini key"

    if test("GEMINI KEY", test_key):
        gemini = Gemini(keys[0], settings["gemini"]["backup_model"])
        test("BRAIN Gemini", lambda: ask(
            GeminiBrain(gemini, brain_settings["gemini_model"], load_guide())))

        voice = Voice(gemini, settings["voice"])

        def test_voice():
            voice.say("Hello! Can you hear me?")
            return f"used the {voice.engine} voice. Did you hear it?"

        test("VOICE", test_voice)

        ears = Ears(gemini, settings["ears"])

        def test_ears():
            print(f"  Microphone: {ears.microphone_name()}")
            print("  Stay quiet for one second...")
            ears.learn_the_room()
            print("  Now please say: testing one two three")
            return f'heard "{ears.write_down(ears.record()) or "nothing clear"}"'

        test("EARS", test_ears)

    passed = sum(results)
    print(f"\n{passed} of {len(results)} parts work.")
    return 0 if passed == len(results) else 1
