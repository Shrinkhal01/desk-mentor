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

**Not tested yet:** the hands with the real Gemini and the real Claude on the real Mac.
