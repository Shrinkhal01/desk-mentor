"""One error type for every problem the user can fix."""


class MentorError(Exception):
    """The message is shown to the user, so it must say what to do next."""


class BusyError(MentorError):
    """The service is too busy. Another model may still work."""

    def __init__(self, message, limit_seconds=0):
        super().__init__(message)
        self.limit_seconds = limit_seconds  # how long its limit lasts, or 0 if it is only busy


class SlowError(BusyError):
    """The service took the question but does not answer."""


class LimitError(MentorError):
    """The free Gemini limit is used up for every model, so asking again does not help."""


class MicrophoneError(MentorError):
    """The microphone is gone or silent. It may come back."""


class ToolError(Exception):
    """One action failed. The AI is told why, so it can try another way."""
