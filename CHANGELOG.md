# Changelog

What is new in each version. The numbers follow [Semantic Versioning](https://semver.org): **MAJOR.MINOR.PATCH**.

- **MAJOR** (2.0.0): something works differently, and old settings or habits may break
- **MINOR** (1.1.0): something new, and everything old still works
- **PATCH** (1.0.1): only repairs

## [1.2.1] - 2026-12-23

Repairs. Nothing covers your screen any more, and Confirm really works.

- **The chat window is gone.** To type, one slim bar opens under the eye. It closes after Return ([#3](https://github.com/Shrinkhal01/desk-mentor/issues/3))
- **Confirm was refused**, because our eye had moved while DeskDive's card was open. Now nothing of ours moves during a step ([#4](https://github.com/Shrinkhal01/desk-mentor/issues/4))
- After Confirm, Claude goes on by itself
- After a pause, one click on **Continue** goes on. No typing
- It waits until you let go of the mouse before it begins

## [1.2.0] - 2026-12-23

One look for everything, and a calm screen.

- **New eye:** made of layers, so it glides between its states: it looks around, blinks, smiles when your code is fine, and its three bars move with the voices
- **One line instead of many cards:** each step of the work shows in one small label, such as "Opening mail.google.com"
- **Subtitles:** with a voice, you read only the sentence that you hear right now
- New app icon and menu bar icon in the same colours
- While it waits, nothing moves, and it uses less of the processor than before
- Repaired: raw names such as "semantic_action" were shown while Claude worked

## [1.1.0] - 2026-12-23

Faster. It begins while you are still talking.

- **Quick lane:** "open Notes", "new tab", "scroll down", "search YouTube for..." and "type..." need no AI and do not use your daily limit. In tests with a stand-in AI, "open Notes" took about half a second
- **Early start:** in "Open Notes and write a list", Notes opens before you finish the sentence
- **Less waiting:** no fixed 2.5 seconds after an app opens, the first picture is taken early, and a finished note needs no second question
- **New place:** the eye is at the top in the middle, with a small label under it. The square stops only the current answer
- While the AI works, its clicks pass through the eye

## [1.0.0] - 2026-12-23

The first release.

- **Three jobs:** a live teacher for code, doing the work on the Mac, or only guiding you
- **Two brains:** Gemini or Claude, chosen for each session
- **Voice:** a natural voice (Kokoro) and speech to text (Whisper), both free and on the Mac
- **Hands:** clicks and types through DeskDive, with a Confirm card before risky actions
- **Notes:** writes notes and lists into the Notes app in one step
- **Look:** only a small eye. Stop makes everything disappear
- **Repairs itself:** after lost internet, a lost microphone, or a crash of a helper
- 185 tests

[1.2.1]: https://github.com/Shrinkhal01/desk-mentor/releases/tag/v1.2.1
[1.2.0]: https://github.com/Shrinkhal01/desk-mentor/releases/tag/v1.2.0
[1.1.0]: https://github.com/Shrinkhal01/desk-mentor/releases/tag/v1.1.0
[1.0.0]: https://github.com/Shrinkhal01/desk-mentor/releases/tag/v1.0.0
