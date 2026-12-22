"""Talks to the Gemini API. Ears, brain and voice all use this one file."""

import re
import time

import requests

from .errors import BusyError, LimitError, MentorError, SlowError

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
CONNECT_SECONDS = 5
ANSWER_SECONDS = 25       # a normal answer takes 2 to 8 seconds
TRIES = 3
REST_SECONDS = 300        # leave a busy model alone for 5 minutes
LONG_SECONDS = 600         # a limit that lasts longer than this is a limit for the day

busy_until = {}  # model name -> the time when we may try it again. All sessions share it.


class Gemini:
    def __init__(self, key, backup_models=()):
        self.key = key
        self.backup_models = list(backup_models)
        self.tokens_used = 0
        self.web = requests.Session()  # keeps the connection open, so each question is faster
        self.last_model = {}  # the wanted model -> the model that really answered

    def ask(self, model, steps, system="", generation=None, response_format=None,
            tools=None):
        """Send the steps and return the steps Gemini answers with."""
        body = {"model": model, "input": steps, "store": False}
        if system:
            body["system_instruction"] = system
        if generation:
            body["generation_config"] = generation
        if response_format:
            body["response_format"] = response_format
        if tools:
            body["tools"] = tools

        # The backup models can read and listen, but they cannot make a voice.
        models = [model] if response_format else [model] + self.backup_models
        models = list(dict.fromkeys(models))  # never try the same model twice
        answer = self._send_to_first_free(models, body)

        usage = answer.get("usage") or {}
        self.tokens_used += usage.get("total_tokens") or 0

        if answer.get("status") in ("failed", "cancelled"):
            raise MentorError("Gemini could not finish that answer. Please ask again.")
        return [step for step in answer.get("steps") or [] if isinstance(step, dict)]

    def _send_to_first_free(self, models, body):
        """Try the models in order, and skip the ones that are resting."""
        problem = None
        free = [name for name in models if time.time() >= busy_until.get(name, 0)]
        if not free:
            stop_at_the_limit(models)

        choices = free or models
        for name in choices:
            body["model"] = name
            is_last = name == choices[-1]
            try:
                answer = self._send(body, TRIES if is_last else 1)
            except BusyError as error:
                if isinstance(error, SlowError) and isinstance(problem, SlowError):
                    raise  # two slow models: it is the internet, so do not keep you waiting
                problem = error
                busy_until[name] = time.time() + (error.limit_seconds or REST_SECONDS)
                continue
            if name != self.last_model.get(models[0], models[0]):
                print(f"  (now using {name})")
            self.last_model[models[0]] = name
            return answer
        stop_at_the_limit(models)
        raise problem

    def _send(self, body, tries):
        """tries says how often a busy model is asked again."""
        headers = {"x-goog-api-key": self.key}
        problem = MentorError("Gemini did not answer. Please try again.")

        for attempt in range(TRIES):
            if attempt > 0:
                time.sleep(attempt * 0.5)
            try:
                reply = self.web.post(URL, json=body, headers=headers,
                                      timeout=(CONNECT_SECONDS, ANSWER_SECONDS))
            except requests.ReadTimeout:
                # Do not wait again for this model. Another one may be faster.
                raise SlowError("Gemini takes too long to answer. Please ask again.")
            except requests.RequestException:
                problem = MentorError("I cannot reach Gemini. Check your internet connection.")
                continue

            if reply.status_code >= 500:
                problem = BusyError("Gemini is busy right now. Try again in a minute.")
                if attempt + 1 >= tries:
                    raise problem  # another model may be free, so do not wait for this one
                continue
            if reply.status_code in (404, 429):
                # Unknown model, or its limit is used up. Another model may still work.
                raise BusyError(explain_error(reply), limit_seconds=limit_seconds(reply))
            if reply.status_code != 200:
                raise MentorError(explain_error(reply))
            answer = read_json(reply)
            if isinstance(answer, dict):
                return answer
            problem = MentorError("Gemini sent an answer I cannot read. Please try again.")

        raise problem


def read_json(reply):
    try:
        return reply.json()
    except ValueError:
        return None


def stop_at_the_limit(models):
    """If every model is used up for hours, say until when. Asking again would not help."""
    free_again = min(busy_until.get(name, 0) for name in models)
    if free_again - time.time() >= LONG_SECONDS:
        clock = time.strftime("%I:%M %p", time.localtime(free_again)).lstrip("0")
        raise LimitError(f"Gemini's free limit is used up until {clock}.")


def limit_seconds(reply):
    """Read "Please retry in 15h36m55s" from a limit message. 0 if it is not a limit."""
    if reply.status_code != 429:
        return 0
    try:
        message = str(reply.json()["error"]["message"])
    except (ValueError, KeyError, TypeError):
        message = ""
    found = re.search(r"retry in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", message)
    hours, minutes, seconds = (float(part or 0) for part in found.groups()) if found else (0, 1, 0)
    return max(1, hours * 3600 + minutes * 60 + seconds)


def explain_error(reply):
    try:
        details = reply.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        details = "no details given"
    details = str(details)[:300]

    if reply.status_code == 429:
        return f"You reached your Gemini limit. Wait a little, or use another model. ({details})"
    if reply.status_code in (401, 403):
        return f"Gemini refused your key. Save it again with ./start --save-key ({details})"
    if reply.status_code == 404:
        return f"Gemini does not know that model. Check settings.toml ({details})"
    return f"Gemini error {reply.status_code}: {details}"


def user_step(*content):
    return {"type": "user_input", "content": list(content)}


def model_step(text):
    return {"type": "model_output", "content": [text_part(text)]}


def text_part(text):
    return {"type": "text", "text": text}


def data_part(kind, mime_type, data):
    """kind is "image" or "audio". data is base64 text."""
    return {"type": kind, "data": data, "mime_type": mime_type}


def read_text(steps):
    """Join all the text in Gemini's answer."""
    pieces = []
    for step in steps:
        if step.get("type") != "model_output":
            continue
        for part in step.get("content") or []:
            if part.get("type") == "text":
                pieces.append(part.get("text") or "")
    return "".join(pieces).strip()


def read_audio(steps):
    """Return the first piece of audio as base64 text, or an empty string."""
    for step in steps:
        if step.get("type") != "model_output":
            continue
        for part in step.get("content") or []:
            if part.get("type") == "audio" and part.get("data"):
                return part["data"]
    return ""
