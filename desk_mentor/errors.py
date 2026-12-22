"""One error type for every problem the user can fix."""


class MentorError(Exception):
    """The message is shown to the user, so it must say what to do next."""


class BusyError(MentorError):
    """The service is too busy. Another model may still work."""
