from desk_mentor import __version__
from desk_mentor.settings import PROJECT_FOLDER


def test_the_version_is_the_same_everywhere():
    changelog = (PROJECT_FOLDER / "CHANGELOG.md").read_text(encoding="utf-8")
    newest = changelog.split("\n## [", 1)[1].split("]", 1)[0]
    readme = (PROJECT_FOLDER / "README.md").read_text(encoding="utf-8")
    assert newest == __version__ and f"**Version {__version__}**" in readme
