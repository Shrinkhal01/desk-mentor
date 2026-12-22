# Review

## Round 1 (22 December 2026)

30 tests pass. The full program was also run with a pretend microphone, screen, Gemini and Claude.

| Found | Fixed by | New rule |
|---|---|---|
| Room noise was measured on every turn, so a fast answer was treated as noise | Measure once, before the greeting | Test what happens when the user is faster than expected |
| `_` and `#` were removed, so `my_file` became `myfile` | Remove only `*` and backticks | Never change text that the user may copy |
| A test searched for "rm", which is inside "Terminal" | Search for a unique word | Tests must look for words that appear only once |

## Round 2 (22 December 2026, first check on the real Mac)

34 tests pass. On the Mac, the screen, Claude, the Gemini key and the Gemini voice worked. The two failures below were fixed.

| Found | Fixed by | New rule |
|---|---|---|
| Ears failed: this model does not accept the `minimal` thinking level | Use `low` | A pretend service accepts anything. Check every setting once with the real one |
| Gemini was busy, and the turn failed | A backup model in `settings.toml` | Every outside service needs a plan B |

## Round 3 (22 December 2026, second check on the real Mac)

`./start --check` passed on the Mac: **6 of 6 parts work**. 35 tests pass.

| Found | Fixed by | New rule |
|---|---|---|
| While the main model was busy, every turn tried it 3 times first, which wastes seconds | Leave a busy model alone for 5 minutes | A backup must also be fast, not only correct |

## After the first real session

It waited forever at "listening" and gave no reason. The headphone microphone was in use, and it sent almost no sound.

| Found | Fixed by | New rule |
|---|---|---|
| The user could not see that it heard nothing | A live sound bar, "I heard you", and help after 10 seconds | Never wait in silence. Always show what the program is doing |
| Plugging in headphones changed the microphone | Prefer the MacBook microphone in `settings.toml` | Do not trust a default that can change by itself |
| Typing `q` did nothing | Typing works while it listens, and `q` ends the session | Support what people naturally try |

## Phase 2: hands

49 tests pass. The full program also ran with the real DeskDive on a virtual Linux screen, with a scripted Claude. It looked at the screen, moved the mouse, refused to work with closed eyes, and closed DeskDive at the end.

| Found | Fixed by | New rule |
|---|---|---|
| The check could say OK even when Claude could not see the screen, because Claude still answers politely | The answer must begin with SEEN | A check must be able to fail |
| Continuing by itself after an emergency stop would be dangerous, because noise can be heard as words | Only the word "continue" ends it | Stopping must be easy. Starting again must be clear |

## Phase 3: Gemini does the work

61 tests pass. A scripted Gemini also used the real DeskDive on a virtual Linux screen: it clicked into a real browser window and typed a shopping list.

| Found | Fixed by | New rule |
|---|---|---|
| With Gemini, it told the user to open Notes and did not do it | Gemini has hands now, and doing the work is the first choice | Check that each choice in the menu gives what the user expects |
| The rules "I do every click" and "you may click" were sent together | Separate instructions for guiding and for working | Never give an AI two rules that disagree |
| `q` did nothing while it was speaking | Typing is read during speech | Every long wait needs a way out |

On the real Mac, DeskDive opened an app once. The next try was blocked, because DeskDive was paused.

## Phase 4: live teacher

81 tests pass. The full program also ran with a pretend student who wrote a binary search with a mistake. The hint came in both typing and speaking mode.

| Found | Fixed by | New rule |
|---|---|---|
| Asking the AI every second would be slow and costly | Ask only after a real change and a pause | Do the cheap work on the Mac first |
| Key presses next to the microphone could count as speech | Check that the sound is deep, like a voice | Test with the noise of the real place |
| With text answers, hints would be hidden behind the code window | Also show a Mac notification | Ask where the user is looking |
| A pretend AI always finds the mistake | `--check` shows a real mistake and correct code to the real AI | Test the skill, not only the connection |

**Not tested yet:** the teacher and the hands with the real AI on the real Mac, and how well it ignores real typing sounds.

## Phase 4b: first run on the real Mac

Shrinkhal ran the teacher with Claude and voice. It started, but gave no sign that it was listening, and the Gemini voice was used up. 102 tests pass after the fixes.

| Found | Fixed by | New rule |
|---|---|---|
| The free Gemini voice allows only 10 replies a day | Kokoro voice on the Mac | Look up the daily limits before choosing a service |
| Teacher mode hid the sound bar, so it looked broken | Show the bar until your first words, then print each check | A waiting program must say what it is waiting for |
| It checked the screen before it knew the task | Watching starts after your first words | Know the goal before you judge |
| Kokoro skipped numbers and code without a warning | `speakable.py` and our own word sounds | Let a second model listen to what the voice says |
| New packages were never installed after the first run | `start` compares `requirements.txt` | Test the update, not only the first install |

The voice was tested in the cloud by letting Whisper write down what Kokoro said. **Not tested yet:** Kokoro's speed on this Mac, and Claude's hints on real code.

## Phase 5: logo, background and speed

