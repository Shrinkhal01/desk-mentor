# How a new version is made

**Picture it:** `main` is the shop window. Only finished things stand there. A **branch** is the workshop behind it.

## The rules: BTCTR

| Letter | Step | Because |
|---|---|---|
| **B** | **Branch**: one branch for one change | a half finished change never breaks `main` |
| **T** | **Test**: all tests are green | a push must not break the tool for others |
| **C** | **Changelog**: say what is new, and raise the number in `desk_mentor/__init__.py` | people must know what changed |
| **T** | **Together**: open a pull request and merge it into `main` | you see all changes once more before they count |
| **R** | **Release**: put a tag on `main` and publish it | everybody can get exactly this version again |

## Which number?

Example: now it is `1.0.0`.

| You did | New number |
|---|---|
| repaired a bug | `1.0.1` |
| added something new | `1.1.0` |
| changed how it works, so old settings break | `2.0.0` |

## The commands

```bash
git switch main && git pull            # start from the newest main
git switch -c feature/quick-lane       # B: the workshop

.venv/bin/python -m pytest             # T: all green?
git add .
git commit -m "feat: open apps without asking the AI"
git push -u origin feature/quick-lane

gh pr create --fill                    # T: look at it once more
gh pr merge --squash --delete-branch
git switch main && git pull

git tag -a v1.1.0 -m "desk-mentor 1.1.0"   # R
git push origin v1.1.0
gh release create v1.1.0 --title "desk-mentor 1.1.0" --generate-notes
```

**First word of a commit:** `feat:` new, `fix:` repair, `perf:` faster, `docs:` text, `test:` tests, `chore:` cleaning up.

**Never** move or delete a tag that you have pushed. A mistake in 1.1.0 becomes 1.1.1.
