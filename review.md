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

**Not tested yet:** a long real session, and the real Gemini answers after the round 3 change.