112 tests pass. The app also ran on a pretend screen with the real Kokoro voice, a real editor window and a pretend Claude that sends its answer in pieces. The pictures of this run were checked by eye.

| Found | Fixed by | New rule |
|---|---|---|
| You waited for the whole answer before hearing a word | Say each sentence as soon as it is written | Measure the time to the first word, not to the last |
| The watcher ignored a big area under the bar, so code there could be missed | Hide only the real place of the bar, and refresh that part when it moves | Hide as little as possible |
| One choice did not fit in the start window | Shorter text, and a test that measures it | Look at a picture of every window |
| The launcher looked for "python", but on a Mac the program is called "Python" | Look for both | Check names on the system where it runs |
| The README said that no conversation is saved, but the background log has it | Say it in the README | When the code changes, read the promises again |

**Not tested yet, because it needs the real Mac:** the bar over full screen apps, the hidden Dock icon, desk-mentor.app with its permissions, and the real speed of Claude with low effort.

## Phase 5b: new logo, and the first real work with hands

Shrinkhal used the app on the real Mac with Gemini. It opened Notes and typed the list. `run/log.txt` also showed three problems. 116 tests pass after the fixes.

| Found in the log | Fixed by | New rule |
|---|---|---|
| DeskDive waited for an OK, but we read "reviewing" as "done". Every next action was refused | Wait for the click, and say so in the bar | Read what an answer means, not only that it came |
| The message about the OK went to the hidden log | All messages for the user go through `status.note` | After moving to the background, check every `print` |
| "milk" was typed twice as "mimilk" after a half failed action | Send a new picture after each failure | A failed action may be half done |
| A second start erased the log of the first one | Only the running app empties the log | One file has one owner |
| `./start` during an old session printed old log lines, which looked like an error | A clear message, and `./start --restart` | Test an update while the old version runs |

**Not tested yet:** these fixes with the real DeskDive on the real Mac.

## Phase 6: 15 loops for a smooth list

Task: "write milk, eggs, rice as a list". It failed on the real Mac. Each loop ran the real app with the real DeskDive on a test screen, found a problem and fixed it. 128 tests pass. After the fixes, 15 of 15 full runs were clean.

| Loop | Found | Fixed by |
|---|---|---|
| 1 | A list needs Enter, and every Enter needs an OK | Write into Notes directly |
| 2 | The Confirm card opened exactly behind our own bar | Our bar hides while the card is open |
| 3 | We said 90 seconds, but the card closes after 10 | The true time, and "say continue" |
| 4 | After that, only "I have stopped" | It says why, and what to do |
| 5 | 3.6 seconds lost with a busy model | No second try when another model is free. All sessions remember it |
| 6 | Two actions in one round were refused | Look again, then repeat the action |
| 7 | DeskDive's bar was on top of ours | Our bar is lower while the hands are on |
| 8 | The voice needed 938 MB | Words are looked up on the disk |
| 9 | Each look read a big PNG | JPEG, opened only as big as needed |
| 10 | It took a screenshot every second, even when nobody was there | Look less when there is no input |
| 11 | A missing font cost time at the start | Use only fonts that exist |
| 12 | A double click sent "close your eyes" twice | The button waits until it is done |
| 13 | When DeskDive crashed, desk-mentor crashed too | It starts DeskDive again |
| 14 | An empty answer was reported as "Done." | It says that nothing was done |
| 15 | Clicks were slow, and the manual named a setting that does not exist | "fast", tested with the real program |

**New rules:** Run the user's exact words before saying it works. Put two programs on the same screen before you ship them together. Try a setting in the real program, not only in the manual. Never report success without proof.

**Not tested yet:** the real Notes app and its permission question, and the speed on the real Mac.

## Phase 7: only an eye, and a real stop

Shrinkhal's feedback: "one ugly box", and no way to stop it. The log showed two more problems. 151 tests pass. The app ran on a light and a dark screen, with a spoken sentence in the pretend microphone.

| Found | Fixed by | New rule |
|---|---|---|
| A box stayed on the screen all the time, even when it was off | Only the eye. Words come and go. Off means that nothing is there | Show nothing when there is nothing to say |
| "Stop using the Mac. You can close for now" was answered with "say continue" | Many ways to say stop, and Stop closes everything | Test with the user's own words from the log |
| Every noise in the room was sent to Gemini, and this used up the daily limit | A voice detector, and Whisper on the Mac | Count the requests of an idle program |
| A long technical limit message, again and again | "Used up until 1:30 PM", once, with the button "Use Claude" | An error must say what you can do now |

**Not tested yet:** Whisper with Shrinkhal's real voice, and the transparent windows on the real Mac.

## Phase 8: 10 rounds of breaking it on purpose

Shrinkhal's log from this evening came first, because real use shows more than tests. 184 tests pass.

