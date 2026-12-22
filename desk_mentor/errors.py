"""One error type for every problem the user can fix."""


class MentorError(Exception):
    """The message is shown to the user, so it must say what to do next."""


class BusyError(MentorError):
    """The service is too busy. Another model may still work."""

    def __init__(self, message, limit_reached=False):
        super().__init__(message)
        self.limit_reached = limit_reached


class ToolError(Exception):
    """One action failed. The AI is told why, so it can try another way."""
