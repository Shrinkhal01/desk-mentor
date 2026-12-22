from desk_mentor import __version__
from desk_mentor.settings import PROJECT_FOLDER


def test_the_changelog_starts_with_this_version():
    changelog = (PROJECT_FOLDER / "CHANGELOG.md").read_text(encoding="utf-8")
    newest = changelog.split("\n## [", 1)[1].split("]", 1)[0]
    assert newest == __version__


def test_every_link_to_a_file_works():
    import re
    for page in [PROJECT_FOLDER / "README.md", *(PROJECT_FOLDER / "docs").glob("*.md")]:
        text = page.read_text(encoding="utf-8")
        links = re.findall(r"\]\(([^)#]+)|(?:src|href)=\"([^\"]+)\"", text)
        for link in (first or second for first, second in links):
            assert link.startswith("https://") or (page.parent / link).exists(), (page.name, link)
