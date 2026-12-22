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
        [call("open_app", app="Missing App")], [call("fly")], [call("click", x=1)],
        spoken("I could not find it.")])
    results = [step["result"][0]["text"] for step in gemini.questions[-1]["steps"]
               if step["type"] == "function_result"]
    assert "no such app" in results[0]
    assert "Wrong tool" in results[1] and "Wrong tool" in results[2]


def test_touching_the_mouse_stops_the_work(work):
    reply, done, gemini, _ = work([
        [call("type_text", text="touch the mouse"), call("type_text", text="more")],
        spoken("I stopped after the title.")])
    assert reply == "I stopped after the title."
    assert len(done) == 1
    assert gemini.questions[-1]["generation"]["tool_choice"] == "none"
    results = [step for step in gemini.questions[-1]["steps"] if step["type"] == "function_result"]
    assert len(results) == 2  # every call gets an answer, or Gemini reports an error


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
    assert [len(item["result"]) for item in steps] == [1, 1, 1, 2, 2]


def test_places_are_translated_and_kept_on_the_screen():
    point = to_deskdive("click", {"x": 250, "y": 5000})["action"]["click"]["target"]["point"]
    assert point == {"x": 0.25, "y": 1.0}


def test_every_tool_can_be_translated():
    examples = {"string": "https://a.b", "integer": 1, "array": ["a"]}
    for item in TOOLS:
        if item["name"] in ("look", "wait"):
            continue
        fields = item["parameters"]["properties"]
        assert to_deskdive(item["name"], {key: examples[value["type"]]
                                          for key, value in fields.items()})


def results_of(gemini):
    return [step["result"] for step in gemini.questions[-1]["steps"]
            if step["type"] == "function_result"]


def test_it_waits_for_your_ok_and_then_goes_on(work, desk, monkeypatch):
    notes = []
    monkeypatch.setattr(hands_file.news, "note", notes.append)
    clock = SimpleNamespace(monotonic=time.monotonic,
                            sleep=lambda _: desk.write_text("ready standard"))  # you click
    monkeypatch.setattr(hands_file, "time", clock)
    reply, done, _, _ = work([[call("type_text", text="needs ok")],
                              [call("type_text", text="more")], spoken("Done.")])
    assert reply == "Done." and len(done) == 2
    assert any("Confirm" in note for note in notes)


def test_it_stops_when_you_do_not_answer_the_card(work, monkeypatch):
    monkeypatch.setattr(hands_file, "OK_SECONDS", 0.05)
    monkeypatch.setattr(hands_file, "OK_CHECK_SECONDS", 0.01)
    reply, done, gemini, worker = work([
        [call("type_text", text="needs ok"), call("type_text", text="more")],
        spoken("Please click the card.")])
    assert reply == "Please click the card." and len(done) == 1
    assert "did not answer" in results_of(gemini)[0][0]["text"]
    assert "still waits" in worker.think("go on", None)  # the card is still open


def test_after_a_failed_action_gemini_sees_the_screen(work):
    _, _, gemini, _ = work([[call("open_app", app="Missing App")], spoken("No.")])
    words, picture = results_of(gemini)[0]
    assert "half done" in words["text"] and picture["type"] == "image"
