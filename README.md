# desk-mentor

An AI mentor for your Mac. It **sees your screen**, **hears you**, and **guides you by voice**, one step at a time. You do every click, so you learn.

You choose who thinks, once per session: **Gemini** or **Claude**.

```
You: "Help me create a GitHub repository."
Mentor: "Look at the top right. Click the plus sign, then New repository."
You: "Done."
Mentor: "Good, the form is open. Type a name in the first box."
```

## Set up (once)

You need a Mac, Python 3.11 or newer, and a Gemini API key from [Google AI Studio](https://aistudio.google.com). For the Claude brain, you also need [Claude Code](https://code.claude.com), signed in.

```bash
./start --save-key    # saves your Gemini key in the Mac's Keychain
./start --check       # tests every part, one by one
```

macOS will ask to let your terminal use the **Microphone** and **Screen Recording**. After you allow Screen Recording, quit and reopen the terminal.

## Use it

```bash
./start
```

- Speak normally, then stop. It answers after about one second of silence.
- Say **"done"** after each step.
- Say **"close your eyes"** to stop screenshots, and **"open your eyes"** to allow them again.
- Say **"goodbye"** or press **Ctrl + C** to finish.

To skip the questions: `./start --brain claude --talk voice`

## How it works

```
 you speak        Mac screenshot      Gemini or Claude     Gemini voice
     |                  |                    |                  |
     v                  v                    v                  v
  [ EARS ]   --->   [ EYES ]    --->    [ BRAIN ]    --->   [ VOICE ]
     ^                                                          |
     +------------------- next step ----------------------------+
```

| Part | File | Job |
|---|---|---|
| **E**ars | `ears.py` | Records until you stop talking. Gemini turns the sound into text |
| **E**yes | `eyes.py` | Takes one picture of the main screen |
| **B**rain | `gemini_brain.py`, `claude_brain.py` | Decides the next step |
| **V**oice | `voice.py` | Shows the reply and reads it aloud |

The AI's instructions are in `guide.md`. Models, voice and microphone are in `settings.toml`. You can edit both.

## Privacy and cost

- **Every time you speak, a picture of your main screen goes to the AI you chose.** Close passwords, bank pages and private chats first.
- Your voice always goes to Gemini, even when Claude is the brain. Text chat with Claude (`--talk text`) does not use Gemini.
- desk-mentor deletes each screenshot from your Mac at once and saves no conversation. Google and Anthropic handle what they receive under their own terms.
- Gemini may charge you if billing is on for your key. The tokens used are shown when you finish.
- The Claude brain uses the limits of your own Claude plan. Each person must use their own Claude Code login. To use an API key instead, set `claude_billing = "api"`.
- The AI cannot click, type or open files. It can be wrong, so check important steps.

## Limits today

- Mac only, and only the main screen.
- It does not hear you while it is speaking.
- It looks at one picture each time you speak. It does not watch all the time.

## Tests

```bash
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest
```

The tests use pretend services, so they need no keys and no microphone.

## Next

- [x] Phase 1: guide by voice and text
- [ ] Phase 2: interrupt it while it speaks
- [ ] Phase 3: point at the right place on the screen, using [DeskDive](https://github.com/lymvista/DeskDive)

## License

MIT
