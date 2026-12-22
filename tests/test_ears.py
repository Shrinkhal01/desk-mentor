import io
import wave

import numpy as np

from desk_mentor.ears import BLOCK_SIZE, SAMPLE_RATE, Ears, SpeechCatcher, blocks_in, make_wav
from tests.fakes import FakeGemini, spoken

SETTINGS = {"gemini_model": "m", "silence_seconds": 1.0, "microphone": ""}


def sound(seconds, level):
    """Blocks of noise with about this loudness."""
    random = np.random.default_rng(0)
    return [random.normal(0, level, BLOCK_SIZE).astype(np.int16)
            for _ in range(blocks_in(seconds))]


def feed(catcher, blocks):
    return [found for found in map(catcher.add, blocks) if found is not None]


def test_catches_speech_and_stops_after_silence():
    found = feed(SpeechCatcher(1.0), sound(1, 20) + sound(2, 2000) + sound(1.5, 20))
    assert len(found) == 1
    assert 2.9 < len(found[0]) / SAMPLE_RATE < 3.6


def test_a_short_pause_does_not_cut_the_sentence():
    blocks = sound(1, 20) + sound(1, 2000) + sound(0.6, 20) + sound(1, 2000) + sound(1.5, 20)
    assert len(feed(SpeechCatcher(1.0), blocks)) == 1


def test_ignores_a_quiet_room_and_a_short_click():
    blocks = sound(5, 20) + sound(0.1, 5000) + sound(3, 20)
    assert feed(SpeechCatcher(1.0), blocks) == []


def test_answering_at_once_works_on_the_second_turn():
    catcher = SpeechCatcher(1.0)
    feed(catcher, sound(1, 20) + sound(1, 2000) + sound(1.5, 20))
    catcher.forget_sound()
    assert len(feed(catcher, sound(1, 2000) + sound(1.5, 20))) == 1


def test_talking_from_the_very_first_moment_still_works():
    assert len(feed(SpeechCatcher(1.0), sound(2, 3000) + sound(1.5, 20))) == 1


def test_noise_that_never_stops_makes_it_learn_the_room_again():
    catcher = SpeechCatcher(1.0)
    feed(catcher, sound(1, 20) + sound(61, 400))
    assert catcher.limit is None or catcher.limit > 1000
    assert feed(catcher, sound(10, 400)) == []


def test_wav_is_correct():
    with wave.open(io.BytesIO(make_wav(np.zeros(1600, dtype=np.int16)))) as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getnframes()) == (16000, 1, 1600)


def test_uses_a_thinking_level_the_model_accepts():
    gemini = FakeGemini([spoken("hello")])
    Ears(gemini, SETTINGS).write_down(np.zeros(1600, dtype=np.int16))
    assert gemini.questions[0]["generation"] == {"thinking_level": "low"}


def test_unclear_sound_gives_no_words():
    ears = Ears(FakeGemini([spoken("[Nothing]"), spoken("open my notes")]), SETTINGS)
    samples = np.zeros(1600, dtype=np.int16)
    assert ears.write_down(samples) == ""
    assert ears.write_down(samples) == "open my notes"
