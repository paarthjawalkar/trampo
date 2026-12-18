# Roadmap

What is planned and not built yet. An item here is not a promise of a date. Each one names what it adds and what it
waits on.

When two goals pull against each other, the order is **security, then quality, then velocity**. The releases below
follow it: the review and findings agents come before the colours, and the colours before unattended delivery, so
that delivery runs only once both checks it relies on are in place.

| Release | Adds | Why it is here |
| --- | --- | --- |
| 0.6.x | Hardening | The differences from the practice it was built from, listed under "Known differences" in the 0.6.0 entry of `CHANGELOG.md` |
| 0.11 | PR and QA: the recommended setup in `docs/review-and-qa.md` | Issue #81, in build order: T131 the reviewer reads the verification evidence; T132 the self review and QA leave proof; T133 measures people can trust, and a way to share them; T134 the lens reviewer, its cost cap and its estimate; T135 after release; T136 setup suggests the settings; T137 intake (#74) |

## On trial: unattended delivery for low-risk work (released in 0.9.0)

The card agent takes Green work through to ready for release with nobody at the keyboard, and a person still signs
every release.

- It is kept or dropped on the measured results, as any part was. The bar: kept if at least 14 of the first 20 Green
  items are signed unchanged (owner, 2026-12-16). `event.py report` prints the "green delivery:" line and reads the
  bar from `GREEN_BAR` in `core/scripts/event.py`, the one place it is written in code.
- What comes next is decided on that line. A fix round after a failed Green check, and a spec sign-off that lets Amber
  work through, wait on it.

## Later

Useful on one machine, not yet general enough for every team. Each waits on a team asking for it.

- A guard on load generators, so a test cannot be pointed at a shared or live system by mistake.
- A shared queue for heavy test runs, so parallel sessions on one machine do not starve each other.
- A notice to a person when the model's API fails mid-run, rather than a silent stop.
