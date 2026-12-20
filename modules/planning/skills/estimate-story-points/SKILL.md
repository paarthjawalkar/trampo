---
name: estimate-story-points
description: Propose story points for a Story or Task from its text, on the house scale (by default 0.5, 1, 2, 3, with 5 meaning "split required"). Use when someone asks "estimate this item", "how many points is this", "size this", "is this a 5", "point this story", or when write-task-description or write-acceptance-criteria finishes a draft. Returns points, one line each on complexity, uncertainty and surface, and the nearest reference items; a 5 returns split lines instead of a number. Proposes only; it writes nothing to a tracker and creates nothing.
---

# Estimate story points

A point measures **complexity, uncertainty and surface** (systems touched, unknowns, retest surface), read from the
item's text, comments included. It is not a time estimate.

Read the house style first: the file the project's CLAUDE.md or AGENTS.md names, or
`${CLAUDE_PLUGIN_ROOT}/modules/planning/house-style.md`. It sets the scale, whether bugs get points, and the team's reference items. The
defaults:

| Points | Meaning |
| --- | --- |
| 0 | No impact on the product or internal processes |
| 0.5 | A one-liner that is really easy to test, like a quick config change |
| 1, 2, 3 | Normal sizes. The target is always 3 or less |
| 5 | **Split required.** Not a size: it blocks the item until split, and no number is returned |

**Bugs get no points** by default: answer `no points: Bug` and stop.

The full rules (terms, drivers D1 to D6, heavy items H1 to H11, split triggers T1 to T7, split lines, tie-breaks) are in
`reference/definitions.md`. Read it before scoring; the procedure below uses its terms.

## Inputs

- The item's text pasted or drafted in the conversation (summary, description, criteria, comments), or
- an item the person has opened or pasted from the tracker, read with whatever access the person already uses. Note
  its current points if set.

## Decision procedure

1. Bug: no points (unless the house style says otherwise). No product or internal-process impact: 0.
2. Empty description and no comment describing the work: 1 with low confidence, unless the title alone names a 5
   trigger; ask for refinement. A title that states one exact config value in one place (the setting and its new
   value): 0.5. A title that names a toggle to turn on or a release of work built in other items: tie-break 6 (usually
   0.5). When comments describe the work, score them as the description.
3. Apply Reuse and the "never a driver" list before counting anything.
4. Count behaviours (every listed scenario), drivers and new parts.
5. Any of T1 to T7, two distinct heavy items (tie-break 5), a heavy item plus a 4th driver, or no single-pass retest:
   5, block and propose split lines.
6. Any of H1 to H11, or 3 or more drivers: 3.
7. A spike, prep or planning item with one stated output: 2.
8. At least one driver, or 4 or more behaviours: 2.
9. Anything on the 0.5 list, with no driver and no condition to evaluate: 0.5. Otherwise: 1.
10. Adjust: D6 adds one bucket to the likely fix, capped at 3. Several independent pieces: score the largest. Nothing
    else moves a bucket; scenario count alone never makes a 5.

## Output

```
**Points: 2** (confidence: high | medium | low)
- Complexity: <drivers, heavy items or behaviour count that set the bucket>
- Uncertainty: <open cause or approach, or "approach stated">
- Surface: <deployables, systems and retest surface touched>
- Nearest: <1-2 reference items from the house style, and why, or "no reference items yet">
```

A 5 replaces the number with **Split required** (the trigger that fired) and the proposed slices, each 3 or less,
written as below. Low confidence (an empty or thin description) ends with what the item needs to say before it can be
sized.

## Splitting into slices

A split is a delivery plan, not a list of layers. Propose **vertical slices**: each one ships, is tested on its own,
and the next one builds on it. Avoid "backend item, then infrastructure item, then screen item", where a person can
test nothing until the last one lands.

- **Slice 1 is the thinnest end-to-end path.** It brings the new layout or shell and makes the first block work for
  real (for a screen in three blocks: the layout plus block one working). It usually blocks the others: say so.
- **Each next slice adds one block or one behaviour group** on top, and is testable with only what it needs in place.
- **A slice can need another item.** When a slice cannot be tested until other work lands, name that item in "needs",
  next to any earlier slice it needs.
- **Each slice is scored again** with the same procedure and must come out 3 or less. A slice that would itself be a 5
  is cut again.
- **Infrastructure that must exist first** goes into slice 1 as "works once, end to end". Only when that cannot fit in
  3 points does it become slice 0, marked "technical check only, no user-visible test".
- **Release:** slices merge dark behind a feature toggle and are tested one by one on the test environment. The release
  is turning the toggle on, not merging a long-lived branch. One toggle often covers a whole epic: then the item's
  release is the epic's toggle, it goes on with the epic, and the Release line says so. If the work has no toggle,
  slice 1 adds one.
- **A review or sign-off** (a security review, a partner's approval) is a gate before the toggle goes on, not a slice.

Write each slice in one line, plain enough to decide on in planning:

```
**Split required** (T5 many new parts). Slices, each 3 or less:
1. Layout plus <block one> working, behind <toggle> (blocks 2 and 3). Test: <what a tester does and sees>.
2. Adds <block two> (needs 1). Test: <...>.
3. Adds <block three> (needs 1 and <other item>). Test: <...>.
Release: <toggle> on after slice 3 [shared by the epic: goes on with the epic, not this item] [and the <review> gate].
```

The split-lines table in `reference/definitions.md` names the pieces each trigger usually hides; order and cut them into
slices with the rules above.

## Calibrating to the team

The rules are a starting point. A team calibrates them against its own done items: score a sample blind, compare with
the points the team gave, and adjust the house style's reference items and any rule that is consistently off. Old
points are noisy, so judge agreement within one bucket, not exact matches.

## What this skill does not do

It proposes. It never writes points to a tracker, never writes a 5 as a size, never puts points on a Bug unless the
house style says so, and never creates an item. Whoever called it records the size once the person agrees.
