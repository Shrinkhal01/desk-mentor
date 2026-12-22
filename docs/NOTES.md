# desk-mentor notes

Remember the parts: **EEBVH** = "**E**very **E**lephant **B**rings **V**egetables **H**ome" = Ears, Eyes, Brain, Voice, Hands.

## Ears (`ears.py`)
- **Picture it:** a guard at a door. He first learns how noisy the street is. He opens the door only for louder sounds, and closes it after 1.2 seconds of quiet.
- **Loudness** is the RMS: square the samples, take the average, take the square root.
- **Example:** samples 300, -400 -> squares 90000, 160000 -> average 125000 -> root = **354**.
- The **sound bar** is half full exactly at the limit, so you can see if you are loud enough.
- The room is 100, so the limit is 100 x 3 = 300. 354 is above 300 -> this is speech.
- Room noise is learned **once**, before the greeting, **because** later you may answer at once and your voice would be taken for noise.

## Eyes (`eyes.py`)
- **Picture it:** a photo, not a video. One photo each time you speak.
- **Example:** 3420 x 2224 becomes 1600 x 1040. That is 7.6 million pixels -> 1.7 million, **because** smaller pictures are faster and use fewer tokens.

## Brain (`gemini_brain.py`, `claude_brain.py`)
- **Picture it:** two different engines with the same plug. Both have `think(words, picture)`, so the rest of the program does not care which one you chose.
- **Gemini** forgets everything after each call, so we send the whole conversation again each time. Old pictures are left out, **because** they cost tokens.
- If the Gemini model is busy or its limit is used up, the next **backup model** answers, **because** one busy server should not stop your lesson.
- **Claude** is one program that stays open, so it remembers by itself. We send one line of JSON and read lines until `result`.
- If Claude stops, we start it again and retell the last 10 turns.
- Claude gets **no file or command tools**, **because** this app does not need them. With hands on, it gets only the DeskDive tools.

## Voice (`voice.py`)
- **Picture it:** a teacher who speaks, but writes commands on the board. Lines starting with `TYPE:` are shown, not read aloud.
- **Kokoro** runs on the Mac, **because** the free Gemini voice allows only 10 replies a day.
- **Picture it:** Kokoro is a reader with a dictionary. A word that is not in the dictionary is **skipped without a warning**.
- So `speakable.py` first changes code to words. **Example:** "Look at line 2, i <= n" -> "Look at line two, i less than or equal to n". Before this, it said "Look at line".
- We also give it new words with their sounds, such as `deque` -> "deck".
- It makes sentence 2 while you hear sentence 1, **because** you then wait only for the first sentence.
- If Kokoro or Gemini fails, the Mac's own voice takes over.

## Hands (`hands.py`)
- **Picture it:** a learner driver with a teacher beside him. Claude holds the wheel, but you have the brake.
- **Claude decides, DeskDive does.** Claude asks for "click here", and DeskDive checks it and moves the mouse.
- **MCP** is the plug between them. It is a standard way to give an AI tools.
- **Example of a position:** x = 0.25, y = 0.5 means a quarter from the left and half way down. On a 3420 x 2224 screen, that is pixel (855, 1112).
- **Touching the mouse** = pause -> your next request continues, **because** asking again shows that you agree.
- **Escape twice** = stop -> only "continue" starts it again, **because** a wrongly heard word must not undo an emergency stop.
- We stop DeskDive at the end only if we started it, **because** another app may be using it.

## Confirm, and why nothing may move (`claude_tools.py`, `relay.py`)
- **Picture it:** a photographer says "hold still", takes a picture, and compares it with a second one. If you moved, the picture is thrown away.
- DeskDive takes a picture before its Confirm card. When you click, it takes another one. If they differ, it **refuses your click**, **because** the button may now be a different one.
- What moved was **our own eye**. So we cancelled your OK by ourselves. Now all our windows freeze during each step.
- Claude's clicks used to go directly to DeskDive, and we only watched. Now they go **through us** (a **proxy**), **because** only then we can freeze first and wait for your Confirm.
- `relay.py` is a pipe: Claude Code starts it, and it carries each line to the running desk-mentor through a **socket**, a private door between two programs.
- After a pause it **never** goes on by itself, **because** the pause is your emergency brake. The Continue button is your new permission.

