"""RELAY: Claude Code starts this tiny program to reach the tools of desk-mentor.

It only carries lines between Claude and the running desk-mentor. The real work is in
claude_tools.py.
"""

import json
import socket
import sys


def main():
    with socket.socket(socket.AF_UNIX) as line, sys.stdin, sys.stdout:
        line.connect(sys.argv[1])
        answers = line.makefile("r", encoding="utf-8")
        for question in sys.stdin:
            line.sendall(question.encode())
            if "id" in json.loads(question):  # news has no id, and gets no answer
                sys.stdout.write(answers.readline())
                sys.stdout.flush()


if __name__ == "__main__":
    main()
