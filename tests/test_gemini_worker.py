import json
import time
from types import SimpleNamespace

import pytest

from desk_mentor import hands as hands_file
from desk_mentor import tools
from desk_mentor.gemini_worker import MOST_ROUNDS, GeminiWorker, forget_old_pictures
from desk_mentor.hands import Hands
from desk_mentor.tools import TOOLS, to_deskdive
from tests.fakes import FakeGemini, spoken


def call(name, **details):
    return {"type": "function_call", "id": f"id-{name}", "name": name, "arguments": details}


@pytest.fixture
def work(desk, monkeypatch):
    """Returns a function: give it Gemini's answers, and it runs one task."""
    monkeypatch.setattr(tools, "APP_OPENS_SECONDS", 0)
    monkeypatch.setattr(tools, "SCREEN_CHANGES_SECONDS", 0)
    desk.write_text("ready standard")
    workers = []

    def run(answers):
        gemini = FakeGemini(answers)
        worker = GeminiWorker(gemini, "m", "guide", Hands({"ask_before": "risky"}))
        workers.append(worker)
        reply = worker.think("make a shopping list", None)
        log = desk.parent / "state.log"
        done = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        return reply, done, gemini, worker

    yield run
    for worker in workers:
        worker.close()


def test_opens_the_app_and_does_the_whole_task(work):
    thought = {"type": "thought", "signature": "S"}
    reply, done, gemini, worker = work([
        [thought, call("open_app", app="Notes")],
        [call("press_keys", keys=["cmd", "n"])],
        [call("type_text", text="Milk, eggs")],
        spoken("Your list is in Notes."),
    ])
    assert reply == "Your list is in Notes."
    assert done[0]["update"]["semantic_action"]["target"] == "Notes"
    assert done[1] == {"action": {"key": {"chord": ["cmd", "n"]}}}
    assert done[2] == {"action": {"text": "Milk, eggs"}}
    assert worker.actions_done == 3
    second = gemini.questions[1]["steps"]
    assert thought in second  # Gemini needs its own notes back, unchanged
    assert second[-1]["type"] == "function_result" and second[-1]["call_id"] == "id-open_app"
    assert second[-1]["result"][1]["type"] == "image"


def test_a_failed_action_is_reported_to_gemini(work):
    reply, _, gemini, _ = work([
        [call("open_app", app="Missing App")], [call("fly")], [call("wait", seconds="soon")],
        spoken("I could not find it.")])
    results = [step["result"][0]["text"] for step in gemini.questions[-1]["steps"]
               if step["type"] == "function_result"]
    assert "no such app" in results[0]
    assert "Wrong tool" in results[1] and "Wrong tool" in results[2]


def test_touching_the_mouse_stops_the_work_at_once(work):
    reply, done, gemini, worker = work([
        [call("type_text", text="touch the mouse"), call("type_text", text="more")]])
    assert "you used the mouse" in reply and "continue" in reply
    assert len(done) == 1 and len(gemini.questions) == 1  # no second question, so no waiting


def test_only_the_last_action_of_a_round_takes_a_picture(work):
    _, done, gemini, _ = work([
        [call("click", x=1, y=1), call("type_text", text="milk")], spoken("Done.")])
    first, second = results_of(gemini)
    assert len(done) == 2 and len(first) == 1 and second[1]["type"] == "image"


def test_it_does_not_work_forever(work):
    reply, done, _, _ = work([[call("click", x=1, y=1)]] * MOST_ROUNDS)
    assert "many steps" in reply and len(done) == MOST_ROUNDS


def test_the_next_task_remembers_words_but_not_clicks(work):
    _, _, gemini, worker = work([[call("click", x=1, y=1)], spoken("Done.")])
    gemini.answers.append(spoken("Sure."))
    worker.think("now add bread", None)
    steps = gemini.questions[-1]["steps"]
    assert [step["type"] for step in steps] == ["user_input", "model_output", "user_input"]


def test_only_the_newest_pictures_are_kept():
    def step():
        return {"type": "function_result", "result": [{"type": "text"}, {"type": "image"}]}

    steps = [step() for _ in range(5)]
    forget_old_pictures(steps)
    assert [len(item["result"]) for item in steps] == [1, 1, 1, 1, 2]


def test_places_are_translated_and_kept_on_the_screen():
    point = to_deskdive("click", {"x": 250, "y": 5000})["action"]["click"]["target"]["point"]
    assert point == {"x": 0.25, "y": 1.0}


def test_every_tool_can_be_translated():
    examples = {"string": "https://a.b", "integer": 1, "array": ["a"]}
    for item in TOOLS:
        if item["name"] in ("look", "wait", "write_note", "change_note"):
            continue
        fields = item["parameters"]["properties"]
        assert to_deskdive(item["name"], {key: examples[value["type"]]
                                          for key, value in fields.items()})