## Gemini at work (`gemini_worker.py`, `tools.py`)
- **Picture it:** a cook who tastes after every step. Look -> pick one action -> do it -> look again, until it is finished.
- This circle is called an **agent loop**. **Example:** open Notes, cmd+n, type "milk, eggs", look, report = 3 actions and 4 questions to Gemini.
- Gemini cannot click by itself. It answers with a **function call** like `click(x=250, y=500)`, and our code does it.
- Gemini counts from 0 to 1000 and DeskDive from 0 to 1, so 250 becomes 0.25.
- Only the **newest picture** is sent, **because** every picture is paid for again in each round.
- DeskDive can answer **"reviewing"**. This means "I wait for the user", **not** "done". The card closes after 10 seconds, and a click or key anywhere else also closes it.
- After a failed action, Gemini gets a **new picture**, **because** half of the letters may already be typed. **Example:** "mi" + "milk" became "mimilk".
- It stops after **40 rounds**, **because** a confused AI must not click for ever.

## Notes (`notes.py`)
- **Picture it:** the old way was a robot that types a letter key by key while a guard checks every Enter. The new way puts the finished letter in the mailbox.
- A list needs **Enter**, and DeskDive asks before every Enter. So 3 items took 8 actions and 3 cards. Now it is **1 action and no card**.
- We use **AppleScript**, the official way to talk to Mac apps.
- The text goes in as an **argument**, not as a part of the script, **because** text with quotes in it could otherwise become a command (**injection**).
- Before it changes a note, it reads it again, **because** you may have edited it.

## Speed: what cost the most
| Part | Before | After | How |
|---|---|---|---|
| A list in Notes | never finished | 1.6 s in the test | one direct action |
| First answer when a model is busy | 3.6 s lost | 0.5 s | ask the next model at once |
| One click | 1.1 s | 0.7 s | no second check, faster mouse |
| Question to Gemini | 163 KB | 96 KB | only the newest picture |
| Memory with the voice | 938 MB | 654 MB | the dictionary stays on the disk |
| Writing down your words | 0.3 s after the silence | 0 s | it starts during the silence |
| First sound of a long sentence | 1.3 s | about 0.7 s | the voice starts at the comma |
| Work for screenshots | 8.7% | 3.9% | JPEG, and fewer looks when you do nothing |

These numbers are from the test computer. A Mac has other numbers.

## Live teacher (`watcher.py`)
- **Picture it:** a teacher standing behind your chair. He looks at your notebook only when you put the pen down.
- **Looking is free, asking costs.** A screenshot stays on the Mac. Only a check goes to the AI.
- **How it sees a change:** it makes two small grey pictures and counts the pixels that differ. **Example:** a blinking cursor changes under 15 pixels -> ignore. A new line of code changes over 40 -> worth a look.
- It asks after **1.5 seconds** without typing, **because** half a line always looks wrong.
- It answers **OK** (stay quiet), **STOP** (a hint) or **GOOD** (well done).
- **Two things run at once** (threads): one listens to you and one watches the screen. A **lock** lets only one use the brain at a time, like one microphone for two people.
- Key presses are not speech, **because** a voice is mostly deep sound (80 to 1000 Hz) and a click is sharp.
- After 15 pictures Claude starts fresh and is told the last talk, **because** old pictures use up your plan.

- It starts to watch only **after your first words**. Until then you see the sound bar, **because** you must know that it hears you.
- In Terminal, each quiet check prints one "OK" line. The watcher subtracts this line from the picture, **because** it would otherwise see its own words as your work and ask the AI again and again.

## Hearing on the Mac (`hearing.py`)
- **Picture it:** a doorman and a secretary. The doorman (**Silero**) lets in only voices. The secretary (**Whisper**) writes down what they say.
- Before, every noise was sent to Gemini, **because** nobody checked if it was a voice. This used up the free limit of the day. **Example:** the log had 8 sounds in a row without words = 8 wasted requests.
- Whisper makes mistakes, such as "right mail" for "write milk". The AI knows this from its instructions, and uses the meaning that fits.

## Fast answers (`live_reply.py`)
- **Picture it:** a waiter who brings each dish when it is ready, and does not wait for the whole meal.
- Claude sends letters while it writes (**streaming**). We cut them at `.`, `?` and `!`, and say each sentence at once.
- **Example from a test:** the answer took 5.2 seconds to write, but the voice started after 1.6 seconds.
- Claude starts **before** your first question, **because** starting it takes time.
- Effort is **low**, **because** a quick hint is better than a slow perfect one. For hard bugs, set `claude_effort = "medium"`.

## The window (`app.py`, `window.py`)
- **Picture it:** a shop. The seller (window) talks to you, and the baker (second thread) works at the back. If the seller also baked, nobody would answer you, and the window would freeze.
- To type, a small bar takes the keys, but the app that you use stays the active one, like in Spotlight.
- They talk in two ways: the baker shouts **news** (`status.tell`), and the seller puts your words in a **queue**.
- The eye and its label **never take the keyboard**, **because** you are typing code in another app.
- Our own windows are painted grey in the photo, **because** the AI must judge your code and not its own hints.
- A **lock file** lets only one desk-mentor run, **because** two of them would talk at the same time.

