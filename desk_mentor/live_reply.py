"""LIVE REPLY: cuts the AI's answer into sentences while it is still being written.

Without this, you wait for the whole answer. With it, you hear the first sentence at once.
"""

import queue
import re

TYPE_MARK = "TYPE:"
SENTENCE_END = re.compile(r"(?<=[.?!])\s+|\n+")


class LiveReply:
    def __init__(self):
        self.parts = queue.Queue()
        self.rest = ""            # the sentence that is not finished yet
        self.got_pieces = False

    def add(self, piece):
        """The AI wrote some more letters."""
        self.got_pieces = True
        self.rest += piece
        while True:
            found = self._find_end()
            if not found:
                return
            self._put(self.rest[:found.start()])
            self.rest = self.rest[found.end():]

    def _find_end(self):
        # A line to type is shown as it is, so it ends only at the end of the line.
        start = self.rest.lstrip().upper()
        if start.startswith(TYPE_MARK) or (start and TYPE_MARK.startswith(start)):
            return re.search(r"\n+", self.rest)
        return SENTENCE_END.search(self.rest)

    def _put(self, part):
        if part.strip():
            self.parts.put(part.strip())

    def finish(self, whole_text=""):
        """The answer is complete. A brain that cannot send pieces gives the whole text here."""
        if not self.got_pieces:
            self.add(whole_text)
        self._put(self.rest)
        self.rest = ""
        self.parts.put(None)

    def fail(self, error):
        self.parts.put(error)

    def __iter__(self):
        while True:
            part = self.parts.get()
            if part is None:
                return
            if isinstance(part, Exception):
                raise part
            yield part
