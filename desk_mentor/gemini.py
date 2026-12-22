"""Talks to the Gemini API. Ears, brain and voice all use this one file."""

import time

import requests

from .errors import BusyError, MentorError

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
TIMEOUT_SECONDS = 60
TRIES = 3
REST_SECONDS = 300  # leave a busy model alone for 5 minutes


class Gemini:
    def __init__(self, key, backup_models=()):
        self.key = key
        self.backup_models = list(backup_models)
        self.tokens_used = 0
        self.busy_until = {}  # model name -> the time when we may try it again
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
        return answer.get("steps") or []

    def _send_to_first_free(self, models, body):
        """Try the models in order, and skip the ones that are resting."""
        problem = None
        free = [name for name in models if time.time() >= self.busy_until.get(name, 0)]

        for name in free or models:
            body["model"] = name
            try:
                answer = self._send(body)
            except BusyError as error:
                problem = error
                self.busy_until[name] = time.time() + REST_SECONDS
                continue
            if name != self.last_model.get(models[0], models[0]):
                print(f"  (now using {name})")
            self.last_model[models[0]] = name
            return answer
        raise problem

    def _send(self, body):
        headers = {"x-goog-api-key": self.key}
        problem = MentorError("Gemini did not answer. Please try again.")

        for attempt in range(TRIES):
            if attempt > 0:
                time.sleep(attempt)
            try:
                reply = requests.post(URL, json=body, headers=headers, timeout=TIMEOUT_SECONDS)
            except requests.RequestException:
                problem = MentorError("I cannot reach Gemini. Check your internet connection.")
                continue

            if reply.status_code >= 500:
                problem = BusyError("Gemini is busy right now. Try again in a minute.")
                continue
            if reply.status_code in (404, 429):
                # Unknown model, or its limit is used up. Another model may still work.
                raise BusyError(explain_error(reply))
            if reply.status_code != 200:
                raise MentorError(explain_error(reply))
            try:
                return reply.json()
            except ValueError:
                problem = MentorError("Gemini sent an answer I cannot read. Please try again.")

        raise problem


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