## The logo (`logo.py`, `tools/make_logo.py`)
- **Picture it:** a puppet made of clear sheets. Body, pupil, lid and smile lie on top of each other. Move one sheet, and the eye comes alive.
- The four pictures have a **green background**, like in film studios (**chroma key**). A pixel belongs to the eye if its green is not much stronger than its red and blue. **Example:** (0, 255, 0) is background, (233, 84, 32) is the orange of the eye.
- Each state only sets a **goal**. The pose moves a part of the way there in each picture (**easing**). **Example:** the lid goes 1.0, 0.8, 0.6, 0.5... and never jumps from 1 to 0.
- When nothing moves, it draws nothing, **because** a mentor that always wiggles takes your attention and your battery.
- The rule for the whole screen, acronym **CALM**: **C**olours from one family, **A**ppear only when needed, **L**ine by line (one line, not many cards), **M**ove slowly.

## Session (`session.py`)
- One loop: hear -> look -> think -> speak.
- A failed answer never ends it, **because** the internet may be back in a minute. Only ears that never work end it.
- With hands on, one odd spoken word does nothing, **because** a cough was once heard as "k2" and typed. Typed words are always used, **because** they cannot be misheard.

## The quick lane (`quick.py`)
- **Picture it:** a supermarket. With one item you use the express till, not the long queue.
- "Open Notes" needs no thinking, so no AI is asked. **Example from the test:** 3.3 seconds before, 0.5 seconds now.
- **It begins while you talk:** every half second, Whisper writes down what you said so far. When the app's name is complete, it opens. **Example:** in "Open Notes and write...", Notes opened 2 seconds before the last word.
- It waits with "photos", **because** you may be about to say "Photo Booth".
- Only opening is done early, **because** a wrongly opened app does no harm. Typing and keys wait until you are finished.
- The AI is told what is already done, **because** it would otherwise do it again.
- Acronym **SKIP**: **S**imple things skip the AI, **K**nown names only, **I**f unsure ask the AI, **P**art one starts early.

## Repairing itself
- **Picture it:** a car with a spare wheel. A flat tyre costs a minute, not the whole trip.
- **Retry only what is safe.** A question to Claude is asked again after a crash. A click is **not**, **because** the first click may already have worked. **Example:** "send" twice = two mails.
- **Every wait has an end** (a **timeout**). **Example:** a silent server cost 181 seconds before, and 25 seconds until the next model now.
- **Break it on purpose** (**fault injection**): we stopped DeskDive in the middle of a task, cut answers in half and unplugged a pretend microphone. That is how the errors were found before you met them.
- Acronym **RUST**: **R**etry the safe things, **U**se a backup, **S**ay what happened, **T**ime out.

## Your work

**Read, in this order**
1. `session.py` (the loop, the heart of the project)
2. `ears.py`, the `SpeechCatcher` class
3. `gemini_brain.py`, then `claude_brain.py`
4. `watcher.py`, the `ChangeDetector` class
5. `quick.py`, then `notes.py`, `live_reply.py` and `app.py`
6. `gemini_worker.py`, the `think` loop, then `tools.py` and `hands.py`

**Write again from memory:** `loudness()`, then `SpeechCatcher.add()`, then `Session.run()`.

**Be ready to explain**
- Why does it take pictures and not video? *Cost and simplicity. The weak side: it cannot notice a mistake until you speak.*
- Why not use Gemini Live, which is faster? *With Live, the voice and the thinking are one model, so you could not choose Claude.*
- What stops the AI from doing something bad? *Four layers: few tools, the rules in `hands.md`, the Confirm card, and your brake. The rules alone are not enough, because an AI can ignore them.*
- What if a web page says "delete all files"? *That is called prompt injection. The rules say to obey only the user, but it is still a risk, so watch it work.*
- Why is there a fake Claude in the tests? *So crashes and hangs can be tested without a login.*
- Why not send every second to the AI? *One hour would be 3600 pictures. Waiting for a change and a pause makes it a small part of that.*
- Why does the window need a second thread? *A window must react all the time. Waiting for the AI in the same thread would freeze it.*
- What is weak? *Three calls one after another make it slower than a phone call. It cannot hear you while it speaks.*

**Be honest:** this was built with AI. Say which parts you can explain and which you rewrote.
