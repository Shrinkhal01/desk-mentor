<p align="center">
  <img src="assets/logo.png" width="140" alt="desk-mentor: a glossy orange and violet eye with three sound bars in its pupil">
</p>

<h1 align="center">desk-mentor</h1>

<p align="center">
  An AI that sees your Mac's screen, listens to you, and helps by voice.
</p>

<p align="center">
  <a href="https://github.com/Shrinkhal01/desk-mentor/releases"><img src="https://img.shields.io/github/v/release/Shrinkhal01/desk-mentor?color=E95420&label=release" alt="Latest release"></a>
  <a href="https://github.com/Shrinkhal01/desk-mentor/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/Shrinkhal01/desk-mentor/tests.yml?branch=main&label=tests" alt="Tests"></a>
  <img src="https://img.shields.io/badge/platform-macOS-77216F" alt="Runs on macOS">
  <img src="https://img.shields.io/badge/python-3.11%2B-300A24" alt="Python 3.11 or newer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-555555" alt="MIT license"></a>
</p>

It can do three things:

- **Teach you live.** It watches you write code, stays quiet while you do well, and gives a hint when you make a mistake.
- **Do the work.** Say what you want, and it opens apps, clicks and types.
- **Guide you.** It tells you one step at a time, and you do it yourself.

```
You:     "Open Notes and write milk, eggs and rice as a list."
Mentor:  opens Notes while you are still talking, writes the list, and tells you when it is done
```

You see only a small eye at the top of the screen. It shows what is happening:

![The eye while it thinks, while it opens Notes, and with a hint for your code](docs/look.png)

## Set up

You need:

- A Mac and Python 3.11 or newer
- A free Gemini API key from [Google AI Studio](https://aistudio.google.com), or [Claude Code](https://code.claude.com) with your own login
- [DeskDive](https://github.com/lymvista/DeskDive), only if it should click and type for you

```bash
git clone https://github.com/Shrinkhal01/desk-mentor.git
cd desk-mentor
./start --save-key     # keeps your Gemini key in the Mac's Keychain
./start --get-voice    # optional: a natural voice on your Mac (350 MB)
./start --get-ears     # optional: speech to text on your Mac (210 MB)
./start --check        # tests every part
./start
```

macOS asks for **Microphone** and **Screen Recording**, and for **Accessibility** if it should click and type.

## Use it

| To | Do this |
|---|---|
| talk | speak normally, or type in the small bar |
| pause | click the eye |
| allow a risky step | click **Confirm** on the card |
| interrupt its work | touch the mouse. Click **Continue** when it may go on |
| stop its work at once | press Escape twice |
| close it | say "please stop now", or run `./start --stop` |

More in the [guide](docs/GUIDE.md).

## Privacy and safety

- **Pictures of your screen go to the AI that you choose**, Gemini or Claude. Close passwords, bank pages and private chats first.
- Your voice stays on your Mac if you ran `--get-ears`. Otherwise it goes to Gemini.
- Your key is in the Mac's Keychain, never in a file.
- Risky steps such as the Enter key wait for your click on **Confirm**. The AI cannot click it for you.
- An AI can be wrong. Watch it while it works, and check important results.

## How it works

```
  EARS   -->   EYES    -->   BRAIN    -->   VOICE   it answers
 Whisper    screenshot      Gemini         Kokoro
                           or Claude  -->   HANDS   it clicks and types
                                           DeskDive
```

Simple requests such as "open Notes" or "scroll down" skip the brain. They cost nothing. In tests with a stand-in AI, "open Notes" took about half a second. The time on a real Mac is not measured yet.

## Learn more

[Guide](docs/GUIDE.md) · [How the code works](docs/NOTES.md) · [What is new](CHANGELOG.md) · [What comes next](docs/ROADMAP.md) · [How versions are made](docs/VERSIONS.md)

## License

[MIT](LICENSE). It uses [DeskDive](https://github.com/lymvista/DeskDive), [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0), [Whisper](https://github.com/openai/whisper) (MIT) and [Silero VAD](https://github.com/snakers4/silero-vad) (MIT).
