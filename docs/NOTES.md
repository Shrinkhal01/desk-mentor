# desk-mentor notes

Remember the parts: **EEBV** = "**E**very **E**lephant **B**rings **V**egetables" = Ears, Eyes, Brain, Voice.

## Ears (`ears.py`)
- **Picture it:** a guard at a door. He first learns how noisy the street is. He opens the door only for louder sounds, and closes it after 1.2 seconds of quiet.
- **Loudness** is the RMS: square the samples, take the average, take the square root.
- **Example:** samples 300, -400 -> squares 90000, 160000 -> average 125000 -> root = **354**.
- The room is 100, so the limit is 100 x 3 = 300. 354 is above 300 -> this is speech.
- Room noise is learned **once**, before the greeting, **because** later you may answer at once and your voice would be taken for noise.

## Eyes (`eyes.py`)
- **Picture it:** a photo, not a video. One photo each time you speak.
- **Example:** 3420 x 2224 becomes 1600 x 1040. That is 7.6 million pixels -> 1.7 million, **because** smaller pictures are faster and use fewer tokens.

## Brain (`gemini_brain.py`, `claude_brain.py`)
- **Picture it:** two different engines with the same plug. Both have `think(words, picture)`, so the rest of the program does not care which one you chose.
- **Gemini** forgets everything after each call, so we send the whole conversation again each time. Old pictures are left out, **because** they cost tokens.
- If the Gemini model is busy, a **backup model** answers, **because** one busy server should not stop your lesson.
- **Claude** is one program that stays open, so it remembers by itself. We send one line of JSON and read lines until `result`.
- If Claude stops, we start it again and retell the last 10 turns.
- Claude runs with **no tools**, **because** this app must only talk and never touch your files.

## Voice (`voice.py`)
- **Picture it:** a teacher who speaks, but writes commands on the board. Lines starting with `TYPE:` are shown, not read aloud.
- If the Gemini voice fails, the Mac's own voice takes over.

## Session (`session.py`)
- One loop: hear -> look -> think -> speak.
- One problem does not end it. Three problems in a row do, **because** then something is really broken.

## Your work

**Read, in this order**
1. `session.py` (the loop, the heart of the project)
2. `ears.py`, the `SpeechCatcher` class
3. `gemini_brain.py`, then `claude_brain.py`

**Write again from memory:** `loudness()`, then `SpeechCatcher.add()`, then `Session.run()`.

**Be ready to explain**
- Why does it take pictures and not video? *Cost and simplicity. The weak side: it cannot notice a mistake until you speak.*
- Why not use Gemini Live, which is faster? *With Live, the voice and the thinking are one model, so you could not choose Claude.*
- Why is there a fake Claude in the tests? *So crashes and hangs can be tested without a login.*
- What is weak? *Three calls one after another make it slower than a phone call. It cannot hear you while it speaks.*

**Be honest:** this was built with AI. Say which parts you can explain and which you rewrote.
