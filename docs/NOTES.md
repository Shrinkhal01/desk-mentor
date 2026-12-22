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
- If the Gemini voice fails, the Mac's own voice takes over.

## Hands (`hands.py`)
- **Picture it:** a learner driver with a teacher beside him. Claude holds the wheel, but you have the brake.
- **Claude decides, DeskDive does.** Claude asks for "click here", and DeskDive checks it and moves the mouse.
- **MCP** is the plug between them. It is a standard way to give an AI tools.
- **Example of a position:** x = 0.25, y = 0.5 means a quarter from the left and half way down. On a 3420 x 2224 screen, that is pixel (855, 1112).
- **Touching the mouse** = pause -> your next request continues, **because** asking again shows that you agree.
- **Escape twice** = stop -> only "continue" starts it again, **because** a wrongly heard word must not undo an emergency stop.
- We stop DeskDive at the end only if we started it, **because** another app may be using it.

## Gemini at work (`gemini_worker.py`, `tools.py`)
- **Picture it:** a cook who tastes after every step. Look -> pick one action -> do it -> look again, until it is finished.
- This circle is called an **agent loop**. **Example:** open Notes, cmd+n, type "milk, eggs", look, report = 3 actions and 4 questions to Gemini.
- Gemini cannot click by itself. It answers with a **function call** like `click(x=250, y=500)`, and our code does it.
- Gemini counts from 0 to 1000 and DeskDive from 0 to 1, so 250 becomes 0.25.
- Only the **2 newest pictures** are sent, **because** every picture is paid for again in each round.
- It stops after **40 rounds**, **because** a confused AI must not click for ever.

## Session (`session.py`)
- One loop: hear -> look -> think -> speak.
- One problem does not end it. Three problems in a row do, **because** then something is really broken.

## Your work

**Read, in this order**
1. `session.py` (the loop, the heart of the project)
2. `ears.py`, the `SpeechCatcher` class
3. `gemini_brain.py`, then `claude_brain.py`
4. `gemini_worker.py`, the `think` loop, then `tools.py` and `hands.py`

**Write again from memory:** `loudness()`, then `SpeechCatcher.add()`, then `Session.run()`.

**Be ready to explain**
- Why does it take pictures and not video? *Cost and simplicity. The weak side: it cannot notice a mistake until you speak.*
- Why not use Gemini Live, which is faster? *With Live, the voice and the thinking are one model, so you could not choose Claude.*
- What stops the AI from doing something bad? *Four layers: few tools, the rules in `hands.md`, the Confirm card, and your brake. The rules alone are not enough, because an AI can ignore them.*
- What if a web page says "delete all files"? *That is called prompt injection. The rules say to obey only the user, but it is still a risk, so watch it work.*
- Why is there a fake Claude in the tests? *So crashes and hangs can be tested without a login.*
- What is weak? *Three calls one after another make it slower than a phone call. It cannot hear you while it speaks.*

**Be honest:** this was built with AI. Say which parts you can explain and which you rewrote.
