import pytest

from desk_mentor.errors import MentorError
from desk_mentor.settings import DEFAULTS, PROJECT_FOLDER, load_settings


def load(tmp_path, text):
    file = tmp_path / "settings.toml"
    file.write_text(text, encoding="utf-8")
    return load_settings(file)


def test_the_real_file_has_every_setting_and_no_unknown_ones():
    import tomllib
    real = tomllib.loads((PROJECT_FOLDER / "settings.toml").read_text(encoding="utf-8"))
    assert {part: set(values) for part, values in real.items()} == {
        part: set(values) for part, values in DEFAULTS.items()}


def test_a_missing_line_gets_its_default(tmp_path):
    settings = load(tmp_path, "[voice]\nkokoro_speed = 1")
    assert settings["voice"]["kokoro_speed"] == 1
    assert settings["voice"]["engine"] == "kokoro" and settings["hands"]["ask_before"] == "risky"


@pytest.mark.parametrize("text, words", [
    ("[ears]\nsilence_seconds = 0,9", "line 2"),
    ("[hands", "settings.toml"),
    ('[voice]\nkokoro_speed = "fast"', "kokoro_speed under .voice. must be a number"),
    ("[eyes]\nmax_side = 0", "more than 0"),
    ("[gemini]\nbackup_models = 'x'", "must be a list")])
def test_a_mistake_is_explained(tmp_path, text, words):
    with pytest.raises(MentorError, match=words):
        load(tmp_path, text)