| Round | Found | Fixed by | New rule |
|---|---|---|---|
| 1 | "open notes" failed twice. DeskDive pauses if the mouse moves while it takes a picture, and that cancelled the request | It waits until you let go, then goes on | A brake must stop work, not the start of it |
| 2 | A sound was heard as "k2", and "k2" was typed. In the test, 1 of 3 single words was wrong | One odd spoken word does nothing. "Stop this" also stops | Never act on input that you do not understand |
| 3 | A silent server: 181 seconds of waiting. A strange answer broke the session | Other model after 25 s, 50 s at most. No failed answer ends the session | Every wait needs an end |
| 4 | A lost microphone ended the session. A lost speaker would play for ever | It looks for them again. You can type meanwhile | Devices come and go |
| 5 | DeskDive stopped in the middle: "you used the mouse", which was wrong. A wrong setting gave a Python error | It starts again and goes on. The error names the line | Say the real reason, or none |
| 6 | After 3 failures the teacher stopped watching for ever | It goes on more slowly, and checks what it missed | A short problem must have a short effect |
| 7 | Waiting for work that could be done earlier | Writes during the silence, speaks from the first comma | Measure first, then speed up |
| 8 | 345 answers in a row: no leak in memory, threads or files | Nothing to fix | Also write down what was fine |
| 9 | Long sentences needed 140 MB more. A random test of the buttons found a crash with a strange number | Long sentences are cut. The number is checked | Let a program press the buttons |
| 10 | Everything together: 5 of 5 lists, one spoken task with the real speech model | Nothing to fix | Finish with the whole thing |

**Tried and not used**, because the numbers were worse: three other speech models, a small command detector (20 of 40 words found), and a compressed voice (half the memory, but 2.6 times slower).

**Not tested yet:** all of this on the real Mac, with a real voice, real headphones and real sleep.

## Phase 9: version 1.1, faster

I timed OpenAI's Skydive in its launch video, picture by picture. It opens an app 2 to 4 seconds after the sentence **begins**, so often before it ends. Then I timed desk-mentor with four spoken sentences, a pretend AI that needs 2 seconds for each question, and the real DeskDive.

| Sentence | First action in 1.0.0 | In 1.1.0 | Finished in 1.0.0 | In 1.1.0 |
|---|---|---|---|---|
| Open Notes | 3.3 s after the last word | 0.5 s | 5.8 s | 0.5 s |
| Open up Photo Booth, and tell me when... | 3.4 s | 1.0 s **before** it | 5.8 s | 3.2 s |
| Open a new tab | 3.3 s | 0.6 s | 6.2 s | 1.0 s |
| Open Notes and write a list | 3.4 s | 2.0 s **before** it | 5.4 s | 3.3 s |
| Questions to the AI | 8 | 2 | | |

| Found | Fixed by | New rule |
|---|---|---|
| The AI was asked for things that need no thinking | The quick lane | Ask the AI only what only an AI can do |
| A fixed wait of 2.5 seconds after opening an app | Look until the screen stands still | Wait for a thing, not for a time |
| It wrote down silence again and again | It listens ahead only while you talk | Check what runs when nothing happens |
| The AI could click on our own eye at the top | Clicks pass through while it works | Our window must never be in the way |

**Not tested yet:** all times on the real Mac with the real Gemini, and how well "begins while you talk" works with Shrinkhal's voice.

## Phase 10: version 1.2, one calm look

Shrinkhal drew a new eye in four pictures, and wanted no "funky stuff on the screen". His log of a real Gmail task showed where the restlessness came from.

| Found | Fixed by | New rule |
|---|---|---|
| A new card for each step of the work, up to 12 in one task | One label that only changes its words, and never becomes smaller | Change words, not windows |
| "semantic_action" was shown to the user | Every step has simple words. A test checks it | Never show names from the code |
| The text was one sentence ahead of the voice | The words come when their sound starts | Show and say the same thing |
| The eye jumped from picture to picture, 12 times a second, also when nothing happened | Layers that glide, 30 times a second, and nothing at all while it waits | Move only for a reason |
| The rays and waves were too thin to see at the real size | One bold shape with three thick bars | Judge a logo at the size at which it is used |

Processor use of the eye: 0.6% of one core while it waits, about 1% while it moves. 221 tests pass.

**Not tested yet:** how it looks on the real Mac, with the notch and the real fonts.

## Phase 11: version 1.2.1, two repairs

Shrinkhal set an alarm by typing. The chat window covered the Clock app, Claude tried to drag the window away, and the session paused. He also could not get through the permission step. All of it was repeated with the real DeskDive and its real card.

| Found | Fixed by | New rule |
|---|---|---|
| A window of 430 x 400 for one line of text | One slim bar that closes after Return | Take only as much screen as the task needs |
| **Every Confirm was refused**, because our eye moved while the card was open | Our windows freeze during each step | Test together with the other program, up to the last click |
| Our eye and DeskDive's card were on the same layer | We are one layer lower | Decide who is on top, do not leave it to chance |
| Claude ended its turn at the card, so nobody went on after Confirm | Claude's clicks go through desk-mentor, which waits for you | One place decides, for both brains |
| After a pause you had to type "continue" | A Continue button | If there is one obvious answer, make it a button |

My mistake: in Phase 6 I tested that the card opens, and that it closes after 10 seconds. I never clicked Confirm while our eye was on the screen. 233 tests pass, and the new ones check this.

**Not tested yet:** the bar on the real Mac. It should take the keys without making your app inactive, and I can only test that part on a Mac.
