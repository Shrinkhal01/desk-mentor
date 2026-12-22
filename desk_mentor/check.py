"""./start --check tests each part alone, so you know exactly which one is broken."""

import io

from PIL import Image, ImageDraw

from . import hearing
from .claude_brain import ClaudeBrain
from .ears import Ears
from .errors import MentorError, ToolError
from .eyes import Eyes, Photo
from .gemini import Gemini
from .gemini_brain import GeminiBrain
from .gemini_worker import GeminiWorker
from .hands import Hands
from .notes import Notes
from .settings import find_gemini_key, load_guide, load_hands_guide, load_teacher_guide
from .voice import Voice
from .watcher import CHECK, read_answer

HANDS_QUESTION = (
    "This is a test. Do not click or type. Use your tool to take one new picture of the screen. "
    "If that works, answer SEEN: and the name of the app in front. "
    "If not, answer FAILED: and the exact error.")

GOOD_CODE = """int search(int[] a, int x) {
    int low = 0;
    int high = a.length - 1;
    while (low <= high) {
        int mid = low + (high - low) / 2;
        if (a[mid] == x) return mid;
        if (a[mid] < x) low = mid + 1;
        else high = mid - 1;
    }
    return -1;
}"""
BAD_CODE = GOOD_CODE.replace("a.length - 1", "a.length")


def draw_code(eyes, code):
    photo = Image.new("RGB", (1600, 1000), "white")
    ImageDraw.Draw(photo).text((80, 80), code, fill="black", font_size=28)
    file = io.BytesIO()
    photo.save(file, "JPEG", quality=95)
    return eyes.encode(Photo(file.getvalue()))


def check_teacher(brain, eyes):
    """The teacher must notice a real mistake, and stay quiet when the code is right."""
    try:
        brain.think("I am writing binary search in Java. The array is sorted.", None)
        answer = brain.check(CHECK, draw_code(eyes, GOOD_CODE))
        if "STOP:" in answer:
            raise MentorError(f"It complained about correct code. It said: {answer}")
        hint = brain.check(CHECK, draw_code(eyes, BAD_CODE))
        if "STOP:" not in hint:
            raise MentorError(f"It missed the mistake in line 3. It said: {hint}")
        return f"found the mistake: {read_answer(hint)}"
    finally:
        brain.close()


def check_voice(gemini, settings):
    voice = Voice(gemini, settings)
    voice.say("Hello! Look at line 2. If i <= n, which cell do you read last?")
    if voice.engine != settings["engine"]:
        raise MentorError(f"The {settings['engine']} voice does not work. See the line above.")
    return f"used the {voice.engine} voice. Did you hear it?"


def check_ears(gemini, settings):
    ears = Ears(gemini, settings["ears"])
    print(f"  Microphone: {ears.microphone_name()}")
    print("  Stay quiet for one second...")
    ears.learn_the_room()
    print("  Now please say: testing one two three")
    return f'heard "{ears.write_down(ears.record()) or "nothing clear"}"'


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
        brain_settings["claude_model"], load_guide(), brain_settings["claude_billing"],
        effort=brain_settings["claude_effort"])))

    eyes = Eyes(settings["eyes"])
    test("TEACHER Claude (finds a planted mistake)", lambda: check_teacher(
        ClaudeBrain(brain_settings["claude_model"], load_teacher_guide(),
                    brain_settings["claude_billing"],
                    effort=brain_settings["claude_effort"]), eyes))

    def test_hands(make_brain):
        """Let the AI look at the screen by itself. It must not click."""
        hands = Hands(settings["hands"])
        brain = make_brain(hands)
        try:
            hands.start()
            hands.ready()
            answer = brain.think(HANDS_QUESTION, None)
            if not answer.startswith("SEEN"):
                raise MentorError(answer)
            return answer
        finally:
            brain.close()
            hands.close()

    test("HANDS Claude (looks only, no clicks)", lambda: test_hands(
        lambda hands: ClaudeBrain(brain_settings["claude_model"], load_hands_guide(),
                                  brain_settings["claude_billing"], hands,
                                  brain_settings["claude_effort"])))

    if settings["voice"]["engine"] != "gemini":
        test("VOICE", lambda: check_voice(None, settings["voice"]))

    def test_notes():
        try:
            return Notes().check()
        except ToolError as error:
            raise MentorError(str(error))

    test("NOTES (macOS may ask you to allow it)", test_notes)

    if hearing.is_downloaded():
        test("EARS (on this Mac)", lambda: check_ears(None, settings))

    keys = []

    def test_key():
        keys.append(find_gemini_key())
        return "found your Gemini key"

    if test("GEMINI KEY", test_key):
        gemini = Gemini(keys[0], settings["gemini"]["backup_models"])
        test("BRAIN Gemini", lambda: ask(
            GeminiBrain(gemini, brain_settings["gemini_model"], load_guide())))

        test("TEACHER Gemini (finds a planted mistake)", lambda: check_teacher(
            GeminiBrain(gemini, brain_settings["gemini_model"], load_teacher_guide()), eyes))
        test("HANDS Gemini (looks only, no clicks)", lambda: test_hands(
            lambda hands: GeminiWorker(gemini, brain_settings["gemini_model"],
                                       load_hands_guide(), hands)))

        if settings["voice"]["engine"] == "gemini":
            test("VOICE", lambda: check_voice(gemini, settings["voice"]))

        if not hearing.is_downloaded():
            test("EARS (Gemini writes down your words)", lambda: check_ears(gemini, settings))

    passed = sum(results)
    print(f"\n{passed} of {len(results)} parts work.")
    return 0 if passed == len(results) else 1
