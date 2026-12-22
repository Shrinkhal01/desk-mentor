import io
import wave

import numpy as np

import desk_mentor.ears as ears_file
from desk_mentor.ears import (BLOCK_SIZE, SAMPLE_RATE, Ears, SpeechCatcher, blocks_in, draw_bar,
                              make_wav)
from tests.fakes import FakeGemini, spoken

SETTINGS = {"engine": "gemini", "gemini_model": "m", "silence_seconds": 1.0, "microphone": ""}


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


def test_a_quiet_voice_is_heard():
    assert len(feed(SpeechCatcher(1.0), sound(1, 20) + sound(1, 180) + sound(1.5, 20))) == 1


def test_the_bar_passes_half_only_for_speech():
    assert draw_bar(99, 100).count("#") < 10
    assert "I hear you" in draw_bar(150, 100) and draw_bar(150, 100).count("#") > 10
    assert draw_bar(99999, 100).count("#") == 20


def test_typed_words_are_used_while_listening(monkeypatch):
    ears = Ears(FakeGemini([]), SETTINGS)
    typed = ["", "", "q"]
    monkeypatch.setattr(ears_file, "read_typed_line", lambda: typed.pop(0))

    def fake_microphone(use_block):
        while True:
            result = use_block(np.zeros(BLOCK_SIZE, dtype=np.int16))
            if result is not None:
                return result

    monkeypatch.setattr(ears, "_run_microphone", fake_microphone)
    assert ears.listen() == "q"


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


def test_noise_is_not_speech():
    from desk_mentor.hearing import VoiceDetector
    random = np.random.default_rng(3)
    detector = VoiceDetector()
    noise = random.normal(0, 900, 24000).astype(np.int16)
    knocks = np.zeros(24000)
    for start in (3000, 8000, 12000):
        knocks[start:start + 400] = random.normal(0, 9000, 400) * np.exp(-np.arange(400) / 60)
    assert not detector.is_voice(noise) and not detector.is_voice(knocks.astype(np.int16))


def test_noise_is_never_sent_to_gemini(monkeypatch):
    gemini = FakeGemini([spoken("hello")])
    ears = Ears(gemini, SETTINGS)
    sounds = [np.zeros(1600, dtype=np.int16), np.ones(1600, dtype=np.int16)]
    monkeypatch.setattr(ears, "_run_microphone", lambda _: sounds.pop(0))
    monkeypatch.setattr(ears.detector, "is_voice", lambda samples: samples.any())
    assert ears.listen() == "hello" and len(gemini.questions) == 1


def test_paused_means_no_microphone(monkeypatch):
    from desk_mentor import ears as ears_file
    from desk_mentor import status
    ears = Ears(FakeGemini([]), SETTINGS)
    typed = [None, None, "hello"]
    monkeypatch.setattr(ears_file, "read_typed_line", lambda: typed.pop(0))
    monkeypatch.setattr(ears, "_run_microphone", lambda _: 1 / 0)  # it must not be used
    status.paused.set()
    try:
        assert ears.listen() == "hello"
    finally:
        status.paused.clear()
