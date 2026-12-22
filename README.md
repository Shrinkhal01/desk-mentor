# desk-mentor

An AI helper for your Mac. Tell it what you want, by voice or text, and it **does the work**: it opens apps, clicks and types while you watch. It can also **only guide you**, one step at a time, when you want to learn.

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

- Watch the **sound bar**. When it is more than half full, it hears you.
- Speak normally, then stop. It answers a few seconds after you stop talking.
- When it only guides you, say **"done"** after each step.
- Press **Enter** to skip what it is saying.
- Say **"close your eyes"** to stop screenshots, and **"open your eyes"** to allow them again.
- You can also **type** while it listens. Press Enter to send.
- Say **"goodbye"**, or type **q** and press Enter, to finish.

To skip the questions: `./start --brain gemini --talk voice --do work`

## Let it do the work

Choose **Gemini** or **Claude**, then **Do the work for me on this Mac**. Say the result you want, not the steps.

| You want to | Do this |
|---|---|
| Pause it | Touch the mouse or keyboard. Your next request starts it again |
| Stop it | Press **Escape twice**. It stays stopped until you say **"continue"** |
| Allow a risky action | Read DeskDive's Confirm card, then click it. The AI is not allowed to |

- The AI gets only screen tools. It has no direct access to files or commands, but it can reach anything it can click, so **watch it while it works**.
- It is told to ask before it sends, buys, deletes or changes settings, and never to type passwords. These are instructions, and an AI can make mistakes. DeskDive's Confirm card is a second check, but it cannot recognise every risky click.
- For more safety, set `ask_before = "everything"` in `settings.toml`.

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
| **H**ands | `hands.py`, `tools.py`, `gemini_worker.py` | Clicks and types through DeskDive |

The AI's instructions are in `guide.md` (only guide) and `hands.md` (do the work). Models, voice and microphone are in `settings.toml`. You can edit both.

## Privacy and cost

- **Every time you speak, a picture of your main screen goes to the AI you chose.** Close passwords, bank pages and private chats first.
- Your voice always goes to Gemini, even when Claude is the brain. Text chat with Claude (`--talk text`) does not use Gemini.
- desk-mentor deletes each screenshot from your Mac at once and saves no conversation. Google and Anthropic handle what they receive under their own terms.
- Gemini may charge you if billing is on for your key. The tokens used are shown when you finish.
- The Claude brain uses the limits of your own Claude plan. Each person must use their own Claude Code login. To use an API key instead, set `claude_billing = "api"`.
- With hands on, the AI also takes pictures of the screen while it works, after every action. Longer tasks use more tokens.
- The AI can be wrong, so check important steps.

## Limits today

- Mac only, and only the main screen.
- DeskDive asks for your OK before the Enter key and other actions it finds risky.
- It does not hear you while it is speaking. Press Enter to skip the speech.
- It looks at one picture each time you speak. It does not watch all the time.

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
- [ ] Phase 4: interrupt it with your voice while it speaks

## License

MIT
