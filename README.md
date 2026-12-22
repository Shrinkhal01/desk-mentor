<img src="assets/logo.png" width="120" alt="desk-mentor logo: a glossy orange and violet eye with three sound bars in its pupil">

# desk-mentor

**Version 1.2.1** · [What is new](CHANGELOG.md) · [What comes next](docs/ROADMAP.md) · [How versions are made](docs/VERSIONS.md)

An AI helper for your Mac. Tell it what you want, by voice or text, and it **does the work**: it opens apps, clicks and types while you watch. It can also be your **live teacher**: it watches you code, stays quiet while you do well, and gives you a hint when you make a mistake.

You choose who thinks, once per session: **Gemini** or **Claude**.

```
You: "Open Notes and make a list that says I have to buy milk and eggs today."
  ... open app: Notes
  ... press keys: ['cmd', 'n']
  ... type text: Buy today: milk, eggs
Mentor: "Your list with milk and eggs is in Notes."
```

## Set up (once)

You need a Mac, Python 3.11 or newer, and a Gemini API key from [Google AI Studio](https://aistudio.google.com). For the Claude brain, you also need [Claude Code](https://code.claude.com), signed in. To let it use your Mac, you also need [DeskDive](https://github.com/lymvista/DeskDive).

```bash
./start --save-key    # saves your Gemini key in the Mac's Keychain
./start --check       # tests every part, one by one
```

macOS will ask to let your terminal use the **Microphone** and **Screen Recording**, and **Accessibility** for the hands. After you allow Screen Recording, quit and reopen the terminal.

## Use it

```bash
./start
```

The app opens in the background, and you can close the Terminal window. You see only a small **eye** at the top in the middle. Words appear under it when there is something to say, and then they go away. After a few quiet seconds, the eye becomes dim.

![The eye in every state](docs/look.png)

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

**To stop only this answer:** click the small square under the eye while it thinks. It listens again.

**To pause it:** click the eye. Click it again to go on.

**To stop it completely**, do one of these. Nothing stays on your screen or in the background:

- Say **"please stop now"**, **"goodbye"** or **"you can close now"**. A single short word such as "stop" also works, but it is misheard more often.
- Rest the mouse on the eye and click **Stop**, or right click the eye.
- In Terminal: `./start --stop`

Other things to know:

- Drag the eye to another place. It remembers it.
- **To type**, rest the mouse on the eye and click **Type**. One slim bar opens, and it closes when you press Return or Escape. If you chose to type in this session, the bar comes when it is your turn, and a click on the eye opens it.
- The whole conversation is in `run/log.txt`. Right click the eye and choose **Show what was said**.
- Speak normally, then stop. It starts to answer while it is still thinking about the rest.
- Say **"close your eyes"** to stop only the pictures.
- When it only guides you, say **"done"** after each step.

To skip the start window: `./start --brain claude --talk voice --do teach`

After an update, load the new version: `./start --restart`

To stay in Terminal, as before: `./start --terminal`

### Start it without Terminal

```bash
./start --make-app
```

This makes **desk-mentor.app** in your own Applications folder. Start it from Spotlight. macOS asks for the microphone and Screen Recording again, because this is a new app for it.

## Get the natural voice

```
./start --get-voice
```

This downloads **Kokoro** (350 MB, once). It runs on your Mac, so it has no daily limit and needs no key. It uses about 600 MB of memory while it is on. If your Mac is slow, choose "it types", or set `engine = "mac"`. Without it, the Mac's built-in voice speaks. Choose the voice in `settings.toml` under `kokoro_voice`, and how fast it talks under `kokoro_speed`.

## Let your Mac write down your speech

```
./start --get-ears
```

This downloads **Whisper** (210 MB, once). Your voice then stays on your Mac, answers come faster, and speaking does not use up your free Gemini limit. It needs about 230 MB of memory. If it often mishears you, set `engine = "gemini"` under `[ears]` in `settings.toml`.

A small voice detector ignores noise in the room, with or without Whisper.

## Live teacher

Choose **Teach me live**, say what you are working on, and start. You do all the typing.

```
You: "I am solving binary search in Java."
(you write: int high = a.length; while (low <= high) ...)
Mentor: "Look at line 3. Which cell can mid read in the last step?"
```

- It looks after you **stop typing for 1.5 seconds**, and at most every 8 seconds. The eye **smiles** for a moment when it finds no mistake. A still screen costs nothing.
- Ask for more: **"bigger hint"**, **"show me"**, **"is this right?"**, **"what is the complexity?"**
- Hints appear next to the eye, so your code window does not hide them.
- It does not help in exams, job tests or running contests.

There are four ways to talk: you speak or type, and it speaks or types.

## Let it do the work

Choose **Gemini** or **Claude**, then **Do the work for me on this Mac**. Say the result you want, not the steps.

| You want to | Do this |
|---|---|
| Pause it | Touch the mouse or keyboard while it works. Then click **Continue** when it may go on |
| Start a task | Ask, then let go of the mouse. If your hand still moves it, it waits up to 10 seconds |
| Stop it | Press **Escape twice**. It stays stopped until you say **"continue"** |
| Allow a risky action | A card opens at the top. Read it, then click **Confirm within 10 seconds**. Moving the mouse is fine, but a click or a key somewhere else cancels it. After Confirm the work goes on by itself. The AI is not allowed to click it |

**Things that happen at once, without the AI** (about half a second, and free):

| Say | Example |
|---|---|
| open an app or a known website | "open Notes", "go to LeetCode" |
| search | "search YouTube for two pointers" |
| move around | "scroll down", "new tab", "next tab", "go back", "zoom in", "full screen" |
| type | "type hello world" |

You can say more in the same sentence: "Open Notes **and write milk, eggs and rice as a list**". The app opens while you are still talking, and the AI does the rest. With `ask_before = "everything"` the quick lane is off.

- **Notes and lists** are written into the Notes app directly. This needs no typing, no Enter key and no Confirm card. macOS asks you once to allow it. desk-mentor can only make new notes, and change notes that it made in this session. If you edited such a note, it leaves it alone.
- Everywhere else, the Enter, Backspace and Delete keys need your OK each time.
- The AI gets only screen tools and these note tools. It has no direct access to files or commands, but it can reach anything it can click, so **watch it while it works**.
- It is told to ask before it sends, buys, deletes or changes settings, and never to type passwords. These are instructions, and an AI can make mistakes. DeskDive's Confirm card is a second check, but it cannot recognise every risky click.
- For more safety, set `ask_before = "everything"` in `settings.toml`.

## How it works

```
 you speak        Mac screenshot      Gemini or Claude     Kokoro voice
     |                  |                    |                  |
     v                  v                    v                  v
  [ EARS ]   --->   [ EYES ]    --->    [ BRAIN ]    --->   [ VOICE ]
     ^                                                          |
     +------------------- next step ----------------------------+
```

| Part | File | Job |
|---|---|---|
| **E**ars | `ears.py`, `hearing.py` | Records until you stop talking, and turns the sound into text |
| **E**yes | `eyes.py` | Takes one picture of the main screen |
| **B**rain | `gemini_brain.py`, `claude_brain.py` | Decides the next step |
| Teacher | `watcher.py` | Sees when your screen changes, and asks the brain to check it |
| **V**oice | `voice.py`, `kokoro_voice.py` | Shows the reply and reads it aloud |
| Fast answers | `live_reply.py` | Cuts the answer into sentences while the AI still writes |
| Window | `app.py`, `window.py`, `logo.py`, `mac.py` | The eye, its label and the background work |
| News | `status.py` | Tells the window what is happening |
| Sound | `audio.py` | Finds microphones and speakers again after you unplug something |
| Reading code | `speakable.py` | Turns `i <= n` into "i less than or equal to n" |
| Quick lane | `quick.py` | Does simple things without the AI, also while you are still talking |
| **H**ands | `hands.py`, `tools.py`, `gemini_worker.py` | Clicks and types through DeskDive |
| Notes | `notes.py` | Writes into the Notes app directly |
| Claude's tools | `claude_tools.py`, `relay.py` | Every click of Claude goes through here, so it can wait for your Confirm |

The AI's instructions are in `teacher.md` (live teacher), `guide.md` (only guide) and `hands.md` (do the work). Models, voice and microphone are in `settings.toml`. You can edit both.

## When something goes wrong

It repairs these by itself, and the session goes on:

| Problem | What happens |
|---|---|
| The internet is gone, or an answer is strange | It tells you, and your next question works again |
| An AI model is silent | It tries another one after 25 seconds |
| Headphones unplugged, or the Mac was asleep | It looks for the microphone every 2 seconds. You can type in the meantime |
| DeskDive or Claude crashed | It starts again. Work on your Mac is never repeated without a new look |
| It heard only one odd word, such as "k2" | It does nothing on your Mac and asks you |
| A mistake in `settings.toml` | It names the line or the setting |

The details of the last session are in `run/log.txt`.

## Privacy and cost

- **Every time you speak, a picture of your main screen goes to the AI you chose.** Close passwords, bank pages and private chats first.
- With `--get-ears`, your voice never leaves your Mac. Without it, your voice goes to Gemini, even when Claude is the brain.
- When the free Gemini limit is used up, it tells you until when, and offers to go on with Claude.
- The AI does not see the desk-mentor windows. They are grey in its pictures.
- desk-mentor deletes each screenshot from your Mac at once. The words of your last session stay in `run/log.txt` until the next start. This file is not sent to GitHub. Google and Anthropic handle what they receive under their own terms.
- Gemini may charge you if billing is on for your key. The tokens used are shown when you finish.
- The Claude brain uses the limits of your own Claude plan. Each person must use their own Claude Code login. To use an API key instead, set `claude_billing = "api"`.
- The live teacher sends a picture each time it checks. In one hour of steady typing that can be up to about 450 pictures, but usually far fewer. Raise `seconds_between_checks` in `settings.toml` to use less.
- With hands on, the AI also takes pictures of the screen while it works, after every action. Longer tasks use more tokens.
- The AI can be wrong, so check important steps.

## Limits today

- Mac only, and only the main screen.
- DeskDive asks for your OK before the Enter key and other actions it finds risky.
- It does not hear you while it is speaking. Press Skip first.
- Only Claude answers sentence by sentence. Gemini still gives the whole answer at once.
- The live teacher needs a few seconds to answer, and it can miss mistakes or be wrong.
- It sees only what is on the screen, not code that you scrolled away.

## Tests

```bash
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest
```

The tests use pretend services, so they need no keys and no microphone.

## Next

- [x] Phase 1: guide by voice and text
- [x] Phase 2: hands, so Claude can do the work through DeskDive
- [x] Phase 3: hands for Gemini, and doing the work is the first choice
- [x] Phase 4: live teacher, and four ways to talk
- [x] Phase 5: own logo, works in the background, answers faster
- [x] Phase 6: 10 rounds of breaking it on purpose, and repairing itself
- [x] Version 1.1: the quick lane, and it begins while you talk
- The rest is in [docs/ROADMAP.md](docs/ROADMAP.md)

## Change the logo

Replace the four pictures in `assets/logo-source`, then run `.venv/bin/python tools/make_logo.py`. They must show the same eye at the same place on a green background: open, empty, closed and happy. It makes the app icon, the menu bar icon and the moving layers.

## License

MIT

The file `assets/silero_vad.onnx` is [Silero VAD](https://github.com/snakers4/silero-vad), also MIT. Kokoro is Apache 2.0 and Whisper is MIT. They are downloaded, and are not part of this repository.
