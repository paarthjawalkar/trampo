---
name: write-epic
description: Break a project, plan or investigation into an epic and the list of items it bundles. Use whenever someone wants to draft an epic with its items, phrased as "write an epic for this", "break this plan into items", "turn this investigation into an epic", "slice this project" or "what items does this epic need". It writes the epic body (why, goals, done when) and a slice list (one title and a short description per item, with type, points and what each waits on). It writes no acceptance criteria and creates nothing in a tracker. It decides WHICH items exist; write-acceptance-criteria, write-task-description and estimate-story-points then write and size each one.
---

# Write epic

An epic is a bundle of items with a reason. Its body says why the work exists, what it aims for and when it is done.
Everything a developer needs to build sits on the items. The order of the items is not written in the epic: it lives
in the dependencies between items and in a working index in the repository, because order changes and an epic body
that restates it goes stale.

Read the house style first: the file the project's CLAUDE.md or AGENTS.md names, or
`${CLAUDE_PLUGIN_ROOT}/modules/planning/house-style.md`. It sets the item types, the planning window and the point scale.

> Drafts only. This skill writes files and shows them. A person approves the epic and the slice list before any item
> body is written, and approves again before anything is created. Creating is not this skill's step: "After approval"
> states the rules that step must follow.

## Two phases

1. **Slice** (this skill): the epic body and the slice list. No acceptance criteria, no scenarios, no technical
   detail.
2. **Write** (after the slice list is approved): each Story with `write-acceptance-criteria`, each Task with
   `write-task-description`, each sized again with `estimate-story-points`.

## Gather before slicing

- The source: the plan, brief or investigation, read whole.
- The planning window from the house style: the current iteration and the next two, with their dates.
- The parent programme epic, if any, and existing items that overlap. Overlapping work is linked, never written twice.
- Who owns the data. For each piece of data or behaviour the epic adds or changes: which component owns it, which
  serves it, which reads it, which must not know about it, and which old path is removed once the new one is live.
  List today's readers from the code. A boundary decides which repository each item is in, so if the source does not
  settle it, it is an owner question in step 5, never an assumption an item carries. Ask whether a component should
  know about the data at all, not only how it reads it.
- Owner questions still open. See step 5.

## Workflow

1. **Find the reason, then draw the bundle.** One epic holds every item that serves one reason. Work that serves the
   same reason shares an epic even when it reaches the goal by different routes: a clean-up epic can hold both small
   unrelated removals and the staged retirement of one large feature. Start a second epic only when the reason
   differs.

2. **Write the epic body.** Three short parts a reader takes in on one screen:
   - **Why:** the reason, in business or team terms, and the programme it serves.
   - **Goals:** two to four outcomes, each one line.
   - **Done when:** the definition of done, as conditions a person can check.
   - Optional one line: out of scope.
   - Never in the body: the item list, build order, waves, checkpoints, scenarios, file paths, measurements, rollback
     or monitoring rules, plan codes, rules every item inherits.

