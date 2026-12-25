---
name: verify
description: Prove that a change to The Restaurant Report works end to end, from the rating caches to the running dashboards. Use after any change to scripts/ (scoring, sources, cuisines, pipeline), the caches in scripts/data/, or docs/ (a dashboard, map.js, family.js, the landing page), before opening or merging a PR, when reviewing someone else's PR, and whenever you are about to say that it works.
---

# Verify The Restaurant Report

`python -m pytest` checks the scoring, and lifts single functions out of the dashboards. Nothing there opens a finished page, so a renamed control that leaves the table empty passes all of it. This does open them.

## 1. Score and use the site offline (10 to 15 seconds)

```bash
node .claude/skills/verify/verify.mjs
```

It runs the real `scripts/run.py` on seven made-up counters, in a scratch copy, and opens the real omakase dashboard on what that wrote. The ratings were worked out by hand. It reads the figures, uses the filters, sorts by mouse and keyboard, follows a link from another site, opens both maps, then takes away the chart library, the other sites and the data. Last, it opens all six dashboards on the committed `data.json` files, and checks that each says how old its Google ratings are.

Pass: the last line is `VERIFY PASSED`. Exit 2 means a tool is missing; the message says which and how to get it.

When it fails, show the output as it is, and ask before any broad fix. Then decide which of the two is wrong before editing either:

- **The code:** fix it.
- **The expectation,** because behaviour was meant to change: work the new number out by hand from the rows in `world.mjs`. Never copy what the page printed. A change to the weights or the method also needs the owner's OK (`docs/DECISIONS.md`).

The six dashboards are near copies. Only omakase is used in full here, so make a fix in every copy that has the same code, and say which you changed.

## 2. Run the tests

`python -m pytest tests/ -q`. The expected count is in `CLAUDE.md`.

## 3. Rebuild the real lists, for a change to scripts/ or its data

`python scripts/run.py --all --strict` exits 0 with no collision report. Then `git diff --stat`: the root `.xlsx` files always change, and anything else needs a reason. The expected counts of withheld ratings are in `CLAUDE.md`.

## 4. Look at it, for anything visible

Step 1 has no layout engine. It cannot see CSS, dark mode, map tiles or the real chart. For a change to a dashboard, open it in whatever real browser this session has.

- `python -m http.server -d docs 8000`, then `http://localhost:8000/omakase/`. The other sites' badges need the live site, so expect a few 404s here.
- Check a wide window and a phone width (375x812), light and dark, and that the chart draws.
- If the browser can't reach localhost, look at the live site after the merge and say that is what you did.

## 5. Report

Say which steps ran, on which commit, and paste the last lines of step 1. Name anything you didn't check, such as "no real browser here, so layout is unchecked". A step you skipped is not a pass.