def results_of(gemini):
    return [step["result"] for step in gemini.questions[-1]["steps"]
            if step["type"] == "function_result"]


def test_it_waits_for_your_ok_and_then_goes_on(work, desk, monkeypatch):
    news = []
    clock = SimpleNamespace(monotonic=time.monotonic,
                            sleep=lambda _: desk.write_text("ready standard"))  # you click
    monkeypatch.setattr(hands_file, "time", clock)
    monkeypatch.setattr(hands_file.news, "listeners", [lambda *item: news.append(item)])
    reply, done, _, _ = work([[call("type_text", text="needs ok")],
                              [call("type_text", text="more")], spoken("Done.")])
    assert reply == "Done." and len(done) == 2
    still = [text for kind, text in news if kind == "freeze"]
    assert still == ["", ""]  # nothing of ours moves in both steps (without the app: only the end)


def test_a_closed_card_is_explained_and_you_can_continue(work, desk, monkeypatch):
    clock = SimpleNamespace(monotonic=time.monotonic, sleep=lambda _: desk.write_text("paused standard"))
    monkeypatch.setattr(hands_file, "time", clock)
    reply, done, gemini, worker = work([
        [call("type_text", text="needs ok"), call("type_text", text="more")]])
    assert "10 seconds" in reply and "Say continue" in reply
    assert len(done) == 1 and len(gemini.questions) == 1

    desk.write_text("ready standard")  # the session does this when you say continue
    gemini.answers.append(spoken("Finished."))
    said = []
    assert worker.think("Continue.", None, said.append) == "Finished."


def test_you_hear_about_the_card_at_once(work, desk, monkeypatch):
    clock = SimpleNamespace(monotonic=time.monotonic, sleep=lambda _: desk.write_text("ready standard"))
    monkeypatch.setattr(hands_file, "time", clock)
    _, _, gemini, worker = work([spoken("Hello.")])
    gemini.answers += [[call("type_text", text="needs ok")], spoken("All done.")]
    said = []
    worker.think("write it", None, said.append)
    assert "click Confirm" in said[0] and said[-1].strip() == "All done."


def test_after_a_failed_action_gemini_sees_the_screen(work):
    _, _, gemini, _ = work([[call("open_app", app="Missing App")], spoken("No.")])
    words, picture = results_of(gemini)[0]
    assert "half done" in words["text"] and picture["type"] == "image"


def test_a_hand_on_the_mouse_does_not_cancel_the_request(work, desk, monkeypatch):
    """From the log of 22 December: "open notes" failed twice, before anything was done."""
    monkeypatch.setattr(hands_file, "HAND_CHECK_SECONDS", 0)
    (desk.parent / "state.hand").write_text("3")
    reply, _, _, _ = work([spoken("Notes is open.")])
    assert reply == "Notes is open."


def test_a_hand_that_never_stops_gets_a_clear_message(work, desk, monkeypatch):
    monkeypatch.setattr(hands_file, "HAND_CHECK_SECONDS", 0)
    monkeypatch.setattr(hands_file, "LET_GO_SECONDS", 0.2)
    (desk.parent / "state.hand").write_text("9999")
    reply, done, gemini, _ = work([spoken("Never asked.")])
    assert "let go of the mouse" in reply and not done and not gemini.questions


@pytest.mark.parametrize("cause, words", [
    ("physical_takeover", "you used the mouse"), ("monitor_lost", "Move the mouse"),
    ("no_progress", "nothing changed")])
def test_it_says_the_real_reason_for_a_pause(work, desk, cause, words):
    (desk.parent / "state.cause").write_text(cause)
    reply, _, _, _ = work([[call("type_text", text="touch the mouse")]])
    assert words in reply


def test_a_finished_note_needs_no_second_question(work, tmp_path, monkeypatch):
    from desk_mentor.notes import Notes
    monkeypatch.setattr(Notes, "write", lambda self, *_: "The note is open.")
    note = {"title": "Shopping", "lines": ["milk"], "style": "bullets"}
    reply, _, gemini, _ = work([[call("write_note", **note, nothing_left=True)]])
    assert reply == "Done. Your note Shopping is in Notes." and len(gemini.questions) == 1
    reply, _, gemini, _ = work([[call("write_note", **note, nothing_left=False)], spoken("Both.")])
    assert reply == "Both." and len(gemini.questions) == 2
    reply, _, gemini, _ = work([[call("write_note", title="x", nothing_left=True)], spoken("No.")])
    assert reply == "No."  # it failed, so the AI must know


def test_the_first_picture_can_be_ready_before_you_finish(work):
    _, _, gemini, worker = work([spoken("Hi.")])
    worker.look_early()
    first = worker.early
    gemini.answers.append(spoken("Yes."))
    worker.hands.state = lambda: 1 / 0  # it must not be asked again
    assert first and worker.think("hello", None) == "Yes."
