# desk-mentor guide

Everything that did not need to be in the [README](../README.md).

**On this page:** [The eye](#the-eye) · [Talk, pause and stop](#talk-pause-and-stop) · [Live teacher](#live-teacher) · [Do the work](#do-the-work) · [Voice and ears](#voice-and-ears) · [Settings](#settings) · [When something goes wrong](#when-something-goes-wrong) · [Privacy and cost](#privacy-and-cost) · [Limits](#limits) · [For developers](#for-developers)

## The eye

![The eye in every state](states.png)

| The eye | It means |
|---|---|
| open and still, blinks sometimes | it listens or watches |
| the bars follow your voice | it hears you |
| looks up, with three dots | it thinks |
| looks from side to side | it reads your screen or works |
| a wave runs through the bars | it speaks |
| smiles for a moment | your code looks fine |
| yellow bars | there is a problem, and the text says what to do |
| closed | paused: no microphone and no pictures |

Drag the eye to another place, and it remembers it. After a few quiet seconds it becomes dim.

## Talk, pause and stop

- **Talk:** speak normally, then stop. Use a few words: "please continue" is understood better than "continue".
- **Type:** rest the mouse on the eye and click **Type**. The bar closes when you press Return or Escape. If you chose to type in this session, a click on the eye opens the bar.
- **Pause:** if you speak, click the eye. Click it again to go on. If you type, rest the mouse on the eye and click **Pause**.
- **Stop only this answer:** click the small square under the eye.
- **Stop the pictures:** say "close your eyes", or right click the eye.
- **Read the conversation:** right click the eye and choose **Show what was said**.
- **Close it:** say "please stop now", "goodbye" or "you can close now". You can also right click the eye, or run `./start --stop`.

| Command | It does this |
|---|---|
| `./start --restart` | closes it and starts it again, for example after an update |
| `./start --brain claude --talk voice --do teach` | skips the start window |
| `./start --make-app` | makes desk-mentor.app, so Spotlight can start it |
| `./start --terminal` | stays in Terminal, without the eye |

## Live teacher

Say what you are working on, and start. You do all the typing.

```
You:     "I am solving binary search in Java."
         (you write: int high = a.length; while (low <= high) ...)
Mentor:  "Look at line 3. Which cell can mid read in the last step?"
```

- It looks when you stop typing for 1.5 seconds, and at most every 8 seconds.
- Ask for more: "bigger hint", "show me", "is this right?", "what is the complexity?"
- It does not help in exams, job tests or running contests.

## Do the work

Say the result that you want, not the steps.

**These things happen at once, without the AI:**

| Say | Example |
|---|---|
| open an app or a known website | "open Notes", "go to LeetCode" |
| search | "search YouTube for two pointers" |
| move around | "scroll down", "new tab", "next tab", "go back", "zoom in", "full screen" |
| type | "type hello world" |

**You stay in control:**

- **Let go of the mouse** after you ask. It waits up to 10 seconds for that.
- **Touch the mouse or keyboard**, and it pauses. Click **Continue** when it may go on.
- **Press Escape twice**, and it stops until you say "continue".
- **A risky step** opens a card. Click **Confirm** within 10 seconds. Moving the mouse is fine, but a click or a key somewhere else cancels it.
- **Notes and lists** go directly into the Notes app, without a card. It only makes new notes, and changes notes that it made in this session.
- The AI is told to ask before it sends, buys or deletes, and never to type passwords. These are instructions, and an AI can make mistakes. DeskDive's card is a second check, but it cannot recognise every risky click.
- For more safety, set `ask_before = "everything"`. Then every step needs your OK.

## Voice and ears

| Part | Command | Download | Memory | Without it |
|---|---|---|---|---|
| Voice (Kokoro) | `./start --get-voice` | 350 MB | about 600 MB | the Mac's own voice speaks |
| Ears (Whisper) | `./start --get-ears` | 210 MB | about 230 MB | Gemini writes down your speech |

Both run on your Mac, are free and have no daily limit. If Whisper often mishears you, set `engine = "gemini"` under `[ears]`.

## Settings

Everything is in `settings.toml`: the models, the voice and its speed, the microphone, and how often the teacher looks. A mistake in this file is explained when you start.

How the AI behaves is in three text files that you can edit: `teacher.md`, `guide.md` and `hands.md`.

## When something goes wrong

First run `./start --check`. It tests every part. The details of the last session are in `run/log.txt`.

These problems it repairs by itself:

| Problem | What happens |
|---|---|
| no internet, or a strange answer | it tells you, and your next question works again |
| an AI model is silent | it tries another one after 25 seconds |
| headphones unplugged, or the Mac was asleep | it looks for the microphone again. You can type in the meantime |
| DeskDive or Claude crashed | it starts again |
| the free Gemini limit is used up | it says until when, and offers Claude |

## Privacy and cost

- The teacher and the guide take pictures of your main screen, with the desk-mentor windows painted grey. When it does the work, DeskDive takes them.
- Each picture is deleted from your Mac at once. The words of your last session stay in `run/log.txt` until the next start.
- Google and Anthropic handle what they receive under their own terms.
- **Gemini** may cost money if billing is on for your key. **Claude** uses the limits of your own plan. Each person must use their own login.
- The teacher sends up to about 450 pictures in an hour of steady typing, but usually far fewer. A higher `seconds_between_checks` sends less.

## Limits

- Only macOS, and only the main screen.
- It does not hear you while it speaks. Click the small square first.
- Gemini gives its whole answer at once. Claude answers sentence by sentence.
- The teacher sees only what is on the screen, and it can miss mistakes or be wrong.

## For developers

```bash
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest
```

The tests need no keys and no microphone.

| Part | Files |
|---|---|
| Ears | `ears.py`, `hearing.py`, `audio.py` |
| Eyes | `eyes.py` |
| Brain | `gemini.py`, `gemini_brain.py`, `claude_brain.py`, `live_reply.py` |
| Teacher | `watcher.py` |
| Voice | `voice.py`, `kokoro_voice.py`, `speakable.py` |
| Hands | `hands.py`, `tools.py`, `gemini_worker.py`, `claude_tools.py`, `relay.py`, `quick.py`, `notes.py` |
| Window | `app.py`, `window.py`, `logo.py`, `mac.py`, `status.py` |
| Start | `__main__.py`, `engine.py`, `session.py`, `settings.py`, `check.py`, `download.py`, `keyboard.py`, `errors.py` |

How they work, and why, is in the [notes](NOTES.md).

**To change the logo**, replace the four pictures in `assets/logo-source` and run `.venv/bin/python tools/make_logo.py`. They must show the same eye at the same place on a green background: open, empty, closed and happy.