3. **Slice vertically.** One item is one outcome that ships alone and that a person can check without the later
   items.
   - Title: plain words, 4 to 8, naming what a person can do or what is true afterwards. No prefix except "Spike:".
     No codes, counts, identifiers or "part 1". One outcome per title, no "X and Y"; the one exception is a removal
     group, which may join two nouns ("Remove routes and scheduled jobs that lead nowhere").
   - Short description: one to three sentences. What is built or removed, and what still works. No scenarios.
   - Never slice by layer, file type, module, or the grouping an investigation happened to use. A slice too big is cut
     by behaviour or by the surface a tester replays, and each piece gets its own outcome title.
   - Type from the house style: a Story builds a behaviour a named person can see; a Task is everything else.
   - A build that nothing uses yet is not an item. An endpoint, its release and the switch that starts using it are
     one item: once it is merged it is in use. The switch and the production check are steps on that item.
   - A human gate another item waits on (a production check, an approval) is a step on that item, never an item of its
     own.
   - Removals and clean-ups are items like any other, named by the outcome, never by the finding. Dead code has no
     behaviour to slice by, so group it by what a person re-checks together after the removal (the routes, the job
     queue, one feature's pages) and keep each group small.
   - Where the plan and the code disagree, the code wins. Record the difference in the index.

4. **Wire the order with dependencies.** Every item either unblocks a later item or runs in parallel with its
   siblings.
   - Every dependency is recorded in the index as "Needs" on the dependant, and becomes a `needs:` line when the item
     is created.
   - Two parallel items that edit the same file are not a dependency. Note "merge one after the other" in the index.
   - Order, waves and checkpoints go in the index only. Nothing about order goes in the epic or in an item body.

5. **Settle open questions before showing the list.**
   - A question the code or the data can answer is answered now, in this phase: collect the data, have a second agent
     try to refute the answer, and write the result where the index can cite it. It is not an item.
   - A question only the owner can answer is asked. Until it is answered, the index states the default the item
     assumes, under "Assumptions made for open questions". An item with no safe default is not listed: it goes under
     "Later".
   - A spike (a Task, 2 points, one stated output, needed by the item that depends on it) is the exception, for a
     question that cannot be answered now because it needs a long validation by a person or a trial over time. An item
     whose whole shape depends on a spike goes under "Later".

6. **Size every slice with `estimate-story-points`.** No item is over 3. A 5 is split before the list is shown, the
   first item included. 0.5 is for a true one-liner. Two slices too thin to release alone are merged. Points are
   confirmed when the body is written.

7. **Place every item in the planning window.** An item that cannot start inside the window is not created now: list
   it under "Later" with the date or decision it waits for. It joins the same epic when it can be scheduled.

8. **Show the epic body and the slice list, and wait.** After approval, phase 2 writes each item body, and those are
   shown and approved in turn.

## Output

A draft directory per epic, where the house style says drafts go:

- `00-epic.md`: summary, links, and the body exactly as it will appear in the tracker.
- `README.md`, the working index, updated as order changes: a table of number, title, short description, type, points,
  iteration, needs (item numbers), and the repository each item changes when the epic spans more than one. Then
  "Later", "Assumptions made for open questions" and "Not verified". A source column may map each item to the plan's
  own codes; those codes appear nowhere in tracker text.
- Phase 2 adds one file per item, written by the other planning skills.

## Worked example

Source: a brief to let library members book a study room online.

Epic body:

```
## Why
Members phone the front desk to book study rooms, and calls are missed at busy times. Booking online removes that
step for members and staff.

## Goals
- A member books, moves or cancels a room from the room's page.
- Staff set the hours each room can be booked.

## Done when
- Room booking is on in production at every branch.
- The front desk has taken no booking by phone for two weeks.

Out of scope: group bookings for events.
```

Slice list (the index):

| # | Title | Short description | Type | Points | Iteration | Needs |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Book a study room from its page | A member picks one of a room's open slots and the booking is stored. The thinnest path. | Story | 3 | 1 | none |
| 2 | Staff set the hours a room is open | Staff add and remove bookable hours; members see only those. | Story | 3 | 2 | 1 |
| 3 | Get a confirmation email with a calendar file | The member gets an email they can add to their calendar. | Story | 2 | 2 | 1 |
| 4 | Cancel or move my booking | The member changes or cancels; staff are told. | Story | 2 | 2 | 1 |
| 5 | Turn on room booking | Release to production behind the switch, with the readiness checks. | Task | 2 | 3 | 2, 3, 4 |

The brief left the calendar format open. The code already sent calendar files for event reminders, so the question was
answered in the slicing phase and noted in the index. No spike was needed.

## Self-check before showing

- [ ] The epic body has Why, Goals and Done when, fits on one screen, and says nothing about order.
- [ ] Every item in the bundle serves the epic's reason.
- [ ] Every item is a Story or a Task with an outcome title and a description of three sentences at most.
- [ ] No acceptance criteria or scenarios were written in this phase.
- [ ] Every "Needs" names a listed item in the same iteration or an earlier one.
- [ ] No item is over 3 points. No two items are too thin to release alone.
- [ ] Every listed item has an iteration inside the window. Everything else is under "Later" with its reason.
- [ ] No plan code appears in the epic or in a title or description.
- [ ] Every question the code or data could answer was answered, not turned into a spike.
- [ ] Every piece of data the epic adds or changes has an owner, a server and its readers, settled by the owner, not
      assumed; an item that depends on an unsettled boundary is under "Later".
- [ ] Every open owner decision on a listed item has a stated default under "Assumptions made for open questions". An
      item with no safe default is under "Later".
- [ ] Nothing was created in a tracker.

## After approval (creating the items, not this skill's step)

Only when a person has approved the written item bodies and asked for the items to be created, whoever creates them
follows these rules:

- The epic is created first, with no iteration, points or assignee, and linked to its programme.
- Every item is created under the epic with its iteration and points set. An item with no iteration is not created.
- One dependency per "Needs" entry, with the dependant waiting on the item it needs. Read each one back: the dependant
  must show that it waits on the other. The reverse direction is the common mistake.
- Read every item back and compare iteration, points, parent and dependencies with the index.
